"""네이버 메일 가져오기(IMAP)·보내기(SMTP).

자격 증명은 환경변수 `NAVER_EMAIL`, `NAVER_APP_PASSWORD`(네이버 앱 비밀번호)로만 받습니다.
비밀번호를 코드·DB·화면에 저장하지 않습니다. 값이 없으면 MailNotConfigured를 던지고,
호출한 쪽이 안내 메시지를 사용자에게 돌려줍니다.
"""

from __future__ import annotations

import email
import imaplib
import os
import re
import smtplib
from datetime import date, timedelta
from email.header import decode_header, make_header
from email.message import EmailMessage
from email.utils import parsedate_to_datetime

IMAP_HOST = "imap.naver.com"
IMAP_PORT = 993
SMTP_HOST = "smtp.naver.com"
SMTP_PORT = 465
NOT_CONFIGURED = (
    "네이버 메일이 설정되지 않았습니다. NAVER_EMAIL과 NAVER_APP_PASSWORD(앱 비밀번호)를 "
    ".env 또는 실행 환경변수에 넣고 다시 시도하세요."
)


class MailNotConfigured(RuntimeError):
    """네이버 메일 자격 증명이 없습니다."""


class MailError(RuntimeError):
    """네이버 메일 서버와 통신하지 못했습니다."""


def credentials() -> tuple[str, str]:
    try:  # .env가 있으면 함께 읽습니다(없어도 동작).
        from dotenv import load_dotenv

        load_dotenv()
    except Exception:  # pragma: no cover - dotenv 미설치 환경
        pass
    return (
        (os.environ.get("NAVER_EMAIL") or "").strip(),
        (os.environ.get("NAVER_APP_PASSWORD") or "").strip(),
    )


def is_configured() -> bool:
    return all(credentials())


def _require_credentials() -> tuple[str, str]:
    address, password = credentials()
    if not address or not password:
        raise MailNotConfigured(NOT_CONFIGURED)
    return address, password


def _decode(value: str | None) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except Exception:  # pragma: no cover - 깨진 헤더 방어
        return str(value).strip()


def _html_to_text(html: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</tr>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    return text


def _body_and_attachments(message: email.message.Message) -> tuple[str, list[dict]]:
    plain_parts: list[str] = []
    html_parts: list[str] = []
    attachments: list[dict] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        disposition = (part.get("Content-Disposition") or "").lower()
        filename = _decode(part.get_filename())
        if filename or "attachment" in disposition:
            payload = part.get_payload(decode=True) or b""
            attachments.append(
                {
                    "filename": filename or "첨부파일",
                    "size": len(payload),
                    "content_type": part.get_content_type(),
                }
            )
            continue
        content_type = part.get_content_type()
        if content_type == "text/plain":
            payload = part.get_payload(decode=True) or b""
            plain_parts.append(payload.decode(part.get_content_charset() or "utf-8", errors="replace"))
        elif content_type == "text/html":
            payload = part.get_payload(decode=True) or b""
            html_parts.append(_html_to_text(payload.decode(part.get_content_charset() or "utf-8", errors="replace")))
    body = "\n".join(part.strip() for part in plain_parts if part.strip())
    if not body:
        body = "\n".join(part.strip() for part in html_parts if part.strip())
    return body.strip(), attachments


def parse_message(raw: bytes, folder: str = "INBOX", direction: str = "received") -> dict:
    """IMAP 원본 메일을 앱이 저장하는 형태로 바꿉니다."""
    message = email.message_from_bytes(raw)
    sent_at = ""
    date_header = message.get("Date")
    if date_header:
        try:
            sent_at = parsedate_to_datetime(date_header).astimezone().strftime("%Y-%m-%d %H:%M:%S")
        except Exception:  # pragma: no cover - 깨진 날짜 방어
            sent_at = str(date_header).strip()
    body, attachments = _body_and_attachments(message)
    return {
        "naver_message_id": (message.get("Message-ID") or "").strip(),
        "direction": direction,
        "sender": _decode(message.get("From")),
        "recipients": _decode(message.get("To")) + (
            f", {_decode(message.get('Cc'))}" if message.get("Cc") else ""
        ),
        "subject": _decode(message.get("Subject")),
        "body": body,
        "sent_at": sent_at,
        "folder": folder,
        "attachments": attachments,
    }


def fetch_messages(limit: int = 20, days: int = 7, folder: str = "INBOX") -> dict:
    """받은편지함(또는 지정 폴더)에서 최근 메일을 가져옵니다. 읽음 표시는 바꾸지 않습니다."""
    address, password = _require_credentials()
    limit = max(1, min(int(limit or 20), 50))
    days = max(1, min(int(days or 7), 90))
    try:
        conn = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, timeout=25)
        conn.login(address, password)
    except imaplib.IMAP4.error as exc:
        raise MailError(f"네이버 메일 로그인에 실패했습니다. 앱 비밀번호와 IMAP 사용 설정을 확인하세요. ({exc})") from exc
    except OSError as exc:
        raise MailError(f"네이버 메일 서버에 연결하지 못했습니다. ({exc})") from exc

    try:
        status, _ = conn.select(folder or "INBOX", readonly=True)
        if status != "OK":
            raise MailError(f"'{folder}' 폴더를 열지 못했습니다. 폴더 이름을 확인하세요.")
        since = (date.today() - timedelta(days=days)).strftime("%d-%b-%Y")
        status, data = conn.search(None, "SINCE", since)
        if status != "OK":
            raise MailError("메일 목록을 불러오지 못했습니다.")
        ids = (data[0] or b"").split()[-limit:]
        messages: list[dict] = []
        for message_id in ids:
            status, payload = conn.fetch(message_id, "(BODY.PEEK[])")
            if status != "OK" or not payload or not isinstance(payload[0], tuple):
                continue
            messages.append(parse_message(payload[0][1], folder=folder or "INBOX"))
        return {"folder": folder or "INBOX", "messages": messages}
    except imaplib.IMAP4.error as exc:
        raise MailError(f"네이버 메일을 읽지 못했습니다. ({exc})") from exc
    finally:
        try:
            conn.logout()
        except Exception:  # pragma: no cover - 이미 끊긴 연결
            pass


def send_message(to: str, subject: str, body: str, cc: str = "") -> dict:
    """네이버 SMTP로 메일을 보냅니다."""
    address, password = _require_credentials()
    message = EmailMessage()
    message["From"] = address
    message["To"] = to
    if cc:
        message["Cc"] = cc
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=25) as server:
            server.login(address, password)
            server.send_message(message)
    except smtplib.SMTPAuthenticationError as exc:
        raise MailError(f"네이버 메일 로그인에 실패했습니다. 앱 비밀번호를 확인하세요. ({exc})") from exc
    except (smtplib.SMTPException, OSError) as exc:
        raise MailError(f"메일을 보내지 못했습니다. ({exc})") from exc
    return {
        "sender": address,
        "recipients": to,
        "naver_message_id": message.get("Message-ID") or "",
    }

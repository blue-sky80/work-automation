"""한국투자증권(KIS) Open API 브로커.

외부 패키지 없이 표준 라이브러리(``urllib``)만으로 동작한다.
REST 스펙(2024~2025 기준)을 따르며, 테스트에서는 ``transport`` 를 주입해
실제 네트워크 없이 검증한다.

엔드포인트
----------
* 실전 : https://openapi.koreainvestment.com:9443
* 모의 : https://openapivts.koreainvestment.com:29443

안전장치
--------
* 기본값은 모의투자(``is_paper=True``).
* 실전 모드는 ``allow_live=True`` 를 명시해야 생성된다(CLI ``--live``).
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from typing import Callable

from .base import Broker, BrokerAuthError, BrokerError, BrokerOrder

REAL_BASE_URL = "https://openapi.koreainvestment.com:9443"
PAPER_BASE_URL = "https://openapivts.koreainvestment.com:29443"

# (모의/실전, 매수/매도) → 거래 ID
ORDER_TR_IDS = {
    ("paper", "buy"): "VTTC0802U",
    ("paper", "sell"): "VTTC0801U",
    ("live", "buy"): "TTTC0802U",
    ("live", "sell"): "TTTC0801U",
}
BALANCE_TR_IDS = {"paper": "VTTC8434R", "live": "TTTC8434R"}
DAILY_CCLD_TR_IDS = {"paper": "VTTC8001R", "live": "TTTC8001R"}
CANCEL_TR_IDS = {"paper": "VTTC0803U", "live": "TTTC0803U"}

Transport = Callable[[str, str, dict, bytes | None], tuple[int, dict]]


def _urllib_transport(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, dict]:
    """기본 HTTP 전송(표준 라이브러리)."""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = response.read().decode("utf-8", errors="replace")
            return response.status, json.loads(payload) if payload else {}
    except urllib.error.HTTPError as error:  # 4xx/5xx 도 본문을 읽어 메시지를 살린다
        payload = error.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(payload) if payload else {}
        except json.JSONDecodeError:
            data = {"message": payload}
        return error.code, data
    except urllib.error.URLError as error:
        raise BrokerError(f"한국투자증권 API 연결 실패: {error.reason}") from error


class KISBroker(Broker):
    name = "kis"

    def __init__(
        self,
        app_key: str,
        app_secret: str,
        account_no: str,
        is_paper: bool = True,
        allow_live: bool = False,
        transport: Transport | None = None,
        base_url: str | None = None,
    ):
        if not app_key or not app_secret:
            raise BrokerAuthError("KIS 앱키(app_key)와 앱시크릿(app_secret)이 필요합니다.")
        if not account_no or "-" not in account_no:
            raise BrokerAuthError("계좌번호는 '12345678-01' 형식이어야 합니다.")
        if not is_paper and not allow_live:
            raise BrokerError(
                "실전투자 모드입니다. 실전 주문을 허용하려면 allow_live=True (CLI: --live)를 "
                "명시해야 합니다."
            )

        self.app_key = app_key
        self.app_secret = app_secret
        self._is_paper = bool(is_paper)
        canon, product = account_no.split("-", 1)
        self.cano = canon.strip()
        self.account_product_code = (product.strip() or "01")[:2]
        self.account_no = f"{self.cano}-{self.account_product_code}"
        self.transport: Transport = transport or _urllib_transport
        self.base_url = base_url or (PAPER_BASE_URL if self._is_paper else REAL_BASE_URL)

        self._token: str | None = None
        self._token_expires_at: float = 0.0
        self._hash_cache: dict[str, str] = {}

    # ------------------------------------------------------------------ 모드
    @property
    def mode(self) -> str:
        return "paper" if self._is_paper else "live"

    @property
    def is_paper(self) -> bool:
        return self._is_paper

    @classmethod
    def from_env(cls, allow_live: bool = False, env: dict | None = None) -> "KISBroker":
        """``.env``/환경변수에서 설정을 읽어 만든다."""
        source = env if env is not None else os.environ
        is_paper = str(source.get("KIS_IS_PAPER", "true")).lower() not in ("false", "0", "no", "n")
        return cls(
            app_key=source.get("KIS_APP_KEY", ""),
            app_secret=source.get("KIS_APP_SECRET", ""),
            account_no=source.get("KIS_ACCOUNT", ""),
            is_paper=is_paper,
            allow_live=allow_live,
        )

    # ------------------------------------------------------------------ 인증
    def ensure_token(self) -> str:
        """액세스 토큰을 발급/재사용한다(만료 60초 전 재발급)."""
        if self._token and time.time() < self._token_expires_at - 60:
            return self._token
        body = {
            "grant_type": "client_credentials",
            "appkey": self.app_key,
            "appsecret": self.app_secret,
        }
        status, data = self._send(
            "POST",
            "/oauth2/tokenP",
            headers={"content-type": "application/json; charset=utf-8"},
            body=body,
        )
        if status >= 400 or "access_token" not in data:
            raise BrokerAuthError(
                f"토큰 발급 실패(HTTP {status}): {data.get('error_description') or data.get('msg1') or data}"
            )
        self._token = str(data["access_token"])
        expires_in: object = data.get("expires_in", 86_400)
        try:
            self._token_expires_at = time.time() + float(expires_in)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            self._token_expires_at = time.time() + 86_400
        return self._token

    def _hashkey(self, body: dict) -> str:
        """주문 본문 해시키(위변조 방지). 본문이 같으면 캐시 재사용."""
        cache_key = json.dumps(body, sort_keys=True, ensure_ascii=False)
        if cache_key in self._hash_cache:
            return self._hash_cache[cache_key]
        status, data = self._send(
            "POST",
            "/uapi/hashkey",
            headers={
                "content-type": "application/json; charset=utf-8",
                "appkey": self.app_key,
                "appsecret": self.app_secret,
            },
            body={"input": body},
        )
        hash_value = data.get("HASH") or data.get("hash")
        if status >= 400 or not hash_value:
            raise BrokerError(f"해시키 발급 실패(HTTP {status}): {data}")
        self._hash_cache[cache_key] = str(hash_value)
        return str(hash_value)

    # ------------------------------------------------------------------ HTTP
    def _send(self, method: str, path: str, headers: dict, body: dict | None) -> tuple[int, dict]:
        payload = json.dumps(body).encode("utf-8") if body is not None else None
        return self.transport(method, self.base_url + path, dict(headers), payload)

    def _request(
        self,
        method: str,
        path: str,
        params: dict | None = None,
        body: dict | None = None,
        tr_id: str | None = None,
        extra_headers: dict | None = None,
        auth: bool = True,
    ) -> dict:
        headers = {
            "content-type": "application/json; charset=utf-8",
            "accept": "application/json",
        }
        if auth:
            headers["authorization"] = f"Bearer {self.ensure_token()}"
        if tr_id:
            headers["tr_id"] = tr_id
        if extra_headers:
            headers.update(extra_headers)

        url = path
        if params:
            url = f"{path}?{urllib.parse.urlencode(params)}"
        status, data = self._send(method, url, headers=headers, body=body)

        if status >= 400:
            message = data.get("msg1") or data.get("error_description") or data.get("message") or data
            raise BrokerError(f"KIS 요청 실패(HTTP {status}, {tr_id}): {message}")
        if str(data.get("rt_cd", "0")) != "0":
            raise BrokerError(f"KIS 오류({data.get('msg_cd')}): {data.get('msg1')}")
        return data

    # ------------------------------------------------------------------ 시세
    def get_price(self, symbol: str) -> float:
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/quotations/inquire-price",
            params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": symbol},
            tr_id="FHKST01010100",
        )
        output = data.get("output") or {}
        price = output.get("stck_prpr")
        if price in (None, ""):
            raise BrokerError(f"{symbol} 현재가를 응답에서 찾지 못했습니다: {output}")
        return float(str(price).replace(",", ""))

    # ------------------------------------------------------------------ 주문
    def place_order(
        self,
        symbol: str,
        side: str,
        quantity: int,
        price: float | None = None,
        market_order: bool | None = None,
    ) -> BrokerOrder:
        """지정가/시장가 주문.

        Args:
            price: 지정가. ``None`` 이면 시장가(ORD_DVSN="01").
            market_order: 강제로 시장가로 보낼 때 True.
        """
        if side not in ("buy", "sell"):
            raise BrokerError(f"주문 방향이 올바르지 않습니다: {side}")
        quantity = int(quantity)
        if quantity <= 0:
            raise BrokerError("주문 수량은 1 이상이어야 합니다.")

        use_market = market_order is True or price is None
        order_body = {
            "CANO": self.cano,
            "ACNT_PRDT_CD": self.account_product_code,
            "PDNO": symbol,
            "ORD_DVSN": "01" if use_market else "00",
            "ORD_QTY": str(quantity),
            "ORD_UNPR": "0" if use_market else str(int(round(float(price)))),
        }
        hashkey = self._hashkey(order_body)
        data = self._request(
            "POST",
            "/uapi/domestic-stock/v1/trading/order-cash",
            body=order_body,
            tr_id=ORDER_TR_IDS[(self.mode, side)],
            extra_headers={"hashkey": hashkey},
        )
        output = data.get("output") or {}
        order_id = str(output.get("ODNO") or output.get("odno") or "")
        return BrokerOrder(
            order_id=order_id,
            symbol=symbol,
            side=side,
            quantity=quantity,
            price=None if use_market else float(price),
            status="open",
            message=str(data.get("msg1", "")),
            raw=data,
        )

    def cancel_order(self, order_id: str) -> BrokerOrder:
        body = {
            "CANO": self.cano,
            "ACNT_PRDT_CD": self.account_product_code,
            "KRX_FWDG_ORD_ORGNO": "",
            "ORGN_ODNO": order_id,
            "ORD_DVSN": "00",
            "RVSE_CNCL_DVSN_CD": "02",  # 02 = 취소
            "ORD_QTY": "0",
            "ORD_UNPR": "0",
            "QTY_ALL_ORD_YN": "Y",
        }
        data = self._request(
            "POST",
            "/uapi/domestic-stock/v1/trading/order-rvsecncl",
            body=body,
            tr_id=CANCEL_TR_IDS[self.mode],
        )
        return BrokerOrder(
            order_id=order_id,
            symbol="",
            side="",
            quantity=0,
            status="canceled",
            message=str(data.get("msg1", "취소 요청")),
            raw=data,
        )

    def get_order(self, order_id: str, symbol: str = "") -> BrokerOrder:
        today = date.today().strftime("%Y%m%d")
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/trading/inquire-daily-ccld",
            params={
                "CANO": self.cano,
                "ACNT_PRDT_CD": self.account_product_code,
                "INQR_STRT_DT": today,
                "INQR_END_DT": today,
                "SLL_BUY_DVSN_CD": "00",
                "INQR_DVSN": "00",
                "PDNO": symbol,
                "CCLD_DVSN": "00",
                "ORD_GNO_BRNO": "",
                "ODNO": order_id,
                "INQR_DVSN_3": "00",
                "INQR_DVSN_1": "",
                "CTX_AREA_FK100": "",
                "CTX_AREA_NK100": "",
            },
            tr_id=DAILY_CCLD_TR_IDS[self.mode],
        )
        rows = data.get("output1") or []
        row = next((item for item in rows if str(item.get("odno")) == str(order_id)), None)
        if row is None:
            return BrokerOrder(
                order_id=order_id, symbol=symbol, side="", quantity=0,
                status="open", message="체결 내역에서 아직 조회되지 않음",
            )

        ordered = int(float(row.get("ord_qty", 0) or 0))
        filled = int(float(row.get("tot_ccld_qty", 0) or 0))
        average = float(row.get("avg_prvs", 0) or 0)
        canceled = str(row.get("cncl_yn", "N")).upper() == "Y"
        rejected = str(row.get("rjct_qty", "0") or "0") not in ("", "0", "0.0")
        if canceled:
            status = "canceled"
        elif ordered > 0 and filled >= ordered:
            status = "filled"
        elif rejected and filled == 0:
            status = "rejected"
        else:
            status = "open"
        return BrokerOrder(
            order_id=order_id,
            symbol=str(row.get("pdno", symbol)),
            side="buy" if str(row.get("sll_buy_dvsn_cd")) == "02" else "sell",
            quantity=ordered,
            filled_quantity=filled,
            average_fill_price=average,
            status=status,
            message=str(row.get("ord_dvsn_name", "")),
            raw=row,
        )

    # ------------------------------------------------------------------ 잔고
    def get_balance(self) -> dict:
        data = self._request(
            "GET",
            "/uapi/domestic-stock/v1/trading/inquire-balance",
            params={
                "CANO": self.cano,
                "ACNT_PRDT_CD": self.account_product_code,
                "AFHR_FLPR_YN": "N",
                "OFL_YN": "",
                "INQR_DVSN": "02",
                "UNPR_DVSN": "01",
                "FUND_STTL_ICLD_YN": "N",
                "FNCG_AMT_AUTO_RDPT_YN": "N",
                "PRCS_DVSN": "01",
                "CTX_AREA_FK100": "",
                "CTX_AREA_NK100": "",
            },
            tr_id=BALANCE_TR_IDS[self.mode],
        )
        summary = (data.get("output2") or [{}])[0]
        holdings = []
        for row in data.get("output1") or []:
            quantity = int(float(row.get("hldg_qty", 0) or 0))
            if quantity <= 0:
                continue
            holdings.append(
                {
                    "symbol": row.get("pdno", ""),
                    "name": row.get("prdt_name", ""),
                    "quantity": quantity,
                    "average_price": float(row.get("pchs_avg_pric", 0) or 0),
                    "current_price": float(row.get("prpr", 0) or 0),
                    "profit_pct": float(row.get("evlu_pfls_rt", 0) or 0),
                }
            )
        return {
            "cash": float(summary.get("dnca_tot_amt", 0) or 0),
            "total_equity": float(summary.get("tot_evlu_amt", 0) or 0),
            "holdings": holdings,
        }

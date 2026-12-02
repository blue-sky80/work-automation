"""데이터 저장소: 거래처·제품·견적(버전)·스케줄·설정."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime
from email.utils import getaddresses
from typing import Any

from . import diff, scheduling

SUPPLIER_DEFAULTS = {
    "supplier_name": "",
    "supplier_business_no": "",
    "supplier_ceo": "",
    "supplier_address": "",
    "supplier_phone": "",
    "supplier_email": "",
    "supplier_bank": "",
    "supplier_note": "",
}

PRODUCT_CATEGORIES = ("사무용품", "생활/텀블러", "가방/에코백", "디지털", "기타")

CLIENT_SNAPSHOT_FIELDS = (
    "name",
    "business_no",
    "ceo_name",
    "manager_name",
    "phone",
    "email",
    "address",
)


class NotFound(LookupError):
    """대상을 찾지 못했습니다."""


class Conflict(RuntimeError):
    """다른 데이터가 연결되어 있어 처리할 수 없습니다."""


def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_text() -> str:
    return date.today().isoformat()


def _like(value: str) -> str:
    return f"%{value.strip()}%"


# ---------------------------------------------------------------------------
# 거래처
# ---------------------------------------------------------------------------


def list_clients(db: sqlite3.Connection, q: str = "") -> list[dict]:
    sql = """
        SELECT c.*,
               (SELECT COUNT(*) FROM quotes q WHERE q.client_id = c.id) AS quote_count
        FROM clients c
    """
    params: list[Any] = []
    if q.strip():
        sql += """
            WHERE c.name LIKE ? OR c.business_no LIKE ? OR c.manager_name LIKE ?
               OR c.phone LIKE ? OR c.email LIKE ?
        """
        params = [_like(q)] * 5
    sql += " ORDER BY c.name ASC, c.id ASC"
    return [dict(row) for row in db.execute(sql, params)]


def get_client(db: sqlite3.Connection, client_id: int) -> dict:
    row = db.execute(
        """
        SELECT c.*, (SELECT COUNT(*) FROM quotes q WHERE q.client_id = c.id) AS quote_count
        FROM clients c WHERE c.id = ?
        """,
        (client_id,),
    ).fetchone()
    if row is None:
        raise NotFound("거래처를 찾을 수 없습니다.")
    return dict(row)


def create_client(db: sqlite3.Connection, data: dict) -> int:
    stamp = now_text()
    cur = db.execute(
        """
        INSERT INTO clients
            (name, business_no, ceo_name, manager_name, phone, email, address, memo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["name"],
            data.get("business_no", ""),
            data.get("ceo_name", ""),
            data.get("manager_name", ""),
            data.get("phone", ""),
            data.get("email", ""),
            data.get("address", ""),
            data.get("memo", ""),
            stamp,
            stamp,
        ),
    )
    db.commit()
    return int(cur.lastrowid)


def update_client(db: sqlite3.Connection, client_id: int, data: dict) -> dict:
    get_client(db, client_id)
    db.execute(
        """
        UPDATE clients SET name = ?, business_no = ?, ceo_name = ?, manager_name = ?,
               phone = ?, email = ?, address = ?, memo = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            data["name"],
            data.get("business_no", ""),
            data.get("ceo_name", ""),
            data.get("manager_name", ""),
            data.get("phone", ""),
            data.get("email", ""),
            data.get("address", ""),
            data.get("memo", ""),
            now_text(),
            client_id,
        ),
    )
    db.commit()
    return get_client(db, client_id)


def delete_client(db: sqlite3.Connection, client_id: int) -> None:
    get_client(db, client_id)
    count = db.execute("SELECT COUNT(*) FROM quotes WHERE client_id = ?", (client_id,)).fetchone()[0]
    if count:
        raise Conflict(f"견적서 {count}건이 연결되어 있어 거래처를 삭제할 수 없습니다. 견적서를 먼저 정리하세요.")
    db.execute("DELETE FROM clients WHERE id = ?", (client_id,))
    db.commit()


def client_snapshot(client: dict) -> dict:
    return {key: client.get(key, "") or "" for key in CLIENT_SNAPSHOT_FIELDS}


# ---------------------------------------------------------------------------
# 거래처 담당자 (복수 담당자)
# ---------------------------------------------------------------------------


def _contact_row(db: sqlite3.Connection, contact_id: int) -> dict:
    row = db.execute("SELECT * FROM client_contacts WHERE id = ?", (contact_id,)).fetchone()
    if row is None:
        raise NotFound("담당자를 찾을 수 없습니다.")
    return dict(row)


def get_contact(db: sqlite3.Connection, contact_id: int) -> dict:
    return _contact_row(db, contact_id)


def list_contacts(db: sqlite3.Connection, client_id: int) -> list[dict]:
    rows = db.execute(
        """
        SELECT * FROM client_contacts WHERE client_id = ?
        ORDER BY is_primary DESC, name ASC, id ASC
        """,
        (client_id,),
    )
    return [dict(row) for row in rows]


def ensure_legacy_contact(db: sqlite3.Connection, client: dict) -> list[dict]:
    """기존 거래처의 단일 담당자 정보를 첫 담당자(대표)로 옮겨 호환성을 유지합니다."""
    rows = list_contacts(db, client["id"])
    if rows:
        return rows
    if not any(client.get(key) for key in ("manager_name", "email", "phone")):
        return []
    stamp = now_text()
    db.execute(
        """
        INSERT INTO client_contacts
            (client_id, name, role, phone, email, memo, is_primary, created_at, updated_at)
        VALUES (?, ?, '', ?, ?, '', 1, ?, ?)
        """,
        (
            client["id"],
            client.get("manager_name") or "대표 담당자",
            client.get("phone", ""),
            client.get("email", ""),
            stamp,
            stamp,
        ),
    )
    db.commit()
    return list_contacts(db, client["id"])


def contacts_for_client(db: sqlite3.Connection, client_id: int) -> list[dict]:
    return ensure_legacy_contact(db, get_client(db, client_id))


def all_contacts(db: sqlite3.Connection) -> list[dict]:
    """모든 거래처의 담당자(기존 거래처 정보도 담당자로 옮겨 둠)."""
    for client in list_clients(db):
        ensure_legacy_contact(db, client)
    rows = db.execute(
        """
        SELECT ct.*, c.name AS client_name
        FROM client_contacts ct JOIN clients c ON c.id = ct.client_id
        ORDER BY c.name ASC, ct.is_primary DESC, ct.name ASC, ct.id ASC
        """
    )
    return [dict(row) for row in rows]


def _sync_client_primary(db: sqlite3.Connection, client_id: int) -> None:
    """대표 담당자를 기존 clients 단일 담당자 칸에도 반영합니다."""
    row = db.execute(
        """
        SELECT * FROM client_contacts WHERE client_id = ?
        ORDER BY is_primary DESC, id ASC LIMIT 1
        """,
        (client_id,),
    ).fetchone()
    if row is None:
        return
    db.execute(
        "UPDATE clients SET manager_name = ?, phone = ?, email = ?, updated_at = ? WHERE id = ?",
        (row["name"], row["phone"], row["email"], now_text(), client_id),
    )


def create_contact(db: sqlite3.Connection, client_id: int, data: dict) -> dict:
    get_client(db, client_id)
    has_primary = db.execute(
        "SELECT 1 FROM client_contacts WHERE client_id = ? AND is_primary = 1", (client_id,)
    ).fetchone()
    is_primary = bool(data.get("is_primary")) or not has_primary
    if is_primary:
        db.execute("UPDATE client_contacts SET is_primary = 0 WHERE client_id = ?", (client_id,))
    stamp = now_text()
    cur = db.execute(
        """
        INSERT INTO client_contacts
            (client_id, name, role, phone, email, memo, is_primary, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            client_id,
            data["name"],
            data.get("role", ""),
            data.get("phone", ""),
            data.get("email", ""),
            data.get("memo", ""),
            1 if is_primary else 0,
            stamp,
            stamp,
        ),
    )
    _sync_client_primary(db, client_id)
    db.commit()
    return _contact_row(db, int(cur.lastrowid))


def update_contact(db: sqlite3.Connection, contact_id: int, data: dict) -> dict:
    contact = _contact_row(db, contact_id)
    requested = data.get("is_primary")
    is_primary = bool(contact["is_primary"]) if requested is None else bool(requested)
    if is_primary:
        db.execute(
            "UPDATE client_contacts SET is_primary = 0 WHERE client_id = ? AND id <> ?",
            (contact["client_id"], contact_id),
        )
    db.execute(
        """
        UPDATE client_contacts SET name = ?, role = ?, phone = ?, email = ?, memo = ?,
               is_primary = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            data["name"],
            data.get("role", ""),
            data.get("phone", ""),
            data.get("email", ""),
            data.get("memo", ""),
            1 if is_primary else 0,
            now_text(),
            contact_id,
        ),
    )
    _sync_client_primary(db, contact["client_id"])
    db.commit()
    return _contact_row(db, contact_id)


def set_primary_contact(db: sqlite3.Connection, contact_id: int) -> dict:
    contact = _contact_row(db, contact_id)
    db.execute("UPDATE client_contacts SET is_primary = (id = ?) WHERE client_id = ?", (contact_id, contact["client_id"]))
    _sync_client_primary(db, contact["client_id"])
    db.commit()
    return _contact_row(db, contact_id)


def delete_contact(db: sqlite3.Connection, contact_id: int) -> None:
    contact = _contact_row(db, contact_id)
    db.execute("DELETE FROM client_contacts WHERE id = ?", (contact_id,))
    if contact["is_primary"]:
        db.execute(
            "UPDATE client_contacts SET is_primary = 1 WHERE id = (SELECT id FROM client_contacts WHERE client_id = ? ORDER BY id LIMIT 1)",
            (contact["client_id"],),
        )
    _sync_client_primary(db, contact["client_id"])
    db.commit()


def resolve_quote_contact(
    db: sqlite3.Connection, client_id: int, contact_id: int | None = None
) -> dict | None:
    """견적·제안서 수신 담당자: 지정한 담당자, 없으면 대표 담당자."""
    if contact_id:
        try:
            contact = _contact_row(db, int(contact_id))
        except (NotFound, TypeError, ValueError):
            contact = None
        if contact and contact["client_id"] == client_id:
            return contact
    ensure_legacy_contact(db, get_client(db, client_id))
    row = db.execute(
        """
        SELECT * FROM client_contacts WHERE client_id = ?
        ORDER BY is_primary DESC, id ASC LIMIT 1
        """,
        (client_id,),
    ).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------------------
# 제품
# ---------------------------------------------------------------------------


def _product(row: sqlite3.Row | dict) -> dict:
    data = dict(row)
    raw = data.get("print_methods") or ""
    data["print_methods"] = [part.strip() for part in str(raw).split(",") if part.strip()]
    data["print_methods_text"] = ", ".join(data["print_methods"])
    return data


def list_products(db: sqlite3.Connection, q: str = "", category: str = "") -> list[dict]:
    sql = "SELECT * FROM products WHERE 1 = 1"
    params: list[Any] = []
    if q.strip():
        sql += " AND (name LIKE ? OR spec LIKE ? OR colors LIKE ? OR note LIKE ? OR category LIKE ?)"
        params += [_like(q)] * 5
    if category.strip():
        sql += " AND category = ?"
        params.append(category)
    sql += " ORDER BY category ASC, name ASC, id ASC"
    return [_product(row) for row in db.execute(sql, params)]


def get_product(db: sqlite3.Connection, product_id: int) -> dict:
    row = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if row is None:
        raise NotFound("제품을 찾을 수 없습니다.")
    return _product(row)


def create_product(db: sqlite3.Connection, data: dict) -> int:
    stamp = now_text()
    cur = db.execute(
        """
        INSERT INTO products
            (name, category, spec, colors, moq, base_price, print_methods, plate_cost,
             lead_days, note, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["name"],
            data.get("category", "기타"),
            data.get("spec", ""),
            data.get("colors", ""),
            data.get("moq", 1),
            data.get("base_price", 0),
            ", ".join(data.get("print_methods") or []),
            data.get("plate_cost", 0),
            data.get("lead_days", 7),
            data.get("note", ""),
            stamp,
            stamp,
        ),
    )
    db.commit()
    return int(cur.lastrowid)


def update_product(db: sqlite3.Connection, product_id: int, data: dict) -> dict:
    get_product(db, product_id)
    db.execute(
        """
        UPDATE products SET name = ?, category = ?, spec = ?, colors = ?, moq = ?,
               base_price = ?, print_methods = ?, plate_cost = ?, lead_days = ?,
               note = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            data["name"],
            data.get("category", "기타"),
            data.get("spec", ""),
            data.get("colors", ""),
            data.get("moq", 1),
            data.get("base_price", 0),
            ", ".join(data.get("print_methods") or []),
            data.get("plate_cost", 0),
            data.get("lead_days", 7),
            data.get("note", ""),
            now_text(),
            product_id,
        ),
    )
    db.commit()
    return get_product(db, product_id)


def delete_product(db: sqlite3.Connection, product_id: int) -> None:
    get_product(db, product_id)
    db.execute("DELETE FROM products WHERE id = ?", (product_id,))
    db.commit()


# ---------------------------------------------------------------------------
# 견적서·버전
# ---------------------------------------------------------------------------


def _quote_row(db: sqlite3.Connection, quote_id: int) -> dict:
    row = db.execute(
        "SELECT q.*, c.name AS client_name FROM quotes q JOIN clients c ON c.id = q.client_id WHERE q.id = ?",
        (quote_id,),
    ).fetchone()
    if row is None:
        raise NotFound("견적서를 찾을 수 없습니다.")
    return dict(row)


def next_quote_no(db: sqlite3.Connection, quote_date: str | None = None) -> str:
    day = (quote_date or today_text()).replace("-", "")
    prefix = f"PQ-{day}-"
    row = db.execute(
        "SELECT quote_no FROM quotes WHERE quote_no LIKE ? ORDER BY quote_no DESC LIMIT 1",
        (prefix + "%",),
    ).fetchone()
    sequence = 1
    if row:
        tail = str(row["quote_no"]).rsplit("-", 1)[-1]
        if tail.isdigit():
            sequence = int(tail) + 1
    return f"{prefix}{sequence:03d}"


def _insert_version(
    db: sqlite3.Connection,
    quote_id: int,
    version: int,
    data: dict,
    snapshot: dict,
    change_note: str,
    contact: dict | None = None,
) -> int:
    cur = db.execute(
        """
        INSERT INTO quote_versions
            (quote_id, version, change_note, quote_date, valid_until, manager_name, status,
             memo, client_snapshot, contact_id, contact_name, contact_email,
             supply_total, vat_total, grand_total, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            quote_id,
            version,
            change_note,
            data.get("quote_date") or today_text(),
            data.get("valid_until", ""),
            data.get("manager_name", ""),
            data.get("status", "작성중"),
            data.get("memo", ""),
            json.dumps(snapshot, ensure_ascii=False),
            contact["id"] if contact else None,
            contact["name"] if contact else "",
            contact["email"] if contact else "",
            data.get("supply_total", 0),
            data.get("vat_total", 0),
            data.get("grand_total", 0),
            now_text(),
        ),
    )
    version_id = int(cur.lastrowid)
    for item in data.get("items", []):
        db.execute(
            """
            INSERT INTO quote_items
                (version_id, line_no, name, spec, print_method, quantity, unit_price, supply_amount, note)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                version_id,
                item.get("line_no", 0),
                item.get("name", ""),
                item.get("spec", ""),
                item.get("print_method", ""),
                item.get("quantity", 0),
                item.get("unit_price", 0),
                item.get("supply_amount", 0),
                item.get("note", ""),
            ),
        )
    for extra in data.get("extras", []):
        db.execute(
            """
            INSERT INTO quote_extras (version_id, line_no, label, amount, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                version_id,
                extra.get("line_no", 0),
                extra.get("label", ""),
                extra.get("amount", 0),
                extra.get("note", ""),
            ),
        )
    return version_id


def create_quote(db: sqlite3.Connection, data: dict, change_note: str = "최초 작성") -> int:
    client = get_client(db, data["client_id"])
    stamp = now_text()
    quote_id = 0
    for _attempt in range(5):
        quote_no = next_quote_no(db, data.get("quote_date"))
        try:
            cur = db.execute(
                """
                INSERT INTO quotes (quote_no, client_id, status, current_version, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?)
                """,
                (quote_no, client["id"], data.get("status", "작성중"), stamp, stamp),
            )
            quote_id = int(cur.lastrowid)
            break
        except sqlite3.IntegrityError:
            continue
    else:  # pragma: no cover - 자동 채번 충돌이 반복되는 극단적 경우
        raise Conflict("견적번호를 생성하지 못했습니다. 다시 시도해 주세요.")

    contact = resolve_quote_contact(db, client["id"], data.get("contact_id"))
    _insert_version(db, quote_id, 1, data, client_snapshot(client), change_note, contact)
    db.commit()
    return quote_id


def add_version(
    db: sqlite3.Connection,
    quote_id: int,
    data: dict,
    change_note: str = "",
) -> int:
    quote = _quote_row(db, quote_id)
    client = get_client(db, data["client_id"])
    version = int(quote["current_version"]) + 1
    contact = resolve_quote_contact(db, client["id"], data.get("contact_id"))
    _insert_version(
        db, quote_id, version, data, client_snapshot(client), change_note.strip(), contact
    )
    db.execute(
        "UPDATE quotes SET current_version = ?, client_id = ?, status = ?, updated_at = ? WHERE id = ?",
        (version, client["id"], data.get("status", "작성중"), now_text(), quote_id),
    )
    db.commit()
    return version


def restore_version(
    db: sqlite3.Connection,
    quote_id: int,
    version: int,
    change_note: str | None = None,
) -> int:
    source = get_version(db, quote_id, version)
    data = {
        "client_id": source["client"].get("id") or source["_quote_client_id"],
        "contact_id": source.get("contact_id"),
        "quote_date": source["quote_date"],
        "valid_until": source["valid_until"],
        "manager_name": source["manager_name"],
        "status": source["status"],
        "memo": source["memo"],
        "items": [
            {
                "name": item["name"],
                "spec": item["spec"],
                "print_method": item["print_method"],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "note": item["note"],
            }
            for item in source["items"]
        ],
        "extras": [
            {"label": extra["label"], "amount": extra["amount"], "note": extra["note"]}
            for extra in source["extras"]
        ],
        "supply_total": source["supply_total"],
        "vat_total": source["vat_total"],
        "grand_total": source["grand_total"],
    }
    note = (change_note or "").strip() or f"v{version} 내용으로 복원"
    return add_version(db, quote_id, data, note)


def get_version(db: sqlite3.Connection, quote_id: int, version: int) -> dict:
    _quote_row(db, quote_id)
    row = db.execute(
        "SELECT * FROM quote_versions WHERE quote_id = ? AND version = ?",
        (quote_id, version),
    ).fetchone()
    if row is None:
        raise NotFound(f"v{version} 버전을 찾을 수 없습니다.")
    data = dict(row)
    data["client"] = json.loads(data.pop("client_snapshot") or "{}")
    data["items"] = [
        dict(item)
        for item in db.execute(
            "SELECT * FROM quote_items WHERE version_id = ? ORDER BY line_no, id", (data["id"],)
        )
    ]
    data["extras"] = [
        dict(extra)
        for extra in db.execute(
            "SELECT * FROM quote_extras WHERE version_id = ? ORDER BY line_no, id", (data["id"],)
        )
    ]
    quote = _quote_row(db, quote_id)
    data["_quote_client_id"] = quote["client_id"]
    return data


def list_versions(db: sqlite3.Connection, quote_id: int) -> list[dict]:
    _quote_row(db, quote_id)
    rows = db.execute(
        "SELECT * FROM quote_versions WHERE quote_id = ? ORDER BY version ASC", (quote_id,)
    )
    return [dict(row) for row in rows]


def get_quote(db: sqlite3.Connection, quote_id: int) -> dict:
    quote = _quote_row(db, quote_id)
    quote["current"] = get_version(db, quote_id, quote["current_version"])
    quote["client"] = get_client(db, quote["client_id"])
    return quote


def list_quotes(
    db: sqlite3.Connection,
    q: str = "",
    status: str = "",
    client_id: int | None = None,
    limit: int | None = None,
) -> list[dict]:
    sql = """
        SELECT q.id, q.quote_no, q.client_id, q.current_version, q.created_at, q.updated_at,
               c.name AS client_name, c.manager_name AS client_manager,
               v.quote_date, v.valid_until, v.manager_name, v.status,
               v.supply_total, v.vat_total, v.grand_total
        FROM quotes q
        JOIN clients c ON c.id = q.client_id
        LEFT JOIN quote_versions v ON v.quote_id = q.id AND v.version = q.current_version
        WHERE 1 = 1
    """
    params: list[Any] = []
    if q.strip():
        sql += " AND (q.quote_no LIKE ? OR c.name LIKE ? OR v.manager_name LIKE ?)"
        params += [_like(q)] * 3
    if status.strip():
        sql += " AND v.status = ?"
        params.append(status)
    if client_id:
        sql += " AND q.client_id = ?"
        params.append(int(client_id))
    sql += " ORDER BY COALESCE(v.quote_date, substr(q.created_at, 1, 10)) DESC, q.id DESC"
    if limit:
        sql += " LIMIT ?"
        params.append(int(limit))
    return [dict(row) for row in db.execute(sql, params)]


def delete_quote(db: sqlite3.Connection, quote_id: int) -> str:
    quote = _quote_row(db, quote_id)
    db.execute(
        "DELETE FROM quote_items WHERE version_id IN (SELECT id FROM quote_versions WHERE quote_id = ?)",
        (quote_id,),
    )
    db.execute(
        "DELETE FROM quote_extras WHERE version_id IN (SELECT id FROM quote_versions WHERE quote_id = ?)",
        (quote_id,),
    )
    db.execute("DELETE FROM quote_versions WHERE quote_id = ?", (quote_id,))
    db.execute("DELETE FROM quotes WHERE id = ?", (quote_id,))
    db.commit()
    return str(quote["quote_no"])


def compare_quote_versions(db: sqlite3.Connection, quote_id: int, v1: int, v2: int) -> dict:
    before = get_version(db, quote_id, v1)
    after = get_version(db, quote_id, v2)
    return diff.compare_versions(before, after)


# ---------------------------------------------------------------------------
# 스케줄
# ---------------------------------------------------------------------------


def _schedule_row(db: sqlite3.Connection, schedule_id: int) -> dict:
    row = db.execute(
        """
        SELECT s.*, c.name AS client_name, q.quote_no AS quote_no
        FROM schedules s
        LEFT JOIN clients c ON c.id = s.client_id
        LEFT JOIN quotes q ON q.id = s.quote_id
        WHERE s.id = ?
        """,
        (schedule_id,),
    ).fetchone()
    if row is None:
        raise NotFound("일정을 찾을 수 없습니다.")
    return dict(row)


def get_schedule(db: sqlite3.Connection, schedule_id: int) -> dict:
    return scheduling.decorate(_schedule_row(db, schedule_id))


def list_schedules(
    db: sqlite3.Connection,
    scope: str = "all",
    q: str = "",
    status: str = "",
    client_id: int | None = None,
    today: date | None = None,
) -> list[dict]:
    sql = """
        SELECT s.*, c.name AS client_name, q.quote_no AS quote_no
        FROM schedules s
        LEFT JOIN clients c ON c.id = s.client_id
        LEFT JOIN quotes q ON q.id = s.quote_id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if q.strip():
        sql += " AND (s.title LIKE ? OR s.manager_name LIKE ? OR s.memo LIKE ? OR c.name LIKE ?)"
        params += [_like(q)] * 4
    if status.strip():
        sql += " AND s.status = ?"
        params.append(status)
    if client_id:
        sql += " AND s.client_id = ?"
        params.append(int(client_id))
    rows = [dict(row) for row in db.execute(sql, params)]
    rows = [scheduling.decorate(row, today) for row in rows]
    rows = scheduling.filter_schedules(rows, scope, today)
    return scheduling.sort_schedules(rows)


def create_schedule(db: sqlite3.Connection, data: dict) -> int:
    stamp = now_text()
    cur = db.execute(
        """
        INSERT INTO schedules
            (title, client_id, quote_id, stage, start_date, due_date, status,
             manager_name, memo, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            data["title"],
            data.get("client_id"),
            data.get("quote_id"),
            data.get("stage", "시안확인"),
            data.get("start_date", ""),
            data.get("due_date", ""),
            data.get("status", "예정"),
            data.get("manager_name", ""),
            data.get("memo", ""),
            stamp,
            stamp,
        ),
    )
    db.commit()
    return int(cur.lastrowid)


def update_schedule(db: sqlite3.Connection, schedule_id: int, data: dict) -> dict:
    _schedule_row(db, schedule_id)
    db.execute(
        """
        UPDATE schedules SET title = ?, client_id = ?, quote_id = ?, stage = ?, start_date = ?,
               due_date = ?, status = ?, manager_name = ?, memo = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            data["title"],
            data.get("client_id"),
            data.get("quote_id"),
            data.get("stage", "시안확인"),
            data.get("start_date", ""),
            data.get("due_date", ""),
            data.get("status", "예정"),
            data.get("manager_name", ""),
            data.get("memo", ""),
            now_text(),
            schedule_id,
        ),
    )
    db.commit()
    return get_schedule(db, schedule_id)


def update_schedule_status(db: sqlite3.Connection, schedule_id: int, status: str) -> dict:
    _schedule_row(db, schedule_id)
    db.execute(
        "UPDATE schedules SET status = ?, updated_at = ? WHERE id = ?",
        (status, now_text(), schedule_id),
    )
    db.commit()
    return get_schedule(db, schedule_id)


def delete_schedule(db: sqlite3.Connection, schedule_id: int) -> None:
    _schedule_row(db, schedule_id)
    db.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
    db.commit()


# ---------------------------------------------------------------------------
# 설정·통계
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# 메일 기록 (읽기 전용: 수정·삭제 기능 없음)
# ---------------------------------------------------------------------------


def _address_list(value: str) -> list[str]:
    """'이름 <메일>' 형태에서 메일 주소만 꺼냅니다."""
    text = str(value or "")
    parts = [address.strip().lower() for _name, address in getaddresses([text]) if address]
    if not parts:
        parts = [part.strip().lower() for part in re.split(r"[,;]", text) if part.strip()]
    return parts


def match_client_contact(db: sqlite3.Connection, *addresses: str) -> tuple[int | None, int | None]:
    """메일 주소로 거래처·담당자를 찾습니다(담당자 주소 우선)."""
    for address in addresses:
        for candidate in _address_list(address):
            row = db.execute(
                "SELECT id, client_id FROM client_contacts WHERE lower(email) = ? ORDER BY is_primary DESC, id LIMIT 1",
                (candidate,),
            ).fetchone()
            if row:
                return row["client_id"], row["id"]
            row = db.execute(
                "SELECT id FROM clients WHERE lower(email) = ? LIMIT 1", (candidate,)
            ).fetchone()
            if row:
                contacts = list_contacts(db, row["id"])
                return row["id"], contacts[0]["id"] if contacts else None
    return None, None


def record_email(db: sqlite3.Connection, data: dict) -> tuple[int, bool]:
    """메일 한 통을 저장합니다. 같은 네이버 메시지 ID는 다시 넣지 않습니다."""
    message_id = str(data.get("naver_message_id") or "").strip()
    if message_id:
        existing = db.execute(
            "SELECT id FROM emails WHERE naver_message_id = ?", (message_id,)
        ).fetchone()
        if existing:
            return int(existing["id"]), False
    client_id = data.get("client_id")
    contact_id = data.get("contact_id")
    if not client_id:
        matched_client, matched_contact = match_client_contact(
            db, data.get("sender", ""), data.get("recipients", "")
        )
        client_id = client_id or matched_client
        contact_id = contact_id or matched_contact
    attachments = data.get("attachments") or []
    cur = db.execute(
        """
        INSERT INTO emails
            (client_id, contact_id, direction, sender, recipients, subject, body, sent_at,
             folder, naver_message_id, attachments, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            client_id,
            contact_id,
            data.get("direction") or "received",
            data.get("sender", ""),
            data.get("recipients", ""),
            data.get("subject", ""),
            data.get("body", ""),
            data.get("sent_at", ""),
            data.get("folder", ""),
            message_id or None,
            json.dumps(attachments, ensure_ascii=False),
            now_text(),
        ),
    )
    db.commit()
    return int(cur.lastrowid), True


def _email_dict(row: sqlite3.Row | dict) -> dict:
    data = dict(row)
    try:
        data["attachments"] = json.loads(data.get("attachments") or "[]")
    except (TypeError, ValueError):
        data["attachments"] = []
    return data


def list_emails(
    db: sqlite3.Connection,
    client_id: int | None = None,
    contact_id: int | None = None,
    direction: str = "",
    q: str = "",
    limit: int = 200,
) -> list[dict]:
    sql = """
        SELECT e.*, c.name AS client_name, ct.name AS contact_name
        FROM emails e
        LEFT JOIN clients c ON c.id = e.client_id
        LEFT JOIN client_contacts ct ON ct.id = e.contact_id
        WHERE 1 = 1
    """
    params: list[Any] = []
    if client_id:
        sql += " AND e.client_id = ?"
        params.append(int(client_id))
    if contact_id:
        sql += " AND e.contact_id = ?"
        params.append(int(contact_id))
    if direction in ("received", "sent"):
        sql += " AND e.direction = ?"
        params.append(direction)
    if q.strip():
        sql += " AND (e.subject LIKE ? OR e.sender LIKE ? OR e.recipients LIKE ? OR e.body LIKE ? OR c.name LIKE ?)"
        params += [_like(q)] * 5
    sql += " ORDER BY COALESCE(NULLIF(e.sent_at, ''), e.created_at) DESC, e.id DESC LIMIT ?"
    params.append(int(limit))
    rows = [_email_dict(row) for row in db.execute(sql, params)]
    for row in rows:
        row["preview"] = " ".join(str(row.get("body") or "").split())[:120]
    return rows


def get_email(db: sqlite3.Connection, email_id: int) -> dict:
    row = db.execute(
        """
        SELECT e.*, c.name AS client_name, ct.name AS contact_name
        FROM emails e
        LEFT JOIN clients c ON c.id = e.client_id
        LEFT JOIN client_contacts ct ON ct.id = e.contact_id
        WHERE e.id = ?
        """,
        (email_id,),
    ).fetchone()
    if row is None:
        raise NotFound("메일을 찾을 수 없습니다.")
    return _email_dict(row)


def get_settings(db: sqlite3.Connection) -> dict:
    values = dict(SUPPLIER_DEFAULTS)
    for row in db.execute("SELECT key, value FROM settings"):
        if row["key"] in values:
            values[row["key"]] = row["value"]
    return values


def update_settings(db: sqlite3.Connection, data: dict) -> dict:
    for key in SUPPLIER_DEFAULTS:
        if key in data:
            db.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
                (key, str(data.get(key) or "")),
            )
    db.commit()
    return get_settings(db)


def dashboard_stats(db: sqlite3.Connection, today: date | None = None) -> dict:
    today = today or date.today()
    month = today.strftime("%Y-%m")
    client_count = db.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
    product_count = db.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    quote_count = db.execute("SELECT COUNT(*) FROM quotes").fetchone()[0]
    month_row = db.execute(
        """
        SELECT COALESCE(SUM(v.grand_total), 0)
        FROM quotes q
        JOIN quote_versions v ON v.quote_id = q.id AND v.version = q.current_version
        WHERE substr(v.quote_date, 1, 7) = ?
        """,
        (month,),
    ).fetchone()
    status_rows = db.execute(
        """
        SELECT COALESCE(v.status, '작성중') AS status, COUNT(*) AS count
        FROM quotes q
        LEFT JOIN quote_versions v ON v.quote_id = q.id AND v.version = q.current_version
        GROUP BY COALESCE(v.status, '작성중')
        """
    ).fetchall()
    schedule_rows = [dict(row) for row in db.execute(
        "SELECT * FROM schedules"
    )]
    decorated = [scheduling.decorate(row, today) for row in schedule_rows]
    upcoming = scheduling.sort_schedules(
        [row for row in decorated if row["status"] != "완료"]
    )[:5]
    return {
        "client_count": client_count,
        "product_count": product_count,
        "quote_count": quote_count,
        "month_total": int(month_row[0] or 0),
        "status_counts": {row["status"]: row["count"] for row in status_rows},
        "today_count": sum(1 for row in decorated if row["is_today"] and not row["is_done"]),
        "overdue_count": sum(1 for row in decorated if row["is_overdue"]),
        "upcoming": upcoming,
    }

"""JSON API 라우트."""

from __future__ import annotations

from flask import Blueprint, jsonify, request, send_file

from . import repository, scheduling, validation
from .db import get_db
from .proposal import PPTX_MIME, build_from_payload
from .validation import ValidationError

api = Blueprint("api", __name__, url_prefix="/api")


def ok(data=None, status: int = 200, **extra):
    body = {"ok": True}
    if data is not None:
        body["data"] = data
    body.update(extra)
    return jsonify(body), status


def _payload() -> dict:
    data = request.get_json(silent=True)
    if isinstance(data, dict):
        return data
    if request.form:
        return {key: request.form.get(key, "") for key in request.form}
    return {}


def _version_dict(version: dict) -> dict:
    data = dict(version)
    data.pop("_quote_client_id", None)
    return data


def _quote_dict(quote: dict) -> dict:
    data = dict(quote)
    data["current"] = _version_dict(data["current"])
    return data


@api.errorhandler(ValidationError)
def handle_validation(exc: ValidationError):
    return jsonify({"ok": False, "error": "validation", "errors": exc.errors}), 400


@api.get("/meta")
def meta():
    return ok(
        {
            "quote_statuses": list(validation.QUOTE_STATUSES),
            "product_categories": list(repository.PRODUCT_CATEGORIES),
            "schedule_stages": list(scheduling.STAGES),
            "schedule_statuses": list(scheduling.STATUSES),
        }
    )


# ---------------------------------------------------------------------------
# 거래처
# ---------------------------------------------------------------------------


@api.get("/clients")
def list_clients():
    rows = repository.list_clients(get_db(), request.args.get("q", ""))
    return ok(rows, count=len(rows))


@api.post("/clients")
def create_client():
    data = validation.parse_client_payload(_payload())
    client_id = repository.create_client(get_db(), data)
    return ok(repository.get_client(get_db(), client_id), status=201)


@api.get("/clients/<int:client_id>")
def get_client(client_id: int):
    return ok(repository.get_client(get_db(), client_id))


@api.put("/clients/<int:client_id>")
def update_client(client_id: int):
    data = validation.parse_client_payload(_payload())
    return ok(repository.update_client(get_db(), client_id, data))


@api.delete("/clients/<int:client_id>")
def delete_client(client_id: int):
    repository.delete_client(get_db(), client_id)
    return ok({"id": client_id, "deleted": True})


# ---------------------------------------------------------------------------
# 제품
# ---------------------------------------------------------------------------


@api.get("/products")
def list_products():
    rows = repository.list_products(
        get_db(), request.args.get("q", ""), request.args.get("category", "")
    )
    return ok(rows, count=len(rows))


@api.post("/products")
def create_product():
    data = validation.parse_product_payload(_payload())
    product_id = repository.create_product(get_db(), data)
    return ok(repository.get_product(get_db(), product_id), status=201)


@api.get("/products/<int:product_id>")
def get_product(product_id: int):
    return ok(repository.get_product(get_db(), product_id))


@api.put("/products/<int:product_id>")
def update_product(product_id: int):
    data = validation.parse_product_payload(_payload())
    return ok(repository.update_product(get_db(), product_id, data))


@api.delete("/products/<int:product_id>")
def delete_product(product_id: int):
    repository.delete_product(get_db(), product_id)
    return ok({"id": product_id, "deleted": True})


# ---------------------------------------------------------------------------
# 견적서
# ---------------------------------------------------------------------------


@api.get("/quotes")
def list_quotes():
    rows = repository.list_quotes(
        get_db(),
        q=request.args.get("q", ""),
        status=request.args.get("status", ""),
        client_id=request.args.get("client_id", type=int),
    )
    return ok(rows, count=len(rows))


@api.post("/quotes")
def create_quote():
    data = validation.parse_quote_payload(_payload())
    quote_id = repository.create_quote(get_db(), data)
    return ok(_quote_dict(repository.get_quote(get_db(), quote_id)), status=201)


@api.get("/quotes/<int:quote_id>")
def get_quote(quote_id: int):
    return ok(_quote_dict(repository.get_quote(get_db(), quote_id)))


@api.put("/quotes/<int:quote_id>")
def update_quote(quote_id: int):
    payload = _payload()
    data = validation.parse_quote_payload(payload)
    version = repository.add_version(get_db(), quote_id, data, payload.get("change_note", ""))
    quote = repository.get_quote(get_db(), quote_id)
    return ok(_quote_dict(quote), version=version)


@api.delete("/quotes/<int:quote_id>")
def delete_quote(quote_id: int):
    quote_no = repository.delete_quote(get_db(), quote_id)
    return ok({"id": quote_id, "quote_no": quote_no, "deleted": True})


@api.get("/quotes/<int:quote_id>/versions")
def list_versions(quote_id: int):
    rows = repository.list_versions(get_db(), quote_id)
    return ok(rows, count=len(rows))


@api.get("/quotes/<int:quote_id>/versions/<int:version>")
def get_version(quote_id: int, version: int):
    return ok(_version_dict(repository.get_version(get_db(), quote_id, version)))


@api.post("/quotes/<int:quote_id>/versions/<int:version>/restore")
def restore_version(quote_id: int, version: int):
    payload = _payload()
    new_version = repository.restore_version(
        get_db(), quote_id, version, payload.get("change_note")
    )
    quote = repository.get_quote(get_db(), quote_id)
    return ok(_quote_dict(quote), version=new_version, status=201)


@api.get("/quotes/<int:quote_id>/compare")
def compare_versions(quote_id: int):
    v1 = request.args.get("v1", type=int)
    v2 = request.args.get("v2", type=int)
    if not v1 or not v2:
        return jsonify({"ok": False, "error": "validation", "errors": {"v1": "비교할 두 버전을 지정하세요."}}), 400
    if v1 == v2:
        return jsonify({"ok": False, "error": "validation", "errors": {"v2": "서로 다른 버전을 선택하세요."}}), 400
    return ok(repository.compare_quote_versions(get_db(), quote_id, v1, v2))


# ---------------------------------------------------------------------------
# 스케줄
# ---------------------------------------------------------------------------


@api.get("/schedules")
def list_schedules():
    scope = request.args.get("scope", "all")
    if scope not in scheduling.SCOPE_LABELS:
        scope = "all"
    rows = repository.list_schedules(
        get_db(),
        scope=scope,
        q=request.args.get("q", ""),
        status=request.args.get("status", ""),
        client_id=request.args.get("client_id", type=int),
    )
    return ok(rows, count=len(rows))


@api.post("/schedules")
def create_schedule():
    data = validation.parse_schedule_payload(_payload())
    schedule_id = repository.create_schedule(get_db(), data)
    return ok(repository.get_schedule(get_db(), schedule_id), status=201)


@api.get("/schedules/<int:schedule_id>")
def get_schedule(schedule_id: int):
    return ok(repository.get_schedule(get_db(), schedule_id))


@api.put("/schedules/<int:schedule_id>")
def update_schedule(schedule_id: int):
    data = validation.parse_schedule_payload(_payload())
    return ok(repository.update_schedule(get_db(), schedule_id, data))


@api.post("/schedules/<int:schedule_id>/status")
def update_schedule_status(schedule_id: int):
    status = str(_payload().get("status") or "").strip()
    if status not in scheduling.STATUSES:
        return jsonify({"ok": False, "error": "validation", "errors": {"status": "상태 값을 확인하세요."}}), 400
    return ok(repository.update_schedule_status(get_db(), schedule_id, status))


@api.delete("/schedules/<int:schedule_id>")
def delete_schedule(schedule_id: int):
    repository.delete_schedule(get_db(), schedule_id)
    return ok({"id": schedule_id, "deleted": True})


# ---------------------------------------------------------------------------
# 제안서
# ---------------------------------------------------------------------------


@api.post("/proposals/pptx")
def proposal_pptx():
    payload = validation.parse_proposal_payload(_payload())
    buffer, filename = build_from_payload(get_db(), payload)
    return send_file(
        buffer,
        mimetype=PPTX_MIME,
        as_attachment=True,
        download_name=filename,
    )


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------


@api.get("/settings")
def get_settings():
    return ok(repository.get_settings(get_db()))


@api.put("/settings")
def update_settings():
    return ok(repository.update_settings(get_db(), _payload()))

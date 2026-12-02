"""화면(HTML) 라우트."""

from __future__ import annotations

from datetime import date, timedelta
from itertools import zip_longest

from flask import Blueprint, flash, redirect, render_template, request, send_file, url_for

from . import mailer, repository, scheduling, validation
from .db import get_db
from .proposal import PPTX_MIME, build_from_payload
from .validation import ValidationError

pages = Blueprint("pages", __name__)


def _rows_from_form(form):
    items = []
    for name, spec, method, quantity, unit_price, note in zip_longest(
        form.getlist("item_name"),
        form.getlist("item_spec"),
        form.getlist("item_print_method"),
        form.getlist("item_quantity"),
        form.getlist("item_unit_price"),
        form.getlist("item_note"),
        fillvalue="",
    ):
        items.append(
            {
                "name": name,
                "spec": spec,
                "print_method": method,
                "quantity": quantity,
                "unit_price": unit_price,
                "note": note,
            }
        )
    extras = []
    for label, amount, note in zip_longest(
        form.getlist("extra_label"),
        form.getlist("extra_amount"),
        form.getlist("extra_note"),
        fillvalue="",
    ):
        extras.append({"label": label, "amount": amount, "note": note})
    return items, extras


def _quote_draft_from_form(form) -> dict:
    items, extras = _rows_from_form(form)
    return {
        "client_id": form.get("client_id", ""),
        "contact_id": form.get("contact_id", ""),
        "quote_date": form.get("quote_date", ""),
        "valid_until": form.get("valid_until", ""),
        "manager_name": form.get("manager_name", ""),
        "status": form.get("status", "작성중"),
        "memo": form.get("memo", ""),
        "items": items,
        "extras": extras,
    }


def _blank_quote_draft(client_id: str = "") -> dict:
    today = date.today()
    return {
        "client_id": client_id,
        "contact_id": "",
        "quote_date": today.isoformat(),
        "valid_until": (today + timedelta(days=14)).isoformat(),
        "manager_name": "",
        "status": "작성중",
        "memo": "",
        "items": [
            {"name": "", "spec": "", "print_method": "", "quantity": "1", "unit_price": "", "note": ""}
        ],
        "extras": [],
    }


def _draft_from_version(quote: dict, version: dict) -> dict:
    return {
        "client_id": quote["client_id"],
        "contact_id": version.get("contact_id") or "",
        "quote_date": version["quote_date"],
        "valid_until": version["valid_until"],
        "manager_name": version["manager_name"],
        "status": version["status"],
        "memo": version["memo"],
        "items": [
            {
                "name": item["name"],
                "spec": item["spec"],
                "print_method": item["print_method"],
                "quantity": item["quantity"],
                "unit_price": item["unit_price"],
                "note": item["note"],
            }
            for item in version["items"]
        ]
        or [{"name": "", "spec": "", "print_method": "", "quantity": "1", "unit_price": "", "note": ""}],
        "extras": [
            {"label": extra["label"], "amount": extra["amount"], "note": extra["note"]}
            for extra in version["extras"]
        ],
    }


# ---------------------------------------------------------------------------
# 대시보드
# ---------------------------------------------------------------------------


@pages.get("/")
def index():
    db = get_db()
    return render_template(
        "index.html",
        active="index",
        stats=repository.dashboard_stats(db),
        quotes=repository.list_quotes(db, limit=6),
    )


# ---------------------------------------------------------------------------
# 거래처
# ---------------------------------------------------------------------------


@pages.get("/clients")
def clients():
    q = request.args.get("q", "").strip()
    rows = repository.list_clients(get_db(), q)
    return render_template("clients.html", active="clients", clients=rows, q=q)


@pages.get("/clients/new")
def client_new():
    return render_template("client_form.html", active="clients", mode="new", client={}, errors={})


@pages.post("/clients/new")
def client_create():
    try:
        data = validation.parse_client_payload(request.form)
    except ValidationError as exc:
        return (
            render_template(
                "client_form.html", active="clients", mode="new", client=request.form.to_dict(), errors=exc.errors
            ),
            400,
        )
    client_id = repository.create_client(get_db(), data)
    flash(f"거래처 '{data['name']}'을(를) 등록했습니다.", "success")
    return redirect(url_for("pages.client_detail", client_id=client_id))


@pages.get("/clients/<int:client_id>")
def client_detail(client_id: int):
    db = get_db()
    client = repository.get_client(db, client_id)
    quote_rows = repository.list_quotes(db, client_id=client_id)
    schedule_rows = repository.list_schedules(db, client_id=client_id)
    return render_template(
        "client_detail.html",
        active="clients",
        client=client,
        contacts=repository.contacts_for_client(db, client_id),
        quotes=quote_rows,
        schedules=schedule_rows,
    )


@pages.get("/clients/<int:client_id>/edit")
def client_edit(client_id: int):
    client = repository.get_client(get_db(), client_id)
    return render_template("client_form.html", active="clients", mode="edit", client=client, errors={})


@pages.post("/clients/<int:client_id>/edit")
def client_update(client_id: int):
    try:
        data = validation.parse_client_payload(request.form)
    except ValidationError as exc:
        client = {**request.form.to_dict(), "id": client_id}
        return (
            render_template("client_form.html", active="clients", mode="edit", client=client, errors=exc.errors),
            400,
        )
    repository.update_client(get_db(), client_id, data)
    flash("거래처 정보를 수정했습니다.", "success")
    return redirect(url_for("pages.client_detail", client_id=client_id))


@pages.post("/clients/<int:client_id>/delete")
def client_delete(client_id: int):
    client = repository.get_client(get_db(), client_id)
    repository.delete_client(get_db(), client_id)
    flash(f"거래처 '{client['name']}'을(를) 삭제했습니다.", "success")
    return redirect(url_for("pages.clients"))


# ---------------------------------------------------------------------------
# 거래처 담당자
# ---------------------------------------------------------------------------


def _contact_form_context(db, client_id: int, contact: dict, mode: str, errors: dict) -> dict:
    return {
        "active": "clients",
        "client": repository.get_client(db, client_id),
        "contact": contact,
        "mode": mode,
        "errors": errors,
    }


@pages.get("/clients/<int:client_id>/contacts/new")
def contact_new(client_id: int):
    db = get_db()
    blank = {"name": "", "role": "", "phone": "", "email": "", "memo": "", "is_primary": False}
    return render_template(
        "contact_form.html", **_contact_form_context(db, client_id, blank, "new", {})
    )


@pages.post("/clients/<int:client_id>/contacts/new")
def contact_create(client_id: int):
    db = get_db()
    try:
        data = validation.parse_contact_payload(request.form)
    except ValidationError as exc:
        contact = request.form.to_dict()
        contact["is_primary"] = bool(request.form.get("is_primary"))
        return (
            render_template(
                "contact_form.html", **_contact_form_context(db, client_id, contact, "new", exc.errors)
            ),
            400,
        )
    repository.create_contact(db, client_id, data)
    flash(f"담당자 '{data['name']}'을(를) 등록했습니다.", "success")
    return redirect(url_for("pages.client_detail", client_id=client_id))


@pages.get("/clients/<int:client_id>/contacts/<int:contact_id>/edit")
def contact_edit(client_id: int, contact_id: int):
    db = get_db()
    contact = repository.get_contact(db, contact_id)
    return render_template(
        "contact_form.html", **_contact_form_context(db, client_id, contact, "edit", {})
    )


@pages.post("/clients/<int:client_id>/contacts/<int:contact_id>/edit")
def contact_update(client_id: int, contact_id: int):
    db = get_db()
    try:
        data = validation.parse_contact_payload(request.form)
    except ValidationError as exc:
        contact = {**request.form.to_dict(), "id": contact_id}
        contact["is_primary"] = bool(request.form.get("is_primary"))
        return (
            render_template(
                "contact_form.html", **_contact_form_context(db, client_id, contact, "edit", exc.errors)
            ),
            400,
        )
    repository.update_contact(db, contact_id, data)
    flash("담당자 정보를 수정했습니다.", "success")
    return redirect(url_for("pages.client_detail", client_id=client_id))


@pages.post("/clients/<int:client_id>/contacts/<int:contact_id>/primary")
def contact_primary(client_id: int, contact_id: int):
    repository.set_primary_contact(get_db(), contact_id)
    flash("대표 담당자로 지정했습니다.", "success")
    return redirect(url_for("pages.client_detail", client_id=client_id))


@pages.post("/clients/<int:client_id>/contacts/<int:contact_id>/delete")
def contact_delete(client_id: int, contact_id: int):
    contact = repository.get_contact(get_db(), contact_id)
    repository.delete_contact(get_db(), contact_id)
    flash(f"담당자 '{contact['name']}'을(를) 삭제했습니다.", "success")
    return redirect(url_for("pages.client_detail", client_id=client_id))


# ---------------------------------------------------------------------------
# 메일 (가져오기·조회·발송 / 수정·삭제 기능 없음)
# ---------------------------------------------------------------------------


def _email_filter_args() -> dict:
    return {
        "client_id": request.args.get("client_id", type=int),
        "direction": request.args.get("direction", ""),
        "q": request.args.get("q", "").strip(),
    }


@pages.get("/emails")
def emails():
    db = get_db()
    filters = _email_filter_args()
    rows = repository.list_emails(db, **filters)
    return render_template(
        "emails.html",
        active="emails",
        emails=rows,
        filters=filters,
        clients=repository.list_clients(db),
        configured=mailer.is_configured(),
    )


@pages.get("/emails/<int:email_id>")
def email_detail(email_id: int):
    return render_template(
        "email_detail.html", active="emails", email=repository.get_email(get_db(), email_id)
    )


@pages.post("/emails/sync")
def emails_sync():
    db = get_db()
    try:
        limit = int(request.form.get("limit") or 20)
    except ValueError:
        limit = 20
    try:
        result = mailer.fetch_messages(limit=limit, days=14)
    except mailer.MailNotConfigured as exc:
        flash(str(exc), "warning")
        return redirect(url_for("pages.emails"))
    except mailer.MailError as exc:
        flash(str(exc), "error")
        return redirect(url_for("pages.emails"))
    created = 0
    for message in result["messages"]:
        _email_id, is_new = repository.record_email(db, message)
        created += 1 if is_new else 0
    flash(
        f"네이버 메일 {len(result['messages'])}건을 확인해 {created}건을 새로 저장했습니다.",
        "success",
    )
    return redirect(url_for("pages.emails"))


@pages.get("/emails/compose")
def email_compose():
    db = get_db()
    return render_template(
        "email_compose.html",
        active="emails",
        clients=repository.list_clients(db),
        contacts=repository.all_contacts(db),
        form={},
        errors={},
        configured=mailer.is_configured(),
    )


@pages.post("/emails/compose")
def email_compose_send():
    db = get_db()
    form = request.form.to_dict()
    try:
        data = validation.parse_email_payload(form)
        sent = mailer.send_message(data["to"], data["subject"], data["body"], data.get("cc", ""))
    except ValidationError as exc:
        return (
            render_template(
                "email_compose.html",
                active="emails",
                clients=repository.list_clients(db),
                contacts=repository.all_contacts(db),
                form=form,
                errors=exc.errors,
                configured=mailer.is_configured(),
            ),
            400,
        )
    except mailer.MailNotConfigured as exc:
        flash(str(exc), "warning")
        return redirect(url_for("pages.email_compose"))
    except mailer.MailError as exc:
        flash(str(exc), "error")
        return redirect(url_for("pages.email_compose"))
    email_id, _created = repository.record_email(
        db,
        {
            "direction": "sent",
            "sender": sent["sender"],
            "recipients": data["to"] + (f", {data['cc']}" if data.get("cc") else ""),
            "subject": data["subject"],
            "body": data["body"],
            "sent_at": repository.now_text(),
            "folder": "보낸편지함",
            "naver_message_id": sent.get("naver_message_id") or "",
            "client_id": data.get("client_id"),
            "contact_id": data.get("contact_id"),
        },
    )
    flash("메일을 보냈습니다.", "success")
    return redirect(url_for("pages.email_detail", email_id=email_id))


# ---------------------------------------------------------------------------
# 제품
# ---------------------------------------------------------------------------


@pages.get("/products")
def products():
    q = request.args.get("q", "").strip()
    category = request.args.get("category", "").strip()
    rows = repository.list_products(get_db(), q, category)
    return render_template(
        "products.html",
        active="products",
        products=rows,
        q=q,
        category=category,
        categories=repository.PRODUCT_CATEGORIES,
    )


@pages.get("/products/new")
def product_new():
    return render_template(
        "product_form.html",
        active="products",
        mode="new",
        product={"moq": 100, "lead_days": 7},
        errors={},
        categories=repository.PRODUCT_CATEGORIES,
    )


@pages.post("/products/new")
def product_create():
    try:
        data = validation.parse_product_payload(request.form)
    except ValidationError as exc:
        form = request.form.to_dict()
        form["print_methods"] = request.form.getlist("print_methods")
        return (
            render_template(
                "product_form.html", active="products", mode="new", product=form, errors=exc.errors,
                categories=repository.PRODUCT_CATEGORIES,
            ),
            400,
        )
    repository.create_product(get_db(), data)
    flash(f"제품 '{data['name']}'을(를) 등록했습니다.", "success")
    return redirect(url_for("pages.products"))


@pages.get("/products/<int:product_id>/edit")
def product_edit(product_id: int):
    product = repository.get_product(get_db(), product_id)
    return render_template(
        "product_form.html",
        active="products",
        mode="edit",
        product=product,
        errors={},
        categories=repository.PRODUCT_CATEGORIES,
    )


@pages.post("/products/<int:product_id>/edit")
def product_update(product_id: int):
    try:
        data = validation.parse_product_payload(request.form)
    except ValidationError as exc:
        form = request.form.to_dict()
        form["print_methods"] = request.form.getlist("print_methods")
        form["id"] = product_id
        return (
            render_template(
                "product_form.html", active="products", mode="edit", product=form, errors=exc.errors,
                categories=repository.PRODUCT_CATEGORIES,
            ),
            400,
        )
    repository.update_product(get_db(), product_id, data)
    flash("제품 정보를 수정했습니다.", "success")
    return redirect(url_for("pages.products"))


@pages.post("/products/<int:product_id>/delete")
def product_delete(product_id: int):
    product = repository.get_product(get_db(), product_id)
    repository.delete_product(get_db(), product_id)
    flash(f"제품 '{product['name']}'을(를) 삭제했습니다.", "success")
    return redirect(url_for("pages.products"))


# ---------------------------------------------------------------------------
# 견적서
# ---------------------------------------------------------------------------


@pages.get("/quotes")
def quotes():
    db = get_db()
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    rows = repository.list_quotes(db, q=q, status=status)
    return render_template("quotes.html", active="quotes", quotes=rows, q=q, status=status)


@pages.get("/quotes/new")
def quote_new():
    db = get_db()
    clients = repository.list_clients(db)
    if not clients:
        flash("견적서를 작성하려면 먼저 거래처를 등록하세요.", "warning")
        return redirect(url_for("pages.client_new"))

    client_param = request.args.get("client_id", type=int)
    if client_param and all(client["id"] != client_param for client in clients):
        client_param = None
    draft = _blank_quote_draft(
        str(client_param) if client_param else (str(clients[0]["id"]) if len(clients) == 1 else "")
    )

    product_param = request.args.get("product_id", type=int)
    if product_param:
        try:
            product = repository.get_product(db, product_param)
        except repository.NotFound:
            product = None
        if product:
            color = (product["colors"].split(",")[0].strip() if product["colors"] else "")
            draft["items"] = [
                {
                    "name": product["name"],
                    "spec": " / ".join(part for part in (product["spec"], color) if part),
                    "print_method": (product["print_methods"] or [""])[0],
                    "quantity": product["moq"] or 1,
                    "unit_price": product["base_price"],
                    "note": "",
                }
            ]
            if product["plate_cost"]:
                draft["extras"] = [
                    {"label": f"{product['name']} 인쇄판비", "amount": product["plate_cost"], "note": ""}
                ]

    if draft["client_id"]:
        client_contacts = repository.contacts_for_client(db, int(draft["client_id"]))
        if client_contacts:
            draft["contact_id"] = str(client_contacts[0]["id"])

    return render_template(
        "quote_form.html",
        active="quotes",
        mode="new",
        quote=None,
        draft=draft,
        errors={},
        clients=clients,
        products=repository.list_products(db),
        contacts=repository.all_contacts(db),
    )


@pages.post("/quotes/new")
def quote_create():
    db = get_db()
    clients = repository.list_clients(db)
    products = repository.list_products(db)
    draft = _quote_draft_from_form(request.form)
    try:
        data = validation.parse_quote_payload(draft)
        quote_id = repository.create_quote(db, data)
    except ValidationError as exc:
        return (
            render_template(
                "quote_form.html", active="quotes", mode="new", quote=None, draft=draft,
                errors=exc.errors, clients=clients, products=products,
                contacts=repository.all_contacts(db),
            ),
            400,
        )
    flash("견적서를 등록했습니다. (v1)", "success")
    return redirect(url_for("pages.quote_detail", quote_id=quote_id))


@pages.get("/quotes/<int:quote_id>")
def quote_detail(quote_id: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    versions = repository.list_versions(db, quote_id)
    version_no = request.args.get("version", type=int) or quote["current_version"]
    try:
        version = (
            quote["current"]
            if version_no == quote["current_version"]
            else repository.get_version(db, quote_id, version_no)
        )
    except repository.NotFound:
        flash(f"v{version_no} 버전을 찾을 수 없습니다.", "warning")
        return redirect(url_for("pages.quote_detail", quote_id=quote_id))
    return render_template(
        "quote_view.html",
        active="quotes",
        quote=quote,
        version=version,
        versions=versions,
        is_current=version_no == quote["current_version"],
    )


@pages.get("/quotes/<int:quote_id>/edit")
def quote_edit(quote_id: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    return render_template(
        "quote_form.html",
        active="quotes",
        mode="edit",
        quote=quote,
        draft=_draft_from_version(quote, quote["current"]),
        errors={},
        clients=repository.list_clients(db),
        products=repository.list_products(db),
        contacts=repository.all_contacts(db),
    )


@pages.post("/quotes/<int:quote_id>/edit")
def quote_update(quote_id: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    clients = repository.list_clients(db)
    products = repository.list_products(db)
    draft = _quote_draft_from_form(request.form)
    try:
        data = validation.parse_quote_payload(draft)
        version = repository.add_version(db, quote_id, data, request.form.get("change_note", ""))
    except ValidationError as exc:
        return (
            render_template(
                "quote_form.html", active="quotes", mode="edit", quote=quote, draft=draft,
                errors=exc.errors, clients=clients, products=products,
                contacts=repository.all_contacts(db),
            ),
            400,
        )
    flash(f"견적서를 v{version}로 저장했습니다. 이전 버전은 그대로 보관됩니다.", "success")
    return redirect(url_for("pages.quote_detail", quote_id=quote_id))


@pages.post("/quotes/<int:quote_id>/delete")
def quote_delete(quote_id: int):
    quote_no = repository.delete_quote(get_db(), quote_id)
    flash(f"견적서 {quote_no}을(를) 삭제했습니다.", "success")
    return redirect(url_for("pages.quotes"))


@pages.get("/quotes/<int:quote_id>/versions")
def quote_versions(quote_id: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    versions = repository.list_versions(db, quote_id)
    return render_template(
        "versions.html", active="quotes", quote=quote, versions=versions,
        default_v1=versions[-2]["version"] if len(versions) >= 2 else None,
        default_v2=versions[-1]["version"],
    )


@pages.get("/quotes/<int:quote_id>/versions/<int:version>")
def quote_version_view(quote_id: int, version: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    try:
        data = repository.get_version(db, quote_id, version)
    except repository.NotFound:
        flash(f"v{version} 버전을 찾을 수 없습니다.", "warning")
        return redirect(url_for("pages.quote_versions", quote_id=quote_id))
    return render_template(
        "quote_view.html",
        active="quotes",
        quote=quote,
        version=data,
        versions=repository.list_versions(db, quote_id),
        is_current=version == quote["current_version"],
    )


@pages.post("/quotes/<int:quote_id>/versions/<int:version>/restore")
def quote_version_restore(quote_id: int, version: int):
    try:
        new_version = repository.restore_version(
            get_db(), quote_id, version, request.form.get("change_note")
        )
    except repository.NotFound:
        flash(f"v{version} 버전을 찾을 수 없습니다.", "warning")
        return redirect(url_for("pages.quote_versions", quote_id=quote_id))
    flash(f"v{version} 내용을 기준으로 v{new_version}을(를) 만들었습니다.", "success")
    return redirect(url_for("pages.quote_detail", quote_id=quote_id))


@pages.get("/quotes/<int:quote_id>/compare")
def quote_compare(quote_id: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    versions = repository.list_versions(db, quote_id)
    if len(versions) < 2:
        flash("비교하려면 버전이 2개 이상 필요합니다.", "warning")
        return redirect(url_for("pages.quote_versions", quote_id=quote_id))

    v1 = request.args.get("v1", type=int) or versions[-2]["version"]
    v2 = request.args.get("v2", type=int) or versions[-1]["version"]
    numbers = {row["version"] for row in versions}
    if v1 not in numbers or v2 not in numbers or v1 == v2:
        flash("비교할 두 버전을 다시 선택하세요.", "warning")
        return redirect(url_for("pages.quote_versions", quote_id=quote_id))

    result = repository.compare_quote_versions(db, quote_id, v1, v2)
    return render_template(
        "compare.html",
        active="quotes",
        quote=quote,
        versions=versions,
        v1=v1,
        v2=v2,
        diff=result,
    )


@pages.get("/quotes/<int:quote_id>/print")
def quote_print(quote_id: int):
    db = get_db()
    quote = repository.get_quote(db, quote_id)
    version_no = request.args.get("version", type=int) or quote["current_version"]
    try:
        version = (
            quote["current"]
            if version_no == quote["current_version"]
            else repository.get_version(db, quote_id, version_no)
        )
    except repository.NotFound:
        flash(f"v{version_no} 버전을 찾을 수 없습니다.", "warning")
        return redirect(url_for("pages.quote_detail", quote_id=quote_id))
    return render_template(
        "print.html",
        quote=quote,
        version=version,
        supplier=repository.get_settings(db),
        versions=repository.list_versions(db, quote_id),
    )


# ---------------------------------------------------------------------------
# 스케줄
# ---------------------------------------------------------------------------


@pages.get("/schedules")
def schedules():
    db = get_db()
    scope = request.args.get("scope", "all")
    if scope not in scheduling.SCOPE_LABELS:
        scope = "all"
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    rows = repository.list_schedules(db, scope=scope, q=q, status=status)
    all_rows = repository.list_schedules(db, scope="all")
    counts = {
        "all": len(all_rows),
        "today": sum(1 for row in all_rows if row["is_today"] and not row["is_done"]),
        "week": len(scheduling.filter_schedules(all_rows, "week")),
        "urgent": sum(1 for row in all_rows if (row["is_urgent"] or row["is_overdue"]) and not row["is_done"]),
        "done": sum(1 for row in all_rows if row["is_done"]),
    }
    return render_template(
        "schedules.html",
        active="schedules",
        schedules=rows,
        scope=scope,
        q=q,
        status=status,
        counts=counts,
    )


def _schedule_draft(data: dict | None = None) -> dict:
    today = date.today()
    base = {
        "title": "",
        "client_id": "",
        "quote_id": "",
        "stage": "시안확인",
        "start_date": today.isoformat(),
        "due_date": (today + timedelta(days=7)).isoformat(),
        "status": "예정",
        "manager_name": "",
        "memo": "",
    }
    if data:
        base.update({key: data.get(key, "") if data.get(key) is not None else "" for key in base})
    return base


def _schedule_form_context(db):
    return {
        "clients": repository.list_clients(db),
        "quotes": repository.list_quotes(db, limit=100),
    }


@pages.get("/schedules/new")
def schedule_new():
    db = get_db()
    draft = _schedule_draft()
    client_param = request.args.get("client_id", type=int)
    if client_param and all(client["id"] != client_param for client in repository.list_clients(db)):
        client_param = None
    if client_param:
        draft["client_id"] = str(client_param)
    return render_template(
        "schedule_form.html", active="schedules", mode="new", draft=draft,
        errors={}, **_schedule_form_context(db),
    )


@pages.post("/schedules/new")
def schedule_create():
    db = get_db()
    draft = _schedule_draft(request.form.to_dict())
    try:
        data = validation.parse_schedule_payload(draft)
    except ValidationError as exc:
        return (
            render_template(
                "schedule_form.html", active="schedules", mode="new", draft=draft,
                errors=exc.errors, **_schedule_form_context(db),
            ),
            400,
        )
    repository.create_schedule(db, data)
    flash("일정을 등록했습니다.", "success")
    return redirect(url_for("pages.schedules"))


@pages.get("/schedules/<int:schedule_id>/edit")
def schedule_edit(schedule_id: int):
    db = get_db()
    schedule = repository.get_schedule(db, schedule_id)
    return render_template(
        "schedule_form.html", active="schedules", mode="edit", schedule=schedule,
        draft=_schedule_draft(schedule), errors={}, **_schedule_form_context(db),
    )


@pages.post("/schedules/<int:schedule_id>/edit")
def schedule_update(schedule_id: int):
    db = get_db()
    schedule = repository.get_schedule(db, schedule_id)
    draft = _schedule_draft(request.form.to_dict())
    try:
        data = validation.parse_schedule_payload(draft)
    except ValidationError as exc:
        return (
            render_template(
                "schedule_form.html", active="schedules", mode="edit", schedule=schedule,
                draft=draft, errors=exc.errors, **_schedule_form_context(db),
            ),
            400,
        )
    repository.update_schedule(db, schedule_id, data)
    flash("일정을 수정했습니다.", "success")
    return redirect(url_for("pages.schedules"))


@pages.post("/schedules/<int:schedule_id>/status")
def schedule_status(schedule_id: int):
    status = request.form.get("status", "")
    if status not in scheduling.STATUSES:
        flash("상태 값이 올바르지 않습니다.", "warning")
        return redirect(url_for("pages.schedules"))
    repository.update_schedule_status(get_db(), schedule_id, status)
    flash(f"상태를 '{status}'(으)로 변경했습니다.", "success")
    return redirect(request.form.get("next") or url_for("pages.schedules"))


@pages.post("/schedules/<int:schedule_id>/delete")
def schedule_delete(schedule_id: int):
    repository.delete_schedule(get_db(), schedule_id)
    flash("일정을 삭제했습니다.", "success")
    return redirect(url_for("pages.schedules"))


# ---------------------------------------------------------------------------
# 제안서
# ---------------------------------------------------------------------------


def _proposal_context(db):
    return {
        "clients": repository.list_clients(db),
        "products": repository.list_products(db),
        "quotes": repository.list_quotes(db, limit=100),
        "supplier": repository.get_settings(db),
        "categories": repository.PRODUCT_CATEGORIES,
        "contacts": repository.all_contacts(db),
    }


@pages.get("/proposals")
def proposals():
    return render_template("proposals.html", active="proposals", errors={}, form={}, **_proposal_context(get_db()))


@pages.post("/proposals/download")
def proposal_download():
    db = get_db()
    form = request.form.to_dict()
    form["product_ids"] = request.form.getlist("product_ids")
    try:
        payload = validation.parse_proposal_payload(form)
        buffer, filename = build_from_payload(db, payload)
    except ValidationError as exc:
        return (
            render_template("proposals.html", active="proposals", errors=exc.errors, form=form, **_proposal_context(db)),
            400,
        )
    except repository.NotFound as exc:
        return (
            render_template("proposals.html", active="proposals", errors={"form": str(exc)}, form=form, **_proposal_context(db)),
            404,
        )
    return send_file(buffer, mimetype=PPTX_MIME, as_attachment=True, download_name=filename)


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------


@pages.get("/settings")
def settings():
    return render_template("settings.html", active="settings", supplier=repository.get_settings(get_db()), errors={})


@pages.post("/settings")
def settings_update():
    data = {key: request.form.get(key, "") for key in repository.SUPPLIER_DEFAULTS}
    repository.update_settings(get_db(), data)
    flash("공급자 정보를 저장했습니다. 견적서 인쇄와 제안서에 반영됩니다.", "success")
    return redirect(url_for("pages.settings"))

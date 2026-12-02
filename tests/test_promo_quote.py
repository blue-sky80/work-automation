"""판촉물 업체용 거래처·제품·견적(버전)·스케줄·제안서 앱 테스트."""

from __future__ import annotations

import io
from datetime import date, timedelta

import pytest
from pptx import Presentation

from promo_quote import create_app, draft_totals
from promo_quote import diff as diff_module
from promo_quote import pricing, scheduling

TODAY = date.today()
TOMORROW = TODAY + timedelta(days=1)


# ---------------------------------------------------------------------------
# fixtures / helpers
# ---------------------------------------------------------------------------


@pytest.fixture()
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "DATABASE": str(tmp_path / "test.db"),
            "SECRET_KEY": "test-secret",
        }
    )


@pytest.fixture()
def client(app):
    return app.test_client()


def make_client(client, name="한빛기획", **overrides):
    payload = {
        "name": name,
        "business_no": "123-45-67890",
        "ceo_name": "김도현",
        "manager_name": "이서연",
        "phone": "02-555-1234",
        "email": "seoyeon@hanbit.co.kr",
        "address": "서울시 강남구 테헤란로 123",
        "memo": "기념품 담당",
    }
    payload.update(overrides)
    response = client.post("/api/clients", json=payload)
    assert response.status_code == 201, response.get_json()
    return response.get_json()["data"]


def make_product(client, name="스테인리스 텀블러", **overrides):
    payload = {
        "name": name,
        "category": "생활/텀블러",
        "spec": "350ml / 스테인리스",
        "colors": "화이트, 블랙",
        "moq": 100,
        "base_price": 4200,
        "print_methods": ["실크인쇄", "레이저인쇄"],
        "plate_cost": 60000,
        "lead_days": 7,
        "note": "보온 6시간",
    }
    payload.update(overrides)
    response = client.post("/api/products", json=payload)
    assert response.status_code == 201, response.get_json()
    return response.get_json()["data"]


def quote_payload(client_id: int, **overrides):
    payload = {
        "client_id": client_id,
        "quote_date": TODAY.isoformat(),
        "valid_until": (TODAY + timedelta(days=14)).isoformat(),
        "manager_name": "김영업",
        "status": "작성중",
        "memo": "테스트 견적",
        "items": [
            {
                "name": "스테인리스 텀블러",
                "spec": "350ml / 화이트",
                "print_method": "실크인쇄",
                "quantity": 100,
                "unit_price": 4200,
                "note": "로고 1도",
            }
        ],
        "extras": [{"label": "인쇄판비", "amount": 60000, "note": ""}],
    }
    payload.update(overrides)
    return payload


def make_quote(client, client_id: int, **overrides):
    response = client.post("/api/quotes", json=quote_payload(client_id, **overrides))
    assert response.status_code == 201, response.get_json()
    return response.get_json()["data"]


# ---------------------------------------------------------------------------
# 금액 계산
# ---------------------------------------------------------------------------


def test_calculate_total_supply_vat_and_grand():
    result = pricing.calculate(
        [
            {"name": "텀블러", "quantity": 100, "unit_price": 4200},
            {"name": "볼펜", "quantity": 500, "unit_price": 900},
        ],
        [{"label": "인쇄판비", "amount": 100000}, {"label": "배송비", "amount": 15000}],
    )

    assert result["item_total"] == 870000
    assert result["extra_total"] == 115000
    assert result["supply_total"] == 985000
    assert result["vat_total"] == 98500
    assert result["grand_total"] == 1083500
    assert result["items"][0]["supply_amount"] == 420000


def test_vat_rounds_half_up():
    result = pricing.calculate([{"name": "소품", "quantity": 1, "unit_price": 1005}])
    assert result["vat_total"] == 101
    assert result["grand_total"] == 1106


def test_quantity_must_be_positive_integer():
    with pytest.raises(pricing.AmountError):
        pricing.parse_quantity(0)
    with pytest.raises(pricing.AmountError):
        pricing.parse_quantity("1.5")
    with pytest.raises(pricing.AmountError):
        pricing.parse_quantity("")


def test_amount_accepts_commas_and_blank():
    assert pricing.parse_amount("3,500") == 3500
    assert pricing.parse_amount("") == 0
    with pytest.raises(pricing.AmountError):
        pricing.parse_amount("-1")


def test_calculate_skips_fully_blank_extra_rows():
    result = pricing.calculate(
        [{"name": "텀블러", "quantity": 10, "unit_price": 1000}],
        [{"label": "", "amount": ""}, {"label": "배송비", "amount": "2,500"}],
    )
    assert len(result["extras"]) == 1
    assert result["supply_total"] == 12500


# ---------------------------------------------------------------------------
# 버전 비교 로직
# ---------------------------------------------------------------------------


def test_diff_detects_quantity_price_and_total_changes():
    before = {
        "quote_date": "2026-01-01",
        "status": "작성중",
        "items": [
            {"name": "텀블러", "spec": "350ml", "print_method": "실크인쇄", "quantity": 100, "unit_price": 4000, "supply_amount": 400000, "note": ""}
        ],
        "extras": [{"label": "배송비", "amount": 10000, "note": ""}],
        "supply_total": 410000,
        "vat_total": 41000,
        "grand_total": 451000,
        "client": {"name": "한빛기획"},
    }
    after = {
        **before,
        "items": [dict(before["items"][0], quantity=120, unit_price=3900, supply_amount=468000)],
        "supply_total": 478000,
        "vat_total": 47800,
        "grand_total": 525800,
    }

    result = diff_module.compare_versions(before, after)

    assert result["changed"] is True
    assert result["summary"]["item_changed"] == 1
    assert result["items"][0]["status"] == "changed"
    fields = {change["field"] for change in result["items"][0]["changes"]}
    assert {"quantity", "unit_price", "supply_amount"} <= fields
    assert result["totals"]["grand_total"]["diff"] == 525800 - 451000


def test_diff_detects_added_and_removed_items_regardless_of_order():
    before = {
        "items": [
            {"name": "텀블러", "spec": "350ml", "print_method": "실크", "quantity": 100, "unit_price": 4000, "supply_amount": 400000},
            {"name": "볼펜", "spec": "0.7mm", "print_method": "실크", "quantity": 500, "unit_price": 900, "supply_amount": 450000},
        ],
        "extras": [],
        "supply_total": 850000,
        "vat_total": 85000,
        "grand_total": 935000,
    }
    after = {
        **before,
        "items": [
            {"name": "볼펜", "spec": "0.7mm", "print_method": "실크", "quantity": 500, "unit_price": 900, "supply_amount": 450000},
            {"name": "에코백", "spec": "38x42", "print_method": "전사", "quantity": 200, "unit_price": 2500, "supply_amount": 500000},
        ],
    }

    result = diff_module.compare_versions(before, after)
    statuses = {(row["name"], row["status"]) for row in result["items"]}

    assert ("에코백", "added") in statuses
    assert ("텀블러", "removed") in statuses
    assert ("볼펜", "same") in statuses


def test_diff_marks_identical_versions_unchanged():
    version = {
        "items": [{"name": "텀블러", "quantity": 1, "unit_price": 1000, "supply_amount": 1000}],
        "extras": [],
        "supply_total": 1000,
        "vat_total": 100,
        "grand_total": 1100,
    }
    result = diff_module.compare_versions(version, dict(version))
    assert result["changed"] is False
    assert result["summary"]["item_changed"] == 0


# ---------------------------------------------------------------------------
# 거래처 API
# ---------------------------------------------------------------------------


def test_client_crud_and_search(client):
    created = make_client(client, name="한빛기획")
    assert created["quote_count"] == 0

    response = client.get("/api/clients?q=한빛")
    assert response.status_code == 200
    assert [row["name"] for row in response.get_json()["data"]] == ["한빛기획"]

    response = client.put(
        f"/api/clients/{created['id']}",
        json={"name": "한빛기획", "manager_name": "박수정", "phone": "02-1-1", "email": "a@b.co"},
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["manager_name"] == "박수정"

    response = client.delete(f"/api/clients/{created['id']}")
    assert response.status_code == 200
    assert client.get("/api/clients").get_json()["data"] == []


def test_client_delete_blocked_when_quote_exists(client):
    created = make_client(client)
    make_quote(client, created["id"])

    response = client.delete(f"/api/clients/{created['id']}")

    assert response.status_code == 409
    assert "견적서" in response.get_json()["message"]


def test_client_validation_rejects_missing_name_and_bad_email(client):
    response = client.post("/api/clients", json={"name": "", "email": "not-an-email"})
    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert "name" in errors
    assert "email" in errors


# ---------------------------------------------------------------------------
# 제품 API
# ---------------------------------------------------------------------------


def test_product_crud_and_category_filter(client):
    product = make_product(client)
    assert product["print_methods"] == ["실크인쇄", "레이저인쇄"]

    make_product(client, name="3색 볼펜", category="사무용품", moq=500, base_price=900)

    response = client.get("/api/products?category=사무용품")
    assert [row["name"] for row in response.get_json()["data"]] == ["3색 볼펜"]

    response = client.put(
        f"/api/products/{product['id']}",
        json={"name": "스테인리스 텀블러 500ml", "category": "생활/텀블러", "moq": 50, "base_price": 4500},
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["base_price"] == 4500

    assert client.delete(f"/api/products/{product['id']}").status_code == 200


def test_product_validation_rejects_bad_moq_and_category(client):
    response = client.post("/api/products", json={"name": "텀블러", "moq": 0, "category": "없는분류"})
    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert "moq" in errors
    assert "category" in errors


# ---------------------------------------------------------------------------
# 견적서 / 버전
# ---------------------------------------------------------------------------


def test_quote_auto_number_and_first_version(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])

    prefix = f"PQ-{TODAY.strftime('%Y%m%d')}-"
    assert quote["quote_no"].startswith(prefix)
    assert quote["current_version"] == 1
    assert quote["current"]["version"] == 1
    assert quote["current"]["change_note"] == "최초 작성"
    assert quote["current"]["supply_total"] == 480000
    assert quote["current"]["vat_total"] == 48000
    assert quote["current"]["grand_total"] == 528000
    assert quote["current"]["items"][0]["supply_amount"] == 420000


def test_quote_numbers_increment_per_day(client):
    customer = make_client(client)
    first = make_quote(client, customer["id"])
    second = make_quote(client, customer["id"])
    assert int(second["quote_no"].rsplit("-", 1)[1]) == int(first["quote_no"].rsplit("-", 1)[1]) + 1


def test_quote_keeps_client_snapshot(client):
    customer = make_client(client, name="한빛기획")
    quote = make_quote(client, customer["id"])
    client.put(f"/api/clients/{customer['id']}", json={"name": "한빛기획(변경)", "email": "x@y.co"})

    response = client.get(f"/api/quotes/{quote['id']}/versions/1")

    assert response.get_json()["data"]["client"]["name"] == "한빛기획"


def test_quote_update_creates_new_version_and_keeps_old(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    payload = quote_payload(
        customer["id"],
        items=[
            {
                "name": "스테인리스 텀블러",
                "spec": "350ml / 화이트",
                "print_method": "실크인쇄",
                "quantity": 200,
                "unit_price": 4000,
                "note": "",
            }
        ],
        change_note="수량 100→200개, 단가 조정",
    )

    response = client.put(f"/api/quotes/{quote['id']}", json=payload)

    assert response.status_code == 200
    assert response.get_json()["version"] == 2
    updated = response.get_json()["data"]
    assert updated["current_version"] == 2
    # 200×4,000=800,000 + 판비 60,000 → 공급 860,000, 부가세 86,000
    assert updated["current"]["supply_total"] == 860000
    assert updated["current"]["vat_total"] == 86000
    assert updated["current"]["grand_total"] == 946000

    version_one = client.get(f"/api/quotes/{quote['id']}/versions/1").get_json()["data"]
    assert version_one["items"][0]["quantity"] == 100
    assert version_one["grand_total"] == 528000


def test_version_history_lists_notes(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    client.put(f"/api/quotes/{quote['id']}", json=quote_payload(customer["id"], change_note="배송비 추가"))

    response = client.get(f"/api/quotes/{quote['id']}/versions")

    rows = response.get_json()["data"]
    assert [row["version"] for row in rows] == [1, 2]
    assert rows[0]["change_note"] == "최초 작성"
    assert rows[1]["change_note"] == "배송비 추가"


def test_compare_api_returns_item_and_total_differences(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    client.put(
        f"/api/quotes/{quote['id']}",
        json=quote_payload(
            customer["id"],
            items=[
                {
                    "name": "스테인리스 텀블러",
                    "spec": "350ml / 화이트",
                    "print_method": "실크인쇄",
                    "quantity": 150,
                    "unit_price": 4100,
                    "note": "",
                }
            ],
        ),
    )

    response = client.get(f"/api/quotes/{quote['id']}/compare?v1=1&v2=2")
    result = response.get_json()["data"]

    assert response.status_code == 200
    assert result["summary"]["item_changed"] == 1
    assert result["totals"]["grand_total"]["before"] == 528000
    assert result["totals"]["grand_total"]["after"] == 615000 + 60000 + 67500
    assert result["totals"]["grand_total"]["diff"] == 742500 - 528000


def test_compare_requires_two_versions(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])

    response = client.get(f"/api/quotes/{quote['id']}/compare?v1=1&v2=1")

    assert response.status_code == 400
    assert "v2" in response.get_json()["errors"]


def test_restore_version_creates_new_version_from_old_content(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    client.put(
        f"/api/quotes/{quote['id']}",
        json=quote_payload(
            customer["id"],
            items=[{"name": "텀블러", "quantity": 250, "unit_price": 3900}],
            extras=[],
        ),
    )

    response = client.post(f"/api/quotes/{quote['id']}/versions/1/restore", json={"change_note": "v1 기준 재견적"})

    assert response.status_code == 201
    body = response.get_json()
    assert body["version"] == 3
    assert body["data"]["current"]["items"][0]["quantity"] == 100
    assert body["data"]["current"]["grand_total"] == 528000
    assert body["data"]["current"]["change_note"] == "v1 기준 재견적"


def test_quote_validation_errors(client):
    customer = make_client(client)

    empty_items = quote_payload(customer["id"], items=[])
    response = client.post("/api/quotes", json=empty_items)
    assert response.status_code == 400
    assert "items" in response.get_json()["errors"]

    zero_quantity = quote_payload(
        customer["id"], items=[{"name": "텀블러", "quantity": 0, "unit_price": 1000}]
    )
    response = client.post("/api/quotes", json=zero_quantity)
    assert response.status_code == 400

    bad_status = quote_payload(customer["id"], status="보류")
    response = client.post("/api/quotes", json=bad_status)
    assert response.status_code == 400
    assert "status" in response.get_json()["errors"]

    missing_client = quote_payload(9999)
    response = client.post("/api/quotes", json=missing_client)
    assert response.status_code == 404


def test_quote_delete_removes_versions(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    client.put(f"/api/quotes/{quote['id']}", json=quote_payload(customer["id"]))

    response = client.delete(f"/api/quotes/{quote['id']}")

    assert response.status_code == 200
    assert client.get(f"/api/quotes/{quote['id']}").status_code == 404
    assert client.get(f"/api/quotes/{quote['id']}/versions").status_code == 404


def test_quote_search_and_status_filter(client):
    customer = make_client(client, name="한빛기획")
    make_quote(client, customer["id"], status="확정")
    make_quote(client, customer["id"], status="작성중")

    confirmed = client.get("/api/quotes?status=확정").get_json()["data"]
    searched = client.get("/api/quotes?q=한빛").get_json()["data"]

    assert len(confirmed) == 1
    assert confirmed[0]["status"] == "확정"
    assert len(searched) == 2


# ---------------------------------------------------------------------------
# 스케줄
# ---------------------------------------------------------------------------


def test_schedule_crud_and_status_change(client):
    customer = make_client(client)
    payload = {
        "title": "텀블러 시안 확인",
        "client_id": customer["id"],
        "stage": "시안확인",
        "start_date": TODAY.isoformat(),
        "due_date": (TODAY + timedelta(days=2)).isoformat(),
        "status": "예정",
        "manager_name": "김영업",
        "memo": "2안 비교",
    }
    response = client.post("/api/schedules", json=payload)
    assert response.status_code == 201
    schedule = response.get_json()["data"]
    assert schedule["dday_label"] == "D-2"
    assert schedule["client_name"] == "한빛기획"

    response = client.put(f"/api/schedules/{schedule['id']}", json={**payload, "title": "텀블러 시안 확정"})
    assert response.get_json()["data"]["title"] == "텀블러 시안 확정"

    response = client.post(f"/api/schedules/{schedule['id']}/status", json={"status": "완료"})
    assert response.get_json()["data"]["status"] == "완료"
    assert response.get_json()["data"]["is_done"] is True

    assert client.delete(f"/api/schedules/{schedule['id']}").status_code == 200
    assert client.get(f"/api/schedules/{schedule['id']}").status_code == 404


def test_schedule_filters_today_week_and_urgent(client):
    base = {
        "stage": "인쇄제작",
        "status": "진행중",
        "manager_name": "김영업",
    }
    client.post("/api/schedules", json={**base, "title": "오늘 마감", "due_date": TODAY.isoformat()})
    client.post("/api/schedules", json={**base, "title": "이틀 뒤", "due_date": (TODAY + timedelta(days=2)).isoformat()})
    client.post("/api/schedules", json={**base, "title": "어제 지연", "due_date": (TODAY - timedelta(days=1)).isoformat()})
    client.post("/api/schedules", json={**base, "title": "다음 주", "due_date": (TODAY + timedelta(days=10)).isoformat()})
    client.post(
        "/api/schedules",
        json={**base, "title": "완료된 일정", "status": "완료", "due_date": (TODAY - timedelta(days=3)).isoformat()},
    )

    today_rows = client.get("/api/schedules?scope=today").get_json()["data"]
    urgent_rows = client.get("/api/schedules?scope=urgent").get_json()["data"]
    week_rows = client.get("/api/schedules?scope=week").get_json()["data"]

    assert [row["title"] for row in today_rows] == ["오늘 마감"]
    urgent_titles = {row["title"] for row in urgent_rows}
    assert {"오늘 마감", "이틀 뒤", "어제 지연"} <= urgent_titles
    assert "다음 주" not in urgent_titles
    assert "완료된 일정" not in urgent_titles
    assert "오늘 마감" in {row["title"] for row in week_rows}


def test_schedule_dday_and_overdue_flags(client):
    client.post(
        "/api/schedules",
        json={"title": "지연 업무", "due_date": (TODAY - timedelta(days=2)).isoformat(), "status": "진행중"},
    )
    rows = client.get("/api/schedules").get_json()["data"]

    assert rows[0]["dday"] == -2
    assert rows[0]["dday_label"] == "D+2"
    assert rows[0]["is_overdue"] is True


def test_schedule_validation_date_order(client):
    response = client.post(
        "/api/schedules",
        json={
            "title": "",
            "stage": "없는단계",
            "start_date": "2026-12-10",
            "due_date": "2026-12-01",
            "status": "없는상태",
        },
    )
    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert {"title", "stage", "due_date", "status"} <= set(errors)


# ---------------------------------------------------------------------------
# 화면
# ---------------------------------------------------------------------------


def test_pages_render_core_screens(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    client.post(
        "/api/schedules",
        json={"title": "납품 일정", "due_date": TODAY.isoformat(), "status": "예정"},
    )

    pages = [
        "/",
        "/clients",
        f"/clients/{customer['id']}",
        "/clients/new",
        f"/clients/{customer['id']}/edit",
        "/products",
        "/products/new",
        "/quotes",
        "/quotes/new",
        f"/quotes/{quote['id']}",
        f"/quotes/{quote['id']}?version=1",
        f"/quotes/{quote['id']}/edit",
        f"/quotes/{quote['id']}/versions",
        f"/quotes/{quote['id']}/versions/1",
        f"/quotes/{quote['id']}/print",
        "/schedules",
        "/schedules?scope=today",
        "/schedules?scope=week",
        "/schedules?scope=urgent",
        "/schedules/new",
        "/proposals",
        "/settings",
    ]

    for path in pages:
        response = client.get(path)
        assert response.status_code == 200, path
        html = response.get_data(as_text=True)
        assert "판촉물" in html or "견 적 서" in html


def test_quote_form_page_offers_product_picker_and_edit_notice(client):
    customer = make_client(client)
    make_product(client)
    quote = make_quote(client, customer["id"])

    new_page = client.get("/quotes/new").get_data(as_text=True)
    edit_page = client.get(f"/quotes/{quote['id']}/edit").get_data(as_text=True)

    assert "제품 카탈로그에서 추가" in new_page
    assert "products-data" in new_page
    assert "v2" in edit_page
    assert "새 버전이 만들어지고" in edit_page


def test_print_view_contains_supplier_and_quote_totals(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    client.put(
        "/api/settings",
        json={
            "supplier_name": "판촉마루",
            "supplier_business_no": "456-78-90123",
            "supplier_phone": "02-555-9876",
            "supplier_bank": "우리은행 1002-345-678901",
        },
    )

    html = client.get(f"/quotes/{quote['id']}/print").get_data(as_text=True)

    assert "견 적 서" in html
    assert quote["quote_no"] in html
    assert "판촉마루" in html
    assert "528,000" in html
    assert "print-sheet" in html
    assert "@media print" not in html  # 인쇄 스타일은 CSS 파일에 있음


def test_dashboard_shows_summary_numbers(client):
    customer = make_client(client)
    make_quote(client, customer["id"])

    html = client.get("/").get_data(as_text=True)

    assert "이번 달 견적 금액" in html
    assert "528,000원" in html
    assert "한빛기획" in html


def test_draft_totals_ignores_blank_rows():
    totals = draft_totals(
        {
            "items": [
                {"name": "", "spec": "", "quantity": "1", "unit_price": ""},
                {"name": "텀블러", "quantity": "10", "unit_price": "1000"},
            ],
            "extras": [{"label": "", "amount": ""}],
        }
    )
    assert totals["supply_total"] == 10000
    assert totals["grand_total"] == 11000


# ---------------------------------------------------------------------------
# 제안서 PPT
# ---------------------------------------------------------------------------


def _slide_texts(stream: bytes) -> list[str]:
    presentation = Presentation(io.BytesIO(stream))
    texts: list[str] = []
    for slide in presentation.slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if shape.has_table:
                for row in shape.table.rows:
                    for cell in row.cells:
                        texts.append(cell.text)
    return texts


def test_proposal_pptx_from_products(client):
    customer = make_client(client, name="한빛기획")
    tumbler = make_product(client, name="스테인리스 텀블러 350ml")
    pen = make_product(client, name="3색 볼펜", category="사무용품", moq=500, base_price=900, plate_cost=40000, lead_days=5)

    response = client.post(
        "/api/proposals/pptx",
        json={
            "client_id": customer["id"],
            "title": "2026 신년 판촉물 제안",
            "purpose": "임직원 기념품으로 실용적인 2종을 제안드립니다.",
            "product_ids": [tumbler["id"], pen["id"]],
            "supplier": {"supplier_name": "판촉마루", "supplier_phone": "02-555-9876"},
        },
    )

    assert response.status_code == 200
    assert response.content_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    assert len(response.data) > 5000

    presentation = Presentation(io.BytesIO(response.data))
    assert len(presentation.slides) >= 6
    assert presentation.slide_width / presentation.slide_height == pytest.approx(16 / 9, rel=0.01)

    texts = _slide_texts(response.data)
    joined = "\n".join(texts)
    assert "2026 신년 판촉물 제안" in joined
    assert "한빛기획" in joined
    assert "스테인리스 텀블러 350ml" in joined
    assert "3색 볼펜" in joined
    assert "판촉마루" in joined
    assert "진행 일정" in joined


def test_proposal_pptx_from_quote_contains_totals(client):
    customer = make_client(client, name="대성유통")
    quote = make_quote(client, customer["id"])

    response = client.post(
        "/api/proposals/pptx",
        json={"client_id": customer["id"], "title": "판촉물 견적 제안", "quote_id": quote["id"]},
    )

    assert response.status_code == 200
    texts = _slide_texts(response.data)
    joined = "\n".join(texts)
    assert quote["quote_no"] in joined
    assert "528,000원" in joined
    assert "대성유통" in joined


def test_proposal_requires_client_and_products_or_quote(client):
    customer = make_client(client)

    response = client.post("/api/proposals/pptx", json={"title": "제안"})
    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert "client_id" in errors
    assert "product_ids" in errors

    response = client.post("/api/proposals/pptx", json={"client_id": customer["id"], "title": ""})
    assert response.status_code == 400
    assert "title" in response.get_json()["errors"]


def test_proposal_download_page_and_form_post(client):
    customer = make_client(client)
    product = make_product(client)

    page = client.get("/proposals").get_data(as_text=True)
    assert "제안서 PPT 다운로드" in page
    assert "슬라이드 구성" in page

    response = client.post(
        "/proposals/download",
        data={
            "client_id": str(customer["id"]),
            "title": "웹 폼 제안서",
            "product_ids": [str(product["id"])],
            "supplier_name": "판촉마루",
        },
    )
    assert response.status_code == 200
    assert response.data[:2] == b"PK"
    from urllib.parse import unquote

    disposition = unquote(response.headers.get("Content-Disposition", ""))
    assert "제안서_" in disposition
    assert ".pptx" in disposition


# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------


def test_settings_update_and_reflected_in_supplier_block(client):
    response = client.put(
        "/api/settings",
        json={"supplier_name": "판촉마루", "supplier_ceo": "정우성", "supplier_email": "sales@example.com"},
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["supplier_name"] == "판촉마루"

    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    html = client.get(f"/quotes/{quote['id']}/print").get_data(as_text=True)
    assert "판촉마루" in html
    assert "정우성" in html


# ---------------------------------------------------------------------------
# 스케줄 날짜 유틸
# ---------------------------------------------------------------------------


def test_scheduling_week_range_and_labels():
    monday, sunday = scheduling.week_range(date(2026, 12, 2))
    assert monday == date(2026, 11, 30)
    assert sunday == date(2026, 12, 6)
    assert scheduling.dday_label(0) == "D-Day"
    assert scheduling.dday_label(3) == "D-3"
    assert scheduling.dday_label(-1) == "D+1"
    assert scheduling.dday_label(None) == "-"


# ---------------------------------------------------------------------------
# 화면 폼(POST) 흐름
# ---------------------------------------------------------------------------


def test_client_form_post_creates_client(client):
    response = client.post(
        "/clients/new",
        data={"name": "폼상사", "manager_name": "김담당", "phone": "02-000-1111", "email": "form@example.com"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "폼상사" in html
    assert "김담당" in html


def test_quote_form_post_with_repeated_item_fields(client):
    customer = make_client(client)
    data = {
        "client_id": str(customer["id"]),
        "quote_date": TODAY.isoformat(),
        "valid_until": (TODAY + timedelta(days=10)).isoformat(),
        "manager_name": "김영업",
        "status": "작성중",
        "memo": "폼 등록 테스트",
        "item_name": ["텀블러", "볼펜"],
        "item_spec": ["350ml", "0.7mm"],
        "item_print_method": ["실크인쇄", "실크인쇄"],
        "item_quantity": ["10", "20"],
        "item_unit_price": ["1,000", "500"],
        "item_note": ["", ""],
        "extra_label": ["배송비"],
        "extra_amount": ["3,000"],
        "extra_note": [""],
    }

    response = client.post("/quotes/new", data=data, follow_redirects=True)

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "23,000" in html      # 공급가액
    assert "2,300" in html       # 부가세
    assert "25,300" in html      # 총합계
    assert "폼 등록 테스트" in html


def test_quote_edit_form_creates_new_version(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])
    data = {
        "client_id": str(customer["id"]),
        "quote_date": TODAY.isoformat(),
        "valid_until": (TODAY + timedelta(days=10)).isoformat(),
        "manager_name": "김영업",
        "status": "확정",
        "memo": "수정 폼",
        "change_note": "폼에서 수량 변경",
        "item_name": ["텀블러"],
        "item_spec": ["350ml"],
        "item_print_method": ["실크인쇄"],
        "item_quantity": ["300"],
        "item_unit_price": ["4000"],
        "item_note": [""],
        "extra_label": [""],
        "extra_amount": [""],
        "extra_note": [""],
    }

    response = client.post(f"/quotes/{quote['id']}/edit", data=data, follow_redirects=True)

    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "v2" in html
    assert "1,200,000" in html  # 300 × 4,000
    versions = client.get(f"/api/quotes/{quote['id']}/versions").get_json()["data"]
    assert versions[-1]["version"] == 2
    assert versions[-1]["change_note"] == "폼에서 수량 변경"
    assert versions[-1]["status"] == "확정"


def test_quote_form_validation_error_rerenders_with_message(client):
    customer = make_client(client)
    response = client.post(
        "/quotes/new",
        data={
            "client_id": str(customer["id"]),
            "quote_date": TODAY.isoformat(),
            "item_name": [""],
            "item_quantity": ["1"],
            "item_unit_price": [""],
        },
    )

    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert "품목을 한 개 이상 입력하세요" in html


def test_schedule_form_post_and_quick_status(client):
    customer = make_client(client)
    response = client.post(
        "/schedules/new",
        data={
            "title": "폼 일정",
            "client_id": str(customer["id"]),
            "stage": "미팅",
            "status": "예정",
            "start_date": TODAY.isoformat(),
            "due_date": TOMORROW.isoformat(),
            "manager_name": "김영업",
            "memo": "",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "폼 일정" in response.get_data(as_text=True)

    schedule = client.get("/api/schedules").get_json()["data"][0]
    response = client.post(
        f"/schedules/{schedule['id']}/status",
        data={"status": "진행중", "next": "/schedules"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert client.get(f"/api/schedules/{schedule['id']}").get_json()["data"]["status"] == "진행중"


def test_settings_form_post_and_client_delete_conflict_page(client):
    response = client.post(
        "/settings",
        data={"supplier_name": "폼공급사", "supplier_phone": "02-999-0000"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "폼공급사" in response.get_data(as_text=True)

    customer = make_client(client)
    make_quote(client, customer["id"])
    response = client.post(f"/clients/{customer['id']}/delete")
    assert response.status_code == 409
    assert "견적서" in response.get_data(as_text=True)


def test_quote_delete_form(client):
    customer = make_client(client)
    quote = make_quote(client, customer["id"])

    response = client.post(f"/quotes/{quote['id']}/delete", follow_redirects=True)

    assert response.status_code == 200
    assert "삭제했습니다" in response.get_data(as_text=True)
    assert client.get(f"/api/quotes/{quote['id']}").status_code == 404


# ---------------------------------------------------------------------------
# 거래처 담당자 (복수 담당자)
# ---------------------------------------------------------------------------


def make_contact(client, client_id, name="이서연", **overrides):
    payload = {
        "name": name,
        "role": "대리 · 구매팀",
        "phone": "010-1111-2222",
        "email": "seoyeon@hanbit.co.kr",
        "memo": "오전 통화 선호",
        "is_primary": False,
    }
    payload.update(overrides)
    response = client.post(f"/api/clients/{client_id}/contacts", json=payload)
    assert response.status_code == 201, response.get_json()
    return response.get_json()["data"]


def test_client_contacts_crud_and_primary(client):
    customer = make_client(client, manager_name="", phone="", email="")

    first = make_contact(client, customer["id"], name="이서연")
    second = make_contact(client, customer["id"], name="박준영", email="jy.park@hanbit.co.kr")
    assert first["is_primary"] == 1  # 첫 담당자는 자동으로 대표
    assert second["is_primary"] == 0

    rows = client.get(f"/api/clients/{customer['id']}/contacts").get_json()["data"]
    assert [row["name"] for row in rows] == ["이서연", "박준영"]

    response = client.post(f"/api/contacts/{second['id']}/primary")
    assert response.status_code == 200
    assert response.get_json()["data"]["is_primary"] == 1
    rows = client.get(f"/api/clients/{customer['id']}/contacts").get_json()["data"]
    assert [row["name"] for row in rows] == ["박준영", "이서연"]
    # 대표 담당자가 기존 clients 단일 담당자 칸에도 반영됨
    assert client.get(f"/api/clients/{customer['id']}").get_json()["data"]["manager_name"] == "박준영"

    # 대표 여부를 보내지 않는 수정은 기존 대표 지정을 유지한다
    response = client.put(
        f"/api/contacts/{second['id']}", json={"name": "박준영", "role": "과장", "email": "jy.park@hanbit.co.kr"}
    )
    assert response.get_json()["data"]["is_primary"] == 1

    response = client.put(
        f"/api/contacts/{first['id']}",
        json={"name": "이서연", "role": "과장 · 총무팀", "phone": "010-3333-4444", "email": "lee@hanbit.co.kr"},
    )
    assert response.status_code == 200
    assert response.get_json()["data"]["role"] == "과장 · 총무팀"

    response = client.delete(f"/api/contacts/{second['id']}")
    assert response.status_code == 200
    rows = client.get(f"/api/clients/{customer['id']}/contacts").get_json()["data"]
    assert [row["name"] for row in rows] == ["이서연"]
    assert rows[0]["is_primary"] == 1  # 대표가 지워지면 남은 담당자가 대표가 됨


def test_legacy_client_contact_is_migrated(client):
    customer = make_client(client, manager_name="정기존", phone="02-777-8888", email="old@hanbit.co.kr")

    rows = client.get(f"/api/clients/{customer['id']}/contacts").get_json()["data"]

    assert len(rows) == 1
    assert rows[0]["name"] == "정기존"
    assert rows[0]["email"] == "old@hanbit.co.kr"
    assert rows[0]["is_primary"] == 1


def test_contact_validation_requires_name_and_valid_email(client):
    customer = make_client(client)
    response = client.post(
        f"/api/clients/{customer['id']}/contacts", json={"name": "", "email": "not-an-email"}
    )
    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert "name" in errors
    assert "email" in errors


def test_quote_uses_selected_contact_and_defaults_to_primary(client):
    customer = make_client(client, manager_name="", phone="", email="")
    primary = make_contact(client, customer["id"], name="이서연", email="seoyeon@hanbit.co.kr")
    second = make_contact(client, customer["id"], name="박준영", email="jy.park@hanbit.co.kr")

    payload = quote_payload(customer["id"])
    payload["contact_id"] = second["id"]
    response = client.post("/api/quotes", json=payload)
    assert response.status_code == 201
    quote = response.get_json()["data"]
    assert quote["current"]["contact_id"] == second["id"]
    assert quote["current"]["contact_name"] == "박준영"
    assert quote["current"]["contact_email"] == "jy.park@hanbit.co.kr"

    default_quote = make_quote(client, customer["id"])
    assert default_quote["current"]["contact_name"] == "이서연"

    html = client.get(f"/quotes/{quote['id']}").get_data(as_text=True)
    assert "박준영" in html
    assert "jy.park@hanbit.co.kr" in html

    form = client.get("/quotes/new").get_data(as_text=True)
    assert 'id="contact_id"' in form
    assert "이서연" in form


def test_contact_form_pages(client):
    customer = make_client(client)
    response = client.post(
        f"/clients/{customer['id']}/contacts/new",
        data={"name": "최담당", "role": "차장", "phone": "010-5555-6666", "email": "choi@hanbit.co.kr"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "최담당" in html
    assert "대표" in html

    contact = client.get(f"/api/clients/{customer['id']}/contacts").get_json()["data"][0]
    response = client.post(
        f"/clients/{customer['id']}/contacts/{contact['id']}/edit",
        data={"name": "최담당", "role": "부장", "phone": "010-5555-6666", "email": "choi@hanbit.co.kr"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "부장" in response.get_data(as_text=True)


# ---------------------------------------------------------------------------
# 메일 보관 (읽기 전용)
# ---------------------------------------------------------------------------


def add_email(app, **overrides):
    from promo_quote import repository
    from promo_quote.db import get_db

    payload = {
        "direction": "received",
        "sender": "이서연 <seoyeon@hanbit.co.kr>",
        "recipients": "me@promoquote.co.kr",
        "subject": "텀블러 견적 문의",
        "body": "안녕하세요. 350ml 텀블러 300개 견적 부탁드립니다.",
        "sent_at": "2026-11-30 10:20:00",
        "folder": "INBOX",
        "naver_message_id": "<abc123@naver.com>",
        "attachments": [{"filename": "spec.pdf", "size": 2048, "content_type": "application/pdf"}],
    }
    payload.update(overrides)
    with app.app_context():
        email_id, created = repository.record_email(get_db(), payload)
    return email_id, created


def test_email_saved_and_matched_to_client_contact(app, client):
    customer = make_client(client, manager_name="", phone="", email="")
    make_contact(client, customer["id"], name="이서연", email="seoyeon@hanbit.co.kr")

    email_id, created = add_email(app)
    assert created is True

    response = client.get("/api/emails")
    assert response.status_code == 200
    rows = response.get_json()["data"]
    assert len(rows) == 1
    assert rows[0]["subject"] == "텀블러 견적 문의"
    assert rows[0]["client_id"] == customer["id"]
    assert rows[0]["client_name"] == "한빛기획"
    assert rows[0]["contact_name"] == "이서연"
    assert rows[0]["attachments"][0]["filename"] == "spec.pdf"

    detail = client.get(f"/api/emails/{email_id}").get_json()["data"]
    assert "300개" in detail["body"]
    assert detail["naver_message_id"] == "<abc123@naver.com>"


def test_email_naver_message_id_dedupes(app, client):
    add_email(app)
    _email_id, created = add_email(app, subject="같은 메일 다시 가져오기")
    assert created is False
    assert len(client.get("/api/emails").get_json()["data"]) == 1


def test_email_endpoints_are_read_only(app, client):
    email_id, _created = add_email(app)

    assert client.put(f"/api/emails/{email_id}", json={"subject": "수정"}).status_code == 405
    assert client.patch(f"/api/emails/{email_id}", json={"subject": "수정"}).status_code == 405
    assert client.delete(f"/api/emails/{email_id}").status_code == 405
    assert client.post(f"/api/emails/{email_id}", json={}).status_code == 405
    # 존재하지 않는 하위 경로도 열리지 않음
    assert client.delete("/api/emails").status_code == 405
    assert client.put("/api/emails", json={}).status_code == 405


def test_email_pages_render_without_edit_or_delete(client, app):
    email_id, _created = add_email(app)

    listing = client.get("/emails")
    assert listing.status_code == 200
    assert "텀블러 견적 문의" in listing.get_data(as_text=True)

    detail = client.get(f"/emails/{email_id}")
    assert detail.status_code == 200
    html = detail.get_data(as_text=True)
    assert "spec.pdf" in html
    assert "읽기 전용" in html
    assert "메일 수정" not in html
    assert f"/emails/{email_id}/delete" not in html
    assert f"/emails/{email_id}/edit" not in html


def test_email_sync_without_naver_configuration_returns_message(client, monkeypatch):
    monkeypatch.delenv("NAVER_EMAIL", raising=False)
    monkeypatch.delenv("NAVER_APP_PASSWORD", raising=False)

    response = client.post("/api/emails/sync")
    body = response.get_json()

    assert body["ok"] is False
    assert body["needs_configuration"] is True
    assert "NAVER_EMAIL" in body["message"]

    page = client.post("/emails/sync", data={"limit": "5"}, follow_redirects=True)
    assert page.status_code == 200
    assert "NAVER_EMAIL" in page.get_data(as_text=True)


def test_email_compose_validation_and_send_without_configuration(client, monkeypatch):
    monkeypatch.delenv("NAVER_EMAIL", raising=False)
    monkeypatch.delenv("NAVER_APP_PASSWORD", raising=False)

    response = client.post("/api/emails/send", json={"to": "bad", "subject": "", "body": ""})
    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert "to" in errors and "subject" in errors and "body" in errors

    response = client.post(
        "/api/emails/send",
        json={"to": "customer@example.com", "subject": "견적 안내", "body": "견적서 첨부드립니다."},
    )
    assert response.get_json()["needs_configuration"] is True
    assert client.get("/api/emails").get_json()["data"] == []


def test_mailer_parses_body_and_attachments():
    from promo_quote import mailer

    raw = (
        "From: =?UTF-8?B?7J207ISc7Jew?= <seoyeon@hanbit.co.kr>\n"
        "To: me@promoquote.co.kr\n"
        "Subject: =?UTF-8?B?7IKs7J207IWYIOyCrO2YiOy/sQ==?=\n"
        "Date: Mon, 30 Nov 2026 10:20:00 +0900\n"
        "Message-ID: <sample@naver.com>\n"
        "MIME-Version: 1.0\n"
        'Content-Type: multipart/mixed; boundary="BOUND"\n'
        "\n"
        "--BOUND\n"
        "Content-Type: text/plain; charset=utf-8\n"
        "\n"
        "안녕하세요. 견적 부탁드립니다.\n"
        "--BOUND\n"
        'Content-Type: application/pdf; name="spec.pdf"\n'
        'Content-Disposition: attachment; filename="spec.pdf"\n'
        "Content-Transfer-Encoding: base64\n"
        "\n"
        "cGRm\n"
        "--BOUND--\n"
    ).encode("utf-8")

    message = mailer.parse_message(raw)

    assert message["naver_message_id"] == "<sample@naver.com>"
    assert "견적 부탁드립니다" in message["body"]
    assert message["attachments"][0]["filename"] == "spec.pdf"
    assert message["attachments"][0]["size"] == 3
    assert message["sent_at"].startswith("2026-11-30")

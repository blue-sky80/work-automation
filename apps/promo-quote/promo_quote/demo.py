"""화면 확인용 예제 데이터."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from . import repository, validation


def _quote_payload(client_id: int, quote_date: str, valid_until: str, items, extras, manager="김영업", status="확정", memo=""):
    return validation.parse_quote_payload(
        {
            "client_id": client_id,
            "quote_date": quote_date,
            "valid_until": valid_until,
            "manager_name": manager,
            "status": status,
            "memo": memo,
            "items": items,
            "extras": extras,
        }
    )


def seed_demo(db: sqlite3.Connection) -> bool:
    if db.execute("SELECT COUNT(*) FROM clients").fetchone()[0]:
        return False

    today = date.today()
    clients = [
        {
            "name": "한빛기획",
            "business_no": "123-45-67890",
            "ceo_name": "김도현",
            "manager_name": "이서연",
            "phone": "02-555-1234",
            "email": "seoyeon@hanbit.co.kr",
            "address": "서울시 강남구 테헤란로 123, 5층",
            "memo": "창립 20주년 기념품 담당. 시안 수정 2회까지 요청.",
        },
        {
            "name": "대성유통",
            "business_no": "234-56-78901",
            "ceo_name": "김민수",
            "manager_name": "박준영",
            "phone": "031-777-2345",
            "email": "jy.park@daesung.co.kr",
            "address": "경기도 성남시 분당구 판교로 88",
            "memo": "매 분기 판촉물 발주. 납기 엄수.",
        },
        {
            "name": "미래커머스",
            "business_no": "345-67-89012",
            "ceo_name": "박지훈",
            "manager_name": "최유진",
            "phone": "010-3333-4455",
            "email": "yj.choi@miraecommerce.com",
            "address": "서울시 마포구 상암로 45",
            "memo": "신규 거래처. 첫 견적 진행 중.",
        },
    ]
    client_ids = [repository.create_client(db, data) for data in clients]

    products = [
        {
            "name": "스테인리스 텀블러 350ml",
            "category": "생활/텀블러",
            "spec": "350ml / 스테인리스 이중진공",
            "colors": "화이트, 블랙, 네이비",
            "moq": 100,
            "base_price": 4200,
            "print_methods": ["실크인쇄", "레이저인쇄"],
            "plate_cost": 60000,
            "lead_days": 7,
            "note": "보온 6시간. 개별 박스 포장 포함.",
        },
        {
            "name": "3색 볼펜 세트",
            "category": "사무용품",
            "spec": "0.7mm / ABS",
            "colors": "블루, 블랙, 실버",
            "moq": 500,
            "base_price": 900,
            "print_methods": ["실크인쇄"],
            "plate_cost": 40000,
            "lead_days": 5,
            "note": "로고 1도 인쇄 기준. 개별 OPP 포장.",
        },
        {
            "name": "캔버스 에코백",
            "category": "가방/에코백",
            "spec": "38 x 42cm / 12수 캔버스",
            "colors": "내추럴, 블랙",
            "moq": 200,
            "base_price": 2500,
            "print_methods": ["실크인쇄", "전사인쇄"],
            "plate_cost": 50000,
            "lead_days": 6,
            "note": "손잡이 길이 조절 가능. 2도 인쇄까지 가능.",
        },
        {
            "name": "무선 충전 패드 10W",
            "category": "디지털",
            "spec": "10W / ABS + 실리콘",
            "colors": "화이트, 블랙",
            "moq": 100,
            "base_price": 8900,
            "print_methods": ["UV인쇄", "레이저인쇄"],
            "plate_cost": 70000,
            "lead_days": 10,
            "note": "KC 인증 완료. USB-C 케이블 동봉.",
        },
        {
            "name": "접이식 우산 55cm",
            "category": "생활/텀블러",
            "spec": "55cm / 폴리에스터 190T",
            "colors": "네이비, 레드, 블랙",
            "moq": 100,
            "base_price": 6300,
            "print_methods": ["실크인쇄"],
            "plate_cost": 45000,
            "lead_days": 8,
            "note": "자동 개폐. 우산 커버 포함.",
        },
    ]
    for product in products:
        repository.create_product(db, product)

    quote_one = _quote_payload(
        client_ids[0],
        (today - timedelta(days=6)).isoformat(),
        (today + timedelta(days=8)).isoformat(),
        [
            {"name": "스테인리스 텀블러 350ml", "spec": "350ml / 화이트", "print_method": "실크인쇄", "quantity": 300, "unit_price": 4200, "note": "로고 1도"},
            {"name": "3색 볼펜 세트", "spec": "0.7mm / 블랙", "print_method": "실크인쇄", "quantity": 500, "unit_price": 900, "note": ""},
        ],
        [
            {"label": "인쇄판비", "amount": 100000, "note": "텀블러·볼펜 각 1판"},
            {"label": "배송비", "amount": 15000, "note": ""},
        ],
        memo="창립 20주년 기념품. 납품처: 본사 5층.",
    )
    quote_one_id = repository.create_quote(db, quote_one)

    quote_one_v2 = _quote_payload(
        client_ids[0],
        (today - timedelta(days=6)).isoformat(),
        (today + timedelta(days=8)).isoformat(),
        [
            {"name": "스테인리스 텀블러 350ml", "spec": "350ml / 화이트", "print_method": "실크인쇄", "quantity": 350, "unit_price": 4100, "note": "로고 1도"},
            {"name": "3색 볼펜 세트", "spec": "0.7mm / 블랙", "print_method": "실크인쇄", "quantity": 500, "unit_price": 900, "note": ""},
        ],
        [
            {"label": "인쇄판비", "amount": 100000, "note": "텀블러·볼펜 각 1판"},
            {"label": "배송비", "amount": 15000, "note": ""},
        ],
        memo="창립 20주년 기념품. 납품처: 본사 5층.",
    )
    repository.add_version(db, quote_one_id, quote_one_v2, "수량 300→350개, 텀블러 단가 조정")

    quote_two = _quote_payload(
        client_ids[1],
        (today - timedelta(days=2)).isoformat(),
        (today + timedelta(days=12)).isoformat(),
        [
            {"name": "캔버스 에코백", "spec": "38 x 42cm / 내추럴", "print_method": "실크인쇄", "quantity": 500, "unit_price": 2400, "note": "2도 인쇄"},
        ],
        [{"label": "인쇄판비", "amount": 50000, "note": ""}],
        manager="이영업",
        status="발송",
        memo="봄 시즌 사은품.",
    )
    quote_two_id = repository.create_quote(db, quote_two)

    quote_three = _quote_payload(
        client_ids[2],
        today.isoformat(),
        (today + timedelta(days=14)).isoformat(),
        [
            {"name": "무선 충전 패드 10W", "spec": "10W / 화이트", "print_method": "UV인쇄", "quantity": 200, "unit_price": 8800, "note": "양면 인쇄"},
        ],
        [{"label": "인쇄판비", "amount": 70000, "note": ""}],
        status="작성중",
        memo="신규 거래처 첫 견적.",
    )
    repository.create_quote(db, quote_three)

    schedules = [
        {
            "title": "한빛기획 텀블러 시안 확인",
            "client_id": client_ids[0],
            "quote_id": quote_one_id,
            "stage": "시안확인",
            "start_date": (today - timedelta(days=2)).isoformat(),
            "due_date": today.isoformat(),
            "status": "진행중",
            "manager_name": "김영업",
            "memo": "로고 1도 시안 2안 비교 요청",
        },
        {
            "title": "대성유통 에코백 인쇄 제작",
            "client_id": client_ids[1],
            "quote_id": quote_two_id,
            "stage": "인쇄제작",
            "start_date": today.isoformat(),
            "due_date": (today + timedelta(days=5)).isoformat(),
            "status": "예정",
            "manager_name": "이영업",
            "memo": "2도 인쇄, 색상 확인 필요",
        },
        {
            "title": "미래커머스 충전 패드 납품",
            "client_id": client_ids[2],
            "stage": "출고납품",
            "start_date": (today - timedelta(days=3)).isoformat(),
            "due_date": (today - timedelta(days=1)).isoformat(),
            "status": "지연",
            "manager_name": "김영업",
            "memo": "택배 지연, 고객사에 안내 완료",
        },
        {
            "title": "한빛기획 정기 미팅",
            "client_id": client_ids[0],
            "stage": "미팅",
            "start_date": (today + timedelta(days=3)).isoformat(),
            "due_date": (today + timedelta(days=3)).isoformat(),
            "status": "예정",
            "manager_name": "김영업",
            "memo": "2차 발주 논의",
        },
    ]
    for schedule in schedules:
        repository.create_schedule(db, schedule)

    repository.update_settings(
        db,
        {
            "supplier_name": "판촉마루",
            "supplier_business_no": "456-78-90123",
            "supplier_ceo": "정우성",
            "supplier_address": "서울시 성동구 성수이로 45, 3층",
            "supplier_phone": "02-555-9876",
            "supplier_email": "sales@panchokmaru.kr",
            "supplier_bank": "우리은행 1002-345-678901 (주)판촉마루",
            "supplier_note": "견적 유효기간 내 주문 시 동일 단가 적용",
        },
    )
    return True

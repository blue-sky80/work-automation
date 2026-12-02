# 판촉물 견적관리 (promo-quote)

판촉물 업체를 위한 **거래처 · 제품 카탈로그 · 견적서 버전관리 · 제작 스케줄 · 제안서(PPT)** 웹 프로그램입니다.
Flask + SQLite 기반이라 별도 DB 설치 없이 `python app.py` 한 번으로 실행됩니다.

## 주요 기능

| 모듈 | 내용 |
| --- | --- |
| 거래처 관리 | 업체명, 사업자등록번호, 대표자, 연락처, 이메일, 주소, 메모 / 등록·수정·검색·삭제, 거래처별 견적·일정 모아보기 |
| 담당자 관리 | 한 거래처에 여러 담당자(이름·직급/부서·전화·이메일·메모) 등록·수정·삭제, 대표 담당자 지정 / 기존 단일 담당자 정보는 첫 담당자로 자동 이전 |
| 메일 | 네이버 메일 IMAP 가져오기(거래처·담당자 자동 연결, 메시지 ID 중복 방지), SMTP 발송 기록 / 가져온 메일은 **읽기 전용**(수정·삭제 기능 없음) |
| 제품 관리 (카탈로그) | 제품명, 카테고리, 규격/소재, 색상, MOQ, 기준 단가, 지원 인쇄방식, 기본 인쇄판비, 제작 소요일, 특징 / 검색·카테고리 필터 |
| 견적서 | 거래처 선택 시 정보 자동 반영, 수신 담당자 선택(기본값: 대표 담당자), 견적번호 자동 채번(`PQ-YYYYMMDD-001`), 견적일·유효기간·담당자·상태, 품목별 수량×단가 자동 계산, 부가세 10% 자동, 인쇄판비·배송비 등 추가 비용 |
| 견적 버전관리 | 수정 저장 시 `v1 → v2 → v3…` 새 버전 생성(덮어쓰지 않음), 수정 사유 기록, 버전별 열람, 두 버전 변경 내역 비교(품목·수량·단가·총액), 이전 버전 기준 복원 |
| 스케줄 | 시안확인·인쇄제작·검수포장·출고납품·미팅 단계, 예정일·마감일, 상태(예정/진행중/완료/지연), 담당자, 거래처·견적 연결, 오늘/이번 주/전체/마감 임박·지연 필터와 D-day |
| 제안서 PPT | 거래처 + 추천 제품(복수) 또는 기존 견적서를 골라 16:9 `.pptx` 생성·다운로드 (python-pptx) |
| 인쇄 / PDF | A4 한국어 견적서 레이아웃(`@media print`), 브라우저 인쇄로 PDF 저장, 공급자 정보 설정 반영 |
| 설정 | 공급자 상호·사업자번호·대표자·주소·연락처·이메일·입금계좌·기본 안내문구 |

## 실행 방법

```bash
cd apps/promo-quote
python3 -m venv .venv && source .venv/bin/activate   # 선택
pip install -r ../../requirements.txt

# (선택) 화면 확인용 예제 데이터 — 빈 DB일 때만 들어갑니다
python3 -m flask --app app seed-demo

python3 app.py
# → http://127.0.0.1:5001
```

- 포트 변경: `PORT=8000 python3 app.py`
- DB 파일: `apps/promo-quote/data/promo_quote.db` (첫 실행 시 자동 생성, `.gitignore` 제외)
- 초기화: 앱을 끄고 `data/promo_quote.db` 삭제 후 다시 실행
- 백업: 위 DB 파일 하나만 복사하면 됩니다.

## 화면

| 경로 | 설명 |
| --- | --- |
| `/` | 대시보드(이번 달 견적 금액, 오늘·지연 일정, 최근 견적) |
| `/clients`, `/clients/<id>` | 거래처 목록·상세(견적/일정) |
| `/products` | 제품 카탈로그 (카드형, 카테고리 필터) |
| `/quotes`, `/quotes/new` | 견적서 목록·작성 |
| `/quotes/<id>` | 견적 상세(버전 선택, 복원) |
| `/quotes/<id>/edit` | 수정 = 새 버전 저장 (수정 사유 입력) |
| `/quotes/<id>/versions` | 버전 이력 + 비교 선택 |
| `/quotes/<id>/compare?v1=1&v2=2` | 두 버전 변경 내역 |
| `/quotes/<id>/print` | A4 인쇄 / PDF 저장 뷰 |
| `/schedules` | 스케줄 (오늘/이번 주/마감 임박·지연 탭) |
| `/proposals` | 제안서 PPT 만들기 |
| `/clients/<id>/contacts/new` | 담당자 등록·수정 |
| `/emails`, `/emails/<id>` | 보관한 메일 목록·상세(읽기 전용) |
| `/emails/compose` | 네이버 메일로 보내기 |
| `/settings` | 공급자 정보 |

## 네이버 메일 연동

`.env`(또는 실행 환경변수)에 아래 값을 넣습니다. 비밀번호는 코드·DB·화면에 저장하지 않습니다.

```bash
NAVER_EMAIL=myid@naver.com
NAVER_APP_PASSWORD=네이버_앱_비밀번호
```

- 네이버 메일 환경설정에서 IMAP/SMTP 사용을 켜고, 2단계 인증을 쓰는 경우 앱 비밀번호를 발급받습니다.
- 값이 없으면 화면에 안내 메시지가 나오고 가져오기·보내기는 실행되지 않습니다.
- 가져온 메일은 `emails` 테이블에 보관되며, 화면에서는 조회만 됩니다. 수정·삭제 API는 제공하지 않습니다.

## 견적 버전 규칙

1. 견적서를 처음 등록하면 **v1(최초 작성)** 이 만들어집니다.
2. 수정 화면에서 저장하면 기존 행을 고치지 않고 **현재 버전 + 1** 의 새 버전을 추가합니다. 이전 버전은 그대로 남습니다.
3. 버전에는 견적일·유효기간·담당자·상태·비고, 품목, 추가 비용, **거래처 정보 스냅샷**, 금액 합계, 수정 사유, 저장 시각이 함께 보관됩니다.
4. “이 버전으로 복원”은 그 버전 내용을 복사해 **새 버전**을 만듭니다(과거 이력은 유지).
5. 비교 화면은 품명·규격·인쇄방식 기준으로 품목을 짝지어 추가/삭제/수량·단가·공급가액 변경과 공급가액·부가세·총합계 차이를 보여줍니다.

## 제안서 슬라이드 구성 (16:9)

1. 표지 — 수신 거래처, 제안명, 날짜, 공급사
2. 제안 요약 — 제안 목적/인사말, 추천 포인트(품목 수, 카테고리, 제작 기간, MOQ, 견적 금액)
3. 추천 제품 비교표 — 품명·규격·MOQ·인쇄·단가·제작기간 (8종 단위로 분할)
4. 제품별 상세 — 규격·색상·MOQ·인쇄·판비·제작기간·기준단가 (또는 견적서 선택 시 견적 요약 표와 합계)
5. 진행 일정 — 시안 확인 → 인쇄 제작 → 검수·포장 → 출고·납품
6. 마무리 — 인사와 공급사 연락처·계좌

## JSON API

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET/POST | `/api/clients` | 거래처 목록·등록 |
| GET/PUT/DELETE | `/api/clients/<id>` | 거래처 조회·수정·삭제 |
| GET/POST | `/api/products` | 제품 목록(`q`, `category`)·등록 |
| GET/PUT/DELETE | `/api/products/<id>` | 제품 조회·수정·삭제 |
| GET/POST | `/api/quotes` | 견적 목록(`q`, `status`, `client_id`)·등록(v1 생성) |
| GET/PUT/DELETE | `/api/quotes/<id>` | 견적 조회·수정(**PUT = 새 버전**)·삭제 |
| GET | `/api/quotes/<id>/versions` | 버전 목록 |
| GET | `/api/quotes/<id>/versions/<v>` | 특정 버전 |
| POST | `/api/quotes/<id>/versions/<v>/restore` | 해당 버전 기준 새 버전 생성 |
| GET | `/api/quotes/<id>/compare?v1=&v2=` | 버전 비교 |
| GET/POST | `/api/schedules` | 스케줄 목록(`scope=all\|today\|week\|urgent\|done`)·등록 |
| GET/PUT/DELETE | `/api/schedules/<id>` | 스케줄 조회·수정·삭제 |
| POST | `/api/schedules/<id>/status` | 상태만 변경 |
| POST | `/api/proposals/pptx` | 제안서 `.pptx` 다운로드 |
| GET/PUT | `/api/settings` | 공급자 정보 |
| GET | `/api/meta` | 상태·카테고리·단계 목록 |

응답은 `{"ok": true, "data": …}` 형식이고, 검증 오류는 `400`과 `{"ok": false, "errors": {필드: 메시지}}` 입니다.

### 요청 예시

```bash
curl -X POST http://127.0.0.1:5001/api/quotes \
  -H 'Content-Type: application/json' \
  -d '{
    "client_id": 1,
    "quote_date": "2026-12-02",
    "valid_until": "2026-12-16",
    "manager_name": "김영업",
    "status": "작성중",
    "items": [
      {"name": "스테인리스 텀블러", "spec": "350ml / 화이트", "print_method": "실크인쇄",
       "quantity": 300, "unit_price": 4200, "note": "로고 1도"}
    ],
    "extras": [{"label": "인쇄판비", "amount": 60000}]
  }'
```

## 테스트

```bash
# 저장소 루트에서
pytest tests/test_promo_quote.py -v
pytest -q          # 기존 템플릿 테스트 포함 전체
```

`tests/test_promo_quote.py` 는 금액 계산·부가세 반올림, 거래처/제품 CRUD, 견적 자동 채번·스냅샷·버전 생성·비교·복원, 스케줄 필터·D-day, 화면 렌더링·폼 전송, PPTX 응답(Content-Type 및 python-pptx로 열어 슬라이드/텍스트 확인)을 검증합니다.

## 구조

```
apps/promo-quote/
├── app.py                  # 실행 진입점
├── promo_quote/
│   ├── __init__.py         # create_app, 필터, CLI(init-db, seed-demo)
│   ├── db.py               # SQLite 스키마·연결
│   ├── repository.py       # 거래처·제품·견적 버전·스케줄·설정 저장소
│   ├── pricing.py          # 수량×단가, 부가세 10% 계산
│   ├── diff.py             # 버전 비교(품목 매칭·금액 차이)
│   ├── scheduling.py       # D-day, 오늘/주간/임박 필터
│   ├── validation.py       # 입력 검증
│   ├── proposal.py         # python-pptx 제안서 생성
│   ├── views.py            # 화면 라우트
│   ├── api.py              # JSON API
│   ├── demo.py             # 예제 데이터
│   ├── templates/          # Jinja2 화면
│   └── static/             # style.css, app.js
└── data/                   # SQLite DB (git 제외)
```

# work-automation

업무 자동화를 빠르게 시작하기 위한 **Python 템플릿** 저장소입니다.
CSV 같은 업무 데이터를 읽어 요약 리포트(텍스트·CSV·엑셀)를 만들고, 매일 같은 작업을
스크립트 한 줄로 돌리는 구조를 예제로 담았습니다.

## 폴더 구조

```
work-automation/
├── README.md
├── .gitignore
├── .env.example              # 환경변수 예시 (.env 로 복사해서 사용)
├── requirements.txt          # 의존성 목록
├── pytest.ini                # pytest 설정 (src, apps/promo-quote, apps/grid-trader 를 import 경로에 추가)
├── apps/
│   ├── promo-quote/          # 판촉물 업체용 견적관리 웹앱 (자세한 내용은 apps/promo-quote/README.md)
│   ├── grid-trader/          # 그리드 매매·백테스트 파이썬 프로그램 (자세한 내용은 apps/grid-trader/README.md)
│   └── sudoku-android/       # 「스도쿠」 안드로이드 출시 준비 패키지 (Google Play APK/AAB 빌드·출시 가이드, apps/sudoku-android/README.md)
├── data/
│   └── sample_sales.csv      # 예제 데이터
├── src/
│   └── automation/
│       ├── __init__.py
│       ├── config.py         # .env / 환경변수 설정 로더
│       └── reporter.py       # CSV 요약 리포트 생성 모듈
├── scripts/
│   └── run_daily_report.py   # 일일 리포트 실행 엔트리포인트
├── tests/
│   ├── test_reporter.py      # reporter 단위 테스트
│   ├── test_config.py        # config 단위 테스트
│   ├── test_promo_quote.py   # 판촉물 앱 테스트 (거래처·제품·견적 버전·스케줄·PPT)
│   └── test_grid_trader.py   # 그리드 매매 테스트 (갭 계산·엔진·백테스트·KIS 모의 응답)
└── .github/
    └── workflows/
        └── ci.yml            # main push / PR 시 pytest 자동 실행
```

## 무엇을 하는 템플릿인가

1. `data/sample_sales.csv` 같은 표 형식 데이터를 읽고
2. 행·열 수와 숫자 열의 합계·평균·최소·최대를 계산해
3. 사람이 읽는 텍스트 리포트 또는 CSV/엑셀 파일로 저장합니다.

새 자동화를 만들 때는 `src/automation/` 아래에 모듈을 추가하고,
`scripts/` 에 실행 스크립트를 하나 더 두는 식으로 확장하면 됩니다.

## 앱: 판촉물 견적관리 (`apps/promo-quote`)

판촉물 업체 운영을 위한 **거래처 · 제품 카탈로그 · 견적서 버전관리 · 제작 스케줄 · 제안서(PPT)** 웹 프로그램입니다.
Flask + SQLite로 만들어 별도 DB 없이 실행됩니다.

```bash
cd apps/promo-quote
pip install -r ../../requirements.txt
python3 -m flask --app app seed-demo   # (선택) 예제 데이터
python3 app.py                         # http://127.0.0.1:5001
```

- 거래처/제품 등록 → 견적서 작성(금액·부가세 자동 계산) → 수정 시 `v2`, `v3` 새 버전 보관 → 버전 비교·복원
- 스케줄(시안·제작·검수·납품) D-day 관리, 오늘/이번 주/지연 필터
- 거래처와 추천 제품(또는 견적서)을 골라 **제안서 `.pptx` 다운로드**
- A4 인쇄 레이아웃으로 견적서 출력·PDF 저장

자세한 기능, 화면, API, 데이터 위치는 [apps/promo-quote/README.md](apps/promo-quote/README.md)를 참고하세요.

## 앱: 그리드 매매·백테스트 (`apps/grid-trader`)

주가가 오르내릴 때 일정 간격마다 자동으로 사고팔아 변동을 수익으로 바꾸는 **그리드 매매**
프로그램입니다. 자동 갭 계산, OHLCV 백테스트(수익률·MDD·승률), API 키 없이 돌아가는
모의매매, 한국투자증권 Open API 연동(모의/실전 분리)까지 한 패키지에 들어 있습니다.

```bash
cd apps/grid-trader
pip install -r ../../requirements.txt

python3 -m grid_trader auto-gap --csv data/sample_ohlcv.csv --steps 20   # 자동 갭/레벨
python3 -m grid_trader backtest --csv data/sample_ohlcv.csv --steps 20   # 백테스트
python3 -m grid_trader trade --symbol 005930 --price 70000 --paper --once # 모의매매
```

- 과거 고점/저점 범위 또는 ATR(변동성)으로 **칸 간격을 자동 계산**(등차·등비·auto)
- 매수 체결 → 한 칸 위 자동 익절, 매도 체결 → 한 칸 아래 자동 매수, 중복 주문 방지
- 총 수익률·실현/미실현 손익·최대 낙폭(MDD)·체결 횟수·승률 리포트
- 기본은 모의투자(`paper`), 실제 주문은 `--live` 를 명시해야만 동작

자세한 사용법과 KIS 연동 설정은 [apps/grid-trader/README.md](apps/grid-trader/README.md)를 참고하세요.

## 앱: 스도쿠 Android (`apps/sudoku-android`)

「스도쿠」(패키지 `com.opennoteworks.sudoku`, v1.0.0)를 Google Play에 올리기 위한 Android 출시 준비 패키지입니다.
웹 번들(`web/index.html`) + Android Gradle 셸 + AdMob·Firebase 설정 + 출시 가이드를 담고 있으며, 자세한 내용은 [apps/sudoku-android/README.md](apps/sudoku-android/README.md) 를 참고하세요.
실제 API 키(`firebase/firebase-config.json`)는 `.gitignore` 로 제외되어 있고, 커밋된 `web/index.html` 은 빈 설정(`{}`) 상태입니다.
Android 빌드 워크플로는 `apps/sudoku-android/ci/build-sudoku-android.yml` 에 보관되어 있습니다(저장소 루트 `.github/workflows/` 로 복사하면 GitHub Actions에서 자동 빌드).

## 로컬 실행 방법

### 1) 가상환경 준비

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2) 환경변수 설정

```bash
cp .env.example .env
```

`.env` 는 저장소에 커밋되지 않습니다(`.gitignore` 에 포함). 값이 없으면
`config.py` 의 기본값(`./reports`, `INFO`, `Asia/Seoul`, 타임아웃 10초)이 쓰입니다.

### 3) 리포트 생성

```bash
# 텍스트 리포트 (기본값)
python scripts/run_daily_report.py

# 입력 파일·형식 지정
python scripts/run_daily_report.py --input data/sample_sales.csv --format csv
python scripts/run_daily_report.py --format xlsx --output-dir reports
```

결과 파일은 `reports/daily_report_YYYYMMDD.<확장자>` 로 저장되고, 텍스트 형식은
화면에도 함께 출력됩니다.

| 옵션 | 설명 | 기본값 |
| --- | --- | --- |
| `--input` | 입력 CSV 경로 | `data/sample_sales.csv` |
| `--output-dir` | 결과 저장 폴더 | `.env` 의 `AUTOMATION_REPORT_OUTPUT_DIR` (`./reports`) |
| `--format` | `text` / `csv` / `xlsx` | `text` |
| `-v`, `--verbose` | 디버그 로그 출력 | 꺼짐 |

## 테스트

```bash
pytest
```

`pytest.ini` 의 `pythonpath = src apps/promo-quote apps/grid-trader` 설정 덕분에 별도 설치 없이 세 패키지를 모두 import 할 수 있습니다.
특정 파일만 돌리려면 `pytest tests/test_reporter.py -v` 처럼 실행합니다.

## CI

`.github/workflows/ci.yml` 은 `main` 브랜치 push 와 `main` 대상 PR 에서
Python 3.10·3.12 로 `pytest` 를 실행합니다. 실패하면 PR 이 빨간색으로 표시됩니다.

## 환경변수

| 변수 | 설명 | 기본값 |
| --- | --- | --- |
| `AUTOMATION_REPORT_OUTPUT_DIR` | 리포트 출력 경로 | `./reports` |
| `AUTOMATION_LOG_LEVEL` | 로그 레벨 (`DEBUG`~`CRITICAL`) | `INFO` |
| `AUTOMATION_TIMEZONE` | 기본 타임존 이름 | `Asia/Seoul` |
| `AUTOMATION_REQUESTS_TIMEOUT` | 외부 API 호출 타임아웃(초) | `10` |
| `EXTERNAL_API_URL` | 외부 API 주소(선택) | `https://api.example.com` |
| `EXTERNAL_API_KEY` | 외부 API 키(선택, **커밋 금지**) | (없음) |
| `KIS_APP_KEY` / `KIS_APP_SECRET` | 한국투자증권 Open API 앱키/시크릿 (선택, **커밋 금지**) | (없음) |
| `KIS_ACCOUNT` | 한국투자증권 계좌번호 (`12345678-01` 형식) | (없음) |
| `KIS_IS_PAPER` | `true`=모의투자 도메인, `false`=실전투자 도메인 | `true` |

## 주의사항

- `.env`, `*.xlsx` 결과물, `reports/` 디렉터리는 `.gitignore` 로 제외됩니다.
- 실제 업무 데이터를 커밋하지 마세요. 샘플 데이터만 저장소에 둡니다.

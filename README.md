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
├── pytest.ini                # pytest 설정 (src 를 import 경로에 추가)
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
│   └── test_config.py        # config 단위 테스트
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

`pytest.ini` 의 `pythonpath = src` 설정 덕분에 `src` 를 별도로 설치하지 않아도 됩니다.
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

## 주의사항

- `.env`, `*.xlsx` 결과물, `reports/` 디렉터리는 `.gitignore` 로 제외됩니다.
- 실제 업무 데이터를 커밋하지 마세요. 샘플 데이터만 저장소에 둡니다.

# 그리드 매매 · 백테스트 프로그램 (`apps/grid-trader`)

주가가 오르내릴 때 **일정 간격(그리드)마다 자동으로 사고팔아** 짧은 변동을 수익으로
바꾸는 전략을 만들고, 검증하고, 모의로 돌려 보는 파이썬 프로그램입니다.
외부 서버 없이 `python -m grid_trader` 한 줄로 실행됩니다.

- **자동 그리드 갭** — 과거 고점·저점 범위나 ATR(변동성)만 주면 칸 간격과 가격 레벨을 자동 계산
- **그리드 엔진** — 매수 체결 → 한 칸 위 자동 익절, 매도 체결 → 다시 한 칸 아래 매수, 중복 주문 방지
- **백테스트** — OHLCV CSV로 수익률·실현/미실현 손익·MDD·체결 횟수·승률 리포트
- **모의매매(PaperBroker)** — API 키 없이 안전하게 자동매매 흐름 연습
- **한국투자증권 Open API(KISBroker)** — 현재가·주문·잔고·체결 확인, 모의/실전 분리
- **안전장치** — 기본은 모의투자, 실전은 `--live` 를 명시해야만 동작, 손절·이탈 가드 포함

> ⚠️ 이 프로그램은 투자 판단을 돕는 **도구**입니다. 수익을 보장하지 않으며, 실제 주문의
> 결과(손실 포함)는 사용자 책임입니다. 처음에는 반드시 모의투자(`paper`)로 충분히 검증하세요.

---

## 1. 설치

이미 저장소 루트의 `requirements.txt` 에 필요한 패키지가 들어 있습니다.
이 프로그램 자체는 **표준 라이브러리만으로도 동작**하며, KIS 연동도 `urllib` 를 씁니다.

```bash
# 저장소 루트에서
python3 -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

VS Code에서 열었다면 터미널을 `apps/grid-trader` 로 이동해 아래 명령을 그대로 실행하면 됩니다.

---

## 2. 5분 안에 해 보기

### (1) 자동 그리드 갭 계산

```bash
cd apps/grid-trader
python3 -m grid_trader auto-gap --csv data/sample_ohlcv.csv --steps 20
```

- `--steps` 는 **칸 수**입니다(레벨 개수 = 칸 수 + 1).
- `--mode auto`(기본)는 범위 폭이 10% 이하면 등차, 넘으면 등비를 고릅니다.
  직접 고르려면 `--mode arithmetic`(고정 금액) 또는 `--mode percent`(고정 %)를 씁니다.
- 결과를 JSON으로 받으려면 `--json` 을 붙입니다.

```
그리드 방식 : percent (등비)
범위        : 43,998.29 ~ 76,111.45
칸 수/레벨  : 20칸 / 21개
칸 간격     : 1,551.80 (2.879%)
레벨(오름차순):
  [  0] 43,998.29
  [  1] 45,516.84
  ...
```

### (2) 백테스트

```bash
python3 -m grid_trader backtest --csv data/sample_ohlcv.csv \
    --steps 20 --cash 10000000 --amount-per-grid 100000
```

출력 항목: 총 수익률, 실현 손익, 미실현 손익, 최대 낙폭(MDD), 총 체결 횟수(매수/매도),
매도 승률, 건당 평균 손익, 수수료·세금, 최근 체결 내역.

```bash
# 체결 내역을 CSV로 저장
python3 -m grid_trader backtest --csv data/sample_ohlcv.csv --trades-csv out/trades.csv

# JSON 출력(다른 프로그램에서 쓰기)
python3 -m grid_trader backtest --csv data/sample_ohlcv.csv --json
```

### (3) 모의매매 (API 키 불필요)

```bash
# 1,000만 원 모의 자금, 005930(삼성전자) 70,000원 기준, 한 사이클만
python3 -m grid_trader trade --symbol 005930 --price 70000 --paper --once

# 10초마다 계속 돌리기 (Ctrl+C 로 중단)
python3 -m grid_trader trade --symbol 005930 --price 70000 --paper --poll 10
```

`--dry-run` 을 붙이면 주문을 실제로 보내지 않고 "보낼 주문"만 화면에 보여 줍니다.

---

## 3. 명령어 정리

```
python3 -m grid_trader auto-gap   [옵션]   # 자동 갭/레벨 계산만
python3 -m grid_trader backtest   [옵션]   # CSV로 백테스트
python3 -m grid_trader trade      [옵션]   # 모의/실전 자동매매
python3 -m grid_trader --help              # 전체 도움말
```

### 그리드 옵션 (세 명령 공통)

| 옵션 | 설명 | 기본값 |
| --- | --- | --- |
| `--csv PATH` | OHLCV CSV 경로 | 없음 |
| `--steps N` | 칸 수 (레벨 = N+1) | 20 |
| `--mode auto\|arithmetic\|percent` | 갭 방식 | auto |
| `--low`, `--high` | 그리드 하단·상단 가격(생략 시 데이터 최저/최고) | 데이터 기준 |
| `--lookback N` | 범위 계산에 쓸 최근 봉 수(0=전체) | 0 |
| `--price P` | CSV가 없을 때 현재가(± 범위, ATR 중심가) | 없음 |
| `--range-pct R` | CSV·범위가 없을 때 현재가 ±비율 | 0.10 |
| `--atr` | ATR 기반 자동 갭 사용 | 꺼짐 |
| `--tick-size` | 호가 단위: `krx`(국내주식 가격대별) / `0.01`(해외·코인) / 숫자 | `krx` |
| `--atr-multiplier M` | 간격 = ATR × M | 1.0 |
| `--atr-period N` | ATR 기간 | 14 |
| `--steps-down`, `--steps-up` | ATR 그리드의 하단·상단 칸 수 | 10 / 10 |

### 매매·백테스트 옵션

| 옵션 | 설명 | 기본값 |
| --- | --- | --- |
| `--cash` | 초기 자금(모의 자금) | 10,000,000 |
| `--amount-per-grid` | 칸당 매수 금액 | 100,000 |
| `--qty` | 칸당 고정 수량(지정 시 금액보다 우선) | 0 |
| `--fee-rate` | 수수료율 | 0.00015 (0.015%) |
| `--tax-rate` | 매도 거래세율 | 0 (필요 시 0.0018 등) |
| `--stop-loss-pct` | 하단 대비 이 비율 아래면 전량 청산 | 없음 |
| `--stop-loss-price` | 손절가 직접 지정 | 없음 |
| `--symbol` | 종목코드 (trade 필수) | — |
| `--broker paper\|kis` | 로컬 모의 / KIS | paper |
| `--live` | **KIS 실전투자 주문 허용** (위험) | 꺼짐 |
| `--once`, `--cycles N` | 실행 횟수 제한 | 무한 |
| `--poll SEC` | 조회 주기 | 10초 |
| `--trades-csv PATH` | 체결 내역 CSV 저장 | 없음 |
| `--json` | 결과를 JSON으로 출력 | 꺼짐 |

---

## 4. OHLCV CSV 형식

첫 줄이 헤더이고, 아래 열이 있으면 됩니다(영문·한글 모두 인식).

```csv
date,open,high,low,close,volume
2025-01-02,74000,75776.17,73357.33,75123.74,116548
2025-01-03,75123.74,75787.21,74832.81,75494.83,75901
```

- 날짜: `2025-01-02`, `2025/01/02`, `20250102`, `2025-01-02 15:30` 등
- 한글 헤더: `날짜,시가,고가,저가,종가,거래량`
- 저장소의 `data/sample_ohlcv.csv` 는 **연습용 랜덤 데이터**입니다(실제 시세 아님).
  다시 만들려면 `python3 scripts/make_sample_data.py`.

---

## 5. 전략 동작 방식

가격 레벨을 오름차순으로 만든 뒤:

1. 현재가 **아래** 레벨마다 매수 지정가 1건씩 배치(레벨당 1건, 중복 없음)
2. 매수 체결 → **한 칸 위** 레벨에 자동 익절 매도 1건
3. 매도 체결 → 다시 **한 칸 아래** 레벨에 매수 1건
4. 현금이 모자라면 현재가에 가까운(높은) 레벨부터 배치
5. 최상단 레벨은 위에 익절할 칸이 없으므로 매수하지 않음
6. 손절가 이탈 → 전량 청산 후 정지 / `halt_on_breach` 옵션 시 상·하단 이탈에도 정지

가격 레벨은 호가 단위로 반올림됩니다. 기본값 `--tick-size krx` 는 국내주식 가격대별
호가(2천원 미만 1원, 5천원 미만 5원, 2만원 미만 10원, 5만원 미만 50원, 20만원 미만 100원,
50만원 미만 500원, 그 이상 1,000원)를 따르므로 KIS 로 실제 주문해도 단가 오류가 나지
않습니다. 해외주식·코인은 `--tick-size 0.01` 처럼 지정하세요.

백테스트 체결 가정(미래 정보를 쓰지 않기 위한 보수적 규칙):

- 봉 시작 시점에 **이미 떠 있던 주문만** 그 봉에서 체결됩니다.
- 지정가 매수는 `저가 ≤ 주문가`, 매도는 `고가 ≥ 주문가` 일 때 **주문가**에 체결.
- 한 봉에서 매수·매도가 모두 걸리면 매수를 먼저 처리.
- 손절가는 봉의 저가가 닿으면 손절가에 청산.

> 봉 단위 시뮬레이션이므로 실제 체결가·체결 순서와 차이가 있을 수 있습니다.
> 수수료·세금은 `--fee-rate`, `--tax-rate` 로 반영하세요(기본 세금 0).

---

## 6. 한국투자증권(KIS) 연동

### 준비

1. [KIS Developers](https://apiportal.koreainvestment.com) 에서 앱키·앱시크릿·계좌번호 발급
2. `cp .env.example .env` 후 값을 채우기 (`.env` 는 커밋되지 않습니다)

```dotenv
KIS_APP_KEY=발급받은_앱키
KIS_APP_SECRET=발급받은_앱시크릿
KIS_ACCOUNT=12345678-01
KIS_IS_PAPER=true
```

### 실행

```bash
# KIS 모의투자 (모의 도메인 openapivts)
python3 -m grid_trader trade --symbol 005930 --broker kis --price 70000 --once

# 실전투자 — 실제 주문이 나갑니다. --live 를 직접 붙여야만 동작합니다.
python3 -m grid_trader trade --symbol 005930 --broker kis --live --once
```

구현된 REST 기능:

| 기능 | 경로 | 거래 ID(모의 / 실전) |
| --- | --- | --- |
| 토큰 발급 | `POST /oauth2/tokenP` | — |
| 주문 해시키 | `POST /uapi/hashkey` | — |
| 현재가 | `GET /uapi/domestic-stock/v1/quotations/inquire-price` | FHKST01010100 |
| 매수 주문 | `POST /uapi/domestic-stock/v1/trading/order-cash` | VTTC0802U / TTTC0802U |
| 매도 주문 | `POST /uapi/domestic-stock/v1/trading/order-cash` | VTTC0801U / TTTC0801U |
| 주문 취소 | `POST /uapi/domestic-stock/v1/trading/order-rvsecncl` | VTTC0803U / TTTC0803U |
| 체결 확인 | `GET /uapi/domestic-stock/v1/trading/inquire-daily-ccld` | VTTC8001R / TTTC8001R |
| 잔고 | `GET /uapi/domestic-stock/v1/trading/inquire-balance` | VTTC8434R / TTTC8434R |

- 토큰은 만료 전까지 재사용하고, 해시키는 주문 본문별로 캐시합니다.
- 앱키·계좌번호는 **절대 코드·커밋에 넣지 마세요**. `.env` 또는 OS 환경변수만 사용합니다.
- 이 저장소는 공개(Public)일 수 있으므로 `.env` 커밋 금지 규칙을 꼭 지키세요.

---

## 7. 파일 구조

```
apps/grid-trader/
├── README.md
├── .env.example                 # KIS 키 예시(.env 로 복사)
├── data/
│   └── sample_ohlcv.csv         # 연습용 OHLCV 250봉
├── scripts/
│   └── make_sample_data.py      # 샘플 데이터 재생성
└── grid_trader/
    ├── __main__.py              # python -m grid_trader 진입점
    ├── cli.py                   # auto-gap / backtest / trade 명령
    ├── gap.py                   # 자동 갭 계산(등차·등비·ATR)
    ├── engine.py                # 그리드 주문 사다리 상태 머신
    ├── backtest.py              # 백테스트 + 성과 지표
    ├── data.py                  # CSV 로더/샘플 생성
    ├── models.py                # Candle, GridPlan, OrderIntent 등
    ├── runner.py                # 실시간 자동매매 러너
    └── brokers/
        ├── base.py              # 브로커 인터페이스
        ├── paper.py             # PaperBroker(모의)
        └── kis.py               # KISBroker(한국투자증권 REST)
```

테스트는 저장소 루트의 `tests/test_grid_trader.py` 에 있습니다(61개).

```bash
# 저장소 루트에서
pytest tests/test_grid_trader.py -v
pytest -q            # 전체(기존 판촉물 앱·리포트 테스트 포함)
```

---

## 8. 자주 묻는 것

**Q. 종목코드는 어떻게 넣나요?**
국내 주식은 6자리 코드(`005930`). KIS 국내주식 API 기준입니다.

**Q. `--amount-per-grid 100000` 인데 주문이 1주만 나가요.**
금액을 현재가로 나눈 정수 주수로 주문합니다(예: 70,000원 주식 → 1주). 수량을 직접
정하려면 `--qty 3` 처럼 지정하세요.

**Q. 실전 주문이 너무 위험해 보여요.**
`--live` 없이는 KIS 모의 도메인만 쓰고, `--paper`(기본)는 로컬 모의 브로커라 실제 돈이
나가지 않습니다. `--dry-run` 은 주문 자체를 보내지 않습니다.

**Q. 수수료·세금 기본값이 실제와 다른가요?**
수수료 0.015%, 세금 0%로 두었습니다. 증권사·상품별로 다르므로 `--fee-rate`,
`--tax-rate` 로 맞춰 주세요.

**Q. 자동으로 계속 돌릴 수 있나요?**
`trade` 는 `--poll` 초 간격으로 계속 조회합니다. 서버에서 24시간 돌리려면 `systemd`
등으로 프로세스를 관리하세요(이 저장소에는 포함하지 않았습니다).

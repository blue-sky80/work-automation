# work-automation — 「필드노트」 공개 사이트 (`opennoteworks.com`)

`https://opennoteworks.com` 을 서빙하는 **공개(PUBLIC) 저장소**입니다.
GitHub Pages(`main` 브랜치 · `/` 루트)로 이 저장소 루트를 그대로 서빙하므로, 여기에는
**공개 사이트에 필요한 파일만** 둡니다. 실제 업무·인사 데이터가 섞일 수 있는 프로그램은
아래 비공개(PRIVATE) 저장소로 분리되어 있습니다.

| 저장소 | 공개 | 내용 |
| --- | --- | --- |
| `blue-sky80/work-automation` (이 저장소) | PUBLIC | 「필드노트」 공개 사이트 (`opennoteworks.com`) |
| `blue-sky80/sudoku-app` | PRIVATE | 「스도쿠」 Android 출시 패키지 (`com.opennoteworks.sudoku`) — 구 `apps/sudoku-android/` |
| `blue-sky80/other-projects` | PRIVATE | 설비 가동율(`equipment-oee`), 그리드 매매(`grid-trader`), 판촉물 견적(`promo-quote`), 팀원 관리(`team-manager`) |

## 폴더 구조

```
work-automation/
├── index.html                  # 필드노트 대문 (한국어)
├── CNAME                       # opennoteworks.com
├── robots.txt · sitemap.xml
├── ads.txt · app-ads.txt       # AdSense · AdMob
├── googlefd695c38e346956d.html # 서치콘솔 소유 확인
├── about/ · privacy/ · terms/  # 소개 · 개인정보처리방침 · 이용약관
├── apps/
│   ├── index.html              # 앱 목록
│   ├── global/                 # 통합 허브 (중국·일본 장소·가이드·지도·코스 플래너)
│   ├── china/xian-shanghai/    # 중국 시안·상하이 가이드 페이지
│   ├── japan/kagoshima/        # 일본 가고시마 가이드 페이지
│   ├── xian-hub/               # 구 주소 리다이렉트
│   └── sudoku/privacy/         # 「스도쿠」 앱 개인정보처리방침 (Google Play)
├── guides/ · en/               # 가이드 목록 · 영어 사이트
├── assets/hub/                 # 허브 데이터 소스(src/data)·이미지·정적 지도
├── scripts/                    # 허브·가이드·영어 페이지 빌드 스크립트
├── docs/                       # 세계관·캐릭터 문서
├── src/automation/ · data/ · scripts/run_daily_report.py
│                               # (기존) CSV 요약 리포트 Python 템플릿 예제
└── tests/                      # pytest 단위 테스트 + 페이지 무결성 검사 스크립트
```

## 페이지 빌드

허브 4종 페이지·가이드 개별 페이지·영어 페이지·사이트맵은 `assets/hub/` 데이터와 `scripts/` 로 재생성합니다.

```bash
python3 scripts/build_hub_data.py      # 허브 데이터 가공
python3 scripts/build_hub_pages.py     # 허브 페이지 생성
python3 scripts/build_guide_pages.py   # 가이드 개별 페이지 생성
python3 scripts/build_en_static.py     # 영어 정적 페이지
python3 scripts/build_en_guides.py     # 영어 가이드 페이지
python3 scripts/build_en_hubs.py       # 영어 허브 페이지
```

## 테스트

```bash
pytest                                       # 단위 테스트 (tests/test_config.py · test_reporter.py)
python3 tests/guide_pages_check.py           # 가이드 페이지·목록·sitemap 검증
python3 tests/guide_pages_check.py --live    # + 실제 URL 전수 HTTP 200 확인
python3 tests/repo_integrity_check.py        # 사이트 페이지·허브·가이드·운영 파일 무결성
```

`tests/*_check.py` 는 pytest 대상이 아니라 단독 실행 스크립트입니다(허브·지도·코너 등 화면/데이터 검사).

## 기존 템플릿 예제 (`src/automation`)

CSV 요약 리포트를 만드는 Python 템플릿이 함께 있습니다.

```bash
python scripts/run_daily_report.py --input data/sample_sales.csv --format text
```

| 변수 | 설명 |
| --- | --- |
| `AUTOMATION_REPORT_OUTPUT_DIR` | 리포트 출력 경로 (기본 `./reports`) |
| `AUTOMATION_LOG_LEVEL` | 로그 레벨 (기본 `INFO`) |
| `AUTOMATION_TIMEZONE` | 타임존 (기본 `Asia/Seoul`) |
| `EXTERNAL_API_KEY` · `KIS_APP_KEY` 등 | **커밋 금지** — `.env`(gitignore) 또는 GitHub Secret만 |

## 주의사항

- **공개 저장소**입니다. 비밀번호·API 키·실제 고객/인사 데이터를 커밋하지 마세요.
- 실제 데이터가 필요한 프로그램은 비공개 저장소(`sudoku-app`, `other-projects`)에만 둡니다.
- `.env`, `reports/`, `*.xlsx` 등은 `.gitignore`로 제외됩니다.

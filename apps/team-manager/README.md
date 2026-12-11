# 팀원 관리 프로그램 (`apps/team-manager`)

팀장·관리자가 **팀원 한 명의 인적사항부터 역할, 역량, 성과, 면담 기록, 컨디션까지**
한 곳에서 관리하고, 그 결과를 **엑셀 관리 문서**와 **직원별 관리 카드(HTML)** 로 바로
뽑아 쓸 수 있는 파이썬 프로그램입니다.

DB 설치가 필요 없습니다. 데이터는 `data/employees.json` 파일 하나에 저장되고,
`python app.py` 한 줄로 실행됩니다. (표준 라이브러리 + `openpyxl`만 사용)

> ⚠️ `data/` 폴더는 `.gitignore`에 있어 Git에 올라가지 않습니다. 인사정보가 들어가는
> 폴더이니 **공유 저장소·메신저에 그대로 올리지 말고**, 백업은 파일 복사로 하세요.
> 함께 들어 있는 예시 3명(김도현·왕샤오린·박세준)은 **모두 가상 인물**입니다.

---

## 1. 관리 항목 — 7대 영역

| # | 영역 | 담는 내용 | 왜 챙기나 |
| --- | --- | --- | --- |
| ① | 기본 인적사항·조직 | 사번, 이름, 영문/현지명, 파트, 직급·직책, 입사일, 근속, 생년월일, 연락처, 비상연락처, 고용형태, 체류자격 | 비상연락·인사 처리의 기본. 체류자격 만료는 미리 봐야 한다 |
| ② | 직무·R&R | 주 담당 업무, 백업(대체) 업무, 담당 설비·공정, 인수인계 대상 | 업무 공백을 막고, 일이 한 사람에게만 쌓이지 않게 한다 |
| ③ | 역량·스킬 | 직무·언어 숙련도 1~5단계, 자격·면허, 최근 교육, 추천 교육 | 누가 무엇을 할 수 있는지 알아야 일을 맡길 수 있다 |
| ④ | 목표·성과(KPI) | KPI, 가중치, 목표·실적, 달성률, 등급, 피드백 | 평가의 근거를 쌓아 두면 인사평가·보상에서 흔들리지 않는다 |
| ⑤ | 1on1·코칭 | 면담일, 유형, 주제, 팀원 고민, 팀장 조언, Action Item과 기한·상태 | 말한 것과 약속한 것을 남겨야 다음 면담이 이어진다 |
| ⑥ | 근태·건강 | 연차 발생·사용·잔여, 야근·휴일근무, 출장, 건강 유의사항 | 과로·연차 미사용을 조기에 발견한다 |
| ⑦ | 성향·특이사항 | 강점, 선호 업무 방식, 동기부여 포인트, 날짜별 칭찬·지도·경조사·컨디션 | 사람을 대하는 방식의 근거. 기억은 사라지고 기록은 남는다 |

이 7개 영역이 프로그램의 데이터 모델, 엑셀 6개 시트, HTML 카드에 그대로 반영되어 있습니다.

---

## 2. 설치와 실행

```bash
# 저장소 루트에서 (openpyxl 은 requirements.txt 에 포함)
pip install -r requirements.txt

cd apps/team-manager
python app.py
```

- 처음 실행하면 **예시 데이터 3명**을 넣을지 물어봅니다. `Y`를 누르면 바로 화면을 볼 수 있습니다.
- 실제 사용 시에는 예시 데이터를 지우고([9] → 덮어쓰기, 또는 `data/employees.json` 삭제) 본인 팀원을 넣으세요.
- 데이터 파일: `apps/team-manager/data/employees.json` (UTF-8 JSON, 사람이 읽고 고칠 수 있음)
- 백업: 위 파일 하나만 복사하면 끝. 되돌리려면 같은 위치에 다시 넣으면 됩니다.

### 메뉴

```
1. 팀 현황 요약        2. 팀원 목록
3. 팀원 상세 보기      4. 팀원 추가
5. 1on1 기록 추가      6. 특이사항 기록
7. 엑셀 관리 문서      8. 직원 카드(HTML)
9. 예시 데이터 넣기    0. 종료
```

출력 기본 경로는 `apps/team-manager/output/` 입니다. (엑셀 `팀원_종합_관리문서.xlsx`, 카드 `cards/`)

---

## 3. 커맨드라인(CLI)

메뉴 없이 한 줄씩 실행할 수도 있습니다. 스크립트·예약 작업에 쓰기 좋습니다.

```bash
cd apps/team-manager

python -m team_manager.cli init-sample                       # 예시 3명 넣기 (--force 로 덮어쓰기)
python -m team_manager.cli list                              # 전체 목록
python -m team_manager.cli list --part 기술파트 --query 설비  # 파트 필터 + 검색
python -m team_manager.cli summary                           # 팀 요약 + 관리 우선순위
python -m team_manager.cli view PS-1904                      # 한 명 상세

python -m team_manager.cli add --id PS-2301 --name 홍길동 --part 기술파트 \
       --position 사원 --hire 2023-03-02 --phone 010-0000-0000

python -m team_manager.cli add-1on1 PS-1904 --date 2026-12-11 --kind "정기 1on1" \
       --topic "연말 물량과 컨디션" --concerns "야근이 많다" \
       --advice "12월 특근 주 1회로 제한" --action "특근 계획 재조정" --due 2026-12-15

python -m team_manager.cli add-note PS-1904 --date 2026-12-11 --category 칭찬 \
       --title "병목 개선" --detail "대기시간 18% 감소"

python -m team_manager.cli add-kpi PS-1904 --kpi-name "설비 가동률" --weight 35 \
       --target 92 --actual 89.6            # 달성률 자동 계산
python -m team_manager.cli add-skill PS-2201 --skill-name "PLC" --level 4
python -m team_manager.cli add-role PS-2201 --area "예방점검" --kind 주담당
python -m team_manager.cli attendance PS-1904 --granted 15 --used 11.5 --overtime 42.5

python -m team_manager.cli export-excel -o ~/팀원_종합_관리문서.xlsx
python -m team_manager.cli export-card                    # 전원 카드 + index.html
python -m team_manager.cli export-card PS-1904            # 한 명만
```

- 낮을수록 좋은 지표(정지시간 등)는 `--achievement 78`처럼 **달성률을 직접** 넣으세요.
- 모든 명령은 `--data 다른경로.json` 으로 다른 파일을 쓸 수 있습니다.
- 스킬 등급: 1 기초 · 2 보조 가능 · 3 독립 수행 · 4 숙련·지도 가능 · 5 전문가
- 특이사항 구분: 칭찬 · 지도 · 경조사 · 컨디션 · 기타

---

## 4. 엑셀 관리 문서 (`export-excel`)

한 파일에 6개 시트. 인쇄는 A4 **가로**, **폭 맞춤**으로 미리 설정되어 있습니다.

| 시트 | 내용 |
| --- | --- |
| 📊 **팀_종합현황** | 요약 카드(인원·평균 KPI·최근 1on1·미완료 Action·우선순위), 팀원 요약표(필터 사용 가능), 파트별 현황, **이번 주 확인할 팀원**과 권장 조치 |
| 👤 **기본정보_및_R&R** | 팀원별 블록: 인적사항 12항목 → 역할 분담(주담당/백업·대체 대상) → 업무 성향·배려사항 → 자격·교육 |
| 🎯 **KPI_성과평가** | 팀 요약(가중 달성률·종합 등급) + KPI 상세(가중치·목표·실적·달성률 색상 표시·피드백) + 등급 기준표 |
| 💬 **1on1_면담기록부** | 면담 현황(최근 면담·경과일·미완료 Action) + 최근순 면담 일지 + 유형별 운영 팁 |
| 🛠️ **스킬_역량매트릭스** | 직무·언어 역량 매트릭스(1~5단계 색상), **백업·후계 관점 공백 위험**, 자격·교육 이력 |
| 📌 **특이사항_타임라인** | 구분별 건수, 최근순 타임라인(칭찬·지도·경조사·컨디션 색 구분), 직접 쓰는 관리자 메모칸 |

색만 봐도 상태가 읽히도록 만들었습니다.

- KPI 달성률 **100% 이상 초록**, **80% 미만 빨강**
- 연차 잔여 3일 이하(11~12월), 1on1 45일 경과, KPI 80% 미만은 대시보드 **관리 우선순위**에 자동 등장
- 역량 공백 위험 **높음(빨강) / 중간(주황) / 낮음(초록)**

---

## 5. 직원 관리 카드 (HTML)

`export-card` 는 팀원 한 명을 A4 1~2장 분량의 카드로 만듭니다. 브라우저에서 열고
`Ctrl+P` 로 인쇄하거나 PDF로 저장해 **1on1 자리에서 같이 보면서** 쓰기 좋습니다.

- 팀 전체: `output/cards/index.html` (목차) → 이름 클릭
- 구성: 요약 수치 4개 → 인적사항 → R&R → KPI(막대 그래프) → 1on1 기록과 Action 체크박스 → 역량 → 성향·배려사항 → 특이사항

---

## 6. 폴더 구조

```
apps/team-manager/
├── app.py                     대화형 메뉴 실행
├── README.md
├── data/
│   └── employees.json         실제 데이터 (Git 제외)
├── output/                    엑셀·카드 출력 (Git 제외)
└── team_manager/
    ├── models.py              dataclass 모델 (Employee, RoleAssignment, SkillItem,
    │                          KPIItem, OneOnOneLog, AttendanceRecord, TimelineNote)
    ├── storage.py             JSON 저장소 — CRUD·검색·필터·요약
    ├── sample_data.py         예시 3명 (가상)
    ├── exporter_excel.py      6시트 엑셀 생성 (openpyxl)
    ├── exporter_html.py       직원 카드 HTML 생성
    └── cli.py                 커맨드라인
```

---

## 7. 사용 리듬 (권장)

| 주기 | 할 일 |
| --- | --- |
| 매주 | [1] 팀 현황 → **관리 우선순위** 확인, 기한 지난 Action 처리 |
| 매월 | 전원 1on1 1회(30분) + 기록, 특이사항 정리, 엑셀 다시 뽑아 보관 |
| 분기 | KPI 진척 점검(`add-kpi`는 누적되므로 시트에서 최신 것 확인), 역량 등급 갱신 |
| 반기 | 평가 등급·피드백 확정 → 인사평가 자료로 사용, 추천 교육 정리 |
| 연말 | 연차 잔여 확인, 내년 목표·교육 계획 입력, 데이터 파일 백업 |

자세한 관리 방법은 함께 전달된 **`직원_관리_문서_가이드.md`** 를 참고하세요.

---

## 8. 테스트

```bash
# 저장소 루트에서
pytest tests/test_team_manager.py -q
```

데이터 CRUD·검색, 1on1/특이사항 추가, 모델 계산(달성률·연차·근속), 엑셀 6시트 생성,
HTML 카드 생성, CLI 전 명령을 검증합니다.

---

## 9. 주의사항

- 이 프로그램은 **관리자의 업무 기록 도구**입니다. 병명·가족사·금전 문제 같은 민감정보는
  업무 조정에 필요한 최소한만 적고, 파일 접근 범위를 제한하세요.
- 회사 인사규정·개인정보보호 방침이 우선입니다. 평가·징계 자료로 쓸 때는 사실 기록과
  의견을 구분해 두세요(가이드 문서 3장 참고).
- 데이터 파일은 암호가 걸려 있지 않습니다. 공용 PC에 두지 말고, 백업 파일도 같은 기준으로 관리하세요.

"""팀원 관리 프로그램 — 대화형 메뉴(CLI).

실행:
    cd apps/team-manager
    python app.py

화면(GUI)으로 쓰려면 아래 둘 중 하나를 쓰세요.
    - 실행하기.bat 더블클릭  또는  python gui_app.py
    - 이 파일을 ``python app.py --gui`` 로 실행

처음 실행하면 예시 데이터를 넣을지 묻습니다. (실제 데이터는 data/employees.json)
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

# `python app.py` 로 실행해도 패키지를 찾도록 경로 추가
sys.path.insert(0, str(Path(__file__).resolve().parent))

from team_manager.cli import DEFAULT_CARD_DIR, DEFAULT_EXCEL  # noqa: E402
from team_manager.exporter_excel import export_workbook  # noqa: E402
from team_manager.exporter_html import export_cards  # noqa: E402
from team_manager.models import (  # noqa: E402
    NOTE_CATEGORIES,
    ONEOONE_KINDS,
    ActionItem,
    Employee,
    OneOnOneLog,
    TimelineNote,
)
from team_manager.sample_data import build_sample_employees  # noqa: E402
from team_manager.storage import DEFAULT_DATA_PATH, EmployeeStore  # noqa: E402

TEAM_NAME = "생산지원팀"
MANAGER = "신동만"


def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    try:
        value = input(f"{prompt}{suffix}: ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise SystemExit(0)
    return value or default


def _ask_int(prompt: str, default: int, choices: list[int]) -> int:
    while True:
        raw = _ask(prompt, str(default))
        if raw.isdigit() and int(raw) in choices:
            return int(raw)
        print(f"  {choices} 중에서 숫자로 입력하세요.")


def _banner(store: EmployeeStore) -> None:
    line = "=" * 62
    print(f"\n{line}")
    print("  팀원 관리 프로그램  (team-manager)")
    print(f"  {TEAM_NAME} · 관리자 {MANAGER} · 팀원 {len(store)}명")
    print(f"  데이터: {store.path}")
    print(line)
    print("  1. 팀 현황 요약        2. 팀원 목록")
    print("  3. 팀원 상세 보기      4. 팀원 추가")
    print("  5. 1on1 기록 추가      6. 특이사항 기록")
    print("  7. 엑셀 관리 문서      8. 직원 카드(HTML)")
    print("  9. 예시 데이터 넣기    0. 종료")
    print("  ※ 마우스로 쓰는 화면: gui_app.py 실행 또는 실행하기.bat 더블클릭")
    print(line)


def _menu_summary(store: EmployeeStore) -> None:
    summary = store.summary()
    print(f"\n[팀 현황] 인원 {summary['headcount']}명 · 평균 KPI {summary['avg_kpi'] or '—'}%"
          f" · 최근 30일 1on1 {summary['recent_one_on_one']}명"
          f" · 미완료 Action {summary['open_actions']}건")
    for part, count in summary["parts"].items():
        print(f"  - {part}: {count}명")
    if summary["priority"]:
        print("\n[먼저 확인할 팀원]")
        for item in summary["priority"]:
            print(f"  · {item['name']} — " + " / ".join(item["reasons"]))
    print()


def _menu_list(store: EmployeeStore) -> None:
    rows = store.all()
    if not rows:
        print("\n등록된 팀원이 없습니다. [9] 예시 데이터를 넣거나 [4] 팀원 추가를 사용하세요.\n")
        return
    print()
    print(f"  {'사번':<10}{'이름':<10}{'파트':<16}{'직급':<8}{'KPI':>8}   최근 1on1")
    print("  " + "-" * 62)
    for emp in rows:
        latest = emp.latest_one_on_one
        score = "—" if emp.kpi_score is None else f"{emp.kpi_score:.1f}%"
        print(f"  {emp.emp_id:<10}{emp.name:<10}{emp.part:<16}{emp.position:<8}{score:>8}   {latest.date if latest else '기록 없음'}")
    print()


def _menu_view(store: EmployeeStore) -> None:
    emp_id = _ask("사번")
    try:
        emp = store.get(emp_id)
    except KeyError as error:
        print(f"\n{error.args[0]}\n")
        return
    latest = emp.latest_one_on_one
    print(f"\n── {emp.name} ({emp.emp_id}) ──")
    print(f"  {emp.part} {'/ ' + emp.position if emp.position else ''}")
    print(f"  입사 {emp.hire_date or '—'} · 근속 {emp.tenure_years if emp.tenure_years is not None else '—'}년")
    print(f"  KPI 달성률 {emp.kpi_score if emp.kpi_score is not None else '—'}% · 최근 1on1 {latest.date if latest else '기록 없음'}")
    print("  담당 업무: " + (", ".join(r.area for r in emp.roles) or "—"))
    if emp.open_actions:
        print("  미완료 Action:")
        for action in emp.open_actions:
            print(f"    - {action.text} (기한 {action.due or '미정'})")
    print()


def _menu_add(store: EmployeeStore) -> None:
    print("\n[팀원 추가] 빈 칸은 Enter로 넘어갑니다.")
    emp_id = _ask("사번 (예: PS-2301)")
    if not emp_id:
        print("사번은 필수입니다.\n")
        return
    name = _ask("이름")
    if not name:
        print("이름은 필수입니다.\n")
        return
    employee = Employee(
        emp_id=emp_id,
        name=name,
        part=_ask("파트", "생산관리파트"),
        position=_ask("직급", "사원"),
        title=_ask("직책(없으면 Enter)"),
        hire_date=_ask("입사일 YYYY-MM-DD", date.today().isoformat()),
        birth_date=_ask("생년월일 YYYY-MM-DD"),
        phone=_ask("연락처"),
        email=_ask("이메일"),
        emergency_contact=_ask("비상연락처"),
        employment_type=_ask("고용 형태(정규/계약)", "정규"),
        visa_status=_ask("체류자격(외국인만, 없으면 Enter)"),
    )
    try:
        store.add(employee)
    except ValueError as error:
        print(f"\n{error}\n")
        return
    print(f"\n추가 완료: {employee.name} ({employee.emp_id})\n")


def _menu_one_on_one(store: EmployeeStore) -> None:
    emp_id = _ask("사번")
    try:
        emp = store.get(emp_id)
    except KeyError as error:
        print(f"\n{error.args[0]}\n")
        return
    print(f"[{emp.name}] 1on1 기록")
    print("  유형: " + " / ".join(f"{i + 1}) {k}" for i, k in enumerate(ONEOONE_KINDS)))
    kind = ONEOONE_KINDS[_ask_int("유형 번호", 1, list(range(1, len(ONEOONE_KINDS) + 1))) - 1]
    log = OneOnOneLog(
        date=_ask("면담일 YYYY-MM-DD", date.today().isoformat()),
        kind=kind,
        topic=_ask("주제"),
        concerns=_ask("팀원 의견·고민"),
        advice=_ask("팀장 조언·합의"),
        manager=MANAGER,
    )
    action_text = _ask("Action Item(없으면 Enter)")
    if action_text:
        log.action_items.append(ActionItem(text=action_text, due=_ask("Action 기한 YYYY-MM-DD"), status="진행"))
    store.add_one_on_one(emp.emp_id, log)
    print(f"\n1on1 기록 저장: {emp.name} · {log.date} · {log.kind}\n")


def _menu_note(store: EmployeeStore) -> None:
    emp_id = _ask("사번")
    try:
        emp = store.get(emp_id)
    except KeyError as error:
        print(f"\n{error.args[0]}\n")
        return
    print("  구분: " + " / ".join(f"{i + 1}) {k}" for i, k in enumerate(NOTE_CATEGORIES)))
    category = NOTE_CATEGORIES[_ask_int("구분 번호", 5, list(range(1, len(NOTE_CATEGORIES) + 1))) - 1]
    note = TimelineNote(
        date=_ask("날짜 YYYY-MM-DD", date.today().isoformat()),
        category=category,
        title=_ask("제목"),
        detail=_ask("내용"),
        follow_up=_ask("후속 조치(없으면 Enter)"),
    )
    store.add_note(emp.emp_id, note)
    print(f"\n특이사항 저장: {emp.name} · {note.date} · [{note.category}] {note.title}\n")


def _menu_excel(store: EmployeeStore) -> None:
    if not store.all():
        print("\n팀원 데이터가 없습니다.\n")
        return
    path = Path(_ask("저장 경로", str(DEFAULT_EXCEL))).expanduser()
    try:
        saved = export_workbook(store.all(), path, team_name=TEAM_NAME, manager=MANAGER)
    except OSError as error:
        print(f"\n저장 실패: {error}\n")
        return
    print(f"\n엑셀 관리 문서를 만들었습니다: {saved}")
    print("  시트: 팀_종합현황 · 기본정보_및_R&R · KPI_성과평가 · 1on1_면담기록부 · 스킬_역량매트릭스 · 특이사항_타임라인\n")


def _menu_cards(store: EmployeeStore) -> None:
    if not store.all():
        print("\n팀원 데이터가 없습니다.\n")
        return
    outdir = Path(_ask("저장 폴더", str(DEFAULT_CARD_DIR))).expanduser()
    paths = export_cards(store.all(), outdir, team_name=TEAM_NAME, manager=MANAGER)
    print(f"\n직원 카드 {len(paths)}개를 만들었습니다: {outdir}")
    print(f"  브라우저에서 열기: {outdir / 'index.html'}\n")


def _menu_sample(store: EmployeeStore) -> None:
    if len(store) and _ask("기존 데이터를 덮어쓸까요? (y/N)", "N").lower() != "y":
        print("\n취소했습니다.\n")
        return
    count = store.seed(build_sample_employees(), overwrite=True)
    print(f"\n예시 데이터 {count}명을 넣었습니다. 이름·연락처는 모두 가상입니다.\n")


def main() -> int:
    store = EmployeeStore(DEFAULT_DATA_PATH)
    if not store.exists() or len(store) == 0:
        print("\n등록된 팀원이 없습니다.")
        if _ask("예시 데이터 3명을 넣고 시작할까요? (Y/n)", "Y").lower() != "n":
            store.seed(build_sample_employees(), overwrite=True)
            print(f"예시 데이터 {len(store)}명을 넣었습니다. (data/employees.json)")

    actions = {
        1: _menu_summary,
        2: _menu_list,
        3: _menu_view,
        4: _menu_add,
        5: _menu_one_on_one,
        6: _menu_note,
        7: _menu_excel,
        8: _menu_cards,
        9: _menu_sample,
    }
    while True:
        _banner(store)
        try:
            choice = _ask("선택", "0")
        except SystemExit:
            print("종료합니다.")
            return 0
        if choice == "0":
            print("종료합니다.")
            return 0
        if not choice.isdigit() or int(choice) not in actions:
            print("  1~9 또는 0을 입력하세요.\n")
            continue
        try:
            actions[int(choice)](store)
        except Exception as error:  # noqa: BLE001 - 메뉴는 어떤 오류에도 살아 있어야 함
            print(f"\n처리 중 오류: {error}\n")


if __name__ == "__main__":
    if "--gui" in sys.argv[1:]:  # 화면(GUI) 앱으로 실행
        from team_manager.gui import main as gui_main

        raise SystemExit(gui_main())
    raise SystemExit(main())

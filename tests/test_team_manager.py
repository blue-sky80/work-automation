"""team-manager 테스트.

실행:
    pytest tests/test_team_manager.py -q
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from openpyxl import load_workbook

from team_manager import (
    ActionItem,
    AttendanceRecord,
    Employee,
    EmployeeStore,
    KPIItem,
    OneOnOneLog,
    RoleAssignment,
    SkillItem,
    TimelineNote,
)
from team_manager.exporter_excel import SHEET_NAMES, export_workbook
from team_manager.exporter_html import export_card, export_cards, render_employee_card
from team_manager.models import to_date
from team_manager.sample_data import build_sample_employees

APP_DIR = Path(__file__).resolve().parents[1] / "apps" / "team-manager"


# --- 공통 -------------------------------------------------------------------


@pytest.fixture()
def samples() -> list[Employee]:
    return build_sample_employees()


@pytest.fixture()
def store(tmp_path: Path, samples: list[Employee]) -> EmployeeStore:
    s = EmployeeStore(tmp_path / "employees.json")
    s.seed(samples)
    return s


def make_employee(**kwargs) -> Employee:
    base = dict(
        emp_id="T-001",
        name="테스트",
        part="생산관리파트",
        position="사원",
        hire_date="2024-01-02",
        birth_date="1995-05-05",
        phone="010-0000-0000",
        email="t@example.com",
    )
    base.update(kwargs)
    return Employee(**base)


# --- 모델 -------------------------------------------------------------------


def test_kpi_achievement_is_computed_from_target_and_actual():
    kpi = KPIItem(name="가동률", weight=50, target="90%", actual="94.5%", target_value=90, actual_value=94.5)
    assert kpi.achievement == 105.0


def test_kpi_achievement_manual_override_wins():
    kpi = KPIItem(name="정지시간", target_value=12, actual_value=15.4, achievement_pct=78.0)
    assert kpi.achievement == 78.0


def test_kpi_without_numbers_has_no_achievement():
    assert KPIItem(name="정성 지표").achievement is None


def test_weighted_kpi_score(samples):
    jang = next(e for e in samples if e.name == "김도현")
    # (101.5*35 + 97.4*35 + 100*15 + 150*15) / 100
    expected = round((101.5 * 35 + 97.4 * 35 + 100 * 15 + 150 * 15) / 100, 1)
    assert jang.kpi_score == expected == 107.1


def test_attendance_remaining():
    record = AttendanceRecord(period="2026", annual_granted=15, annual_used=11.5)
    assert record.annual_remaining == 3.5


def test_skill_level_is_clamped():
    assert SkillItem(name="용접", level=9).level == 5
    assert SkillItem(name="용접", level=0).level == 1
    assert SkillItem(name="용접", level=4).level_label == "숙련·지도 가능"


def test_tenure_and_age(samples):
    jang = next(e for e in samples if e.name == "김도현")
    assert jang.tenure_years is not None and jang.tenure_years > 6
    assert jang.age == 35


def test_latest_one_on_one_and_days(samples):
    ma = next(e for e in samples if e.name == "왕샤오린")
    assert ma.latest_one_on_one.date == "2026-12-09"
    assert ma.days_since_one_on_one is not None


def test_open_actions_exclude_completed(samples):
    jang = next(e for e in samples if e.name == "김도현")
    assert all(a.status != "완료" for a in jang.open_actions)
    assert len(jang.open_actions) == 2


def test_action_item_overdue():
    old = ActionItem(text="확인", due=(date.today() - timedelta(days=3)).isoformat())
    future = ActionItem(text="확인", due=(date.today() + timedelta(days=3)).isoformat())
    done = ActionItem(text="확인", due=(date.today() - timedelta(days=3)).isoformat(), status="완료")
    assert old.is_overdue() is True
    assert future.is_overdue() is False
    assert done.is_overdue() is False


def test_priority_reasons_flags_low_kpi_and_no_one_on_one():
    emp = make_employee(
        kpis=[KPIItem(name="a", weight=100, target_value=100, actual_value=50)],
    )
    reasons = emp.priority_reasons()
    assert any("KPI" in r for r in reasons)
    assert any("1on1" in r for r in reasons)


def test_employee_dict_roundtrip(samples):
    jang = samples[0]
    clone = Employee.from_dict(jang.to_dict())
    assert clone.to_dict() == jang.to_dict()
    assert clone.roles[0].area == jang.roles[0].area
    assert clone.one_on_ones[0].action_items[0].text == jang.one_on_ones[0].action_items[0].text


def test_date_parsing():
    assert to_date("2026.12.11") == date(2026, 12, 11)
    assert to_date("2026/12/11") == date(2026, 12, 11)
    assert to_date("") is None
    assert to_date("이상한 값") is None


# --- 저장소 -----------------------------------------------------------------


def test_store_seed_and_count(store):
    assert len(store) == 3
    assert store.path.exists()


def test_store_get_missing_raises(store):
    with pytest.raises(KeyError):
        store.get("없는사번")


def test_store_add_and_duplicate(store):
    store.add(make_employee())
    assert len(store) == 4
    assert store.get("T-001").name == "테스트"
    with pytest.raises(ValueError):
        store.add(make_employee())


def test_store_add_requires_emp_id(store):
    with pytest.raises(ValueError):
        store.add(make_employee(emp_id=""))


def test_store_update(store):
    updated = store.update("PS-1904", phone="010-9999-9999", position="과장")
    assert updated.phone == "010-9999-9999"
    assert store.get("PS-1904").position == "과장"


def test_store_update_emp_id(store):
    store.update("PS-1904", emp_id="PS-1905")
    assert store.find("PS-1904") is None
    assert store.get("PS-1905").name == "김도현"


def test_store_remove(store):
    removed = store.remove("PS-2201")
    assert removed.name == "박세준"
    assert len(store) == 2


def test_store_filter_and_search(store):
    assert [e.name for e in store.list(part="기술파트")] == ["박세준"]
    assert [e.name for e in store.list(query="WIP")] == ["김도현"]
    assert [e.name for e in store.list(query="통역")] == ["왕샤오린"]
    assert store.list(query="없는사람") == []


def test_store_parts(store):
    assert store.parts() == {"기술파트": 1, "생산관리파트": 2}


def test_store_persistence(tmp_path, samples):
    path = tmp_path / "data.json"
    first = EmployeeStore(path)
    first.seed(samples)
    first.update("PS-1904", phone="010-1111-1111")

    second = EmployeeStore(path)
    assert len(second) == 3
    assert second.get("PS-1904").phone == "010-1111-1111"


def test_store_json_format(tmp_path, samples):
    path = tmp_path / "data.json"
    EmployeeStore(path).seed(samples)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["format"] == "team-manager/1"
    assert payload["count"] == 3
    assert payload["employees"][0]["emp_id"]


def test_store_add_one_on_one(store):
    log = OneOnOneLog(date="2026-12-10", kind="정기 1on1", topic="테스트 면담")
    store.add_one_on_one("PS-1904", log)
    assert len(store.get("PS-1904").one_on_ones) == 4
    assert store.get("PS-1904").latest_one_on_one.topic == "테스트 면담"


def test_store_add_one_on_one_requires_date(store):
    with pytest.raises(ValueError):
        store.add_one_on_one("PS-1904", OneOnOneLog(date=""))


def test_store_add_note(store):
    store.add_note("PS-2106", TimelineNote(date="2026-12-11", category="칭찬", title="테스트"))
    notes = store.get("PS-2106").timeline
    assert any(n.title == "테스트" for n in notes)


def test_store_add_note_requires_date(store):
    with pytest.raises(ValueError):
        store.add_note("PS-2106", TimelineNote(date="", title="x"))


def test_store_add_kpi_skill_role(store):
    store.add_kpi("PS-1904", KPIItem(name="새 지표", weight=10, target_value=100, actual_value=110))
    store.add_skill("PS-1904", SkillItem(name="공정관리", level=5, note="갱신"))
    store.add_skill("PS-1904", SkillItem(name="신규 역량", level=2))
    store.add_role("PS-1904", RoleAssignment(area="신규 업무", kind="백업", backup_for="왕샤오린"))
    emp = store.get("PS-1904")
    assert any(k.name == "새 지표" for k in emp.kpis)
    assert len([s for s in emp.skills if s.name == "공정관리"]) == 1
    assert any(s.name == "신규 역량" for s in emp.skills)
    assert any(r.area == "신규 업무" for r in emp.roles)


def test_store_attendance_upsert(store):
    store.set_attendance("PS-1904", AttendanceRecord(period="2026", annual_granted=15, annual_used=12))
    store.set_attendance("PS-1904", AttendanceRecord(period="2027", annual_granted=16, annual_used=0))
    records = store.get("PS-1904").attendance
    assert len(records) == 2
    assert store.get("PS-1904").current_attendance.period == "2027"


def test_store_summary(store):
    summary = store.summary()
    assert summary["headcount"] == 3
    assert summary["parts"]["생산관리파트"] == 2
    assert summary["avg_kpi"] is not None
    assert summary["open_actions"] >= 1
    assert isinstance(summary["priority"], list)


def test_store_seed_twice_requires_overwrite(store, samples):
    with pytest.raises(FileExistsError):
        store.seed(samples)
    assert store.seed(samples, overwrite=True) == 3


def test_store_empty_file_is_empty(tmp_path):
    store = EmployeeStore(tmp_path / "none.json")
    assert len(store) == 0
    assert store.all() == []


# --- 엑셀 -------------------------------------------------------------------


@pytest.fixture()
def workbook_path(tmp_path, samples):
    return export_workbook(samples, tmp_path / "팀원_종합_관리문서.xlsx")


def test_excel_has_six_sheets(workbook_path):
    wb = load_workbook(workbook_path)
    assert len(wb.sheetnames) == 6
    assert wb.sheetnames == list(SHEET_NAMES)


def test_excel_sheet_keywords(workbook_path):
    wb = load_workbook(workbook_path)
    joined = " ".join(wb.sheetnames)
    for keyword in ("팀_종합현황", "기본정보", "KPI", "1on1", "스킬", "특이사항"):
        assert keyword in joined


def test_excel_dashboard_content(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[0]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "팀원 종합 관리 현황" in text
    assert "김도현" in text and "왕샤오린" in text and "박세준" in text
    assert "관리 우선순위" in text
    assert ws.auto_filter.ref is not None


def test_excel_basic_info_sections(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[1]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "역할 분담" in text
    assert "업무 성향" in text
    assert "WIP" in text
    assert "E-7" in text


def test_excel_kpi_sheet(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[2]]
    values = [c.value for row in ws.iter_rows() for c in row]
    assert "재공(WIP) 적정 보유율" in values
    assert 35 in values  # 가중치
    assert "팀장 피드백" in values
    # 달성률 셀은 숫자 + 퍼센트 서식
    achieve_cells = [
        c for row in ws.iter_rows() for c in row if c.number_format.startswith("0.0") and isinstance(c.value, (int, float))
    ]
    assert achieve_cells


def test_excel_one_on_one_sheet(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[3]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "면담 일지" in text
    assert "Action Item" in text
    assert "2026-12-09" in text


def test_excel_skill_matrix(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[4]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "역량 매트릭스" in text
    assert "공백 위험" in text
    assert "전문가" in text


def test_excel_timeline_sheet(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[5]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "칭찬" in text
    assert "허리 통증 호소" in text
    assert "관리자 메모" in text


def test_excel_is_print_ready(workbook_path):
    wb = load_workbook(workbook_path)
    for ws in wb:
        assert ws.page_setup.orientation == "landscape"
        assert ws.sheet_properties.pageSetUpPr.fitToPage is True
        assert ws.sheet_view.showGridLines is False


def test_excel_creates_parent_dirs(tmp_path, samples):
    target = tmp_path / "깊은" / "폴더" / "문서.xlsx"
    export_workbook(samples, target)
    assert target.exists()


def test_excel_works_with_one_employee(tmp_path):
    path = export_workbook([make_employee()], tmp_path / "one.xlsx")
    wb = load_workbook(path)
    assert len(wb.sheetnames) == 6
    ws = wb[SHEET_NAMES[0]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "테스트" in text


# --- HTML -------------------------------------------------------------------


def test_html_card_contains_sections(samples):
    html = render_employee_card(samples[0])
    for expected in ("기본 인적사항", "역할 분담", "KPI", "1on1 면담 기록", "역량", "특이사항", "김도현"):
        assert expected in html
    assert html.startswith("<!DOCTYPE html>")


def test_html_card_escapes_input():
    emp = make_employee(name="<script>alert(1)</script>", phone="010")
    html = render_employee_card(emp)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_html_card_shows_actions_and_kpi(samples):
    html = render_employee_card(samples[0], as_of=date(2026, 12, 11))
    assert "107.1%" in html
    assert "설비 정지시간 로그" in html


def test_export_card_file(tmp_path, samples):
    path = export_card(samples[0], tmp_path / "card.html")
    assert path.exists()
    assert "김도현" in path.read_text(encoding="utf-8")


def test_export_cards_index(tmp_path, samples):
    paths = export_cards(samples, tmp_path / "cards")
    assert len(paths) == 3
    index = (tmp_path / "cards" / "index.html").read_text(encoding="utf-8")
    assert "김도현" in index and "왕샤오린" in index
    for path in paths:
        assert path.exists() and path.suffix == ".html"


# --- CLI --------------------------------------------------------------------


def run_cli(*args: str, data: Path | None = None) -> subprocess.CompletedProcess:
    cmd = [sys.executable, "-m", "team_manager.cli"]
    if data is not None:
        cmd += ["--data", str(data)]
    cmd += list(args)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(APP_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(cmd, cwd=APP_DIR, capture_output=True, text=True, env=env)


def test_cli_init_sample_and_list(tmp_path):
    data = tmp_path / "data.json"
    seeded = run_cli("init-sample", data=data)
    assert seeded.returncode == 0, seeded.stderr
    assert "3명" in seeded.stdout

    listed = run_cli("list", data=data)
    assert listed.returncode == 0
    assert "김도현" in listed.stdout and "왕샤오린" in listed.stdout

    again = run_cli("init-sample", data=data)
    assert again.returncode == 1  # 덮어쓰기 보호


def test_cli_summary_and_view(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    summary = run_cli("summary", data=data)
    assert summary.returncode == 0
    assert "평균 KPI" in summary.stdout

    view = run_cli("view", "PS-1904", data=data)
    assert view.returncode == 0
    assert "김도현" in view.stdout and "재공" in view.stdout

    missing = run_cli("view", "없는사번", data=data)
    assert missing.returncode == 2
    assert "찾을 수 없습니다" in missing.stderr


def test_cli_add_and_update(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    added = run_cli(
        "add", "--id", "PS-2301", "--name", "홍길동", "--part", "기술파트", "--position", "사원", data=data
    )
    assert added.returncode == 0, added.stderr
    view = run_cli("view", "PS-2301", data=data)
    assert "홍길동" in view.stdout

    updated = run_cli("update", "PS-2301", "--phone", "010-1234-5678", data=data)
    assert updated.returncode == 0
    assert "수정 완료" in updated.stdout


def test_cli_add_one_on_one_and_note(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    log = run_cli(
        "add-1on1", "PS-1904", "--date", "2026-12-11", "--kind", "정기 1on1",
        "--topic", "연말 점검", "--concerns", "야근", "--advice", "특근 제한",
        "--action", "특근 계획 재조정", "--due", "2026-12-18", data=data,
    )
    assert log.returncode == 0, log.stderr
    assert "1on1 기록 추가" in log.stdout

    note = run_cli(
        "add-note", "PS-1904", "--date", "2026-12-11", "--category", "칭찬",
        "--title", "개선 성과", "--detail", "대기시간 감소", data=data,
    )
    assert note.returncode == 0, note.stderr
    view = run_cli("view", "PS-1904", data=data)
    assert "연말 점검" in view.stdout
    assert "개선 성과" in view.stdout


def test_cli_add_kpi_skill_role_attendance(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    kpi = run_cli(
        "add-kpi", "PS-2201", "--kpi-name", "설비 가동률", "--weight", "20",
        "--target-value", "90", "--actual-value", "81", data=data,
    )
    assert kpi.returncode == 0, kpi.stderr
    assert "90.0%" in kpi.stdout

    skill = run_cli("add-skill", "PS-2201", "--skill-name", "PLC", "--level", "4", data=data)
    assert skill.returncode == 0
    role = run_cli("add-role", "PS-2201", "--area", "예방점검", "--kind", "주담당", data=data)
    assert role.returncode == 0
    att = run_cli("attendance", "PS-2201", "--granted", "15", "--used", "4", data=data)
    assert att.returncode == 0
    view = run_cli("view", "PS-2201", data=data)
    assert "PLC" in view.stdout


def test_cli_export_excel(tmp_path):
    data = tmp_path / "data.json"
    out = tmp_path / "out" / "문서.xlsx"
    run_cli("init-sample", data=data)
    result = run_cli("export-excel", "-o", str(out), data=data)
    assert result.returncode == 0, result.stderr
    assert out.exists()
    assert len(load_workbook(out).sheetnames) == 6


def test_cli_export_excel_without_data(tmp_path):
    result = run_cli("export-excel", "-o", str(tmp_path / "x.xlsx"), data=tmp_path / "empty.json")
    assert result.returncode == 1
    assert "데이터가 없습니다" in result.stdout


def test_cli_export_card(tmp_path):
    data = tmp_path / "data.json"
    outdir = tmp_path / "cards"
    run_cli("init-sample", data=data)
    result = run_cli("export-card", "--outdir", str(outdir), data=data)
    assert result.returncode == 0, result.stderr
    assert (outdir / "index.html").exists()
    single = run_cli("export-card", "PS-1904", "--outdir", str(outdir), data=data)
    assert single.returncode == 0
    assert any(outdir.glob("*PS-1904*.html"))


def test_cli_filter_options(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    result = run_cli("list", "--part", "기술파트", data=data)
    assert "박세준" in result.stdout and "김도현" not in result.stdout
    by_name = run_cli("list", "--sort", "kpi", data=data)
    assert by_name.returncode == 0


# --- GUI (tkinter 화면 앱) ---------------------------------------------------

from team_manager import gui as gui_module  # noqa: E402


def _display_available() -> bool:
    """이 환경에서 실제 tkinter 창을 만들 수 있는지."""
    if not gui_module.TK_AVAILABLE:
        return False
    try:
        root = gui_module.tk.Tk()
        root.destroy()
        return True
    except Exception:
        return False


GUI_READY = _display_available()
needs_display = pytest.mark.skipif(
    not GUI_READY, reason="tkinter 화면을 만들 수 없는 환경(GUI 테스트 생략)"
)


def test_gui_module_structure():
    assert callable(gui_module.main)
    assert hasattr(gui_module, "TeamManagerApp")
    assert gui_module.PART_ALL == "전체 파트"
    assert gui_module.TEAM_NAME == "생산지원팀"
    for name in (
        "stat_chips",
        "kpi_rows",
        "role_rows",
        "skill_rows",
        "one_on_one_rows",
        "timeline_rows",
        "attendance_values",
        "default_excel_path",
    ):
        assert callable(getattr(gui_module, name)), name
    # tkinter가 없는 환경에서도 import 자체는 되어야 한다.
    assert isinstance(gui_module.TK_AVAILABLE, bool)


def test_gui_to_number():
    assert gui_module.to_number("12.5") == 12.5
    assert gui_module.to_number("1,200") == 1200
    assert gui_module.to_number("85%") == 85
    assert gui_module.to_number("") is None
    assert gui_module.to_number("abc") is None
    assert gui_module.to_number(None) is None
    assert gui_module.number_text(9.5, "일") == "9.5일"
    assert gui_module.number_text(None) == "—"


def test_gui_needs_sample_data(tmp_path):
    store = EmployeeStore(tmp_path / "empty.json")
    store.load()
    assert gui_module.needs_sample_data(store) is True
    store.seed(build_sample_employees())
    assert gui_module.needs_sample_data(store) is False


def test_gui_part_values(store):
    values = gui_module.part_filter_values(store)
    assert values[0] == gui_module.PART_ALL
    assert "생산관리파트" in values and "기술파트" in values
    choices = gui_module.part_choices(store)
    assert "생산관리파트" in choices


def test_gui_employee_row_values(samples):
    emp = samples[0]
    name, meta, kpi = gui_module.employee_row_values(emp)
    assert name == emp.name
    assert emp.part in meta
    assert kpi.endswith("%") or kpi == "—"


def test_gui_stat_chips(samples):
    emp = samples[0]
    chips = gui_module.stat_chips(emp)
    assert [caption for caption, _value, _tone in chips] == [
        "KPI 달성률",
        "최근 1on1",
        "미완료 Action",
        "연차 잔여",
    ]
    assert chips[0][1].endswith("%")
    assert chips[2][1].endswith("건")


def test_gui_kpi_rows_and_summary(samples):
    emp = samples[0]
    rows = gui_module.kpi_rows(emp)
    assert len(rows) == len(emp.kpis)
    assert len(rows[0]) == 6
    summary = gui_module.kpi_summary(emp)
    assert summary["count"] == len(emp.kpis)
    assert summary["weight_sum"] == sum(k.weight for k in emp.kpis)
    assert summary["score_text"].endswith("%") or summary["score_text"] == "—"


def test_gui_role_rows(samples):
    emp = samples[0]
    rows = gui_module.role_rows(emp)
    assert len(rows) == len(emp.roles)
    assert all(row[0] in ("주담당", "백업") for row in rows)


def test_gui_action_rows(samples):
    emp = samples[0]
    log = emp.one_on_ones[0]
    rows = gui_module.action_rows(log)
    assert len(rows) == len(log.action_items)
    assert all(len(row) == 3 for row in rows)


def test_gui_one_on_one_rows_sorted(samples):
    emp = samples[0]
    rows = gui_module.one_on_one_rows(emp)
    assert len(rows) == len(emp.one_on_ones)
    dates = [row[1] for row in rows]
    assert dates == sorted(dates, reverse=True)
    index, _date, _kind, topic = rows[0]
    assert emp.one_on_ones[index].topic == topic


def test_gui_timeline_rows_sorted(samples):
    emp = samples[0]
    rows = gui_module.timeline_rows(emp)
    assert len(rows) == len(emp.timeline)
    dates = [row[1] for row in rows]
    assert dates == sorted(dates, reverse=True)
    assert all(row[2] in ("칭찬", "지도", "경조사", "컨디션", "기타") for row in rows)


def test_gui_skill_rows(samples):
    emp = samples[0]
    rows = gui_module.skill_rows(emp)
    assert len(rows) == len(emp.skills)
    assert "단계" in rows[0][2]


def test_gui_attendance_helpers(samples):
    emp = samples[0]
    record = emp.current_attendance
    values = gui_module.attendance_values(record)
    assert set(values) == {
        "annual_granted",
        "annual_used",
        "overtime_hours",
        "holiday_work_days",
        "business_trips",
        "note",
    }
    blank = gui_module.attendance_values(None)
    assert blank["annual_granted"] == ""
    periods = gui_module.attendance_periods(emp)
    assert record.period in periods
    assert str(date.today().year) in periods


def test_gui_condition_notes(samples):
    emp = samples[0]
    notes = gui_module.condition_notes(emp)
    assert isinstance(notes, list)
    assert all(len(item) == 2 for item in notes)


def test_gui_default_paths():
    assert gui_module.default_excel_path().name.endswith(".xlsx")
    assert gui_module.default_card_dir().name == "cards"


@needs_display
def test_gui_app_boots(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update_idletasks()
        assert "팀원 관리" in app.title()
        rows = app.employee_tree.get_children()
        assert len(rows) == len(app_store)
        assert app.current_id in rows
        # 목록에서 다른 팀원을 고르면 오른쪽 화면이 그 팀원으로 바뀐다
        other = rows[-1]
        app.employee_tree.selection_set(other)
        app._on_select_employee()
        assert app.current_id == other
        assert app.name_label.cget("text") == app_store.get(other).name
        # 탭 6개가 모두 붙어 있다
        assert len(app.notebook.tabs()) == 6
    finally:
        app.destroy()


@needs_display
def test_gui_app_empty_state(tmp_path):
    empty = EmployeeStore(tmp_path / "empty.json")
    empty.load()
    app = gui_module.TeamManagerApp(store=empty, auto_prompt=False)
    try:
        assert app.current_id is None
        assert "추가" in app.name_label.cget("text")
        assert len(app.employee_tree.get_children()) == 0
    finally:
        app.destroy()

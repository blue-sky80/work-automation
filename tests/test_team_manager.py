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
    rows = [k for k in jang.kpis if k.achievement is not None and k.weight > 0]
    expected = round(sum(k.achievement * k.weight for k in rows) / sum(k.weight for k in rows), 1)
    assert jang.kpi_score == expected

    # 가중치가 다르면 단순 평균과 달라져야 합니다.
    weighted = make_employee(
        kpis=[
            KPIItem(name="A", weight=90, target_value=100, actual_value=110),
            KPIItem(name="B", weight=10, target_value=100, actual_value=90),
        ]
    )
    assert weighted.kpi_score == 108.0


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
    emp = samples[0]
    html = render_employee_card(emp, as_of=date(2026, 12, 11))
    assert f"{emp.kpi_score:.1f}%" in html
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


# --- 연차 사용 내역 ---------------------------------------------------------

from team_manager import LeaveRecord  # noqa: E402
from team_manager import i18n  # noqa: E402
from team_manager.models import LEAVE_KINDS, LEAVE_STATUSES, compute_leave_days  # noqa: E402


def test_leave_days_half_day():
    assert compute_leave_days("오전반차", "2026-12-11", "2026-12-11") == 0.5
    assert compute_leave_days("오후반차", "2026-12-11") == 0.5


def test_leave_days_counts_weekdays_only():
    # 2026-12-11(금) ~ 12-15(화) → 금·월·화 = 3일 (주말 제외)
    assert compute_leave_days("연차", "2026-12-11", "2026-12-15") == 3.0
    # 하루짜리 연차
    assert compute_leave_days("연차", "2026-12-11") == 1.0


def test_leave_record_defaults_and_roundtrip():
    record = LeaveRecord(start_date="2026.12.11", kind="연차", status="승인")
    assert record.end_date == "2026-12-11"
    assert record.days == 1.0
    assert record.period_text == "2026-12-11"
    assert record.counts_against_annual is True
    clone = LeaveRecord.from_dict(record.to_dict())
    assert clone.to_dict() == record.to_dict()
    assert LeaveRecord(start_date="2026-12-11", kind="이상한값").kind == "연차"
    assert LeaveRecord(start_date="2026-12-11", status="이상한값").status == "신청"


def test_leave_record_multiday_text():
    record = LeaveRecord(start_date="2026-12-11", end_date="2026-12-15", kind="연차")
    assert record.period_text == "2026-12-11 ~ 2026-12-15"
    assert record.is_multiday is True


def test_only_approved_annual_leaves_are_deducted():
    emp = make_employee(
        attendance=[AttendanceRecord(period="2026", annual_granted=15, annual_used=5)],
        leave_records=[
            LeaveRecord(start_date="2026-03-02", kind="연차", status="승인"),          # 1
            LeaveRecord(start_date="2026-04-06", end_date="2026-04-07", kind="연차", status="승인"),  # 2
            LeaveRecord(start_date="2026-05-04", kind="오후반차", status="승인"),      # 0.5
            LeaveRecord(start_date="2026-06-01", kind="연차", status="신청"),          # 미반영
            LeaveRecord(start_date="2026-07-01", kind="병가", status="승인"),          # 미반영
        ],
    )
    assert emp.approved_leave_days("2026") == 3.5
    record = emp.current_attendance
    assert emp.attendance_used_total(record) == 8.5
    assert emp.attendance_remaining_total(record) == 6.5
    assert emp.current_annual_remaining == 6.5


def test_leave_days_are_scoped_to_period():
    emp = make_employee(
        attendance=[AttendanceRecord(period="2027", annual_granted=15, annual_used=0)],
        leave_records=[LeaveRecord(start_date="2026-12-30", kind="연차", status="승인")],
    )
    assert emp.approved_leave_days("2027") == 0
    assert emp.approved_leave_days("2026") == 1
    assert emp.current_annual_remaining == 15


def test_store_add_leave_assigns_id_and_saves(store):
    record = store.add_leave(
        "PS-1904",
        LeaveRecord(start_date="2026-12-21", end_date="2026-12-22", kind="연차", reason="휴가"),
    )
    assert record.id.startswith("LV-")
    assert record.created_at
    reloaded = EmployeeStore(store.path)
    assert any(r.id == record.id for r in reloaded.get("PS-1904").leave_records)


def test_store_leave_requires_start_date(store):
    with pytest.raises(ValueError):
        store.add_leave("PS-1904", LeaveRecord(start_date="", kind="연차"))


def test_store_leave_status_and_remove(store):
    before = store.get("PS-1904")
    attendance = before.current_attendance
    base_remaining = before.attendance_remaining_total(attendance)

    record = store.add_leave(
        "PS-1904",
        LeaveRecord(start_date="2026-12-21", kind="연차", status="신청"),
    )
    assert store.get("PS-1904").attendance_remaining_total(attendance) == base_remaining

    store.set_leave_status("PS-1904", record.id, "승인")
    assert store.get("PS-1904").attendance_remaining_total(attendance) == round(base_remaining - 1, 1)

    store.set_leave_status("PS-1904", record.id, "반려")
    assert store.get("PS-1904").attendance_remaining_total(attendance) == base_remaining

    store.remove_leave("PS-1904", record.id)
    assert all(r.id != record.id for r in store.get("PS-1904").leave_records)

    with pytest.raises(KeyError):
        store.remove_leave("PS-1904", record.id)


def test_store_reads_legacy_json_without_leave_records(tmp_path):
    path = tmp_path / "legacy.json"
    path.write_text(
        json.dumps(
            {
                "format": "team-manager/1",
                "employees": [
                    {
                        "emp_id": "OLD-1",
                        "name": "옛 데이터",
                        "attendance": [
                            {"period": "2026", "annual_granted": 15, "annual_used": 10}
                        ],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    store = EmployeeStore(path)
    emp = store.get("OLD-1")
    assert emp.leave_records == []
    assert emp.current_annual_remaining == 5.0


def test_gui_leave_helpers(samples):
    emp = samples[0]
    rows = gui_module.leave_table_rows(emp)
    assert len(rows) == len(emp.leave_records)
    assert all(len(row) == 5 for row in rows)
    ids = gui_module.leave_id_rows(emp)
    assert [r.id for r in ids] == [r.id for r in emp.leaves_in_period("2026")]
    summary = gui_module.leave_summary(emp, "2026")
    assert summary["count"] == len(emp.leaves_in_period("2026"))
    assert summary["approved"] == emp.approved_leave_days("2026")
    period_rows = gui_module.leave_table_rows(emp, "2026")
    assert len(period_rows) == len(emp.leaves_in_period("2026"))


def test_gui_chips_reflect_leave_records(samples):
    emp = samples[0]
    chips = dict((caption, value) for caption, value, _tone in gui_module.stat_chips(emp))
    remaining = emp.current_annual_remaining
    assert chips[gui_module.tr("연차 잔여")] == gui_module.tf("{n}일", n=f"{remaining:g}")


# --- 중국어 전환 ------------------------------------------------------------


def test_i18n_dictionary_is_complete():
    assert i18n.ZH
    for key, value in i18n.ZH.items():
        assert isinstance(key, str) and key.strip()
        assert isinstance(value, str) and value.strip()
        if any("가" <= ch <= "힣" for ch in key) and key != "한국어":
            assert value != key, f"번역이 비어 있음: {key}"
    # 핵심 화면 문구는 반드시 중국어가 있어야 합니다.
    for key in (
        "팀원 관리", "수정", "저장", "취소", "편집 중 · 저장하거나 취소를 누르세요",
        "연차 사용 등록", "⑤ 근태 & 건강", "+ 연차 사용 등록", "한국어",
        "기본정보 · R&R · 업무 성향", "연차 잔여",
    ):
        assert key in i18n.ZH, key


def test_i18n_tr_and_tf_switch():
    original = i18n.get_language()
    try:
        i18n.set_language(i18n.LANG_ZH)
        assert i18n.tr("저장") == "保存"
        assert i18n.tf("팀원 {n}명", n=3) == "员工 3 名"
        assert i18n.tr("번역에 없는 문장") == "번역에 없는 문장"
        i18n.set_language(i18n.LANG_KO)
        assert i18n.tr("저장") == "저장"
        assert i18n.tf("팀원 {n}명", n=3) == "팀원 3명"
    finally:
        i18n.set_language(original)


def _gui_source_ast():
    import ast

    source = (APP_DIR / "team_manager" / "gui.py").read_text(encoding="utf-8")
    return ast.parse(source)


def _has_hangul(text: str) -> bool:
    return any("가" <= ch <= "힣" for ch in text)


def test_gui_translation_keys_all_exist():
    """gui.py 가 tr/tf 로 찾는 한국어 문구가 모두 사전에 있어야 합니다."""
    import ast

    keys: set[str] = set()
    for node in ast.walk(_gui_source_ast()):
        if isinstance(node, ast.Call):
            name = node.func.id if isinstance(node.func, ast.Name) else ""
            if name in ("tr", "tf") and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    keys.add(first.value)
    assert keys, "번역 함수 호출을 찾지 못했습니다"
    missing = sorted(key for key in keys if _has_hangul(key) and key not in i18n.ZH)
    assert missing == []


def test_gui_has_no_untranslated_ui_literals():
    """화면에 그대로 나가는 text=/title= 문구는 tr·tf 를 거쳐야 합니다."""
    import ast

    offenders: list[tuple[int, str]] = []
    for node in ast.walk(_gui_source_ast()):
        if not isinstance(node, ast.Call):
            continue
        name = node.func.attr if isinstance(node.func, ast.Attribute) else (
            node.func.id if isinstance(node.func, ast.Name) else ""
        )
        for keyword in node.keywords:
            if keyword.arg in ("text", "title") and isinstance(keyword.value, ast.Constant):
                value = keyword.value.value
                if isinstance(value, str) and _has_hangul(value):
                    offenders.append((node.lineno, value))
        if name in ("showinfo", "showwarning", "showerror", "askyesno"):
            for arg in node.args[:2]:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    if _has_hangul(arg.value):
                        offenders.append((node.lineno, arg.value))
    assert offenders == [], offenders


# --- GUI 잠금/편집 모드 · 중국어 화면 ---------------------------------------


@needs_display
def test_gui_language_switch_updates_whole_screen(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False, language="ko")
    try:
        app.update()
        assert app.notebook.tab(4, "text") == "⑤ 근태 & 건강"
        app.set_language("zh")
        app.update()
        assert i18n.get_language() == "zh"
        assert app.notebook.tab(4, "text") == "⑤ 考勤 & 健康"
        assert "员工管理" in app.title()
        assert app.basic_edit_button.cget("text") == "修改"
        assert app.leave_tree.heading("status")["text"] == "状态"
        assert app.leave_summary_label.cget("text").startswith("登记")
        # 원래 팀원·탭이 그대로 유지된다
        assert app.current_id in app.employee_tree.get_children()
        app.notebook.select(4)
        app.update()
        assert len(app.leave_tree.get_children()) >= 1
        app.set_language("ko")
        app.update()
        assert app.notebook.tab(4, "text") == "⑤ 근태 & 건강"
    finally:
        app.destroy()
        i18n.set_language(i18n.LANG_KO)


@needs_display
def test_gui_basic_fields_are_locked_until_edit(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update()
        name_widget = app._basic_widgets["name"]
        assert str(name_widget.cget("state")) == "disabled"
        assert str(app._basic_widgets["part"].cget("state")) == "disabled"
        assert str(app._basic_texts["strengths"].cget("state")) == "disabled"
        assert app.basic_edit_button.winfo_ismapped()
        assert not app.basic_save_button.winfo_ismapped()

        app._start_basic_edit()
        app.update()
        assert str(name_widget.cget("state")) == "normal"
        assert str(app._basic_widgets["part"].cget("state")) == "readonly"
        assert str(app._basic_texts["strengths"].cget("state")) == "normal"
        assert not app.basic_edit_button.winfo_ismapped()
        assert app.basic_save_button.winfo_ismapped()

        # 저장하면 다시 잠긴다
        app.save_basic()
        app.update()
        assert str(name_widget.cget("state")) == "disabled"

        # 다시 편집했다가 취소하면 값이 되돌아가고 잠긴다
        original_name = app_store.get(app.current_id).name
        app._start_basic_edit()
        app._basic_vars["name"].set("바뀐 이름")
        app._revert_basic()
        app.update()
        assert app._basic_vars["name"].get() == original_name
        assert str(name_widget.cget("state")) == "disabled"
    finally:
        app.destroy()


@needs_display
def test_field_dialog_keeps_korean_values_when_showing_chinese(tmp_path):
    """중국어로 보이는 콤보도 저장은 한국어 원문으로 돌아와야 합니다."""
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    dialog = None
    try:
        app.update()
        i18n.set_language(i18n.LANG_ZH)
        try:
            dialog = gui_module.FieldDialog(
                app,
                "연차 사용 등록",
                [
                    {"key": "kind", "label": "유형", "kind": "combo",
                     "values": [(i18n.tr(kind), kind) for kind in LEAVE_KINDS],
                     "default": i18n.tr("연차")},
                ],
                on_change=None,
            )
            dialog.update()
            assert dialog.snapshot()["kind"] == "연차"
            dialog._vars["kind"].set(i18n.tr("병가"))
            assert dialog.snapshot()["kind"] == "병가"
        finally:
            i18n.set_language(i18n.LANG_KO)
            app.set_language("ko")
    finally:
        if dialog is not None:
            dialog.destroy()
        app.destroy()


@needs_display
def test_leave_form_calculates_days_automatically(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    dialog = None
    try:
        app.update()
        dialog = gui_module.FieldDialog(
            app,
            "연차 사용 등록",
            app._leave_fields(),
            on_change=app._sync_leave_days,
        )
        dialog.update()
        dialog._vars["start_date"].set("2026-12-21")
        dialog._vars["end_date"].set("2026-12-23")
        dialog.update()
        assert dialog._vars["days"].get() == "3"
        dialog._vars["kind"].set(i18n.tr("오후반차"))
        dialog.update()
        assert dialog._vars["days"].get() == "0.5"
        assert dialog.snapshot()["kind"] == "오후반차"
    finally:
        if dialog is not None:
            dialog.destroy()
        app.destroy()


@needs_display
def test_gui_locked_text_boxes_still_show_saved_values(tmp_path):
    """잠긴(disabled) Text 위젯에도 저장된 내용이 보여야 합니다."""
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update()
        emp = app_store.get(app.current_id)
        assert str(app._basic_texts["strengths"].cget("state")) == "disabled"
        assert app._basic_texts["strengths"].get("1.0", "end-1c") == emp.strengths
        assert app._basic_texts["motivation"].get("1.0", "end-1c") == emp.motivation
        assert app.health_text.get("1.0", "end-1c") == emp.health_notes
        assert app.cert_text.get("1.0", "end-1c") == "\n".join(emp.certificates)
        assert app.attendance_note.get("1.0", "end-1c") == emp.current_attendance.note
    finally:
        app.destroy()


@needs_display
def test_gui_education_and_attendance_fields_lock(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update()
        assert str(app.cert_text.cget("state")) == "disabled"
        assert str(app.attendance_vars["annual_granted"] and app._attendance_widgets[0].cget("state")) == "disabled"
        app._start_education_edit()
        app.update()
        assert str(app.cert_text.cget("state")) == "normal"
        app._cancel_education_edit()
        app.update()
        assert str(app.cert_text.cget("state")) == "disabled"

        app._start_attendance_edit()
        app.update()
        assert str(app._attendance_widgets[0].cget("state")) == "normal"
        assert str(app.health_text.cget("state")) == "normal"
        app._cancel_attendance_edit()
        app.update()
        assert str(app._attendance_widgets[0].cget("state")) == "disabled"
        assert str(app.health_text.cget("state")) == "disabled"
    finally:
        app.destroy()


@needs_display
def test_gui_leave_registration_updates_remaining(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update()
        emp = app_store.get(app.current_id)
        attendance = emp.current_attendance
        before = emp.attendance_remaining_total(attendance)
        app_store.add_leave(
            emp.emp_id,
            LeaveRecord(start_date="2026-12-21", kind="연차", status="승인"),
        )
        app.refresh_all()
        app.notebook.select(4)
        app.period_var.set(attendance.period)
        app._load_period()
        app.update()
        emp = app_store.get(app.current_id)
        assert emp.attendance_remaining_total(attendance) == round(before - 1, 1)
        assert app.leave_label.cget("text") == f"{round(before - 1, 1):g}일"
        assert any("연차" in str(app.leave_tree.item(iid, "values")) for iid in app.leave_tree.get_children())
    finally:
        app.destroy()


# --- CLI 연차 ---------------------------------------------------------------


def test_cli_add_list_and_status_leave(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    added = run_cli(
        "add-leave", "PS-1904", "--start", "2026-12-21", "--end", "2026-12-22",
        "--kind", "연차", "--reason", "연말 휴가", "--status", "신청", data=data,
    )
    assert added.returncode == 0, added.stderr
    assert "연차 사용 등록" in added.stdout

    listed = run_cli("leaves", "PS-1904", data=data)
    assert listed.returncode == 0
    assert "연말 휴가" in listed.stdout
    assert "잔여" in listed.stdout

    view = run_cli("view", "PS-1904", data=data)
    assert "[연차 사용 내역]" in view.stdout

    status = run_cli("leave-status", "PS-1904", "LV-001", "--status", "승인", data=data)
    assert status.returncode == 0
    assert "승인" in status.stdout

    removed = run_cli("remove-leave", "PS-1904", "LV-001", data=data)
    assert removed.returncode == 0
    assert "삭제" in removed.stdout


def test_cli_leave_days_are_auto_calculated(tmp_path):
    data = tmp_path / "data.json"
    run_cli("init-sample", data=data)
    result = run_cli(
        "add-leave", "PS-2201", "--start", "2026-12-14", "--end", "2026-12-18",
        "--kind", "연차", data=data,
    )
    assert result.returncode == 0, result.stderr
    assert "5일" in result.stdout  # 월~금 5일


def test_excel_contains_leave_records(tmp_path, samples):
    path = export_workbook(samples, tmp_path / "leave.xlsx")
    ws = load_workbook(path)[SHEET_NAMES[1]]
    text = "\n".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "연차 사용 내역" in text
    assert "승인 내역" in text
    assert "연말 휴가" in text


# --- KPI 측정 방식 3종 · 평가 기간(분기·반기·연간) ----------------------------


from team_manager.models import (  # noqa: E402
    EVAL_PERIOD_ORDER,
    EVAL_PERIODS,
    MonthlyKPI,
    grade_of,
    period_months,
)


def test_kpi_calc_mode_monthly_average():
    kpi = KPIItem(
        name="가동률",
        weight=100,
        calc_mode="월별달성률",
        monthly=[
            {"month": 1, "target": 100, "actual": 90},
            {"month": 2, "target": 100, "actual": 110},
            {"month": 7, "rate": 80},
        ],
    )
    assert kpi.period_rate("1분기") == 100.0          # (90% + 110%) / 2
    assert kpi.period_rate("3분기") == 80.0           # 직접 입력한 달성률
    assert kpi.period_rate("2분기") is None           # 자료 없음
    assert kpi.period_rate("하반기") == 80.0
    # 월별 자료가 없는 기간은 기존 달성률로 폴백
    assert kpi.period_achievement("2분기") is None


def test_kpi_calc_mode_quantity_sums_targets_and_actuals():
    kpi = KPIItem(
        name="통역 건수",
        calc_mode="수량산출",
        monthly=[
            {"month": 7, "target": 10, "actual": 8},
            {"month": 8, "target": 10, "actual": 12},
        ],
    )
    assert kpi.period_rate("3분기") == 100.0
    stats = kpi.period_stats("3분기")
    assert stats["target_sum"] == 20 and stats["actual_sum"] == 20
    assert stats["last_month"] == 8 and stats["count"] == 2
    # 입력하지 않은 달은 목표·실적 합계에서 빠집니다
    assert kpi.period_stats("하반기")["target_sum"] == 20


def test_kpi_calc_mode_quantity_lower_is_better():
    kpi = KPIItem(
        name="설비 고장 정지시간",
        calc_mode="수량산출",
        lower_is_better=True,
        monthly=[
            {"month": 10, "target": 12, "actual": 18},
            {"month": 11, "target": 12, "actual": 6},
        ],
    )
    assert kpi.period_rate("4분기") == 100.0          # 목표 24 ÷ 실적 24
    assert kpi.monthly_rates()[10] == 66.7            # 12 ÷ 18
    assert kpi.monthly_rates()[11] == 200.0           # 12 ÷ 6


def test_kpi_calc_mode_progress_uses_last_month_of_period():
    kpi = KPIItem(
        name="개선 과제 진척률",
        calc_mode="진척률",
        monthly=[
            {"month": 1, "rate": 20},
            {"month": 3, "rate": 70},
            {"month": 4, "rate": 80},
            {"month": 12, "rate": 100},
        ],
    )
    assert kpi.period_rate("1분기") == 70.0
    assert kpi.period_rate("2분기") == 80.0
    assert kpi.period_rate("상반기") == 80.0
    assert kpi.period_rate("연간") == 100.0
    stats = kpi.period_stats("1분기")
    assert stats["last_month"] == 3 and stats["last_rate"] == 70.0


def test_kpi_period_grade_thresholds():
    assert grade_of(120) == "S"
    assert grade_of(119.9) == "A"
    assert grade_of(100) == "A"
    assert grade_of(90) == "B"
    assert grade_of(80) == "C"
    assert grade_of(79.9) == "D"
    assert grade_of(None) == ""
    kpi = KPIItem(name="가동률", monthly=[{"month": 1, "target": 100, "actual": 95}])
    assert kpi.period_grade("1분기") == "B"


def test_employee_weighted_score_per_period():
    emp = make_employee(
        kpis=[
            KPIItem(name="A", weight=60, calc_mode="수량산출",
                    monthly=[{"month": 1, "target": 100, "actual": 120}]),
            KPIItem(name="B", weight=40, calc_mode="월별달성률",
                    monthly=[{"month": 1, "target": 100, "actual": 80}]),
        ]
    )
    assert emp.kpi_score_for("1분기") == 104.0        # (120*60 + 80*40) / 100
    assert emp.kpi_grade_for("1분기") == "A"
    # 자료가 없는 기간은 기존 달성률(없으면 None)
    assert emp.kpi_score_for("4분기") is None


def test_period_evaluations_show_change_against_previous_period():
    emp = make_employee(
        kpis=[
            KPIItem(
                name="가동률",
                weight=100,
                calc_mode="월별달성률",
                monthly=[
                    {"month": 1, "target": 100, "actual": 90},
                    {"month": 2, "target": 100, "actual": 94},
                    {"month": 3, "target": 100, "actual": 96},
                    {"month": 4, "target": 100, "actual": 88},
                ],
            )
        ]
    )
    rows = {row["period"]: row for row in emp.period_evaluations()}
    assert [row["period"] for row in emp.period_evaluations()] == list(EVAL_PERIOD_ORDER)
    assert rows["1분기"]["score"] == 93.3 and rows["1분기"]["delta"] is None
    assert rows["2분기"]["score"] == 88.0
    assert rows["2분기"]["delta"] == -5.3
    assert rows["상반기"]["previous"] == "1분기"
    assert rows["하반기"]["previous"] == "상반기"
    assert rows["연간"]["previous"] == "하반기"
    assert rows["4분기"]["delta"] is None              # 4분기 자료 없음


def test_kpi_legacy_json_loads_with_defaults():
    kpi = KPIItem.from_dict(
        {"name": "가동률", "weight": "50", "target_value": 90, "actual_value": 99}
    )
    assert kpi.calc_mode == "월별달성률"
    assert kpi.lower_is_better is False
    assert kpi.monthly == []
    assert kpi.period_achievement("1분기") == 110.0    # 예전 값 그대로
    # 저장 → 다시 읽기
    again = KPIItem.from_dict(kpi.to_dict())
    assert again.to_dict() == kpi.to_dict()
    # 알 수 없는 측정 방식은 기본값으로
    assert KPIItem.from_dict({"name": "x", "calc_mode": "??"}).calc_mode == "월별달성률"
    # 문자열 true 도 받아들인다
    assert KPIItem.from_dict({"name": "x", "lower_is_better": "true"}).lower_is_better is True


def test_kpi_monthly_roundtrip_sorts_and_dedupes():
    kpi = KPIItem(
        name="x",
        monthly=[
            {"month": 3, "actual": 5},
            {"month": 1, "actual": 2},
            {"month": 3, "actual": 7, "note": "수정"},
        ],
    )
    assert [row.month for row in kpi.monthly] == [1, 3]
    assert kpi.month_of(3).actual == 7.0
    assert kpi.month_of(3).note == "수정"
    again = KPIItem.from_dict(kpi.to_dict())
    assert [row.month for row in again.monthly] == [1, 3]
    assert again.month_of(1).actual == 2.0


def test_kpi_set_month_and_replace_monthly():
    kpi = KPIItem(name="x")
    kpi.set_month(2, target=10, actual=9)
    kpi.set_month(5, rate=88)
    assert [row.month for row in kpi.monthly] == [2, 5]
    kpi.set_month(2)  # 값이 모두 비면 그 달은 빠진다
    assert [row.month for row in kpi.monthly] == [5]
    kpi.replace_monthly([MonthlyKPI(month=1, target=1, actual=1), MonthlyKPI(month=9, rate=99)])
    assert [row.month for row in kpi.monthly] == [1, 9]


def test_period_months_cover_all_seven_periods():
    assert period_months("1분기") == (1, 2, 3)
    assert period_months("4분기") == (10, 11, 12)
    assert period_months("상반기") == (1, 2, 3, 4, 5, 6)
    assert period_months("하반기") == (7, 8, 9, 10, 11, 12)
    assert period_months("연간") == tuple(range(1, 13))
    assert set(EVAL_PERIODS) == set(EVAL_PERIOD_ORDER)


def test_sample_data_covers_three_calc_modes(samples):
    modes = {kpi.calc_mode for emp in samples for kpi in emp.kpis}
    assert modes == {"진척률", "월별달성률", "수량산출"}
    assert any(kpi.lower_is_better for emp in samples for kpi in emp.kpis)
    for emp in samples:
        for kpi in emp.kpis:
            assert len(kpi.monthly) == 12, kpi.name
    # 기간을 바꾸면 값이 달라진다
    jang = next(e for e in samples if e.name == "김도현")
    scores = {period: jang.kpi_score_for(period) for period in EVAL_PERIOD_ORDER}
    assert len(set(scores.values())) >= 5


def test_store_set_kpi_monthly_and_update_kpi(store):
    kpi = store.set_kpi_monthly(
        "PS-1904",
        0,
        [MonthlyKPI(month=1, target=100, actual=90), {"month": 2, "target": 100, "actual": 95}],
        calc_mode="수량산출",
        lower_is_better=False,
    )
    assert kpi.calc_mode == "수량산출" and len(kpi.monthly) == 2
    reloaded = EmployeeStore(store.path).load().get("PS-1904")
    assert reloaded.kpis[0].calc_mode == "수량산출"
    assert reloaded.kpis[0].month_of(1).actual == 90
    assert reloaded.kpis[0].period_rate("1분기") == 92.5

    updated = store.update_kpi("PS-1904", 0, calc_mode="진척률", lower_is_better=True)
    assert updated.calc_mode == "진척률" and updated.lower_is_better is True
    assert updated.monthly and updated.month_of(2).actual == 95
    with pytest.raises(IndexError):
        store.set_kpi_monthly("PS-1904", 99, [])


def test_store_reads_legacy_json_without_kpi_monthly(tmp_path):
    legacy = {
        "format": "team-manager/1",
        "employees": [
            {
                "emp_id": "OLD-1",
                "name": "예전 팀원",
                "kpis": [
                    {"name": "가동률", "weight": 100, "target_value": 90, "actual_value": 94.5}
                ],
            }
        ],
    }
    path = tmp_path / "legacy.json"
    path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")
    employee = EmployeeStore(path).load().get("OLD-1")
    kpi = employee.kpis[0]
    assert kpi.calc_mode == "월별달성률" and kpi.monthly == []
    assert employee.kpi_score_for("연간") == 105.0
    assert employee.kpi_grade_for("연간") == "A"


# --- GUI: KPI 평가 기간 도우미 -------------------------------------------------


def test_gui_period_labels_and_choices():
    labels = gui_module.period_choices()
    assert len(labels) == 7
    assert labels[0].startswith("1분기") and "1~3월" in labels[0]
    assert labels[-1].startswith("연간") and "1~12월" in labels[-1]
    assert gui_module.period_from_label(labels[-1]) == "연간"
    assert gui_module.period_from_label(labels[3]) == "4분기"
    assert gui_module.period_from_label("알 수 없는 값") == "연간"


def test_gui_delta_text_and_tone():
    assert gui_module.delta_text(4.2) == "▲ +4.2%p"
    assert gui_module.delta_text(-3.5) == "▼ -3.5%p"
    assert gui_module.delta_text(0) == "-"
    assert gui_module.delta_text(None) == "—"
    assert gui_module.delta_tone(4.2) == "up"
    assert gui_module.delta_tone(-1) == "down"
    assert gui_module.delta_tone(0) == "flat"
    assert gui_module.delta_tone(None) == "flat"


def test_gui_kpi_rows_for_period(samples):
    jang = next(e for e in samples if e.name == "김도현")
    rows = gui_module.kpi_rows_for(jang, "하반기")
    assert len(rows) == len(jang.kpis)
    assert all(len(row) == 7 for row in rows)
    names = [row[0] for row in rows]
    assert "재공(WIP) 적정 보유율" in names
    # 측정 방식 칸과 기간 집계 실적
    kpi = jang.kpis[0]
    row = next(r for r in rows if r[0] == kpi.name)
    assert row[1] == "월별달성률"
    assert row[5] == f"{kpi.period_achievement('하반기'):.1f}%"
    assert row[6] in ("S", "A", "B", "C", "D")
    # 낮을수록 좋은 지표는 ↓ 로 표시
    park = next(e for e in samples if e.name == "박세준")
    park_rows = gui_module.kpi_rows_for(park, "하반기")
    assert any(row[1].endswith("↓") for row in park_rows)


def test_gui_period_target_and_actual_text(samples):
    park = next(e for e in samples if e.name == "박세준")
    kpi = park.kpis[0]                     # 수량산출 · 낮을수록 좋음
    assert gui_module.period_target_text(kpi, "3분기").endswith("시간")
    assert "/" in gui_module.period_actual_text(kpi, "3분기")
    progress = next(k for k in park.kpis if k.calc_mode == "진척률")
    assert "월 누적" in gui_module.period_actual_text(progress, "3분기")
    avg = next(k for k in park.kpis if k.calc_mode == "월별달성률")
    assert "개월 평균" in gui_module.period_actual_text(avg, "3분기")


def test_gui_kpi_period_summary_and_chips(samples):
    jang = next(e for e in samples if e.name == "김도현")
    summary = gui_module.kpi_period_summary(jang, "1분기")
    assert summary["period"] == "1분기"
    assert summary["score_text"].endswith("%")
    assert summary["grade"] in ("S", "A", "B", "C", "D")
    chip = gui_module.stat_chips(jang, "1분기")[0]
    assert chip[1] == summary["score_text"]
    assert gui_module.stat_chips(jang)[0][1] != chip[1] or jang.kpi_score == summary["score"]


def test_gui_monthly_trend(samples):
    park = next(e for e in samples if e.name == "박세준")
    trend = gui_module.monthly_trend(park.kpis[0])
    assert len(trend) == 12
    assert trend[0]["month"] == 1 and trend[-1]["month"] == 12
    assert trend[0]["delta"] is None
    assert any(row["delta"] not in (None, 0) for row in trend)
    assert all(row["rate"] is not None for row in trend)


# --- 엑셀: 기간별 평가 변동 · 월별 추이 ---------------------------------------


def test_excel_kpi_sheet_has_period_and_monthly_sections(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[2]]
    text = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    for keyword in (
        "기간별 평가 변동",
        "달성률(등급)",
        "직전 대비",
        "측정 방식",
        "수량산출",
        "월별달성률",
        "진척률",
        "월별 추이",
        "1월",
        "12월",
        "연간 달성률",
        "1분기",
        "하반기",
    ):
        assert keyword in text, keyword
    values = [c.value for row in ws.iter_rows() for c in row if c.value is not None]
    assert any(isinstance(value, str) and value.startswith("▲") for value in values)
    assert any(isinstance(value, str) and value.startswith("▼") for value in values)
    assert any(isinstance(value, str) and "% (" in value for value in values)
    # 달성률 셀은 숫자 + 퍼센트 서식
    assert any(
        isinstance(c.value, (int, float)) and c.number_format.startswith("0.0")
        for row in ws.iter_rows()
        for c in row
    )


def test_excel_kpi_sheet_still_has_grade_criteria(workbook_path):
    ws = load_workbook(workbook_path)[SHEET_NAMES[2]]
    text = " ".join(str(c.value) for row in ws.iter_rows() for c in row if c.value is not None)
    assert "평가 등급 기준" in text
    assert "120% 이상" in text
    assert "80% 미만" in text


def test_i18n_has_kpi_period_and_mode_words():
    for key in (
        "측정 방식", "진척률", "월별달성률", "수량산출", "연간", "상반기", "하반기",
        "1분기", "2분기", "3분기", "4분기", "월별 성과 입력", "기간별 평가 변동",
        "전월 대비", "낮을수록 좋은 지표", "자동 계산", "{month}월",
    ):
        assert key in i18n.ZH, key
        assert i18n.ZH[key] != key


# --- GUI: 평가 기간 전환 · 월별 성과 입력창 (화면이 있는 환경에서만) ----------


@needs_display
def test_gui_kpi_period_switch_recalculates_everything(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update()
        app.notebook.select(1)
        app.update()
        emp = app_store.get(app.current_id)
        assert app.kpi_period == "연간"
        assert app._period_cards["연간"]["frame"].cget("highlightbackground") == gui_module.ACCENT
        assert app._period_cards["연간"]["rate"].cget("text") == f"{emp.kpi_score_for('연간'):.1f}%"
        assert app._period_cards["1분기"]["delta"].cget("text") == "—"

        app._select_kpi_period("3분기")
        app.update()
        assert app.kpi_period_box.get().startswith("3분기")
        assert app.kpi_summary_label.cget("text").startswith("3분기")
        assert app._period_cards["3분기"]["frame"].cget("highlightbackground") == gui_module.ACCENT
        assert app._period_cards["연간"]["frame"].cget("highlightbackground") == gui_module.LINE
        first = emp.kpis[0]
        assert app.kpi_tree.item("0", "values")[5] == f"{first.period_achievement('3분기'):.1f}%"
        # 선택한 기간(7~9월)의 달만 강조
        assert app._month_cells["head"][6].cget("foreground") == gui_module.ACCENT
        assert app._month_cells["head"][5].cget("background") == gui_module.CARD

        # 카드를 눌러도 기간이 바뀐다 (4분기)
        app._select_kpi_period("4분기")
        app.update()
        assert app.kpi_period_box.get().startswith("4분기")
        assert app._chip_values["kpi"].cget("text") == f"{emp.kpi_score_for('4분기'):.1f}%"
    finally:
        app.destroy()


@needs_display
def test_gui_monthly_dialog_previews_and_saves(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    dialog = None
    try:
        app.update()
        app.notebook.select(1)
        app.update()
        emp = app_store.get(app.current_id)
        kpi = emp.kpis[0]
        dialog = gui_module.MonthlyKpiDialog(app, emp.name, kpi, "하반기")
        dialog.update()
        assert dialog.title().endswith("월별 성과 입력")
        assert dialog._targets[1].get() != ""
        before = dialog.summary.cget("text")
        assert before.startswith("하반기")

        dialog._actuals[12].delete(0, "end")
        dialog._actuals[12].insert(0, "10")
        dialog._sync()
        dialog.update()
        assert dialog.summary.cget("text") != before
        assert dialog._auto[12].cget("text").endswith("%")

        dialog._mode_var.set(gui_module.tr("월별달성률"))
        dialog._lower_var.set(False)
        dialog._sync()
        assert "달성률" in dialog.summary.cget("text")

        dialog._ok()
        result = dialog.result
        assert result is not None
        assert len(result["monthly"]) == 12
        assert all(isinstance(row, MonthlyKPI) for row in result["monthly"])

        app_store.set_kpi_monthly(
            emp.emp_id,
            0,
            result["monthly"],
            calc_mode=result["calc_mode"],
            lower_is_better=result["lower_is_better"],
        )
        reloaded = EmployeeStore(data).load().get(emp.emp_id)
        assert reloaded.kpis[0].calc_mode == "월별달성률"
        assert reloaded.kpis[0].month_of(12).actual == 10.0
    finally:
        if dialog is not None and dialog.winfo_exists():
            dialog.destroy()
        app.destroy()


@needs_display
def test_gui_kpi_tab_translates_period_area(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    dialog = None
    try:
        app.update()
        app.set_language("zh")
        app.update()
        app.notebook.select(1)
        app.update()
        assert app.kpi_period_box.get().startswith("全年")
        assert app.period_band.cget("text") == "各期评价变化"
        assert app._period_cards["3분기"]["name"].cget("text") == "第三季度"
        assert app.kpi_tree.heading("mode")["text"] == "衡量方式"
        assert app.month_caption.cget("text").startswith("설비") or "数量核算" in app.month_caption.cget("text")
        assert app.month_panel.cget("text") == "所选 KPI 的月度趋势"

        emp = app_store.get(app.current_id)
        dialog = gui_module.MonthlyKpiDialog(app, emp.name, emp.kpis[0], app.kpi_period)
        dialog.update()
        assert dialog.title().endswith("录入月度绩效")
        assert dialog.summary.cget("text").startswith("全年")
    finally:
        if dialog is not None and dialog.winfo_exists():
            dialog.destroy()
        app.destroy()
        i18n.set_language(i18n.LANG_KO)


@needs_display
def test_field_dialog_supports_checkbox(tmp_path):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    dialog = None
    try:
        app.update()
        dialog = gui_module.FieldDialog(
            app,
            "KPI 추가",
            [
                {"key": "calc_mode", "label": "측정 방식", "kind": "combo",
                 "values": [(i18n.tr(mode), mode) for mode in gui_module.KPI_CALC_MODES],
                 "default": "월별달성률"},
                {"key": "lower_is_better", "label": "낮을수록 좋은 지표", "kind": "check",
                 "default": "False"},
            ],
        )
        dialog.update()
        assert dialog.snapshot()["lower_is_better"] == "False"
        assert dialog.snapshot()["calc_mode"] == "월별달성률"
        dialog._vars["calc_mode"].set(i18n.tr("수량산출"))
        dialog._vars["lower_is_better"].set(True)
        assert dialog.snapshot()["calc_mode"] == "수량산출"
        assert dialog.snapshot()["lower_is_better"] == "True"
    finally:
        if dialog is not None and dialog.winfo_exists():
            dialog.destroy()
        app.destroy()


@needs_display
def test_gui_edit_kpi_monthly_saves_through_app(tmp_path, monkeypatch):
    data = tmp_path / "employees.json"
    app_store = EmployeeStore(data)
    app_store.seed(build_sample_employees())
    app = gui_module.TeamManagerApp(store=app_store, auto_prompt=False)
    try:
        app.update()
        app.notebook.select(1)
        app.update()

        class FakeDialog(gui_module.tk.Toplevel):
            def __init__(self, master, employee_name, kpi, period):
                super().__init__(master)
                self.withdraw()
                self.result = {
                    "monthly": [MonthlyKPI(month=1, target=100, actual=50)],
                    "calc_mode": "수량산출",
                    "lower_is_better": False,
                }
                self.after(1, self.destroy)

        monkeypatch.setattr(gui_module, "MonthlyKpiDialog", FakeDialog)
        app.kpi_tree.selection_set("0")
        app.edit_kpi_monthly()
        app.update()
        emp = app_store.get(app.current_id)
        assert emp.kpis[0].calc_mode == "수량산출"
        assert emp.kpis[0].month_of(1).actual == 50.0
        assert emp.kpis[0].period_achievement("1분기") == 50.0
        assert app.status_note.cget("text").endswith("월별 성과를 저장했습니다.")
        reloaded = EmployeeStore(data).load().get(app.current_id)
        assert reloaded.kpis[0].month_of(1).actual == 50.0
    finally:
        app.destroy()

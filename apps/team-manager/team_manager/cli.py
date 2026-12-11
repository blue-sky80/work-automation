"""커맨드라인 인터페이스.

예)
    python -m team_manager.cli list
    python -m team_manager.cli view PS-1904
    python -m team_manager.cli add --id PS-2301 --name 홍길동 --part 기술파트 --position 사원
    python -m team_manager.cli add-1on1 PS-1904 --date 2026-12-11 --kind "정기 1on1" ...
    python -m team_manager.cli export-excel -o ~/팀원_종합_관리문서.xlsx
"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import Any, Sequence

from .exporter_excel import export_workbook
from .exporter_html import export_cards
from .models import (
    ACTION_STATUSES,
    LEAVE_KINDS,
    LEAVE_STATUSES,
    NOTE_CATEGORIES,
    ONEOONE_KINDS,
    ROLE_KINDS,
    SKILL_LEVELS,
    ActionItem,
    AttendanceRecord,
    Employee,
    KPIItem,
    LeaveRecord,
    OneOnOneLog,
    RoleAssignment,
    SkillItem,
    TimelineNote,
    compute_leave_days,
)
from .sample_data import build_sample_employees
from .storage import DEFAULT_DATA_PATH, EmployeeStore

APP_DIR = Path(__file__).resolve().parent.parent
DEFAULT_EXCEL = APP_DIR / "output" / "팀원_종합_관리문서.xlsx"
DEFAULT_CARD_DIR = APP_DIR / "output" / "cards"


# --- 출력 도우미 -------------------------------------------------------------


def _w(text: Any) -> int:
    width = 0
    for ch in str(text):
        width += 2 if ord(ch) > 0x1100 and not 0x2000 <= ord(ch) <= 0x206F else 1
    return width


def _pad(text: Any, width: int) -> str:
    text = str(text)
    return text + " " * max(0, width - _w(text))


def _print_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
    data = [list(map(lambda c: "" if c is None else str(c), row)) for row in rows]
    widths = [max(_w(h), *(_w(r[i]) if i < len(r) else 0 for r in data)) for i, h in enumerate(headers)]
    line = "  ".join(_pad(h, w) for h, w in zip(headers, widths))
    print(line)
    print("  ".join("-" * w for w in widths))
    for row in data:
        print("  ".join(_pad(row[i] if i < len(row) else "", w) for i, w in enumerate(widths)))


def _fmt_pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.1f}%"


def _store(args: argparse.Namespace) -> EmployeeStore:
    return EmployeeStore(args.data)


# --- 명령 처리 ---------------------------------------------------------------


def cmd_list(args: argparse.Namespace) -> int:
    store = _store(args)
    employees = store.list(part=args.part, query=args.query, sort=args.sort)
    if not employees:
        print("등록된 팀원이 없습니다. `init-sample` 로 예시 데이터를 넣거나 `add` 로 추가하세요.")
        return 0
    print(f"\n팀원 {len(employees)}명  (파일: {store.path})\n")
    rows = []
    for emp in employees:
        latest = emp.latest_one_on_one
        rows.append(
            [
                emp.emp_id,
                emp.name,
                emp.part or "—",
                emp.position or "—",
                _fmt_pct(emp.kpi_score),
                latest.date if latest else "기록 없음",
                f"{len(emp.open_actions)}건",
            ]
        )
    _print_table(["사번", "이름", "파트", "직급", "KPI", "최근 1on1", "미완료"], rows)
    print()
    return 0


def cmd_summary(args: argparse.Namespace) -> int:
    store = _store(args)
    summary = store.summary()
    print("\n[팀 종합현황]")
    print(f"  인원        : {summary['headcount']}명")
    print(f"  파트 구성   : " + (", ".join(f"{k} {v}명" for k, v in summary["parts"].items()) or "—"))
    print(f"  평균 KPI    : {_fmt_pct(summary['avg_kpi'])}")
    print(f"  최근 30일 1on1 : {summary['recent_one_on_one']}명")
    print(f"  미완료 Action  : {summary['open_actions']}건 (기한 경과 {summary['overdue_actions']}건)")
    print(f"  데이터 갱신    : {summary['updated_at'] or '—'}")
    if summary["priority"]:
        print("\n[관리 우선순위]")
        for item in summary["priority"]:
            print(f"  · {item['name']}: " + " / ".join(item["reasons"]))
    print()
    return 0


def cmd_view(args: argparse.Namespace) -> int:
    store = _store(args)
    emp = store.get(args.emp_id)
    line = "─" * 64
    print(f"\n{line}\n{emp.name}  ({emp.emp_id})   {emp.part} {'/ ' + emp.position if emp.position else ''}"
          f"{' · ' + emp.title if emp.title else ''}\n{line}")
    print(f"  입사일     : {emp.hire_date or '—'}   근속 {f'{emp.tenure_years:.1f}년' if emp.tenure_years is not None else '—'}")
    print(f"  생년월일   : {emp.birth_date or '—'}   {f'{emp.age}세' if emp.age else ''}")
    print(f"  연락처     : {emp.phone or '—'} / {emp.email or '—'}")
    print(f"  비상연락처 : {emp.emergency_contact or '—'}")
    print(f"  고용·체류  : {emp.employment_type or '—'} / {emp.visa_status or '—'}")
    print(f"  KPI 달성률 : {_fmt_pct(emp.kpi_score)}")

    if emp.roles:
        print("\n[역할 분담]")
        for role in emp.roles:
            extra = f" (대체: {role.backup_for})" if role.backup_for else ""
            print(f"  · [{role.kind}] {role.area} — {role.detail or ''}{extra}")

    if emp.kpis:
        print("\n[KPI]")
        for kpi in emp.kpis:
            print(
                f"  · {kpi.name}  가중 {kpi.weight:g}%  목표 {kpi.target or '—'}  "
                f"실적 {kpi.actual or '—'}  달성 {_fmt_pct(kpi.achievement)}  등급 {kpi.grade or '—'}"
            )

    if emp.skills:
        print("\n[역량]")
        for skill in sorted(emp.skills, key=lambda s: (s.category, -s.level)):
            print(f"  · {skill.name} ({skill.category}) — {skill.level} {SKILL_LEVELS.get(skill.level, '')}")

    if emp.one_on_ones:
        print("\n[1on1 면담]")
        for log in sorted(emp.one_on_ones, key=lambda o: o.date, reverse=True):
            print(f"  · {log.date} [{log.kind}] {log.topic or ''}")
            for action in log.action_items:
                mark = "완료" if action.status == "완료" else action.status
                print(f"      - ({mark}) {action.text}  기한 {action.due or '—'}")
        open_count = len(emp.open_actions)
        print(f"  → 미완료 Action {open_count}건")

    if emp.timeline:
        print("\n[특이사항]")
        for note in sorted(emp.timeline, key=lambda t: t.date, reverse=True):
            print(f"  · {note.date} [{note.category}] {note.title} — {note.detail or ''}")

    attendance = emp.current_attendance
    if attendance:
        print(
            f"\n[근태 {attendance.period}] 연차 {attendance.annual_granted:g}일 중 "
            f"{emp.attendance_used_total(attendance):g}일 사용 "
            f"(직접 입력 {attendance.annual_used:g}일 + 내역 {emp.approved_leave_days(attendance.period):g}일, "
            f"잔여 {emp.attendance_remaining_total(attendance):g}일) · 야근 {attendance.overtime_hours:g}h · "
            f"휴일근무 {attendance.holiday_work_days:g}일"
        )

    if emp.leave_records:
        print("\n[연차 사용 내역]")
        for record in sorted(emp.leave_records, key=lambda r: r.start_date, reverse=True):
            mark = "" if record.counts_against_annual else (" (연차 차감 없음)" if record.status == "승인" else "")
            print(
                f"  · {record.id}  {record.period_text}  {record.kind} {record.days:g}일  "
                f"[{record.status}]  {record.reason or '—'}{mark}"
            )
        if attendance:
            print(
                f"  → 승인 반영 {emp.approved_leave_days(attendance.period):g}일 · "
                f"잔여 {emp.attendance_remaining_total(attendance):g}일"
            )
    print()
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    store = _store(args)
    employee = Employee(
        emp_id=args.id,
        name=args.name,
        part=args.part or "",
        position=args.position or "",
        title=args.title or "",
        english_name=args.english or "",
        local_name=args.local or "",
        hire_date=args.hire or "",
        birth_date=args.birth or "",
        phone=args.phone or "",
        email=args.email or "",
        emergency_contact=args.emergency or "",
        employment_type=args.employment or "정규",
        visa_status=args.visa or "",
    )
    store.add(employee)
    print(f"추가 완료: {employee.name} ({employee.emp_id}) → {store.path}")
    print("이어서 담당 업무·KPI·1on1을 넣으려면 app.py 메뉴를 사용하거나 JSON을 직접 편집하세요.")
    return 0


def cmd_update(args: argparse.Namespace) -> int:
    store = _store(args)
    changes = {
        key: value
        for key, value in {
            "name": args.name,
            "part": args.part,
            "position": args.position,
            "title": args.title,
            "english_name": args.english,
            "local_name": args.local,
            "hire_date": args.hire,
            "birth_date": args.birth,
            "phone": args.phone,
            "email": args.email,
            "emergency_contact": args.emergency,
            "employment_type": args.employment,
            "visa_status": args.visa,
        }.items()
        if value is not None
    }
    if not changes:
        print("변경할 값을 하나 이상 지정하세요. (예: --phone 010-0000-0000)")
        return 1
    employee = store.update(args.emp_id, **changes)
    print(f"수정 완료: {employee.name} ({employee.emp_id}) — {', '.join(changes)}")
    return 0


def cmd_add_one_on_one(args: argparse.Namespace) -> int:
    store = _store(args)
    actions = [
        ActionItem(text=args.action, due=args.due or "", status=args.status or "진행")
    ] if args.action else []
    log = OneOnOneLog(
        date=args.date,
        kind=args.kind,
        topic=args.topic or "",
        concerns=args.concerns or "",
        advice=args.advice or "",
        action_items=actions,
        manager=args.manager or "",
    )
    store.add_one_on_one(args.emp_id, log)
    employee = store.get(args.emp_id)
    print(f"1on1 기록 추가: {employee.name} · {log.date} · {log.kind}")
    if actions:
        print(f"  Action: {actions[0].text} (기한 {actions[0].due or '미정'}, {actions[0].status})")
    return 0


def cmd_add_note(args: argparse.Namespace) -> int:
    store = _store(args)
    note = TimelineNote(
        date=args.date,
        category=args.category,
        title=args.title,
        detail=args.detail or "",
        follow_up=args.follow_up or "",
    )
    store.add_note(args.emp_id, note)
    employee = store.get(args.emp_id)
    print(f"특이사항 추가: {employee.name} · {note.date} · [{note.category}] {note.title}")
    return 0


def cmd_add_kpi(args: argparse.Namespace) -> int:
    store = _store(args)
    kpi = KPIItem(
        name=args.kpi_name,
        weight=args.weight,
        target=args.target or "",
        actual=args.actual or "",
        target_value=args.target_value,
        actual_value=args.actual_value,
        achievement_pct=args.achievement,
        period=args.period or "",
    )
    store.add_kpi(args.emp_id, kpi)
    print(f"KPI 추가: {store.get(args.emp_id).name} · {kpi.name} (달성 {_fmt_pct(kpi.achievement)})")
    return 0


def cmd_add_skill(args: argparse.Namespace) -> int:
    store = _store(args)
    skill = SkillItem(name=args.skill_name, category=args.category, level=args.level, note=args.note or "")
    saved = store.add_skill(args.emp_id, skill)
    print(f"역량 저장: {store.get(args.emp_id).name} · {saved.name} {saved.level}단계 ({SKILL_LEVELS[saved.level]})")
    return 0


def cmd_add_role(args: argparse.Namespace) -> int:
    store = _store(args)
    role = RoleAssignment(area=args.area, kind=args.kind, detail=args.detail or "", backup_for=args.backup_for or "")
    store.add_role(args.emp_id, role)
    print(f"역할 추가: {store.get(args.emp_id).name} · [{role.kind}] {role.area}")
    return 0


def cmd_attendance(args: argparse.Namespace) -> int:
    store = _store(args)
    record = AttendanceRecord(
        period=args.period,
        annual_granted=args.granted,
        annual_used=args.used,
        overtime_hours=args.overtime,
        holiday_work_days=args.holiday,
        business_trips=args.trips,
        note=args.note or "",
    )
    store.set_attendance(args.emp_id, record)
    employee = store.get(args.emp_id)
    print(
        f"근태 저장: {employee.name} · {record.period} "
        f"연차 잔여 {employee.attendance_remaining_total(record):g}일 / 야근 {record.overtime_hours:g}h"
    )
    return 0


def cmd_add_leave(args: argparse.Namespace) -> int:
    store = _store(args)
    days = args.days if args.days is not None else compute_leave_days(args.kind, args.start, args.end)
    record = LeaveRecord(
        start_date=args.start,
        end_date=args.end or args.start,
        kind=args.kind,
        days=days,
        reason=args.reason or "",
        status=args.status,
    )
    saved = store.add_leave(args.emp_id, record)
    employee = store.get(args.emp_id)
    print(
        f"연차 사용 등록: {employee.name} · {saved.period_text} · {saved.kind} {saved.days:g}일 "
        f"[{saved.status}] ({saved.id})"
    )
    attendance = employee.current_attendance
    if attendance:
        print(
            f"  {attendance.period} 연차: 발생 {attendance.annual_granted:g}일 · "
            f"사용 {employee.attendance_used_total(attendance):g}일 · "
            f"잔여 {employee.attendance_remaining_total(attendance):g}일"
        )
    return 0


def cmd_leaves(args: argparse.Namespace) -> int:
    store = _store(args)
    employee = store.get(args.emp_id)
    records = employee.leave_records
    if args.period:
        records = employee.leaves_in_period(args.period)
    if not records:
        print(f"{employee.name} 의 연차 사용 내역이 없습니다.")
        return 0
    rows = [
        [r.id, r.period_text, r.kind, f"{r.days:g}", r.status, r.reason or "—"]
        for r in sorted(records, key=lambda r: r.start_date, reverse=True)
    ]
    print(f"\n{employee.name} ({employee.emp_id}) 연차 사용 내역 {len(rows)}건\n")
    _print_table(["번호", "기간", "유형", "일수", "상태", "사유"], rows)
    attendance = employee.current_attendance
    if attendance:
        print(
            f"\n{attendance.period} 연차: 발생 {attendance.annual_granted:g}일 · "
            f"직접 입력 {attendance.annual_used:g}일 · 승인 내역 {employee.approved_leave_days(attendance.period):g}일 · "
            f"잔여 {employee.attendance_remaining_total(attendance):g}일"
        )
    print()
    return 0


def cmd_leave_status(args: argparse.Namespace) -> int:
    store = _store(args)
    record = store.set_leave_status(args.emp_id, args.leave_id, args.status)
    employee = store.get(args.emp_id)
    print(f"연차 상태 변경: {employee.name} · {record.id} {record.kind} {record.days:g}일 → {record.status}")
    attendance = employee.current_attendance
    if attendance:
        print(f"  잔여 연차 {employee.attendance_remaining_total(attendance):g}일")
    return 0


def cmd_remove_leave(args: argparse.Namespace) -> int:
    store = _store(args)
    removed = store.remove_leave(args.emp_id, args.leave_id)
    employee = store.get(args.emp_id)
    print(f"연차 내역 삭제: {employee.name} · {removed.id} {removed.period_text} {removed.kind}")
    attendance = employee.current_attendance
    if attendance:
        print(f"  잔여 연차 {employee.attendance_remaining_total(attendance):g}일")
    return 0


def cmd_export_excel(args: argparse.Namespace) -> int:
    store = _store(args)
    employees = store.all()
    if not employees:
        print("팀원 데이터가 없습니다. 먼저 `init-sample` 또는 `add` 로 등록하세요.")
        return 1
    out = Path(args.out).expanduser() if args.out else DEFAULT_EXCEL
    path = export_workbook(employees, out, team_name=args.team, manager=args.manager)
    print(f"엑셀 관리 문서 생성: {path}")
    print(f"  시트 6개 · 팀원 {len(employees)}명 · 기준일 {date.today().isoformat()}")
    return 0


def cmd_export_card(args: argparse.Namespace) -> int:
    store = _store(args)
    outdir = Path(args.outdir).expanduser() if args.outdir else DEFAULT_CARD_DIR
    if args.emp_id:
        employee = store.get(args.emp_id)
        from .exporter_html import export_card

        path = export_card(employee, outdir / f"{employee.emp_id}_{employee.name}.html", team_name=args.team, manager=args.manager)
        print(f"직원 카드 생성: {path}")
        return 0
    paths = export_cards(store.all(), outdir, team_name=args.team, manager=args.manager)
    print(f"직원 카드 {len(paths)}개 생성: {outdir}")
    print(f"  목차: {outdir / 'index.html'}")
    return 0


def cmd_init_sample(args: argparse.Namespace) -> int:
    store = _store(args)
    if store.exists() and not args.force:
        print(f"이미 데이터 파일이 있습니다: {store.path}")
        print("  덮어쓰려면 --force 를 붙이세요(기존 데이터가 사라집니다).")
        return 1
    count = store.seed(build_sample_employees(), overwrite=True)
    print(f"예시 데이터 {count}명을 넣었습니다: {store.path}")
    print("  ※ 이름·연락처는 모두 가상 예시입니다. 실제 팀원 정보로 바꿔 사용하세요.")
    return 0


# --- 인자 정의 ---------------------------------------------------------------


def _employee_fields(parser: argparse.ArgumentParser, required: bool) -> None:
    parser.add_argument("--name", required=required, help="이름")
    parser.add_argument("--part", help="소속 파트 (예: 생산관리파트)")
    parser.add_argument("--position", help="직급 (사원·주임·대리·과장)")
    parser.add_argument("--title", help="직책 (파트장·팀장 등)")
    parser.add_argument("--english", help="영문명")
    parser.add_argument("--local", help="현지명(중국어명 등)")
    parser.add_argument("--hire", help="입사일 YYYY-MM-DD")
    parser.add_argument("--birth", help="생년월일 YYYY-MM-DD")
    parser.add_argument("--phone", help="연락처")
    parser.add_argument("--email", help="이메일")
    parser.add_argument("--emergency", help="비상연락처")
    parser.add_argument("--employment", choices=["정규", "계약", "파견", "인턴"], help="고용 형태")
    parser.add_argument("--visa", help="체류자격·만료일")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="team-manager",
        description="팀원 관리 프로그램 — 인적사항·R&R·KPI·1on1·역량·특이사항 관리 및 엑셀/HTML 출력",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "예시:\n"
            "  python -m team_manager.cli init-sample\n"
            "  python -m team_manager.cli list\n"
            "  python -m team_manager.cli add-leave PS-1904 --start 2026-12-24 --reason '연말 휴가'\n"
            "  python -m team_manager.cli export-excel -o reports/팀원_종합_관리문서.xlsx\n"
        ),
    )
    parser.add_argument("--data", default=str(DEFAULT_DATA_PATH), help="데이터 파일 경로 (기본: data/employees.json)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="팀원 목록")
    p.add_argument("--part", help="파트 필터")
    p.add_argument("--query", help="이름·사번·담당업무 검색어")
    p.add_argument("--sort", choices=["part", "name", "kpi", "hire"], default="part")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("summary", help="팀 종합현황 요약")
    p.set_defaults(func=cmd_summary)

    p = sub.add_parser("view", help="팀원 한 명 상세 보기")
    p.add_argument("emp_id")
    p.set_defaults(func=cmd_view)

    p = sub.add_parser("add", help="팀원 추가")
    p.add_argument("--id", required=True, help="사번 (예: PS-2301)")
    _employee_fields(p, required=True)
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("update", help="팀원 기본정보 수정")
    p.add_argument("emp_id")
    _employee_fields(p, required=False)
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("add-1on1", help="1on1 면담 기록 추가")
    p.add_argument("emp_id")
    p.add_argument("--date", default=date.today().isoformat(), help="면담일 YYYY-MM-DD (기본: 오늘)")
    p.add_argument("--kind", choices=list(ONEOONE_KINDS), default="정기 1on1")
    p.add_argument("--topic", help="주제")
    p.add_argument("--concerns", help="팀원 의견·고민")
    p.add_argument("--advice", help="팀장 조언·합의")
    p.add_argument("--action", help="Action Item 내용")
    p.add_argument("--due", help="Action 기한 YYYY-MM-DD")
    p.add_argument("--status", choices=list(ACTION_STATUSES), default="진행")
    p.add_argument("--manager", default="", help="면담자")
    p.set_defaults(func=cmd_add_one_on_one)

    p = sub.add_parser("add-note", help="특이사항 기록 추가")
    p.add_argument("emp_id")
    p.add_argument("--date", default=date.today().isoformat())
    p.add_argument("--category", choices=list(NOTE_CATEGORIES), default="기타")
    p.add_argument("--title", required=True)
    p.add_argument("--detail", help="내용")
    p.add_argument("--follow-up", dest="follow_up", help="후속 조치")
    p.set_defaults(func=cmd_add_note)

    p = sub.add_parser("add-kpi", help="KPI 추가")
    p.add_argument("emp_id")
    p.add_argument("--kpi-name", dest="kpi_name", required=True)
    p.add_argument("--weight", type=float, default=0)
    p.add_argument("--target", help="목표(표시용)")
    p.add_argument("--actual", help="실적(표시용)")
    p.add_argument("--target-value", dest="target_value", type=float)
    p.add_argument("--actual-value", dest="actual_value", type=float)
    p.add_argument("--achievement", type=float, help="달성률 직접 입력(%)")
    p.add_argument("--period", default="2026 하반기")
    p.set_defaults(func=cmd_add_kpi)

    p = sub.add_parser("add-skill", help="역량 등급 입력/갱신")
    p.add_argument("emp_id")
    p.add_argument("--skill-name", dest="skill_name", required=True)
    p.add_argument("--category", choices=["직무", "언어"], default="직무")
    p.add_argument("--level", type=int, choices=[1, 2, 3, 4, 5], required=True)
    p.add_argument("--note")
    p.set_defaults(func=cmd_add_skill)

    p = sub.add_parser("add-role", help="담당 업무 추가")
    p.add_argument("emp_id")
    p.add_argument("--area", required=True)
    p.add_argument("--kind", choices=list(ROLE_KINDS), default="주담당")
    p.add_argument("--detail")
    p.add_argument("--backup-for", dest="backup_for", help="대체 대상")
    p.set_defaults(func=cmd_add_role)

    p = sub.add_parser("attendance", help="근태(연차·야근) 입력")
    p.add_argument("emp_id")
    p.add_argument("--period", default=str(date.today().year))
    p.add_argument("--granted", type=float, default=0, help="연차 발생일수")
    p.add_argument("--used", type=float, default=0, help="연차 사용일수(직접 입력)")
    p.add_argument("--overtime", type=float, default=0, help="야근 시간")
    p.add_argument("--holiday", type=float, default=0, help="휴일근무 일수")
    p.add_argument("--trips", type=int, default=0, help="출장 횟수")
    p.add_argument("--note")
    p.set_defaults(func=cmd_attendance)

    p = sub.add_parser("add-leave", help="연차 사용 내역 등록")
    p.add_argument("emp_id")
    p.add_argument("--start", default=date.today().isoformat(), help="시작일 YYYY-MM-DD (기본: 오늘)")
    p.add_argument("--end", help="마지막 날 YYYY-MM-DD (반차·하루는 생략)")
    p.add_argument("--kind", choices=list(LEAVE_KINDS), default="연차")
    p.add_argument("--days", type=float, help="일수 (생략하면 유형·기간으로 자동 계산)")
    p.add_argument("--reason", help="사유")
    p.add_argument("--status", choices=list(LEAVE_STATUSES), default="신청")
    p.set_defaults(func=cmd_add_leave)

    p = sub.add_parser("leaves", help="연차 사용 내역 보기")
    p.add_argument("emp_id")
    p.add_argument("--period", help="연도 필터 (예: 2026)")
    p.set_defaults(func=cmd_leaves)

    p = sub.add_parser("leave-status", help="연차 내역 상태 변경 (신청·승인·반려)")
    p.add_argument("emp_id")
    p.add_argument("leave_id", help="연차 내역 번호 (예: LV-001)")
    p.add_argument("--status", choices=list(LEAVE_STATUSES), default="승인")
    p.set_defaults(func=cmd_leave_status)

    p = sub.add_parser("remove-leave", help="연차 내역 삭제")
    p.add_argument("emp_id")
    p.add_argument("leave_id")
    p.set_defaults(func=cmd_remove_leave)

    p = sub.add_parser("export-excel", help="엑셀 관리 문서 생성")
    p.add_argument("-o", "--out", help="저장 경로 (기본: output/팀원_종합_관리문서.xlsx)")
    p.add_argument("--team", default="생산지원팀")
    p.add_argument("--manager", default="신동만")
    p.set_defaults(func=cmd_export_excel)

    p = sub.add_parser("export-card", help="직원 관리 카드 HTML 생성")
    p.add_argument("emp_id", nargs="?", help="생략하면 전원")
    p.add_argument("--outdir", help="저장 폴더 (기본: output/cards)")
    p.add_argument("--team", default="생산지원팀")
    p.add_argument("--manager", default="신동만")
    p.set_defaults(func=cmd_export_card)

    p = sub.add_parser("init-sample", help="예시 데이터 넣기")
    p.add_argument("--force", action="store_true", help="기존 데이터를 덮어씀")
    p.set_defaults(func=cmd_init_sample)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except (KeyError, ValueError, FileExistsError) as error:
        message = error.args[0] if error.args else str(error)
        print(f"오류: {message}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

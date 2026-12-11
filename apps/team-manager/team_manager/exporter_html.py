"""직원별 관리 카드 HTML 생성기.

출력해서 팀원과 면담할 때 보거나, 브라우저에서 바로 열어 확인할 수 있는
한 사람 분량의 관리 카드를 만듭니다. 외부 라이브러리·인터넷 없이 동작하며,
인쇄(A4) 시 배경색이 유지되도록 ``print-color-adjust`` 를 넣었습니다.
"""

from __future__ import annotations

import html
from datetime import date
from pathlib import Path
from typing import Sequence

from .models import SKILL_LEVELS, Employee

CSS = """
:root {
  --navy: #1b2a4a;
  --slate: #46546e;
  --line: #dde3ec;
  --light: #f4f7fb;
  --muted: #6b7785;
  --gold: #a98436;
  --green: #1f6b4e;
  --red: #b3261e;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 28px 20px 48px;
  font-family: "Malgun Gothic", "맑은 고딕", "Apple SD Gothic Neo", "Noto Sans KR", system-ui, sans-serif;
  color: #1f2937; background: #eef1f6; font-size: 14px; line-height: 1.55;
  -webkit-print-color-adjust: exact; print-color-adjust: exact;
}
.card { max-width: 900px; margin: 0 auto; background: #fff; border-radius: 14px; overflow: hidden;
        box-shadow: 0 10px 30px rgba(27,42,74,.10); }
.hero { background: var(--navy); color: #fff; padding: 26px 30px 22px; }
.hero .eyebrow { font-size: 11px; letter-spacing: .14em; color: #b9c6dc; text-transform: uppercase; }
.hero h1 { margin: 6px 0 4px; font-size: 27px; letter-spacing: -.02em; }
.hero .sub { font-size: 13px; color: #cfd9e8; }
.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 1px; background: var(--line); }
.stat { background: var(--light); padding: 14px 18px; }
.stat .k { font-size: 11px; color: var(--slate); font-weight: 700; letter-spacing: .02em; }
.stat .v { font-size: 20px; font-weight: 700; color: var(--navy); margin-top: 2px; }
.body { padding: 8px 30px 32px; }
section { margin-top: 26px; }
h2 { font-size: 13px; color: var(--navy); margin: 0 0 10px; padding-bottom: 7px;
     border-bottom: 2px solid var(--gold); letter-spacing: .02em; }
h2 span { color: var(--muted); font-weight: 400; margin-left: 8px; font-size: 12px; }
table { width: 100%; border-collapse: collapse; font-size: 12.5px; }
th, td { border: 1px solid var(--line); padding: 7px 10px; vertical-align: top; text-align: left; }
th { background: var(--light); color: var(--slate); font-weight: 700; width: 110px; white-space: nowrap; }
table.grid th { width: auto; text-align: center; white-space: normal; }
table.grid td { text-align: center; }
table.grid td.left { text-align: left; }
.tag { display: inline-block; padding: 2px 8px; border-radius: 999px; font-size: 11px; font-weight: 700; }
.tag.p { background: #e9eef5; color: var(--navy); }
.tag.b { background: #fbf0da; color: #8a5a12; }
.tag.good { background: #ddefe6; color: var(--green); }
.tag.bad { background: #fbe4e1; color: var(--red); }
.tag.mid { background: #eef2f8; color: var(--slate); }
.bar { position: relative; height: 7px; border-radius: 4px; background: #e7ecf3; overflow: hidden; min-width: 70px; }
.bar > i { position: absolute; inset: 0 auto 0 0; background: var(--navy); border-radius: 4px; }
.bar.good > i { background: var(--green); }
.bar.bad > i { background: var(--red); }
.note { border-left: 3px solid var(--line); padding: 2px 0 2px 12px; margin-bottom: 12px; }
.note .when { font-size: 11.5px; color: var(--muted); font-weight: 700; }
.note .title { font-weight: 700; margin: 2px 0 3px; }
.note p { margin: 3px 0; }
.note .follow { color: var(--slate); font-size: 12.5px; }
.oo { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; margin-bottom: 12px; }
.oo .head { display: flex; justify-content: space-between; align-items: baseline; gap: 10px; }
.oo .head .date { font-weight: 700; color: var(--navy); }
.oo dl { margin: 8px 0 0; }
.oo dt { font-size: 11px; color: var(--muted); font-weight: 700; margin-top: 6px; }
.oo dd { margin: 1px 0 0; font-size: 12.5px; }
.actions { margin-top: 8px; padding-top: 8px; border-top: 1px dashed var(--line); }
.actions li { font-size: 12.5px; margin: 3px 0; }
.muted { color: var(--muted); }
.swatches { display: flex; gap: 6px; flex-wrap: wrap; font-size: 11px; }
.swatches span { padding: 2px 7px; border-radius: 4px; }
footer { margin-top: 30px; padding-top: 12px; border-top: 1px solid var(--line);
         font-size: 11px; color: var(--muted); display: flex; justify-content: space-between; }
@media print {
  body { background: #fff; padding: 0; font-size: 12px; }
  .card { box-shadow: none; max-width: none; border-radius: 0; }
  section { break-inside: avoid; }
  .oo, .note { break-inside: avoid; }
}
"""


def _e(value: object) -> str:
    return html.escape("" if value is None else str(value))


def _lvl_tag(level: int) -> str:
    return f'<span class="tag mid">{level} · {_e(SKILL_LEVELS.get(level, ""))}</span>'


def _kpi_bar(achievement: float | None) -> str:
    if achievement is None:
        return '<span class="muted">—</span>'
    width = max(2, min(100, achievement))
    cls = "good" if achievement >= 100 else ("bad" if achievement < 80 else "")
    return (
        f'<div style="display:flex;align-items:center;gap:8px">'
        f'<div class="bar {cls}"><i style="width:{width}%"></i></div>'
        f'<b style="font-variant-numeric:tabular-nums">{achievement:.1f}%</b></div>'
    )


def _stat(label: str, value: str) -> str:
    return f'<div class="stat"><div class="k">{_e(label)}</div><div class="v">{value}</div></div>'


def render_employee_card(employee: Employee, as_of: date | None = None, team_name: str = "생산지원팀", manager: str = "신동만") -> str:
    """한 팀원의 관리 카드 HTML 문자열을 만듭니다."""
    today = as_of or date.today()
    emp = employee

    # --- 요약 수치 -------------------------------------------------------
    score = emp.kpi_score
    score_text = "—" if score is None else f"{score:.1f}%"
    latest = emp.latest_one_on_one
    gap = emp.days_since_one_on_one
    gap_text = "기록 없음" if gap is None else f"{gap}일 전"
    leave = emp.current_attendance
    leave_text = "—" if not leave else f"{leave.annual_remaining:g}일"
    action_text = f"{len(emp.open_actions)}건"

    # --- 인적사항 --------------------------------------------------------
    name_html = _e(emp.name)
    aliases = [value for value in (emp.local_name, emp.english_name) if value]
    if aliases:
        name_html += f" ({_e(' / '.join(aliases))})"
    hire_html = _e(emp.hire_date) + (
        f" <span class='muted'>(근속 {emp.tenure_years:.1f}년)</span>" if emp.tenure_years is not None else ""
    )
    birth_html = _e(emp.birth_date) + (f" <span class='muted'>({emp.age}세)</span>" if emp.age else "")
    contact_html = f"{_e(emp.phone or '—')} &nbsp;·&nbsp; {_e(emp.email or '—')}"
    info_rows = [
        ("사번", _e(emp.emp_id)),
        ("이름", name_html),
        (
            "소속",
            " / ".join(
                part
                for part in (
                    _e(emp.part or "파트 미지정"),
                    _e(emp.position),
                    _e(emp.title),
                )
                if part
            ),
        ),
        ("입사일", hire_html),
        ("생년월일", birth_html),
        ("고용 형태", _e(emp.employment_type)),
        ("체류 자격", _e(emp.visa_status or "—")),
        ("연락처", contact_html),
        ("비상연락처", _e(emp.emergency_contact or "—")),
    ]
    info_html = "".join(f"<tr><th>{_e(k)}</th><td>{v}</td></tr>" for k, v in info_rows)

    # --- R&R -------------------------------------------------------------
    role_rows = "".join(
        f"<tr><td class='left'><span class='tag {'p' if r.kind == '주담당' else 'b'}'>{_e(r.kind)}</span></td>"
        f"<td class='left'><b>{_e(r.area)}</b></td>"
        f"<td class='left'>{_e(r.detail or '—')}"
        + (f"<div class='muted'>대체 대상: {_e(r.backup_for)}</div>" if r.backup_for else "")
        + "</td></tr>"
        for r in emp.roles
    ) or "<tr><td colspan='3' class='muted'>등록된 역할이 없습니다.</td></tr>"

    # --- KPI -------------------------------------------------------------
    kpi_rows = "".join(
        f"<tr><td class='left' colspan='2'>{_e(k.name)}{f'<div class=muted>{_e(k.feedback)}</div>' if k.feedback else ''}</td>"
        f"<td>{k.weight:g}%</td><td>{_e(k.target or '—')}</td><td>{_e(k.actual or '—')}</td>"
        f"<td>{_kpi_bar(k.achievement)}</td><td>{_e(k.grade or '—')}</td></tr>"
        for k in emp.kpis
    ) or "<tr><td colspan='7' class='muted'>등록된 KPI가 없습니다.</td></tr>"

    # --- 1on1 ------------------------------------------------------------
    logs = sorted(emp.one_on_ones, key=lambda o: o.date, reverse=True)
    oo_html = ""
    for log in logs:
        actions = "".join(
            f"<li>{'☑' if a.status == '완료' else '☐'} {_e(a.text)}"
            f"<span class='muted'> · {_e(a.due or '기한 미정')} · {_e(a.status)}</span></li>"
            for a in log.action_items
        )
        oo_html += (
            f"<div class='oo'><div class='head'><span class='date'>{_e(log.date)}</span>"
            f"<span class='tag mid'>{_e(log.kind)}</span></div>"
            f"<div style='font-weight:700;margin-top:4px'>{_e(log.topic or '(주제 미기재)')}</div>"
            f"<dl><dt>팀원 의견 · 고민</dt><dd>{_e(log.concerns or '—')}</dd>"
            f"<dt>팀장 조언 · 합의</dt><dd>{_e(log.advice or '—')}</dd></dl>"
            + (f"<div class='actions'><div class='muted' style='font-size:11px;font-weight:700'>ACTION ITEM</div><ul style='margin:4px 0 0;padding-left:18px'>{actions}</ul></div>" if actions else "")
            + "</div>"
        )
    oo_html = oo_html or "<p class='muted'>면담 기록이 없습니다. 이번 달 1on1을 잡아 보세요.</p>"

    # --- 스킬 ------------------------------------------------------------
    def skill_block(category: str) -> str:
        items = emp.skills_of(category)
        if not items:
            return "<p class='muted'>—</p>"
        rows = "".join(
            f"<tr><td class='left'>{_e(s.name)}</td><td>{_lvl_tag(s.level)}</td>"
            f"<td class='left'>{_e(s.note or '')}</td></tr>"
            for s in sorted(items, key=lambda s: -s.level)
        )
        return f"<table class='grid'><thead><tr><th>역량</th><th>수준</th><th>메모</th></tr></thead><tbody>{rows}</tbody></table>"

    # --- 특이사항 --------------------------------------------------------
    notes = sorted(emp.timeline, key=lambda t: t.date, reverse=True)
    timeline_html = "".join(
        f"<div class='note'><div class='when'>{_e(n.date)} · {_e(n.category)}</div>"
        f"<div class='title'>{_e(n.title or '(제목 없음)')}</div>"
        f"<p>{_e(n.detail or '')}</p>"
        + (f"<p class='follow'>→ {_e(n.follow_up)}</p>" if n.follow_up else "")
        + "</div>"
        for n in notes
    ) or "<p class='muted'>특이사항 기록이 없습니다.</p>"

    edu = "".join(
        f"<li><b>{_e(label)}</b> {_e(', '.join(values) or '—')}</li>"
        for label, values in (
            ("자격·면허", emp.certificates),
            ("최근 교육", emp.trainings_recent),
            ("추천 교육", emp.trainings_planned),
        )
    )

    traits = "".join(
        f"<tr><th>{_e(label)}</th><td>{_e(value or '—')}</td></tr>"
        for label, value in (
            ("강점", emp.strengths),
            ("선호 업무 방식", emp.preferred_style),
            ("동기부여 포인트", emp.motivation),
            ("건강 · 컨디션", emp.health_notes),
            ("기타 특이사항", emp.other_notes),
        )
    )

    level_colors = {1: "#edf2f8", 2: "#d9e4f1", 3: "#bcd1e8", 4: "#93b2d5", 5: "#6488b5"}
    swatches = "".join(
        f"<span style='background:{level_colors[level]};color:{'#fff' if level == 5 else '#1b2a4a'}'>"
        f"{level} · {_e(label)}</span>"
        for level, label in SKILL_LEVELS.items()
    )

    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(emp.name)} · 팀원 관리 카드</title>
<style>{CSS}</style>
</head>
<body>
<div class="card">
  <div class="hero">
    <div class="eyebrow">{_e(team_name)} · MEMBER PROFILE</div>
    <h1>{_e(emp.name)}</h1>
    <div class="sub">{_e(emp.emp_id)} &nbsp;|&nbsp; {_e(emp.part or '파트 미지정')}
      {' / ' + _e(emp.position) if emp.position else ''}
      {' · ' + _e(emp.title) if emp.title else ''}
      &nbsp;|&nbsp; 기준일 {today.isoformat()}</div>
  </div>
  <div class="stats">
    {_stat("KPI 달성률", _e(score_text))}
    {_stat("최근 1on1", _e(gap_text))}
    {_stat("미완료 Action", _e(action_text))}
    {_stat("연차 잔여", _e(leave_text))}
  </div>
  <div class="body">

    <section>
      <h2>① 기본 인적사항</h2>
      <table>{info_html}</table>
    </section>

    <section>
      <h2>② 역할 분담 (R&amp;R)</h2>
      <table class="grid"><thead><tr><th>구분</th><th>업무 영역</th><th>상세 내용</th></tr></thead>
      <tbody>{role_rows}</tbody></table>
    </section>

    <section>
      <h2>③ KPI · 성과평가<span>가중 평균 {_e(score_text)}</span></h2>
      <table class="grid"><thead><tr><th colspan="2">KPI</th><th>가중치</th><th>목표</th><th>실적</th><th>달성률</th><th>등급</th></tr></thead>
      <tbody>{kpi_rows}</tbody></table>
    </section>

    <section>
      <h2>④ 1on1 면담 기록<span>{len(logs)}건</span></h2>
      {oo_html}
    </section>

    <section>
      <h2>⑤ 역량 · 스킬</h2>
      <div style="font-size:12px;color:#46546e;font-weight:700;margin:4px 0 6px">직무 역량</div>
      {skill_block("직무")}
      <div style="font-size:12px;color:#46546e;font-weight:700;margin:14px 0 6px">언어 역량</div>
      {skill_block("언어")}
      <div class="swatches" style="margin-top:12px">{swatches}</div>
      <ul style="margin-top:12px;padding-left:18px">{edu}</ul>
    </section>

    <section>
      <h2>⑥ 업무 성향 · 배려사항</h2>
      <table>{traits}</table>
    </section>

    <section>
      <h2>⑦ 특이사항 타임라인<span>최근순</span></h2>
      {timeline_html}
    </section>

    <footer>
      <span>{_e(team_name)} · 관리자 {_e(manager)}</span>
      <span>team-manager · 출력일 {today.isoformat()}</span>
    </footer>
  </div>
</div>
</body>
</html>
"""


def export_card(
    employee: Employee,
    path: str | Path,
    as_of: date | None = None,
    team_name: str = "생산지원팀",
    manager: str = "신동만",
) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        render_employee_card(employee, as_of=as_of, team_name=team_name, manager=manager),
        encoding="utf-8",
    )
    return path


def _safe_filename(employee: Employee) -> str:
    raw = f"{employee.emp_id}_{employee.name}"
    cleaned = "".join(ch for ch in raw if ch not in '\\/:*?"<>|').strip()
    return (cleaned or employee.emp_id) + ".html"


def export_cards(
    employees: Sequence[Employee],
    outdir: str | Path,
    as_of: date | None = None,
    team_name: str = "생산지원팀",
    manager: str = "신동만",
) -> list[Path]:
    """팀원 전원의 카드와 목차(index.html)를 만듭니다."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    links = []
    for emp in employees:
        path = export_card(emp, outdir / _safe_filename(emp), as_of=as_of, team_name=team_name, manager=manager)
        paths.append(path)
        score = emp.kpi_score
        links.append(
            f"<li><a href='{_e(path.name)}'><b>{_e(emp.name)}</b></a>"
            f"<span class='meta'>{_e(emp.part)} · {_e(emp.position)}"
            f" · KPI {'—' if score is None else f'{score:.1f}%'}</span></li>"
        )
    today = (as_of or date.today()).isoformat()
    index = f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(team_name)} 팀원 관리 카드</title>
<style>
body{{font-family:"Malgun Gothic","맑은 고딕","Apple SD Gothic Neo",sans-serif;background:#eef1f6;margin:0;padding:36px 20px;color:#1f2937}}
.wrap{{max-width:760px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;box-shadow:0 10px 30px rgba(27,42,74,.1)}}
header{{background:#1b2a4a;color:#fff;padding:24px 28px}}
header .e{{font-size:11px;letter-spacing:.14em;color:#b9c6dc}}
header h1{{margin:6px 0 4px;font-size:23px}}
header p{{margin:0;font-size:12.5px;color:#cfd9e8}}
ul{{list-style:none;margin:0;padding:16px 28px 26px}}
li{{border-bottom:1px solid #dde3ec}}
li:last-child{{border-bottom:0}}
a{{display:flex;justify-content:space-between;align-items:baseline;gap:12px;padding:14px 4px;text-decoration:none;color:#1b2a4a;font-size:15px}}
a:hover{{background:#f4f7fb}}
.meta{{font-size:12px;color:#6b7785;font-weight:400}}
</style></head>
<body><div class="wrap">
<header><div class="e">{_e(team_name)} · MEMBER CARDS</div><h1>팀원 관리 카드</h1>
<p>기준일 {today} · {len(employees)}명 · 관리자 {_e(manager)}</p></header>
<ul>{''.join(links)}</ul>
</div></body></html>
"""
    (outdir / "index.html").write_text(index, encoding="utf-8")
    return paths

"""팀원 관리 데이터 모델.

모든 모델은 dataclass라서 ``asdict()`` 로 그대로 JSON에 저장하고 되돌릴 수 있습니다.
날짜는 ``YYYY-MM-DD`` 문자열로 저장합니다(엑셀·JSON 어디서나 읽기 쉽게).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

# --- 선택지 상수 (엑셀·CLI에서 같은 값을 씁니다) -------------------------------

SKILL_LEVELS: dict[int, str] = {
    1: "기초",
    2: "보조 가능",
    3: "독립 수행",
    4: "숙련·지도 가능",
    5: "전문가",
}

ROLE_KINDS = ("주담당", "백업")
ONEOONE_KINDS = ("정기 1on1", "업무 고충", "커리어 상담", "평가 피드백", "기타")
NOTE_CATEGORIES = ("칭찬", "지도", "경조사", "컨디션", "기타")
ACTION_STATUSES = ("진행", "완료", "보류")
GRADES = ("S", "A", "B", "C", "D")

# 연차 사용 내역
LEAVE_KINDS = ("연차", "오전반차", "오후반차", "병가", "공가·경조사")
LEAVE_STATUSES = ("신청", "승인", "반려")
LEAVE_HALF_DAY_KINDS = ("오전반차", "오후반차")
# 연차(발생 일수)에서 차감되는 유형 — 병가·공가는 별도 관리
LEAVE_ANNUAL_KINDS = ("연차", "오전반차", "오후반차")


# --- 날짜/숫자 도우미 ---------------------------------------------------------


def to_date(value: Any) -> date | None:
    """문자열·date·datetime을 date로 바꿉니다. 비었거나 형식이 틀리면 None."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip().replace(".", "-").replace("/", "-")
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y%m%d"):
        try:
            parsed = datetime.strptime(text, fmt)
            return parsed.date()
        except ValueError:
            continue
    return None


def to_iso(value: Any) -> str:
    """어떤 날짜 입력이든 ``YYYY-MM-DD`` 문자열로 정리합니다(실패하면 원문 유지)."""
    parsed = to_date(value)
    if parsed:
        return parsed.isoformat()
    return "" if value is None else str(value).strip()


def _as_float(value: Any, default: float | None = None) -> float | None:
    if value is None or value == "":
        return default
    try:
        return float(str(value).replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return default


def business_days(start: Any, end: Any = None) -> int:
    """두 날짜 사이의 평일(월~금) 일수. 주말은 세지 않습니다."""
    first = to_date(start)
    if first is None:
        return 0
    last = to_date(end) or first
    if last < first:
        first, last = last, first
    counted = 0
    cursor = first
    while cursor <= last:
        if cursor.weekday() < 5:
            counted += 1
        cursor = cursor + timedelta(days=1)
    return counted


def compute_leave_days(kind: str, start: Any, end: Any = None) -> float:
    """유형·기간으로 연차 사용 일수를 자동 계산합니다.

    반차는 0.5일, 나머지는 기간 안의 평일 수(주말·공휴일 제외)입니다.
    기간이 주말뿐이면 1일로 봅니다.
    """
    if kind in LEAVE_HALF_DAY_KINDS:
        return 0.5
    counted = business_days(start, end)
    if counted > 0:
        return float(counted)
    return 1.0 if to_date(start) else 0.0


def _clamp_level(value: Any) -> int:
    number = _as_float(value)
    if number is None:
        number = 3
    return max(1, min(5, int(round(number))))


def _list_of_str(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        parts = [p.strip() for p in value.replace(";", ",").replace("|", ",").split(",")]
        return [p for p in parts if p]
    return [str(v).strip() for v in value if str(v).strip()]


# --- 하위 모델 ---------------------------------------------------------------


@dataclass
class ActionItem:
    """1on1에서 정한 약속(후속 조치) 한 건."""

    text: str
    due: str = ""
    status: str = "진행"

    def __post_init__(self) -> None:
        self.due = to_iso(self.due)
        if self.status not in ACTION_STATUSES:
            self.status = "진행"

    @property
    def is_open(self) -> bool:
        return self.status != "완료"

    def is_overdue(self, today: date | None = None) -> bool:
        today = today or date.today()
        due = to_date(self.due)
        return bool(due and self.is_open and due < today)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActionItem":
        return cls(
            text=str(data.get("text", "")),
            due=to_iso(data.get("due", "")),
            status=str(data.get("status", "진행")),
        )


@dataclass
class RoleAssignment:
    """담당 업무 한 건. kind='주담당'이면 주 업무, '백업'이면 대체 수행 업무."""

    area: str
    kind: str = "주담당"
    detail: str = ""
    backup_for: str = ""  # 인수인계·대체 대상(누구의 어떤 업무를 받는지)

    def __post_init__(self) -> None:
        if self.kind not in ROLE_KINDS:
            self.kind = "주담당"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RoleAssignment":
        return cls(
            area=str(data.get("area", "")),
            kind=str(data.get("kind", "주담당")),
            detail=str(data.get("detail", "")),
            backup_for=str(data.get("backup_for", "")),
        )


@dataclass
class SkillItem:
    """직무·언어 역량 한 건. level 1~5 (SKILL_LEVELS)."""

    name: str
    category: str = "직무"  # 직무 | 언어
    level: int = 3
    note: str = ""

    def __post_init__(self) -> None:
        self.level = _clamp_level(self.level)

    @property
    def level_label(self) -> str:
        return SKILL_LEVELS.get(self.level, "")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SkillItem":
        return cls(
            name=str(data.get("name", "")),
            category=str(data.get("category", "직무")),
            level=_clamp_level(data.get("level", 3)),
            note=str(data.get("note", "")),
        )


@dataclass
class KPIItem:
    """개인 KPI 한 건. 목표/실적을 숫자로 넣으면 달성률이 자동 계산됩니다."""

    name: str
    weight: float = 0.0  # 가중치(%)
    target: str = ""  # 표시용 목표(예: "95% 이상", "월 1회")
    actual: str = ""  # 표시용 실적
    target_value: float | None = None
    actual_value: float | None = None
    achievement_pct: float | None = None  # 직접 입력한 달성률(있으면 우선)
    unit: str = "%"
    period: str = "2026 하반기"
    grade: str = ""
    feedback: str = ""

    def __post_init__(self) -> None:
        self.weight = _as_float(self.weight, 0.0) or 0.0
        self.target_value = _as_float(self.target_value)
        self.actual_value = _as_float(self.actual_value)
        self.achievement_pct = _as_float(self.achievement_pct)
        if self.grade and self.grade.upper() in GRADES:
            self.grade = self.grade.upper()

    @property
    def achievement(self) -> float | None:
        """달성률(%). 직접 입력값이 있으면 그것을, 아니면 실적/목표로 계산."""
        if self.achievement_pct is not None:
            return round(self.achievement_pct, 1)
        if self.target_value and self.actual_value is not None and self.target_value != 0:
            return round(self.actual_value / self.target_value * 100, 1)
        return None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "KPIItem":
        return cls(
            name=str(data.get("name", "")),
            weight=data.get("weight", 0),
            target=str(data.get("target", "")),
            actual=str(data.get("actual", "")),
            target_value=data.get("target_value"),
            actual_value=data.get("actual_value"),
            achievement_pct=data.get("achievement_pct"),
            unit=str(data.get("unit", "%")),
            period=str(data.get("period", "")),
            grade=str(data.get("grade", "")),
            feedback=str(data.get("feedback", "")),
        )


@dataclass
class OneOnOneLog:
    """1on1 면담 기록 한 건."""

    date: str
    kind: str = "정기 1on1"
    topic: str = ""
    concerns: str = ""  # 팀원이 한 말·고민
    advice: str = ""  # 팀장의 조언·합의 사항
    action_items: list[ActionItem] = field(default_factory=list)
    manager: str = ""

    def __post_init__(self) -> None:
        self.date = to_iso(self.date)
        if self.kind not in ONEOONE_KINDS:
            self.kind = "기타"
        self.action_items = [
            item if isinstance(item, ActionItem) else ActionItem.from_dict(item)
            for item in self.action_items
        ]

    @property
    def open_actions(self) -> list[ActionItem]:
        return [item for item in self.action_items if item.is_open]

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["action_items"] = [item.to_dict() for item in self.action_items]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "OneOnOneLog":
        return cls(
            date=to_iso(data.get("date", "")),
            kind=str(data.get("kind", "정기 1on1")),
            topic=str(data.get("topic", "")),
            concerns=str(data.get("concerns", "")),
            advice=str(data.get("advice", "")),
            action_items=[ActionItem.from_dict(i) for i in data.get("action_items", [])],
            manager=str(data.get("manager", "")),
        )


@dataclass
class AttendanceRecord:
    """기간별 근태 요약(연차·특근·야근·출장)."""

    period: str = ""  # 예: "2026"
    annual_granted: float = 0.0
    annual_used: float = 0.0
    overtime_hours: float = 0.0
    holiday_work_days: float = 0.0
    business_trips: int = 0
    note: str = ""

    def __post_init__(self) -> None:
        self.annual_granted = _as_float(self.annual_granted, 0.0) or 0.0
        self.annual_used = _as_float(self.annual_used, 0.0) or 0.0
        self.overtime_hours = _as_float(self.overtime_hours, 0.0) or 0.0
        self.holiday_work_days = _as_float(self.holiday_work_days, 0.0) or 0.0
        self.business_trips = int(_as_float(self.business_trips, 0) or 0)

    @property
    def annual_remaining(self) -> float:
        """직접 입력한 사용일만 반영한 잔여(연차 내역은 Employee가 합산)."""
        return round(self.annual_granted - self.annual_used, 1)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AttendanceRecord":
        return cls(
            period=str(data.get("period", "")),
            annual_granted=data.get("annual_granted", 0),
            annual_used=data.get("annual_used", 0),
            overtime_hours=data.get("overtime_hours", 0),
            holiday_work_days=data.get("holiday_work_days", 0),
            business_trips=data.get("business_trips", 0),
            note=str(data.get("note", "")),
        )


@dataclass
@dataclass
class LeaveRecord:
    """연차 사용 내역 한 건(연차·반차·병가·공가).

    ``id`` 는 저장소가 붙이는 고유 번호이고, ``days`` 는 유형·기간으로 자동
    계산되지만 직접 고칠 수도 있습니다. 승인된 연차·반차만 연차 사용일수에
    합산됩니다(``counts_against_annual``).
    """

    id: str = ""
    start_date: str = ""
    end_date: str = ""
    kind: str = "연차"
    days: float = 0.0
    reason: str = ""
    status: str = "신청"
    created_at: str = ""

    def __post_init__(self) -> None:
        self.id = str(self.id or "").strip()
        self.start_date = to_iso(self.start_date)
        self.end_date = to_iso(self.end_date) or self.start_date
        if self.kind not in LEAVE_KINDS:
            self.kind = "연차"
        if self.status not in LEAVE_STATUSES:
            self.status = "신청"
        self.days = round(_as_float(self.days, 0.0) or 0.0, 2)
        if self.days <= 0:
            self.days = compute_leave_days(self.kind, self.start_date, self.end_date)

    @property
    def period_year(self) -> str:
        return self.start_date[:4]

    @property
    def is_multiday(self) -> bool:
        return bool(self.end_date and self.end_date != self.start_date)

    @property
    def period_text(self) -> str:
        if not self.start_date:
            return ""
        if self.is_multiday:
            return f"{self.start_date} ~ {self.end_date}"
        return self.start_date

    @property
    def counts_against_annual(self) -> bool:
        """연차 발생일수에서 차감되는가 — 승인된 연차·반차만 해당."""
        return self.status == "승인" and self.kind in LEAVE_ANNUAL_KINDS

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "LeaveRecord":
        return cls(
            id=str(data.get("id", "")),
            start_date=data.get("start_date", data.get("date", "")),
            end_date=data.get("end_date", ""),
            kind=str(data.get("kind", "연차")),
            days=data.get("days", 0),
            reason=str(data.get("reason", "")),
            status=str(data.get("status", "신청")),
            created_at=str(data.get("created_at", "")),
        )


@dataclass
class TimelineNote:
    """날짜별 특이사항(칭찬·지도·경조사·컨디션)."""

    date: str
    category: str = "기타"
    title: str = ""
    detail: str = ""
    follow_up: str = ""

    def __post_init__(self) -> None:
        self.date = to_iso(self.date)
        if self.category not in NOTE_CATEGORIES:
            self.category = "기타"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TimelineNote":
        return cls(
            date=to_iso(data.get("date", "")),
            category=str(data.get("category", "기타")),
            title=str(data.get("title", "")),
            detail=str(data.get("detail", "")),
            follow_up=str(data.get("follow_up", "")),
        )


# --- 팀원 -------------------------------------------------------------------


@dataclass
class Employee:
    """팀원 한 명의 전체 관리 정보."""

    emp_id: str
    name: str
    part: str = ""
    position: str = ""  # 직급 (사원·주임·대리·과장 …)
    title: str = ""  # 직책 (파트장·팀장 … 없으면 공백)
    english_name: str = ""
    local_name: str = ""  # 현지명(중국어명 등)
    hire_date: str = ""
    birth_date: str = ""
    phone: str = ""
    email: str = ""
    emergency_contact: str = ""
    employment_type: str = "정규"  # 정규 | 계약 | 파견 | 인턴
    visa_status: str = ""  # 외국인 직원의 체류자격·만료일

    # 업무 성향·배려사항
    strengths: str = ""
    preferred_style: str = ""
    motivation: str = ""
    health_notes: str = ""
    other_notes: str = ""

    certificates: list[str] = field(default_factory=list)
    trainings_recent: list[str] = field(default_factory=list)
    trainings_planned: list[str] = field(default_factory=list)

    roles: list[RoleAssignment] = field(default_factory=list)
    skills: list[SkillItem] = field(default_factory=list)
    kpis: list[KPIItem] = field(default_factory=list)
    one_on_ones: list[OneOnOneLog] = field(default_factory=list)
    attendance: list[AttendanceRecord] = field(default_factory=list)
    leave_records: list[LeaveRecord] = field(default_factory=list)
    timeline: list[TimelineNote] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.emp_id = str(self.emp_id).strip()
        self.name = str(self.name).strip()
        self.hire_date = to_iso(self.hire_date)
        self.birth_date = to_iso(self.birth_date)
        self.certificates = _list_of_str(self.certificates)
        self.trainings_recent = _list_of_str(self.trainings_recent)
        self.trainings_planned = _list_of_str(self.trainings_planned)
        self.roles = [
            r if isinstance(r, RoleAssignment) else RoleAssignment.from_dict(r) for r in self.roles
        ]
        self.skills = [s if isinstance(s, SkillItem) else SkillItem.from_dict(s) for s in self.skills]
        self.kpis = [k if isinstance(k, KPIItem) else KPIItem.from_dict(k) for k in self.kpis]
        self.one_on_ones = [
            o if isinstance(o, OneOnOneLog) else OneOnOneLog.from_dict(o) for o in self.one_on_ones
        ]
        self.attendance = [
            a if isinstance(a, AttendanceRecord) else AttendanceRecord.from_dict(a)
            for a in self.attendance
        ]
        self.leave_records = [
            r if isinstance(r, LeaveRecord) else LeaveRecord.from_dict(r)
            for r in self.leave_records
        ]
        self.timeline = [
            t if isinstance(t, TimelineNote) else TimelineNote.from_dict(t) for t in self.timeline
        ]

    # --- 계산 속성 ---------------------------------------------------------

    @property
    def tenure_years(self) -> float | None:
        """근속 연수(소수 1자리)."""
        hired = to_date(self.hire_date)
        if not hired:
            return None
        days = (date.today() - hired).days
        return round(days / 365.25, 1)

    @property
    def age(self) -> int | None:
        born = to_date(self.birth_date)
        if not born:
            return None
        today = date.today()
        return today.year - born.year - ((today.month, today.day) < (born.month, born.day))

    @property
    def primary_roles(self) -> list[RoleAssignment]:
        return [r for r in self.roles if r.kind == "주담당"]

    @property
    def backup_roles(self) -> list[RoleAssignment]:
        return [r for r in self.roles if r.kind == "백업"]

    @property
    def latest_one_on_one(self) -> OneOnOneLog | None:
        dated = [o for o in self.one_on_ones if to_date(o.date)]
        if not dated:
            return None
        return max(dated, key=lambda o: to_date(o.date) or date.min)

    @property
    def days_since_one_on_one(self) -> int | None:
        latest = self.latest_one_on_one
        if not latest:
            return None
        started = to_date(latest.date)
        if not started:
            return None
        return (date.today() - started).days

    @property
    def open_actions(self) -> list[ActionItem]:
        actions: list[ActionItem] = []
        for log in self.one_on_ones:
            actions.extend(log.open_actions)
        return actions

    @property
    def kpi_score(self) -> float | None:
        """가중 평균 달성률(%). 가중치가 없으면 단순 평균."""
        rows = [k for k in self.kpis if k.achievement is not None]
        jika = [k for k in rows if k.weight > 0]
        if jika and sum(k.weight for k in jika) > 0:
            total_weight = sum(k.weight for k in jika)
            return round(sum((k.achievement or 0) * k.weight for k in jika) / total_weight, 1)
        if rows:
            return round(sum(k.achievement or 0 for k in rows) / len(rows), 1)
        return None

    @property
    def current_attendance(self) -> AttendanceRecord | None:
        if not self.attendance:
            return None
        return max(self.attendance, key=lambda a: a.period)

    # --- 연차 사용 내역 연동 -------------------------------------------------

    def leaves_in_period(self, period: str) -> list[LeaveRecord]:
        """해당 기간(연도)에 시작하는 연차 사용 내역."""
        year = str(period or "")[:4]
        rows = [r for r in self.leave_records if r.period_year == year]
        return sorted(rows, key=lambda r: (r.start_date, r.id), reverse=True)

    def approved_leave_days(self, period: str) -> float:
        """승인된 연차·반차 일수 합계(병가·공가 제외)."""
        return round(
            sum(r.days for r in self.leaves_in_period(period) if r.counts_against_annual), 1
        )

    def attendance_used_total(self, record: AttendanceRecord) -> float:
        """직접 입력한 사용일 + 승인된 연차 내역 = 연차 사용 합계."""
        return round(record.annual_used + self.approved_leave_days(record.period), 1)

    def attendance_remaining_total(self, record: AttendanceRecord) -> float:
        return round(record.annual_granted - self.attendance_used_total(record), 1)

    @property
    def current_annual_remaining(self) -> float | None:
        record = self.current_attendance
        if record is None:
            return None
        return self.attendance_remaining_total(record)

    @property
    def latest_note(self) -> TimelineNote | None:
        dated = [t for t in self.timeline if to_date(t.date)]
        if not dated:
            return None
        return max(dated, key=lambda t: to_date(t.date) or date.min)

    def skills_of(self, category: str) -> list[SkillItem]:
        return [s for s in self.skills if s.category == category]

    def priority_reasons(self, today: date | None = None) -> list[str]:
        """관리자가 먼저 확인해야 할 사유를 모읍니다(대시보드 '관리 우선순위')."""
        today = today or date.today()
        reasons: list[str] = []
        score = self.kpi_score
        if score is not None and score < 80:
            reasons.append(f"KPI 달성률 {score:.1f}% (80% 미만)")
        gap = self.days_since_one_on_one
        if gap is None:
            reasons.append("1on1 기록 없음")
        elif gap > 45:
            reasons.append(f"최근 1on1 {gap}일 경과")
        overdue = [a for a in self.open_actions if a.is_overdue(today)]
        if overdue:
            reasons.append(f"기한 지난 Action {len(overdue)}건")
        leave = self.current_attendance
        if leave:
            remaining = self.attendance_remaining_total(leave)
            if remaining <= 3 and today.month >= 11:
                reasons.append(f"연차 잔여 {remaining:g}일 (연말 소진 필요)")
        recent_health = [
            t
            for t in self.timeline
            if t.category == "컨디션" and (to_date(t.date) and (today - (to_date(t.date) or today)).days <= 30)
        ]
        if recent_health:
            reasons.append("최근 컨디션 이슈 기록")
        if self.visa_status and "만료" in self.visa_status:
            reasons.append("체류자격 만료 일정 확인")
        return reasons

    # --- 직렬화 -----------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        return {
            "emp_id": self.emp_id,
            "name": self.name,
            "part": self.part,
            "position": self.position,
            "title": self.title,
            "english_name": self.english_name,
            "local_name": self.local_name,
            "hire_date": self.hire_date,
            "birth_date": self.birth_date,
            "phone": self.phone,
            "email": self.email,
            "emergency_contact": self.emergency_contact,
            "employment_type": self.employment_type,
            "visa_status": self.visa_status,
            "strengths": self.strengths,
            "preferred_style": self.preferred_style,
            "motivation": self.motivation,
            "health_notes": self.health_notes,
            "other_notes": self.other_notes,
            "certificates": list(self.certificates),
            "trainings_recent": list(self.trainings_recent),
            "trainings_planned": list(self.trainings_planned),
            "roles": [r.to_dict() for r in self.roles],
            "skills": [s.to_dict() for s in self.skills],
            "kpis": [k.to_dict() for k in self.kpis],
            "one_on_ones": [o.to_dict() for o in self.one_on_ones],
            "attendance": [a.to_dict() for a in self.attendance],
            "leave_records": [r.to_dict() for r in self.leave_records],
            "timeline": [t.to_dict() for t in self.timeline],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Employee":
        return cls(
            emp_id=data.get("emp_id", ""),
            name=data.get("name", ""),
            part=data.get("part", ""),
            position=data.get("position", ""),
            title=data.get("title", ""),
            english_name=data.get("english_name", ""),
            local_name=data.get("local_name", ""),
            hire_date=data.get("hire_date", ""),
            birth_date=data.get("birth_date", ""),
            phone=data.get("phone", ""),
            email=data.get("email", ""),
            emergency_contact=data.get("emergency_contact", ""),
            employment_type=data.get("employment_type", "정규"),
            visa_status=data.get("visa_status", ""),
            strengths=data.get("strengths", ""),
            preferred_style=data.get("preferred_style", ""),
            motivation=data.get("motivation", ""),
            health_notes=data.get("health_notes", ""),
            other_notes=data.get("other_notes", ""),
            certificates=data.get("certificates", []),
            trainings_recent=data.get("trainings_recent", []),
            trainings_planned=data.get("trainings_planned", []),
            roles=data.get("roles", []),
            skills=data.get("skills", []),
            kpis=data.get("kpis", []),
            one_on_ones=data.get("one_on_ones", []),
            attendance=data.get("attendance", []),
            leave_records=data.get("leave_records", []),
            timeline=data.get("timeline", []),
        )

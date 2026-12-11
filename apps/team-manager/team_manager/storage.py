"""JSON 파일 기반 저장소.

직원 데이터를 하나의 JSON 파일(기본 ``data/employees.json``)에 저장합니다.
DB 설치 없이 파일 하나만 복사하면 백업이 되고, Git에는 올리지 않도록
``apps/team-manager/data/`` 를 .gitignore에 두었습니다(인사정보 보호).
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable, Sequence

from .models import (
    ActionItem,
    AttendanceRecord,
    Employee,
    KPIItem,
    LeaveRecord,
    MonthlyKPI,
    OneOnOneLog,
    RoleAssignment,
    SkillItem,
    TimelineNote,
    to_date,
)

FORMAT_VERSION = "team-manager/1"
DEFAULT_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "employees.json"


class EmployeeNotFound(KeyError):
    """해당 사번의 팀원이 없을 때."""


class DuplicateEmployee(ValueError):
    """이미 등록된 사번일 때."""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _new_leave_id(existing: Iterable[LeaveRecord]) -> str:
    """저장소 안에서 겹치지 않는 연차 내역 번호."""
    used = {r.id for r in existing if r.id}
    index = len(used) + 1
    while f"LV-{index:03d}" in used:
        index += 1
    return f"LV-{index:03d}"


class EmployeeStore:
    """팀원 데이터 CRUD·검색·요약을 담당합니다."""

    def __init__(self, path: str | Path | None = None) -> None:
        self.path = Path(path) if path else DEFAULT_DATA_PATH
        self._employees: dict[str, Employee] = {}
        self._updated_at: str = ""
        self._loaded = False

    # --- 파일 입출력 -------------------------------------------------------

    def exists(self) -> bool:
        return self.path.exists()

    def load(self) -> "EmployeeStore":
        self._employees = {}
        self._updated_at = ""
        if self.path.exists():
            raw = self.path.read_text(encoding="utf-8").strip()
            if raw:
                data = json.loads(raw)
                rows = data.get("employees", data if isinstance(data, list) else [])
                for row in rows:
                    employee = Employee.from_dict(row)
                    if employee.emp_id:
                        self._employees[employee.emp_id] = employee
                self._updated_at = data.get("updated_at", "") if isinstance(data, dict) else ""
        self._loaded = True
        return self

    def _ensure_loaded(self) -> None:
        if not self._loaded:
            self.load()

    def save(self) -> Path:
        self._ensure_loaded()
        self._updated_at = _now()
        payload = {
            "format": FORMAT_VERSION,
            "updated_at": self._updated_at,
            "count": len(self._employees),
            "employees": [e.to_dict() for e in self._sorted(self._employees.values())],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return self.path

    @property
    def updated_at(self) -> str:
        self._ensure_loaded()
        return self._updated_at

    # --- 조회 -------------------------------------------------------------

    @staticmethod
    def _sorted(employees: Iterable[Employee]) -> list[Employee]:
        return sorted(employees, key=lambda e: (e.part or "힣", e.name))

    def all(self) -> list[Employee]:
        self._ensure_loaded()
        return self._sorted(self._employees.values())

    def get(self, emp_id: str) -> Employee:
        self._ensure_loaded()
        key = str(emp_id).strip()
        if key not in self._employees:
            known = ", ".join(self._employees) or "없음"
            raise EmployeeNotFound(f"사번 '{key}' 팀원을 찾을 수 없습니다. (등록된 사번: {known})")
        return self._employees[key]

    def find(self, emp_id: str) -> Employee | None:
        self._ensure_loaded()
        return self._employees.get(str(emp_id).strip())

    def __len__(self) -> int:
        self._ensure_loaded()
        return len(self._employees)

    def __contains__(self, emp_id: object) -> bool:
        self._ensure_loaded()
        return str(emp_id).strip() in self._employees

    def list(
        self,
        part: str | None = None,
        query: str | None = None,
        sort: str = "part",
    ) -> list[Employee]:
        """파트 필터 + 이름/사번/담당업무 검색."""
        rows = self.all()
        if part:
            rows = [e for e in rows if e.part == part]
        if query:
            needle = query.strip().lower()

            def hit(emp: Employee) -> bool:
                haystack = " ".join(
                    [
                        emp.emp_id,
                        emp.name,
                        emp.english_name,
                        emp.local_name,
                        emp.part,
                        emp.position,
                        emp.title,
                        " ".join(r.area + " " + r.detail for r in emp.roles),
                        " ".join(s.name for s in emp.skills),
                    ]
                ).lower()
                return needle in haystack

            rows = [e for e in rows if hit(e)]
        if sort == "name":
            rows.sort(key=lambda e: e.name)
        elif sort == "kpi":
            rows.sort(key=lambda e: (e.kpi_score is None, -(e.kpi_score or 0)))
        elif sort == "hire":
            rows.sort(key=lambda e: (to_date(e.hire_date) or date.max))
        return rows

    def parts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for emp in self.all():
            key = emp.part or "미지정"
            counts[key] = counts.get(key, 0) + 1
        return dict(sorted(counts.items()))

    # --- 쓰기 -------------------------------------------------------------

    def add(self, employee: Employee) -> Employee:
        self._ensure_loaded()
        if not employee.emp_id:
            raise ValueError("사번(emp_id)은 필수입니다.")
        if employee.emp_id in self._employees:
            raise DuplicateEmployee(f"사번 '{employee.emp_id}' 은(는) 이미 등록되어 있습니다.")
        self._employees[employee.emp_id] = employee
        self.save()
        return employee

    def update(self, target_id: str, **changes: Any) -> Employee:
        """필드 단위 수정. 사번 변경도 지원(중복 검사)."""
        employee = self.get(target_id)
        new_id = str(changes.get("emp_id", employee.emp_id)).strip()
        if new_id != employee.emp_id and new_id in self._employees:
            raise DuplicateEmployee(f"사번 '{new_id}' 은(는) 이미 등록되어 있습니다.")
        payload = employee.to_dict()
        for key, value in changes.items():
            if key in payload:
                payload[key] = value
        updated = Employee.from_dict(payload)
        if new_id != employee.emp_id:
            self._employees.pop(employee.emp_id, None)
        self._employees[updated.emp_id] = updated
        self.save()
        return updated

    def remove(self, emp_id: str) -> Employee:
        employee = self.get(emp_id)
        del self._employees[emp_id]
        self.save()
        return employee

    def add_one_on_one(self, emp_id: str, log: OneOnOneLog) -> OneOnOneLog:
        employee = self.get(emp_id)
        if not log.date:
            raise ValueError("1on1 날짜가 필요합니다.")
        employee.one_on_ones.append(log)
        self.save()
        return log

    def add_note(self, emp_id: str, note: TimelineNote) -> TimelineNote:
        employee = self.get(emp_id)
        if not note.date:
            raise ValueError("특이사항 날짜가 필요합니다.")
        employee.timeline.append(note)
        self.save()
        return note

    def add_kpi(self, emp_id: str, kpi: KPIItem) -> KPIItem:
        employee = self.get(emp_id)
        employee.kpis.append(kpi)
        self.save()
        return kpi

    def update_kpi(self, emp_id: str, index: int, **changes: Any) -> KPIItem:
        """KPI 한 건을 고칩니다(측정 방식·목표·피드백 등)."""
        employee = self.get(emp_id)
        if not 0 <= index < len(employee.kpis):
            raise IndexError(f"KPI 번호 {index} 가 범위를 벗어났습니다.")
        payload = employee.kpis[index].to_dict()
        for key, value in changes.items():
            if key in payload:
                payload[key] = value
        updated = KPIItem.from_dict(payload)
        employee.kpis[index] = updated
        self.save()
        return updated

    def set_kpi_monthly(
        self,
        emp_id: str,
        index: int,
        monthly: Sequence[MonthlyKPI | dict[str, Any]],
        **changes: Any,
    ) -> KPIItem:
        """KPI 한 건의 1~12월 성과를 통째로 저장합니다(측정 방식도 함께)."""
        employee = self.get(emp_id)
        if not 0 <= index < len(employee.kpis):
            raise IndexError(f"KPI 번호 {index} 가 범위를 벗어났습니다.")
        payload = employee.kpis[index].to_dict()
        for key, value in changes.items():
            if key in payload:
                payload[key] = value
        payload["monthly"] = [
            row.to_dict() if isinstance(row, MonthlyKPI) else MonthlyKPI.from_dict(row).to_dict()
            for row in monthly
        ]
        updated = KPIItem.from_dict(payload)
        employee.kpis[index] = updated
        self.save()
        return updated

    def add_skill(self, emp_id: str, skill: SkillItem) -> SkillItem:
        """같은 이름·구분의 역량이 있으면 등급만 갱신합니다."""
        employee = self.get(emp_id)
        for existing in employee.skills:
            if existing.name == skill.name and existing.category == skill.category:
                existing.level = skill.level
                existing.note = skill.note or existing.note
                self.save()
                return existing
        employee.skills.append(skill)
        self.save()
        return skill

    def add_role(self, emp_id: str, role: RoleAssignment) -> RoleAssignment:
        employee = self.get(emp_id)
        employee.roles.append(role)
        self.save()
        return role

    def set_attendance(self, emp_id: str, record: AttendanceRecord) -> AttendanceRecord:
        employee = self.get(emp_id)
        for index, existing in enumerate(employee.attendance):
            if existing.period == record.period:
                employee.attendance[index] = record
                self.save()
                return record
        employee.attendance.append(record)
        self.save()
        return record

    # --- 연차 사용 내역 ---------------------------------------------------

    def add_leave(self, emp_id: str, record: LeaveRecord) -> LeaveRecord:
        """연차 사용 내역 한 건을 추가합니다. 번호·등록시각은 저장소가 붙입니다."""
        employee = self.get(emp_id)
        if not record.start_date:
            raise ValueError("연차 사용 시작일이 필요합니다.")
        if not record.end_date:
            record.end_date = record.start_date
        if not record.id:
            record.id = _new_leave_id(employee.leave_records)
        if not record.created_at:
            record.created_at = _now()
        employee.leave_records.append(record)
        self.save()
        return record

    def find_leave(self, emp_id: str, leave_id: str) -> LeaveRecord | None:
        employee = self.get(emp_id)
        key = str(leave_id).strip()
        return next((r for r in employee.leave_records if r.id == key), None)

    def set_leave_status(self, emp_id: str, leave_id: str, status: str) -> LeaveRecord:
        employee = self.get(emp_id)
        record = self.find_leave(emp_id, leave_id)
        if record is None:
            raise KeyError(f"연차 내역 '{leave_id}' 을(를) 찾을 수 없습니다.")
        updated = LeaveRecord.from_dict({**record.to_dict(), "status": status})
        index = employee.leave_records.index(record)
        employee.leave_records[index] = updated
        self.save()
        return updated

    def remove_leave(self, emp_id: str, leave_id: str) -> LeaveRecord:
        employee = self.get(emp_id)
        record = self.find_leave(emp_id, leave_id)
        if record is None:
            raise KeyError(f"연차 내역 '{leave_id}' 을(를) 찾을 수 없습니다.")
        employee.leave_records.remove(record)
        self.save()
        return record

    def seed(self, employees: Sequence[Employee], overwrite: bool = False) -> int:
        """예시/초기 데이터를 넣습니다. overwrite=False면 빈 저장소에만 넣습니다."""
        self._ensure_loaded()
        if self._employees and not overwrite:
            raise FileExistsError("이미 데이터가 있습니다. 덮어쓰려면 overwrite를 사용하세요.")
        self._employees = {e.emp_id: e for e in employees}
        self.save()
        return len(self._employees)

    # --- 요약(대시보드) ----------------------------------------------------

    def summary(self) -> dict[str, Any]:
        """팀 종합현황 대시보드에 쓰는 값들."""
        employees = self.all()
        scores = [e.kpi_score for e in employees if e.kpi_score is not None]
        open_actions: list[tuple[str, ActionItem]] = []
        for emp in employees:
            for action in emp.open_actions:
                open_actions.append((emp.name, action))
        today = date.today()
        recent = [
            e
            for e in employees
            if e.days_since_one_on_one is not None and e.days_since_one_on_one <= 30
        ]
        priority = [
            {"name": e.name, "emp_id": e.emp_id, "reasons": e.priority_reasons(today)}
            for e in employees
            if e.priority_reasons(today)
        ]
        overdue = sorted(
            [a for e in employees for a in e.open_actions if a.is_overdue(today)],
            key=lambda a: a.due,
        )
        return {
            "headcount": len(employees),
            "parts": self.parts(),
            "avg_kpi": round(sum(scores) / len(scores), 1) if scores else None,
            "recent_one_on_one": len(recent),
            "open_actions": len(open_actions),
            "overdue_actions": len(overdue),
            "priority": priority,
            "updated_at": self.updated_at,
        }

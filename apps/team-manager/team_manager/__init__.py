"""팀원 관리 프로그램 (team-manager).

팀장(관리자)이 팀원의 인적사항, 역할(R&R), 역량, KPI·성과, 1on1 면담,
근태·컨디션, 특이사항을 한 곳에서 관리하도록 돕는 로컬 파이썬 프로그램입니다.

주요 모듈
- models        : 데이터 모델(dataclass)
- storage       : JSON 파일 저장소(CRUD·검색·요약)
- sample_data   : 실무 예시 데이터(가상 인물)
- i18n          : 한국어 ↔ 중국어(간체) 화면 문구
- exporter_excel: 엑셀 관리 문서 생성(6개 시트)
- exporter_html : 직원별 관리 카드 HTML 생성
- cli           : 커맨드라인 인터페이스
"""

from .models import (
    ActionItem,
    AttendanceRecord,
    Employee,
    KPIItem,
    LeaveRecord,
    OneOnOneLog,
    RoleAssignment,
    SkillItem,
    TimelineNote,
)
from .storage import EmployeeStore, DEFAULT_DATA_PATH

__all__ = [
    "ActionItem",
    "AttendanceRecord",
    "Employee",
    "EmployeeStore",
    "KPIItem",
    "LeaveRecord",
    "OneOnOneLog",
    "RoleAssignment",
    "SkillItem",
    "TimelineNote",
    "DEFAULT_DATA_PATH",
]

__version__ = "1.0.0"

"""실무 예시 데이터 (가상 인물).

프로그램을 처음 열었을 때 화면과 엑셀 양식을 바로 확인할 수 있도록,
생산지원팀(생산관리파트·기술파트) 3명분의 예시를 담았습니다.

> 이름·연락처·이메일·사번은 모두 **가상**입니다. 실제 팀원 정보는
> ``python app.py`` → [3] 팀원 추가 또는 ``cli.py add`` 로 입력하세요.
> 실제 데이터는 ``data/employees.json`` 에만 저장되며 Git에는 올라가지 않습니다.
"""

from __future__ import annotations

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
)


def _months(
    values: list[float | None],
    target: float | None = None,
    mode: str = "수량산출",
    notes: dict[int, str] | None = None,
) -> list[MonthlyKPI]:
    """1~12월 값 목록을 월별 성과로 만듭니다(예시 데이터용).

    ``mode='진척률'`` 이면 값을 누적 진척률(%)로, 나머지는 월 실적으로 넣고
    목표는 ``target`` 고정값을 씁니다. None 인 달은 비웁니다.
    """
    rows: list[MonthlyKPI] = []
    for month, value in enumerate(values, start=1):
        if value is None:
            continue
        note = (notes or {}).get(month, "")
        if mode == "진척률":
            rows.append(MonthlyKPI(month=month, rate=value, note=note))
        else:
            rows.append(MonthlyKPI(month=month, target=target, actual=value, note=note))
    return rows


def build_sample_employees() -> list[Employee]:
    """예시 팀원 3명을 만듭니다."""

    jang = Employee(
        emp_id="PS-1904",
        name="김도현",
        part="생산관리파트",
        position="대리",
        title="",
        english_name="KIM DO-HYUN",
        local_name="",
        hire_date="2019-03-04",
        birth_date="1991-07-18",
        phone="010-0000-0001",
        email="dohyun.kim@example.com",
        emergency_contact="배우자 010-0000-0002",
        employment_type="정규",
        visa_status="해당 없음(내국인)",
        strengths="공정 흐름을 수치로 읽는 감각이 좋고, 이상 발생 시 원인 후보를 빠르게 좁힌다. "
        "현장 작업자와의 신뢰가 두터워 지시 없이도 라인 상황이 공유된다.",
        preferred_style="아침에 그날 계획을 문서로 받는 것을 선호. 구두 지시보다 표·일보 형태의 근거를 원한다.",
        motivation="개선 과제를 직접 끝까지 끌고 갈 때 가장 몰입한다. 성과를 팀 전체에 공유해 주면 재현율이 높다.",
        health_notes="장시간 서서 근무 후 허리 통증 호소(2026-12-02). 중량물 운반은 2인 1조로 조정.",
        other_notes="2026 하반기 인사평가 1차(12-11) 대상. 개인별 업적서 12-08 제출 완료.",
        certificates=["산업안전기사(2021)", "품질경영기사(2023)"],
        trainings_recent=["WIP·재공관리 실무(2026-09)", "S3ERP 생산모듈 고급(2026-06)"],
        trainings_planned=["통계적 공정관리(SPC) 기초(2027 상반기)", "리더십 기본 과정(2027)"],
        roles=[
            RoleAssignment(
                area="공정·WIP 관리",
                kind="주담당",
                detail="일일 재공 현황 집계, 병목 공정 우선순위 조정, 생산일보 작성",
            ),
            RoleAssignment(
                area="설비 가동 관리",
                kind="주담당",
                detail="설비 가동률 모니터링, 비가동 사유 기록, 기술파트와 정지 복구 협업",
            ),
            RoleAssignment(
                area="생산 계획 취합",
                kind="백업",
                detail="월간 생산계획 초안 취합(담당 부재 시)",
                backup_for="생산관리파트 파트장",
            ),
        ],
        skills=[
            SkillItem("공정관리", "직무", 5, "라인 전체 흐름 판단 가능"),
            SkillItem("WIP·재공관리", "직무", 5, "병목 판단 기준을 직접 정립"),
            SkillItem("설비 가동·트러블슈팅", "직무", 4),
            SkillItem("S3ERP 생산모듈", "직무", 4),
            SkillItem("엑셀 데이터 분석", "직무", 3, "피벗·함수 활용"),
            SkillItem("중국어", "언어", 3, "현지 작업자와 업무 대화 가능"),
            SkillItem("영어", "언어", 2, "문서 독해 위주"),
        ],
        kpis=[
            KPIItem(
                name="재공(WIP) 적정 보유율",
                weight=35,
                target="95% 이상",
                actual="96.4%",
                target_value=95,
                actual_value=96.4,
                period="2026 하반기",
                grade="A",
                feedback="3분기 WIP 급증 구간에서 우선순위 조정으로 기준선을 지켜 냄.",
                calc_mode="월별달성률",
                monthly=_months(
                    [93.5, 94.2, 95.8, 96.5, 94.0, 95.2, 96.8, 95.6, 96.2, 94.8, 96.0, 97.2],
                    target=95,
                ),
            ),
            KPIItem(
                name="설비 가동률",
                weight=35,
                target="92%",
                actual="89.6%",
                target_value=92,
                actual_value=89.6,
                period="2026 하반기",
                grade="B",
                feedback="10월 노후 설비 정지가 발목. 기술파트와 예방점검 주기 단축 합의.",
                calc_mode="월별달성률",
                monthly=_months(
                    [92.5, 91.0, 93.4, 93.8, 92.6, 91.8, 91.2, 90.0, 88.4, 87.2, 90.2, 92.0],
                    target=92,
                    notes={10: "노후 설비 연속 정지"},
                ),
            ),
            KPIItem(
                name="생산일보 정시 제출률",
                weight=15,
                target="100%",
                actual="100%",
                target_value=100,
                actual_value=100,
                period="2026 하반기",
                grade="S",
                calc_mode="월별달성률",
                monthly=_months(
                    [100, 100, 100, 100, 100, 100, 100, 96.8, 100, 100, 100, 100],
                    target=100,
                    notes={8: "설비 대응으로 1회 지연"},
                ),
            ),
            KPIItem(
                name="개선 제안 채택 진척률",
                weight=15,
                target="3건 · 누적 진척 100%",
                actual="3건 (100%)",
                unit="%",
                period="2026 하반기",
                grade="S",
                feedback="WIP 표시판 개선, 자재 대기 구역 분리 등 3건 채택.",
                calc_mode="진척률",
                lower_is_better=False,
                monthly=_months(
                    [8, 17, 25, 42, 50, 58, 67, 75, 83, 92, 100, 100],
                    mode="진척률",
                    notes={12: "3건 채택 완료"},
                ),
            ),
        ],
        one_on_ones=[
            OneOnOneLog(
                date="2026-12-08",
                kind="평가 피드백",
                topic="2026 하반기 인사평가 1차 사전 피드백",
                concerns="설비 가동률이 목표에 못 미친 점을 스스로 아쉬워함. 노후 설비 때문에 평가가 깎이는 구조를 걱정.",
                advice="가동률 하락의 원인을 정지시간 로그로 분리해 근거를 남기라고 안내. 평가에는 개선 노력도 함께 기술.",
                action_items=[
                    ActionItem("설비 정지시간 로그 12월분 정리해 공유", "2026-12-15", "진행"),
                    ActionItem("2027 상반기 SPC 교육 신청", "2026-12-20", "진행"),
                ],
                manager="신동만",
            ),
            OneOnOneLog(
                date="2026-11-13",
                kind="정기 1on1",
                topic="4분기 생산 목표와 개인 부담 점검",
                concerns="연말 물량과 인사평가 준비가 겹쳐 야근이 늘어남. 업무 우선순위를 정해 달라고 요청.",
                advice="12월 1~2주는 평가 자료를 오전, 현장 관리를 오후로 나누도록 조정. 특근은 주 1회로 제한.",
                action_items=[
                    ActionItem("12월 특근 계획 주 1회로 조정", "2026-11-20", "완료"),
                ],
                manager="신동만",
            ),
            OneOnOneLog(
                date="2026-10-14",
                kind="업무 고충",
                topic="WIP 급증 구간의 병목 대응",
                concerns="전공정 투입이 몰릴 때 중간 공정이 비는 문제를 혼자 해결하기 어렵다고 함.",
                advice="잔여시간(WIP × Tact Time) 기준으로 투입 순서를 정하는 방식을 함께 정리. 필요 시 기술파트 지원 요청 창구 단일화.",
                action_items=[
                    ActionItem("병목 대응 기준표 작업 표준에 반영", "2026-11-10", "완료"),
                ],
                manager="신동만",
            ),
        ],
        attendance=[
            AttendanceRecord(
                period="2026",
                annual_granted=15,
                annual_used=11.5,
                overtime_hours=42.5,
                holiday_work_days=3,
                business_trips=1,
                note="연말 연차 소진 계획 필요 (연차 내역 포함 잔여 1일)",
            )
        ],
        leave_records=[
            LeaveRecord(
                id="LV-001", start_date="2026-10-05", end_date="2026-10-06", kind="연차",
                reason="가족 행사", status="승인", created_at="2026-09-28T09:10:00",
            ),
            LeaveRecord(
                id="LV-002", start_date="2026-11-20", kind="오후반차",
                reason="병원 진료", status="승인", created_at="2026-11-18T14:30:00",
            ),
            LeaveRecord(
                id="LV-003", start_date="2026-12-24", kind="연차",
                reason="연말 휴가", status="신청", created_at="2026-12-09T10:02:00",
            ),
        ],
        timeline=[
            TimelineNote(
                date="2026-12-02",
                category="컨디션",
                title="허리 통증 호소",
                detail="장시간 입식 근무 이후 허리 불편. 병원 방문은 아직 하지 않음.",
                follow_up="중량물 운반 2인 1조, 12월 중 건강검진 일정 안내",
            ),
            TimelineNote(
                date="2026-11-20",
                category="칭찬",
                title="WIP 병목 개선 성과",
                detail="투입 순서 조정으로 11월 셋째 주 병목 대기시간 18% 감소.",
                follow_up="월간보고서 개선 사례로 공유",
            ),
            TimelineNote(
                date="2026-10-14",
                category="지도",
                title="보고 형식 보완 지도",
                detail="생산일보에 비가동 사유가 빠져 원인 파악이 어려웠던 건.",
                follow_up="사유 코드 표준 적용 확인(11월부터 정착)",
            ),
            TimelineNote(
                date="2026-09-22",
                category="경조사",
                title="처남 결혼",
                detail="9월 27일 예식 참석, 경조 휴가 1일 사용.",
                follow_up="",
            ),
        ],
    )

    ma = Employee(
        emp_id="PS-2106",
        name="왕샤오린",
        part="생산관리파트",
        position="주임",
        title="",
        english_name="WANG XIAO-LIN",
        local_name="王晓琳",
        hire_date="2021-06-14",
        birth_date="1995-02-09",
        phone="010-0000-0011",
        email="xiaolin.wang@example.com",
        emergency_contact="모 010-0000-0012",
        employment_type="정규",
        visa_status="E-7(특정활동) · 연장 심사 2027-03 예정",
        strengths="한국어·중국어 문서를 모두 정확하게 다루고, 회의 자료의 논리 구조를 잘 잡는다. "
        "마감이 임박해도 품질을 크게 떨어뜨리지 않는다.",
        preferred_style="요청 사항을 글로 정리해 주면 정확도가 높다. 통역은 사전 자료 공유가 필수.",
        motivation="자기 업무가 회의·의사결정에 직접 쓰이는 것을 확인할 때 동기가 높다. 피드백은 구체적 문장으로.",
        health_notes="특이사항 없음. 장시간 통역 후 목 피로 호소(12월 글로벌 회의 기간).",
        other_notes="체류자격 연장 심사(2027-03) 대비 서류 목록 1월까지 확인 필요.",
        certificates=["한국어능력시험(TOPIK) 6급", "HSK 6급", "컴퓨터활용능력 2급"],
        trainings_recent=["보고서 논리 구조화(2026-08)", "글로벌 커뮤니케이션(2026-05)"],
        trainings_planned=["비즈니스 통역 심화(2027 상반기)", "S3ERP 보고서 모듈(2026-12)"],
        roles=[
            RoleAssignment(
                area="월간보고서 작성",
                kind="주담당",
                detail="파트별 실적 취합, 원인 분석, 경영진 보고용 초안 작성(매월 초)",
            ),
            RoleAssignment(
                area="글로벌 회의 자료·통역",
                kind="주담당",
                detail="월 2회 글로벌 회의 자료 번역·통역, 회의록 정리",
            ),
            RoleAssignment(
                area="문서·번역 지원",
                kind="주담당",
                detail="중국 법인·협력사 문서 번역, 표준 양식 관리",
            ),
            RoleAssignment(
                area="생산일보 취합",
                kind="백업",
                detail="김도현 부재 시 일일 생산일보 취합·배포",
                backup_for="김도현",
            ),
        ],
        skills=[
            SkillItem("보고서 작성", "직무", 4, "월간보고서 단독 완성"),
            SkillItem("프레젠테이션 자료", "직무", 4),
            SkillItem("S3ERP 보고서 모듈", "직무", 3, "12월 교육 후 4단계 목표"),
            SkillItem("엑셀 데이터 정리", "직무", 3),
            SkillItem("중국어", "언어", 5, "원어민"),
            SkillItem("한국어", "언어", 5, "업무 문서 작성 가능"),
            SkillItem("영어", "언어", 3, "회의 자료 독해·간단한 회화"),
        ],
        kpis=[
            KPIItem(
                name="월간보고서 정시 제출률",
                weight=40,
                target="100%",
                actual="100%",
                target_value=100,
                actual_value=100,
                period="2026 하반기",
                grade="S",
                calc_mode="월별달성률",
                monthly=_months(
                    [100, 100, 100, 100, 100, 100, 100, 100, 50, 100, 100, 100],
                    target=100,
                    notes={9: "글로벌 회의 2차 준비로 1회 지연"},
                ),
            ),
            KPIItem(
                name="글로벌 회의 자료 만족도",
                weight=30,
                target="4.2점",
                actual="4.5점",
                target_value=4.2,
                actual_value=4.5,
                unit="점",
                period="2026 하반기",
                grade="A",
                feedback="해외 법인 요청으로 영문 요약본을 추가해 만족도 상승.",
                calc_mode="월별달성률",
                monthly=_months(
                    [4.1, 4.3, 4.0, 4.2, 4.4, 4.3, 4.4, 4.5, 4.3, 4.6, 4.6, 4.7],
                    target=4.2,
                ),
            ),
            KPIItem(
                name="통역·번역 지원 건수",
                weight=30,
                target="월 2건",
                actual="9건 (7~12월)",
                target_value=2,
                actual_value=9,
                unit="건",
                period="2026 하반기",
                grade="C",
                feedback="4분기 요청이 줄었으나, 대기 시간 단축으로 기여도는 유지.",
                calc_mode="수량산출",
                monthly=_months(
                    [2, 2, 3, 2, 2, 2, 2, 1, 2, 1, 1, 2],
                    target=2,
                ),
            ),
        ],
        one_on_ones=[
            OneOnOneLog(
                date="2026-12-09",
                kind="정기 1on1",
                topic="12월 글로벌 회의 2차 준비와 연말 일정",
                concerns="글로벌 회의 2차 날짜가 아직 확정되지 않아 자료 준비 시점을 잡기 어렵다고 함.",
                advice="날짜 확정 전까지 공통 본문(실적·이슈)을 먼저 만들고, 확정 후 지역별 요약만 붙이도록 진행.",
                action_items=[
                    ActionItem("글로벌 회의 2차 공통 본문 초안 작성", "2026-12-16", "진행"),
                    ActionItem("2027년 체류자격 연장 서류 목록 확인", "2027-01-15", "진행"),
                ],
                manager="신동만",
            ),
            OneOnOneLog(
                date="2026-11-06",
                kind="커리어 상담",
                topic="역량 개발 방향(통역·보고서 전문성)",
                concerns="통역과 보고서 중 어느 쪽을 깊게 가져갈지 고민. 장기적으로 사내 기획·관리 쪽을 희망.",
                advice="올해는 보고서 구조화 역량을 인증(사내 발표 1회)하고, 내년 상반기 비즈니스 통역 심화 교육을 지원.",
                action_items=[
                    ActionItem("2027 상반기 통역 심화 교육 신청", "2026-12-19", "완료"),
                    ActionItem("월간보고서 개선안 1건 사내 발표", "2027-01-31", "진행"),
                ],
                manager="신동만",
            ),
        ],
        attendance=[
            AttendanceRecord(
                period="2026",
                annual_granted=15,
                annual_used=7,
                overtime_hours=18,
                holiday_work_days=1,
                business_trips=2,
                note="잔여 연차 6일 — 12월~1월 분산 사용 권장",
            )
        ],
        leave_records=[
            LeaveRecord(
                id="LV-001", start_date="2026-11-26", end_date="2026-11-27", kind="연차",
                reason="귀국 일정", status="승인", created_at="2026-11-19T16:20:00",
            ),
            LeaveRecord(
                id="LV-002", start_date="2026-12-03", kind="병가",
                reason="독감", status="승인", created_at="2026-12-02T08:40:00",
            ),
            LeaveRecord(
                id="LV-003", start_date="2026-12-29", kind="연차",
                reason="연말 휴가", status="신청", created_at="2026-12-10T11:15:00",
            ),
        ],
        timeline=[
            TimelineNote(
                date="2026-12-01",
                category="칭찬",
                title="글로벌 회의 통역 호평",
                detail="12월 1차 글로벌 회의에서 현장 통역을 무리 없이 수행, 해외 법인 요청사항 정리까지 담당.",
                follow_up="12월 2차 회의도 동일 방식으로 진행",
            ),
            TimelineNote(
                date="2026-11-18",
                category="기타",
                title="체류자격 연장 일정 확인",
                detail="E-7 체류자격 연장 심사가 2027-03 예정. 필요 서류는 회사 지원.",
                follow_up="1월 중 서류 목록 정리 후 인사팀 공유",
            ),
            TimelineNote(
                date="2026-10-27",
                category="경조사",
                title="가족 행사로 주말 귀향",
                detail="중국 가족 방문, 10월 31일~11월 2일 휴가 사용.",
                follow_up="",
            ),
        ],
    )

    park = Employee(
        emp_id="PS-2201",
        name="박세준",
        part="기술파트",
        position="주임",
        title="",
        english_name="PARK SE-JUN",
        local_name="",
        hire_date="2022-01-10",
        birth_date="1996-11-23",
        phone="010-0000-0021",
        email="sejun.park@example.com",
        emergency_contact="부 010-0000-0022",
        employment_type="정규",
        visa_status="해당 없음(내국인)",
        strengths="설비 구조를 도면 수준으로 이해하고, 고장 원인을 끝까지 추적한다. 야간 비상 대응이 빠르다.",
        preferred_style="작업 전 안전·절차 브리핑을 짧게 받는 것을 선호. 점검 체크리스트를 직접 만들어 쓰는 편.",
        motivation="설비 개선으로 정지시간이 줄어드는 숫자를 볼 때 성취가 크다. 자격 취득 지원에 반응이 좋다.",
        health_notes="야간 비상 대응 후 피로 누적. 12월 야간 호출 2회.",
        other_notes="자동화 설비 셋업 역량 3→4단계 상향이 2027년 목표.",
        certificates=["설비보전기사(2022)", "전기기능사(2020)"],
        trainings_recent=["자동화 설비 PLC 기초(2026-07)", "위험성 평가 실무(2026-04)"],
        trainings_planned=["PLC 응용·제어 심화(2027 상반기)", "설비 예방보전(TPM) 과정(2027)"],
        roles=[
            RoleAssignment(
                area="설비 유지보수·예방점검",
                kind="주담당",
                detail="주간·월간 점검 계획 수립 및 실행, 점검일지 관리, 부품 재고 요청",
            ),
            RoleAssignment(
                area="자동화 설비 셋업",
                kind="주담당",
                detail="중간 공정 자동화 설비 셋업·파라미터 변경, 셋업 이력 기록",
            ),
            RoleAssignment(
                area="S3ERP 설비 이력 정비",
                kind="주담당",
                detail="설비 마스터·고장 이력 데이터 정비, 정지시간 집계",
            ),
            RoleAssignment(
                area="공정 트러블슈팅",
                kind="백업",
                detail="김도현 부재 시 공정 이상 1차 대응",
                backup_for="김도현",
            ),
        ],
        skills=[
            SkillItem("설비 유지보수", "직무", 4),
            SkillItem("자동화 설비 셋업", "직무", 3, "2027년 4단계 목표"),
            SkillItem("전기·제어", "직무", 3),
            SkillItem("S3ERP 설비모듈", "직무", 4),
            SkillItem("데이터 분석", "직무", 2, "정지시간 집계 수준"),
            SkillItem("중국어", "언어", 2, "현장 단어 위주"),
            SkillItem("영어", "언어", 2, "매뉴얼 독해"),
        ],
        kpis=[
            KPIItem(
                name="설비 고장 정지시간",
                weight=45,
                target="월 12시간 이하",
                actual="월 15.1시간",
                target_value=12,
                actual_value=15.1,
                unit="시간",
                period="2026 하반기",
                grade="C",
                feedback="9~10월 노후 설비 연속 정지. 예방점검 주기 단축(2주→1주)으로 11월 이후 감소.",
                calc_mode="수량산출",
                lower_is_better=True,
                monthly=_months(
                    [10.5, 11.2, 12.4, 13.8, 11.6, 10.9, 14.2, 16.8, 18.4, 16.2, 13.2, 12.0],
                    target=12,
                    notes={10: "노후 설비 제어반 고장"},
                ),
            ),
            KPIItem(
                name="예방점검 계획 준수율",
                weight=30,
                target="95%",
                actual="93.3%",
                target_value=95,
                actual_value=93.3,
                period="2026 하반기",
                grade="B",
                feedback="긴급 대응이 겹친 2개월 미준수. 점검 일정에 예비일 확보 필요.",
                calc_mode="월별달성률",
                monthly=_months(
                    [95, 100, 95, 90, 95, 100, 100, 95, 90, 85, 95, 95],
                    target=95,
                    notes={10: "긴급 대응으로 2건 순연"},
                ),
            ),
            KPIItem(
                name="설비 개선 과제 진척률",
                weight=25,
                target="3건 · 연말 100%",
                actual="92%",
                unit="%",
                period="2026 하반기",
                grade="C",
                feedback="자동화 설비 셋업 표준화 1건은 12월 완료 예정.",
                calc_mode="진척률",
                monthly=_months(
                    [0, 8, 17, 25, 33, 42, 50, 58, 67, 75, 83, 92],
                    mode="진척률",
                ),
            ),
        ],
        one_on_ones=[
            OneOnOneLog(
                date="2026-12-01",
                kind="정기 1on1",
                topic="연말 설비 점검과 야간 호출 부담",
                concerns="야간 비상 호출이 반복되면서 피로가 쌓였고, 점검일지 작성 시간이 부족하다고 함.",
                advice="12월 비상 대응은 교대 근무자 1차 조치 후 호출하는 2단계 체계로 변경. 점검일지는 모바일 간단 양식 병행.",
                action_items=[
                    ActionItem("야간 비상 대응 2단계 절차 문서화", "2026-12-12", "진행"),
                    ActionItem("모바일 점검일지 양식 시범 적용", "2026-12-19", "진행"),
                ],
                manager="신동만",
            ),
            OneOnOneLog(
                date="2026-10-22",
                kind="업무 고충",
                topic="노후 설비 부품 조달 지연",
                concerns="정지가 반복되는데 부품 승인·조달이 늦어 임시 조치로 버티는 상황이 반복된다고 함.",
                advice="고장 빈도 상위 3개 설비의 예비품 목록을 만들어 연간 구매 계획에 반영. 긴급 건은 품의 단계 축소.",
                action_items=[
                    ActionItem("예비품 우선 확보 목록 제출", "2026-11-15", "완료"),
                ],
                manager="신동만",
            ),
        ],
        attendance=[
            AttendanceRecord(
                period="2026",
                annual_granted=15,
                annual_used=14,
                overtime_hours=31,
                holiday_work_days=2,
                business_trips=0,
                note="잔여 연차 0.5일 — 연말 소진 필요",
            )
        ],
        leave_records=[
            LeaveRecord(
                id="LV-001", start_date="2026-12-04", kind="오전반차",
                reason="관공서 방문", status="승인", created_at="2026-12-02T13:05:00",
            ),
            LeaveRecord(
                id="LV-002", start_date="2026-12-30", kind="연차",
                reason="연말 휴가", status="신청", created_at="2026-12-10T17:40:00",
            ),
        ],
        timeline=[
            TimelineNote(
                date="2026-11-26",
                category="칭찬",
                title="긴급 정지 복구 4시간 내 완료",
                detail="주요 자동화 설비 제어반 고장을 야간에 복구해 다음 날 생산 차질을 막음.",
                follow_up="복구 사례를 설비 이력에 표준 절차로 등록",
            ),
            TimelineNote(
                date="2026-11-05",
                category="지도",
                title="점검일지 누락 지도",
                detail="10월 예방점검 2건의 점검일지가 누락되어 이력 추적이 어려웠음.",
                follow_up="점검 후 당일 입력 원칙 재확인, 11월부터 준수",
            ),
            TimelineNote(
                date="2026-10-30",
                category="컨디션",
                title="야간 호출 누적 피로",
                detail="10월 야간 비상 호출 3회. 다음 날 오전 근무 조정 필요했음.",
                follow_up="11월부터 비상 대응 후 익일 오전 업무 경감 적용",
            ),
        ],
    )

    return [jang, ma, park]

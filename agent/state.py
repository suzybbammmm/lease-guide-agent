# [State] A담당. B,C는 읽기만. 변경필요시 A에게 먼저 말할것
# v2: 9단계 State → 4단계 Phase 구조로 전면 변경 (CLAUDE.md 참조)

from typing import TypedDict, List, Optional


class ContractState(TypedDict):
    """계약 분석 Agent의 상태 스키마 (4-Phase 구조)"""

    # 단계 관리 (4단계 Phase + 계약취소)
    stage: str  # 현재 Phase (등기부등본분석중/계약서검토중/체크리스트진행중/리포트추출중/계약취소)
    ui_step: str  # UI 진행 단계 (PHASE_1_REGISTRY/PHASE_2_CONTRACT/PHASE_3_CHECKLIST/PHASE_4_REPORT)

    # OCR 결과
    raw_text: str  # PDF에서 추출한 원본 텍스트
    low_confidence_fields: List[dict]  # OCR 신뢰도 낮은 필드 목록 [{"field": "name", "value": "...", "confidence": 0.6}]
    registry_text: str  # 등기부등본 텍스트 (OCR 추출)
    contract_text: str  # 계약서 텍스트 (OCR 추출)

    # 위험도 분석
    risk_level: str  # 위험도 수준 (높음/중간/낮음)
    risk_ratio: float  # 위험 비율 (근저당·선순위 비율)
    risk_items: List[str]  # 위험 항목 리스트 ["전세가율 90%", "선순위 300만원"]
    clause_risks: List[dict]  # 특약 위험도 상세 [{"clause": "...", "risk": "...", "reason": "..."}]

    # 필수 필드 검증
    missing_fields: List[str]  # 누락된 필수 필드 ["확정일자", "중개사무소"]

    # 계약 정보
    owner_name: str  # 집주인 이름
    landlord_name: str  # 임대인 이름 (owner_name과 다를 경우)
    tenant_name: str  # 임차인(세입자) 이름
    contract_date: str  # 계약 체결일 (YYYY-MM-DD)
    balance_date: str  # 잔금 지급일 (YYYY-MM-DD)
    move_in_date: str  # 입주일 (YYYY-MM-DD)
    brokerage_fee: str  # 중개보수 (숫자만, 예: "920000")
    contract_summary: str  # 계약서 요약문

    # v3: 구조화된 데이터 (4개 딕셔너리)
    registry_data: Optional[dict]  # {address, max_claim_amount, seizure_detected, owner_name}
    building_data: Optional[dict]  # {is_violation_building, usage_type} (조회 실패 시 None)
    market_data: Optional[dict]  # {market_price, transaction_date} (조회 실패 시 None, 한 번만 조회하고 재사용)
    contract_data: Optional[dict]  # {deposit_amount, contract_period, landlord_name, landlord_rrn_prefix}

    # 선순위 금액 (사용자 입력, 선택 사항)
    senior_claim_amount: float  # 선순위 금액 (만원 단위)

    # 교차검증용 추출 필드 (등기부등본)
    owner_rrn_prefix: str  # 등기부 소유자 주민번호 앞 6자리
    registry_address: str  # 등기부 부동산 주소

    # 교차검증용 추출 필드 (계약서)
    landlord_rrn_prefix: str  # 계약서 임대인 주민번호 앞 6자리
    contract_address: str  # 계약서 부동산 주소

    # 크로스체크 결과
    cross_check_result: str  # 등기부등본 vs 계약서 대조 결과
    cross_check_items: Optional[dict]  # 교차검증 항목별 상세 결과 {"owner": {...}, "rrn": {...}, "address": {...}}

    # 사용자 지원
    questions: List[str]  # 생성된 질문 리스트 (F-6)
    guide: str  # 가이드 메시지 (F-1, F-10)
    deadlines: dict  # 기한 정보 {"전입신고": "2024-01-15", "확정일자": "2024-01-15", ...}

    # 파일 업로드 상태
    registry_uploaded: bool  # 등기부등본 업로드 여부
    contract_uploaded: bool  # 계약서 업로드 여부

    # 세션 관리
    session_cancelled: bool  # 계약 취소 여부 (F-9)


# 허용된 stage 값 (4-Phase 구조, CLAUDE.md 기준)
VALID_STAGES = [
    "등기부등본분석중",      # Phase 1: 등기부등본 업로드 및 위험도 분석
    "계약서검토중",          # Phase 2: 계약서 업로드 및 특약·필수항목 검토
    "체크리스트진행중",      # Phase 3: 계약 진행 체크리스트 확인
    "리포트추출중",          # Phase 4: 최종 계약 리포트 생성 및 추출
    "계약취소"               # 전역 액션: 언제든 호출 가능, Phase 1로 리셋
]

# 허용된 ui_step 값 (4-Phase UI 진행 단계)
VALID_UI_STEPS = [
    "PHASE_1_REGISTRY",      # Phase 1: 등기부등본 분석
    "PHASE_2_CONTRACT",      # Phase 2: 계약서 검토·분석
    "PHASE_3_CHECKLIST",     # Phase 3: 계약 진행 체크리스트
    "PHASE_4_REPORT"         # Phase 4: 계약 리포트 추출
]

# 허용된 risk_level 값
VALID_RISK_LEVELS = ["위험", "주의", "안전", "높음", "중간", "낮음"]  # 양쪽 표현 모두 허용


def reset_state() -> ContractState:
    """
    세션을 초기 상태로 되돌립니다 (계약취소 또는 신규 세션 시작 시).

    Returns:
        초기화된 ContractState (Phase 1 상태)
    """
    return ContractState(
        stage="등기부등본분석중",         # Phase 1부터 시작
        ui_step="PHASE_1_REGISTRY",      # Phase 1 UI
        raw_text="",
        low_confidence_fields=[],
        registry_text="",
        contract_text="",
        risk_level="",
        risk_ratio=0.0,
        risk_items=[],
        clause_risks=[],
        missing_fields=[],
        owner_name="",
        landlord_name="",
        tenant_name="",
        contract_date="",
        balance_date="",
        move_in_date="",
        brokerage_fee="",
        contract_summary="",
        registry_data=None,
        building_data=None,
        market_data=None,
        contract_data=None,
        senior_claim_amount=0.0,
        owner_rrn_prefix="",
        registry_address="",
        landlord_rrn_prefix="",
        contract_address="",
        cross_check_result="",
        cross_check_items=None,
        questions=[],
        guide="",
        deadlines={},
        registry_uploaded=False,
        contract_uploaded=False,
        session_cancelled=False
    )


def update_stage(state: ContractState, new_stage: str) -> ContractState:
    """
    계약 Phase를 전환합니다 (4-Phase 구조).

    Args:
        state: 현재 상태
        new_stage: 전환할 Phase (VALID_STAGES 중 하나)

    Returns:
        stage가 업데이트된 상태

    Raises:
        ValueError: 유효하지 않은 stage 값
    """
    if new_stage not in VALID_STAGES:
        raise ValueError(f"유효하지 않은 stage: {new_stage}. 가능한 값: {VALID_STAGES}")

    state["stage"] = new_stage
    return state


def update_ui_step(state: ContractState, new_ui_step: str) -> ContractState:
    """
    UI 진행 단계를 전환합니다 (4-Phase UI).

    Args:
        state: 현재 상태
        new_ui_step: 전환할 UI Phase (VALID_UI_STEPS 중 하나)

    Returns:
        ui_step이 업데이트된 상태

    Raises:
        ValueError: 유효하지 않은 ui_step 값
    """
    if new_ui_step not in VALID_UI_STEPS:
        raise ValueError(f"유효하지 않은 ui_step: {new_ui_step}. 가능한 값: {VALID_UI_STEPS}")

    state["ui_step"] = new_ui_step
    return state

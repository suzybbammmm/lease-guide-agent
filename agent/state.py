# [State] A담당. B,C는 읽기만. 변경필요시 A에게 먼저 말할것

from typing import TypedDict, List


class ContractState(TypedDict):
    """계약 분석 Agent의 상태 스키마"""

    # 단계 관리
    stage: str  # 현재 단계 (집찾는중/계약서검토/계약취소/계약금송금완료/잔금지급입주완료/전입신고완료/확정일자완료/보증보험가입완료/계약종료예정)

    # OCR 결과
    raw_text: str  # PDF에서 추출한 원본 텍스트
    low_confidence_fields: List[dict]  # OCR 신뢰도 낮은 필드 목록 [{"field": "name", "value": "...", "confidence": 0.6}]
    registry_text: str  # 등기부등본 텍스트 (OCR 추출)
    contract_text: str  # 계약서 텍스트 (OCR 추출)

    # 위험도 분석
    risk_level: str  # 위험도 수준 (높음/중간/낮음)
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
    contract_summary: str  # 계약서 요약문

    # 입력 데이터
    market_price: float  # 시세 (억 단위)
    senior_claim_amount: float  # 선순위 금액 (만원 단위)

    # 크로스체크 결과
    cross_check_result: str  # 등기부등본 vs 계약서 대조 결과

    # 사용자 지원
    questions: List[str]  # 생성된 질문 리스트 (F-6)
    guide: str  # 가이드 메시지 (F-1, F-10)
    deadlines: dict  # 기한 정보 {"전입신고": "2024-01-15", "확정일자": "2024-01-15", ...}

    # 파일 업로드 상태
    registry_uploaded: bool  # 등기부등본 업로드 여부
    contract_uploaded: bool  # 계약서 업로드 여부

    # 세션 관리
    session_cancelled: bool  # 계약 취소 여부 (F-9)


# 허용된 stage 값 (검증용)
VALID_STAGES = [
    "집찾는중",
    "계약서검토",
    "계약취소",
    "계약금송금완료",
    "잔금지급입주완료",
    "전입신고완료",
    "확정일자완료",
    "보증보험가입완료",
    "계약종료예정"
]

# 허용된 risk_level 값
VALID_RISK_LEVELS = ["높음", "중간", "낮음"]


def reset_state() -> ContractState:
    """
    세션을 초기 상태로 되돌립니다 (F-9 계약취소용).

    Returns:
        초기화된 ContractState
    """
    return ContractState(
        stage="집찾는중",
        raw_text="",
        low_confidence_fields=[],
        registry_text="",
        contract_text="",
        risk_level="",
        risk_items=[],
        clause_risks=[],
        missing_fields=[],
        owner_name="",
        landlord_name="",
        tenant_name="",
        contract_date="",
        balance_date="",
        move_in_date="",
        contract_summary="",
        market_price=0.0,
        senior_claim_amount=0.0,
        cross_check_result="",
        questions=[],
        guide="",
        deadlines={},
        registry_uploaded=False,
        contract_uploaded=False,
        session_cancelled=False
    )


def update_stage(state: ContractState, new_stage: str) -> ContractState:
    """
    계약 단계를 전환합니다 (F-10용).

    Args:
        state: 현재 상태
        new_stage: 전환할 단계 (VALID_STAGES 중 하나)

    Returns:
        stage가 업데이트된 상태

    Raises:
        ValueError: 유효하지 않은 stage 값
    """
    if new_stage not in VALID_STAGES:
        raise ValueError(f"유효하지 않은 stage: {new_stage}. 가능한 값: {VALID_STAGES}")

    state["stage"] = new_stage
    return state

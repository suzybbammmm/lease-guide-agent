# [GRAPH] A담당. B,C 노드를 여기에 import하여 조립. cross_check은 그래프에 넣지 않음(main.py에서 별도 호출).
# v2: 9단계 → 4-Phase 구조로 전환, Phase별 노드 분기 추가
# State 변경시 A에게 먼저 말할것. recursion_limit 절대 제거하지 말것

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from agent.state import ContractState

# B가 agent/nodes.py에 실제 노드를 구현 완료해서 연결함
from agent.nodes import (
    analyze_risk,
    check_required_fields as check_fields,
    summarize_contract,
    compare_clauses as compare_clause,
    cross_check,
    get_guide as guide,
)


# ============================================
# Phase별 노드 스텁 (실제 구현은 Phase별로 진행)
# ============================================

def generate_report(state: ContractState) -> ContractState:
    """
    [Phase 4 - 리포트추출중] 최종 계약 리포트를 PDF로 생성합니다.

    실제 구현 시:
    - state의 모든 분석 결과(위험도, 특약, 필수항목, 교차검증 등)를 종합
    - 새로 추가된 4개 딕셔너리(registry_data, contract_data, market_data, building_data) 활용
    - PDF 형태의 계약 리포트 파일 생성
    - 파일 경로를 state["report_path"]에 저장

    TODO: Day 2에 실제 구현 (reportlab 또는 weasyprint 사용)
    """
    print("[INFO] generate_report 스텁 호출됨 - 실제 구현 필요")

    # Day2: 새로 추가된 4개 딕셔너리 참조 (실제 구현 시 사용)
    registry_data = state.get("registry_data") or {}
    contract_data = state.get("contract_data") or {}
    market_data = state.get("market_data") or {}
    building_data = state.get("building_data") or {}

    # 실제 구현 시 활용할 데이터:
    # - registry_data: {address, max_claim_amount, seizure_detected, owner_name}
    # - contract_data: {deposit_amount, contract_period, landlord_name, landlord_rrn_prefix}
    # - market_data: {market_price, transaction_date, detail}
    # - building_data: {is_violation_building, usage_type, detail}

    # 기존 state 데이터와 함께 종합하여 리포트 생성
    # - risk_level, risk_ratio, risk_items
    # - clause_risks, missing_fields
    # - cross_check_result
    # - contract_summary, deadlines

    print(f"  - registry_data: {registry_data.get('address', 'N/A')}")
    print(f"  - contract_data: {contract_data.get('deposit_amount', 'N/A')}")
    print(f"  - market_data: {market_data.get('market_price', 'N/A')}만원")
    print(f"  - building_data: {building_data.get('usage_type', 'N/A')}")

    state["guide"] = "📄 계약 리포트 생성 기능은 추후 구현 예정입니다."
    return state


def phase_router(state: ContractState) -> ContractState:
    """
    [라우터 노드] state를 그대로 통과시키는 더미 노드.
    실제 분기는 conditional_edges에서 수행.
    """
    return state


# ============================================
# 그래프 빌드 함수 (4-Phase 구조)
# ============================================

def build_graph() -> StateGraph:
    """
    LangGraph 4-Phase 상태머신을 빌드하고 컴파일합니다.

    그래프 흐름 (Phase별 분기):

    [엔트리] phase_router
        ↓ (state["stage"] 확인)
        ├─ Phase 1 (등기부등본분석중)
        │   └─ analyze_risk → END
        │
        ├─ Phase 2 (계약서검토중)
        │   └─ check_fields → summarize_contract → compare_clauses → cross_check → END
        │
        ├─ Phase 3 (체크리스트진행중)
        │   └─ get_guide → END
        │
        └─ Phase 4 (리포트추출중)
            └─ generate_report → END

    무한루프 방지:
    - recursion_limit=10으로 최대 재귀 제한 (ADR-0003)
    """

    # 1. StateGraph 생성
    workflow = StateGraph(ContractState)

    # 2. 라우터 노드 추가 (엔트리 포인트)
    workflow.add_node("phase_router", phase_router)

    # 3. Phase별 노드 추가
    # Phase 1 노드
    workflow.add_node("analyze", analyze_risk)

    # Phase 2 노드들
    workflow.add_node("check_fields", check_fields)
    workflow.add_node("summarize", summarize_contract)
    workflow.add_node("compare_clause", compare_clause)
    workflow.add_node("cross_check", cross_check)

    # Phase 3 노드
    workflow.add_node("guide", guide)

    # Phase 4 노드
    workflow.add_node("generate_report", generate_report)

    # 4. 엔트리 포인트 설정
    workflow.set_entry_point("phase_router")

    # 5. Phase 라우팅 함수
    def route_by_phase(state: ContractState) -> str:
        """
        state["stage"]를 보고 어느 Phase의 첫 노드로 갈지 결정.

        Returns:
            다음 노드 이름 (phase_1_analyze | phase_2_check_fields |
                          phase_3_guide | phase_4_report | __end__)
        """
        stage = state.get("stage", "등기부등본분석중")

        if stage == "등기부등본분석중":
            return "phase_1_analyze"
        elif stage == "계약서검토중":
            return "phase_2_check_fields"
        elif stage == "체크리스트진행중":
            return "phase_3_guide"
        elif stage == "리포트추출중":
            return "phase_4_report"
        else:
            # 계약취소 또는 알 수 없는 stage는 바로 종료
            return "__end__"

    # 6. 라우터에서 Phase별 첫 노드로 분기
    workflow.add_conditional_edges(
        "phase_router",
        route_by_phase,
        {
            "phase_1_analyze": "analyze",
            "phase_2_check_fields": "check_fields",
            "phase_3_guide": "guide",
            "phase_4_report": "generate_report",
            "__end__": END
        }
    )

    # 7. Phase 1: analyze → END
    workflow.add_edge("analyze", END)

    # 8. Phase 2: check_fields → summarize → compare_clause → cross_check → END
    workflow.add_edge("check_fields", "summarize")
    workflow.add_edge("summarize", "compare_clause")
    workflow.add_edge("compare_clause", "cross_check")
    workflow.add_edge("cross_check", END)

    # 9. Phase 3: guide → END
    workflow.add_edge("guide", END)

    # 10. Phase 4: generate_report → END
    workflow.add_edge("generate_report", END)

    # 11. 그래프 컴파일
    # checkpointer로 MemorySaver 사용 (MVP용 인메모리 저장소)
    checkpointer = MemorySaver()

    compiled_graph = workflow.compile(checkpointer=checkpointer)

    # ⚠️ 무한루프 방지 (ADR-0003): recursion_limit은 invoke() 호출 시 config로 전달
    # 사용 예시: graph.invoke(state, config={"recursion_limit": 10})

    return compiled_graph


# ============================================
# 그래프 인스턴스 (전역)
# ============================================

# main.py에서 import하여 사용
graph = build_graph()

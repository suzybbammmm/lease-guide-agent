# [GRAPH] A담당. B,C 노드를 여기에 import하여 조립. cross_check은 그래프에 넣지 않음(main.py에서 별도 호출).
# State 변경시 A에게 먼저 말할것. recursion_limit 절대 제거하지 말것

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from agent.state import ContractState

# B가 agent/nodes.py에 실제 노드를 구현 완료해서 연결함 (analyze/check_fields/summarize/
# compare_clause/guide 노드 전부 B 실제 구현으로 교체, cross_check은 그래프에 넣지 않음)
from agent.nodes import (
    analyze_risk,
    check_required_fields as check_fields,
    summarize_contract,
    compare_clauses as compare_clause,
    get_guide as guide,
)
# TODO: C가 agent/question_node.py에 실제 노드를 구현하면 아래를 교체
# from agent.question_node import generate_questions as question


def generate_questions(state: ContractState) -> ContractState:
    """
    [C 담당 - 임시 스텁] 사용자에게 할 질문을 생성합니다.

    실제 구현 시:
    - risk_level이 '높음'일 때 추가 확인 질문 생성
    - questions 리스트에 저장
    """
    # 임시: 위험도가 높을 때만 질문 생성
    if state.get("risk_level") == "높음":
        state["questions"] = [
            "전세가율이 높습니다. 집주인의 재정 상태를 확인하셨나요?",
            "선순위 채권이 있습니다. 등기부등본을 확인하셨나요?"
        ]
    else:
        state["questions"] = []
    return state


# ============================================
# 그래프 빌드 함수
# ============================================

def build_graph() -> StateGraph:
    """
    LangGraph 상태머신을 빌드하고 컴파일합니다.

    그래프 흐름:
    1. analyze (엔트리) → 위험도 분석
    2. check_fields → 필수 필드 검증
    3. summarize → 계약서 요약
    4. compare_clause → 특약 비교
    5. 조건 분기:
       - risk_level='높음' → question → guide → END
       - 그 외 → guide → END

    무한루프 방지:
    - recursion_limit=10으로 최대 재귀 제한 (ADR-0003)
    """

    # 1. StateGraph 생성
    workflow = StateGraph(ContractState)

    # 2. 노드 추가
    workflow.add_node("analyze", analyze_risk)
    workflow.add_node("check_fields", check_fields)
    workflow.add_node("summarize", summarize_contract)
    workflow.add_node("compare_clause", compare_clause)
    workflow.add_node("question", generate_questions)
    workflow.add_node("guide", guide)

    # 3. 엔트리 포인트 설정
    workflow.set_entry_point("analyze")

    # 4. 선형 흐름 연결 (analyze → check_fields → summarize → compare_clause)
    workflow.add_edge("analyze", "check_fields")
    workflow.add_edge("check_fields", "summarize")
    workflow.add_edge("summarize", "compare_clause")

    # 5. 조건 분기: risk_level에 따라 question 노드 경유 여부 결정
    def should_ask_questions(state: ContractState) -> str:
        """
        위험도가 '높음'이면 추가 질문 생성 노드로 이동.
        그 외에는 바로 가이드 노드로 이동.
        """
        if state.get("risk_level") == "높음":
            return "question"
        else:
            return "guide"

    workflow.add_conditional_edges(
        "compare_clause",
        should_ask_questions,
        {
            "question": "question",
            "guide": "guide"
        }
    )

    # 6. question → guide → END
    workflow.add_edge("question", "guide")
    workflow.add_edge("guide", END)

    # 7. 그래프 컴파일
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

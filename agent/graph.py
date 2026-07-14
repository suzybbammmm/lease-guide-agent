# [GRAPH] A담당. B,C 노드를 여기에 import하여 조립. cross_check은 그래프에 넣지 않음(main.py에서 별도 호출).
# State 변경시 A에게 먼저 말할것. recursion_limit 절대 제거하지 말것

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver
from agent.state import ContractState


# ============================================
# 임시 스텁 노드 함수들 (B/C 구현 전까지 사용)
# ============================================
# TODO: B가 agent/nodes.py에 실제 노드를 구현하면 아래를 교체
# from agent.nodes import analyze_risk, check_fields, summarize_contract, compare_clause
# from agent.qa_node import qa_node as guide
# from agent.question_node import generate_questions as question


def analyze_risk(state: ContractState) -> ContractState:
    """
    [B 담당 - 임시 스텁] 계약서 위험도를 분석합니다.

    실제 구현 시:
    - raw_text에서 전세가율, 근저당, 압류 등 추출
    - risk_level (높음/중간/낮음) 판정
    - risk_items 리스트 생성
    """
    # 임시: 기본 위험도 설정
    state["risk_level"] = "중간"
    state["risk_items"] = ["분석 준비중"]
    state["stage"] = "계약서검토"
    return state


def check_fields(state: ContractState) -> ContractState:
    """
    [B 담당 - 임시 스텁] 필수 필드 누락 여부를 확인합니다.

    실제 구현 시:
    - 확정일자, 중개사무소, 계약일 등 필수 항목 검증
    - missing_fields 리스트 생성
    """
    # 임시: 빈 리스트 반환
    state["missing_fields"] = []
    return state


def summarize_contract(state: ContractState) -> ContractState:
    """
    [B 담당 - 임시 스텁] 계약서 내용을 요약합니다.

    실제 구현 시:
    - Claude API로 계약서 핵심 내용 요약
    - contract_summary에 저장
    """
    # 임시: 기본 요약 생성
    state["contract_summary"] = "계약서 분석이 완료되면 여기에 요약이 표시됩니다."
    return state


def compare_clause(state: ContractState) -> ContractState:
    """
    [B 담당 - 임시 스텁] 특약 조항을 표준계약서와 비교합니다.

    실제 구현 시:
    - RAG로 표준계약서 조회
    - 특약의 위험도 평가
    - clause_risks 리스트 생성
    """
    # 임시: 빈 리스트 반환
    state["clause_risks"] = []
    return state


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


def qa_node(state: ContractState) -> ContractState:
    """
    [B 담당 - 임시 스텁] 사용자 질문에 답변하고 가이드를 제공합니다.

    실제 구현 시:
    - RAG로 관련 법령·사례 검색
    - Claude API로 답변 생성
    - stage별 D-day 안내 추가 (F-10)
    - guide 필드에 저장
    """
    # 임시: 기본 가이드 메시지
    stage = state.get("stage", "집찾는중")
    risk_level = state.get("risk_level", "")

    guide_msg = f"현재 단계: {stage}\n"

    if risk_level:
        guide_msg += f"위험도: {risk_level}\n"

    guide_msg += "\n분석이 완료되면 상세한 가이드가 제공됩니다."

    state["guide"] = guide_msg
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
    workflow.add_node("guide", qa_node)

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

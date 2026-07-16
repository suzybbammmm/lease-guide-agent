# [QA] B담당. F-1은 근거 없이 바로 답변, F-7은 RAG 근거 필수(ADR-0005).
# 둘 다 glossary_terms 포함 필수. main.py의 /sessions/messages에서 호출됨.
from langchain_openai import ChatOpenAI

from rag.retriever import search_relevant_docs, has_evidence, find_glossary_terms

llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)

# F-7 법조항 Q&A는 PRD Non-Goals에 따라 "수선책임"과 "묵시적갱신" 2개 주제로만 한정한다.
# has_evidence()는 law 카테고리 전체 문서 대비 거리로 근거 유무를 보므로, 그것만으로는
# 이 두 주제 밖의 법률 질문(예: 전세보증금 반환 소송 절차)도 근거 있음으로 통과할 수 있다.
# 그래서 주제 자체를 먼저 키워드로 한 번 더 제한한다.
_LAW_QA_TOPIC_KEYWORDS = {
    "수선책임": ["수선", "수리", "하자", "파손", "고장", "누수", "보일러", "원상복구"],
    "묵시적갱신": ["묵시적갱신", "묵시적 갱신", "계약갱신", "계약 갱신", "재계약", "갱신요구", "갱신 요구", "계약 연장", "자동연장", "자동 연장"],
}

_LAW_QA_OUT_OF_SCOPE_MESSAGE = "범위 밖 질문이라 정확히 답하기 어려워요, 법률 전문가 상담을 권해요"


def _is_law_qa_topic(question: str) -> bool:
    """질문이 F-7 허용 범위(수선책임/묵시적갱신)에 해당하는 주제인지 키워드로 판단한다."""
    return any(
        keyword in question
        for keywords in _LAW_QA_TOPIC_KEYWORDS.values()
        for keyword in keywords
    )


def _invoke_llm(prompt: str) -> str:
    """LLM 호출 공통 래퍼. 텍스트 응답을 반환."""
    response = llm.invoke(prompt)
    return response.content if hasattr(response, "content") else str(response)


def general_guide_qa(question: str) -> dict:
    prompt = f"""너는 사회초년생을 위한 임대차 계약 도우미야.

    사용자는 부동산 계약 경험이 거의 없다고 가정하고 답변해줘.

    [답변 규칙]
    - 체크리스트 형태(✅ 또는 번호 목록)로 작성
    - 어려운 부동산 용어는 쉬운 말로 풀어서 설명
    - 왜 확인해야 하는지 이유를 짧게 함께 설명
    - 답변은 실무적인 준비 가이드 중심으로 작성
    - 확실하지 않은 내용은 단정하지 말 것
    - 친절하고 이해하기 쉬운 말투 사용
    - 법률 자문처럼 단정하지 말고 안내 형식으로 설명

    질문:
    {question}
    """
    prompt = f"""너는 사회초년생을 위한 임대차 계약 도우미야.

사용자는 부동산 계약 경험이 거의 없다고 가정하고 답변해줘.

[답변 규칙]
- 체크리스트 형태(✅ 또는 번호 목록)로 작성
- 어려운 부동산 용어는 쉬운 말로 풀어서 설명
- 왜 확인해야 하는지 이유를 짧게 함께 설명
- 답변은 실무적인 준비 가이드 중심으로 작성
- 확실하지 않은 내용은 단정하지 말 것
- 친절하고 이해하기 쉬운 말투 사용
- 법률 자문처럼 단정하지 말고 안내 형식으로 설명

질문:
{question}
"""
    answer = _invoke_llm(prompt)

    # 답변 안에 등장하는 부동산 용어 위치를 찾아 F-2 용어사전 토글용으로 함께 반환
    glossary_terms = find_glossary_terms(answer)

    return {
        "answer": answer,
        "glossary_terms": glossary_terms,
    }


def law_qa(question: str) -> dict:
    """
    F-7 법조항 Q&A: 수선책임/묵시적갱신 주제에 한해, RAG로 찾은 법조항 근거를 바탕으로 답한다.
    근거가 없거나(ADR-0005) 허용 주제 밖이면 반드시 답변을 보류한다.
    """
    # 1) 주제 범위(수선책임/묵시적갱신) 밖이면 근거 검색 없이 바로 보류
    if not _is_law_qa_topic(question):
        return {
            "answered": False,
            "message": _LAW_QA_OUT_OF_SCOPE_MESSAGE,
            "glossary_terms": [],
        }

    # 2) 근거 문서와의 유사도가 임계치 이상인지 확인 (ADR-0005: 근거 없으면 답변 보류)
    if not has_evidence(question, category="law"):
        return {
            "answered": False,
            "message": _LAW_QA_OUT_OF_SCOPE_MESSAGE,
            "glossary_terms": [],
        }

    # 3) 근거 문서 검색 후 LLM에게 근거와 함께 답변 생성 요청
    sources_text = search_relevant_docs(question, category="law", k=3)

    prompt = f"""너는 사회초년생을 위한 임대차 계약 도우미야.

    아래 근거 문서를 바탕으로 질문에 답변해줘.

    [답변 규칙]
    - 근거 문서에 있는 내용만 사용
    - 근거 없는 추측 금지
    - 어려운 법률 용어는 쉬운 말로 설명
    - 사회초년생이 이해할 수 있는 수준으로 설명
    - 답변 길이는 3~6문장 정도
    - 필요하면 핵심 내용을 목록으로 정리
    - 법률 조항을 그대로 복붙하지 말고 의미를 설명
    - 계약 당사자가 실제로 무엇을 확인하면 좋은지 간단히 안내

    [근거 문서]
    {sources_text}

    [질문]
    {question}
    """
#     prompt = f"""아래 법조항 근거 문서를 바탕으로 사용자의 질문에 답해줘.
# 근거 문서에 없는 내용은 추측해서 답하지 말고, 근거 문서 범위 안에서만 설명해줘.
# 어려운 법률 용어는 쉬운 말로 풀어서 설명해줘.

# [근거 문서]
# {sources_text}

# [질문]
# {question}
# """
    answer = _invoke_llm(prompt)

    # 법률 자문이 아니라는 문구를 후처리로 반드시 답변 끝에 삽입
    answer = f"{answer.strip()}\n\n⚠️ 법률 자문 아님"

    # 답변 안에 등장하는 부동산 용어 위치를 찾아 F-2 용어사전 토글용으로 함께 반환
    glossary_terms = find_glossary_terms(answer)

    # 근거 문서를 소스 리스트로도 분리해서 반환 (문서 하나당 하나의 문자열)
    sources = [doc for doc in sources_text.split("\n\n") if doc.strip()]

    return {
        "answered": True,
        "answer": answer,
        "sources": sources,
        "glossary_terms": glossary_terms,
    }


def answer_question(question: str) -> dict:
    """
    main.py의 POST /sessions/messages가 호출하는 라우팅 함수.
    수선책임/묵시적갱신 주제면 law_qa(F-7)로, 그 외 일반 질문이면 general_guide_qa(F-1)로 보낸다.

    general_guide_qa와 law_qa는 반환 형태가 서로 달라서(F-1은 answer만, F-7은 answered
    여부가 추가) main.py가 그대로 쓰기 어렵다. 그래서 이 함수가 항상
    {"reply": str, "glossary_terms": [...]} 형태로 통일해서 반환한다.
    """
    if _is_law_qa_topic(question):
        result = law_qa(question)
        reply = result["answer"] if result["answered"] else result["message"]
    else:
        result = general_guide_qa(question)
        reply = result["answer"]

    return {
        "reply": reply,
        "glossary_terms": result["glossary_terms"],
    }

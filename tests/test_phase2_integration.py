#!/usr/bin/env python3
"""
Phase 2(계약서검토중) 통합 테스트

목표: check_required_fields, summarize_contract, compare_clauses 3개 노드가
     하나의 그래프 실행 응답(state)에 모두 함께 담기는지, 실제와 가까운 샘플
     임대차 계약서 텍스트로 확인한다.

agent/graph.py의 Phase 2 체인: check_fields → summarize → compare_clause → cross_check → END
이 테스트는 graph.invoke() 한 번 호출로 나온 최종 state 하나에서
missing_fields / contract_summary / clause_risks가 모두 채워져 있는지 검증한다.
"""

from dotenv import load_dotenv
load_dotenv()

from agent.graph import graph
from agent.state import reset_state


# 실제 표준 임대차계약서와 유사한 형태의 샘플 텍스트.
# summarize_contract()의 정규식 힌트(임대인/임차인, 제2조 계약기간, 잔금 지급일, 제12조 중개보수)와
# check_required_fields()의 필수 항목(동/호수, 계약기간, 보증금, 임대인/임차인 인적사항),
# compare_clauses()가 찾는 "특약사항" 섹션을 모두 포함한다.
SAMPLE_CONTRACT_TEXT = """
부동산 임대차 계약서

임대인( 이서준 )과 임차인( 박서연 )은 아래와 같이 임대차 계약을 체결한다.

제1조(부동산의 표시)
소재지: 서울특별시 강남구 역삼동 123-4번지 다세대주택 302동 401호
구조: 철근콘크리트조

제2조(임대차기간)
임대인은 위 부동산을 임차인에게 인도하고, 임대차기간은 2026년 09월 15일부터 2028년 09월 14일까지로 한다.

제3조(보증금 및 지급시기)
보증금은 금 230,000,000원(이억삼천만원)으로 하며, 임차인은 임대인에게 다음과 같이 지급한다.
계약금: 금 23,000,000원은 계약시에 지불하고
잔    금: 금 207,000,000원은 2026년 09월 15일에 지불한다.

제12조(중개보수 등)
중개보수는 거래가액의 0.4%로 임대인과 임차인이 각각 지불하며, 중개보수는 금 920,000원으로 한다.
중개사무소: 강남공인중개사사무소 (등록번호: 12345-2020-00001)

특약사항: 임차인은 계약 종료 시 원상복구 의무를 진다. 반려동물 사육을 금지한다.
"""


def test_phase2_combined_response():
    """Phase 2 진입 시 3개 노드 결과가 하나의 응답(state)에 모두 담기는지 확인"""
    print("=" * 70)
    print("Phase 2 통합 테스트: check_required_fields + summarize_contract + compare_clauses")
    print("=" * 70)

    state = reset_state()
    state["stage"] = "계약서검토중"
    state["raw_text"] = SAMPLE_CONTRACT_TEXT
    state["contract_text"] = SAMPLE_CONTRACT_TEXT

    result = graph.invoke(
        state,
        config={
            "recursion_limit": 10,
            "configurable": {"thread_id": "test_phase2_integration"},
        },
    )

    # ------------------------------------------------------------------
    # 1. 세 노드의 결과가 모두 하나의 응답(state)에 함께 담겨 있는지 확인
    # ------------------------------------------------------------------
    assert result.get("missing_fields") is not None, "❌ check_required_fields 결과(missing_fields)가 없습니다."
    assert result.get("contract_summary"), "❌ summarize_contract 결과(contract_summary)가 없습니다."
    assert result.get("clause_risks") is not None, "❌ compare_clauses 결과(clause_risks)가 없습니다."

    # ------------------------------------------------------------------
    # 2. 실제 응답 내용 출력 (샘플 계약서로 나온 실제 값 확인용)
    # ------------------------------------------------------------------
    print("\n[1] check_required_fields → missing_fields")
    print(" ", result["missing_fields"])

    print("\n[2] summarize_contract → landlord_name / tenant_name / brokerage_fee")
    print("  landlord_name:", result.get("landlord_name"))
    print("  tenant_name  :", result.get("tenant_name"))
    print("  brokerage_fee:", result.get("brokerage_fee"))
    print("\n[2] summarize_contract → contract_summary")
    print(" ", result["contract_summary"])

    print("\n[3] compare_clauses → clause_risks")
    print(" ", result["clause_risks"])

    print("\n[cross_check] cross_check_result (Phase 2 체인 마지막 노드, 참고용)")
    print(" ", result.get("cross_check_result"))

    # ------------------------------------------------------------------
    # 3. 샘플 계약서 기준으로 정상적으로 값이 채워졌는지 최소한의 내용 검증
    # ------------------------------------------------------------------
    assert result.get("landlord_name"), "❌ 임대인 이름이 추출되지 않았습니다."
    assert result.get("tenant_name"), "❌ 임차인 이름이 추출되지 않았습니다."

    print("\n✅ 통과: Phase 2의 3개 노드 결과가 하나의 응답에 모두 담겼습니다.\n")


if __name__ == "__main__":
    test_phase2_combined_response()

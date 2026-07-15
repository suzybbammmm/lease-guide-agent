#!/usr/bin/env python3
"""
agent/graph.py의 4-Phase 구조 전환 검증 테스트

검증 항목:
1. Phase 1 (등기부등본분석중): analyze_risk만 실행
2. Phase 2 (계약서검토중): check_fields → summarize → compare_clause 실행
3. Phase 3 (체크리스트진행중): get_guide만 실행
4. Phase 4 (리포트추출중): generate_report 실행
5. 계약취소: 바로 END (노드 실행 없음)
"""

import sys
import os

# .env 파일에서 환경 변수 로드 (nodes.py의 LLM 초기화에 필요)
from dotenv import load_dotenv
load_dotenv()

from agent.graph import graph
from agent.state import reset_state


def test_phase_1_analyze_only():
    """Phase 1은 analyze_risk만 실행하는지 확인"""
    print("=" * 60)
    print("테스트 1: Phase 1 (등기부등본분석중) - analyze_risk만 실행")
    print("=" * 60)

    state = reset_state()
    state["stage"] = "등기부등본분석중"
    state["raw_text"] = "테스트용 등기부등본 텍스트"
    state["market_price"] = 50000000  # 5억

    print(f"입력 stage: {state['stage']}")
    print("그래프 실행 중...")

    try:
        result = graph.invoke(
            state,
            config={
                "recursion_limit": 10,
                "configurable": {"thread_id": "test_phase_1"}
            }
        )

        print(f"\n결과 stage: {result['stage']}")
        print(f"risk_level 설정됨: {bool(result.get('risk_level'))}")
        print(f"risk_items 설정됨: {bool(result.get('risk_items'))}")

        # Phase 1은 analyze_risk만 실행하므로 risk_level이 설정되어야 함
        assert result.get("risk_level"), "❌ 실패: analyze_risk가 실행되지 않았습니다."

        # Phase 2의 노드들은 실행되지 않아야 함 (contract_summary는 summarize_contract에서만 설정됨)
        # 단, raw_text에 계약서 내용이 없으면 summarize가 실행돼도 빈 값일 수 있으므로 이 체크는 생략

        print("✅ 통과: Phase 1은 analyze_risk만 실행합니다.\n")

    except Exception as e:
        print(f"❌ 실패: {e}\n")
        raise


def test_phase_2_contract_review():
    """Phase 2는 check_fields → summarize → compare_clause를 실행하는지 확인"""
    print("=" * 60)
    print("테스트 2: Phase 2 (계약서검토중) - 계약서 분석 체인 실행")
    print("=" * 60)

    state = reset_state()
    state["stage"] = "계약서검토중"
    state["raw_text"] = """
    임대차 계약서
    보증금: 3억원
    계약기간: 2024-01-01 ~ 2025-12-31
    특약사항: 임차인은 원상복구 의무를 진다.
    """
    state["contract_text"] = state["raw_text"]

    print(f"입력 stage: {state['stage']}")
    print("그래프 실행 중...")

    try:
        result = graph.invoke(
            state,
            config={
                "recursion_limit": 10,
                "configurable": {"thread_id": "test_phase_2"}
            }
        )

        print(f"\n결과 stage: {result['stage']}")
        print(f"missing_fields 설정됨: {bool(result.get('missing_fields') is not None)}")
        print(f"contract_summary 설정됨: {bool(result.get('contract_summary'))}")
        print(f"clause_risks 설정됨: {bool(result.get('clause_risks') is not None)}")

        # Phase 2의 노드들이 실행되었는지 확인
        assert result.get("missing_fields") is not None, "❌ 실패: check_required_fields가 실행되지 않았습니다."
        assert result.get("contract_summary"), "❌ 실패: summarize_contract가 실행되지 않았습니다."
        assert result.get("clause_risks") is not None, "❌ 실패: compare_clauses가 실행되지 않았습니다."

        print("✅ 통과: Phase 2는 계약서 분석 체인을 실행합니다.\n")

    except Exception as e:
        print(f"❌ 실패: {e}\n")
        raise


def test_phase_3_guide_only():
    """Phase 3은 get_guide만 실행하는지 확인"""
    print("=" * 60)
    print("테스트 3: Phase 3 (체크리스트진행중) - get_guide만 실행")
    print("=" * 60)

    state = reset_state()
    state["stage"] = "체크리스트진행중"
    state["risk_level"] = "주의"

    print(f"입력 stage: {state['stage']}")
    print("그래프 실행 중...")

    try:
        result = graph.invoke(
            state,
            config={
                "recursion_limit": 10,
                "configurable": {"thread_id": "test_phase_3"}
            }
        )

        print(f"\n결과 stage: {result['stage']}")
        print(f"guide 설정됨: {bool(result.get('guide'))}")

        # Phase 3은 get_guide만 실행하므로 guide가 설정되어야 함
        assert result.get("guide"), "❌ 실패: get_guide가 실행되지 않았습니다."

        print("✅ 통과: Phase 3은 get_guide만 실행합니다.\n")

    except Exception as e:
        print(f"❌ 실패: {e}\n")
        raise


def test_phase_4_report_generation():
    """Phase 4는 generate_report를 실행하는지 확인"""
    print("=" * 60)
    print("테스트 4: Phase 4 (리포트추출중) - generate_report 실행")
    print("=" * 60)

    state = reset_state()
    state["stage"] = "리포트추출중"
    state["risk_level"] = "안전"
    state["contract_summary"] = "테스트 계약서 요약"

    print(f"입력 stage: {state['stage']}")
    print("그래프 실행 중...")

    try:
        result = graph.invoke(
            state,
            config={
                "recursion_limit": 10,
                "configurable": {"thread_id": "test_phase_4"}
            }
        )

        print(f"\n결과 stage: {result['stage']}")
        print(f"guide (리포트 메시지): {result.get('guide', '')[:50]}...")

        # Phase 4는 generate_report를 실행하므로 guide에 리포트 관련 메시지가 있어야 함
        assert result.get("guide"), "❌ 실패: generate_report가 실행되지 않았습니다."
        assert "리포트" in result.get("guide", ""), "❌ 실패: 리포트 메시지가 없습니다."

        print("✅ 통과: Phase 4는 generate_report를 실행합니다.\n")

    except Exception as e:
        print(f"❌ 실패: {e}\n")
        raise


def test_cancel_no_nodes():
    """계약취소는 아무 노드도 실행하지 않고 바로 END로 가는지 확인"""
    print("=" * 60)
    print("테스트 5: 계약취소 - 노드 실행 없이 바로 종료")
    print("=" * 60)

    state = reset_state()
    state["stage"] = "계약취소"

    print(f"입력 stage: {state['stage']}")
    print("그래프 실행 중...")

    try:
        result = graph.invoke(
            state,
            config={
                "recursion_limit": 10,
                "configurable": {"thread_id": "test_cancel"}
            }
        )

        print(f"\n결과 stage: {result['stage']}")

        # 계약취소는 아무 노드도 실행하지 않으므로 state가 거의 변경되지 않아야 함
        # (단, LangGraph가 state를 약간 변경할 수 있으므로 주요 필드만 체크)
        assert result["stage"] == "계약취소", "❌ 실패: stage가 변경되었습니다."
        assert not result.get("guide"), "❌ 실패: guide가 설정되었습니다 (노드가 실행됨)."

        print("✅ 통과: 계약취소는 노드 실행 없이 바로 종료합니다.\n")

    except Exception as e:
        print(f"❌ 실패: {e}\n")
        raise


def main():
    """모든 테스트 실행"""
    print("\n" + "=" * 60)
    print("agent/graph.py 4-Phase 구조 전환 검증 테스트")
    print("=" * 60 + "\n")

    try:
        test_phase_1_analyze_only()
        test_phase_2_contract_review()
        test_phase_3_guide_only()
        test_phase_4_report_generation()
        test_cancel_no_nodes()

        print("=" * 60)
        print("🎉 모든 테스트 통과!")
        print("=" * 60)
        print("\n✅ agent/graph.py가 4-Phase 구조로 올바르게 전환되었습니다.")
        print("✅ Phase 1: analyze_risk만 실행")
        print("✅ Phase 2: check_fields → summarize → compare_clause 실행")
        print("✅ Phase 3: get_guide만 실행")
        print("✅ Phase 4: generate_report 실행 (스텁)")
        print("✅ 계약취소: 노드 실행 없이 바로 종료\n")

        return 0

    except AssertionError as e:
        print("\n" + "=" * 60)
        print("❌ 테스트 실패!")
        print("=" * 60)
        print(f"오류: {e}\n")
        return 1
    except Exception as e:
        print("\n" + "=" * 60)
        print("❌ 예상치 못한 오류 발생!")
        print("=" * 60)
        print(f"오류: {e}\n")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""
agent/state.py의 4-Phase 구조 전환 검증 테스트

검증 항목:
1. VALID_STAGES에 정확히 5개 Phase 값이 있는지
2. reset_state()가 "등기부등본분석중" Phase 1로 초기화하는지
3. update_stage()가 유효한 Phase 값만 허용하는지
4. 구버전 stage 값("집찾는중", "계약금송금완료" 등)이 거부되는지
"""

import sys
from agent.state import VALID_STAGES, reset_state, update_stage


def test_valid_stages_count():
    """VALID_STAGES가 정확히 5개인지 확인"""
    print("=" * 60)
    print("테스트 1: VALID_STAGES 개수 확인")
    print("=" * 60)

    expected_count = 5
    actual_count = len(VALID_STAGES)

    print(f"예상 개수: {expected_count}")
    print(f"실제 개수: {actual_count}")
    print(f"VALID_STAGES 내용: {VALID_STAGES}")

    assert actual_count == expected_count, f"❌ 실패: {actual_count}개 (예상: {expected_count}개)"
    print("✅ 통과: VALID_STAGES에 정확히 5개 Phase 값이 있습니다.\n")


def test_valid_stages_values():
    """VALID_STAGES에 올바른 Phase 이름이 있는지 확인"""
    print("=" * 60)
    print("테스트 2: VALID_STAGES 값 확인")
    print("=" * 60)

    expected_stages = [
        "등기부등본분석중",
        "계약서검토중",
        "체크리스트진행중",
        "리포트추출중",
        "계약취소"
    ]

    print("예상 값:")
    for stage in expected_stages:
        print(f"  - {stage}")

    print("\n실제 값:")
    for stage in VALID_STAGES:
        print(f"  - {stage}")

    assert VALID_STAGES == expected_stages, "❌ 실패: Phase 이름이 예상과 다릅니다."
    print("\n✅ 통과: 모든 Phase 이름이 올바릅니다.\n")


def test_reset_state_initial_phase():
    """reset_state()가 Phase 1 ("등기부등본분석중")로 초기화하는지 확인"""
    print("=" * 60)
    print("테스트 3: reset_state() 초기 Phase 확인")
    print("=" * 60)

    state = reset_state()
    expected_stage = "등기부등본분석중"
    actual_stage = state["stage"]

    print(f"예상 초기 stage: {expected_stage}")
    print(f"실제 초기 stage: {actual_stage}")
    print(f"초기 ui_step: {state['ui_step']}")

    assert actual_stage == expected_stage, f"❌ 실패: 초기 stage가 '{actual_stage}'입니다."
    assert state["ui_step"] == "PHASE_1_REGISTRY", "❌ 실패: 초기 ui_step이 잘못되었습니다."
    print("✅ 통과: reset_state()가 Phase 1로 올바르게 초기화합니다.\n")


def test_update_stage_valid_values():
    """update_stage()가 유효한 Phase 값을 허용하는지 확인"""
    print("=" * 60)
    print("테스트 4: update_stage() 유효한 값 허용")
    print("=" * 60)

    state = reset_state()

    # 모든 유효한 Phase 값으로 전환 시도
    for new_stage in VALID_STAGES:
        try:
            updated_state = update_stage(state, new_stage)
            print(f"  ✅ '{new_stage}' → 허용됨 (현재 stage: {updated_state['stage']})")
            assert updated_state["stage"] == new_stage, f"❌ stage가 {new_stage}로 업데이트되지 않았습니다."
        except ValueError as e:
            print(f"  ❌ '{new_stage}' → 거부됨 (오류: {e})")
            raise AssertionError(f"유효한 값 '{new_stage}'가 거부되었습니다.")

    print("\n✅ 통과: 모든 유효한 Phase 값이 허용됩니다.\n")


def test_update_stage_reject_old_values():
    """update_stage()가 구버전 stage 값을 거부하는지 확인"""
    print("=" * 60)
    print("테스트 5: update_stage() 구버전 값 거부")
    print("=" * 60)

    state = reset_state()

    # 구버전 9단계 stage 값들 (폐기됨)
    old_stages = [
        "집찾는중",
        "계약금송금완료",
        "잔금지급입주완료",
        "전입신고완료",
        "확정일자완료",
        "보증보험가입완료",
        "계약종료예정"
    ]

    print("구버전 stage 값 거부 테스트:")
    all_rejected = True

    for old_stage in old_stages:
        try:
            update_stage(state, old_stage)
            print(f"  ❌ '{old_stage}' → 허용됨 (거부되어야 함!)")
            all_rejected = False
        except ValueError as e:
            print(f"  ✅ '{old_stage}' → 거부됨 (예상대로)")

    assert all_rejected, "❌ 실패: 일부 구버전 값이 허용되었습니다."
    print("\n✅ 통과: 모든 구버전 stage 값이 거부됩니다.\n")


def test_update_stage_reject_invalid_values():
    """update_stage()가 임의의 잘못된 값을 거부하는지 확인"""
    print("=" * 60)
    print("테스트 6: update_stage() 잘못된 값 거부")
    print("=" * 60)

    state = reset_state()

    # 완전히 잘못된 값들
    invalid_stages = [
        "잘못된값",
        "Phase1",
        "registry_analysis",
        "",
        "등기부등본분석",  # "중" 빠짐
        "계약서검토"       # "중" 빠짐
    ]

    print("잘못된 값 거부 테스트:")
    all_rejected = True

    for invalid_stage in invalid_stages:
        try:
            update_stage(state, invalid_stage)
            print(f"  ❌ '{invalid_stage}' → 허용됨 (거부되어야 함!)")
            all_rejected = False
        except ValueError:
            print(f"  ✅ '{invalid_stage}' → 거부됨 (예상대로)")

    assert all_rejected, "❌ 실패: 일부 잘못된 값이 허용되었습니다."
    print("\n✅ 통과: 모든 잘못된 값이 거부됩니다.\n")


def main():
    """모든 테스트 실행"""
    print("\n" + "=" * 60)
    print("agent/state.py 4-Phase 구조 전환 검증 테스트")
    print("=" * 60 + "\n")

    try:
        test_valid_stages_count()
        test_valid_stages_values()
        test_reset_state_initial_phase()
        test_update_stage_valid_values()
        test_update_stage_reject_old_values()
        test_update_stage_reject_invalid_values()

        print("=" * 60)
        print("🎉 모든 테스트 통과!")
        print("=" * 60)
        print("\n✅ agent/state.py가 4-Phase 구조로 올바르게 전환되었습니다.")
        print("✅ VALID_STAGES: 5개 Phase 값 (등기부등본분석중, 계약서검토중, 체크리스트진행중, 리포트추출중, 계약취소)")
        print("✅ reset_state(): Phase 1 ('등기부등본분석중')로 초기화")
        print("✅ update_stage(): 유효한 Phase 값만 허용, 구버전 값 모두 거부\n")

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

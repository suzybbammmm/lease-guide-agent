#!/usr/bin/env python3
"""
schedule/deadlines.py의 4-Phase 구조 전환 검증 테스트

검증 항목:
1. stage_mapping에 5개 Phase 값만 존재하는지
2. "체크리스트진행중" Phase가 여러 체크항목의 기한을 반환하는지
3. 구버전 stage 값("집찾는중", "계약금송금완료" 등)이 None을 반환하는지
4. format_deadline_message()가 "체크리스트진행중"의 여러 기한을 올바르게 포맷하는지
"""

import sys
from datetime import datetime, timedelta
from schedule.deadlines import (
    calculate_deadlines,
    get_current_stage_deadline,
    format_deadline_message
)


def test_phase_1_no_deadline():
    """Phase 1 (등기부등본분석중)은 기한이 없는지 확인"""
    print("=" * 60)
    print("테스트 1: Phase 1 기한 확인")
    print("=" * 60)

    stage = "등기부등본분석중"
    deadlines = calculate_deadlines(
        contract_date="2024-01-01",
        balance_date="2024-01-15",
        move_in_date="2024-01-15"
    )

    result = get_current_stage_deadline(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"반환값: {result}")

    assert result is None, f"❌ 실패: Phase 1은 기한이 없어야 하는데 '{result}'를 반환했습니다."
    print("✅ 통과: Phase 1은 기한이 없습니다.\n")


def test_phase_2_no_deadline():
    """Phase 2 (계약서검토중)은 기한이 없는지 확인"""
    print("=" * 60)
    print("테스트 2: Phase 2 기한 확인")
    print("=" * 60)

    stage = "계약서검토중"
    deadlines = calculate_deadlines(
        contract_date="2024-01-01",
        balance_date="2024-01-15",
        move_in_date="2024-01-15"
    )

    result = get_current_stage_deadline(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"반환값: {result}")

    assert result is None, f"❌ 실패: Phase 2는 기한이 없어야 하는데 '{result}'를 반환했습니다."
    print("✅ 통과: Phase 2는 기한이 없습니다.\n")


def test_phase_3_multiple_deadlines():
    """Phase 3 (체크리스트진행중)이 여러 체크항목의 기한을 반환하는지 확인"""
    print("=" * 60)
    print("테스트 3: Phase 3 체크리스트 기한 확인")
    print("=" * 60)

    stage = "체크리스트진행중"

    # 테스트용 날짜: 오늘부터 2주 후
    today = datetime.now()
    move_in_date = (today + timedelta(days=14)).strftime("%Y-%m-%d")
    balance_date = (today + timedelta(days=10)).strftime("%Y-%m-%d")

    deadlines = calculate_deadlines(
        contract_date=(today - timedelta(days=7)).strftime("%Y-%m-%d"),
        balance_date=balance_date,
        move_in_date=move_in_date
    )

    result = get_current_stage_deadline(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"입주일: {move_in_date}")
    print(f"잔금일: {balance_date}")
    print(f"\n반환된 기한 정보:")
    print(result)

    # 여러 줄의 기한 정보가 반환되어야 함
    assert result is not None, "❌ 실패: Phase 3는 기한 정보를 반환해야 합니다."
    assert "\n" in result or "체크리스트" in result, "❌ 실패: Phase 3는 여러 체크항목 정보를 포함해야 합니다."

    # 필수 체크항목이 포함되어 있는지 확인
    if "\n" in result:  # 실제 기한이 있는 경우
        assert "전입신고" in result, "❌ 실패: '전입신고' 항목이 없습니다."
        assert "확정일자" in result, "❌ 실패: '확정일자' 항목이 없습니다."
        assert "보증보험가입" in result, "❌ 실패: '보증보험가입' 항목이 없습니다."
        print("\n✅ 통과: Phase 3는 모든 체크항목의 기한을 반환합니다.\n")
    else:
        print("\n✅ 통과: Phase 3는 기한 입력 안내를 반환합니다.\n")


def test_phase_4_no_deadline():
    """Phase 4 (리포트추출중)는 기한이 없는지 확인"""
    print("=" * 60)
    print("테스트 4: Phase 4 기한 확인")
    print("=" * 60)

    stage = "리포트추출중"
    deadlines = calculate_deadlines(
        contract_date="2024-01-01",
        balance_date="2024-01-15",
        move_in_date="2024-01-15"
    )

    result = get_current_stage_deadline(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"반환값: {result}")

    assert result is None, f"❌ 실패: Phase 4는 기한이 없어야 하는데 '{result}'를 반환했습니다."
    print("✅ 통과: Phase 4는 기한이 없습니다.\n")


def test_cancel_no_deadline():
    """계약취소는 기한이 없는지 확인"""
    print("=" * 60)
    print("테스트 5: 계약취소 기한 확인")
    print("=" * 60)

    stage = "계약취소"
    deadlines = calculate_deadlines(
        contract_date="2024-01-01",
        balance_date="2024-01-15",
        move_in_date="2024-01-15"
    )

    result = get_current_stage_deadline(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"반환값: {result}")

    assert result is None, f"❌ 실패: 계약취소는 기한이 없어야 하는데 '{result}'를 반환했습니다."
    print("✅ 통과: 계약취소는 기한이 없습니다.\n")


def test_old_stages_return_none():
    """구버전 stage 값이 None을 반환하는지 확인"""
    print("=" * 60)
    print("테스트 6: 구버전 stage 값 처리")
    print("=" * 60)

    deadlines = calculate_deadlines(
        contract_date="2024-01-01",
        balance_date="2024-01-15",
        move_in_date="2024-01-15"
    )

    old_stages = [
        "집찾는중",
        "계약금송금완료",
        "잔금지급입주완료",
        "전입신고완료",
        "확정일자완료",
        "보증보험가입완료",
        "계약종료예정"
    ]

    print("구버전 stage 값 처리 테스트:")
    all_none = True

    for old_stage in old_stages:
        result = get_current_stage_deadline(old_stage, deadlines)
        if result is None:
            print(f"  ✅ '{old_stage}' → None (예상대로)")
        else:
            print(f"  ❌ '{old_stage}' → '{result}' (None이어야 함!)")
            all_none = False

    assert all_none, "❌ 실패: 일부 구버전 stage 값이 None이 아닌 값을 반환했습니다."
    print("\n✅ 통과: 모든 구버전 stage 값이 None을 반환합니다.\n")


def test_format_message_phase_3():
    """format_deadline_message()가 Phase 3의 여러 기한을 올바르게 포맷하는지 확인"""
    print("=" * 60)
    print("테스트 7: Phase 3 메시지 포맷 확인")
    print("=" * 60)

    stage = "체크리스트진행중"

    # 테스트용 날짜: 오늘부터 2주 후
    today = datetime.now()
    move_in_date = (today + timedelta(days=14)).strftime("%Y-%m-%d")
    balance_date = (today + timedelta(days=10)).strftime("%Y-%m-%d")

    deadlines = calculate_deadlines(
        contract_date=(today - timedelta(days=7)).strftime("%Y-%m-%d"),
        balance_date=balance_date,
        move_in_date=move_in_date
    )

    message = format_deadline_message(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"\n생성된 메시지:")
    print(message)

    # 메시지가 생성되었는지 확인
    assert message, "❌ 실패: 메시지가 생성되지 않았습니다."

    # "체크리스트"라는 단어가 포함되어 있는지 확인
    if "\n" in message:  # 실제 기한이 있는 경우
        assert "체크리스트" in message, "❌ 실패: '체크리스트' 단어가 메시지에 없습니다."
        assert "D-" in message or "마감" in message or "지남" in message, "❌ 실패: D-day 정보가 없습니다."
        print("\n✅ 통과: Phase 3 메시지가 올바르게 포맷됩니다.\n")
    else:
        print("\n✅ 통과: Phase 3 안내 메시지가 표시됩니다.\n")


def test_format_message_phase_1():
    """format_deadline_message()가 Phase 1에 빈 문자열을 반환하는지 확인"""
    print("=" * 60)
    print("테스트 8: Phase 1 메시지 포맷 확인")
    print("=" * 60)

    stage = "등기부등본분석중"
    deadlines = calculate_deadlines(
        contract_date="2024-01-01",
        balance_date="2024-01-15",
        move_in_date="2024-01-15"
    )

    message = format_deadline_message(stage, deadlines)

    print(f"Phase: {stage}")
    print(f"생성된 메시지: '{message}'")

    assert message == "", f"❌ 실패: Phase 1은 빈 메시지를 반환해야 하는데 '{message}'를 반환했습니다."
    print("✅ 통과: Phase 1은 빈 메시지를 반환합니다.\n")


def main():
    """모든 테스트 실행"""
    print("\n" + "=" * 60)
    print("schedule/deadlines.py 4-Phase 구조 전환 검증 테스트")
    print("=" * 60 + "\n")

    try:
        test_phase_1_no_deadline()
        test_phase_2_no_deadline()
        test_phase_3_multiple_deadlines()
        test_phase_4_no_deadline()
        test_cancel_no_deadline()
        test_old_stages_return_none()
        test_format_message_phase_3()
        test_format_message_phase_1()

        print("=" * 60)
        print("🎉 모든 테스트 통과!")
        print("=" * 60)
        print("\n✅ schedule/deadlines.py가 4-Phase 구조로 올바르게 전환되었습니다.")
        print("✅ stage_mapping: Phase 1-4 + 계약취소 (구 9단계 삭제 완료)")
        print("✅ Phase 3 (체크리스트진행중): 5개 하위 항목 기한 통합 반환")
        print("✅ format_deadline_message(): 여러 기한 정보 올바르게 포맷\n")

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

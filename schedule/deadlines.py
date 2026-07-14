# [SCHEDULE] A담당. F-10 기한 계산 (규칙 기반, LLM 미사용)
# B의 get_guide()가 이 모듈을 import하므로 A가 Day 3 오전까지 먼저 완성해야 함

from datetime import datetime, timedelta
from typing import Dict, Optional


def calculate_deadlines(
    contract_date: Optional[str] = None,
    balance_date: Optional[str] = None,
    move_in_date: Optional[str] = None
) -> Dict[str, str]:
    """
    계약 단계별 기한을 계산합니다 (F-10).

    Args:
        contract_date: 계약 체결일 (YYYY-MM-DD)
        balance_date: 잔금 지급일 (YYYY-MM-DD)
        move_in_date: 실제 입주일 (YYYY-MM-DD)

    Returns:
        {
            "전입신고": "2024-01-15 (입주 후 14일 이내 권장, 공식 확인 필요)",
            "확정일자": "2024-01-15 (전입신고와 같은 날 권장, 공식 확인 필요)",
            "보증보험가입": "2024-01-10 (잔금 전까지 권장, 공식 확인 필요)",
            "계약종료": "2025-01-01 (계약서 확인 필요)",
            "notice": "⚠️ 모든 일정은 참고용이며, 반드시 공식 기관에 확인하세요."
        }

    Notes:
        - 전입신고: move_in_date 기준 14일 이내 참고 안내
        - move_in_date가 없으면 "입주일을 입력해주세요" 안내
        - 확정일자: 전입신고와 같은 날 권장
        - 보증보험가입: balance_date 이전 권장
        - 계약종료: 계산 불가 (계약서 명시 내용 확인 필요)
    """
    result = {}

    # 공통 안내 메시지
    result["notice"] = "⚠️ 모든 일정은 참고용이며, 반드시 공식 기관에 확인하세요."

    # 1. 전입신고 (실제 입주일 기준 14일 이내 권장)
    if move_in_date:
        try:
            move_in_dt = datetime.strptime(move_in_date, "%Y-%m-%d")
            registration_deadline = move_in_dt + timedelta(days=14)
            result["전입신고"] = (
                f"{registration_deadline.strftime('%Y-%m-%d')} "
                f"(입주 후 14일 이내 권장, 공식 확인 필요)"
            )
        except ValueError:
            result["전입신고"] = "입주일 형식 오류 (YYYY-MM-DD 형식 필요)"
    else:
        result["전입신고"] = "입주일을 입력해주세요 (입주 후 14일 이내 권장)"

    # 2. 확정일자 (전입신고와 같은 날 권장)
    if move_in_date:
        try:
            move_in_dt = datetime.strptime(move_in_date, "%Y-%m-%d")
            confirmed_date_deadline = move_in_dt + timedelta(days=14)
            result["확정일자"] = (
                f"{confirmed_date_deadline.strftime('%Y-%m-%d')} "
                f"(전입신고와 같은 날 권장, 공식 확인 필요)"
            )
        except ValueError:
            result["확정일자"] = "입주일 형식 오류 (YYYY-MM-DD 형식 필요)"
    else:
        result["확정일자"] = "입주일을 입력해주세요 (전입신고와 같은 날 권장)"

    # 3. 보증보험가입 (잔금 지급일 이전 권장)
    if balance_date:
        try:
            balance_dt = datetime.strptime(balance_date, "%Y-%m-%d")
            # 잔금일 3일 전을 권장 기한으로 설정
            insurance_deadline = balance_dt - timedelta(days=3)
            result["보증보험가입"] = (
                f"{insurance_deadline.strftime('%Y-%m-%d')} "
                f"(잔금 전까지 권장, 공식 확인 필요)"
            )
        except ValueError:
            result["보증보험가입"] = "잔금일 형식 오류 (YYYY-MM-DD 형식 필요)"
    else:
        result["보증보험가입"] = "잔금일을 입력해주세요 (잔금 전까지 권장)"

    # 4. 계약종료 (계약서에 명시된 내용 확인 필요, 자동 계산 불가)
    result["계약종료"] = "계약서에서 계약 종료일을 확인하세요"

    return result


def get_current_stage_deadline(
    stage: str,
    deadlines: Dict[str, str]
) -> Optional[str]:
    """
    현재 단계에 해당하는 D-day 기한을 반환합니다.

    Args:
        stage: 현재 계약 단계 (VALID_STAGES 중 하나)
        deadlines: calculate_deadlines()의 반환값

    Returns:
        해당 단계의 기한 문자열 또는 None
    """
    # 단계별 매핑
    stage_mapping = {
        "집찾는중": None,
        "계약서검토": None,
        "계약취소": None,
        "계약금송금완료": deadlines.get("보증보험가입"),
        "잔금지급입주완료": deadlines.get("전입신고"),
        "전입신고완료": deadlines.get("확정일자"),
        "확정일자완료": None,
        "보증보험가입완료": None,
        "계약종료예정": deadlines.get("계약종료")
    }

    return stage_mapping.get(stage)


def calculate_d_day(target_date_str: str) -> Optional[int]:
    """
    목표 날짜까지 남은 일수를 계산합니다.

    Args:
        target_date_str: 목표 날짜가 포함된 문자열 (예: "2024-01-15 (입주 후 14일 이내)")

    Returns:
        남은 일수 (양수: 남음, 음수: 지남, 0: 오늘) 또는 None (파싱 실패 시)
    """
    try:
        # 날짜 부분만 추출 (YYYY-MM-DD)
        date_part = target_date_str.split()[0]
        target_date = datetime.strptime(date_part, "%Y-%m-%d")
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        delta = (target_date - today).days
        return delta
    except (ValueError, IndexError):
        return None


def format_deadline_message(stage: str, deadlines: Dict[str, str]) -> str:
    """
    현재 단계에 맞는 기한 안내 메시지를 생성합니다.

    Args:
        stage: 현재 계약 단계
        deadlines: calculate_deadlines()의 반환값

    Returns:
        사용자에게 보여줄 기한 안내 메시지
    """
    deadline = get_current_stage_deadline(stage, deadlines)

    if not deadline:
        return ""

    d_day = calculate_d_day(deadline)

    if d_day is None:
        return f"📅 다음 단계 기한: {deadline}"

    if d_day > 0:
        return f"📅 다음 단계 기한: {deadline}\n⏰ D-{d_day}"
    elif d_day == 0:
        return f"📅 다음 단계 기한: {deadline}\n⚠️ 오늘이 마감일입니다!"
    else:
        return f"📅 다음 단계 기한: {deadline}\n⚠️ 기한이 {abs(d_day)}일 지났습니다!"


# ============================================
# 테스트용 헬퍼 함수 (개발 단계에서만 사용)
# ============================================

if __name__ == "__main__":
    print("=" * 60)
    print("기한 계산 테스트")
    print("=" * 60)

    # 테스트 데이터
    test_contract_date = "2024-01-01"
    test_balance_date = "2024-01-15"
    test_move_in_date = "2024-01-15"

    # 1. 기한 계산
    deadlines = calculate_deadlines(
        contract_date=test_contract_date,
        balance_date=test_balance_date,
        move_in_date=test_move_in_date
    )

    print("\n[ 계산된 기한 목록 ]")
    for key, value in deadlines.items():
        print(f"  {key}: {value}")

    # 2. 단계별 기한 확인
    test_stage = "잔금지급입주완료"
    print(f"\n[ 현재 단계: {test_stage} ]")
    current_deadline = get_current_stage_deadline(test_stage, deadlines)
    print(f"  다음 기한: {current_deadline}")

    # 3. D-day 계산
    if current_deadline:
        d_day = calculate_d_day(current_deadline)
        print(f"  D-day: {d_day}일")

    # 4. 포맷된 메시지
    message = format_deadline_message(test_stage, deadlines)
    print(f"\n[ 사용자 안내 메시지 ]")
    print(message)

    # 5. move_in_date 없는 경우 테스트
    print("\n" + "=" * 60)
    print("입주일 없는 경우 테스트")
    print("=" * 60)
    deadlines_no_move_in = calculate_deadlines(
        contract_date=test_contract_date,
        balance_date=test_balance_date,
        move_in_date=None
    )
    print("\n[ 계산된 기한 목록 ]")
    for key, value in deadlines_no_move_in.items():
        print(f"  {key}: {value}")

    print("\n" + "=" * 60)

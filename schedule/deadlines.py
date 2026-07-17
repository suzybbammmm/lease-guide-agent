# [SCHEDULE] A담당. F-10 기한 계산 (규칙 기반, LLM 미사용)
# v2: 9단계 → 4-Phase 구조로 전환, stage_mapping 재작성

from datetime import datetime, timedelta
from typing import Dict, Optional


def calculate_deadlines(
    contract_date: Optional[str] = None,
    balance_date: Optional[str] = None,
    move_in_date: Optional[str] = None,
    contract_end_date: Optional[str] = None
) -> Dict[str, str]:
    """
    계약 단계별 기한을 계산합니다 (F-10).

    Args:
        contract_date: 계약 체결일 (YYYY-MM-DD)
        balance_date: 잔금 지급일 (YYYY-MM-DD)
        move_in_date: 실제 입주일 (YYYY-MM-DD)
        contract_end_date: 계약 종료일 (YYYY-MM-DD)

    Returns:
        {
            "잔금송금": "2026-09-15",
            "입주일자": "2026-09-15",
            "전입신고": "2026-09-29 (입주 후 14일 이내)",
            "확정일자": "2026-09-29 (전입신고와 같은 날 권장)",
            "임대차계약신고": "2026-10-15 (계약일로부터 30일 이내)",
            "보증보험가입": "2026-09-12 (잔금 전까지)",
            "계약갱신일": "2028-09-15",
            "notice": "⚠️ 모든 일정은 참고용이며, 반드시 공식 기관에 확인하세요."
        }
    """
    result = {}

    # 공통 안내 메시지
    result["notice"] = "⚠️ 모든 일정은 참고용이며, 반드시 공식 기관에 확인하세요."

    # 1. 잔금송금 (계약서에서 추출한 날짜 그대로 표시)
    if balance_date:
        try:
            balance_dt = datetime.strptime(balance_date, "%Y-%m-%d")
            result["잔금송금"] = balance_dt.strftime('%Y-%m-%d')
        except ValueError:
            result["잔금송금"] = "확인 필요"
    else:
        result["잔금송금"] = "확인 필요"

    # 2. 입주일자 (계약서에서 추출한 날짜 그대로 표시)
    if move_in_date:
        try:
            move_in_dt = datetime.strptime(move_in_date, "%Y-%m-%d")
            result["입주일자"] = move_in_dt.strftime('%Y-%m-%d')
        except ValueError:
            result["입주일자"] = "확인 필요"
    else:
        result["입주일자"] = "확인 필요"

    # 3. 전입신고 (실제 입주일 기준 14일 이내)
    if move_in_date:
        try:
            move_in_dt = datetime.strptime(move_in_date, "%Y-%m-%d")
            registration_deadline = move_in_dt + timedelta(days=14)
            result["전입신고"] = registration_deadline.strftime('%Y-%m-%d')
        except ValueError:
            result["전입신고"] = "확인 필요"
    else:
        result["전입신고"] = "확인 필요"

    # 4. 확정일자 (전입신고와 같은 날 권장, 입주 후 15일)
    if move_in_date:
        try:
            move_in_dt = datetime.strptime(move_in_date, "%Y-%m-%d")
            confirmed_date_deadline = move_in_dt + timedelta(days=15)
            result["확정일자"] = confirmed_date_deadline.strftime('%Y-%m-%d')
        except ValueError:
            result["확정일자"] = "확인 필요"
    else:
        result["확정일자"] = "확인 필요"

    # 5. 임대차계약신고 (계약일로부터 30일 이내)
    if contract_date:
        try:
            contract_dt = datetime.strptime(contract_date, "%Y-%m-%d")
            contract_report_deadline = contract_dt + timedelta(days=30)
            result["임대차계약신고"] = contract_report_deadline.strftime('%Y-%m-%d')
        except ValueError:
            result["임대차계약신고"] = "확인 필요"
    else:
        result["임대차계약신고"] = "확인 필요"

    # 6. 보증보험가입 (잔금일 3일 전)
    if balance_date:
        try:
            balance_dt = datetime.strptime(balance_date, "%Y-%m-%d")
            insurance_deadline = balance_dt - timedelta(days=3)
            result["보증보험가입"] = insurance_deadline.strftime('%Y-%m-%d')
        except ValueError:
            result["보증보험가입"] = "확인 필요"
    else:
        result["보증보험가입"] = "확인 필요"

    # 7. 계약갱신일 (계약 종료일, 계약서에서 추출)
    if contract_end_date:
        try:
            end_dt = datetime.strptime(contract_end_date, "%Y-%m-%d")
            result["계약갱신일"] = end_dt.strftime('%Y-%m-%d')
        except ValueError:
            result["계약갱신일"] = "확인 필요"
    else:
        result["계약갱신일"] = "확인 필요"

    return result


def get_current_stage_deadline(
    stage: str,
    deadlines: Dict[str, str]
) -> Optional[str]:
    """
    현재 Phase에 해당하는 D-day 기한을 반환합니다 (4-Phase 구조).

    Args:
        stage: 현재 계약 Phase (VALID_STAGES 중 하나)
        deadlines: calculate_deadlines()의 반환값

    Returns:
        해당 Phase의 기한 문자열 또는 None

    Notes:
        - "체크리스트진행중" Phase는 5개 하위 체크항목(계약금송금, 잔금지급, 전입신고,
          확정일자, 보증보험가입)을 모두 포함하며, 모든 관련 기한을 하나의 문자열로 반환
    """
    # Phase별 매핑 (4-Phase 구조)
    stage_mapping = {
        "등기부등본분석중": None,  # Phase 1: 분석만 수행, 기한 없음
        "계약서검토중": None,       # Phase 2: 검토만 수행, 기한 없음
        "리포트추출중": None,       # Phase 4: 리포트 생성, 기한 없음
        "계약취소": None            # 전역 액션, 기한 없음
    }

    # Phase 3 "체크리스트진행중" 특별 처리: 5개 하위 체크항목의 모든 기한을 통합 반환
    if stage == "체크리스트진행중":
        checklist_deadlines = []

        # 1. 보증보험가입 (잔금 전까지)
        if "보증보험가입" in deadlines:
            checklist_deadlines.append(f"보증보험가입: {deadlines['보증보험가입']}")

        # 2. 잔금지급 (계약서 명시일)
        # calculate_deadlines()에는 없지만 필요시 추가 가능

        # 3. 전입신고 (입주 후 14일 이내)
        if "전입신고" in deadlines:
            checklist_deadlines.append(f"전입신고: {deadlines['전입신고']}")

        # 4. 확정일자 (전입신고와 같은 날 권장)
        if "확정일자" in deadlines:
            checklist_deadlines.append(f"확정일자: {deadlines['확정일자']}")

        # 모든 체크리스트 기한을 하나의 문자열로 통합
        if checklist_deadlines:
            return "\n".join(checklist_deadlines)
        else:
            return "입주일과 잔금일을 입력하면 체크리스트 기한이 표시됩니다"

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
    현재 Phase에 맞는 기한 안내 메시지를 생성합니다 (4-Phase 구조).

    Args:
        stage: 현재 계약 Phase
        deadlines: calculate_deadlines()의 반환값

    Returns:
        사용자에게 보여줄 기한 안내 메시지

    Notes:
        - "체크리스트진행중" Phase는 여러 체크항목의 기한을 모두 표시하며,
          각 항목별로 D-day를 계산하여 함께 표시
    """
    deadline = get_current_stage_deadline(stage, deadlines)

    if not deadline:
        return ""

    # "체크리스트진행중" Phase는 여러 줄의 기한 정보를 포함하므로 특별 처리
    if stage == "체크리스트진행중" and "\n" in deadline:
        deadline_lines = deadline.split("\n")
        formatted_lines = ["📅 계약 진행 체크리스트 기한:"]

        for line in deadline_lines:
            # 각 줄 형식: "항목명: 2026-07-22 (설명)"
            # ":" 뒤의 날짜 부분만 추출하여 D-day 계산
            if ":" in line:
                date_part = line.split(":", 1)[1].strip()  # "2026-07-22 (설명)"
                d_day = calculate_d_day(date_part)
            else:
                d_day = calculate_d_day(line)

            if d_day is not None:
                if d_day > 0:
                    formatted_lines.append(f"  • {line} (D-{d_day})")
                elif d_day == 0:
                    formatted_lines.append(f"  • {line} ⚠️ 오늘 마감!")
                else:
                    formatted_lines.append(f"  • {line} ⚠️ {abs(d_day)}일 지남")
            else:
                formatted_lines.append(f"  • {line}")

        return "\n".join(formatted_lines)

    # 단일 기한 정보 처리 (Phase 1, 2, 4 및 계약취소)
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

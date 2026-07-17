# [BUILDING/REPORT] B 담당 신규 모듈 (CLAUDE.md v3 - Day2 반영).
#
# 주소 문자열 하나로:
#   1) 건축HUB 건축물대장정보 서비스 -> 위반건축물 여부·주용도
#   2) building/market_service.py의 fetch_recent_market_price() -> 최근 실거래가 (분리됨)
#   3) agent/nodes.py의 calculate_risk_ratio() -> 근저당 비율
# 를 조합해 종합 위험도를 산출한다.
#
# 종합 위험도 표기는 기존 analyze_risk와 동일하게 "안전"/"주의"/"위험" 3단계를 그대로 쓴다.
# (CLAUDE.md 규칙: 새 등급 체계를 임의로 만들지 않는다)
#
# 주소 -> 법정동코드/지번 변환(_resolve_address_code)과 실거래가 조회는
# building/market_service.py로 이전했다. 이 파일은 그 결과를 재사용한다.
#
# 주소로 매칭되지 않는 경우(코드 조회 실패, 대장/실거래 조회 결과 없음)는 해당 항목만
# "확인 어려움"으로 처리하고, 나머지 항목만으로 종합 위험도를 판정한다.

import logging
import os
from typing import Optional, TypedDict
from urllib.parse import quote

import requests

from agent.nodes import calculate_risk_ratio
from building.market_service import fetch_recent_market_price
from building.address_parser import get_legal_dong_code_from_address, extract_jibun_from_address

logger = logging.getLogger(__name__)

UNKNOWN = "확인 어려움"
API_TIMEOUT = 5  # seconds

BUILDING_HUB_API_KEY = os.getenv("BUILDING_HUB_API_KEY")

BUILDING_LEDGER_API_URL = "https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo"


class BuildingLedgerResult(TypedDict):
    status: str  # "정상" | "위반건축물" | UNKNOWN (하위 호환용, 그대로 유지)
    is_violation_building: Optional[bool]  # 위반건축물 여부. 조회 불가 시 None
    usage_type: Optional[str]  # 주용도코드명 (예: "공동주택"). 조회 불가 시 None
    detail: Optional[str]


class OverallRiskResult(TypedDict):
    overall_risk: str  # "안전" | "주의" | "위험"
    mortgage_ratio: Optional[float]
    violation_status: str
    trade_price_status: str
    recent_price: Optional[float]
    unavailable_items: list
    details: list


def get_building_violation_status(address: str) -> BuildingLedgerResult:
    """
    건축HUB 건축물대장정보서비스(getBrTitleInfo)를 호출해 위반건축물 여부·주용도를 조회한다.
    주소 매칭 실패, API 키 미설정, 호출 실패, 대장 정보 없음(신축 등)은 모두 UNKNOWN 처리하며
    이때 is_violation_building/usage_type은 None을 반환한다.
    """
    # CSV 기반 법정동코드 검색
    legal_code = get_legal_dong_code_from_address(address)
    if legal_code is None:
        return BuildingLedgerResult(
            status=UNKNOWN, is_violation_building=None, usage_type=None,
            detail="주소로 건축물대장을 찾을 수 없습니다.",
        )

    # 지번 추출
    bun, ji = extract_jibun_from_address(address)

    if not BUILDING_HUB_API_KEY:
        logger.warning("BUILDING_HUB_API_KEY 미설정 - 위반건축물 조회를 건너뜁니다.")
        return BuildingLedgerResult(
            status=UNKNOWN, is_violation_building=None, usage_type=None,
            detail="건축물대장 API 키가 설정되지 않았습니다.",
        )

    # 건축물대장 API 파라미터 구성
    # sigunguCd: 시군구코드 (법정동코드 앞 5자리)
    # bjdongCd: 법정동코드 (법정동코드 뒤 5자리)
    # platGbCd: 대지(0)/산(1) 구분 (기본값: 0)
    # 공공데이터포털 API는 인증키를 URL 인코딩해서 전달
    encoded_key = quote(BUILDING_HUB_API_KEY, safe='')

    url = (
        f"{BUILDING_LEDGER_API_URL}"
        f"?serviceKey={encoded_key}"
        f"&sigunguCd={legal_code['lawd_cd']}"
        f"&bjdongCd={legal_code['legal_dong_cd'][5:]}"
        f"&platGbCd=0"
        f"&bun={bun}"
        f"&ji={ji}"
        f"&pageNo=1"
        f"&numOfRows=1"
    )

    try:
        response = requests.get(url, timeout=API_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("건축물대장 API 호출 실패: %s", exc)
        return BuildingLedgerResult(
            status=UNKNOWN, is_violation_building=None, usage_type=None,
            detail="건축물대장 조회 중 오류가 발생했습니다.",
        )

    try:
        body = payload["response"]["body"]
        items = body.get("items") or {}
        item_list = items.get("item") if isinstance(items, dict) else items
    except (KeyError, TypeError):
        return BuildingLedgerResult(
            status=UNKNOWN, is_violation_building=None, usage_type=None,
            detail="건축물대장 응답 형식을 해석할 수 없습니다.",
        )

    if not item_list:
        return BuildingLedgerResult(
            status=UNKNOWN, is_violation_building=None, usage_type=None,
            detail="건축물대장 정보가 없습니다. (신축 등)",
        )

    item = item_list[0] if isinstance(item_list, list) else item_list
    violation_flag = (item.get("violationStatus") or item.get("違反建築物與否") or "").strip()
    is_violation_building = violation_flag == "위반"

    # 주용도코드명: getBrTitleInfo 응답 필드명은 mainPurpsCdNm
    usage_type = (item.get("mainPurpsCdNm") or "").strip() or None

    if is_violation_building:
        return BuildingLedgerResult(
            status="위반건축물", is_violation_building=True, usage_type=usage_type,
            detail="건축물대장상 위반건축물로 등재되어 있습니다.",
        )

    return BuildingLedgerResult(
        status="정상", is_violation_building=False, usage_type=usage_type,
        detail="건축물대장상 위반건축물 이력이 없습니다.",
    )


def calculate_overall_risk(
    address: str,
    max_claim_amount: float,
    deposit_amount: float = 0.0,
) -> OverallRiskResult:
    """
    건축물대장(위반건축물 여부) + 실거래가 + 위험 비율(calculate_risk_ratio)을 조합해
    종합 위험도를 "안전"/"주의"/"위험" 3단계로 반환한다.

    실거래가는 여기서 fetch_recent_market_price()로 직접 조회한다(사용자 입력 시세를
    받지 않음, CLAUDE.md v3). deposit_amount(전세보증금)는 Phase1 단계(등기부등본만
    분석된 상태)에서는 아직 알 수 없으므로 기본값 0.0으로 두면 위험비율이 근저당
    비율만 반영하게 되고, 계약서 검토가 끝난 뒤에는 실제 보증금을 전달해 재계산한다.

    항목별 판정:
      - 위험 비율: calculate_risk_ratio() 결과가 80% 이상이면 위험, 50% 이상이면 주의,
        그 외 안전. None이면(실거래가 조회 실패) 해당 항목은 종합 판정에서 제외.
      - 위반건축물: "위반건축물"이면 위험, "정상"이면 안전. UNKNOWN이면 제외.
      - 실거래가: 조회 성공 시 자체적으로는 위험도를 매기지 않고 참고 정보로만 제공한다
        (위험 비율 계산에 이미 반영되는 지표이므로 중복 판정하지 않음).

    주소로 항목을 찾을 수 없는 경우(신축 빌라 등) 해당 항목만 "확인 어려움"으로 표시하고,
    나머지 확인 가능한 항목만으로 종합 위험도를 판정한다. 모든 항목이 확인 불가능하면
    종합 위험도도 "확인 어려움"을 반환한다.
    """
    details = []
    unavailable_items = []
    item_risk_levels = []

    market_result = fetch_recent_market_price(address)
    market_price = market_result["market_price"] if market_result else None

    mortgage_ratio = calculate_risk_ratio(
        deposit_amount=deposit_amount,
        max_claim_amount=max_claim_amount,
        market_price=market_price,
    )

    if mortgage_ratio is None:
        unavailable_items.append("위험 비율")
        details.append("실거래가를 조회하지 못해 위험 비율을 계산하지 못했습니다. 근저당·압류 존재 여부만 참고하세요.")
    else:
        if mortgage_ratio >= 80:
            item_risk_levels.append("위험")
        elif mortgage_ratio >= 50:
            item_risk_levels.append("주의")
        else:
            item_risk_levels.append("안전")
        details.append(f"위험 비율: {mortgage_ratio:.1f}%")

    ledger_result = get_building_violation_status(address)
    if ledger_result["status"] == UNKNOWN:
        unavailable_items.append("위반건축물 여부")
    else:
        item_risk_levels.append("위험" if ledger_result["status"] == "위반건축물" else "안전")
    details.append(f"위반건축물 여부: {ledger_result['status']} ({ledger_result['detail']})")

    if market_result is None:
        trade_price_status = UNKNOWN
        recent_price = None
        unavailable_items.append("최근 실거래가")
        details.append(f"최근 실거래가: {UNKNOWN} (최근 매매 실거래가를 조회할 수 없습니다)")
    else:
        trade_price_status = "조회됨"
        recent_price = market_result["market_price"]
        details.append(
            f"최근 실거래가: 조회됨 "
            f"({market_result['transaction_date']} 기준 {recent_price:,.0f}만원)"
        )

    if not item_risk_levels:
        overall_risk = UNKNOWN
    elif "위험" in item_risk_levels:
        overall_risk = "위험"
    elif "주의" in item_risk_levels:
        overall_risk = "주의"
    else:
        overall_risk = "안전"

    return OverallRiskResult(
        overall_risk=overall_risk,
        mortgage_ratio=mortgage_ratio,
        violation_status=ledger_result["status"],
        trade_price_status=trade_price_status,
        recent_price=recent_price,
        unavailable_items=unavailable_items,
        details=details,
    )

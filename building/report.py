# [BUILDING/REPORT] B 담당 신규 모듈 (CLAUDE.md v2 - 4단계 Phase 개편, 우선순위 4번).
#
# 주소 문자열 하나로:
#   1) 건축HUB 건축물대장정보 서비스 -> 위반건축물 여부
#   2) 국토교통부 실거래가 공개시스템 -> 최근 실거래가
#   3) agent/nodes.py의 calculate_risk_ratio() -> 근저당 비율
# 를 조합해 종합 위험도를 산출한다.
#
# 종합 위험도 표기는 기존 analyze_risk와 동일하게 "안전"/"주의"/"위험" 3단계를 그대로 쓴다.
# (CLAUDE.md 규칙: 새 등급 체계를 임의로 만들지 않는다)
#
# 주소 -> 법정동코드/지번 변환은 도로명주소 API(juso.go.kr)에 위임한다. 신축 빌라 등
# 주소로 매칭되지 않는 경우(코드 조회 실패, 대장/실거래 조회 결과 없음)는 해당 항목만
# "확인 어려움"으로 처리하고, 나머지 항목만으로 종합 위험도를 판정한다.

import logging
import os
from typing import Optional, TypedDict

import requests

from agent.nodes import calculate_risk_ratio

logger = logging.getLogger(__name__)

UNKNOWN = "확인 어려움"
API_TIMEOUT = 5  # seconds

JUSO_API_KEY = os.getenv("JUSO_API_KEY")
BUILDING_HUB_API_KEY = os.getenv("BUILDING_HUB_API_KEY")
REAL_ESTATE_API_KEY = os.getenv("REAL_ESTATE_API_KEY")

JUSO_API_URL = "https://business.juso.go.kr/addrlink/addrLinkApi.do"
BUILDING_LEDGER_API_URL = "https://apis.data.go.kr/1613000/BldRgstHubService/getBrTitleInfo"
REAL_ESTATE_TRADE_API_URL = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
)


class AddressCode(TypedDict):
    sigungu_cd: str  # 시군구코드 5자리 (실거래가 API의 LAWD_CD)
    bjdong_cd: str  # 법정동코드 5자리
    bun: str  # 지번 본번 4자리
    ji: str  # 지번 부번 4자리
    plat_gb_cd: str  # 대지(0)/산(1) 구분


class BuildingLedgerResult(TypedDict):
    status: str  # "정상" | "위반건축물" | UNKNOWN
    detail: Optional[str]


class TradePriceResult(TypedDict):
    status: str  # "조회됨" | UNKNOWN
    recent_price: Optional[float]  # 만원 단위
    detail: Optional[str]


class OverallRiskResult(TypedDict):
    overall_risk: str  # "안전" | "주의" | "위험"
    mortgage_ratio: Optional[float]
    violation_status: str
    trade_price_status: str
    recent_price: Optional[float]
    unavailable_items: list
    details: list


def _resolve_address_code(address: str) -> Optional[AddressCode]:
    """
    주소 문자열을 건축HUB/실거래가 API가 요구하는 법정동코드·지번으로 변환한다.
    도로명주소 API(juso.go.kr) 조회 결과가 없거나(예: 신축 빌라, 미등록 주소) API 키가
    없으면 None을 반환해 상위 함수가 "확인 어려움"으로 처리하도록 한다.
    """
    if not address or not address.strip():
        return None

    if not JUSO_API_KEY:
        logger.warning("JUSO_API_KEY 미설정 - 주소 코드 변환을 건너뜁니다.")
        return None

    params = {
        "confmKey": JUSO_API_KEY,
        "currentPage": 1,
        "countPerPage": 1,
        "keyword": address,
        "resultType": "json",
    }

    try:
        response = requests.get(JUSO_API_URL, params=params, timeout=API_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("주소 코드 변환 API 호출 실패: %s", exc)
        return None

    results = payload.get("results", {})
    if results.get("common", {}).get("errorCode") != "0":
        return None

    juso_list = results.get("juso") or []
    if not juso_list:
        return None

    juso = juso_list[0]
    adm_cd = juso.get("admCd")  # 법정동코드 10자리
    bun = juso.get("lnbrMnnm")  # 지번 본번
    ji = juso.get("lnbrSlno")  # 지번 부번
    plat_gb_cd = juso.get("mtYn")  # 0: 대지, 1: 산

    if not adm_cd or bun is None:
        return None

    return AddressCode(
        sigungu_cd=adm_cd[:5],
        bjdong_cd=adm_cd[5:10],
        bun=bun.zfill(4),
        ji=(ji or "0").zfill(4),
        plat_gb_cd=plat_gb_cd or "0",
    )


def get_building_violation_status(address: str) -> BuildingLedgerResult:
    """
    건축HUB 건축물대장정보서비스(getBrTitleInfo)를 호출해 위반건축물 여부를 조회한다.
    주소 매칭 실패, API 키 미설정, 호출 실패, 대장 정보 없음(신축 등)은 모두 UNKNOWN 처리.
    """
    code = _resolve_address_code(address)
    if code is None:
        return BuildingLedgerResult(status=UNKNOWN, detail="주소로 건축물대장을 찾을 수 없습니다.")

    if not BUILDING_HUB_API_KEY:
        logger.warning("BUILDING_HUB_API_KEY 미설정 - 위반건축물 조회를 건너뜁니다.")
        return BuildingLedgerResult(status=UNKNOWN, detail="건축물대장 API 키가 설정되지 않았습니다.")

    params = {
        "serviceKey": BUILDING_HUB_API_KEY,
        "sigunguCd": code["sigungu_cd"],
        "bjdongCd": code["bjdong_cd"],
        "platGbCd": code["plat_gb_cd"],
        "bun": code["bun"],
        "ji": code["ji"],
        "_type": "json",
        "numOfRows": 1,
        "pageNo": 1,
    }

    try:
        response = requests.get(BUILDING_LEDGER_API_URL, params=params, timeout=API_TIMEOUT)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        logger.warning("건축물대장 API 호출 실패: %s", exc)
        return BuildingLedgerResult(status=UNKNOWN, detail="건축물대장 조회 중 오류가 발생했습니다.")

    try:
        body = payload["response"]["body"]
        items = body.get("items") or {}
        item_list = items.get("item") if isinstance(items, dict) else items
    except (KeyError, TypeError):
        return BuildingLedgerResult(status=UNKNOWN, detail="건축물대장 응답 형식을 해석할 수 없습니다.")

    if not item_list:
        return BuildingLedgerResult(status=UNKNOWN, detail="건축물대장 정보가 없습니다. (신축 등)")

    item = item_list[0] if isinstance(item_list, list) else item_list
    violation_flag = (item.get("violationStatus") or item.get("違反建築物與否") or "").strip()

    if violation_flag == "위반":
        return BuildingLedgerResult(status="위반건축물", detail="건축물대장상 위반건축물로 등재되어 있습니다.")

    return BuildingLedgerResult(status="정상", detail="건축물대장상 위반건축물 이력이 없습니다.")


def get_recent_transaction_price(address: str) -> TradePriceResult:
    """
    국토교통부 실거래가 공개시스템(RTMSDataSvcAptTradeDev)을 호출해 최근 실거래가를 조회한다.
    최근 3개월을 순서대로 조회해 가장 가까운 달의 거래를 사용한다.
    주소 매칭 실패, API 키 미설정, 호출 실패, 거래 없음(신축 빌라 등)은 모두 UNKNOWN 처리.
    """
    from datetime import datetime

    code = _resolve_address_code(address)
    if code is None:
        return TradePriceResult(status=UNKNOWN, recent_price=None, detail="주소로 지역코드를 찾을 수 없습니다.")

    if not REAL_ESTATE_API_KEY:
        logger.warning("REAL_ESTATE_API_KEY 미설정 - 실거래가 조회를 건너뜁니다.")
        return TradePriceResult(status=UNKNOWN, recent_price=None, detail="실거래가 API 키가 설정되지 않았습니다.")

    now = datetime.now()

    for months_ago in range(3):
        total_month = (now.year * 12 + (now.month - 1)) - months_ago
        target_year, target_month = divmod(total_month, 12)
        target_month += 1
        deal_ymd = f"{target_year:04d}{target_month:02d}"
        params = {
            "serviceKey": REAL_ESTATE_API_KEY,
            "LAWD_CD": code["sigungu_cd"],
            "DEAL_YMD": deal_ymd,
            "_type": "json",
            "numOfRows": 100,
            "pageNo": 1,
        }

        try:
            response = requests.get(REAL_ESTATE_TRADE_API_URL, params=params, timeout=API_TIMEOUT)
            response.raise_for_status()
            payload = response.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("실거래가 API 호출 실패 (%s): %s", deal_ymd, exc)
            continue

        try:
            body = payload["response"]["body"]
            items = body.get("items") or {}
            item_list = items.get("item") if isinstance(items, dict) else items
        except (KeyError, TypeError):
            continue

        if not item_list:
            continue

        if not isinstance(item_list, list):
            item_list = [item_list]

        latest = item_list[0]
        amount_raw = str(latest.get("dealAmount", "")).replace(",", "").strip()
        if not amount_raw:
            continue

        try:
            recent_price = float(amount_raw)
        except ValueError:
            continue

        return TradePriceResult(
            status="조회됨",
            recent_price=recent_price,
            detail=f"{deal_ymd} 기준 최근 실거래가 {recent_price:,.0f}만원",
        )

    return TradePriceResult(status=UNKNOWN, recent_price=None, detail="최근 3개월 내 실거래 내역이 없습니다.")


def calculate_overall_risk(
    address: str,
    max_claim_amount: float,
    market_price: float,
    senior_claim_amount: float = 0.0,
) -> OverallRiskResult:
    """
    건축물대장(위반건축물 여부) + 실거래가 + 근저당 비율(calculate_risk_ratio)을 조합해
    종합 위험도를 "안전"/"주의"/"위험" 3단계로 반환한다.

    항목별 판정:
      - 근저당 비율: calculate_risk_ratio() 결과가 80% 이상이면 위험, 50% 이상이면 주의,
        그 외 안전. None이면(시세 미입력) 해당 항목은 종합 판정에서 제외.
      - 위반건축물: "위반건축물"이면 위험, "정상"이면 안전. UNKNOWN이면 제외.
      - 실거래가: 조회 성공 시 자체적으로는 위험도를 매기지 않고 참고 정보로만 제공한다
        (시세 대비 근저당 비율 계산에 이미 반영되는 지표이므로 중복 판정하지 않음).

    주소로 항목을 찾을 수 없는 경우(신축 빌라 등) 해당 항목만 "확인 어려움"으로 표시하고,
    나머지 확인 가능한 항목만으로 종합 위험도를 판정한다. 모든 항목이 확인 불가능하면
    종합 위험도도 "확인 어려움"을 반환한다.
    """
    details = []
    unavailable_items = []
    item_risk_levels = []

    mortgage_ratio = calculate_risk_ratio(
        max_claim_amount=max_claim_amount,
        market_price=market_price,
        senior_claim_amount=senior_claim_amount,
    )

    if mortgage_ratio is None:
        unavailable_items.append("근저당 비율")
        details.append("시세 정보가 없어 근저당 비율을 계산하지 못했습니다. 근저당·압류 존재 여부만 참고하세요.")
    else:
        if mortgage_ratio >= 80:
            item_risk_levels.append("위험")
        elif mortgage_ratio >= 50:
            item_risk_levels.append("주의")
        else:
            item_risk_levels.append("안전")
        details.append(f"근저당 비율: {mortgage_ratio:.1f}%")

    ledger_result = get_building_violation_status(address)
    if ledger_result["status"] == UNKNOWN:
        unavailable_items.append("위반건축물 여부")
    else:
        item_risk_levels.append("위험" if ledger_result["status"] == "위반건축물" else "안전")
    details.append(f"위반건축물 여부: {ledger_result['status']} ({ledger_result['detail']})")

    trade_result = get_recent_transaction_price(address)
    if trade_result["status"] == UNKNOWN:
        unavailable_items.append("최근 실거래가")
    details.append(f"최근 실거래가: {trade_result['status']} ({trade_result['detail']})")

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
        trade_price_status=trade_result["status"],
        recent_price=trade_result["recent_price"],
        unavailable_items=unavailable_items,
        details=details,
    )

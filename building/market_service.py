# [BUILDING/MARKET_SERVICE] B 담당 신규 모듈 (CLAUDE.md v3 - Day2).
#
# 국토교통부 아파트 매매 실거래가 자료 API를 주소 기준으로 호출해 최근 거래가·거래일을
# 반환한다. 기존 building/report.py의 get_recent_transaction_price()에 있던 로직을
# 이 파일로 분리했다 (주소 코드 변환 로직 _resolve_address_code / AddressCode 포함).
#
# state.py의 market_data 필드 규격을 그대로 따른다:
#   market_data: {market_price, transaction_date} (조회 실패 시 None, 한 번만 조회하고 재사용)

import logging
import os
from datetime import datetime
from typing import Optional, TypedDict

import requests

logger = logging.getLogger(__name__)

UNKNOWN = "확인 어려움"
API_TIMEOUT = 5  # seconds

JUSO_API_KEY = os.getenv("JUSO_API_KEY")
REAL_ESTATE_API_KEY = os.getenv("REAL_ESTATE_API_KEY")

JUSO_API_URL = "https://business.juso.go.kr/addrlink/addrLinkApi.do"
REAL_ESTATE_TRADE_API_URL = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
)

NO_TRADE_HISTORY_MESSAGE = "최근 매매 실거래가를 조회할 수 없습니다"


class AddressCode(TypedDict):
    sigungu_cd: str  # 시군구코드 5자리 (실거래가 API의 LAWD_CD)
    bjdong_cd: str  # 법정동코드 5자리
    bun: str  # 지번 본번 4자리
    ji: str  # 지번 부번 4자리
    plat_gb_cd: str  # 대지(0)/산(1) 구분


class MarketPriceResult(TypedDict):
    market_price: float  # 만원 단위
    transaction_date: str  # 거래 연월 (YYYYMM)


def _resolve_address_code(address: str) -> Optional[AddressCode]:
    """
    주소 문자열을 실거래가 API가 요구하는 법정동코드·지번으로 변환한다.
    도로명주소 API(juso.go.kr) 조회 결과가 없거나(예: 신축 빌라, 미등록 주소) API 키가
    없으면 None을 반환해 상위 함수가 조회 불가로 처리하도록 한다.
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


def fetch_recent_market_price(address: str) -> Optional[MarketPriceResult]:
    """
    국토교통부_아파트 매매 실거래가 자료 API(RTMSDataSvcAptTradeDev)를 주소 기준으로
    호출해 최근 거래가(market_price, 만원 단위)와 거래일(transaction_date, YYYYMM)을
    반환한다.

    주소 매칭 실패, API 키 미설정, 호출 실패, 최근 3개월 내 거래 이력 없음 등 조회에
    실패한 모든 경우에는 None을 반환한다. 이때 로그에는 다른 실패 사유와 구분되도록
    NO_TRADE_HISTORY_MESSAGE("최근 매매 실거래가를 조회할 수 없습니다")를 남겨,
    호출부(main.py)가 동일한 문구로 사용자에게 안내할 수 있게 한다.
    """
    code = _resolve_address_code(address)
    if code is None:
        logger.info("%s (주소로 지역코드를 찾을 수 없음)", NO_TRADE_HISTORY_MESSAGE)
        return None

    if not REAL_ESTATE_API_KEY:
        logger.warning("REAL_ESTATE_API_KEY 미설정 - 실거래가 조회를 건너뜁니다.")
        logger.info("%s (API 키 미설정)", NO_TRADE_HISTORY_MESSAGE)
        return None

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

        return MarketPriceResult(market_price=recent_price, transaction_date=deal_ymd)

    logger.info("%s (최근 3개월 내 거래 이력 없음)", NO_TRADE_HISTORY_MESSAGE)
    return None

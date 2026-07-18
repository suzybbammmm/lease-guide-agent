# [BUILDING/MARKET_SERVICE] B 담당 신규 모듈 (CLAUDE.md v3 - Day2).
#
# 국토교통부 아파트 매매 실거래가 자료 API를 주소 기준으로 호출해 최근 거래가·거래일을
# 반환한다. CSV 기반 법정동코드 검색(address_parser.py)을 사용하여 주소→법정동코드 변환을 수행한다.
#
# state.py의 market_data 필드 규격을 그대로 따른다:
#   market_data: {market_price, transaction_date} (조회 실패 시 None, 한 번만 조회하고 재사용)

import logging
import os
from datetime import datetime
from typing import Optional, TypedDict
from urllib.parse import quote
import xml.etree.ElementTree as ET

import requests

from building.address_parser import get_legal_dong_code_from_address

logger = logging.getLogger(__name__)

UNKNOWN = "확인 어려움"
API_TIMEOUT = 5  # seconds

REAL_ESTATE_API_KEY = os.getenv("REAL_ESTATE_API_KEY")

# 공공데이터포털 API 엔드포인트
# 구버전: RTMSDataSvcAptTrade (XML)
# 신버전: RTMSDataSvcAptTradeDev (JSON 지원)
# 사용자가 신청한 API의 End Point에 맞춰 사용
REAL_ESTATE_TRADE_API_URL = (
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
)

NO_TRADE_HISTORY_MESSAGE = "최근 매매 실거래가를 조회할 수 없습니다"


class AddressCode(TypedDict):
    """실거래가 API 호출에 필요한 주소 코드 정보"""
    lawd_cd: str  # 지역코드 5자리 (실거래가 API의 LAWD_CD 파라미터)
    legal_dong_cd: str  # 법정동코드 10자리 (참고용)


class MarketPriceResult(TypedDict):
    market_price: float  # 만원 단위
    transaction_date: str  # 거래 연월 (YYYYMM)


class AddressCodeWithBuilding(TypedDict):
    """실거래가 API 호출에 필요한 주소 코드 및 건물명 정보"""
    lawd_cd: str  # 지역코드 5자리 (실거래가 API의 LAWD_CD 파라미터)
    legal_dong_cd: str  # 법정동코드 10자리
    building_name: str  # 건물명/아파트명 (괄호 안 내용)


def _resolve_address_code(address: str) -> Optional[AddressCodeWithBuilding]:
    """
    주소 문자열을 실거래가 API가 요구하는 법정동코드로 변환한다.
    CSV 파일(법정동코드.csv)에서 주소를 파싱하여 법정동코드를 검색한다.

    Returns:
        AddressCodeWithBuilding: {lawd_cd: 지역코드 5자리, legal_dong_cd: 법정동코드 10자리, building_name: 건물명}
        None: 주소 파싱 실패 또는 CSV에서 코드를 찾을 수 없는 경우
    """
    if not address or not address.strip():
        return None

    # CSV 기반 법정동코드 검색 (내부적으로 parse_address 호출하여 건물명도 추출됨)
    from building.address_parser import parse_address

    try:
        # 주소 파싱하여 건물명 추출
        components = parse_address(address)
        if not components:
            logger.warning(f"[주소 코드 변환] 주소 파싱 실패: {address[:50]}")
            return None

        building_name = components.get('building_name', '') if isinstance(components, dict) else ''
        logger.debug(f"[주소 파싱] 건물명 추출: '{building_name}'")

        # 법정동코드 검색
        code_result = get_legal_dong_code_from_address(address)

        if not code_result:
            logger.warning(f"[주소 코드 변환] 법정동코드를 찾을 수 없음: {address[:50]}")
            return None

        logger.info(f"[주소 코드 변환 성공] {address[:50]} → LAWD_CD: {code_result['lawd_cd']}, 건물명: {building_name}")

        return AddressCodeWithBuilding(
            lawd_cd=code_result['lawd_cd'],  # 앞 5자리
            legal_dong_cd=code_result['legal_dong_cd'],  # 전체 10자리
            building_name=building_name  # 건물명
        )
    except Exception as e:
        logger.error(f"[주소 코드 변환] 예외 발생: {e}", exc_info=True)
        return None


def fetch_recent_market_price(address: str) -> Optional[MarketPriceResult]:
    """
    국토교통부_아파트 매매 실거래가 자료 API(RTMSDataSvcAptTradeDev)를 주소 기준으로
    호출해 최근 거래가(market_price, 만원 단위)와 거래일(transaction_date, YYYYMM)을
    반환한다.

    주소 매칭 실패, API 키 미설정, 호출 실패, 최근 6개월 내 거래 이력 없음 등 조회에
    실패한 모든 경우에는 None을 반환한다. 이때 로그에는 다른 실패 사유와 구분되도록
    NO_TRADE_HISTORY_MESSAGE("최근 매매 실거래가를 조회할 수 없습니다")를 남겨,
    호출부(main.py)가 동일한 문구로 사용자에게 안내할 수 있게 한다.

    API 요청 메시지 명세:
    - LAWD_CD: 지역코드 (5자리, 법정동코드 10자리 중 앞 5자리)
    - DEAL_YMD: 계약월 (6자리, 예: 202407)
    - serviceKey: 인증키 (URL Encode)
    - pageNo: 페이지번호 (기본 1)
    - numOfRows: 한 페이지 결과 수 (기본 10)
    """
    code = _resolve_address_code(address)
    if code is None:
        logger.info("%s (주소로 지역코드를 찾을 수 없음)", NO_TRADE_HISTORY_MESSAGE)
        return None

    if not REAL_ESTATE_API_KEY:
        logger.warning("REAL_ESTATE_API_KEY 미설정 - 실거래가 조회를 건너뜁니다.")
        logger.info("%s (API 키 미설정)", NO_TRADE_HISTORY_MESSAGE)
        return None

    logger.info(f"[실거래가 조회] 지역코드 {code['lawd_cd']}로 최근 6개월 거래 내역 조회 시작")

    now = datetime.now()

    # 최근 6개월 데이터 조회
    for months_ago in range(6):
        total_month = (now.year * 12 + (now.month - 1)) - months_ago
        target_year, target_month = divmod(total_month, 12)
        target_month += 1
        deal_ymd = f"{target_year:04d}{target_month:02d}"

        # 공공데이터포털 API는 인증키를 URL 인코딩해서 전달해야 함
        # 일반 인증키를 그대로 사용하되, URL 인코딩 적용
        encoded_key = quote(REAL_ESTATE_API_KEY, safe='')

        # 구버전 API는 XML만 지원 (numOfRows, pageNo 파라미터 사용)
        url = (
            f"{REAL_ESTATE_TRADE_API_URL}"
            f"?serviceKey={encoded_key}"
            f"&LAWD_CD={code['lawd_cd']}"
            f"&DEAL_YMD={deal_ymd}"
            f"&numOfRows=10"
        )

        logger.info(f"  → {deal_ymd}월 데이터 조회 중...")

        try:
            response = requests.get(url, timeout=API_TIMEOUT)
            response.raise_for_status()

            # XML 파싱
            root = ET.fromstring(response.content)

            # 응답 코드 확인 ('00' 또는 '000' 모두 성공)
            result_code = root.find('.//resultCode')
            if result_code is not None and result_code.text not in ['00', '000']:
                result_msg = root.find('.//resultMsg')
                logger.warning(f"  ✗ API 오류 ({deal_ymd}): {result_msg.text if result_msg is not None else '알 수 없는 오류'}")
                continue

            # items 찾기
            items = root.findall('.//item')

            if not items:
                logger.info(f"  → {deal_ymd}월: 거래 내역 없음")
                continue

            # 건물명이 있으면 해당 건물의 거래만 필터링
            target_item = None

            building_name = code.get('building_name', '')
            if building_name:
                logger.info(f"  → 건물명으로 필터링: {building_name}")

                for item in items:
                    # API 응답의 아파트명 추출 (태그명: 아파트 또는 aptNm)
                    apt_name_elem = item.find('아파트')
                    if apt_name_elem is None:
                        apt_name_elem = item.find('aptNm')

                    if apt_name_elem is not None and apt_name_elem.text:
                        apt_name = apt_name_elem.text.strip()
                        # 부분 일치 또는 포함 여부로 매칭 (예: "한일유앤아이" ⊂ "한일유앤아이아파트")
                        if building_name in apt_name or apt_name in building_name:
                            target_item = item
                            logger.info(f"  ✓ 건물명 매칭 성공: {apt_name}")
                            break

                if target_item is None:
                    logger.warning(f"  ✗ {deal_ymd}월: '{building_name}' 건물의 거래 없음")
                    continue
            else:
                # 건물명이 없으면 가장 최근 거래 선택 (첫 번째 항목)
                target_item = items[0]

            # 거래금액 추출 (태그명: dealAmount)
            amount_elem = target_item.find('dealAmount')

            if amount_elem is None or not amount_elem.text:
                logger.warning(f"  ✗ {deal_ymd}월: 거래금액 없음")
                continue

            # 쉼표 제거 (예: "54,000" → "54000")
            amount_raw = amount_elem.text.replace(",", "").strip()

            try:
                recent_price = float(amount_raw)
            except ValueError:
                logger.warning(f"  ✗ {deal_ymd}월: 거래금액 변환 실패 ({amount_raw})")
                continue

            # 매칭된 아파트명 로그 출력
            apt_name_elem = target_item.find('아파트') or target_item.find('aptNm')
            matched_apt_name = apt_name_elem.text.strip() if apt_name_elem is not None and apt_name_elem.text else "아파트명 확인 불가"

            logger.info(f"  ✓ {deal_ymd}월 거래 발견: {matched_apt_name} - {recent_price:,.0f}만원")

            return MarketPriceResult(
                market_price=recent_price,
                transaction_date=deal_ymd
            )

        except ET.ParseError as exc:
            logger.warning(f"  ✗ XML 파싱 실패 ({deal_ymd}): {exc}")
            continue
        except (requests.RequestException, ValueError) as exc:
            logger.warning(f"  ✗ 실거래가 API 호출 실패 ({deal_ymd}): {exc}")
            continue

    logger.info(f"{NO_TRADE_HISTORY_MESSAGE} (최근 6개월 내 거래 이력 없음)")
    return None

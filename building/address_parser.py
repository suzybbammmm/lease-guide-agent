# [BUILDING/ADDRESS_PARSER] B 담당 신규 모듈
#
# 주소 문자열을 파싱하여 시/도, 시군구, 법정동을 추출하고,
# CSV 파일에서 법정동코드를 검색한다.

import csv
import logging
import os
import re
from typing import Optional, TypedDict

logger = logging.getLogger(__name__)

CSV_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "data",
    "법정동코드.csv"
)


class AddressComponents(TypedDict):
    """파싱된 주소 구성요소"""
    sido: str  # 시/도 (예: "부산광역시", "경상북도")
    sigungu: str  # 시군구 (예: "남구", "영천시")
    dong: str  # 법정동/읍면동 (예: "대연동", "임고면")
    detail: str  # 상세 주소 (지번 등, 예: "55-1")
    building_name: str  # 건물명/아파트명 (괄호 안 내용, 예: "한일유앤아이아파트")


class LegalDongCode(TypedDict):
    """법정동코드 검색 결과"""
    lawd_cd: str  # 지역코드 5자리 (실거래가 API의 LAWD_CD)
    legal_dong_cd: str  # 법정동코드 10자리
    sido_name: str  # 시도명
    sigungu_name: str  # 시군구명
    dong_name: str  # 법정동명


def parse_address(address: str) -> Optional[AddressComponents]:
    """
    주소 문자열을 파싱하여 시/도, 시군구, 법정동을 추출한다.

    예시:
    - "부산광역시 남구 대연동 55-1" → {"sido": "부산광역시", "sigungu": "남구", "dong": "대연동", "detail": "55-1", "building_name": ""}
    - "서울특별시 상계동 1309 (한일유앤아이아파트) 103동 701호" → {"sido": "서울특별시", "sigungu": "노원구", "dong": "상계동", "detail": "1309 103동 701호", "building_name": "한일유앤아이아파트"}
    """
    if not address or not address.strip():
        logger.warning("[주소 파싱] 빈 주소")
        return None

    addr = address.strip()

    # 0. 괄호 안의 건물명/아파트명 추출 및 제거
    building_name = ""
    building_pattern = r'\(([^)]+)\)'
    building_match = re.search(building_pattern, addr)

    if building_match:
        building_name = building_match.group(1).strip()
        # 괄호와 그 내용을 제거하여 주소 파싱이 정상 작동하도록 함
        addr = re.sub(building_pattern, '', addr).strip()
        # 연속된 공백을 하나로 통일
        addr = re.sub(r'\s+', ' ', addr)
        logger.info(f"[주소 파싱] 건물명 추출: {building_name}")

    # 1. 시/도 추출
    sido_pattern = r'^(서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원특별자치도|충청북도|충청남도|전북특별자치도|전라남도|경상북도|경상남도|제주특별자치도)'
    sido_match = re.match(sido_pattern, addr)

    if not sido_match:
        logger.warning(f"[주소 파싱] 시/도를 찾을 수 없음: {addr[:30]}")
        return None

    sido = sido_match.group(1)
    remaining = addr[len(sido):].strip()

    # 2. 시군구 추출
    # 패턴: "XX시", "XX군", "XX구"
    sigungu_pattern = r'^([^\s]+?(?:시|군|구))\s+'
    sigungu_match = re.match(sigungu_pattern, remaining)

    # 시군구가 없는 경우 (예: "서울특별시 상계동") → 바로 법정동으로 이동
    if not sigungu_match:
        logger.info(f"[주소 파싱] 시군구 없음, 법정동 직접 추출 시도: {remaining[:30]}")

        # 법정동 추출 시도
        dong_pattern = r'^([^\s]+?(?:동|읍|면|리|가))\s*'
        dong_match = re.match(dong_pattern, remaining)

        if dong_match:
            dong = dong_match.group(1)
            detail = remaining[len(dong):].strip()

            logger.info(f"[주소 파싱 성공 (시군구 없음)] 시도={sido}, 법정동={dong}, 건물명={building_name}")

            return AddressComponents(
                sido=sido,
                sigungu="",  # 시군구 없음 - CSV 검색 시 법정동명만으로 매칭 시도
                dong=dong,
                detail=detail,
                building_name=building_name
            )
        else:
            logger.warning(f"[주소 파싱] 시군구와 법정동 모두 찾을 수 없음: {remaining[:30]}")
            return None

    sigungu = sigungu_match.group(1)
    remaining = remaining[len(sigungu):].strip()

    # 3. 법정동 추출 (읍/면/동/리)
    # 패턴: "XX동", "XX읍", "XX면", "XX리", "XX가" 등
    dong_pattern = r'^([^\s]+?(?:동|읍|면|리|가))\s*'
    dong_match = re.match(dong_pattern, remaining)

    if not dong_match:
        # 법정동이 없는 경우도 있을 수 있음 (예: "부산광역시 남구 55-1")
        # 이 경우 시군구까지만 사용
        logger.info(f"[주소 파싱] 법정동 없음, 시군구까지만 사용: {sido} {sigungu}")
        return AddressComponents(
            sido=sido,
            sigungu=sigungu,
            dong="",
            detail=remaining,
            building_name=building_name
        )

    dong = dong_match.group(1)
    detail = remaining[len(dong):].strip()

    logger.info(f"[주소 파싱 성공] 시도={sido}, 시군구={sigungu}, 법정동={dong}, 건물명={building_name}, 상세={detail[:20]}")

    return AddressComponents(
        sido=sido,
        sigungu=sigungu,
        dong=dong,
        detail=detail,
        building_name=building_name
    )


def search_legal_dong_code(components: AddressComponents) -> Optional[LegalDongCode]:
    """
    파싱된 주소 구성요소로 CSV 파일에서 법정동코드를 검색한다.

    CSV 형식:
    시도명, 시군구명, 행정동명, 법정동명, 행정구역코호, 행정동코드, 법정동코드, 개정일자, 연결번호
    """
    if not os.path.exists(CSV_PATH):
        logger.error(f"[법정동코드 검색] CSV 파일 없음: {CSV_PATH}")
        logger.error("CSV 파일을 다음 위치에 넣어주세요: /Users/jesuji/Documents/lease-guide-agent/data/법정동코드.csv")
        return None

    # 여러 인코딩 시도 (한글 CSV는 보통 EUC-KR 또는 CP949)
    encodings = ['euc-kr', 'cp949', 'utf-8', 'utf-8-sig']

    for encoding in encodings:
        try:
            with open(CSV_PATH, 'r', encoding=encoding) as f:
                # 탭 구분자로 먼저 시도
                reader = csv.DictReader(f, delimiter='\t')

                # 헤더가 제대로 분리되었는지 확인
                if not reader.fieldnames or len(reader.fieldnames) == 1:
                    # 쉼표 구분자로 재시도
                    f.seek(0)
                    reader = csv.DictReader(f, delimiter=',')

                if not reader.fieldnames:
                    continue

                # 인코딩이 성공하면 로그 출력
                logger.info(f"[법정동코드 검색] CSV 파일 인코딩: {encoding}, 컬럼 수: {len(reader.fieldnames)}")

                for row in reader:
                    # 시도명, 시군구명, 법정동명 매칭
                    csv_sido = row.get('시도명', '').strip()
                    csv_sigungu = row.get('시군구명', '').strip()
                    csv_dong = row.get('법정동명', '').strip()
                    legal_code = row.get('법정동코드', '').strip()

                    # 시도 매칭 (광역시/도 약칭도 허용)
                    sido_match = (
                        csv_sido == components['sido'] or
                        components['sido'].replace('특별시', '').replace('광역시', '').replace('특별자치시', '').replace('도', '') in csv_sido or
                        csv_sido.replace('특별시', '').replace('광역시', '').replace('특별자치시', '').replace('도', '') in components['sido']
                    )

                    # 시군구 매칭 (시군구가 없으면 법정동명만으로 매칭 시도)
                    if components['sigungu']:
                        sigungu_match = csv_sigungu == components['sigungu']
                    else:
                        # 시군구가 없으면 시도와 법정동만으로 매칭
                        sigungu_match = True
                        logger.debug(f"[법정동코드 검색] 시군구 없음, 시도+법정동으로 매칭 시도")

                    # 법정동 매칭 (법정동이 없으면 시군구까지만 매칭)
                    if components['dong']:
                        dong_match = csv_dong == components['dong']
                    else:
                        dong_match = True  # 법정동이 없으면 매칭 성공으로 간주

                    if sido_match and sigungu_match and dong_match:
                        if not legal_code or len(legal_code) != 10:
                            logger.warning(f"[법정동코드 검색] 잘못된 코드 형식: {legal_code}")
                            continue

                        logger.info(f"[법정동코드 검색 성공] {csv_sido} {csv_sigungu} {csv_dong} → {legal_code}")

                        return LegalDongCode(
                            lawd_cd=legal_code[:5],  # 앞 5자리가 지역코드 (LAWD_CD)
                            legal_dong_cd=legal_code,
                            sido_name=csv_sido,
                            sigungu_name=csv_sigungu,
                            dong_name=csv_dong
                        )

                # 파일을 읽는 데는 성공했지만 매칭 실패
                logger.warning(f"[법정동코드 검색] 매칭 실패: {components['sido']} {components['sigungu']} {components['dong']}")
                return None

        except UnicodeDecodeError:
            # 인코딩 실패 - 다음 인코딩 시도
            logger.debug(f"[법정동코드 검색] {encoding} 인코딩 실패, 다음 시도...")
            continue
        except Exception as e:
            # 기타 오류
            logger.error(f"[법정동코드 검색] CSV 읽기 오류 ({encoding}): {e}")
            continue

    # 모든 인코딩 시도 실패
    logger.error(f"[법정동코드 검색] CSV 파일을 읽을 수 없습니다. 시도한 인코딩: {encodings}")
    return None


def get_legal_dong_code_from_address(address: str) -> Optional[LegalDongCode]:
    """
    주소 문자열로부터 법정동코드를 검색한다. (원스텝 함수)

    내부적으로 parse_address() → search_legal_dong_code() 순서로 실행한다.
    """
    components = parse_address(address)
    if not components:
        return None

    return search_legal_dong_code(components)


def extract_jibun_from_address(address: str) -> tuple[str, str]:
    """
    주소 문자열에서 지번(본번, 부번)을 추출한다.

    Returns:
        (bun, ji) 튜플: 본번 4자리, 부번 4자리 (없으면 "0000")
        예: "55-1" → ("0055", "0001"), "123" → ("0123", "0000")
    """
    # 지번 패턴: 숫자-숫자 또는 숫자만
    jibun_pattern = r'(\d+)(?:-(\d+))?'
    match = re.search(jibun_pattern, address)

    if not match:
        return ("0000", "0000")

    bun = match.group(1).zfill(4)
    ji = (match.group(2) or "0").zfill(4)

    return (bun, ji)

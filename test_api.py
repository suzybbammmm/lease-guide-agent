#!/usr/bin/env python3
"""
공공데이터포털 API 연결 테스트 스크립트
실거래가 API가 제대로 작동하는지 확인합니다.
"""

import os
import sys
from urllib.parse import quote
import xml.etree.ElementTree as ET
import requests
from dotenv import load_dotenv

# .env 파일 로드
load_dotenv()

REAL_ESTATE_API_KEY = os.getenv("REAL_ESTATE_API_KEY")

def test_real_estate_api():
    """실거래가 API 연결 테스트"""

    print("=" * 60)
    print("공공데이터포털 API 연결 테스트")
    print("=" * 60 + "\n")

    # 1. API 키 확인
    if not REAL_ESTATE_API_KEY:
        print("❌ REAL_ESTATE_API_KEY가 .env 파일에 설정되지 않았습니다.")
        print("   .env 파일을 열어서 다음과 같이 설정하세요:")
        print("   REAL_ESTATE_API_KEY=여기에_인증키_붙여넣기\n")
        return False

    print(f"✓ API 키 확인됨: {REAL_ESTATE_API_KEY[:20]}...\n")

    # 2. 테스트 API 호출
    # 부산광역시 남구 (26290) 2024년 6월 데이터 조회
    print("🔍 테스트 API 호출 중...")
    print("   - 지역: 부산광역시 남구 (LAWD_CD: 26290)")
    print("   - 기간: 2024년 6월")
    print()

    encoded_key = quote(REAL_ESTATE_API_KEY, safe='')

    url = (
        "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
        f"?serviceKey={encoded_key}"
        "&LAWD_CD=26290"
        "&DEAL_YMD=202406"
        "&numOfRows=5"
    )

    try:
        print("📡 API 요청 중...")
        response = requests.get(url, timeout=10)

        print(f"   상태 코드: {response.status_code}\n")

        if response.status_code == 403:
            print("❌ 403 Forbidden 에러 발생")
            print("   가능한 원인:")
            print("   1. 인증키가 잘못되었습니다")
            print("   2. API 활용 승인이 완료되지 않았습니다")
            print("   3. 활용기간이 만료되었습니다")
            print()
            print("   해결 방법:")
            print("   - https://www.data.go.kr/mypage 에서 승인 상태 확인")
            print("   - '처리상태'가 '승인'인지 확인")
            print("   - 인증키를 다시 복사해서 .env에 붙여넣기")
            return False

        response.raise_for_status()

        # XML 파싱
        root = ET.fromstring(response.content)

        # 디버깅: 전체 XML 구조 출력
        print("📄 XML 응답 구조 (처음 1000자):")
        print("-" * 60)
        print(response.text[:1000])
        print("-" * 60)
        print()

        # 응답 코드 확인
        result_code = root.find('.//resultCode')
        result_msg = root.find('.//resultMsg')

        if result_code is not None:
            print(f"📋 응답 코드: {result_code.text}")
            if result_msg is not None:
                print(f"   응답 메시지: {result_msg.text}")
            print()

        # '00' 또는 '000' 모두 성공으로 처리 (API 버전에 따라 다를 수 있음)
        if result_code is not None and result_code.text not in ['00', '000']:
            print(f"❌ API 오류: {result_msg.text if result_msg is not None else '알 수 없는 오류'}")
            return False

        # items 찾기
        items = root.findall('.//item')

        if not items:
            print("⚠️  2024년 6월 부산 남구의 거래 내역이 없습니다.")
            print("   (정상적인 경우일 수 있습니다)")
            print()
            print("✅ API 연결은 성공했습니다!")
            return True

        print(f"✅ API 연결 성공! {len(items)}건의 거래 내역을 조회했습니다.\n")

        # 첫 3개 거래 내역 출력
        print("📊 조회된 거래 내역 샘플:\n")

        # 첫 번째 item의 모든 태그 확인
        if items:
            print("🔍 첫 번째 item의 모든 태그:")
            first_item = items[0]
            for child in first_item:
                print(f"   - {child.tag}: {child.text}")
            print()

        for i, item in enumerate(items[:3], 1):
            # 영문 태그명으로 시도
            dong = item.find('umdNm') or item.find('법정동')
            apt_name = item.find('aptNm') or item.find('아파트')
            price = item.find('dealAmount') or item.find('거래금액')
            area = item.find('excluUseAr') or item.find('전용면적')
            floor = item.find('floor') or item.find('층')
            year = item.find('buildYear') or item.find('건축년도')

            print(f"   {i}. {dong.text if dong is not None else '?'} "
                  f"{apt_name.text if apt_name is not None else '?'}")
            print(f"      거래금액: {price.text if price is not None else '?'}만원")
            print(f"      전용면적: {area.text if area is not None else '?'}㎡")
            print(f"      층수: {floor.text if floor is not None else '?'}층")
            print(f"      건축년도: {year.text if year is not None else '?'}년")
            print()

        print("=" * 60)
        print("✅ API 테스트 성공!")
        print("=" * 60)
        return True

    except requests.exceptions.Timeout:
        print("❌ API 요청 시간 초과 (10초)")
        print("   네트워크 연결을 확인하세요.")
        return False

    except requests.exceptions.RequestException as e:
        print(f"❌ API 요청 실패: {e}")
        return False

    except ET.ParseError as e:
        print(f"❌ XML 파싱 실패: {e}")
        print("\n응답 내용 (처음 500자):")
        print(response.text[:500])
        return False

    except Exception as e:
        print(f"❌ 예상치 못한 오류: {e}")
        return False


if __name__ == "__main__":
    success = test_real_estate_api()
    sys.exit(0 if success else 1)

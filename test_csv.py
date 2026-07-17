#!/usr/bin/env python3
"""
CSV 파일 구조 확인 스크립트
법정동코드 CSV 파일이 올바르게 설정되었는지 확인합니다.
"""

import csv
import os

CSV_PATH = os.path.join(
    os.path.dirname(__file__),
    "data",
    "법정동코드.csv"
)

def test_csv():
    """CSV 파일 인코딩 및 구조 확인"""

    if not os.path.exists(CSV_PATH):
        print(f"❌ CSV 파일 없음: {CSV_PATH}")
        print(f"📁 다음 위치에 CSV 파일을 넣어주세요:")
        print(f"   {CSV_PATH}")
        return False

    print(f"✓ CSV 파일 발견: {CSV_PATH}")
    print(f"📊 파일 크기: {os.path.getsize(CSV_PATH):,} bytes\n")

    # 여러 인코딩 시도
    encodings = ['euc-kr', 'cp949', 'utf-8', 'utf-8-sig']

    for encoding in encodings:
        try:
            print(f"🔍 {encoding} 인코딩으로 시도 중...")

            with open(CSV_PATH, 'r', encoding=encoding) as f:
                # 첫 줄 (헤더) 읽기
                first_line = f.readline()
                print(f"   첫 줄: {first_line[:100]}...")

                # CSV 리더로 파싱
                f.seek(0)

                # 탭 구분자 시도
                reader_tab = csv.DictReader(f, delimiter='\t')
                fieldnames_tab = reader_tab.fieldnames

                # 쉼표 구분자 시도
                f.seek(0)
                reader_comma = csv.DictReader(f, delimiter=',')
                fieldnames_comma = reader_comma.fieldnames

                # 더 많은 컬럼으로 분리된 것을 선택
                if len(fieldnames_tab or []) > len(fieldnames_comma or []):
                    reader = reader_tab
                    fieldnames = fieldnames_tab
                    delimiter = '탭'
                else:
                    reader = reader_comma
                    fieldnames = fieldnames_comma
                    delimiter = '쉼표'

                print(f"   ✓ 인코딩 성공!")
                print(f"   구분자: {delimiter}")
                print(f"   컬럼 수: {len(fieldnames)}")
                print(f"   컬럼명: {fieldnames}\n")

                # 필수 컬럼 확인
                required_columns = ['시도명', '시군구명', '법정동명', '법정동코드']
                missing_columns = [col for col in required_columns if col not in fieldnames]

                if missing_columns:
                    print(f"   ⚠️ 필수 컬럼 누락: {missing_columns}")
                else:
                    print(f"   ✓ 모든 필수 컬럼 존재\n")

                # 첫 5개 행 읽기
                f.seek(0)
                if delimiter == '탭':
                    reader = csv.DictReader(f, delimiter='\t')
                else:
                    reader = csv.DictReader(f, delimiter=',')

                print(f"📋 첫 5개 데이터 샘플:\n")
                for i, row in enumerate(reader):
                    if i >= 5:
                        break

                    sido = row.get('시도명', '')
                    sigungu = row.get('시군구명', '')
                    dong = row.get('법정동명', '')
                    code = row.get('법정동코드', '')

                    print(f"   {i+1}. {sido} {sigungu} {dong} → {code}")

                print(f"\n✅ CSV 파일이 정상적으로 설정되었습니다!")
                print(f"   인코딩: {encoding}")
                print(f"   구분자: {delimiter}")

                # 테스트 검색
                print(f"\n🔎 테스트 검색: 부산광역시 남구 대연동")
                f.seek(0)
                if delimiter == '탭':
                    reader = csv.DictReader(f, delimiter='\t')
                else:
                    reader = csv.DictReader(f, delimiter=',')

                found = False
                for row in reader:
                    if (row.get('시도명', '').strip() == '부산광역시' and
                        row.get('시군구명', '').strip() == '남구' and
                        row.get('법정동명', '').strip() == '대연동'):
                        print(f"   ✓ 발견: {row.get('법정동코드', '')}")
                        found = True
                        break

                if not found:
                    print(f"   ⚠️ 부산광역시 남구 대연동을 찾을 수 없습니다.")
                    print(f"   CSV 파일에 해당 주소가 포함되어 있는지 확인해주세요.")

                return True

        except UnicodeDecodeError:
            print(f"   ✗ {encoding} 인코딩 실패\n")
            continue
        except Exception as e:
            print(f"   ✗ 오류: {e}\n")
            continue

    print(f"❌ 모든 인코딩 시도 실패")
    return False


if __name__ == "__main__":
    print("=" * 60)
    print("법정동코드 CSV 파일 확인 스크립트")
    print("=" * 60 + "\n")

    test_csv()

# [OCR] A담당. B,C는 full_text만 주로 사용, 신뢰도 낮은 필드는 프론트(C)에서 입력칸으로 보완
# 하이브리드 OCR: CLOVA OCR (한글 텍스트) + GPT-4 Vision (표 데이터)

import os
import base64
import json
import requests
from dotenv import load_dotenv
from pdf2image import convert_from_path
from typing import Dict, List, Optional
from openai import OpenAI

# 환경 변수 로드
load_dotenv()

# .env에서 CLOVA OCR 설정 불러오기
OCR_URL = os.getenv("CLOVA_OCR_URL")  # API Gateway URL
SECRET_KEY = os.getenv("CLOVA_SECRET_KEY")  # Secret Key
POPPLER_PATH = os.getenv("POPPLER_PATH")  # poppler bin 폴더 (PATH 미등록 시 사용)

# OpenAI API 설정 (GPT-4 Vision용)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
openai_client = OpenAI(api_key=OPENAI_API_KEY) if OPENAI_API_KEY else None

# 신뢰도 임계값 (ADR-0002)
CONFIDENCE_THRESHOLD = 0.7


def get_pdf_page_count(pdf_path: str) -> int:
    """PDF 총 페이지 수 반환"""
    images = convert_from_path(pdf_path, dpi=72, poppler_path=POPPLER_PATH)
    return len(images)


def extract_text_from_pdf(file_path: str, max_pages: int = 4) -> Dict:
    """
    PDF 파일에서 텍스트와 신뢰도 정보를 추출합니다 (전체 페이지 지원).

    Args:
        file_path: PDF 파일 경로
        max_pages: 최대 처리 페이지 수 (기본 4페이지, 계약서 보통 4페이지)

    Returns:
        {
            "full_text": str,  # 전체 텍스트 (B가 RAG 입력으로 사용)
            "fields": [  # 필드별 상세 정보 (C가 UI 렌더링에 사용)
                {
                    "text": str,
                    "confidence": float,
                    "low_confidence": bool  # confidence < 0.7인 경우만 True
                }
            ]
        }

        에러 시: {"error": str}
    """
    # 1. 파일 확장자 검증 (MVP는 PDF만 지원)
    if not file_path.lower().endswith('.pdf'):
        return {
            "error": "현재는 PDF만 지원해요. 이미지 파일은 추후 지원 예정입니다."
        }

    # 2. 파일 존재 여부 확인
    if not os.path.exists(file_path):
        return {
            "error": f"파일을 찾을 수 없습니다: {file_path}"
        }

    # 3. 환경 변수 검증
    if not OCR_URL or not SECRET_KEY:
        return {
            "error": "CLOVA OCR 설정이 누락되었습니다. .env 파일을 확인하세요."
        }

    try:
        # 4. PDF 페이지 수 확인
        total_pages = get_pdf_page_count(file_path)
        pages_to_process = min(total_pages, max_pages)
        print(f"📄 PDF 전체 {total_pages}페이지 중 {pages_to_process}페이지 처리")

        all_text = []
        all_fields = []

        # 5. 각 페이지 OCR 처리
        for page_num in range(pages_to_process):
            print(f"🔍 페이지 {page_num + 1}/{pages_to_process} OCR 처리 중...")

            # PDF를 이미지로 변환 후 base64 인코딩
            image_b64 = _pdf_to_base64(file_path, page=page_num)

            # CLOVA OCR API 호출
            ocr_result = _call_clova_ocr(image_b64)

            # 응답 검증
            if "images" not in ocr_result:
                print(f"⚠️ 페이지 {page_num + 1} OCR 실패")
                continue

            # 텍스트 및 신뢰도 추출
            page_text, page_fields = _extract_text_and_confidence(ocr_result)
            all_text.append(page_text)
            all_fields.extend(page_fields)

        # 6. 전체 텍스트 결합
        full_text = "\n\n".join(all_text)
        print(f"✅ OCR 완료: 총 {len(all_fields)}개 필드 추출")

        return {
            "full_text": full_text,
            "fields": all_fields
        }

    except requests.exceptions.RequestException as e:
        return {
            "error": f"OCR 서버 응답 없음: {str(e)}"
        }
    except Exception as e:
        return {
            "error": f"OCR 처리 중 오류 발생: {str(e)}"
        }


def _pdf_to_base64(pdf_path: str, page: int = 0) -> str:
    """
    PDF 첫 페이지를 이미지로 변환 후 base64 인코딩.

    Args:
        pdf_path: PDF 파일 경로
        page: 변환할 페이지 번호 (0부터 시작, MVP는 첫 페이지만)

    Returns:
        base64 인코딩된 이미지 문자열
    """
    # PDF → 이미지 변환 (DPI 200으로 충분한 품질 확보)
    images = convert_from_path(pdf_path, dpi=200, poppler_path=POPPLER_PATH)

    if len(images) == 0:
        raise ValueError("PDF에서 이미지를 추출할 수 없습니다.")

    img = images[page]

    # 임시 파일로 저장 (JPEG 형식)
    temp_img_path = "temp_page.jpg"
    img.save(temp_img_path, "JPEG")

    # base64 인코딩
    with open(temp_img_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("utf-8")

    # 임시 파일 삭제
    if os.path.exists(temp_img_path):
        os.remove(temp_img_path)

    return encoded


def _call_clova_ocr(image_b64: str) -> Dict:
    """
    CLOVA OCR API를 호출합니다.

    Args:
        image_b64: base64 인코딩된 이미지 데이터

    Returns:
        OCR API 응답 (JSON)
    """
    # API 요청 페이로드
    payload = {
        "version": "V2",
        "requestId": "contract-ocr",
        "timestamp": 0,
        "images": [
            {
                "format": "jpg",
                "name": "contract_page",
                "data": image_b64
            }
        ]
    }

    # 헤더 설정 (X-OCR-SECRET 필수)
    headers = {
        "X-OCR-SECRET": SECRET_KEY,
        "Content-Type": "application/json"
    }

    # POST 요청
    response = requests.post(OCR_URL, headers=headers, json=payload, timeout=30)
    response.raise_for_status()  # HTTP 에러 발생 시 예외 발생

    return response.json()


def _extract_text_and_confidence(ocr_result: Dict) -> tuple:
    """
    OCR 결과에서 텍스트와 신뢰도 정보를 추출합니다.

    Args:
        ocr_result: CLOVA OCR API 응답

    Returns:
        (full_text, fields) 튜플
        - full_text: 전체 텍스트 (공백으로 연결)
        - fields: 필드별 상세 정보 리스트
    """
    texts = []
    fields = []

    # images > fields 순회
    for image in ocr_result.get("images", []):
        for field in image.get("fields", []):
            # 텍스트와 신뢰도 추출
            text = field.get("inferText", "")
            confidence = field.get("inferConfidence", 0.0)

            # 전체 텍스트 누적
            texts.append(text)

            # 필드 정보 구성
            field_info = {
                "text": text,
                "confidence": confidence
            }

            # 신뢰도가 임계값 미만이면 low_confidence 표시 (ADR-0002)
            if confidence < CONFIDENCE_THRESHOLD:
                field_info["low_confidence"] = True

            fields.append(field_info)

    # 전체 텍스트 (공백으로 연결)
    full_text = " ".join(texts)

    return full_text, fields


# ============================================
# GPT-4 Vision API를 사용한 표 데이터 추출 (하이브리드 OCR)
# ============================================

def extract_table_data_with_gpt_vision(
    pdf_path: str,
    document_type: str = "registry",  # "registry" 또는 "contract"
    target_pages: Optional[List[int]] = None
) -> Optional[Dict]:
    """
    GPT-4 Vision API를 사용하여 등기부등본/계약서에서 표 형식 데이터를 추출합니다.
    CLOVA OCR이 놓친 표 데이터(소유자, 주민번호, 주소 등)를 보완하는 용도입니다.

    Args:
        pdf_path: PDF 파일 경로
        document_type: "registry" (등기부등본) 또는 "contract" (계약서)
        target_pages: 분석할 페이지 번호 리스트 (None이면 전체, 0부터 시작)

    Returns:
        등기부등본의 경우:
        {
            "owner_name": "소유자 이름",
            "owner_rrn_prefix": "주민번호 앞 6자리",
            "registry_address": "표제부 주소"
        }

        계약서의 경우:
        {
            "landlord_name": "임대인 이름",
            "landlord_rrn_prefix": "임대인 주민번호 앞 6자리",
            "contract_address": "계약 대상 주소"
        }

        실패 시 None 반환
    """
    if not openai_client:
        print("⚠️ OpenAI API 키가 설정되지 않았습니다. GPT Vision 보완 생략.")
        return None

    try:
        # 1. PDF를 이미지로 변환
        print(f"\n[GPT Vision 보완 OCR 시작 - {document_type}]")
        images = convert_from_path(pdf_path, dpi=300, poppler_path=POPPLER_PATH)

        # 분석할 페이지 결정
        if target_pages is None:
            # 등기부등본: 처음 2페이지 (표제부, 갑구)
            # 계약서: 처음 1페이지 + 마지막 페이지 (기본정보 + 서명란)
            if document_type == "registry":
                pages_to_analyze = list(range(min(2, len(images))))
            else:  # contract
                if len(images) == 1:
                    pages_to_analyze = [0]
                else:
                    pages_to_analyze = [0, len(images) - 1]  # 첫 페이지 + 마지막 페이지
        else:
            pages_to_analyze = [p for p in target_pages if p < len(images)]

        print(f"  📄 총 {len(images)}페이지 중 {len(pages_to_analyze)}페이지 분석")

        # 2. 각 페이지를 base64로 인코딩
        image_data_urls = []
        for page_num in pages_to_analyze:
            img = images[page_num]

            # 임시 파일로 저장
            temp_path = f"temp_vision_{page_num}.jpg"
            img.save(temp_path, "JPEG", quality=95)

            # base64 인코딩
            with open(temp_path, "rb") as f:
                img_b64 = base64.b64encode(f.read()).decode("utf-8")
                image_data_urls.append(f"data:image/jpeg;base64,{img_b64}")

            # 임시 파일 삭제
            if os.path.exists(temp_path):
                os.remove(temp_path)

        # 3. GPT Vision 프롬프트 작성
        if document_type == "registry":
            prompt = """이 이미지는 부동산 등기부등본입니다.
다음 정보를 정확하게 추출해주세요:

1. **소유자 이름** (갑구의 "권리자 및 기타사항" 열에서 가장 최근 소유자)
2. **소유자 주민등록번호 앞 6자리** (소유자 이름 옆에 표시된 숫자 6자리, 예: 800101)
3. **부동산 주소** (표제부의 "소재지번" 또는 "도로명주소", 전체 주소 포함)

표 형식으로 되어 있는 데이터를 주의깊게 읽어주세요.
정보가 없으면 빈 문자열로 반환하세요.

JSON 형식으로만 응답:
{
  "owner_name": "소유자 이름",
  "owner_rrn_prefix": "주민번호 앞 6자리",
  "registry_address": "표제부 주소"
}"""
        else:  # contract
            prompt = """이 이미지는 부동산 임대차 계약서입니다.
다음 정보를 정확하게 추출해주세요:

1. **임대인 이름** (계약서 서명란 또는 상단의 "임대인(    )" 부분)
2. **임대인 주민등록번호 앞 6자리** (서명란의 "주민등록번호" 항목, 예: 800101)
3. **계약 대상 부동산 주소** (제1조 또는 "부동산의 표시" 부분의 전체 주소)
4. **보증금** (제1조 표의 "보증금" 행)
   - "금 오백만원정(₩ 5,000,000)" 형식의 경우, **한글 금액("오백만원")을 우선 참조**하여 정확한 숫자로 변환하세요
   - 한글이 없으면 괄호 안 숫자(₩ 표시)를 사용하되, **쉼표 위치를 정확히 확인**하여 0의 개수를 정확하게 세세요
   - 예: "금 오백만원정(₩ 5,000,000)" → "5000000" (5백만원)
   - 예: "금 오천만원정(₩ 50,000,000)" → "50000000" (5천만원)
   - 예: "금 일억이천만원정(₩ 120,000,000)" → "120000000" (1억2천만원)
5. **잔금** (제1조 표의 "잔금" 행, 보증금과 동일한 방식으로 추출)
6. **잔금 지급일** (제1조 표의 "잔금" 행에서 날짜 부분, YYYY.MM.DD 형식, 예: 2026.09.01)
7. **계약 시작일** (계약기간 또는 임대차기간의 시작일, YYYY.MM.DD 형식)
8. **계약 종료일** (계약기간 또는 임대차기간의 종료일, YYYY.MM.DD 형식)

**중요**: 금액 추출 시 쉼표 개수를 정확히 세어 0의 개수를 틀리지 마세요!
표 형식의 데이터를 주의깊게 읽어주세요.
정보가 없으면 빈 문자열 또는 null로 반환하세요.

JSON 형식으로만 응답:
{
  "landlord_name": "임대인 이름",
  "landlord_rrn_prefix": "임대인 주민번호 앞 6자리",
  "contract_address": "계약 대상 주소",
  "deposit": "120000000",
  "balance": "108000000",
  "balance_date": "2026.09.01",
  "period_start": "2026.09.01",
  "period_end": "2028.08.31"
}"""

        # 4. GPT Vision API 호출
        print("  🤖 GPT-4 Vision 분석 중...")

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt}
                ]
            }
        ]

        # 각 이미지 추가
        for img_url in image_data_urls:
            messages[0]["content"].append({
                "type": "image_url",
                "image_url": {"url": img_url, "detail": "high"}
            })

        response = openai_client.chat.completions.create(
            model="gpt-4o",  # GPT-4o (최신 Vision 모델)
            messages=messages,
            max_tokens=500,
            temperature=0
        )

        result_text = response.choices[0].message.content.strip()
        print(f"  ✅ GPT Vision 응답:\n{result_text}")

        # 5. JSON 파싱
        # 코드 블록 제거
        if "```json" in result_text:
            result_text = result_text.split("```json")[1].split("```")[0].strip()
        elif "```" in result_text:
            result_text = result_text.split("```")[1].split("```")[0].strip()

        parsed = json.loads(result_text)

        print(f"  ✅ GPT Vision 추출 완료")
        if document_type == "registry":
            print(f"     - 소유자: {parsed.get('owner_name', '')}")
            print(f"     - 주민번호: {parsed.get('owner_rrn_prefix', '')}")
            print(f"     - 주소: {parsed.get('registry_address', '')[:50]}...")
        else:
            print(f"     - 임대인: {parsed.get('landlord_name', '')}")
            print(f"     - 주민번호: {parsed.get('landlord_rrn_prefix', '')}")
            print(f"     - 주소: {parsed.get('contract_address', '')[:50]}...")
            print(f"     - 보증금: {parsed.get('deposit', '')}원")
            print(f"     - 잔금: {parsed.get('balance', '')}원")
            print(f"     - 잔금 지급일: {parsed.get('balance_date', '')}")
            print(f"     - 계약기간: {parsed.get('period_start', '')} ~ {parsed.get('period_end', '')}")

        return parsed

    except json.JSONDecodeError as e:
        print(f"  ❌ GPT Vision 응답 파싱 실패: {e}")
        print(f"     응답 내용: {result_text}")
        return None
    except Exception as e:
        print(f"  ❌ GPT Vision 처리 중 오류: {e}")
        return None


# ============================================
# 테스트용 헬퍼 함수 (개발 단계에서만 사용)
# ============================================


def process_all_pages(pdf_path: str, output_path: str):
    """
    PDF 전체 페이지를 OCR 처리하고 파일에 누적 저장 (테스트용).

    Args:
        pdf_path: 처리할 PDF 파일 경로
        output_path: 결과를 저장할 텍스트 파일 경로
    """
    total_pages = get_pdf_page_count(pdf_path)
    print(f"📄 총 {total_pages}페이지 처리 시작...\n")

    with open(output_path, "w", encoding="utf-8") as f:
        for page_num in range(total_pages):
            try:
                print(f"⏳ 페이지 {page_num + 1}/{total_pages} 처리 중...")

                # 개별 페이지 처리
                result = extract_text_from_pdf(pdf_path)

                if "error" in result:
                    f.write(f"--- PAGE {page_num + 1} ---\n")
                    f.write(f"[ERROR: {result['error']}]\n\n")
                else:
                    f.write(f"--- PAGE {page_num + 1} ---\n")
                    f.write(result["full_text"])
                    f.write("\n\n")

                f.flush()
                print(f"✅ 페이지 {page_num + 1} 완료\n")

            except Exception as e:
                print(f"❌ 페이지 {page_num + 1} 처리 중 에러: {e}")
                f.write(f"--- PAGE {page_num + 1} ---\n")
                f.write(f"[ERROR: {e}]\n\n")
                f.flush()

    print(f"🎉 전체 처리 완료! 결과: {output_path}")


# ============================================
# 메인 테스트 실행
# ============================================

if __name__ == "__main__":
    # 테스트 파일 경로
    test_pdf = "samples/registry.pdf"

    print("=" * 60)
    print("CLOVA OCR 테스트 시작")
    print("=" * 60)

    # extract_text_from_pdf 함수 테스트
    result = extract_text_from_pdf(test_pdf)

    # 에러 체크
    if "error" in result:
        print(f"\n❌ 오류 발생: {result['error']}")
    else:
        # 성공 시 결과 출력
        print(f"\n✅ 추출 완료!")
        print(f"전체 텍스트 길이: {len(result['full_text'])}자")
        print(f"필드 개수: {len(result['fields'])}개")

        # 신뢰도 낮은 필드 찾기
        low_conf_fields = [f for f in result["fields"] if f.get("low_confidence")]
        print(f"신뢰도 낮은 필드: {len(low_conf_fields)}개")

        # 샘플 출력
        print("\n[ 전체 텍스트 미리보기 (앞 300자) ]")
        print(result["full_text"][:300])

        if low_conf_fields:
            print("\n[ 신뢰도 낮은 필드 샘플 (최대 5개) ]")
            for field in low_conf_fields[:5]:
                print(f"  - \"{field['text']}\" (신뢰도: {field['confidence']:.2f})")

    print("\n" + "=" * 60)

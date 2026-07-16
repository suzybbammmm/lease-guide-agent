# [OCR] A담당. B,C는 full_text만 주로 사용, 신뢰도 낮은 필드는 프론트(C)에서 입력칸으로 보완

import os
import base64
import json
import requests
from dotenv import load_dotenv
from pdf2image import convert_from_path
from typing import Dict, List

# 환경 변수 로드
load_dotenv()

# .env에서 CLOVA OCR 설정 불러오기
OCR_URL = os.getenv("CLOVA_OCR_URL")  # API Gateway URL
SECRET_KEY = os.getenv("CLOVA_SECRET_KEY")  # Secret Key
POPPLER_PATH = os.getenv("POPPLER_PATH")  # poppler bin 폴더 (PATH 미등록 시 사용)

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

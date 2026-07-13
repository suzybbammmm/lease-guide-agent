import os, base64, json, requests
from dotenv import load_dotenv
from pdf2image import convert_from_path

load_dotenv()

# .env에 넣어둔 값 불러오기
OCR_URL    = os.getenv("CLOVA_OCR_URL")    # API Gateway URL
SECRET_KEY = os.getenv("CLOVA_SECRET_KEY") # Secret Key
POPPLER_PATH = os.getenv("POPPLER_PATH")   # poppler bin 폴더 (PATH 미등록 시 사용)

def pdf_to_base64(pdf_path: str, page: int = 0) -> str:
    """PDF 첫 페이지를 이미지로 변환 후 base64 인코딩"""
    images = convert_from_path(pdf_path, dpi=200, poppler_path=POPPLER_PATH)
    img = images[page]
    
    # 임시 이미지로 저장 후 base64 변환
    img_path = "temp_page.jpg"
    img.save(img_path, "JPEG")
    
    with open(img_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")

def call_ocr(pdf_path: str, page: int = 0) -> dict:
    """CLOVA OCR API 호출 (특정 페이지)"""
    image_b64 = pdf_to_base64(pdf_path, page)

    payload = {
        "version": "V2",
        "requestId": f"page-{page}",
        "timestamp": 0,
        "images": [
            {
                "format": "jpg",
                "name": f"page_{page}",
                "data": image_b64  # base64 이미지 데이터
            }
        ]
    }

    headers = {
        "X-OCR-SECRET": SECRET_KEY,
        "Content-Type": "application/json"
    }

    response = requests.post(OCR_URL, headers=headers, json=payload)
    return response.json()

def extract_text(ocr_result: dict) -> str:
    """OCR 결과에서 텍스트만 추출"""
    texts = []
    for image in ocr_result.get("images", []):
        for field in image.get("fields", []):
            texts.append(field["inferText"])
    return " ".join(texts)

def get_pdf_page_count(pdf_path: str) -> int:
    """PDF 총 페이지 수 반환"""
    images = convert_from_path(pdf_path, dpi=72, poppler_path=POPPLER_PATH)  # 빠른 카운트를 위해 낮은 DPI
    return len(images)

def process_all_pages(pdf_path: str, output_path: str):
    """PDF 전체 페이지를 OCR 처리하고 파일에 누적 저장

    Args:
        pdf_path: 처리할 PDF 파일 경로
        output_path: 결과를 저장할 텍스트 파일 경로
    """
    # 총 페이지 수 확인
    total_pages = get_pdf_page_count(pdf_path)
    print(f"📄 총 {total_pages}페이지 처리 시작...\n")

    # 출력 파일 열기 (write 모드로)
    with open(output_path, "w", encoding="utf-8") as f:
        for page_num in range(total_pages):
            try:
                print(f"⏳ 페이지 {page_num + 1}/{total_pages} 처리 중...")

                # OCR 호출
                result = call_ocr(pdf_path, page_num)

                # 텍스트 추출
                text = extract_text(result)

                # 페이지 마커와 함께 파일에 쓰기
                f.write(f"--- PAGE {page_num + 1} ---\n")
                f.write(text)
                f.write("\n\n")

                # 즉시 디스크에 쓰기 (중간에 에러나도 이미 처리된 부분은 저장됨)
                f.flush()

                print(f"✅ 페이지 {page_num + 1} 완료 ({len(text)}자)\n")

            except Exception as e:
                print(f"❌ 페이지 {page_num + 1} 처리 중 에러: {e}")
                f.write(f"--- PAGE {page_num + 1} ---\n")
                f.write(f"[ERROR: {e}]\n\n")
                f.flush()
                continue

    print(f"🎉 전체 처리 완료! 결과: {output_path}")

if __name__ == "__main__":
    pdf_path = "samples/registry.pdf"  # 테스트할 파일
    
    print("📄 OCR 호출 중...")
    result = call_ocr(pdf_path)
    
    # 원본 응답 확인 (구조 파악용)
    print("\n[ 원본 응답 구조 ]")
    print(json.dumps(result, ensure_ascii=False, indent=2)[:500])  # 앞 500자만
    
    # 텍스트만 추출
    text = extract_text(result)
    print("\n[ 추출된 텍스트 ]")
    print(text)
    
    # 품질 체크: 핵심 키워드 탐지
    keywords = ["근저당", "전세", "보증금", "임대인", "임차인", "소유자"]
    print("\n[ 키워드 탐지 결과 ]")
    for kw in keywords:
        found = "✅" if kw in text else "❌"
        print(f"  {found} {kw}")
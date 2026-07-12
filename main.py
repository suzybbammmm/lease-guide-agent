import os
from ocr.extractor import process_all_pages

if __name__ == "__main__":
    # 처리할 PDF 파일
    pdf_path = "samples/registry.pdf"

    # 출력 파일 경로
    output_path = "data/extracted_text.txt"

    # data 폴더가 없으면 생성
    os.makedirs("data", exist_ok=True)

    # 전체 페이지 처리
    process_all_pages(pdf_path, output_path)

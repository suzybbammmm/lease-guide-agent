# [MAIN] 실행: uvicorn main:app --reload
# A담당. 엔드포인트 7개, F-1~F-10 전부 여기로 라우팅됨

import os
import shutil
from typing import Optional
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# 내부 모듈 임포트
from agent.state import ContractState, reset_state  # , update_stage
# from agent.nodes import detect_stage_transition, cross_check
# from agent.qa_node import qa_node
# from agent.graph import graph
from ocr.extractor import extract_text_from_pdf
# from rag.retriever import search_relevant_docs
# from schedule.deadlines import get_deadlines

# FastAPI 앱 초기화
app = FastAPI(title="Lease Guide Agent", version="1.0.0")

# 전역 상태 관리 (MVP용 인메모리, 추후 세션DB로 전환)
state: ContractState = reset_state()

# 업로드된 파일 경로 추적 (취소 시 삭제용)
uploaded_file_path: Optional[str] = None

# 업로드 폴더 생성
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ============================================
# Pydantic 모델 정의
# ============================================

# TODO: 추후 구현할 모델들
# class MessageRequest(BaseModel):
#     """채팅 메시지 요청 (F-1, F-7)"""
#     message: str
#     session_id: Optional[str] = "default"
#
#
# class MessageResponse(BaseModel):
#     """채팅 메시지 응답"""
#     reply: str
#     glossary_terms: Optional[list] = []  # F-2용 용어 목록


class AnalyzeResponse(BaseModel):
    """계약서 분석 결과"""
    risk_level: str
    risk_items: list
    contract_summary: str
    low_confidence_fields: list  # OCR 신뢰도 낮은 필드 (F-5)
    missing_fields: list
    owner_name: str
    tenant_name: str


# TODO: 추후 구현할 모델들
# class CrossCheckResponse(BaseModel):
#     """교차검증 결과 (F-6)"""
#     result: str
#     status: str
#
#
# class NotificationResponse(BaseModel):
#     """기한 알림 목록 (F-10)"""
#     deadlines: dict


# ============================================
# 엔드포인트 1: GET / - 메인 페이지 반환
# ============================================

@app.get("/")
async def read_root():
    """
    메인 페이지(index.html)를 반환합니다.
    프론트엔드 진입점 (F-1~F-10 전체 UI).
    """
    return FileResponse("static/index.html")


# ============================================
# 엔드포인트 2: POST /analyze - 계약서 분석
# ============================================

@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze_contract(
    file: UploadFile = File(...),
    market_price: float = Form(...),
    senior_claim_amount: float = Form(0.0)
):
    """
    업로드된 PDF 계약서를 OCR 처리하고 위험도 분석을 수행합니다.

    처리 순서:
    1. PDF 파일 검증
    2. OCR 처리 (ocr/extractor 호출)
    3. low_confidence_fields를 state에 저장
    4. graph.invoke로 전체 분석 파이프라인 실행
    5. 결과 반환 (low_confidence_fields 포함)

    F-3, F-5 담당.
    """
    global state, uploaded_file_path

    # 1. 파일 확장자 검증 (PDF만 허용)
    if not file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=400,
            detail="PDF 파일만 업로드 가능합니다."
        )

    # 2. 파일 저장 (임시 폴더)
    file_path = os.path.join(UPLOAD_DIR, file.filename)
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        uploaded_file_path = file_path  # 추적용
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"파일 저장 실패: {str(e)}"
        )

    # 3. OCR 처리
    ocr_result = extract_text_from_pdf(file_path)

    if "error" in ocr_result:
        raise HTTPException(
            status_code=500,
            detail=ocr_result["error"]
        )

    # 4. OCR 결과를 state에 저장
    state["raw_text"] = ocr_result["full_text"]
    state["market_price"] = market_price
    state["senior_claim_amount"] = senior_claim_amount

    # 5. low_confidence_fields 추출 및 state에 저장
    low_conf_fields = [
        {
            "field": f["text"],
            "value": f["text"],
            "confidence": f["confidence"]
        }
        for f in ocr_result["fields"]
        if f.get("low_confidence", False)
    ]
    state["low_confidence_fields"] = low_conf_fields

    # 6. 그래프 실행 (전체 분석 파이프라인) - TODO: 추후 구현
    # try:
    #     result = graph.invoke(state)
    #
    #     # 7. 결과 반환 (low_confidence_fields 필수 포함)
    #     return AnalyzeResponse(
    #         risk_level=result.get("risk_level", ""),
    #         risk_items=result.get("risk_items", []),
    #         contract_summary=result.get("contract_summary", ""),
    #         low_confidence_fields=low_conf_fields,
    #         missing_fields=result.get("missing_fields", []),
    #         owner_name=result.get("owner_name", ""),
    #         tenant_name=result.get("tenant_name", "")
    #     )
    # except Exception as e:
    #     raise HTTPException(
    #         status_code=500,
    #         detail=f"분석 중 오류 발생: {str(e)}"
    #     )

    # MVP 임시 응답 (그래프 구현 전)
    return AnalyzeResponse(
        risk_level="분석중",
        risk_items=["OCR 처리 완료"],
        contract_summary=f"OCR 텍스트 추출 완료: {len(ocr_result['full_text'])}자",
        low_confidence_fields=low_conf_fields,
        missing_fields=[],
        owner_name="",
        tenant_name=""
    )


# ============================================
# 엔드포인트 3~7: TODO - 추후 구현
# ============================================

# # 엔드포인트 3: POST /sessions/messages - 채팅
# @app.post("/sessions/messages", response_model=MessageResponse)
# async def handle_message(request: MessageRequest):
#     """사용자 메시지를 처리합니다. F-1, F-2, F-7 담당."""
#     pass

# # 엔드포인트 4: GET /terms/{term} - 용어 설명
# @app.get("/terms/{term}")
# async def get_term_definition(term: str):
#     """용어 설명을 RAG 검색으로 조회합니다. F-2 담당."""
#     pass

# # 엔드포인트 5: POST /cross-check - 교차검증
# @app.post("/cross-check", response_model=CrossCheckResponse)
# async def perform_cross_check():
#     """계약서와 등기부등본을 교차검증합니다. F-6 담당."""
#     pass

# # 엔드포인트 6: POST /sessions/{id}/cancel - 계약 취소
# @app.post("/sessions/{id}/cancel")
# async def cancel_session(id: str):
#     """계약을 취소하고 세션을 초기화합니다. F-9 담당."""
#     pass

# # 엔드포인트 7: GET /sessions/{id}/notifications - D-day 알림
# @app.get("/sessions/{id}/notifications", response_model=NotificationResponse)
# async def get_notifications(id: str):
#     """현재 단계에 따른 D-day 기한 목록을 반환합니다. F-10 담당."""
#     pass


# ============================================
# Static 파일 서빙
# ============================================

app.mount("/static", StaticFiles(directory="static"), name="static")


# ============================================
# 서버 실행 (개발용)
# ============================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)

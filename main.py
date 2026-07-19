# [MAIN] 실행: uvicorn main:app --reload
# A담당. 엔드포인트 7개, F-1~F-10 전부 여기로 라우팅됨

import os
import re
import shutil
import warnings
from typing import Optional
from dotenv import load_dotenv

# multiprocessing/loky 경고 억제 (라이브 시연용)
warnings.filterwarnings("ignore", category=UserWarning, message=".*resource_tracker.*")
warnings.filterwarnings("ignore", category=ResourceWarning)
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# .env 파일 로드 (OPENAI_API_KEY, CLOVA_OCR_URL 등)
load_dotenv()

# 내부 모듈 임포트
from agent.state import ContractState, reset_state, update_stage  # Day 3, A: update_stage 활성화
from agent.nodes import (
    detect_stage_transition, cross_check, summarize_registry_ocr,
    calculate_risk_ratio, calculate_jeonse_ratio, classify_ratio_level,
    estimate_guarantee_insurance, generate_final_opinion  # Day 2, A: 최종분석 함수들
)
from agent.qa_node import answer_question  # B 구현 완료로 활성화 (F-1/F-7 자동 라우팅)
from agent.graph import graph  # Day 2, A: 그래프 임포트 활성화
from ocr.extractor import extract_text_from_pdf, extract_table_data_with_gpt_vision
from rag.retriever import search_glossary  # B 구현 완료로 활성화 (F-2)
from schedule.deadlines import calculate_deadlines, format_deadline_message  # Day 3, A: 기한 계산 임포트
from building.report import get_building_violation_status  # Day 2, A: 건물 리포트 연동
from building.market_service import fetch_recent_market_price  # Day 2, A: 실거래가 조회 (B가 report.py에서 분리)

# ============================================
# 유틸리티 함수
# ============================================

def parse_korean_amount(korean_text: str) -> Optional[int]:
    """
    한글 금액 표기를 숫자로 변환합니다.

    예시:
    - "오백만원" → 5000000
    - "사백만원" → 4000000
    - "오천만원" → 50000000
    - "일억" → 100000000
    - "일억이천만원" → 120000000

    Returns:
        변환된 숫자 (실패 시 None)
    """
    if not korean_text:
        return None

    # 한글 숫자 사전
    korean_digits = {
        '일': 1, '이': 2, '삼': 3, '사': 4, '오': 5,
        '육': 6, '칠': 7, '팔': 8, '구': 9
    }

    # 단위 사전
    units = {
        '억': 100000000,
        '천만': 10000000,
        '백만': 1000000,
        '십만': 100000,
        '만': 10000,
        '천': 1000,
        '백': 100,
        '십': 10
    }

    try:
        # "원", "정" 등 제거
        text = korean_text.replace('원', '').replace('정', '').replace(' ', '').strip()
        print(f"    [한글파싱] 입력: '{korean_text}' → 정제: '{text}'")

        total = 0
        current = 0

        i = 0
        while i < len(text):
            # 숫자 확인
            if text[i] in korean_digits:
                current = korean_digits[text[i]]
                print(f"    [한글파싱] 숫자 '{text[i]}' → {current}")
                i += 1

            # 단위 확인 (긴 것부터 매칭)
            unit_matched = False
            for unit_str, unit_value in sorted(units.items(), key=lambda x: -len(x[0])):
                if text[i:i+len(unit_str)] == unit_str:
                    if current == 0:
                        current = 1  # "만원", "억원" 처럼 숫자 없이 단위만 있는 경우
                    print(f"    [한글파싱] 단위 '{unit_str}' ({unit_value}) → total += {current} * {unit_value} = {current * unit_value}")
                    total += current * unit_value
                    current = 0
                    i += len(unit_str)
                    unit_matched = True
                    break

            if not unit_matched:
                i += 1

        # 남은 current 값이 있으면 더함
        if current > 0:
            print(f"    [한글파싱] 남은 current: {current}")
        total += current

        print(f"    [한글파싱] 최종 결과: {total}")
        return total if total > 0 else None

    except Exception as e:
        print(f"  ⚠️ 한글 금액 파싱 실패: {korean_text} - {e}")
        return None


def format_price_in_korean(price_man_won: float) -> str:
    """
    만원 단위 금액을 한국어 형식으로 변환합니다.

    예시:
    - 52500 (만원) → "5억 2,500만원"
    - 12000 (만원) → "1억 2,000만원"
    - 5000 (만원) → "5,000만원"
    - 120000 (만원) → "12억원"
    """
    if price_man_won >= 10000:
        # 억 단위
        eok = int(price_man_won // 10000)
        man = int(price_man_won % 10000)

        if man == 0:
            return f"{eok}억원"
        else:
            return f"{eok}억 {man:,}만원"
    else:
        # 만원 단위만
        return f"{int(price_man_won):,}만원"

# ============================================
# FastAPI 앱 초기화
# ============================================

app = FastAPI(title="Lease Guide Agent", version="1.0.0")

# 전역 상태 관리 (MVP용 인메모리, 추후 세션DB로 전환)
state: ContractState = reset_state()

# 업로드된 파일 경로들 추적 (취소 시 삭제용). 등기부등본/계약서 2개까지 저장될 수 있음
uploaded_file_paths: list = []

# 업로드 폴더 생성
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


# ============================================
# Pydantic 모델 정의
# ============================================

class MessageRequest(BaseModel):
    """채팅 메시지 요청 (F-1, F-7)"""
    message: str
    session_id: Optional[str] = "default"


class MessageResponse(BaseModel):
    """채팅 메시지 응답"""
    reply: str
    glossary_terms: Optional[list] = []  # F-2용 용어 목록


class AnalyzeResponse(BaseModel):
    """계약서 분석 결과"""
    risk_level: str
    risk_items: list
    contract_summary: str
    low_confidence_fields: list  # OCR 신뢰도 낮은 필드 (F-5)
    missing_fields: list
    owner_name: str
    tenant_name: str
    risk_ratio: Optional[float] = None  # 위험 비율 (근저당·선순위 비율)
    seizure_detected: bool = False  # 압류/가압류 감지 플래그
    registry_ocr_data: Optional[dict] = None  # 등기부등본 OCR 원시 데이터 (표제부/갑구/을구)
    contract_ocr_data: Optional[dict] = None  # 계약서 OCR 원시 데이터
    registry_summary: Optional[dict] = None  # 등기부등본 LLM 요약 (표제부/갑구/을구)
    clause_risks: list = []  # 특약 위험도 분석 결과 (F-5)
    cross_check_result: str = ""  # 교차검증 결과 메시지 (F-6)
    cross_check_items: Optional[dict] = None  # 교차검증 항목별 상세 결과 (owner, rrn, address)
    contract_details: Optional[dict] = None  # 계약서 핵심 정보 (표 형식 UI용)
    registry_data: Optional[dict] = None  # 등기부등본 핵심 정보 (주소·채권최고액·압류·소유자, Day2)
    building_data: Optional[dict] = None  # 건물 리포트 (위반건축물 여부, Day2)
    market_data: Optional[dict] = None  # 실거래가 정보 (최근 실거래가, Day2)


class CrossCheckResponse(BaseModel):
    """교차검증 결과 (F-6)"""
    result: str
    status: str


class NotificationResponse(BaseModel):
    """기한 알림 목록 (F-10)"""
    deadlines: dict


class FinalAnalysisResponse(BaseModel):
    """최종 분석 결과 (Day2 신규)"""
    risk_analysis: dict  # 위험도 분석 결과 (risk_ratio 등)
    insurance_estimate: dict  # 보증보험 가입예상
    final_opinion: str  # AI 최종 종합의견


class ChecklistResponse(BaseModel):
    """체크리스트 가이드 (Phase 3)"""
    guide: list  # 절차별 가이드 리스트
    deadlines: dict  # D-Day 정보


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


def _process_pdf_upload(upload_file: UploadFile) -> dict:
    """
    PDF 파일 하나를 저장하고 OCR 처리한다 (등기부등본/계약서 공통 처리 로직).
    """
    if not upload_file.filename.lower().endswith('.pdf'):
        raise HTTPException(
            status_code=400,
            detail="PDF 파일만 업로드 가능합니다."
        )

    file_path = os.path.join(UPLOAD_DIR, upload_file.filename)
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(upload_file.file, buffer)
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"파일 저장 실패: {str(e)}"
        )

    ocr_result = extract_text_from_pdf(file_path)
    if "error" in ocr_result:
        raise HTTPException(
            status_code=500,
            detail=ocr_result["error"]
        )

    return {"path": file_path, "ocr_result": ocr_result}


def _collect_low_confidence_fields(ocr_result: dict) -> list:
    """OCR 결과의 fields 중 신뢰도 낮은 항목만 API 응답 형식으로 변환한다."""
    return [
        {
            "field": f["text"],
            "value": f["text"],
            "confidence": f["confidence"]
        }
        for f in ocr_result["fields"]
        if f.get("low_confidence", False)
    ]


# ============================================
# 엔드포인트 2: POST /analyze - 계약서 분석
# ============================================

@app.post("/analyze", response_model=AnalyzeResponse)
async def analyze_contract(
    registry_file: Optional[UploadFile] = File(None),
    contract_file: Optional[UploadFile] = File(None)
):
    """
    업로드된 등기부등본(registry_file)/계약서(contract_file) PDF를 OCR 처리하고
    위험도 분석을 수행합니다. 두 파일 중 최소 1개는 필수입니다.
    (한쪽만 업로드된 경우는 CLAUDE.md의 "한 문서만 업로드된 교차검증" 예외 케이스로,
    registry_uploaded/contract_uploaded로 구분되어 F-6 cross_check에서 별도 처리됩니다.)

    처리 순서:
    1. PDF 파일 검증 (업로드된 파일별로)
    2. OCR 처리 (ocr/extractor 호출)
    3. registry_text/contract_text/raw_text, low_confidence_fields를 state에 저장
    4. graph.invoke로 전체 분석 파이프라인 실행
    5. 결과 반환 (low_confidence_fields 포함)

    F-3, F-5 담당.
    """
    global state, uploaded_file_paths

    if registry_file is None and contract_file is None:
        raise HTTPException(
            status_code=400,
            detail="등기부등본 또는 계약서 중 최소 1개는 업로드해야 합니다."
        )

    uploaded_file_paths = []
    combined_texts = []
    low_conf_fields = []
    registry_ocr = None
    contract_ocr = None
    # registry_summary(표제부/갑구/을구 LLM 요약)는 등기부등본이 이번 요청에 없으면(=계약서만 올린
    # phase2 호출) None으로 초기화되므로, state에 저장해둔 이전 phase1 결과를 폴백으로 사용한다.
    registry_summary = state.get("registry_summary")
    contract_details = None  # 계약서 핵심 정보 저장용

    # 등기부등본에서 추출한 정보 (registry_data 구성용)
    extracted_address = None
    extracted_owner = None

    # 1. 등기부등본 처리
    if registry_file is not None:
        registry_result = _process_pdf_upload(registry_file)
        uploaded_file_paths.append(registry_result["path"])
        state["registry_text"] = registry_result["ocr_result"]["full_text"]
        state["registry_uploaded"] = True
        combined_texts.append(registry_result["ocr_result"]["full_text"])
        low_conf_fields += _collect_low_confidence_fields(registry_result["ocr_result"])
        registry_ocr = registry_result["ocr_result"]  # OCR 원시 데이터 저장

        # 디버깅: 등기부등본 OCR 텍스트 출력
        print("=" * 80)
        print("[등기부등본 OCR 추출 결과]")
        print("=" * 80)
        print(registry_result["ocr_result"]["full_text"])
        print("=" * 80)

        # 디버깅: 주요 정보 추출 시도
        reg_text = registry_result["ocr_result"]["full_text"]

        print("\n[주요 정보 추출 결과]")
        print("-" * 80)

        # 주소 추출 (우선순위: 시도명 직접 매칭 > 레이블 기반)
        print("\n[주소 추출 시도]")
        address_patterns = [
            # 패턴 1: 시도명으로 시작하는 주소 직접 추출 (가장 우선, 호 있음)
            r"((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)[^【\n]*?\d+호)",
            # 패턴 2: 시도명으로 시작하는 지번 주소 (호 없음, 단독주택/빌라)
            r"((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)특별시|광역시|도\s+\S+(?:시|군|구)\s+\S+(?:동|읍|면|로|길)\s+\d+(?:-\d+)?)",
            # 패턴 3: 소재지 레이블 후 주소 (호 있음)
            r"(?:소재지번|소재지|지번)[:\s]*([^)]*?\d+호)",
            # 패턴 4: 도로명주소 레이블
            r"(?:도로명주소)[:\s)]*([^)]*?(?:\d+호|\d+-\d+))",
        ]

        address_found = False
        for i, pattern in enumerate(address_patterns, 1):
            print(f"패턴 {i} 시도 중...")
            match = re.search(pattern, reg_text)
            if match:
                addr = match.group(1).strip()
                print(f"  ✓ 매칭됨: {addr[:80]}..." if len(addr) > 80 else f"  ✓ 매칭됨: {addr}")

                # 추가 정제 1: 등기부등본 섹션명·괄호·불필요한 내용 제거
                addr_before = addr
                # 1-1. 대괄호([, ]) 및 특수 괄호(【, 】) 이후 모든 내용 제거
                addr = re.sub(r'[\[\]【】].*', '', addr)
                # 1-2. 등기부등본 섹션명 제거 (표제부, 갑구, 을구 등)
                addr = re.sub(r'\s*(?:표\s*제\s*부|갑\s*구|을\s*구).*', '', addr)
                # 1-3. 기존 건물 정보 제거
                addr = re.sub(r'\s*(?:전유부분|토\s*지|건\s*물|지목|면적|구조|용도|내\s*역|건물번호|및).*', '', addr)
                if addr != addr_before:
                    print(f"  → 정제 1단계 (등기부등본 섹션·괄호 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 1단계: {addr}")

                # 추가 정제 2: 레이블 제거
                addr_before = addr
                addr = re.sub(r'^.*?(?:주민등록번호|성\s*명|주\s*소|소유자)\s*', '', addr)
                if addr != addr_before:
                    print(f"  → 정제 2단계 (레이블 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 2단계: {addr}")

                # 추가 정제 3: 시도 이름으로 시작하도록 정리
                addr_match = re.search(r'((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주).*)', addr)
                if addr_match:
                    addr = addr_match.group(1).strip()
                    print(f"  → 정제 3단계 (시도명부터): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 3단계: {addr}")

                # 추가 정제 3-1: 줄바꿈 제거 및 공백 정규화 (OCR 줄바꿈 문제 해결)
                addr_before = addr
                addr = addr.replace('\n', ' ').replace('\r', ' ')  # 줄바꿈을 공백으로
                addr = re.sub(r'\s+', ' ', addr)  # 여러 공백을 하나로
                if addr != addr_before:
                    print(f"  → 정제 3-1단계 (줄바꿈 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 3-1단계: {addr}")

                # 추가 정제 4: 주소 끝 정리
                addr_before = addr

                # 4-1. 괄호 안 건물명 제거 (예: "(예담빌)", "(한일유앤아이)")
                addr = re.sub(r'\s*\([^)]*\)', '', addr)
                if addr != addr_before:
                    print(f"  → 정제 4-1단계 (괄호 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 4-1단계: {addr}")
                    addr_before = addr

                # 4-2. 건물 구조/용도 키워드 제거
                structure_keywords = [
                    r'\s+철근콘크리트조.*',
                    r'\s+평슬래브.*',
                    r'\s+다가구주택.*',
                    r'\s+다세대주택.*',
                    r'\s+아파트.*',
                    r'\s+빌라.*',
                    r'\s+오피스텔.*',
                ]
                for keyword in structure_keywords:
                    addr = re.sub(keyword, '', addr)

                if addr != addr_before:
                    print(f"  → 정제 4-2단계 (건물 구조 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 4-2단계: {addr}")
                    addr_before = addr

                # 4-3. 도로명주소 패턴: "번길 숫자" 또는 "로 숫자" 이후 모든 내용 제거
                # 예: "부산 대학로50번길 67" → 67까지만, "강남대로 123" → 123까지만
                # 패턴 1: "로/길" + 숫자 + "번길" + 번지 (예: "대학로50번길 67")
                # 패턴 2: "로/길" + 번지 (예: "강남대로 123")
                road_address_match = re.search(r'(.+?(?:로|길)\s*\d+번길\s*\d+(?:-\d+)?)', addr)
                if not road_address_match:
                    road_address_match = re.search(r'(.+?(?:로|길)\s*\d+(?:-\d+)?)', addr)

                if road_address_match:
                    addr = road_address_match.group(1).strip()
                    print(f"  → 정제 4-3단계 (도로명 번지까지): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 4-3단계: {addr}")
                    addr_before = addr

                # 4-4. 지번 주소 패턴: "동/읍/면 숫자-숫자" 이후 모든 내용 제거
                # 단, 아파트 동호수(예: "103동 701호")가 있으면 보존
                # 예: "장전동 384-27" → 384-27까지만
                # 예: "상계동 1309 103동 701호" → 103동 701호까지 보존

                # 먼저 아파트 동호수 패턴이 있는지 확인
                apt_unit_pattern = r'\d+동\s*\d+호'
                has_apt_unit = re.search(apt_unit_pattern, addr)

                if has_apt_unit:
                    # 아파트 동호수가 있으면 동호수까지 포함해서 추출
                    jibun_address_match = re.search(r'(.+?(?:동|읍|면|리)\s*\d+(?:-\d+)?\s*\d+동\s*\d+호)', addr)
                    if jibun_address_match and not road_address_match:
                        addr = jibun_address_match.group(1).strip()
                        print(f"  → 정제 4-4단계 (지번+동호수): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 4-4단계: {addr}")
                else:
                    # 동호수가 없으면 기존 로직 (지번까지만)
                    jibun_address_match = re.search(r'(.+?(?:동|읍|면|리)\s*\d+(?:-\d+)?)', addr)
                    if jibun_address_match and not road_address_match:  # 도로명이 없을 때만 지번 적용
                        addr = jibun_address_match.group(1).strip()
                        print(f"  → 정제 4-4단계 (지번 번지까지): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 4-4단계: {addr}")

                # 4-5. 끝에 남은 공백이나 특수문자 제거
                addr = re.sub(r'\s*[^\w가-힣]*$', '', addr).strip()
                if addr != addr_before:
                    print(f"  → 정제 4-5단계 (주소 끝 정리): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 4-5단계: {addr}")

                # 검증: 주소가 너무 짧거나 이상한 단어만 남으면 무효
                invalid_words = ['및', '건물', '내역', '번호', '표시']
                if len(addr) < 10 or addr in invalid_words or not any(c.isdigit() for c in addr):
                    print(f"  ✗ 검증 실패: 유효하지 않은 주소 ({addr})")
                    continue

                print(f"\n📍 최종 소재지: {addr}")
                extracted_address = addr  # registry_data 구성용
                address_found = True
                break
            else:
                print(f"  ✗ 매칭 실패")

        if not address_found:
            print("⚠️  주소 추출 실패 - 모든 패턴이 매칭되지 않았습니다.")

        # 소유자 이름 추출
        owner_patterns = [
            r"소유자[:\s]*([가-힣]{2,4})",
            r"권리자[:\s]*([가-힣]{2,4})",  # 갑구에서 "권리자" 표현도 지원
            r"성명[:\s]*([가-힣]{2,4})",
        ]
        for pattern in owner_patterns:
            match = re.search(pattern, reg_text)
            if match:
                extracted_owner = match.group(1)  # registry_data 구성용
                print(f"👤 소유자: {match.group(1)}")
                break

        # 주민번호 앞자리 추출 (교차검증용)
        extracted_rrn_prefix = ""
        rrn_patterns = [
            r"소유자[^\n]*?([0-9]{6})[-\s]*[1-4]",  # "소유자 홍길동 800101-1"
            r"권리자[^\n]*?([0-9]{6})[-\s]*[1-4]",  # "권리자 홍길동 800101-1"
            r"([0-9]{6})[-\s]*[1-4]",  # "800101-1" 일반 패턴
        ]
        for pattern in rrn_patterns:
            match = re.search(pattern, reg_text)
            if match:
                extracted_rrn_prefix = match.group(1)
                print(f"🆔 주민번호 앞자리: {extracted_rrn_prefix}")
                break

        # 채권최고액 추출
        mortgage_patterns = [
            r"채권최고액[:\s]*금?\s*([0-9,]+)\s*원",
            r"채권최고액[:\s]*([0-9,]+)",
        ]
        for pattern in mortgage_patterns:
            match = re.search(pattern, reg_text)
            if match:
                print(f"⚠️ 채권최고액: {match.group(1)}원")
                break

        print("-" * 80 + "\n")

        # ========== 교차검증용 정보 State에 우선 저장 (정규식 결과) ==========
        state["owner_name"] = extracted_owner if extracted_owner else ""
        state["owner_rrn_prefix"] = extracted_rrn_prefix if extracted_rrn_prefix else ""
        state["registry_address"] = extracted_address if extracted_address else ""

        print(f"\n[등기부등본 정규식 추출 결과 State 저장]")
        print(f"  - 소유자 이름: {state['owner_name'] or '⚠️ 추출 실패'}")
        print(f"  - 주민번호 앞자리: {state['owner_rrn_prefix'] or '⚠️ 추출 실패'}")
        print(f"  - 주소: {state['registry_address'][:50] if state['registry_address'] else '⚠️ 추출 실패'}...\n")

        # 등기부등본 LLM 요약 생성
        registry_summary = summarize_registry_ocr(registry_result["ocr_result"]["full_text"])
        # state에도 저장해, 계약서만 올리는 후속 요청(phase2)에서도 갑구/을구 요약을 재사용할 수 있게 한다
        state["registry_summary"] = registry_summary

        # LLM이 정규식보다 더 나은 결과를 냈으면 교체
        if registry_summary:
            if not state["owner_name"] and registry_summary.get("owner_name"):
                state["owner_name"] = registry_summary.get("owner_name")
                print(f"  ✅ LLM이 소유자 이름 보완: {registry_summary['owner_name']}")

            if not state["owner_rrn_prefix"] and registry_summary.get("owner_rrn_prefix"):
                state["owner_rrn_prefix"] = registry_summary.get("owner_rrn_prefix")
                print(f"  ✅ LLM이 주민번호 보완: {registry_summary['owner_rrn_prefix']}")

            if not state["registry_address"] and registry_summary.get("registry_address"):
                state["registry_address"] = registry_summary.get("registry_address")
                print(f"  ✅ LLM이 주소 보완: {registry_summary['registry_address'][:50]}...")

        # ========== GPT Vision으로 누락된 정보 최종 보완 (하이브리드 OCR 3단계) ==========
        missing_fields = []
        if not state["owner_name"]:
            missing_fields.append("소유자 이름")
        if not state["owner_rrn_prefix"]:
            missing_fields.append("주민번호")
        if not state["registry_address"]:
            missing_fields.append("주소")

        if missing_fields:
            print(f"\n⚠️ 등기부등본에서 {', '.join(missing_fields)} 여전히 누락")
            print("🤖 GPT-4 Vision으로 최종 보완 시도...")

            vision_result = extract_table_data_with_gpt_vision(
                registry_result["path"],
                document_type="registry"
            )

            if vision_result:
                # 누락된 필드만 GPT Vision 결과로 보완
                if not state["owner_name"] and vision_result.get("owner_name"):
                    state["owner_name"] = vision_result["owner_name"]
                    print(f"  ✅ GPT Vision이 소유자 이름 보완: {vision_result['owner_name']}")

                if not state["owner_rrn_prefix"] and vision_result.get("owner_rrn_prefix"):
                    state["owner_rrn_prefix"] = vision_result["owner_rrn_prefix"]
                    print(f"  ✅ GPT Vision이 주민번호 보완: {vision_result['owner_rrn_prefix']}")

                if not state["registry_address"] and vision_result.get("registry_address"):
                    state["registry_address"] = vision_result["registry_address"]
                    print(f"  ✅ GPT Vision이 주소 보완: {vision_result['registry_address'][:50]}...")

        print(f"\n[완료] 등기부등본 교차검증 정보 최종 State:")
        print(f"  - 소유자 이름: {state['owner_name'] or '❌ 미추출'}")
        print(f"  - 주민번호 앞자리: {state['owner_rrn_prefix'] or '❌ 미추출'}")
        print(f"  - 주소: {(state['registry_address'][:50] + '...') if state['registry_address'] else '❌ 미추출'}\n")
    else:
        # ⚠️ 계약서만 업로드된 경우: 이전에 저장된 등기부등본 정보는 유지해야 함!
        # registry_uploaded가 이미 True이면 (등기부등본을 먼저 업로드했으면) 정보 유지
        if not state.get("registry_uploaded", False):
            # 등기부등본이 한 번도 업로드되지 않은 경우에만 초기화
            state["registry_text"] = ""
            state["registry_uploaded"] = False
            state["owner_name"] = ""
            state["owner_rrn_prefix"] = ""
            state["registry_address"] = ""
        else:
            # 등기부등본이 이미 업로드되어 있으면 정보 유지
            print(f"\n[INFO] 이전에 업로드한 등기부등본 정보 유지:")
            print(f"  - 소유자 이름: {state['owner_name'] or '❌ 미추출'}")
            print(f"  - 주민번호 앞자리: {state['owner_rrn_prefix'] or '❌ 미추출'}")
            print(f"  - 주소: {(state['registry_address'][:50] + '...') if state['registry_address'] else '❌ 미추출'}\n")

    # 2. 계약서 처리
    if contract_file is not None:
        contract_result = _process_pdf_upload(contract_file)
        uploaded_file_paths.append(contract_result["path"])
        state["contract_text"] = contract_result["ocr_result"]["full_text"]
        state["contract_uploaded"] = True
        combined_texts.append(contract_result["ocr_result"]["full_text"])
        low_conf_fields += _collect_low_confidence_fields(contract_result["ocr_result"])
        contract_ocr = contract_result["ocr_result"]  # OCR 원시 데이터 저장

        # 디버깅: 계약서 OCR 텍스트 출력
        # print("=" * 80)
        # print("[계약서 OCR 추출 결과]")
        # print("=" * 80)
        # print(contract_result["ocr_result"]["full_text"])
        # print("=" * 80)

        # 디버깅: 주요 정보 추출 시도
        text = contract_result["ocr_result"]["full_text"]

        print("\n[주요 정보 추출 결과]")
        print("-" * 80)

        # 계약서 핵심 정보 저장용 dict 초기화
        contract_details = {
            "contract_type": None,
            "address": None,
            "deposit": None,
            "monthly_rent": None,
            "period_start": None,
            "period_end": None,
            "period_years": None,  # 계약 기간 (연수)
            "move_in_date": None,
            "balance_date": None,  # 잔금 지급일
            "landlord_name": None,
            "landlord_rrn_prefix": None,  # 임대인 주민등록번호 앞자리 (교차검증용으로 추출된 값 재사용)
            "tenant_name": None,
            "special_terms_count": 0,
            "brokerage_fee": None
        }

        # 주소 추출 (우선순위: 시도명 직접 매칭 > 레이블 기반)
        print("\n[주소 추출 시도]")
        address_patterns = [
            # 패턴 1: 시도명으로 시작하는 주소 직접 추출 (가장 우선, 호 있음)
            r"((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)[^【\n]*?\d+호)",
            # 패턴 2: 시도명으로 시작하는 지번 주소 (호 없음, 단독주택/빌라)
            r"((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)특별시|광역시|도\s+\S+(?:시|군|구)\s+\S+(?:동|읍|면|로|길)\s+\d+(?:-\d+)?)",
            # 패턴 3: 소재지 레이블 후 주소
            r"(?:소재지|주소|부동산의?\s*표시)[:\s]*([^)]*?(?:\d+호|\d+-\d+))",
            # 패턴 4: 도로명주소/지번주소 레이블
            r"(?:도로명주소|지번주소)[:\s)]*([^)]*?(?:\d+호|\d+-\d+))",
        ]

        address_found = False
        for i, pattern in enumerate(address_patterns, 1):
            print(f"패턴 {i} 시도 중...")
            match = re.search(pattern, text)
            if match:
                addr = match.group(1).strip()
                print(f"  ✓ 매칭됨: {addr[:80]}..." if len(addr) > 80 else f"  ✓ 매칭됨: {addr}")

                # 추가 정제 1: 불필요한 내용 제거
                addr_before = addr
                addr = re.sub(r'\s*(?:토\s*지|건\s*물|지목|면적|구조|용도|임차할|내\s*역|건물번호|및).*', '', addr)
                if addr != addr_before:
                    print(f"  → 정제 1단계 (건물 정보 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 1단계: {addr}")

                # 추가 정제 2: 레이블 제거
                addr_before = addr
                addr = re.sub(r'^.*?(?:주민등록번호|성\s*명|주\s*소|임차인|임대인|소유자)\s*', '', addr)
                if addr != addr_before:
                    print(f"  → 정제 2단계 (레이블 제거): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 2단계: {addr}")

                # 추가 정제 3: 시도 이름으로 시작하도록 정리
                addr_match = re.search(r'((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주).*)', addr)
                if addr_match:
                    addr = addr_match.group(1).strip()
                    print(f"  → 정제 3단계 (시도명부터): {addr[:80]}..." if len(addr) > 80 else f"  → 정제 3단계: {addr}")

                # 검증: 주소가 너무 짧거나 이상한 단어만 남으면 무효
                invalid_words = ['및', '건물', '내역', '번호', '표시']
                if len(addr) < 10 or addr in invalid_words or not any(c.isdigit() for c in addr):
                    print(f"  ✗ 검증 실패: 유효하지 않은 주소 ({addr})")
                    continue

                print(f"\n📍 최종 주소: {addr}")
                contract_details["address"] = addr
                address_found = True
                break
            else:
                print(f"  ✗ 매칭 실패")

        if not address_found:
            print("⚠️  주소 추출 실패 - 모든 패턴이 매칭되지 않았습니다.")

        # 계약 기간 추출 (개선: 시작일/종료일 다양한 형식 대응)
        period_patterns = [
            # 패턴 1: 시작일 ~ 종료일 명시
            r"(?:계약기간|임대차기간)[:\s]*(\d{4})[년\s.-]+(\d{1,2})[월\s.-]+(\d{1,2})일?\s*(?:부터|~|-)?\s*(\d{4})[년\s.-]+(\d{1,2})[월\s.-]+(\d{1,2})일?",
            # 패턴 2: "인도일로부터 ~ 종료일까지" (시작일 = 잔금일)
            r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일까지 임차인에게 인도하고[^0-9]*?(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일까지",
            # 패턴 3: 종료일만 명시된 경우
            r"임대차기간[^0-9]*?(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일까지",
        ]
        start_date = None
        end_date = None

        for i, pattern in enumerate(period_patterns):
            match = re.search(pattern, text)
            if match:
                groups = match.groups()
                if i == 0 and len(groups) >= 6:  # 패턴 1
                    start_str = f"{groups[0]}.{groups[1].zfill(2)}.{groups[2].zfill(2)}"
                    end_str = f"{groups[3]}.{groups[4].zfill(2)}.{groups[5].zfill(2)}"
                    print(f"📅 계약기간: {start_str} ~ {end_str}")
                    contract_details["period_start"] = start_str
                    contract_details["period_end"] = end_str
                    break
                elif i == 1 and len(groups) >= 6:  # 패턴 2
                    start_str = f"{groups[0]}.{groups[1].zfill(2)}.{groups[2].zfill(2)}"
                    end_str = f"{groups[3]}.{groups[4].zfill(2)}.{groups[5].zfill(2)}"
                    print(f"📅 인도일: {start_str} / 종료일: {end_str}")
                    contract_details["move_in_date"] = start_str
                    contract_details["period_end"] = end_str
                    break
                elif i == 2 and len(groups) >= 3:  # 패턴 3
                    end_str = f"{groups[0]}.{groups[1].zfill(2)}.{groups[2].zfill(2)}"
                    print(f"📅 계약종료일: {end_str}")
                    contract_details["period_end"] = end_str
                    break

        # 보증금 추출 (개선: 한글 금액 우선 파싱, 괄호 안 금액은 검증용)
        # "금 오백만원정(₩ 5,000,000)" 같은 패턴에서 한글("오백만원")을 우선 사용
        deposit_amount = None

        # 1단계: 한글 금액 추출 시도
        # "보증금 -> 금 오백만원정(₩ 5,000,000)" 또는 "보증금: 금 오백만원정(₩ 5,000,000)" 패턴
        korean_amount_match = re.search(r"보증금[^\)]*?금\s*([가-힣]+)", text)
        if korean_amount_match:
            korean_text = korean_amount_match.group(1)
            print(f"  [디버그] 한글 금액 매칭: '{korean_text}'")
            # "원", "정" 등이 포함될 수 있으므로 정제
            korean_text_clean = korean_text.replace('원', '').replace('정', '').strip()
            print(f"  [디버그] 정제 후: '{korean_text_clean}'")
            parsed_amount = parse_korean_amount(korean_text_clean)
            print(f"  [디버그] 파싱 결과: {parsed_amount}")
            if parsed_amount:
                deposit_amount = str(parsed_amount)  # 쉼표 없는 순수 숫자
                print(f"💰 보증금 (한글 파싱): {korean_text} → {deposit_amount}원")
                contract_details["deposit"] = deposit_amount
            else:
                print(f"  [디버그] 한글 파싱 실패, 2단계로 진행")
        else:
            print(f"  [디버그] 한글 금액 패턴 매칭 실패, 2단계로 진행")

        # 2단계: 한글 파싱 실패 시 괄호 안 숫자 추출
        if not deposit_amount:
            print(f"  [디버그] 2단계 숫자 패턴 매칭 시작...")
            deposit_patterns = [
                r"보증금[^(]*\([₩\s\\]*([0-9,]+)\)",  # 괄호 안 숫자 우선 (₩ 5,000,000)
                r"보증금[:\s]*금\s*([0-9,]+)\s*원",
                r"보증금[:\s]*([0-9,]+)\s*원",
            ]
            for i, pattern in enumerate(deposit_patterns):
                match = re.search(pattern, text)
                if match:
                    print(f"  [디버그] 패턴 {i+1} 매칭 성공: '{match.group(1)}'")
                    deposit_amount = match.group(1).replace(",", "")  # 쉼표 제거!
                    print(f"💰 보증금 (숫자 추출): {match.group(1)} → {deposit_amount}원 (쉼표 제거)")
                    contract_details["deposit"] = deposit_amount
                    break

            if not deposit_amount:
                print(f"  [디버그] 모든 보증금 패턴 매칭 실패!")

        # 월세 추출 (개선: "해당 없음" 체크)
        if re.search(r"차임\s*\(월세\)\s*해당\s*없음", text):
            print(f"💵 월세: 0원 (전세)")
            contract_details["monthly_rent"] = "0"
            contract_details["contract_type"] = "전세"
        else:
            rent_patterns = [
                r"차임\s*\(월세\)[^0-9]*?\(₩\s*([0-9,]+)\)",  # 괄호 안 숫자
                r"(?:월세|차임)[:\s]*금\s*([0-9,]+)\s*원",
                r"(?:월세|차임)[:\s]*([0-9,]+)\s*원",
            ]
            rent_found = False
            for pattern in rent_patterns:
                match = re.search(pattern, text)
                if match:
                    rent_amount = match.group(1)
                    print(f"💵 월세: {rent_amount}원")
                    contract_details["monthly_rent"] = rent_amount
                    contract_details["contract_type"] = "월세"
                    rent_found = True
                    break
            if not rent_found:
                # 월세 패턴을 찾지 못했지만 해당없음도 아니면 전세로 추정
                contract_details["contract_type"] = "전세"
                contract_details["monthly_rent"] = "0"

        # 잔금 추출 (보증금과 동일한 방식: 한글 우선, 숫자는 검증용)
        balance_amount = None

        # 1단계: 한글 금액 추출 시도
        korean_balance_match = re.search(r"잔금[^\)]*?금\s*([가-힣]+)", text)
        if korean_balance_match:
            korean_text = korean_balance_match.group(1)
            print(f"  [디버그] 잔금 한글 매칭: '{korean_text}'")
            # "원", "정" 등이 포함될 수 있으므로 정제
            korean_text_clean = korean_text.replace('원', '').replace('정', '').strip()
            print(f"  [디버그] 잔금 정제 후: '{korean_text_clean}'")
            parsed_balance = parse_korean_amount(korean_text_clean)
            print(f"  [디버그] 잔금 파싱 결과: {parsed_balance}")
            if parsed_balance:
                balance_amount = str(parsed_balance)  # 쉼표 없는 순수 숫자
                print(f"💳 잔금 (한글 파싱): {korean_text} → {balance_amount}원")
                contract_details["balance"] = balance_amount
            else:
                print(f"  [디버그] 잔금 한글 파싱 실패, 2단계로 진행")
        else:
            print(f"  [디버그] 잔금 한글 패턴 매칭 실패, 2단계로 진행")

        # 2단계: 한글 파싱 실패 시 괄호 안 숫자 추출
        if not balance_amount:
            print(f"  [디버그] 잔금 2단계 숫자 패턴 매칭 시작...")
            balance_patterns = [
                r"잔금[^(]*\([₩\s\\]*([0-9,]+)\)",  # 괄호 안 숫자 (₩ 4,000,000)
                r"잔금[:\s]*금\s*([0-9,]+)\s*원",
                r"잔금[:\s]*([0-9,]+)\s*원",
            ]
            for i, pattern in enumerate(balance_patterns):
                match = re.search(pattern, text)
                if match:
                    print(f"  [디버그] 잔금 패턴 {i+1} 매칭 성공: '{match.group(1)}'")
                    balance_amount = match.group(1).replace(",", "")  # 쉼표 제거!
                    print(f"💳 잔금 (숫자 추출): {match.group(1)} → {balance_amount}원 (쉼표 제거)")
                    contract_details["balance"] = balance_amount
                    break

            if not balance_amount:
                print(f"  [디버그] 모든 잔금 패턴 매칭 실패!")

        # 특약사항 추출 (간단한 확인)
        special_match = re.search(r"특약(?:사항)?[:：\s]*([\s\S]{0,200})", text)
        if special_match:
            special_text = special_match.group(1).strip()
            if special_text and len(special_text) > 10:
                # print(f"📝 특약사항: {special_text[:100]}{'...' if len(special_text) > 100 else ''}")
                # 특약사항 개수 추정 (• 또는 숫자. 로 시작하는 항목 수)
                special_items = len(re.findall(r'(?:^|\n)\s*(?:•|\d+\.)', special_text))
                if special_items > 0:
                    contract_details["special_terms_count"] = special_items
            else:
                print(f"📝 특약사항: (특약 없음 또는 다음 페이지)")
        else:
            print(f"📝 특약사항: (특약란 미발견 - OCR 다음 페이지 필요)")

        # 임대인/임차인 이름 추출
        landlord_match = re.search(r"임대인[^\n]*?성\s*명[:\s]*([가-힣]{2,4})", text)
        if landlord_match:
            contract_details["landlord_name"] = landlord_match.group(1)
            print(f"👤 임대인: {landlord_match.group(1)}")

        tenant_match = re.search(r"임차인[^\n]*?성\s*명[:\s]*([가-힣]{2,4})", text)
        if tenant_match:
            contract_details["tenant_name"] = tenant_match.group(1)
            print(f"👥 임차인: {tenant_match.group(1)}")

        # 중개보수 추출
        brokerage_patterns = [
            r"중개보수[^0-9]*?([0-9,]+)\s*원",
            r"중개\s*수수료[^0-9]*?([0-9,]+)\s*원",
        ]
        for pattern in brokerage_patterns:
            match = re.search(pattern, text)
            if match:
                contract_details["brokerage_fee"] = match.group(1)
                print(f"🏦 중개보수: {match.group(1)}원")
                break

        print("-" * 80 + "\n")

        # 계약서 PDF 경로 state에 저장 (summarize_contract에서 사용 가능하도록)
        state["contract_pdf_path"] = contract_result["path"]

        # GPT Vision으로 계약서 정보 미리 추출 시도 (하이브리드 OCR)
        # summarize_contract에서 사용할 정보를 미리 추출해서 저장
        print("\n🤖 GPT-4 Vision으로 계약서 표 데이터 추출 시도...")
        vision_contract_result = extract_table_data_with_gpt_vision(
            contract_result["path"],
            document_type="contract"
        )

        if vision_contract_result:
            # GPT Vision 결과를 state에 미리 저장 (summarize_contract가 참고할 수 있도록)
            state["gpt_vision_landlord_name"] = vision_contract_result.get("landlord_name", "")
            state["gpt_vision_landlord_rrn"] = vision_contract_result.get("landlord_rrn_prefix", "")
            state["gpt_vision_contract_address"] = vision_contract_result.get("contract_address", "")

            # 보증금, 잔금, 계약기간 정보도 저장
            state["gpt_vision_deposit"] = vision_contract_result.get("deposit", "")
            state["gpt_vision_balance"] = vision_contract_result.get("balance", "")
            state["gpt_vision_balance_date"] = vision_contract_result.get("balance_date", "")
            state["gpt_vision_period_start"] = vision_contract_result.get("period_start", "")
            state["gpt_vision_period_end"] = vision_contract_result.get("period_end", "")

            print(f"  ✅ GPT Vision 계약서 정보 추출 완료")

            # contract_details에도 반영하되, 보증금은 정규식으로 이미 읽어온 값이 있으면 그걸 우선한다.
            # GPT Vision은 이미지 재판독 과정에서 큰 자릿수 숫자의 0을 하나 빠뜨리는 경우가 있어
            # (예: 500,000,000 → 50000000), 정규식 결과가 없을 때만 폴백으로 사용한다.
            if vision_contract_result.get("deposit") and not contract_details.get("deposit"):
                contract_details["deposit"] = vision_contract_result.get("deposit")
                print(f"  💰 보증금 (GPT Vision, 정규식 결과 없어 폴백 사용): {vision_contract_result.get('deposit')}원")
            elif vision_contract_result.get("deposit"):
                # 정규식 결과와 GPT Vision 결과 비교 (0 개수 오류 감지)
                regex_deposit = contract_details.get('deposit', '').replace(',', '')
                vision_deposit = vision_contract_result.get('deposit', '').replace(',', '')
                if regex_deposit != vision_deposit:
                    print(f"  ⚠️ 보증금 불일치 감지! 정규식: {contract_details.get('deposit')}원 vs GPT Vision: {vision_contract_result.get('deposit')}원")
                    print(f"  → 정규식 추출값(한글 금액 우선 파싱)을 사용합니다.")
                else:
                    print(f"  ✅ 보증금 일치 확인: {contract_details.get('deposit')}원")

            # 잔금도 동일하게 처리
            if vision_contract_result.get("balance") and not contract_details.get("balance"):
                contract_details["balance"] = vision_contract_result.get("balance")
                print(f"  💳 잔금 (GPT Vision, 정규식 결과 없어 폴백 사용): {vision_contract_result.get('balance')}원")
            elif vision_contract_result.get("balance"):
                # 정규식 결과와 GPT Vision 결과 비교
                regex_balance = contract_details.get('balance', '').replace(',', '')
                vision_balance = vision_contract_result.get('balance', '').replace(',', '')
                if regex_balance != vision_balance:
                    print(f"  ⚠️ 잔금 불일치 감지! 정규식: {contract_details.get('balance')}원 vs GPT Vision: {vision_contract_result.get('balance')}원")
                    print(f"  → 정규식 추출값(한글 금액 우선 파싱)을 사용합니다.")
                else:
                    print(f"  ✅ 잔금 일치 확인: {contract_details.get('balance')}원")

            if vision_contract_result.get("balance_date"):
                contract_details["balance_date"] = vision_contract_result.get("balance_date")
                print(f"  📅 잔금 지급일 (GPT Vision): {vision_contract_result.get('balance_date')}")

            if vision_contract_result.get("period_start"):
                contract_details["period_start"] = vision_contract_result.get("period_start")
                print(f"  📅 계약 시작일 (GPT Vision): {vision_contract_result.get('period_start')}")

            if vision_contract_result.get("period_end"):
                contract_details["period_end"] = vision_contract_result.get("period_end")
                print(f"  📅 계약 종료일 (GPT Vision): {vision_contract_result.get('period_end')}")
    else:
        state["contract_text"] = ""
        state["contract_uploaded"] = False
        state["contract_pdf_path"] = ""

    # 3. raw_text는 전체 분석 호환용 결합 텍스트로만 사용 (state.py 주석 기준)
    state["raw_text"] = "\n\n".join(combined_texts)
    state["low_confidence_fields"] = low_conf_fields

    # 4. 그래프 실행 (전체 분석 파이프라인)
    try:
        # 등기부등본과 계약서 중 하나만 업로드된 경우에 맞게 Stage 설정
        if registry_file is not None and contract_file is None:
            # 등기부등본만 업로드 → Phase 1 실행
            print("[INFO] Phase 1 (등기부등본 분석) 실행 중...")
            state["stage"] = "등기부등본분석중"
        elif contract_file is not None and registry_file is None:
            # 계약서만 업로드 → Phase 2 실행
            print("[INFO] Phase 2 (계약서 검토) 실행 중...")
            state["stage"] = "계약서검토중"
        else:
            # 둘 다 업로드된 경우는 에러 (UI에서 차단되어야 함)
            raise HTTPException(
                status_code=400,
                detail="등기부등본과 계약서는 순서대로 업로드해주세요. 한 번에 하나씩만 업로드 가능합니다."
            )

        # 그래프 실행
        result = graph.invoke(
            state,
            config={
                "recursion_limit": 10,  # ADR-0003: 무한루프 방지
                "configurable": {"thread_id": "default"}  # MVP용 기본 thread_id
            }
        )

        # ========== graph.invoke() 결과를 전역 state에 반영 (교차검증용 필드 포함) ==========
        # 등기부등본 정보 (등기부등본 업로드 시)
        if result.get("owner_name"):
            state["owner_name"] = result["owner_name"]
        if result.get("owner_rrn_prefix"):
            state["owner_rrn_prefix"] = result["owner_rrn_prefix"]
        if result.get("registry_address"):
            state["registry_address"] = result["registry_address"]

        # 계약서 정보 (계약서 업로드 시 - summarize_contract()에서 저장한 값)
        if result.get("landlord_name"):
            state["landlord_name"] = result["landlord_name"]
            print(f"[INFO] 전역 state에 landlord_name 반영: {result['landlord_name']}")
        if result.get("landlord_rrn_prefix"):
            state["landlord_rrn_prefix"] = result["landlord_rrn_prefix"]
            print(f"[INFO] 전역 state에 landlord_rrn_prefix 반영: {result['landlord_rrn_prefix']}")
        if result.get("contract_address"):
            state["contract_address"] = result["contract_address"]
            print(f"[INFO] 전역 state에 contract_address 반영: {result['contract_address'][:50]}...")
        if result.get("tenant_name"):
            state["tenant_name"] = result["tenant_name"]
        if result.get("contract_date"):
            state["contract_date"] = result["contract_date"]
        if result.get("balance_date"):
            state["balance_date"] = result["balance_date"]
        if result.get("move_in_date"):
            state["move_in_date"] = result["move_in_date"]
        if result.get("brokerage_fee"):
            state["brokerage_fee"] = result["brokerage_fee"]
        if result.get("deposit_amount") is not None:
            state["deposit_amount"] = result["deposit_amount"]
            print(f"[INFO] 전역 state에 deposit_amount 반영: {result['deposit_amount']}만원")

        # 기타 분석 결과도 반영
        state["risk_level"] = result.get("risk_level", "")
        state["risk_items"] = result.get("risk_items", [])
        state["risk_ratio"] = result.get("risk_ratio", 0.0)
        state["contract_summary"] = result.get("contract_summary", "")
        state["clause_risks"] = result.get("clause_risks", [])
        state["missing_fields"] = result.get("missing_fields", [])
        state["cross_check_result"] = result.get("cross_check_result", "")
        state["cross_check_items"] = result.get("cross_check_items")

        # ⚠️ 중요: 압류 감지 결과도 전역 state에 반영
        # result는 그래프 실행 후 반환된 state이므로 seizure_detected가 포함되어 있음
        seizure_from_result = result.get("seizure_detected", False)

        # 추가 안전장치: risk_items에 압류 키워드가 있으면 seizure_detected를 무조건 True로 설정
        if not seizure_from_result:
            risk_items = result.get("risk_items", [])
            for item in risk_items:
                if isinstance(item, str) and any(keyword in item for keyword in ['압류', '가압류', '가처분', '경매']):
                    seizure_from_result = True
                    print(f"[WARNING] main.py - risk_items에서 압류 키워드 발견, seizure_detected를 True로 강제 설정")
                    print(f"[WARNING] main.py - 해당 항목: {item}")
                    break

        state["seizure_detected"] = seizure_from_result
        print(f"[INFO] 전역 state에 seizure_detected 반영: {seizure_from_result}")
        print(f"[DEBUG] main.py - 최종 seizure_detected: {seizure_from_result}")

        # ========== Day2: 등기부등본 분석 완료 시 자동 파이프라인 ==========
        # 1. registry_data 구성 (등기부등본이 업로드된 경우에만)
        if registry_file is not None and extracted_address:
            print("\n" + "=" * 80)
            print("[등기부등본 분석 후 자동 파이프라인 실행]")
            print("=" * 80)

            # result에서 분석 결과 가져오기
            max_claim_amount = 0.0
            # nodes.py의 analyze_risk()가 raw_text에서 채권최고액을 추출하므로 result에서 가져옴
            risk_items = result.get("risk_items", [])
            print(f"\n[DEBUG] main.py - risk_items 전체 내용:")
            for idx, item in enumerate(risk_items):
                print(f"  [{idx}] {item}")

            for item in risk_items:
                if "근저당" in item or "채권최고액" in item:
                    print(f"[DEBUG] main.py - 근저당/채권최고액 항목 발견: {item}")
                    # "근저당이 설정되어 있습니다 (채권최고액 약 50,000,000원)" 형식에서 숫자 추출
                    # 원 단위로 저장되어 있으므로 만원 단위로 변환 필요
                    amount_match = re.search(r"([0-9,]+)\s*원", item)
                    if amount_match:
                        amount_in_won = float(amount_match.group(1).replace(",", ""))
                        max_claim_amount = amount_in_won / 10000  # 원 → 만원 변환
                        print(f"[DEBUG] main.py - 채권최고액 추출 성공: {amount_in_won}원 = {max_claim_amount}만원")
                        break
                    else:
                        print(f"[DEBUG] main.py - 채권최고액 숫자 추출 실패 (패턴 불일치)")

            if max_claim_amount == 0.0:
                print(f"[DEBUG] main.py - 채권최고액 추출 실패 (risk_items에서 근저당/채권최고액 항목 없음)")

            # 2. 건물 리포트 조회 (위반건축물 여부)
            # get_building_violation_status()는 조회 실패 시에도 예외를 던지지 않고
            # is_violation_building=None으로 반환하므로, 그 경우에는 building_data
            # 자체를 None으로 저장해 프론트가 "확인할 수 없습니다"로 표시하게 한다.
            print(f"\n[건물 리포트 조회] 주소: {extracted_address}")
            try:
                violation_result = get_building_violation_status(extracted_address)
                if violation_result["is_violation_building"] is None:
                    state["building_data"] = None
                    print(f"⚠️  건물 리포트 조회 실패: {violation_result.get('detail', '')}")
                else:
                    building_data = {
                        "is_violation_building": violation_result["is_violation_building"],
                        "usage_type": violation_result["usage_type"],
                        "detail": violation_result.get("detail", "")
                    }
                    state["building_data"] = building_data
                    print(f"✓ building_data 저장 완료: {building_data}")
            except Exception as e:
                print(f"⚠️  건물 리포트 조회 실패: {e}")
                state["building_data"] = None

            # 3. 등기부등본 주소 실거래가 조회 (건물 리포트용)
            print(f"\n[등기부등본 주소 실거래가 조회 - 건물 리포트용]")
            print(f"  주소: {extracted_address}")
            registry_market_price = None
            registry_transaction_date = None
            try:
                trade_result = fetch_recent_market_price(extracted_address)
                if trade_result is None:
                    print("⚠️  등기부등본 주소 실거래가 조회 실패: 최근 매매 실거래가를 조회할 수 없습니다")
                else:
                    registry_market_price = trade_result["market_price"]
                    registry_transaction_date = trade_result["transaction_date"]
                    print(f"✓ 등기부등본 주소 실거래가 조회 완료: {registry_market_price:,.0f}만원 ({registry_transaction_date[:4]}년 {registry_transaction_date[4:6]}월)")
            except Exception as e:
                print(f"⚠️  등기부등본 주소 실거래가 조회 실패: {e}")

            # registry_data 구성 (건물 리포트용 - 실거래가 포함)
            # ⚠️ seizure_detected는 state에서 읽기 (그래프 실행 후 state에 반영됨)
            registry_data = {
                "address": extracted_address,
                "max_claim_amount": max_claim_amount,
                "seizure_detected": state.get("seizure_detected", False),  # state에서 읽기
                "owner_name": extracted_owner or result.get("owner_name", ""),
                "market_price": registry_market_price,  # 등기부등본 주소 실거래가 (건물 리포트용)
                "transaction_date": registry_transaction_date
            }
            state["registry_data"] = registry_data
            print(f"✓ registry_data 구성 완료:")
            print(f"  - address: {registry_data['address']}")
            print(f"  - max_claim_amount: {registry_data['max_claim_amount']}만원")
            print(f"  - seizure_detected: {registry_data['seizure_detected']} (state에서 읽음)")
            print(f"  - state['seizure_detected']: {state.get('seizure_detected', False)}")
            print(f"  - owner_name: {registry_data['owner_name']}")
            print(f"  - market_price: {registry_data['market_price']}만원")
            print(f"  - transaction_date: {registry_data['transaction_date']}")

            # market_data는 등기부등본 주소 실거래가로 초기화 (계약서 업로드 시 갱신됨)
            if registry_market_price is not None:
                # 가격을 읽기 쉬운 한국어 형식으로 변환
                price_formatted = format_price_in_korean(registry_market_price)
                # 월에서 앞의 0 제거 (07월 → 7월)
                year = registry_transaction_date[:4]
                month = str(int(registry_transaction_date[4:6]))  # 07 → 7

                state["market_data"] = {
                    "market_price": registry_market_price,
                    "transaction_date": registry_transaction_date,
                    "detail": f"{price_formatted}<br>({year}년 {month}월 거래)",
                    "source": "registry"  # 어느 주소로 조회했는지 표시
                }
                print(f"✓ market_data 초기화 완료 (등기부등본 주소): {state['market_data']}")
            else:
                state["market_data"] = None

            print("=" * 80 + "\n")

        # 5. 결과 반환 (low_confidence_fields 및 OCR 원시 데이터, LLM 요약 포함)
        risk_ratio_value = result.get("risk_ratio", None)
        # ⚠️ seizure_detected는 이미 state에 반영했으므로 state에서 읽기
        seizure_detected_value = state.get("seizure_detected", False)
        print(f"[DEBUG] main.py - risk_ratio 값: {risk_ratio_value} (타입: {type(risk_ratio_value)})")
        print(f"[DEBUG] main.py - risk_level 값: {result.get('risk_level', '')}")
        print(f"[DEBUG] main.py - seizure_detected 값 (state에서 읽음): {seizure_detected_value}")

        # ========== State에서 추출한 정확한 값으로 contract_details 업데이트 ==========
        # nodes.py의 summarize_contract()에서 정규식으로 추출한 값을 우선 사용
        if contract_details:
            # 임대인/임차인 (State 우선)
            if result.get("landlord_name"):
                contract_details["landlord_name"] = result.get("landlord_name")
                print(f"[DEBUG] main.py - contract_details 업데이트: landlord_name = {result.get('landlord_name')}")

            if result.get("landlord_rrn_prefix"):
                contract_details["landlord_rrn_prefix"] = result.get("landlord_rrn_prefix")
                print(f"[DEBUG] main.py - contract_details 업데이트: landlord_rrn_prefix = {result.get('landlord_rrn_prefix')}")

            if result.get("tenant_name"):
                contract_details["tenant_name"] = result.get("tenant_name")
                print(f"[DEBUG] main.py - contract_details 업데이트: tenant_name = {result.get('tenant_name')}")

            # 중개보수 (State 우선)
            if result.get("brokerage_fee"):
                contract_details["brokerage_fee"] = result.get("brokerage_fee")
                print(f"[DEBUG] main.py - contract_details 업데이트: brokerage_fee = {result.get('brokerage_fee')}")

            # contract_summary에서 period/balance_date 파싱
            summary = result.get("contract_summary", "")

            # 계약기간: "2026.09.15 ~ 2028.09.14 (약 2년)"
            period_match = re.search(r"(\d{4}\.\d{2}\.\d{2})\s*~\s*(\d{4}\.\d{2}\.\d{2})", summary)
            if period_match:
                contract_details["period_start"] = period_match.group(1)
                contract_details["period_end"] = period_match.group(2)
                print(f"[DEBUG] main.py - contract_details 업데이트: period_start = {period_match.group(1)}, period_end = {period_match.group(2)}")

            # 잔금 지급일: "잔금 지급일 2026.09.15"
            balance_match = re.search(r"잔금\s*지급일\s*(\d{4}\.\d{2}\.\d{2})", summary)
            if balance_match:
                contract_details["balance_date"] = balance_match.group(1)
                print(f"[DEBUG] main.py - contract_details 업데이트: balance_date = {balance_match.group(1)}")

        # ========== Day2: contract_data 구성 (전세가율·위험비율 계산용 보증금 재사용) ==========
        if contract_file is not None and contract_details:
            print(f"\n[DEBUG] main.py - contract_data 구성 시작")

            # 보증금: main.py가 OCR 원문에서 정규식으로 직접 추출한 값(계약서 요약 카드에 보이는 값과 동일)을
            # 항상 우선 사용한다. nodes.py의 LLM 요약은 큰 자릿수 숫자를 옮겨 적다가 0을 빠뜨리는 경우가
            # 있어 신뢰할 수 없으므로, 정규식 추출값이 없을 때만 폴백으로 사용한다.
            deposit_raw = (contract_details.get("deposit") or "").replace(",", "")
            print(f"[DEBUG] main.py - contract_details.get('deposit'): {contract_details.get('deposit')}")
            print(f"[DEBUG] main.py - deposit_raw (콤마 제거): {deposit_raw}")

            if deposit_raw and deposit_raw.isdigit():
                deposit_amount = float(deposit_raw) / 10000  # 원 → 만원 (market_price·max_claim_amount와 단위 통일)
                print(f"[INFO] contract_data - main.py 정규식 추출 보증금 사용: {deposit_amount}만원")
                # state에도 반영해 이후 단계(전세가율/위험비율)가 동일한 값을 재사용하도록 한다
                state["deposit_amount"] = deposit_amount
            else:
                # 정규식으로 못 뽑았을 때만 nodes.py의 LLM 파싱 값을 폴백으로 사용
                deposit_amount = state.get("deposit_amount")
                print(f"[WARNING] main.py - deposit_raw가 비어있거나 숫자가 아님: '{deposit_raw}' → state의 deposit_amount 폴백 사용: {deposit_amount}")
                if deposit_amount is None:
                    deposit_amount = 0.0

            period_start = contract_details.get("period_start")
            period_end = contract_details.get("period_end")
            contract_period = f"{period_start} ~ {period_end}" if period_start and period_end else period_end

            state["contract_data"] = {
                "deposit_amount": deposit_amount,
                "contract_period": contract_period,
                "landlord_name": contract_details.get("landlord_name"),
                "landlord_rrn_prefix": state.get("landlord_rrn_prefix") or None,
            }
            print(f"\n[완료] contract_data 구성:")
            print(f"  - deposit_amount: {state['contract_data']['deposit_amount']}")
            print(f"  - contract_period: {state['contract_data']['contract_period']}")
            print(f"  - landlord_name: {state['contract_data']['landlord_name']}")
            print(f"  - landlord_rrn_prefix: {state['contract_data']['landlord_rrn_prefix']}\n")

            # ========== 실거래가는 등기부등본 주소 기준으로 일관되게 사용 ==========
            # 등기부등본 주소가 곧 지금 계약하려는 부동산 주소이므로, Phase 1(등기부등본 업로드)
            # 시점에 조회해 state["market_data"]에 저장해 둔 값을 그대로 재사용한다.
            # (CLAUDE.md v3: "API를 다시 호출하지 않고 재사용해서 위험도를 계산한다")
            # 예전에는 여기서 계약서 주소로 실거래가를 다시 조회해 market_data를 덮어썼는데,
            # 등기부등본 주소와 계약서 주소의 표기 차이(동/호수, 번지 형식 등)로 국토부 API가
            # 서로 다른 거래를 매칭해 건물 리포트와 위험도 계산에 다른 시세가 쓰이는 문제가 있어 제거했다.

        return AnalyzeResponse(
            risk_level=result.get("risk_level", ""),
            risk_items=result.get("risk_items", []),
            contract_summary=result.get("contract_summary", ""),
            low_confidence_fields=low_conf_fields,
            missing_fields=result.get("missing_fields", []),
            owner_name=result.get("owner_name", ""),
            tenant_name=result.get("tenant_name", ""),
            risk_ratio=risk_ratio_value,
            seizure_detected=seizure_detected_value,  # state에서 읽은 값 사용
            registry_ocr_data=registry_ocr,
            contract_ocr_data=contract_ocr,
            registry_summary=registry_summary,
            clause_risks=result.get("clause_risks", []),
            cross_check_result=result.get("cross_check_result", ""),
            cross_check_items=result.get("cross_check_items"),  # 항목별 상세 결과 추가
            contract_details=contract_details,
            registry_data=state.get("registry_data"),  # Day2: 등기부등본 핵심 정보 (주소 등)
            building_data=state.get("building_data"),  # Day2: 건물 리포트
            market_data=state.get("market_data")  # Day2: 실거래가 정보
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"분석 중 오류 발생: {str(e)}"
        )


# ============================================
# 엔드포인트 3: POST /sessions/messages - 채팅 (F-1, F-7)
# ============================================

@app.post("/sessions/messages", response_model=MessageResponse)
async def handle_message(request: MessageRequest):
    """
    사용자 메시지를 처리합니다.

    처리 순서:
    1. detect_stage_transition으로 단계 전환 감지 (B 담당). 전환 대상이면 답변 생성 없이
       바로 전환 확인 메시지를 반환한다 (nodes.py 명세: 전환이 아니면 None → 일반 질문으로 처리).
    2. 전환 대상이 아니면 answer_question으로 F-1/F-7 자동 라우팅 후 답변 생성 (B 담당)
    3. glossary_terms는 answer_question 결과에 포함되어 있음 (F-2, B 담당)

    F-1, F-2, F-7 담당.
    """
    global state

    # 1. 단계 전환 감지
    new_stage = detect_stage_transition(request.message, state["stage"])
    if new_stage:
        state = update_stage(state, new_stage)
        return MessageResponse(
            reply=f"'{new_stage}' 단계로 업데이트했어요.",
            glossary_terms=[]
        )

    # 2. 답변 생성 (F-1 일반 가이드 / F-7 법조항 Q&A 자동 라우팅)
    result = answer_question(request.message)

    return MessageResponse(
        reply=result["reply"],
        glossary_terms=result["glossary_terms"]
    )


# ============================================
# 엔드포인트 4: GET /terms/{term} - 용어 설명 (F-2)
# ============================================

@app.get("/terms/{term}")
async def get_term_definition(term: str):
    """
    용어 설명을 RAG 검색으로 조회합니다.

    Args:
        term: 검색할 용어

    Returns:
        {"term": "확정일자", "definition": "...", "references": [...]}

    F-2 담당.
    """
    return search_glossary(term)


# ============================================
# 엔드포인트 5: POST /cross-check - 교차검증 (F-6)
# ============================================

@app.post("/cross-check", response_model=CrossCheckResponse)
async def perform_cross_check():
    """
    계약서와 등기부등본을 교차검증합니다.

    처리 순서:
    1. state에서 registry_text, contract_text 확인
    2. owner_name ↔ landlord_name 비교
    3. 불일치 시 경고

    ⚠️ 이 기능은 C의 버튼을 누를 때만 실행되는 수동 기능입니다.
    graph.py에 포함되지 않음 (CLAUDE.md 명시).

    F-6 담당.
    """
    global state

    if not state.get("registry_text") or not state.get("contract_text"):
        return CrossCheckResponse(
            result="등기부등본과 계약서를 모두 업로드해주세요.",
            status="incomplete"
        )

    state = cross_check(state)

    return CrossCheckResponse(
        result=state["cross_check_result"],
        status="done"
    )


# ============================================
# 엔드포인트 6: POST /sessions/{id}/cancel - 계약 취소 (F-9)
# ============================================

@app.post("/sessions/{id}/cancel")
async def cancel_session(id: str):
    """
    계약을 취소하고 세션을 초기화합니다.

    처리 순서:
    1. session_cancelled=True 설정
    2. 업로드된 원본 파일 삭제 (ADR-0004, PII 즉시 폐기)
    3. state 초기화 (reset_state 호출)

    F-9 담당.
    """
    global state, uploaded_file_paths

    # 1. 업로드된 파일 삭제 (개인정보 보호, 등기부등본/계약서 둘 다 대상)
    for path in uploaded_file_paths:
        if os.path.exists(path):
            try:
                os.remove(path)
                print(f"✅ 파일 삭제 완료: {path}")
            except Exception as e:
                print(f"⚠️ 파일 삭제 실패: {e}")

    # uploads 폴더 내 모든 파일 삭제 (추가 안전장치)
    for filename in os.listdir(UPLOAD_DIR):
        file_path = os.path.join(UPLOAD_DIR, filename)
        try:
            if os.path.isfile(file_path):
                os.remove(file_path)
                print(f"✅ 추가 파일 삭제: {file_path}")
        except Exception as e:
            print(f"⚠️ 추가 파일 삭제 실패: {e}")

    # 2. 상태 초기화
    state = reset_state()
    uploaded_file_paths = []

    return {
        "message": "계약이 취소되었습니다. 모든 데이터가 삭제되었습니다.",
        "stage": state["stage"]
    }


# ============================================
# 엔드포인트 7: GET /sessions/{id}/notifications - D-day 알림 (F-10)
# ============================================

@app.get("/sessions/{id}/notifications", response_model=NotificationResponse)
async def get_notifications(id: str):
    """
    현재 단계에 따른 D-day 기한 목록을 반환합니다.

    처리 순서:
    1. state에서 contract_date, balance_date, move_in_date 추출
    2. calculate_deadlines()로 기한 계산
    3. format_deadline_message()로 메시지 생성

    F-10 담당.
    """
    global state

    # 1. 날짜 정보 추출
    contract_date = state.get("contract_date")
    balance_date = state.get("balance_date")
    move_in_date = state.get("move_in_date")
    contract_end_date = state.get("contract_end_date")

    # 2. 기한 계산
    deadlines = calculate_deadlines(
        contract_date=contract_date,
        balance_date=balance_date,
        move_in_date=move_in_date,
        contract_end_date=contract_end_date
    )

    # 3. state에 저장 (B의 get_guide에서 사용)
    state["deadlines"] = deadlines

    # 4. 현재 단계에 맞는 메시지 생성
    current_stage = state.get("stage", "집찾는중")
    deadline_message = format_deadline_message(current_stage, deadlines)

    # 5. 응답 구성
    response_data = deadlines.copy()
    if deadline_message:
        response_data["current_stage_message"] = deadline_message

    return NotificationResponse(deadlines=response_data)


# ============================================
# 엔드포인트 8: POST /final-analysis - 최종 종합 분석 (Day2 신규)
# ============================================

def format_money_korean(amount_in_man_won: float) -> str:
    """
    만원 단위를 읽기 쉬운 한글 형태로 변환합니다.
    예: 23000 → "2억 3천만원", 5000 → "5천만원", 12500 → "1억 2천5백만원"
    """
    if amount_in_man_won == 0:
        return "0원"

    # 억 단위와 만원 단위로 분리
    eok = int(amount_in_man_won // 10000)
    man_won_part = int(amount_in_man_won % 10000)

    result = ""

    # 억 단위 처리
    if eok > 0:
        result += f"{eok}억"

    # 만원 단위 처리
    if man_won_part > 0:
        if result:  # 억이 있으면 공백 추가
            result += " "

        # 천 단위
        if man_won_part >= 1000:
            cheon = man_won_part // 1000
            result += f"{cheon}천"
            man_won_part = man_won_part % 1000

        # 백 단위
        if man_won_part >= 100:
            baek = man_won_part // 100
            result += f"{baek}백"
            man_won_part = man_won_part % 100

        # 나머지 (100 미만)
        if man_won_part > 0:
            result += f"{man_won_part}"

        result += "만원"
    elif eok > 0:
        # 억만 있고 만원 단위가 0인 경우
        result += "원"

    return result


@app.post("/final-analysis", response_model=FinalAnalysisResponse)
async def perform_final_analysis():
    """
    계약서 분석과 교차검증이 완료된 후 최종 종합 분석을 수행합니다.

    처리 순서:
    1. 전세가율·위험비율 계산
       - 전세가율 = (전세보증금 / 계약서주소실거래가) × 100
       - 위험비율 = (전세보증금 + 채권최고액) / 계약서주소실거래가 × 100
       - 전세보증금: 계약서에서 추출
       - 채권최고액: 등기부등본 을구에서 추출
       - 실거래가: 계약서 주소로 국토부 API 조회 (계약서 업로드 시 자동 조회)
    2. 보증보험 가입예상 판정
    3. AI 최종 종합의견 생성

    Returns:
        {
            "risk_analysis": {
                "jeonse_ratio": 46.0,
                "jeonse_level": "안전",
                "risk_ratio": 58.0,
                "risk_level": "주의",
                "market_price": 50000,
                "max_claim_amount": 30000,
                "deposit_amount": 23000,
                "detail": "전세가율·위험비율 상세 설명"
            },
            "insurance_estimate": {
                "level": "보통",
                "confirmed": ["확인된 사실1", ...],
                "needs_check": ["추가 확인이 필요한 사항1", ...],
                "disclaimer": "보증기관 직접 확인 필요 고지문"
            },
            "final_opinion": "AI 종합의견 3~4문장"
        }

    Day2 신규 추가 엔드포인트.
    """
    global state

    # 1. 전세가율·위험비율 계산
    # - 전세보증금: 계약서에서 추출 (contract_data)
    # - 채권최고액: 등기부등본 을구에서 추출 (registry_data)
    # - 매매시세: 계약서 주소 실거래가 (market_data, 계약서 업로드 시 갱신됨)

    print(f"\n[DEBUG] /final-analysis - State 데이터 확인:")
    print(f"  - state.get('registry_data'): {state.get('registry_data')}")
    print(f"  - state.get('market_data'): {state.get('market_data')}")
    print(f"  - state.get('contract_data'): {state.get('contract_data')}")

    registry_data = state.get("registry_data") or {}
    market_data = state.get("market_data") or {}
    contract_data = state.get("contract_data") or {}

    max_claim_amount = registry_data.get("max_claim_amount", 0.0) or 0.0  # 등기부등본 을구 채권최고액
    market_price = market_data.get("market_price") or 0.0  # 계약서 주소 실거래가 (국토부 API 조회)
    deposit_amount = contract_data.get("deposit_amount") or 0.0  # 계약서 보증금

    print(f"\n[DEBUG] /final-analysis - 추출한 값:")
    print(f"  - max_claim_amount from registry_data: {max_claim_amount}")
    print(f"  - market_price from market_data: {market_price}")
    print(f"  - deposit_amount from contract_data: {deposit_amount}")

    print(f"\n[최종 분석] 전세가율·위험비율 계산 시작")
    print(f"  - deposit_amount (전세보증금): {deposit_amount}만원 (계약서)")
    print(f"  - max_claim_amount (채권최고액): {max_claim_amount}만원 (등기부등본 을구)")
    print(f"  - market_price (매매시세): {market_price}만원 (계약서 주소 실거래가)")
    if market_data.get("source"):
        print(f"    └ 조회 출처: {market_data.get('source')} 주소")

    jeonse_ratio = calculate_jeonse_ratio(
        deposit_amount=deposit_amount,
        market_price=market_price,
    )
    # 위험비율 = (보증금+채권최고액)÷시세
    risk_ratio = calculate_risk_ratio(
        deposit_amount=deposit_amount,
        max_claim_amount=max_claim_amount,
        market_price=market_price,
    )

    # 읽기 쉬운 한글 금액 표기 생성
    deposit_kr = format_money_korean(deposit_amount)
    market_kr = format_money_korean(market_price)
    max_claim_kr = format_money_korean(max_claim_amount)

    risk_analysis = {
        "jeonse_ratio": jeonse_ratio,
        "jeonse_level": classify_ratio_level(jeonse_ratio),
        "risk_ratio": risk_ratio,
        "risk_level": classify_ratio_level(risk_ratio),
        "market_price": market_price,
        "max_claim_amount": max_claim_amount,
        "deposit_amount": deposit_amount,
        # 프론트엔드 표시용 한글 금액
        "deposit_display": deposit_kr,
        "max_claim_display": max_claim_kr,
        "market_price_display": market_kr,
        # 전세가율은 카드 상단의 "전세가율 상세" 영역(jeonse-ratio-percentage/formula)에서 이미
        # 표시하므로, 여기 detail에는 중복되지 않도록 위험비율 계산식만 담는다.
        "detail": (
            f"위험비율\n{risk_ratio:.1f}%\n(보증금 {deposit_kr} + 채권최고액 {max_claim_kr}) ÷ 시세 {market_kr}"
            if jeonse_ratio is not None and risk_ratio is not None
            else "실거래가 또는 계약서 보증금 정보가 없어 전세가율·위험비율을 계산할 수 없습니다."
        )
    }

    print(f"  [완료] 전세가율: {jeonse_ratio}%, 위험비율: {risk_ratio}%")

    # 2. 보증보험 가입예상
    print(f"\n[최종 분석] 보증보험 가입예상 시작")
    insurance_estimate = estimate_guarantee_insurance(state)
    print(f"  [완료] 보증보험 가입예상: {insurance_estimate['level']}")

    # 3. AI 최종 종합의견
    print(f"\n[최종 분석] AI 종합의견 생성 시작")
    final_opinion = generate_final_opinion(state)
    print(f"  [완료] AI 종합의견 생성 ({len(final_opinion)}자)")

    return FinalAnalysisResponse(
        risk_analysis=risk_analysis,
        insurance_estimate=insurance_estimate,
        final_opinion=final_opinion
    )


# ============================================
# 엔드포인트 9: POST /checklist - 체크리스트 가이드 (Phase 3)
# ============================================

@app.post("/checklist", response_model=ChecklistResponse)
async def get_checklist_guide():
    """
    체크리스트 가이드를 반환합니다 (Phase 3).

    처리 순서:
    1. state["deadlines"] 확인 (없으면 calculate_deadlines 호출)
    2. get_guide() 호출해서 contract_guide.md 기반 가이드 생성
    3. guide와 deadlines를 함께 반환

    Returns:
        ChecklistResponse: {
            "guide": [
                {
                    "procedure": "전입신고",
                    "schedule": "2024-01-15 (D-7)",
                    "required_documents": "신분증, 임대차계약서 사본",
                    "risk_if_missed": "대항력을 상실하여..."
                },
                ...
            ],
            "deadlines": {
                "전입신고": "2024-01-15",
                ...
            }
        }
    """
    global state

    # 1. deadlines 확인 및 계산
    if not state.get("deadlines"):
        contract_date = state.get("contract_date")
        balance_date = state.get("balance_date")
        move_in_date = state.get("move_in_date")
        contract_end_date = state.get("contract_end_date")

        from schedule.deadlines import calculate_deadlines
        deadlines = calculate_deadlines(
            contract_date=contract_date,
            balance_date=balance_date,
            move_in_date=move_in_date,
            contract_end_date=contract_end_date
        )
        state["deadlines"] = deadlines

    # 2. get_guide() 호출
    from agent.nodes import get_guide
    state = get_guide(state)

    # 3. 응답 구성
    guide = state.get("guide", [])
    deadlines = state.get("deadlines", {})

    print(f"\n[체크리스트] 가이드 생성 완료")
    print(f"  - 절차 개수: {len(guide)}")
    print(f"  - deadlines: {list(deadlines.keys())}")

    return ChecklistResponse(
        guide=guide,
        deadlines=deadlines
    )


# ============================================
# Static 파일 서빙
# ============================================

app.mount("/static", StaticFiles(directory="static"), name="static")
app.mount("/data", StaticFiles(directory="data"), name="data")  # F-2: 용어사전 파일 서빙


# ============================================
# 서버 실행 (개발용)
# ============================================

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000, reload=True)

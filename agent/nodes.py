# [NODES] B담당. C의 question_node.py는 이 파일과 독립. state.py 건드리지 않음.
#
# 참고: calculate_jeonse_ratio()/calculate_risk_ratio()는 CLAUDE.md v3 기준으로
# 사용자 입력 시세를 완전히 제거하고, market_service.py가 조회해 캐시한 동일한
# market_price 하나만 받는다. (A/B/C 간 연동 깨짐 방지를 위해 파라미터명 통일)

import json
import os
import re
from datetime import datetime
from typing import Optional

from langchain_openai import ChatOpenAI

from agent.state import ContractState, VALID_STAGES
from rag.retriever import search_relevant_docs


# LLM 클라이언트 (LangGraph 노드 전용, 규칙기반 함수에서는 사용하지 않음 - ADR-0001)
llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)


def _extract_json(text: str):
    """
    LLM 응답 텍스트에서 JSON 부분만 추출합니다.
    LLM이 ```json ... ``` 코드블록이나 설명 문구를 함께 반환하는 경우를 대비.
    """
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    candidate = fenced.group(1) if fenced else text

    match = re.search(r"[\[{][\s\S]*[\]}]", candidate)
    if not match:
        return None

    try:
        return json.loads(match.group(0))
    except json.JSONDecodeError:
        return None


def _invoke_llm(prompt: str) -> str:
    """LLM 호출 공통 래퍼. 텍스트 응답을 반환."""
    response = llm.invoke(prompt)
    return response.content if hasattr(response, "content") else str(response)


# ---------------------------------------------------------------------------
# 등기부등본 OCR 결과 요약 (사용자 친화적 정리)
# ---------------------------------------------------------------------------
def summarize_registry_ocr(registry_text: str) -> dict:
    """
    등기부등본 OCR 원문을 사용자가 쉽게 이해할 수 있도록 간결하게 정리하고,
    교차검증에 필요한 정보(소유자 이름, 주민번호 앞자리, 주소)를 추출합니다.

    Args:
        registry_text: OCR로 추출된 등기부등본 원문

    Returns:
        {
            "title_summary": "표제부 요약 (소재지, 면적 등)",
            "gap_summary": "갑구 요약 (소유자 정보)",
            "eul_summary": "을구 요약 (근저당권 등)",
            "glossary_terms": [{"term": "근저당권", "definition": "...", "positions": [...]}],
            "owner_name": "소유자 이름",
            "owner_rrn_prefix": "주민번호 앞 6자리",
            "registry_address": "표제부 주소"
        }
    """
    from rag.retriever import find_glossary_terms, search_glossary

    if not registry_text or len(registry_text.strip()) < 10:
        return {
            "title_summary": "표제부 정보를 찾을 수 없습니다.",
            "gap_summary": "갑구 정보를 찾을 수 없습니다.",
            "eul_summary": "을구 정보를 찾을 수 없습니다.",
            "glossary_terms": [],
            "owner_name": "",
            "owner_rrn_prefix": "",
            "registry_address": ""
        }

    prompt = f"""아래는 등기부등본 OCR 원문이야.
너는 사회초년생을 위한 임대차 계약 도우미야.
사용자가 부동산이나 법률 지식이 거의 없다고 가정하고, 등기부등본의 핵심 내용을 쉽고 친근하게 설명해줘.
모든 항목은 단순 나열하지 말고 자연스러운 문장으로 작성해줘.

[정리 규칙]
1. 표제부
- 소재지, 건물 종류, 면적만 정리
- 예시:
  "이 부동산은 서울특별시 강남구 역삼동에 위치한 다세대주택 401호입니다. 전유면적은 45.30㎡입니다."
2. 갑구 (소유권에 관한 사항)
- 현재 소유자 정보: 소유자 이름, 주민등록번호 앞 6자리, 취득일 포함
- ⚠️ 압류, 가압류, 가처분 등이 있으면 반드시 명시할 것
- 예시 (일반):
  "현재 등기상 소유자는 홍길동님(800101)이며, 2020년 5월 12일에 소유권을 취득했습니다."
- 예시 (압류 있는 경우):
  "현재 등기상 소유자는 홍길동님(800101)이며, 2020년 5월 12일에 소유권을 취득했습니다. 현재 이 부동산에는 강남세무서의 압류가 등록되어 있습니다. 이는 국세 체납으로 인해 해당 부동산이 압류된 상태임을 의미합니다."
3. 을구 (소유권 이외의 권리에 관한 사항)
- 근저당권, 전세권 등 주요 권리관계만 설명
- ⚠️ 갑구에서 이미 언급한 압류/가압류/가처분은 을구에서 중복 설명하지 말 것
- 금액은 보기 쉽게 표시
- 권리관계가 있다면 초보자도 이해할 수 있도록 한 문장 정도의 쉬운 설명 추가
- 예시:
  "신한은행 명의로 8,000만원의 근저당권이 설정되어 있습니다. 이는 해당 부동산을 담보로 한 대출과 관련된 권리입니다."
- 권리관계가 없다면:
  "현재 을구에 등록된 주요 권리관계는 확인되지 않습니다."
4. 접수번호, 순위번호, 등기원인번호 등 복잡한 행정 정보는 제외
5. 어려운 법률 용어를 그대로 나열하지 말고 일반인이 이해하기 쉬운 표현 사용
6. 과도하게 위험하다고 판단하거나 법률적 결론을 내리지 말고, 등기부등본에 기재된 사실만 설명
7. 각 항목은 2~3문장 이내로 간결하게 작성

[교차검증용 정보 추출]
- owner_name: 갑구의 소유자 이름 (예: "홍길동")
- owner_rrn_prefix: 갑구의 주민번호 앞 6자리 (예: "800101")
- registry_address: 표제부의 전체 주소 (예: "서울특별시 강남구 역삼동 128-5 아파트 302동 1203호")

반환 형식 (JSON만):
{{
  "title_summary": "표제부 요약",
  "gap_summary": "갑구 요약",
  "eul_summary": "을구 요약",
  "owner_name": "소유자 이름",
  "owner_rrn_prefix": "주민번호 앞 6자리",
  "registry_address": "표제부 주소"
}}

등기부등본 원문:
{registry_text}
"""

    response_text = _invoke_llm(prompt)
    parsed = _extract_json(response_text)

    if not parsed or not isinstance(parsed, dict):
        return {
            "title_summary": "요약 생성 실패",
            "gap_summary": "요약 생성 실패",
            "eul_summary": "요약 생성 실패",
            "glossary_terms": [],
            "owner_name": "",
            "owner_rrn_prefix": "",
            "registry_address": ""
        }

    # LLM 응답에서 기본 정보 추출
    owner_name = parsed.get("owner_name", "")
    owner_rrn_prefix = parsed.get("owner_rrn_prefix", "")
    registry_address = parsed.get("registry_address", "")

    # LLM이 추출하지 못한 경우 정규식으로 재시도
    # 1. 소유자 이름 추출 (갑구에서 "소유자 [이름]" 패턴)
    if not owner_name:
        # 패턴: "소유자 [이름] [주민번호]" 또는 "권리자 [이름]"
        owner_patterns = [
            r"소유자\s*[:\s]*([가-힣]{2,4})\s+\d{6}",  # "소유자 홍길동 800101..."
            r"권리자\s*[:\s]*([가-힣]{2,4})\s+\d{6}",  # "권리자 홍길동 800101..."
            r"소유자\s+([가-힣]{2,4})\s*\(",  # "소유자 홍길동 ("
        ]
        for pattern in owner_patterns:
            match = re.search(pattern, registry_text)
            if match:
                owner_name = match.group(1).strip()
                print(f"[DEBUG] 정규식으로 소유자 이름 추출: {owner_name}")
                break

    # 2. 주민번호 앞자리 추출
    if not owner_rrn_prefix:
        # 패턴: 6자리 숫자 (생년월일)
        rrn_patterns = [
            r"소유자\s*[가-힣]{2,4}\s+(\d{6})",  # "소유자 홍길동 800101"
            r"권리자\s*[가-힣]{2,4}\s+(\d{6})",  # "권리자 홍길동 800101"
            r"([0-9]{6})[-\s]*[1-4]",  # "800101-1" 또는 "800101 1"
        ]
        for pattern in rrn_patterns:
            match = re.search(pattern, registry_text)
            if match:
                owner_rrn_prefix = match.group(1).strip()
                print(f"[DEBUG] 정규식으로 주민번호 앞자리 추출: {owner_rrn_prefix}")
                break

    # 3. 주소 추출 (표제부에서)
    if not registry_address:
        # 패턴: "서울특별시/경기도... [구/군] [동/읍/면]..."
        address_patterns = [
            r"((?:서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원도|충청북도|충청남도|전라북도|전라남도|경상북도|경상남도|제주특별자치도)\s+[^\n]{10,80})",
            r"소재지[:\s]*((?:서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주)[^\n]{10,80})",
        ]
        for pattern in address_patterns:
            match = re.search(pattern, registry_text)
            if match:
                registry_address = match.group(1).strip()
                # 너무 길면 100자로 제한
                if len(registry_address) > 100:
                    registry_address = registry_address[:100]
                print(f"[DEBUG] 정규식으로 주소 추출: {registry_address}")
                break

    summaries = {
        "title_summary": parsed.get("title_summary", "정보 없음"),
        "gap_summary": parsed.get("gap_summary", "정보 없음"),
        "eul_summary": parsed.get("eul_summary", "정보 없음"),
        "owner_name": owner_name,
        "owner_rrn_prefix": owner_rrn_prefix,
        "registry_address": registry_address
    }

    # 디버깅 로그
    print(f"\n[등기부등본 교차검증 정보 추출]")
    print(f"  - 소유자 이름: {owner_name or '추출 실패'}")
    print(f"  - 주민번호 앞자리: {owner_rrn_prefix or '추출 실패'}")
    print(f"  - 등기부 주소: {registry_address or '추출 실패'}\n")

    # 요약 결과에서 용어사전 용어 찾기
    combined_text = f"{summaries['title_summary']} {summaries['gap_summary']} {summaries['eul_summary']}"
    term_matches = find_glossary_terms(combined_text)

    # 각 용어의 정의를 가져오기
    glossary_terms = []
    seen_terms = set()  # 중복 제거용

    for match in term_matches:
        term = match["term"]
        if term in seen_terms:
            continue

        seen_terms.add(term)
        term_info = search_glossary(term)

        glossary_terms.append({
            "term": term,
            "definition": term_info.get("definition", "정의를 찾을 수 없습니다."),
            "positions": [m for m in term_matches if m["term"] == term]
        })

    summaries["glossary_terms"] = glossary_terms
    return summaries


# ---------------------------------------------------------------------------
# 1. calculate_jeonse_ratio / calculate_risk_ratio - 순수 계산 함수 (LLM 미사용, 규칙기반)
#
# CLAUDE.md v3: 사용자 입력 시세는 완전히 제거하고, 두 함수 모두
# market_service.py에서 조회해 캐시해 둔 동일한 실거래가(market_price) 하나만 받는다.
# market_price가 None이면(조회 실패) 계산을 생략하고 "계산 불가" 상태(None)를 반환한다.
# ---------------------------------------------------------------------------
def calculate_jeonse_ratio(
    deposit_amount: float,
    market_price: Optional[float],
) -> Optional[float]:
    """
    전세가율을 계산합니다.
    전세가율 = (전세보증금 / 매매시세) * 100

    market_price가 None이면(실거래가 조회 실패) 계산 불가 상태로 None을 반환한다.
    """
    if market_price is None or market_price <= 0:
        return None

    return deposit_amount / market_price * 100


def calculate_risk_ratio(
    deposit_amount: float,
    max_claim_amount: float,
    market_price: Optional[float],
) -> Optional[float]:
    """
    위험 비율을 계산합니다.
    위험비율 = (전세보증금 + 채권최고액(선순위 근저당)) / 매매시세 * 100

    market_price가 None이면(실거래가 조회 실패) 계산 불가 상태로 None을 반환한다.
    (CLAUDE.md MVP 범위 규칙: 이 경우 근저당·압류 존재 여부만 안내)
    """
    if market_price is None or market_price <= 0:
        return None

    return (deposit_amount + max_claim_amount) / market_price * 100


def classify_ratio_level(ratio: Optional[float]) -> str:
    """
    비율(%)을 안전/주의/위험 3단계로 분류합니다.
    static/style.css의 .risk-bar-safe(0~30%)/.risk-bar-caution(30~70%)/.risk-bar-danger(70~100%)
    게이지 구간 폭과 동일한 임계값을 써서, 전세가율·위험비율 게이지의 막대 색상 구간과
    배지 판정이 항상 일치하도록 한다.
    """
    if ratio is None:
        return "확인 어려움"
    if ratio < 30:
        return "안전"
    if ratio < 70:
        return "주의"
    return "위험"


# ---------------------------------------------------------------------------
# 2. analyze_risk - 위험도 분석 (LLM + 규칙기반 비율 계산 결합)
# ---------------------------------------------------------------------------
def analyze_risk(state: ContractState) -> ContractState:
    """
    등기부등본/계약서 텍스트에서 근저당, 선순위보증금, 독소조항, 압류를 확인하고
    위험도(위험/주의/안전)와 위험 항목 리스트를 산출한다.

    압류/가압류가 감지되면 seizure_detected=True 플래그를 설정하고 risk_level을 "위험"으로 처리한다.
    """
    raw_text = state.get("raw_text", "")

    prompt = f"""아래 등기부등본/계약서 텍스트에서 [근저당, 선순위보증금, 독소조항, 압류/가압류/가처분]를
확인하고 위험도(위험/주의/안전)와 위험 항목 리스트를 JSON으로 반환해줘.

주의사항:
- 이것은 법률 자문이 아니며, 사용자가 스스로 확인해야 할 체크포인트 안내임을 명시할 것
- "위험도: 상"처럼 단정적으로 판정하는 문구는 쓰지 말고, 설명하는 톤을 유지할 것
- 근저당이 있다면 채권최고액(원 단위 숫자)을 max_claim_amount 필드로 함께 추출할 것
- 압류/가압류/가처분이 감지되면 seizure_detected를 true로 설정할 것

반환 형식 (JSON만, 다른 텍스트 없이):
{{
  "risk_level": "위험" | "주의" | "안전",
  "risk_items": ["설명 문구1", "설명 문구2"],
  "max_claim_amount": 숫자 또는 null,
  "seizure_detected": true | false,
  "notice": "법률 자문이 아닌 체크포인트 안내라는 문구"
}}

텍스트:
{raw_text}
"""

    response_text = _invoke_llm(prompt)
    parsed = _extract_json(response_text) or {}

    risk_level = parsed.get("risk_level", "확인 어려움")
    risk_items = parsed.get("risk_items", [])
    max_claim_amount = parsed.get("max_claim_amount")
    seizure_detected = parsed.get("seizure_detected", False)

    # 디버깅: LLM 응답 및 추출 결과 확인
    print(f"[DEBUG] nodes.py - LLM 응답: {response_text[:500]}...")
    print(f"[DEBUG] nodes.py - LLM 추출 max_claim_amount: {max_claim_amount}, seizure_detected: {seizure_detected}")

    # 정규식으로도 압류/가압류/가처분 직접 감지 (LLM이 놓친 경우 대비)
    # OCR 오류나 공백 등을 고려해 더 유연하게 검사
    seizure_patterns = [
        r"압\s*류",          # "압류", "압 류" 등
        r"가\s*압\s*류",     # "가압류", "가 압 류" 등
        r"가\s*처\s*분",     # "가처분", "가 처 분" 등
        r"경\s*매\s*개\s*시", # "경매개시", "경 매 개 시" 등
        r"경\s*매",          # "경매" 단독
    ]

    if not seizure_detected:
        for pattern in seizure_patterns:
            if re.search(pattern, raw_text):
                seizure_detected = True
                print(f"[DEBUG] nodes.py - 정규식으로 압류 관련 키워드 감지 (패턴: {pattern}) → seizure_detected=True")
                break

    # LLM이 max_claim_amount를 추출 못했으면 정규식으로 재시도
    if not max_claim_amount:
        # 다양한 패턴으로 채권최고액 추출 시도
        amount_patterns = [
            # 패턴 1: "채권최고액 금 123,456,789원"
            r"채\s*권\s*최\s*고\s*액[^\d]*금?\s*([0-9,]+)\s*원",
            # 패턴 2: "최고액 금 123,456,789원"
            r"최\s*고\s*액[^\d]*금?\s*([0-9,]+)\s*원",
            # 패턴 3: "채권최고액:123456789"
            r"채\s*권\s*최\s*고\s*액\s*[:：]\s*([0-9,]+)",
            # 패턴 4: "채권최고액 6,000만원" (만원 단위)
            r"채\s*권\s*최\s*고\s*액[^\d]*금?\s*([0-9,]+)\s*만\s*원",
            # 패턴 5: "최고액 6,000만원" (만원 단위)
            r"최\s*고\s*액[^\d]*금?\s*([0-9,]+)\s*만\s*원",
            # 패턴 6: "근저당권설정 금123,456,789원"
            r"근\s*저\s*당\s*권\s*설\s*정[^\d]*금?\s*([0-9,]+)\s*원",
        ]

        for pattern in amount_patterns:
            amount_match = re.search(pattern, raw_text)
            if amount_match:
                amount_str = amount_match.group(1).replace(",", "")
                try:
                    max_claim_amount = float(amount_str)
                    # "만원" 단위면 10000 곱하기
                    if "만" in amount_match.group(0):
                        max_claim_amount *= 10000
                    print(f"[DEBUG] nodes.py - 정규식으로 max_claim_amount 추출: {max_claim_amount} (패턴: {pattern})")
                    break
                except ValueError:
                    continue

        # 여전히 추출 실패 시 raw_text의 일부를 출력하여 디버깅
        if not max_claim_amount:
            # "채권" 또는 "최고액" 키워드 주변 텍스트 출력
            keyword_matches = re.finditer(r".{0,50}(?:채권|최고액).{0,100}", raw_text)
            for match in keyword_matches:
                print(f"[DEBUG] nodes.py - '채권/최고액' 주변 텍스트: {match.group()}")
            print(f"[DEBUG] nodes.py - max_claim_amount 추출 실패. raw_text 길이: {len(raw_text)}")

    # 압류/가압류가 감지된 경우: 별도 처리
    # CLAUDE.md v3: 전세가율/위험비율은 이제 계약서(보증금) 단계까지 끝난 뒤
    # F1(final-analysis)에서 calculate_jeonse_ratio()/calculate_risk_ratio()로 계산한다.
    # Phase1(등기부등본 분석) 시점에는 아직 deposit_amount(보증금)가 없으므로 여기서는
    # 비율을 계산하지 않고 risk_ratio=None으로 둔다.
    risk_ratio = None

    print(f"[DEBUG] nodes.py - max_claim_amount: {max_claim_amount}")
    print(f"[DEBUG] nodes.py - seizure_detected: {seizure_detected}")

    if seizure_detected:
        # 압류/가압류가 있으면 비율 계산 건너뛰고 위험으로 처리
        risk_level = "위험"
        if "압류" not in " ".join(risk_items):  # 중복 방지
            risk_items.append("⚠️ 압류·가압류·가처분이 감지되었습니다. 계약 전 반드시 전문가와 상담하세요.")
        print(f"[DEBUG] nodes.py - 압류 감지 → risk_level='위험', risk_ratio=None")
    elif max_claim_amount and max_claim_amount > 0:
        # 근저당이 확인된 경우: 정확한 비율은 계약서의 보증금이 확정된 뒤(F1)에 계산하고,
        # Phase1에서는 근저당 설정 사실만 안내한다.
        risk_item_text = f"근저당이 설정되어 있습니다 (채권최고액 약 {float(max_claim_amount):,.0f}원). " \
                         "정확한 위험 비율은 계약서 검토 후 종합 분석 단계에서 확인할 수 있어요."
        risk_items = risk_items + [risk_item_text]
        print(f"[DEBUG] nodes.py - max_claim_amount 확인됨: {max_claim_amount}원")
        print(f"[DEBUG] nodes.py - risk_items에 추가: {risk_item_text}")
    else:
        # 압류도 없고 채권최고액도 추출되지 않은 경우
        print(f"[DEBUG] nodes.py - max_claim_amount 없음, seizure_detected=False")
        if risk_level == "위험" or risk_level == "주의":
            # LLM이 위험/주의로 판정했지만 금액을 추출하지 못한 경우
            risk_items.append("⚠️ 위험 요소가 감지되었으나 정확한 금액 정보를 추출하지 못했습니다. 등기부등본을 직접 확인해 주세요.")
        print(f"[DEBUG] nodes.py - LLM 판정: risk_level={risk_level}, 하지만 max_claim_amount 추출 실패")

    # ⚠️ 최종 압류 감지 체크: risk_items에 압류 키워드가 있으면 무조건 seizure_detected = True
    # (LLM이 risk_items에 넣었지만 seizure_detected를 설정 안 한 경우를 위한 최종 안전장치)
    if not seizure_detected and risk_items:
        for item in risk_items:
            if isinstance(item, str) and any(keyword in item for keyword in ['압류', '가압류', '가처분', '경매']):
                seizure_detected = True
                print(f"[DEBUG] nodes.py - ⚠️ 최종 체크: risk_items에서 압류 키워드 감지 → seizure_detected=True 강제 설정")
                print(f"[DEBUG] nodes.py - 해당 항목: {item}")
                break

    print(f"[DEBUG] nodes.py - 최종 risk_ratio: {risk_ratio} (타입: {type(risk_ratio)})")
    print(f"[DEBUG] nodes.py - 최종 risk_level: {risk_level}")
    print(f"[DEBUG] nodes.py - 최종 seizure_detected: {seizure_detected}")

    state["risk_level"] = risk_level
    state["risk_items"] = risk_items
    state["risk_ratio"] = risk_ratio  # 비율 저장 (UI에서 사용)

    # ⚠️ 압류 감지: 등기부등본 텍스트가 있을 때만 업데이트
    # (계약서만 업로드된 경우에는 등기부등본 정보가 없으므로 기존 값 유지)
    registry_text = state.get("registry_text", "")
    registry_uploaded = state.get("registry_uploaded", False)

    # 등기부등본이 있는 경우: seizure_detected 값을 새로 설정
    if registry_text.strip() or registry_uploaded:
        # 등기부등본을 분석했으면 압류 감지 결과를 반영
        state["seizure_detected"] = seizure_detected
        print(f"[DEBUG] nodes.py - 등기부등본 분석 → seizure_detected 최종 반영: {seizure_detected}")
        print(f"[DEBUG] nodes.py - registry_uploaded: {registry_uploaded}, registry_text 길이: {len(registry_text)}")
    else:
        # 등기부등본이 없으면 기존 값 유지 (계약서만 업로드된 케이스)
        existing_seizure = state.get("seizure_detected", False)
        print(f"[DEBUG] nodes.py - 등기부등본 없음 → seizure_detected 유지: {existing_seizure}")

    return state


# ---------------------------------------------------------------------------
# 3. check_required_fields - 필수 기재사항 누락 체크 (정규식 + LLM)
# ---------------------------------------------------------------------------
def check_required_fields(state: ContractState) -> ContractState:
    """
    계약서 필수 기재사항(동/호수, 계약기간, 보증금 등) 존재 여부를 확인한다.
    1차로 정규식으로 빠르게 훑고, 2차로 LLM에게 누락 여부를 다시 확인시켜 보완한다.
    """
    raw_text = state.get("raw_text", "")

    # 1차: 정규식 기반 존재 여부 체크
    regex_checks = {
        "동/호수": r"\d+\s*동\s*\d+\s*호",
        "계약기간": r"\d{4}[.\-년]\s*\d{1,2}[.\-월]\s*\d{1,2}",
        "보증금": r"보증금",
        "임대인 인적사항": r"임대인",
        "임차인 인적사항": r"임차인",
    }
    regex_missing = [
        field for field, pattern in regex_checks.items()
        if not re.search(pattern, raw_text)
    ]

    # 2차: LLM에게 정규식으로 놓친 항목까지 재확인
    prompt = f"""아래 임대차 계약서 텍스트에서 다음 필수 기재사항이 실제로 존재하는지 확인해줘:
[동/호수(정확한 소재지), 계약기간, 보증금 금액, 월세 금액(월세 계약인 경우), 임대인 인적사항, 임차인 인적사항, 중개사무소 정보]

이미 정규식으로 다음 항목은 없는 것으로 판단됨: {regex_missing}
이 판단이 맞는지, 그리고 정규식으로 놓친 누락 항목이 더 있는지 함께 확인해줘.

반환 형식 (JSON만):
{{
  "missing_fields": ["누락된 항목 이름", ...]
}}

텍스트:
{raw_text}
"""
    response_text = _invoke_llm(prompt)
    parsed = _extract_json(response_text) or {}
    llm_missing = parsed.get("missing_fields", regex_missing)

    # 정규식 결과와 LLM 결과를 합집합으로 병합 (중복 제거, 순서 유지)
    missing_fields = list(dict.fromkeys(regex_missing + llm_missing))

    if missing_fields:
        state["missing_fields"] = missing_fields
        # 확정일자 효력 관련 안내 문구 (필수 기재사항 누락 시 항상 포함)
        if "확정일자 효력에 문제될 수 있어요" not in missing_fields:
            missing_fields.append("확정일자 효력에 문제될 수 있어요. 관련 항목을 다시 확인해보세요.")
        state["missing_fields"] = missing_fields
    else:
        state["missing_fields"] = []

    return state


# ---------------------------------------------------------------------------
# 4. summarize_contract - 쉬운 요약 (F-4)
# ---------------------------------------------------------------------------
def summarize_contract(state: ContractState) -> ContractState:
    """
    계약서를 사회초년생이 이해하기 쉽게 요약한다.
    핵심 정보 추출 + 한 줄 요약 + 쉬운 설명 + 확인사항 제공.
    """
    raw_text = state.get("raw_text", "")

    # ========== 정규식으로 핵심 정보 선추출 (LLM 보조용) ==========

    # 1. 임대인/임차인 추출: "임대인( 이서준 )과 임차인(박서연)" 패턴
    landlord_tenant_pattern = r"임대인\s*\(\s*([^\)]+)\s*\)\s*과\s*임차인\s*\(\s*([^\)]+)\s*\)"
    landlord_tenant_match = re.search(landlord_tenant_pattern, raw_text)

    extracted_landlord = ""
    extracted_tenant = ""
    if landlord_tenant_match:
        extracted_landlord = landlord_tenant_match.group(1).strip()
        extracted_tenant = landlord_tenant_match.group(2).strip()
        print(f"[DEBUG] 정규식 추출 - 임대인: {extracted_landlord}, 임차인: {extracted_tenant}")

    # 2. 계약기간 추출: "제2조(임대차기간)" 조항에서 날짜 범위 추출
    # 패턴: "2026년 9월 15일" ~ "2028년 9월 14일"
    period_pattern = r"제2조.*?(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일.*?(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일"
    period_match = re.search(period_pattern, raw_text, re.DOTALL)

    extracted_period = ""
    if period_match:
        start_year, start_month, start_day = period_match.group(1), period_match.group(2).zfill(2), period_match.group(3).zfill(2)
        end_year, end_month, end_day = period_match.group(4), period_match.group(5).zfill(2), period_match.group(6).zfill(2)

        # 기간 계산 (년 단위)
        start_date = datetime(int(start_year), int(start_month), int(start_day))
        end_date = datetime(int(end_year), int(end_month), int(end_day))
        years = (end_date - start_date).days / 365.25

        extracted_period = f"{start_year}.{start_month}.{start_day} ~ {end_year}.{end_month}.{end_day} (약 {int(round(years))}년)"
        print(f"[DEBUG] 정규식 추출 - 계약기간: {extracted_period}")

    # 3. 잔금 지급일 추출: "금 OOO원은 YYYY년 MM월 DD일에 지불한다"
    # 다양한 형태 지원:
    # - "금 이억칠백만원정 (\207,000,000)은 2026년 9월 15일에 지불한다"
    # - "금 207,000,000원은 2026년 9월 15일에 지불한다"
    # - "잔금 2억원을 2026년 9월 15일에 지급한다"
    balance_date_patterns = [
        # 패턴 1: "금 [한글금액] (숫자)은/를 날짜에 지불/지급"
        r"금\s*[가-힣]+?\s*\([₩\s]*[0-9,]+\)[은를]?\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일",
        # 패턴 2: "금 숫자원은/를 날짜에 지불/지급"
        r"금\s*[₩\s]*[0-9,]+\s*원[은를]?\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일",
        # 패턴 3: "잔금 [금액] 날짜에"
        r"잔금\s*[₩\s]*[0-9,]+\s*원?[을를]?\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일",
        # 패턴 4: 넓은 범위 - 금액 표현 후 날짜 (가장 관대한 패턴)
        r"(?:금|잔금)\s+[^0-9]*?(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일.*?(?:지불|지급)"
    ]

    extracted_balance_date = ""
    for i, pattern in enumerate(balance_date_patterns, 1):
        balance_match = re.search(pattern, raw_text, re.DOTALL)
        if balance_match:
            b_year, b_month, b_day = balance_match.group(1), balance_match.group(2).zfill(2), balance_match.group(3).zfill(2)
            extracted_balance_date = f"{b_year}.{b_month}.{b_day}"
            print(f"[DEBUG] 정규식 추출 - 잔금 지급일 (패턴 {i}): {extracted_balance_date}")
            break

    # 4. 중개보수 추출: "중개보수는 ... 금 920,000원"
    brokerage_patterns = [
        r"중개보수.*?금\s*([0-9,]+)\s*원",  # 패턴 1: "금 920,000원"
        r"중개보수.*?(\d{1,3}(?:,\d{3})*)\s*원",  # 패턴 2: 숫자+원
    ]

    extracted_brokerage_fee = ""
    for pattern in brokerage_patterns:
        brokerage_match = re.search(pattern, raw_text)
        if brokerage_match:
            extracted_brokerage_fee = brokerage_match.group(1).replace(",", "")
            print(f"[DEBUG] 정규식 추출 - 중개보수: {extracted_brokerage_fee}원")
            break

    # ========== LLM 프롬프트 (정규식 결과를 힌트로 제공) ==========

    regex_hints = ""
    if extracted_landlord or extracted_tenant:
        regex_hints += f"\n[자동 추출된 정보]\n- 임대인: {extracted_landlord}\n- 임차인: {extracted_tenant}\n"
    if extracted_period:
        regex_hints += f"- 계약기간: {extracted_period}\n"
    if extracted_balance_date:
        regex_hints += f"- 잔금 지급일: {extracted_balance_date}\n"
    if extracted_brokerage_fee:
        regex_hints += f"- 중개보수: {extracted_brokerage_fee}원\n"

    prompt = f"""당신은 사회초년생을 위한 임대차 계약 가이드입니다.

아래 계약서 텍스트를 읽고 계약의 핵심 내용을 처음 집을 구하는 사람도 이해할 수 있도록 정리해주세요.
{regex_hints}
반드시 아래 정보를 추출하세요.
- 계약 유형 (전세/월세)
- 보증금: 반드시 숫자를 포함할 것 (예: "금 이억칠백만원정 (\207,000,000)" → "207000000" 또는 "2억7천만원 (207000000)")
- 월세
- 임대인: 계약서 상단 "임대인( XXX )" 부분에서 추출 (위 자동 추출 정보 활용)
- 임차인: 계약서 상단 "임차인( XXX )" 부분에서 추출 (위 자동 추출 정보 활용)
- 계약기간: "YYYY.MM.DD ~ YYYY.MM.DD (약 N년)" 형식 (위 자동 추출 정보가 있다면 그대로 사용)
  예: "2026.09.15 ~ 2028.09.14 (약 2년)"
- 잔금 지급일: "YYYY.MM.DD" 형식 (위 자동 추출 정보가 있다면 그대로 사용)
  예: "2026.09.15"
- 중개보수: 계약서의 "제12조(중개보수 등)" 조항에서 금액만 추출 (위 자동 추출 정보가 있다면 그대로 사용)
  예: "920000" (숫자만, 콤마 제거)

추출이 어려운 항목은 "확인 어려움"으로 작성하세요.

그리고 사회초년생이 이해하기 쉽도록 아래 내용을 함께 작성하세요.

1. 한 줄 요약
예시:
"이 계약서는 보증금 2억 3천만원, 계약기간 2026.09.15 ~ 2028.09.14 (약 2년)의 전세 계약이에요."

2. 쉬운 설명
- 전세인지 월세인지 쉽게 설명
- 계약기간이 일반적인 수준인지 간단히 설명
- 월세가 없는 경우 "매달 월세를 내지 않는 계약이에요."처럼 설명

3. 계약 전 확인하면 좋은 사항
계약 내용에 맞게 2~4개 정도로, 항목 형식으로 한줄씩 띄워서 작성하세요.

예시:
- 계약서의 임대인과 등기부등본 소유자가 같은지 확인하세요.
- 계약서 주소와 등기부등본 주소가 일치하는지 확인하세요.
- 계약금 송금 전 근저당 여부를 확인하세요.
- 계약 후에는 전입신고와 확정일자를 받아야 보증금을 보호받을 수 있어요.
- 전세라면 전세보증금 반환보증 가입 가능 여부도 확인해보세요.

반환 형식 (JSON만):
{{
  "contract_type": "전세" 또는 "월세" 또는 "확인 어려움",
  "deposit": "보증금 - 반드시 숫자를 포함할 것 (예: 230000000 또는 2억 3천만원 (230000000))" 또는 "확인 어려움",
  "monthly_rent": "월세 (예: 50만원)" 또는 "해당없음" 또는 "확인 어려움",
  "landlord": "임대인 이름 (예: 이서준)" 또는 "확인 어려움",
  "tenant": "임차인 이름 (예: 박서연)" 또는 "확인 어려움",
  "period": "계약기간 (예: 2026.09.15 ~ 2028.09.14 (약 2년))" 또는 "확인 어려움",
  "balance_date": "잔금 지급일 (예: 2026.09.15)" 또는 "확인 어려움",
  "brokerage_fee": "중개보수 (예: 920000)" 또는 "확인 어려움",
  "summary": "한 줄 요약 (예: 이 계약서는 보증금 2억 3천만원, 계약기간 2026.09.15 ~ 2028.09.14 (약 2년)의 전세 계약이에요.)",
  "easy_explanation": "쉬운 설명 (2-3문장)",
  "checklist": ["확인사항1", "확인사항2", "확인사항3"]
}}

계약서 텍스트:
{raw_text}
"""
    response_text = _invoke_llm(prompt)
    parsed = _extract_json(response_text) or {}

    # ========== LLM 결과에 정규식 추출값을 폴백으로 적용 ==========

    # LLM이 추출하지 못한 경우 정규식 결과 사용
    if not parsed.get("period") or parsed.get("period") == "확인 어려움":
        if extracted_period:
            parsed["period"] = extracted_period
            print(f"[DEBUG] LLM 실패 → 정규식 결과 사용: period = {extracted_period}")

    if not parsed.get("balance_date") or parsed.get("balance_date") == "확인 어려움":
        if extracted_balance_date:
            parsed["balance_date"] = extracted_balance_date
            print(f"[DEBUG] LLM 실패 → 정규식 결과 사용: balance_date = {extracted_balance_date}")

    if not parsed.get("landlord") or parsed.get("landlord") == "확인 어려움":
        if extracted_landlord:
            parsed["landlord"] = extracted_landlord
            print(f"[DEBUG] LLM 실패 → 정규식 결과 사용: landlord = {extracted_landlord}")

    if not parsed.get("tenant") or parsed.get("tenant") == "확인 어려움":
        if extracted_tenant:
            parsed["tenant"] = extracted_tenant
            print(f"[DEBUG] LLM 실패 → 정규식 결과 사용: tenant = {extracted_tenant}")

    if not parsed.get("brokerage_fee") or parsed.get("brokerage_fee") == "확인 어려움":
        if extracted_brokerage_fee:
            parsed["brokerage_fee"] = extracted_brokerage_fee
            print(f"[DEBUG] LLM 실패 → 정규식 결과 사용: brokerage_fee = {extracted_brokerage_fee}")

    # ========== 교차검증용 정보 추가 추출 (주민번호, 주소) ==========

    # 1. 임대인 주민번호 앞 6자리 추출
    # 계약서 끝 부분 "임대인" 섹션에서 주민등록번호 찾기
    # 패턴: "임대인" 이후 텍스트에서 "주민등록번호 NNNNNN-N" 형식
    landlord_rrn_prefix = ""
    landlord_rrn_patterns = [
        r"임대인.*?주민(?:등록)?(?:번호)?[:\s]*([0-9]{6})[-\s]*[1-4]",  # "주민등록번호: 800101-1"
        r"임대인.*?([0-9]{6})[-\s]*[1-4]",  # 임대인 섹션에서 "800101-1" 패턴
    ]
    for pattern in landlord_rrn_patterns:
        match = re.search(pattern, raw_text, re.DOTALL)
        if match:
            landlord_rrn_prefix = match.group(1).strip()
            print(f"[DEBUG] 정규식 추출 - 임대인 주민번호 앞자리: {landlord_rrn_prefix}")
            break

    # 2. 계약 대상 주소 추출
    # 패턴: 계약서 1페이지 [임차주택의 표시] 섹션의 "소재지" 주소 우선 추출
    contract_address = ""

    # 먼저 [임차주택의 표시] 섹션 전체를 추출
    housing_section_pattern = r"\[?\s*임차주택의?\s*표시\s*\]?([\s\S]{0,800}?)(?:\[|제\d+조|임대인|임차인|중개대상물|특약)"
    housing_section_match = re.search(housing_section_pattern, raw_text, re.IGNORECASE)

    if housing_section_match:
        housing_section = housing_section_match.group(1)
        print(f"[DEBUG] [임차주택의 표시] 섹션 추출 성공 (길이: {len(housing_section)}자)")
        print(f"[DEBUG] 섹션 내용 미리보기: {housing_section[:200]}...")

        # [임차주택의 표시] 섹션 내에서만 주소 검색
        address_patterns_in_section = [
            # 패턴 1: "소재지" 레이블 (사무소소재지 제외)
            r"(?<!사무소)소재지\s*[:\s)]*([^\n]*?(?:서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원도|충청북도|충청남도|전라북도|전라남도|경상북도|경상남도|제주특별자치도)[^\n]{10,200})",
            # 패턴 2: (도로명주소) 형식
            r"\(도로명주소\)\s*((?:서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원도|충청북도|충청남도|전라북도|전라남도|경상북도|경상남도|제주특별자치도)[^\n]{10,200})",
            # 패턴 3: 시도명으로 시작하는 주소 (아파트/빌라 호수 포함)
            r"((?:서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원도|충청북도|충청남도|전라북도|전라남도|경상북도|경상남도|제주특별자치도)\s+[^\n]+?\d+(?:동|층|호)[^\n]{0,50})",
        ]

        for i, pattern in enumerate(address_patterns_in_section, 1):
            print(f"[DEBUG] [임차주택의 표시] 섹션 내 패턴 {i} 시도...")
            match = re.search(pattern, housing_section, re.IGNORECASE)
            if match:
                contract_address = match.group(1).strip()
                print(f"[DEBUG] 패턴 {i} 매칭 성공: {contract_address[:100]}...")
                break

    # [임차주택의 표시] 섹션에서 찾지 못했으면 전체 텍스트에서 폴백 검색
    if not contract_address:
        print("[DEBUG] [임차주택의 표시] 섹션에서 주소 찾기 실패, 전체 텍스트에서 폴백 검색...")
        address_patterns = [
            # 패턴 1: "부동산의 표시" 조항 내 주소
            r"부동산의?\s*표시.*?((?:서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원도|충청북도|충청남도|전라북도|전라남도|경상북도|경상남도|제주특별자치도)[^\n]{10,150})",
            # 패턴 2: 제1조 조항 내 주소
            r"제1조.*?((?:서울특별시|부산광역시|대구광역시|인천광역시|광주광역시|대전광역시|울산광역시|세종특별자치시|경기도|강원도|충청북도|충청남도|전라북도|전라남도|경상북도|경상남도|제주특별자치도)[^\n]{10,150})",
        ]

        for pattern in address_patterns:
            match = re.search(pattern, raw_text, re.DOTALL | re.IGNORECASE)
            if match:
                contract_address = match.group(1).strip()
                print(f"[DEBUG] 폴백 패턴 매칭 성공: {contract_address[:100]}...")
                break

    if contract_address:
        # 주소가 추출되었으면 정제 작업 수행
        print(f"[DEBUG] 주소 정제 전: {contract_address[:150]}...")

        # Step 1: 주소는 "동/호" 패턴 이후 불필요한 내용 제거
        # "1동 601호" 이후에 "토지", "건물", "지목" 등이 나오면 그 앞까지만 주소
        address_end_patterns = [
            r'(\d+동\s*\d+호)',  # "1동 601호" 패턴 찾기 (최우선)
            r'(\d+호)',          # "601호" 패턴 (동 없이 호만 있는 경우)
            r'(\d+층)',          # "10층" 패턴
            r'(\d+-\d+)',        # "286-22" 지번 패턴 (아파트명 없는 경우)
        ]

        address_end_match = None
        for pattern in address_end_patterns:
            match = re.search(pattern, contract_address)
            if match:
                address_end_match = match
                print(f"[DEBUG] 주소 끝 패턴 발견: {match.group(1)}")
                break

        if address_end_match:
            # 매칭된 패턴의 끝 위치까지만 주소로 인식
            end_pos = address_end_match.end()
            contract_address = contract_address[:end_pos].strip()
            print(f"[DEBUG] 주소 끝 패턴 적용 후: {contract_address}")

        # Step 2: 추가 불필요 키워드 제거 (혹시 남아있는 경우)
        cleanup_patterns = [
            r'\s+토\s*지',       # "토 지" 또는 "토지"
            r'\s+건\s*물',       # "건 물" 또는 "건물"
            r'\s+지목',          # "지목"
            r'\s+면적',          # "면적"
            r'\s+구조',          # "구조"
            r'\s+용도',          # "용도"
            r'\s+임차할?부분',   # "임차할부분" 또는 "임차부분"
            r'\s+전체',          # "전체"
            r'\s+주민(?:등록)?(?:번호)?',  # "주민등록번호"
            r'\s+전\s*화',       # "전화"
            r'\s+성\s*명',       # "성명"
            r'\s+서명',
            r'\s+날인',
            r'\s+사무소',        # "사무소"
            r',\s*사무소',       # ", 사무소"
            r'\s+V\s*신규',      # "V 신규" (계약 종류)
            r'\s+계약의?종류',   # "계약의종류"
        ]

        for cleanup in cleanup_patterns:
            before_cleanup = contract_address
            contract_address = re.split(cleanup, contract_address)[0].strip()
            if contract_address != before_cleanup:
                print(f"[DEBUG] 불필요 키워드 제거: '{cleanup}' → '{contract_address[:80]}...'")
                break

        # Step 3: 너무 길면 100자로 제한 (정상적인 주소는 100자 이내)
        if len(contract_address) > 100:
            contract_address = contract_address[:100].strip()

        print(f"[DEBUG] 최종 정제된 계약서 소재지 주소: {contract_address}")

    # ========== GPT Vision 결과로 보완 (하이브리드 OCR) ==========
    # main.py에서 미리 추출한 GPT Vision 결과가 있으면 사용
    gpt_vision_landlord = state.get("gpt_vision_landlord_name", "")
    gpt_vision_rrn = state.get("gpt_vision_landlord_rrn", "")
    gpt_vision_address = state.get("gpt_vision_contract_address", "")

    # ========== State에 임대인/임차인/중개보수/보증금 저장 ==========
    # CLOVA OCR + 정규식 결과를 우선 사용하고, 없으면 GPT Vision 결과 사용
    state["landlord_name"] = parsed.get("landlord", "") or gpt_vision_landlord
    state["landlord_rrn_prefix"] = landlord_rrn_prefix or gpt_vision_rrn
    state["contract_address"] = contract_address or gpt_vision_address
    # tenant_name은 교차검증 대상이 아니지만 참고용으로 저장
    state["tenant_name"] = parsed.get("tenant", "")
    state["brokerage_fee"] = parsed.get("brokerage_fee", "")

    # 디버깅 로그
    print(f"\n[계약서 교차검증 정보 추출]")
    print(f"  - 임대인 이름: {state.get('landlord_name') or '추출 실패'}")
    print(f"  - 임대인 주민번호 앞자리: {state.get('landlord_rrn_prefix') or '추출 실패'}")
    print(f"  - 계약서 소재지 주소 (임차주택의 표시): {state.get('contract_address') or '추출 실패'}\n")

    # 보증금 저장 (전세가율 계산용)
    # LLM이 파싱한 보증금에서 숫자만 추출하여 저장
    deposit_text = parsed.get("deposit", "")
    print(f"[DEBUG] nodes.py - parsed.get('deposit'): '{deposit_text}'")

    if deposit_text and deposit_text != "확인 어려움":
        # "2억 3천만원" 같은 텍스트에서 숫자만 추출
        # 패턴: 숫자+콤마 조합 (예: "230,000,000")
        deposit_match = re.search(r'([0-9,]+)', deposit_text)
        if deposit_match:
            deposit_raw = deposit_match.group(1).replace(",", "")
            print(f"[DEBUG] nodes.py - deposit_raw (콤마 제거): '{deposit_raw}'")
            if deposit_raw.isdigit():
                # 만원 단위로 변환하여 저장 (전세가율 계산 시 market_price와 단위 통일)
                state["deposit_amount"] = float(deposit_raw) / 10000
                print(f"[DEBUG] nodes.py - State 저장 deposit_amount: {state['deposit_amount']}만원 (원본: {deposit_text})")
            else:
                print(f"[WARNING] nodes.py - deposit_raw가 숫자가 아님: '{deposit_raw}'")
        else:
            print(f"[WARNING] nodes.py - deposit_text에서 숫자 패턴을 찾지 못함: '{deposit_text}'")
    else:
        print(f"[WARNING] nodes.py - deposit_text가 비어있거나 '확인 어려움': '{deposit_text}'")

    # ========== State에 날짜 정보 저장 (D-Day 계산용) ==========
    # 잔금 지급일
    if extracted_balance_date:
        # "YYYY.MM.DD" -> "YYYY-MM-DD" 형식으로 변환
        state["balance_date"] = extracted_balance_date.replace(".", "-")
        print(f"[DEBUG] State 저장 - balance_date: {state['balance_date']}")

    # 계약기간 시작일 (입주일)과 종료일 - 이미 위에서 추출한 period_match 재사용
    if period_match:
        # period_match에서 이미 추출한 변수들을 State에 저장
        # 주의: start_year 등은 이미 446-447번 줄에서 정의됨
        match_start_year = period_match.group(1)
        match_start_month = period_match.group(2).zfill(2)
        match_start_day = period_match.group(3).zfill(2)
        match_end_year = period_match.group(4)
        match_end_month = period_match.group(5).zfill(2)
        match_end_day = period_match.group(6).zfill(2)

        # 입주일 = 계약기간 시작일
        state["move_in_date"] = f"{match_start_year}-{match_start_month}-{match_start_day}"
        # 계약 종료일
        state["contract_end_date"] = f"{match_end_year}-{match_end_month}-{match_end_day}"
        print(f"[DEBUG] State 저장 - move_in_date: {state['move_in_date']}")
        print(f"[DEBUG] State 저장 - contract_end_date: {state['contract_end_date']}")

    # 계약일 추출 시도 (계약서 하단의 작성일)
    # 패턴: "YYYY년 MM월 DD일" 형식의 작성일
    contract_date_pattern = r"(?:작성일|계약일|작성연월일).*?(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일"
    contract_date_match = re.search(contract_date_pattern, raw_text)
    if contract_date_match:
        c_year, c_month, c_day = contract_date_match.group(1), contract_date_match.group(2).zfill(2), contract_date_match.group(3).zfill(2)
        state["contract_date"] = f"{c_year}-{c_month}-{c_day}"
        print(f"[DEBUG] State 저장 - contract_date: {state['contract_date']}")

    # 요약문 생성 (새 형식 우선, 없으면 기존 방식으로 폴백)
    if "summary" in parsed and parsed["summary"]:
        summary = parsed["summary"]
    else:
        # 폴백: 기존 방식으로 요약문 생성
        deposit = parsed.get("deposit", "확인 어려움")
        monthly_rent = parsed.get("monthly_rent", "확인 어려움")
        period = parsed.get("period", "확인 어려움")
        balance_date = parsed.get("balance_date", "확인 어려움")
        contract_type = parsed.get("contract_type", "확인 어려움")

        parts = []
        if deposit != "확인 어려움":
            parts.append(f"보증금 {deposit}")
        if contract_type == "월세" and monthly_rent not in ("확인 어려움", "해당없음"):
            parts.append(f"월세 {monthly_rent}")
        if period != "확인 어려움":
            parts.append(f"계약기간 {period}")
        if balance_date != "확인 어려움":
            parts.append(f"잔금 지급일 {balance_date}")

        type_phrase = f"{contract_type} 계약" if contract_type != "확인 어려움" else "계약"

        if parts:
            summary = f"이 계약서는 {', '.join(parts)}의 {type_phrase}이에요."
        else:
            summary = "계약서에서 핵심 정보를 확인하기 어려워요. 원문을 직접 확인해주세요."

    # 추가 정보 포함 (쉬운 설명 + 체크리스트)
    easy_explanation = parsed.get("easy_explanation", "")
    checklist = parsed.get("checklist", [])

    # 전체 요약문 조합
    full_summary = summary
    if easy_explanation:
        full_summary += f"\n\n{easy_explanation}"
    if checklist:
        # "계약 전 확인사항:" 뒤에 빈 줄 추가, 각 항목 사이에도 빈 줄 추가
        full_summary += "\n\n계약 전 확인사항:\n\n" + "\n\n".join([f"• {item}" for item in checklist])

    state["contract_summary"] = full_summary
    return state


# ---------------------------------------------------------------------------
# 5. compare_clauses - 특약사항 비교 (표준계약서 RAG + LLM)
# ---------------------------------------------------------------------------
def compare_clauses(state: ContractState) -> ContractState:
    """
    계약서 특약란을 표준계약서 조항과 비교해 위험 조항을 찾아낸다.
    특약란이 비어있으면 빈 배열을 반환한다 (프론트엔드에서 "특약 없음" 표시).
    """
    # contract_text 우선 사용, 없으면 raw_text 사용
    contract_text = state.get("contract_text", "")
    raw_text = state.get("raw_text", "")
    text_to_search = contract_text if contract_text else raw_text

    print("\n" + "=" * 80)
    print("[compare_clauses] 특약사항 검토 시작")
    print("=" * 80)
    print(f"검색 대상 텍스트 길이: {len(text_to_search)}자")

    # 특약란 추출 (여러 패턴 시도)
    special_clause_patterns = [
        r"특약(?:사항)?[:：\s]*]([\s\S]{10,2000})",  # "] ·" 패턴 (사용자 로그 기준)
        r"특약(?:사항)?[:：\s]+([\s\S]{10,2000})",   # 일반 패턴
        r"【특약사항】([\s\S]{10,2000})",             # 【】 괄호 패턴
    ]

    special_clause_text = ""
    for i, pattern in enumerate(special_clause_patterns, 1):
        print(f"\n패턴 {i} 시도: {pattern[:50]}...")
        match = re.search(pattern, text_to_search)
        if match:
            special_clause_text = match.group(1).strip()
            print(f"  ✓ 매칭 성공! 추출된 특약 길이: {len(special_clause_text)}자")
            print(f"  특약 내용 미리보기: {special_clause_text[:200]}...")
            break
        else:
            print(f"  ✗ 매칭 실패")

    if not special_clause_text or len(special_clause_text) < 10:
        # 특약이 너무 짧거나 없으면 빈 배열 반환
        print("\n⚠️  특약사항을 찾을 수 없거나 너무 짧습니다.")
        print("=" * 80 + "\n")
        state["clause_risks"] = []
        return state

    print(f"\n✅ 특약사항 추출 완료: {len(special_clause_text)}자")
    print(f"추출된 특약: {special_clause_text[:300]}...")
    print("=" * 80 + "\n")

    print("[INFO] 표준계약서 조항 검색 중...")
    standard_docs = search_relevant_docs(special_clause_text, category="standard")
    print(f"검색된 표준계약서 조항 길이: {len(standard_docs) if standard_docs else 0}자\n")

    prompt = f"""당신은 사회초년생을 위한 임대차 계약 가이드입니다.
아래 실제 계약서의 특약사항을 표준계약서와 비교하여, **임차인(세입자)에게 불리한 조항**만 찾아주세요.

[분석 기준]
1. 임차인에게 일방적으로 불리한 의무나 책임을 부과하는 조항
2. 원상복구 의무가 과도하게 명시된 경우
3. 위약금이나 손해배상이 과도한 경우
4. 임대인의 권리를 과도하게 보호하는 조항
5. 계약 해지 조건이 임차인에게 불리한 경우

[중요]
- 단순히 전입신고, 확정일자 등 일반적인 안내 조항은 위험 조항이 아닙니다.
- "임대인은 저당권 설정하지 않기로 한다"는 **임차인에게 유리한** 조항입니다.

위험 조항이 있으면 다음 형식의 JSON 리스트로 반환하세요:
[
  {{
    "clause": "위험하다고 판단된 특약 원문",
    "reason": "왜 위험한지 이유 (임차인 관점)",
    "revision_request": "임대인에게 요청할 수 있는 수정 문구"
  }}
]

위험 조항이 없으면 빈 리스트 []를 반환하세요.

[실제 계약서 특약사항]
{special_clause_text}

[참고 표준계약서 조항]
{standard_docs}
"""

    print("[INFO] LLM 분석 중...")
    response_text = _invoke_llm(prompt)
    print(f"LLM 응답 길이: {len(response_text)}자")
    print(f"LLM 응답 미리보기: {response_text[:300]}...\n")

    parsed = _extract_json(response_text)

    if parsed is None:
        print("⚠️  JSON 파싱 실패 - 빈 배열 반환")
        state["clause_risks"] = []
    elif isinstance(parsed, list):
        print(f"✅ 특약 위험 조항 {len(parsed)}개 발견")
        for i, risk in enumerate(parsed, 1):
            print(f"  {i}. {risk.get('clause', '')[:80]}...")
        state["clause_risks"] = parsed
    else:
        print(f"⚠️  예상치 못한 응답 타입: {type(parsed)}")
        state["clause_risks"] = []

    print("=" * 80 + "\n")
    return state


# ---------------------------------------------------------------------------
# 6. cross_check - 등기부등본 vs 계약서 3항목(소유자/주민등록번호앞자리/부동산주소) 대조
#    (규칙기반, LLM 미사용)
#
#    주소 비교: 등기부등본 표제부 주소 ↔ 계약서 1페이지 [임차주택의 표시] 소재지 주소
# ---------------------------------------------------------------------------
def _normalize_text(value: str) -> str:
    """비교를 위한 정규화 (공백 제거)"""
    return re.sub(r"\s+", "", value or "")


def _compare_field(a: str, b: str) -> str:
    """
    두 값을 정규화 후 비교해 "일치"/"불일치"/"비교불가" 중 하나를 반환한다.
    둘 중 하나라도 비어 있으면(OCR 미추출 등) 비교 자체가 불가능하므로 "비교불가".
    """
    norm_a = _normalize_text(a)
    norm_b = _normalize_text(b)

    if not norm_a or not norm_b:
        return "비교불가"

    return "일치" if norm_a == norm_b else "불일치"


def cross_check(state: ContractState) -> ContractState:
    """
    등기부등본과 계약서의 3개 항목(소유자, 주민등록번호 앞자리, 부동산 주소)을 대조한다.
    각 항목은 "일치"/"불일치"/"비교불가" 중 하나로 판정한다.
    LLM을 사용하지 않는 규칙기반 함수.

    비교 대상 state 필드:
      - 소유자: owner_name(등기부 소유자) ↔ landlord_name(계약서 임대인)
      - 주민등록번호 앞자리: owner_rrn_prefix(등기부) ↔ landlord_rrn_prefix(계약서)
      - 부동산 주소: registry_address(등기부 표제부 주소) ↔ contract_address(계약서 1페이지 [임차주택의 표시] 소재지)

    아직 OCR로 추출되지 않은 필드는 빈 문자열이며, 이 경우 해당 항목만 "비교불가"로 처리하고
    나머지 항목은 정상적으로 비교한다.
    """
    # 각 필드의 값 가져오기
    owner_registry = state.get("owner_name", "")
    owner_contract = state.get("landlord_name", "")
    rrn_registry = state.get("owner_rrn_prefix", "")
    rrn_contract = state.get("landlord_rrn_prefix", "")
    address_registry = state.get("registry_address", "")
    address_contract = state.get("contract_address", "")

    # 교차검증 직전 로그
    print("\n" + "=" * 80)
    print("[교차검증 시작 - 항목 확인]")
    print("=" * 80)
    print(f"📋 등기부등본 정보:")
    print(f"   - 소유자 이름: '{owner_registry}' {'' if owner_registry else '⚠️ 누락'}")
    print(f"   - 주민번호 앞자리: '{rrn_registry}' {'' if rrn_registry else '⚠️ 누락'}")
    print(f"   - 주소: '{address_registry}' {'' if address_registry else '⚠️ 누락'}")
    print(f"\n📄 계약서 정보:")
    print(f"   - 임대인 이름: '{owner_contract}' {'' if owner_contract else '⚠️ 누락'}")
    print(f"   - 임대인 주민번호 앞자리: '{rrn_contract}' {'' if rrn_contract else '⚠️ 누락'}")
    print(f"   - 소재지 주소 (임차주택의 표시): '{address_contract}' {'' if address_contract else '⚠️ 누락'}")
    print("=" * 80 + "\n")

    # 비교 결과
    owner_result = _compare_field(owner_registry, owner_contract)
    rrn_result = _compare_field(rrn_registry, rrn_contract)
    address_result = _compare_field(address_registry, address_contract)

    # 항목별 상세 결과 (UI에서 테이블로 표시용)
    state["cross_check_items"] = {
        "owner": {
            "status": owner_result,
            "registry_value": owner_registry or "-",
            "contract_value": owner_contract or "-"
        },
        "rrn": {
            "status": rrn_result,
            "registry_value": rrn_registry or "-",
            "contract_value": rrn_contract or "-"
        },
        "address": {
            "status": address_result,
            "registry_value": address_registry or "-",
            "contract_value": address_contract or "-"
        }
    }

    if owner_result == "비교불가" and rrn_result == "비교불가" and address_result == "비교불가":
        state["cross_check_result"] = (
            "등기부등본과 계약서 중 한 쪽의 소유자·주민등록번호·주소 정보가 없어 대조할 수 없어요. "
            "두 문서를 모두 업로드해주세요."
        )
        return state

    mismatches = []
    if owner_result == "불일치":
        mismatches.append("소유자(임대인) 이름")
    if rrn_result == "불일치":
        mismatches.append("주민등록번호 앞자리")
    if address_result == "불일치":
        mismatches.append("부동산 주소")

    if mismatches:
        # "사기"라는 단어는 절대 사용하지 않고, 위임장 확인 문구를 반드시 포함
        state["cross_check_result"] = (
            f"등기부등본과 계약서의 {', '.join(mismatches)}이(가) 달라요. "
            "대리 계약일 수 있으니 위임장을 확인하세요."
        )
    else:
        state["cross_check_result"] = "확인 가능한 항목이 모두 일치해요."

    return state


# ---------------------------------------------------------------------------
# 7. get_guide - Phase 3(체크리스트진행중) 절차 안내 리스트 생성
#    (규칙기반, LLM 미사용)
#
# ⚠️ 이 함수는 사용자의 자연어 입력을 해석해서 상태(stage 등)를 바꾸는 로직이 아니다.
# 절차 완료 처리는 C가 만드는 체크박스(버튼) 클릭으로만 이루어지므로, 여기서는
# "완료했어" 같은 자연어를 감지하지 않는다. get_guide()는 A의 schedule/deadlines.py가
# 계산한 절차명 + D-Day(또는 고정 날짜) 목록을 받아, data/contract_guide.md에서 같은
# 절차명의 안내문(필요 서류·놓치면 생기는 문제)을 찾아 합친 뒤, 전체 절차 리스트를
# 한 번에 반환한다.
# ---------------------------------------------------------------------------

_CONTRACT_GUIDE_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "contract_guide.md"
)

# ddays 결과를 아직 확인할 수 없을 때(입주일·잔금일 미입력 등) 대신 보여줄 안내 문구.
# 절차 리스트 자체는 항상 보여주고, 일정만 "확인 필요" 상태로 표시한다.
_SCHEDULE_UNKNOWN_NOTICE = "일정 미확인 (입주일·잔금일을 입력하면 D-Day가 표시돼요)"


def _parse_contract_guide(path: str = _CONTRACT_GUIDE_PATH) -> dict:
    """
    data/contract_guide.md를 절차명(## 헤더) 기준으로 파싱해
    {"절차명": {"required_documents": "...", "risk_if_missed": "..."}} 형태로 반환한다.
    파일이 없거나 형식이 어긋난 섹션은 건너뛴다 (없는 필드는 빈 문자열).
    """
    guide_map = {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        return guide_map

    for section in re.split(r"(?m)^##\s+", text)[1:]:
        lines = section.strip().splitlines()
        if not lines:
            continue

        procedure_name = lines[0].strip()
        body = "\n".join(lines[1:])

        doc_match = re.search(r"필요\s*서류\s*:\s*(.+)", body)
        risk_match = re.search(r"놓치면\s*생기는\s*문제\s*:\s*(.+)", body)

        guide_map[procedure_name] = {
            "required_documents": doc_match.group(1).strip() if doc_match else "",
            "risk_if_missed": risk_match.group(1).strip() if risk_match else "",
        }

    return guide_map


def _normalize_ddays(deadlines) -> list:
    """
    A의 schedule/deadlines.py 결과를 [{"procedure": "절차명", "schedule": "D-Day 또는 날짜"}]
    형태로 표준화한다.

    calculate_ddays()가 절차명·D-Day를 담은 list[dict]를 반환하면 그대로 사용하고,
    (현재 시점 schedule/deadlines.py에 있는) calculate_deadlines()의
    {"절차명": "날짜 (설명)"} 형태의 dict도 함께 지원해 어느 쪽이 연결되어도 깨지지 않게 한다.
    """
    items = []

    if not deadlines:
        return items

    if isinstance(deadlines, list):
        for entry in deadlines:
            if not isinstance(entry, dict):
                continue
            procedure = entry.get("procedure") or entry.get("절차명") or entry.get("name")
            schedule = entry.get("d_day") or entry.get("date") or entry.get("schedule") or entry.get("기한")
            if procedure:
                items.append({"procedure": str(procedure), "schedule": str(schedule or _SCHEDULE_UNKNOWN_NOTICE)})
    elif isinstance(deadlines, dict):
        for procedure, schedule in deadlines.items():
            if procedure == "notice":  # calculate_deadlines()의 공통 안내 문구는 절차 항목이 아님
                continue
            items.append({"procedure": procedure, "schedule": schedule})

    return items


def get_guide(state: ContractState) -> ContractState:
    """
    Phase 3(체크리스트진행중) 절차 안내 리스트를 생성해 state["guide"]에 저장한다.

    입력: state["deadlines"] (A의 schedule/deadlines.py 결과. 절차명 + D-Day/날짜 포함)
    처리: 절차명별로 data/contract_guide.md에서 필요 서류·놓치면 생기는 문제를 찾아
          "절차명 + D-Day(또는 날짜) + 필요 서류 + 이 절차를 놓치면 생기는 문제"를 하나로 합침
    출력: state["guide"] = 전체 절차 리스트 (항목 하나씩이 아니라 한 번에 전부 반환)
          [{"procedure": "전입신고", "schedule": "2024-01-15 (...)",
            "required_documents": "...", "risk_if_missed": "..."}, ...]
    """
    deadlines = state.get("deadlines", {})
    guide_map = _parse_contract_guide()
    ddays_items = _normalize_ddays(deadlines)

    if not ddays_items:
        # 아직 일정 계산에 필요한 입주일·잔금일이 입력되지 않았어도, 어떤 절차를
        # 준비해야 하는지는 미리 보여준다 (일정만 "확인 필요" 상태로 표시).
        ddays_items = [
            {"procedure": procedure, "schedule": _SCHEDULE_UNKNOWN_NOTICE}
            for procedure in guide_map.keys()
        ]

    guide_list = []
    for item in ddays_items:
        procedure = item["procedure"]
        info = guide_map.get(procedure, {})
        guide_list.append({
            "procedure": procedure,
            "schedule": item["schedule"],
            "required_documents": info.get("required_documents") or "확인 필요",
            "risk_if_missed": info.get("risk_if_missed") or "확인 필요",
        })

    state["guide"] = guide_list
    return state


# ---------------------------------------------------------------------------
# [STAGE] B담당. main.py의 /sessions/messages가 qa_node 호출 전에 먼저 이 함수를
# 호출해서 확인함. 새 stage가 나오면 A의 state.update_stage() 호출함
# ---------------------------------------------------------------------------

# 단계 전환 키워드 (1차 규칙기반 매칭, 정확도를 위해 LLM보다 먼저 체크)
# v2: 9단계 State → 4단계 Phase 구조로 전면 변경 (CLAUDE.md 참조). VALID_STAGES와
# 반드시 동일한 문자열을 키로 사용할 것 (오타 하나로 안내 문구가 안 뜨는 버그가 생김).
_STAGE_KEYWORDS = {
    "등기부등본분석중": ["등기부등본 올렸", "등기부등본 업로드", "등기부 확인해줘"],
    "계약서검토중": ["계약서 썼", "계약서 작성", "계약서 검토", "계약서 올렸", "계약서 업로드"],
    "체크리스트진행중": ["체크리스트 보여줘", "진행 체크리스트", "계약금 냈", "잔금 냈", "전입신고 했", "확정일자 받았", "보증보험 가입"],
    "리포트추출중": ["리포트 뽑아줘", "리포트 추출", "계약 리포트", "정리해서 줘"],
    "계약취소": ["계약 취소", "취소할래", "그만할래"],
}


def detect_stage_transition(message: str, current_stage: str) -> Optional[str]:
    """
    사용자 채팅 메시지를 분석해 계약 진행 단계가 전환되어야 하는지 판단한다.
    전환 대상이 아니면 None을 반환하며, 이 경우 main.py는 일반 질문으로 보고 qa_node로 넘긴다.
    """
    # 1차: 키워드 규칙기반 매칭 (빠르고 확실한 경우)
    for stage, keywords in _STAGE_KEYWORDS.items():
        if stage == current_stage:
            continue
        if any(keyword in message for keyword in keywords):
            return stage

    # 2차: 키워드로 못 잡은 애매한 표현은 LLM으로 분류
    prompt = f"""사용자의 채팅 메시지를 보고, 임대차 계약 진행 단계가 전환되어야 하는지 판단해줘.

가능한 단계 목록: {VALID_STAGES}
현재 단계: {current_stage}

메시지가 단계 전환을 나타내지 않으면(예: 단순 질문) "해당없음"을 반환해줘.
단계 전환을 나타내면 위 목록 중 정확히 일치하는 단계 이름 하나만 반환해줘.

반환 형식 (JSON만):
{{"next_stage": "단계 이름" 또는 "해당없음"}}

메시지: {message}
"""
    response_text = _invoke_llm(prompt)
    parsed = _extract_json(response_text) or {}
    next_stage = parsed.get("next_stage")

    if next_stage in VALID_STAGES and next_stage != current_stage:
        return next_stage

    return None


# ---------------------------------------------------------------------------
# [DAY2 신규] 보증보험 가입예상 (규칙 기반 판정)
# ---------------------------------------------------------------------------
def estimate_guarantee_insurance(state: ContractState) -> dict:
    """
    전세보증보험 가입 가능성을 규칙 기반으로 예상합니다.

    ⚠️ 주의: 이 판정은 참고용일 뿐이며, 실제 보험 가입 가능 여부는 보증기관의
    심사 결과에 따라 달라질 수 있습니다. 반드시 보증기관에 직접 확인하세요.
    (그래서 "가입 가능"/"불가능"처럼 단정하지 않고 level 3단계 + 참고용 리스트로만 안내한다)

    판정 기준 (4가지 항목):
    1. 압류/가압류 감지 여부 (seizure_detected)
    2. 근저당권 설정 여부 (registry_data.max_claim_amount)
    3. 위반건축물 여부 (building_data.is_violation_building)
    4. 소유자 일치 여부 (cross_check_result)

    각 항목은 데이터가 있으면 confirmed(확인된 사실)에, 데이터 자체가 없어 확인하지
    못했으면 needs_check(추가 확인 필요)에 담는다.

    Returns:
        {
            "level": "높음" | "보통" | "낮음",
            "confirmed": ["확인된 사실1", ...],
            "needs_check": ["추가로 확인이 필요한 사항1", ...],
            "disclaimer": "보증기관 직접 확인 필요 고지문"
        }
    """
    confirmed = []
    needs_check = []
    risk_count = 0

    # registry_data에서 등기부등본 정보 읽기 (압류, 근저당 모두 여기에 있음)
    registry_data = state.get("registry_data")

    # 디버깅: registry_data 확인
    print(f"[DEBUG] estimate_guarantee_insurance - registry_data: {registry_data}")

    # 1. 압류/가압류 확인 - registry_data에서 읽기
    seizure_detected = False
    if registry_data:
        seizure_detected = registry_data.get("seizure_detected", False)
        print(f"[DEBUG] estimate_guarantee_insurance - seizure_detected from registry_data: {seizure_detected}")
    else:
        print(f"[DEBUG] estimate_guarantee_insurance - registry_data가 None 또는 빈 딕셔너리입니다")

    if seizure_detected:
        confirmed.append("압류 또는 가압류 기록이 확인되었습니다")
        risk_count += 2  # 압류는 심각한 위험 요소
        print(f"[DEBUG] estimate_guarantee_insurance - confirmed에 압류 확인 메시지 추가됨")
    else:
        confirmed.append("압류·가압류 기록은 확인되지 않았습니다")
        print(f"[DEBUG] estimate_guarantee_insurance - confirmed에 압류 없음 메시지 추가됨")

    # 2. 근저당권 확인
    if registry_data:
        max_claim_amount = registry_data.get("max_claim_amount", 0.0)
        if max_claim_amount > 0:
            confirmed.append(f"근저당권이 설정되어 있습니다 (채권최고액: {max_claim_amount:,.0f}만원)")
            risk_count += 1
        else:
            confirmed.append("등기부등본상 근저당권은 확인되지 않았습니다")
    else:
        needs_check.append("등기부등본 정보를 확인하지 못해 근저당권 설정 여부를 알 수 없어요")

    # 3. 위반건축물 확인
    building_data = state.get("building_data")
    if building_data:
        if building_data.get("is_violation_building"):
            confirmed.append("건축물대장상 위반건축물로 등재되어 있습니다")
            risk_count += 2  # 위반건축물도 심각한 위험 요소
        else:
            confirmed.append("위반건축물로 등재되어 있지 않습니다")
    else:
        needs_check.append("건축물대장 조회에 실패해 위반건축물 여부를 확인하지 못했어요")

    # 4. 교차검증 결과 확인 (이름, 주민번호, 주소)
    cross_check_items = state.get("cross_check_items")
    if cross_check_items and isinstance(cross_check_items, dict):
        # cross_check_items: {
        #   "owner": {"status": "일치" | "불일치" | "비교불가", "registry_value": "...", "contract_value": "..."},
        #   "rrn": {"status": "일치", ...},
        #   "address": {"status": "일치", ...}
        # }

        owner_info = cross_check_items.get("owner", {})
        rrn_info = cross_check_items.get("rrn", {})
        address_info = cross_check_items.get("address", {})

        # 이름 확인
        owner_status = owner_info.get("status", "비교불가")
        if owner_status == "일치":
            confirmed.append("등기부등본 소유자와 계약서 임대인의 이름이 일치합니다")
        elif owner_status == "불일치":
            confirmed.append("등기부등본 소유자와 계약서 임대인의 이름이 일치하지 않습니다")
            risk_count += 2  # 이름 불일치는 심각
        else:
            needs_check.append("소유자·임대인 이름 정보를 확인하지 못했어요")

        # 주민번호 확인
        rrn_status = rrn_info.get("status", "비교불가")
        if rrn_status == "일치":
            confirmed.append("주민등록번호 앞자리가 일치합니다")
        elif rrn_status == "불일치":
            confirmed.append("주민등록번호 앞자리가 일치하지 않습니다")
            risk_count += 2  # 주민번호 불일치는 심각
        else:
            needs_check.append("주민등록번호 앞자리 정보를 확인하지 못했어요")

        # 주소 확인
        address_status = address_info.get("status", "비교불가")
        if address_status == "일치":
            confirmed.append("등기부등본과 계약서의 부동산 주소가 일치합니다")
        elif address_status == "불일치":
            confirmed.append("등기부등본과 계약서의 부동산 주소가 일치하지 않습니다")
            risk_count += 1  # 주소 불일치는 중간 정도 위험
        else:
            needs_check.append("부동산 주소 정보를 확인하지 못했어요")
    else:
        needs_check.append("소유자·임대인 교차검증이 아직 완료되지 않았어요")

    # 판정 (risk_count가 높을수록 가입 가능성을 낮게 참고 안내)
    if risk_count >= 3:
        level = "낮음"
    elif risk_count >= 1:
        level = "보통"
    else:
        level = "높음"

    disclaimer = (
        "⚠️ 이 판정은 참고용입니다. 실제 보증보험 가입 가능 여부는 "
        "HUG(주택도시보증공사), SGI서울보증, HF한국주택금융공사 등 보증기관의 "
        "심사 결과에 따라 달라질 수 있으므로 반드시 직접 확인하시기 바랍니다."
    )

    return {
        "level": level,
        "confirmed": confirmed,
        "needs_check": needs_check,
        "disclaimer": disclaimer,
    }


# ---------------------------------------------------------------------------
# [DAY2 신규] AI 최종 종합의견 생성 (LLM 기반)
# ---------------------------------------------------------------------------
def generate_final_opinion(state: ContractState) -> str:
    """
    계약 전체 분석 결과를 바탕으로 AI의 최종 종합의견을 생성합니다.

    구성 순서:
    1. 확인된 사실 요약 (객관적 데이터)
    2. 주의사항 안내
    3. 다음 행동 제안

    Returns:
        3~4문장으로 구성된 종합의견 문자열
    """
    # State에서 필요한 정보 추출
    registry_data = state.get("registry_data") or {}
    building_data = state.get("building_data") or {}
    market_data = state.get("market_data") or {}
    contract_data = state.get("contract_data") or {}

    risk_level = state.get("risk_level", "")
    risk_ratio = state.get("risk_ratio")
    seizure_detected = registry_data.get("seizure_detected", False)  # registry_data에서 읽기
    clause_risks = state.get("clause_risks", [])
    cross_check_result = state.get("cross_check_result", "")
    missing_fields = state.get("missing_fields", [])

    # 프롬프트 구성
    prompt = f"""당신은 사회초년생을 위한 임대차 계약 전문가입니다.
아래 분석 결과를 바탕으로 최종 종합의견을 작성해주세요.

[분석 결과]
- 위험도 수준: {risk_level}
- 근저당 비율: {f'{risk_ratio:.1f}%' if risk_ratio else '계산 불가'}
- 압류/가압류: {'감지됨 ⚠️' if seizure_detected else '감지 안됨'}
- 위반건축물: {building_data.get('usage_type', '확인 안됨')}
- 최근 실거래가: {market_data.get('detail', '조회 안됨')}
- 교차검증: {cross_check_result or '미실시'}
- 누락된 필수항목: {', '.join(missing_fields) if missing_fields else '없음'}
- 특약 위험도: {len([c for c in clause_risks if c.get('risk') in ['높음', '위험']])}개 위험 특약

[작성 규칙]
1. 확인된 사실을 객관적으로 요약 (1문장)
2. 주의해야 할 점을 구체적으로 안내 (1~2문장)
3. 다음에 취해야 할 행동을 제안 (1문장)
4. 총 3~4문장, 친근하지만 전문적인 톤
5. 과도한 걱정이나 단정적 표현은 지양
6. "반드시", "절대" 같은 강한 표현 대신 "권장합니다", "확인하세요" 사용

출력 형식: 평문 (JSON 아님)
"""

    opinion = _invoke_llm(prompt)
    return opinion.strip()

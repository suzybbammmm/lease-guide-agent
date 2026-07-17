# CLAUDE.md (v3 — 건물 리포트·위험도·보증보험예상·AI종합의견 반영)

이 파일은 Claude Code가 이 저장소에서 작업할 때 항상 참고하는 프로젝트 컨텍스트입니다.
v2(4-Phase 구조)에서 **파이프라인 순서와 State 구조만 개편**되었습니다. 4-Phase 골격, 철칙, Git 워크플로우는 v2와 동일하니 그대로 따르고, 아래 바뀐 부분만 확인하세요.

## 오늘(Day2) 바뀌는 핵심 흐름

```mermaid
flowchart TD
  R1[Phase1: 등기부등본 업로드·OCR] --> R2[주소·채권최고액·압류여부·소유자 저장]
  R2 --> R3[국토부 실거래가 API + 건축HUB 위반건축물 API 호출, 주소 기준]
  R3 --> R4[건물 리포트 화면 표시: 위반건축물여부·최근실거래가]
  R4 --> C1[Phase2: 계약서 업로드·OCR]
  C1 --> C2[보증금·계약기간·임대인·주민등록번호앞자리 저장]
  C2 --> C3[계약서 요약 + 특약사항 설명 — 기존 구현, 그대로 유지]
  C3 --> C4[교차검증: 소유자·주민번호·주소 비교 — 기존 구현, 확인만]
  C4 --> F1[신규: 전세가율·위험비율 계산 — R3 캐시된 실거래가 재사용]
  F1 --> F2[신규: 보증보험 가입예상]
  F2 --> F3[신규: AI 최종 종합의견]
```

**바뀐 핵심 원칙**: 건물 리포트(위반건축물·실거래가)는 등기부등본만으로 Phase1에서 바로 제공한다. 이때 조회한 실거래가(`market_data`)는 저장해뒀다가, 계약서·교차검증까지 끝난 뒤 **API를 다시 호출하지 않고 재사용**해서 위험도를 계산한다. 사용자 입력 시세 필드는 완전히 제거한다.

## ⚠️ 효율화 원칙 — 새로 만들기 전에 기존 코드부터 확인할 것

아래 함수들은 **이미 구현되어 있으니 새로 만들지 말고, 우선 그대로 동작하는지 확인부터 하고 필요한 부분만 고칠 것**:
- `agent/nodes.py`의 `cross_check()` — 소유자·주민번호·주소 3항목 비교 로직 이미 구현됨. 항목이 누락됐으면 그 항목만 추가.
- `agent/nodes.py`의 `analyze_risk()`, `summarize_registry_ocr()` — 등기부등본 분석 로직 재사용, Phase1 응답에 건물 리포트만 이어붙이면 됨.
- `building/report.py`의 위반건축물 조회 로직(Day1에 이미 구현) — 새로 만들지 말고 그대로 호출.
- `static/script.js`의 `renderRiskBadge()`, 압류 감지 게이지 컴포넌트 — 전세가율·위험비율 게이지에도 동일 컴포넌트 재사용.

## 파일 소유권 (Day2 변경분)

| 역할 | 파일/함수 | 상태 | 할 일 |
| --- | --- | --- | --- |
| A | `agent/state.py` | 수정 | 사용자 입력 `market_price` 필드 제거. `registry_data`, `building_data`, `market_data`, `contract_data` 4개 딕셔너리 추가. `reset_state()`에 4개 모두 포함 |
| A | 등기부등본 분석 엔드포인트 (`main.py`) | 수정 | 등기부등본 OCR 완료 시 `market_data`·`building_data` 자동 조회·저장하는 트리거 추가 |
| A | `main.py`의 `POST /final-analysis` (신규) | 신규 | 계약서·교차검증 완료 후 위험도+보증보험예상+AI종합의견 호출을 묶어 반환. `market_data`는 재조회 없이 재사용 |
| A | `schedule/deadlines.py`, Phase4 리포트 생성 | 수정 | 새 4개 딕셔너리를 참조하도록 변수명만 갱신 (로직 자체는 유지) |
| B | `building/market_service.py` (신규, 또는 `building/report.py`에서 분리) | 신규 | `fetch_recent_market_price(address)` — 국토부 실거래가 API, 실패 시 None |
| B | `building/report.py`의 위반건축물 조회 | **재확인만** | `is_violation_building`, `usage_type` 반환값 형식 확인 |
| B | `agent/nodes.py`의 `calculate_jeonse_ratio()`, `calculate_risk_ratio()` | 수정 | 사용자 입력 시세 파라미터 제거, `market_data.market_price` 하나로 통일. 공식: 전세가율=(보증금÷시세)×100, 위험비율=(보증금+채권최고액)÷시세×100 |
| B | `agent/nodes.py`의 `cross_check()` | **재확인만** | 이미 구현됨, 3항목(소유자/주민번호/주소) 정상 반환하는지만 확인 |
| B | `agent/nodes.py`의 `estimate_guarantee_insurance()` (신규) | 신규 | 압류·근저당·위반건축물·소유자일치 4가지로 높음/보통/낮음 규칙판정. 단정 아님을 주석 명시, 고정 고지문 포함 |
| B | `agent/nodes.py`의 `generate_final_opinion()` (신규) | 신규 | 확인된 사실 → 주의사항 → 다음 행동 제안 순서 3~4문장 LLM 생성 |
| C | Phase1 화면 (`static/index.html`, `script.js`) | 수정 | 사용자 시세 입력칸 제거. 등기부등본 분석 완료 시 건물 리포트 카드(위반건축물·실거래가) 바로 표시 |
| C | 계약서 요약·특약·교차검증 화면 | **재확인만** | 이미 구현됨, 배지 색상이 CSS 변수(`--risk-safe`/`--risk-danger`) 쓰는지만 확인 |
| C | 위험도·보증보험예상·AI종합의견 섹션 (신규) | 신규 | 교차검증 결과 화면 **아래에 이어붙이는 형태**로 3개 카드 추가 (별도 페이지 이동 아님) |

## 변수·함수명 통일 기준 (v3 신규/변경분)

- **State 딕셔너리 4종** (모두 `agent/state.py`에 위치, `계약취소` 시 전부 초기화):
  - `registry_data`: `{address, max_claim_amount, seizure_detected, owner_name}`
  - `building_data`: `{is_violation_building, usage_type}` (조회 실패 시 `None`)
  - `market_data`: `{market_price, transaction_date}` (조회 실패 시 `None`, **한 번만 조회하고 재사용**)
  - `contract_data`: `{deposit_amount, contract_period, landlord_name, landlord_rrn_prefix}`
- 위험도 계산 함수는 시세 파라미터로 **오직 `market_data.market_price`만** 받는다. "사용자 입력 시세"라는 개념·변수명은 코드에서 완전히 제거한다.
- `estimate_guarantee_insurance()`의 반환값은 항상 `{level, confirmed, needs_check, disclaimer}` 4개 키를 포함한다. `level`은 `"높음"`/`"보통"`/`"낮음"` 3개 문자열로 고정.
- 불일치·낮음 등급을 표현할 때 "사기"·"위험한 집주인" 같은 단정적 표현은 코드 주석·안내 문구 어디에도 쓰지 않는다. "확인이 필요해요" 톤을 유지한다.

## 지금 뭐부터 해야 하는지 (Day2 우선순위)

1. **(A) `state.py` 4개 딕셔너리 구조 확정** — B/C 작업의 전제 조건, 최우선으로 끝내고 팀 채팅방에 필드명 공유
2. **(A) 등기부등본 완료 트리거** — B의 시세·위반건축물 조회 함수가 준비되는 대로 바로 연결
3. **(B) `market_service.py` + 위반건축물 재확인** — A의 트리거보다 먼저 함수 자체는 준비 가능, 병렬 진행
4. **(B) 위험도 계산식 수정, `cross_check()` 재확인** — 기존 로직 재사용이라 빠르게 끝날 것
5. **(A) `/final-analysis` 엔드포인트** — 3, 4번이 끝난 뒤 연결
6. **(B) `estimate_guarantee_insurance()`, `generate_final_opinion()` 신규 개발**
7. **(C) Phase1 화면 수정 → 계약서 화면 재확인 → 위험도/보증보험/AI의견 섹션 신규 제작** — 순서대로, A/B의 응답 구조가 정해지는 대로 뒤이어 진행

## Git 워크플로우, 철칙, .env 규칙

(v2와 동일 — 변경 없음)
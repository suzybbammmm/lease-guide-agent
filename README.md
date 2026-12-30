# 계약할래말래

### 사회초년생을 위한 AI 임대차 계약 가이드

**등기부등본과 계약서를 업로드하면 주요 정보·특약·문서 간 불일치를 정리하고, 계약 전 확인할 사항과 계약 후 일정을 안내합니다.**

`OCR + Vision` · `RAG` · `LangGraph` · `FastAPI`

> 이 페이지의 기능 설명과 실행 화면은 [시연 버전 코드](https://github.com/suzybbammmm/lease-guide-agent/tree/eebaad8)를 기준으로 정리했습니다. `main`에는 포트폴리오 문서와 이미지를 반영했으며, 실행 시 아래 안내에 따라 시연 버전을 사용합니다.

| 프로젝트 | 내용 |
| --- | --- |
| 개발 배경 | 2026년 여름방학 딥러닝 부트캠프 팀 프로젝트 |
| 개발 기간 | 5일 |
| 대상 사용자 | 임대차 계약 경험이 적은 사회초년생 |
| 구현 범위 | 전세 계약 검토를 중심으로 한 웹 MVP |

[핵심 기능](#핵심-기능) · [시스템 구조](#시스템-구조) · [RAG 지식베이스](#rag-지식베이스) · [실행 방법](#실행-방법) · [구현 범위와 개선 과제](#구현-범위와-개선-과제)

![등기부등본과 계약서의 주소 불일치를 표시하는 교차검증 화면](docs/images/cross-check.png)

등기부등본과 계약서의 이름·주민번호 앞자리·주소를 나란히 비교하고, 불일치한 항목을 표시합니다.

## 해결하려는 문제

처음 집을 계약할 때는 등기부등본의 권리관계, 계약서의 특약, 계약 후 신고 일정을 함께 이해하기 어렵습니다. 계약할래말래는 **문서에서 정보를 추출하고 → 서로 비교하고 → 확인할 사항을 쉬운 말로 안내하는 흐름**을 제공합니다.

5일간의 개발에서는 전세 중심으로 범위를 정하고, 문서 인식·검토·질의응답을 하나의 웹 서비스로 연결하는 데 집중했습니다.

## 핵심 기능

| 기능 | 사용자가 확인할 수 있는 내용 | 구현 방식 |
| --- | --- | --- |
| **등기부등본 분석** | 표제부·갑구·을구 요약, 소유자와 권리관계 | CLOVA OCR 텍스트 추출 + GPT-4o 이미지 해석 보완 |
| **계약서 검토** | 보증금·기간 등 주요 정보, 필수 항목 누락, 특약 검토 | 정보 추출 + GPT-4o-mini 요약 + 표준계약서 검색 |
| **문서 교차검증** | 소유자와 임대인 이름·주민번호 앞자리·주소의 일치 여부 | 문자열 정규화·비교, 정보 누락 시 비교불가 처리 |
| **최종 분석** | 전세가율·위험비율, 보증보험 가입예상, AI 종합의견 | 공공데이터 조회 + 규칙 기반 계산·판정 + LLM 설명 |
| **가이드 Q&A** | 계약 준비 안내, 수선책임·계약갱신 관련 질문, 용어 풀이 | 일반 안내와 법률 문서 검색 경로 분리 |
| **일정·리포트** | 계약 후 체크리스트와 D-Day, 분석 결과 모음 | 날짜 계산, 리포트 미리보기, 브라우저 인쇄로 PDF 저장 |

### 사용 흐름

**등기부등본 업로드 → 인식 결과·건물 정보 확인 → 계약서 업로드 → 특약·교차검증·최종 분석 → 계약 후 일정·리포트**

Q&A 화면에서는 계약 관련 질문을 별도로 입력할 수 있습니다.

### 전세가율·위험비율 계산

계약서에서 추출한 보증금과 조회한 거래금액을 사용해 비율과 계산 근거를 보여줍니다. 아래 샘플은 보증금 500만원, 조회 거래금액 1억 7,300만원을 사용한 결과입니다.

![전세가율과 위험비율의 수치 및 계산 근거](docs/images/risk-analysis.png)

<details>
<summary><strong>보증보험 가입예상 화면 보기</strong> — 확인된 내용과 추가 확인사항</summary>

압류·근저당·문서 정보 일치 여부·건축물 조회 결과를 참고해 가입 가능성을 규칙으로 분류합니다. 조회 실패와 추가 확인이 필요한 항목도 함께 안내합니다.

![보증보험 가입예상과 확인된 내용 및 추가 확인사항](docs/images/insurance-estimate.png)

</details>

각 이미지는 제공된 시연 화면이며, 비율 등급과 가입예상은 해당 샘플에 대한 프로젝트의 참고용 출력입니다.

## 시스템 구조

```mermaid
flowchart TD
    UI[웹 화면 · HTML / CSS / JavaScript] --> API[FastAPI]
    API --> OCR[PDF 이미지 변환 · CLOVA OCR]
    API --> VLM[GPT-4o · 문서 이미지 정보 추출]
    OCR --> STATE[ContractState · 문서 정보와 진행 상태]
    VLM --> STATE
    STATE --> GRAPH[LangGraph · 단계별 분석 워크플로]
    GRAPH --> RULE[필수 항목 확인 · 문서 비교]
    GRAPH --> LLM[GPT-4o-mini · 요약과 특약 설명]
    DOCS[법령 · 사례 · 표준계약서] --> EMB[한국어 임베딩 · FAISS]
    EMB --> LLM
    API --> PUBLIC[실거래가 · 건축물대장 API]
    PUBLIC --> FINAL[비율 계산 · 보증보험 예상 · 종합의견]
    STATE --> FINAL
    RULE --> UI
    LLM --> UI
    FINAL --> UI
    API --> QA[일반 안내 / 법률 Q&A]
    EMB --> QA
    QA --> UI
```

### 주요 설계

- **OCR과 이미지 해석 결합** — 텍스트만으로 표의 항목과 값을 연결하기 어려운 경우를 보완하기 위해 GPT-4o로 주요 정보를 구조화합니다. OCR·정규식 결과와 함께 사용하며, 추출 결과가 후속 검토의 입력이 됩니다.
- **계산과 설명의 역할 분리** — 비율 계산·문서 정보 비교는 코드로 처리하고, 문서 요약·특약 해석·종합의견은 LLM으로 생성합니다.
- **용도에 맞는 문서 검색** — 문서를 500자 단위, 50자 중첩으로 나누고 `law`·`glossary`·`standard` 카테고리로 검색합니다. 기본 검색 개수는 3개입니다.
- **단계별 상태 관리** — LangGraph가 현재 단계에 따라 분석 경로를 선택합니다. 계약서 검토는 필수 항목 확인 → 요약 → 특약 비교 → 교차검증 순서로 진행합니다.

> 전세가율 = 보증금 ÷ 조회 거래금액 × 100
>
> 위험비율 = (보증금 + 채권최고액) ÷ 조회 거래금액 × 100
>
> 화면의 위험 등급과 보증보험 가입예상은 프로젝트의 참고용 규칙입니다. 실제 계약의 안전성이나 보증기관 심사 결과를 보장하지 않습니다.

## RAG 지식베이스

[문서 로더](rag/loader.py)는 `data/docs/`의 Markdown 11개를 읽어 FAISS 인덱스를 구성합니다. 아래는 제공된 **RAG 지식베이스 폴더와 내용을 대조해 대응을 확인한 자료**입니다. PDF는 준비 자료이며, 실행 시에는 저장소에 정리된 Markdown을 사용합니다.

| 참고 자료 | 저장소에 반영된 내용 | 사용 경로 |
| --- | --- | --- |
| 주택임대차보호법 · 시행령 | [보호법](data/docs/law/housing_lease_protection_act.md), [시행령](data/docs/law/housing_lease_protection_act_decree.md) | `law` 검색 후보 |
| 민법 임대차 조항 | [임대차 관련 조항](data/docs/law/civil_code_lease.md) | `law` 검색 후보 |
| 민간임대주택에 관한 특별법 시행규칙 | [관련 조항 발췌](data/docs/law/private_rental_housing_act_excerpt.md) | `law` 검색 후보 |
| 한국부동산원 2025 임대차분쟁 조정사례집 | [수선·원상회복](data/docs/cases/dispute_repair_and_restoration.md), [갱신·해지](data/docs/cases/dispute_lease_renewal.md) | `law` 검색 후보 |
| HUG 전세피해지원 상담사례집 | [상담 사례](data/docs/cases/hug_counsel_cases.md) | `law` 검색 후보 |
| HF 일반전세지킴보증 · HUG 전세보증금반환보증 | [HF 안내](data/docs/guarantee/hf_guarantee_insurance.md), [HUG 안내](data/docs/guarantee/hug_guarantee_insurance.md) | `law` 검색 후보 |
| 전세 계약, 두렵지 않아요 — 전세 사기 예방 A to Z | [계약 가이드](data/contract_guide.md) | 별도 파일 파싱; FAISS 입력에서 제외 |

법률 Q&A는 수선책임·계약갱신 키워드에 해당하는 질문에서 `law` 문서를 검색합니다. 문서가 검색 후보에 포함되는 것과 개별 답변에서 근거로 선택되는 것은 다릅니다. **보증보험 가입예상 등급은 RAG가 아닌 규칙 기반 함수**에서 계산합니다.

표준계약서 비교용 `standard` 문서 1개와 용어 풀이용 `glossary` 문서 1개도 현재 코드에서 사용합니다. 다만 제공된 폴더의 원본과 출처 대응이 확인되지 않아 위 목록에서는 구분했습니다. [전체 입력 문서와 코드 사용 경로](docs/RAG_SOURCES.md)에서 확인할 수 있습니다.

## 기술 스택

| 영역 | 기술 |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn |
| AI 워크플로 | LangGraph, LangChain |
| 문서 인식 | CLOVA OCR, GPT-4o, pdf2image, Poppler |
| 텍스트 생성 | GPT-4o-mini |
| 검색 | HuggingFace `jhgan/ko-sroberta-multitask`, FAISS |
| Frontend | HTML, CSS, JavaScript, Tailwind CSS CDN |
| 외부 데이터 | 국토교통부 아파트 매매 실거래가·건축HUB 건축물대장 API |

## 실행 방법

먼저 [환경 설정 가이드](docs/SETUP.md)에 따라 API 키, Poppler, 법정동코드 파일을 준비합니다. 아래 명령은 시연 버전을 새 폴더에 내려받아 실행하는 과정입니다.

```bash
git clone --branch dev/C https://github.com/suzybbammmm/lease-guide-agent.git
cd lease-guide-agent
git checkout eebaad8
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m rag.loader
python -m uvicorn main:app --reload
```

- 웹 화면: <http://localhost:8000>
- API 문서: <http://localhost:8000/docs>
- 환경변수·데이터 준비·문제 해결: [SETUP.md](docs/SETUP.md)
- 실행 후 확인 항목: [검증 안내](docs/VERIFICATION.md)

## 프로젝트 구조

```text
lease-guide-agent/
├── main.py               # 업로드·분석·Q&A API와 외부 서비스 연결
├── agent/                # 상태, 단계별 그래프, 분석·질의응답 노드
├── ocr/                  # PDF OCR 및 Vision 정보 추출
├── rag/                  # 문서 분할, 임베딩, 검색, 용어사전
├── building/             # 주소 파싱, 실거래가·건축물대장 조회
├── schedule/             # 계약 후 일정 계산
├── static/               # 웹 화면·스타일·브라우저 리포트
├── data/docs/            # 검색에 사용하는 참고 문서
├── tests/                # 상태·일정·그래프 관련 검증 스크립트
└── docs/                 # 환경 설정·검증 안내·RAG 자료·실행 화면
```

## 구현 범위와 개선 과제

현재 저장소의 구현을 기준으로 작성했으며, OCR·RAG 정확도나 처리시간에 대한 정량 평가 결과는 아직 없습니다.

| 현재 범위·제약 | 개선 방향 |
| --- | --- |
| 전역 상태와 고정 `thread_id`를 사용하는 단일 사용자 데모 구조 | 사용자별 세션 분리와 영속 저장 |
| CLOVA OCR 경로는 PDF 앞 4페이지를 처리 | 긴 문서 처리 범위와 인식 실패 안내 개선 |
| 법률 Q&A의 근거 확인은 수선책임·계약갱신 키워드 경로에 적용; 그 밖의 질문은 일반 안내로 처리 | 질문 분류·검색·답변 보류를 각각 평가 |
| 실거래가 조회의 거래 선택은 제한적이며 동일 주택·면적·층의 시세를 보장하지 않음 | 주소·주택 특성 매칭과 거래 선택 개선 |
| 리포트는 웹 미리보기·브라우저 인쇄 지원, 서버의 PDF 생성 노드는 미구현 | 서버 PDF 생성과 결과 저장 |
| OCR·Vision·RAG를 결합한 처리 흐름 구현 | 필드 추출 정확도, 검색 적중률, 답변 근거 충실도 측정 |

법령·제도 안내는 저장된 참고 문서를 사용하므로 최신성 확인이 필요합니다. 이 프로젝트는 계약 검토를 돕는 학습용 MVP입니다.

문서: [환경 설정](docs/SETUP.md) · [검증 안내](docs/VERIFICATION.md) · [RAG 자료](docs/RAG_SOURCES.md) · [개발 컨텍스트](CLAUDE.md)

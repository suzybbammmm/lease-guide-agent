# RAG 입력 문서와 참고 자료

## 실제 로딩 범위

`rag/loader.py`는 `data/docs/` 하위의 지정된 카테고리 폴더에서 `**/*.md`를 읽습니다. 제공된 외부 RAG 폴더나 PDF를 직접 읽는 코드는 없습니다.

| 폴더 | 파일 수 | 검색 카테고리 |
| --- | --- | --- |
| `law/` | 4 | `law` |
| `cases/` | 3 | `law` |
| `guarantee/` | 2 | `law` |
| `contract_template/` | 1 | `standard` |
| `glossary/` | 1 | `glossary` |

총 11개 Markdown이 인덱스 생성 대상입니다. 분할은 500자·중첩 50자, 임베딩은 `jhgan/ko-sroberta-multitask`, 검색은 기본 상위 3개입니다. 기존 `faiss_index/`가 있으면 이를 재사용하므로 입력 문서 변경 후 `python -m rag.loader`로 재생성해야 합니다.

## 제공된 폴더와 내용이 대응하는 자료

파일명뿐 아니라 문서 제목·조항·사례 본문·코드의 참조 경로를 대조했습니다. 아래 표는 내용 대응을 설명하며 원본 전체를 그대로 적재했다는 뜻은 아닙니다.

| 제공 자료 | 현재 입력 파일 | 확인 근거 |
| --- | --- | --- |
| 주택임대차보호법, 법률 제21065호 | [housing_lease_protection_act.md](../data/docs/law/housing_lease_protection_act.md) | 제목·시행일·조항 |
| 주택임대차보호법 시행령, 대통령령 제36423호 | [housing_lease_protection_act_decree.md](../data/docs/law/housing_lease_protection_act_decree.md) | 제목·시행일·조항 |
| 민법, 법률 제07427호 | [civil_code_lease.md](../data/docs/law/civil_code_lease.md) | 제618조 등 임대차 조항 |
| 민간임대주택에 관한 특별법 시행규칙, 국토교통부령 제01544호 | [private_rental_housing_act_excerpt.md](../data/docs/law/private_rental_housing_act_excerpt.md) | 시행일·관련 조항 발췌 |
| 한국부동산원 2025 주택·상가건물 임대차분쟁 조정사례집 | [수선책임](../data/docs/cases/dispute_repair_and_restoration.md), [묵시적갱신](../data/docs/cases/dispute_lease_renewal.md) | 폴더의 `extracted_text_cleaned.txt`와 사례 본문 대응; 제목은 재정리됨 |
| 전세피해지원 상담사례집 | [hug_counsel_cases.md](../data/docs/cases/hug_counsel_cases.md) | 전세대출 연체 등 상담 사례·문서 내 출처 |
| HF 일반전세지킴보증 약관 및 유의사항 | [hf_guarantee_insurance.md](../data/docs/guarantee/hf_guarantee_insurance.md) | 상품명·약관·유의사항 정리 |
| HUG 전세보증금반환보증 | [hug_guarantee_insurance.md](../data/docs/guarantee/hug_guarantee_insurance.md) | 보증내용·대상·신청기한 정리 |

원본 PDF와 중간 추출 파일은 실행에 필요하지 않아 추가 복사하지 않았습니다. 저장소의 Markdown 링크로 실제 입력 내용을 확인할 수 있습니다.

## FAISS 외의 가이드

외부 `Jeonse_Contract_Guide_All_Pages.md`와 저장소의 [data/contract_guide.md](../data/contract_guide.md)는 같은 ‘전세 계약, 두렵지 않아요’ 안내서 내용에 대응하지만 완전히 동일한 파일은 아닙니다. `agent/nodes.py`의 `_parse_contract_guide()`와 `get_guide()`가 저장소 파일을 직접 파싱합니다. `data/docs/` 밖에 있으므로 FAISS 인덱스에 포함되지 않습니다.

## 출처 대응을 확정하지 않은 입력

- [standard_lease_contract.md](../data/docs/contract_template/standard_lease_contract.md)는 법무부 주택임대차표준계약서로 설명되어 있습니다. 제공 폴더의 ‘민간임대주택에 관한 특별법 시행규칙 별지 제24호서식 표준임대차계약서’는 조항 구성이 다른 양식입니다. 같은 원본으로 표기하지 않습니다. 현재 `compare_clauses()`는 이 Markdown을 `standard`로 검색합니다.
- [real_estate_glossary.md](../data/docs/glossary/real_estate_glossary.md)는 자체 출처를 ‘전세(사기)피해 예방 종합 안내 — 붙임 2 용어사전’으로 표기합니다. 제공 폴더에서 같은 원본을 확인하지 못했습니다. 로더의 인덱스 대상이지만 화면의 용어 찾기·정의 조회는 `rag/retriever.py`가 원본 Markdown을 직접 파싱해 처리합니다.

## 기능별 코드 연결

| 기능 | 코드 경로 | 실제 처리 |
| --- | --- | --- |
| 특약 비교 | `agent/nodes.py` → `compare_clauses()` | `standard` 문서 검색 후 LLM 해석 |
| 수선책임·갱신 Q&A | `agent/qa_node.py` → `law_qa()` | 주제 확인 → `law` 근거 거리 확인 → 검색 → 답변 |
| 일반 가이드 Q&A | `agent/qa_node.py` → `general_guide_qa()` | 검색 없이 LLM 안내 |
| 용어 풀이 | `rag/retriever.py` → `find_glossary_terms()`, `search_glossary()` | 원본 용어사전 파싱 |
| 보증보험 가입예상 | `agent/nodes.py` → `estimate_guarantee_insurance()` | 문서 추출값·조회 결과를 바탕으로 규칙 판정 |
| 계약 후 가이드 | `agent/nodes.py` → `get_guide()` | `data/contract_guide.md` 직접 파싱 |

이 문서는 코드와 제공 자료의 연결을 정리한 기록입니다. 검색 적중률·법률 답변 정확도 검증 결과는 아닙니다.

[README로 돌아가기](../README.md)

# Project context

## 프로젝트 개요

계약할래말래는 사회초년생의 전세 계약 검토를 돕는 Python 웹 프로젝트다. 등기부등본·계약서에서 정보를 추출하고, 주요 항목·특약·문서 간 일치 여부와 후속 확인사항을 안내한다.

사용자용 소개는 [README.md](README.md), 설정은 [docs/SETUP.md](docs/SETUP.md), 확인 절차는 [docs/VERIFICATION.md](docs/VERIFICATION.md)를 참고한다.

## 버전 확인

- `main`은 포트폴리오 문서를 제공하며, 애플리케이션 코드는 이전 개발 상태다.
- README의 실행 화면·기능 설명은 시연 버전 `eebaad8`을 기준으로 한다. `dev/C`에 해당 이력이 있다.
- 두 버전은 API 입력, 주소 조회, 상태 필드, UI가 다르다. 작업 전 현재 브랜치·커밋과 해당 코드를 먼저 확인한다.
- 문서만 수정할 때 시연 버전의 기능 커밋을 함께 병합하지 않는다.

## 저장소 구조

| 경로 | 역할 |
| --- | --- |
| `main.py` | FastAPI 엔드포인트, 업로드·분석·외부 서비스 연결 |
| `agent/state.py`, `agent/graph.py` | 상태 스키마와 단계별 LangGraph 워크플로 |
| `agent/nodes.py`, `agent/qa_node.py` | 분석·정보 비교·가이드·질의응답 |
| `ocr/extractor.py` | CLOVA OCR 텍스트 추출과 GPT-4o 이미지 해석 |
| `rag/` | 문서 로딩·분할·FAISS 검색·용어사전 파싱 |
| `building/` | 건물·거래 정보 조회; 주소 처리 방식은 버전별로 확인 |
| `schedule/` | 계약 후 일정 계산 |
| `static/` | HTML·CSS·JavaScript 웹 화면 |
| `data/docs/`, `data/contract_guide.md` | 코드에서 사용하는 참고 문서 |
| `tests/` | 상태·일정·그래프 관련 검증 스크립트 |
| `docs/` | 설정, 검증 안내, RAG 출처, 실행 화면 |

## 실행·검증

프로젝트 루트의 가상환경에서 실행한다. 시연 버전을 준비하는 방법과 외부 서비스 설정은 SETUP 문서에 있다.

```bash
python -m pip install -r requirements.txt
python -m rag.loader
python -m uvicorn main:app --reload
```

웹 화면은 `http://localhost:8000`, API 명세는 `/docs`다.

외부 API 없이 상태·일정 로직을 확인하는 명령:

```bash
python -m tests.test_state_v2
python -m tests.test_deadlines_v2
```

그래프·문서 분석 테스트는 LLM 호출을 포함할 수 있다. 실행 전 호출 경로를 확인하고, 실제 API를 호출하지 않았다면 전체 통합 검증 완료로 기록하지 않는다.

## 설계 기준

- 단계 상태는 `ContractState`와 `VALID_STAGES`를 기준으로 확인한다. 상태 필드를 바꾸면 그래프·API·UI의 입력과 응답을 함께 점검한다.
- 금액 계산과 문서 정보 비교는 코드, 요약·특약 해석·안내 문장 생성은 LLM이 담당한다. 추출값이 없을 때 일치나 안전으로 간주하지 않는다.
- RAG 입력은 `data/docs/`의 지정된 폴더에 있는 Markdown이다. PDF나 외부 자료 폴더를 직접 인덱싱하지 않는다.
- 분할 설정은 500자·중첩 50자, 임베딩은 `jhgan/ko-sroberta-multitask`, 검색은 기본 상위 3개다. `law`·`standard`·`glossary` 카테고리를 유지하고, 자료 변경 후 인덱스를 재생성한다.
- 일반 안내 Q&A와 수선책임·계약갱신 관련 법률 Q&A를 구분한다. 법률 경로의 근거 확인을 전체 질문에 적용한 것으로 설명하지 않는다.
- 용어 풀이와 계약 후 가이드는 원본 Markdown 직접 파싱 경로가 있다. [RAG 사용 경로](docs/RAG_SOURCES.md)를 참고한다.
- `graph.invoke()`의 `recursion_limit`은 그래프 실행 제한이며 LLM 재시도 횟수가 아니다.

## 현재 제약과 작업 주의사항

- 전역 상태·고정 `thread_id`를 사용하는 데모 구조다. 다중 사용자 세션 분리는 후속 작업이다.
- 서버의 PDF 리포트 노드는 미구현이다. 시연 버전의 웹 리포트는 브라우저 인쇄로 저장한다.
- 위험 등급·보증보험 가입예상은 참고용이다. 실제 보증 심사나 계약의 안전성을 확정하는 표현을 피한다.
- 의존성 버전은 고정되어 있지 않다. 재현성과 외부 데이터 최신성을 별도로 확인한다.
- `.env`, API 키, 실제 개인정보가 담긴 문서·로그를 커밋하지 않는다. 가상 샘플로 검증한다.
- 기존 미커밋 파일을 덮어쓰거나 함께 커밋하지 않는다. 변경 범위에 맞는 검증을 수행하고 실행 결과와 미확인 범위를 구분해 보고한다.

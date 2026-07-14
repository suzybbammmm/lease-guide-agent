# CLAUDE.md

이 파일은 Claude Code가 이 저장소에서 작업할 때 항상 참고하는 프로젝트 컨텍스트입니다.
파일을 수정하기 전에 반드시 아래 "파일 소유권"과 "변수명 통일 기준"을 먼저 확인하세요.

## 프로젝트 개요

- **서비스명**: 계약할래말래 — 사회초년생을 위한 AI 임대차 계약 가이드 챗봇
- **팀**: 노모어 피자 (전공자 A, 전공자 B, 비전공자 C) / 4일, 하루 6시간
- **스택**: FastAPI + LangGraph + CLOVA OCR + RAG(FAISS) + Claude API + 순수 HTML/CSS/JS 프론트
- **오늘이 Day 몇인지 항상 먼저 확인하고, 그날 범위에 맞는 작업만 하세요.** Day 3 저녁부터는 기능 동결이며 Day 4는 버그 수정과 발표 준비만 진행합니다.

## ⚠️ 작업 시작 전 필수 확인 (철칙 3가지)

1. **내 파일만 건드린다.** 다른 담당자의 파일을 고쳐야 할 것 같으면, 코드를 대신 수정하지 말고 "이 부분은 {담당자}의 {파일}을 수정해야 할 것 같은데, 먼저 협의가 필요합니다"라고 사용자에게 알리세요.
2. **하루 끝나면 반드시 push.** 미완성이어도 당일 작업분은 커밋·푸시합니다.
3. **Day 3 저녁 = 기능 동결.** 그 이후 요청은 새 기능 추가가 아니라 버그 수정·발표 준비인지 확인하세요.

## 프로젝트 구조 및 파일 소유권

```
project/
├── main.py                    ← A 담당 (엔드포인트 7개)
├── .env                        ← 공통 (절대 커밋/push 금지, .gitignore 확인)
├── agent/
│   ├── state.py                ← A만 수정. B/C가 State 필드 추가·변경이 필요하면
│   │                              코드를 먼저 짜지 말고 "A와 협의 필요"라고 안내할 것
│   ├── graph.py                 ← A 담당
│   ├── nodes.py                 ← B 담당 (F-1, F-3, F-4, F-5, F-6 관련 분석·비교·교차검증)
│   ├── qa_node.py               ← B 담당 (F-1, F-7 질문답변). nodes.py를 먼저 완성한 뒤 작업
│   └── question_node.py         ← C 담당
├── ocr/
│   └── extractor.py             ← A 담당 (신뢰도 점수 포함 반환)
├── schedule/
│   └── deadlines.py             ← A 담당 (F-10 기한 계산, 규칙 기반·LLM 미사용).
│                                    B의 get_guide()가 이 모듈을 import하므로
│                                    A가 Day 3 오전까지 먼저 완성해야 함
├── rag/
│   ├── loader.py                 ← B 담당 (법조항 + 조정사례 + 용어사전 + 표준계약서 로드)
│   └── retriever.py              ← B 담당
├── data/docs/                   ← B 담당 (law/, glossary/, standard/ 하위 폴더로 구분)
├── static/
│   ├── index.html                ← C 담당 (탭 4개: 채팅 / 업로드 / 특약검토 / 일정)
│   ├── style.css                 ← C 담당
│   └── script.js                 ← C 담당
└── requirements.txt              ← 새 라이브러리는 그날 사용한 사람이 직접 추가 후 push
```

| 역할 | 담당 파일 | 구현 기능 |
| --- | --- | --- |
| 전공자 A | main.py, agent/state.py, agent/graph.py, ocr/extractor.py, schedule/deadlines.py | 서버·State·문서인식·F-9(계약취소)·F-10(기한계산) |
| 전공자 B | agent/nodes.py, agent/qa_node.py, rag/loader.py, rag/retriever.py | F-1, F-3, F-4, F-5, F-6, F-7, F-10(안내문구) |
| 비전공자 C | static/*, agent/question_node.py | 화면 4탭, F-2(용어사전 토글), F-8(중개수수료 링크), 질문생성 |

## 4일 MVP 범위 — 이 기준이 다른 문서와 충돌하면 이게 우선

- **문서 형식**: PDF만 지원. 이미지 업로드는 이번 스프린트 범위 밖(후속 과제).
- **State**: 정상 진행 8단계 + `계약취소` 1개 = 총 9개 상태.
- **교차검증**: `owner_name`(등기부 소유자) ↔ `landlord_name`(계약서 임대인)만 비교. `tenant_name`(임차인명)은 비교 대상 아님.
- **위험 비율**: `(max_claim_amount + senior_claim_amount) ÷ market_price × 100`. `market_price`가 없거나 0 이하면 비율 계산을 생략하고 근저당·압류 존재 여부만 안내.
- **필수 UI 입력**: PDF, 사용자 시세(필수), 선순위 금액(선택).
- **기한 안내**: `contract_date`(계약일), `balance_date`(잔금일), `move_in_date`(실제 입주일)를 구분. 전입신고 참고 계산은 `move_in_date` 우선, 없으면 사용자에게 직접 입력 요청. 모든 일정 안내에는 "공식 확인 필요" 고지를 표시.
- **예외 처리**: 아래를 각각 별도 케이스로 처리 — 한 문서만 업로드된 교차검증, 저신뢰 OCR, 특약 없음, 근거 부족 특약, 전세·월세 불명 질문, 계약 범위 밖 질문.
- **개인정보**: 계약 취소·세션 종료 시 업로드 원본 삭제, 익명화된 이벤트 로그만 유지.
- **UI**: 모바일·PC 반응형, 계약취소 버튼은 모든 탭에서 항상 노출.
- **API·검색**: 분석 엔드포인트는 `POST /analyze` 하나로 통일. 벡터 저장소는 FAISS (TDD에 있는 별도 API 분리·pgvector는 후속 확장안이며 이번 MVP엔 적용하지 않음).

## 변수·함수명 통일 기준 — 절대 임의로 이름을 바꾸지 말 것

새 코드를 작성하거나 기존 코드를 리팩터링할 때, 아래 이름을 반드시 그대로 사용하세요. 다른 이름이 더 자연스러워 보여도 임의로 바꾸면 A/B/C 간 연동이 깨집니다.

- **채팅 요청 JSON**: `{ "message": string }`으로 통일. `detect_stage_transition(message, current_stage)`와 `qa_node.py` 양쪽에 동일한 값을 전달.
- **문서 구분 State**: `registry_text`, `contract_text`, `registry_uploaded`, `contract_uploaded`. `raw_text`는 전체 분석 호환용 결합 텍스트로만 사용.
- **위험 비율 변수**: `max_claim_amount`, `market_price`, `senior_claim_amount`. `calculate_risk_ratio()`도 동일한 영문 매개변수명을 사용하고, `market_price <= 0`이면 `None`을 반환.
- **날짜 State**: `contract_date`, `balance_date`, `move_in_date`.
- **State 변경 책임 분리**: `detect_stage_transition()`(B)은 새 stage 문자열만 반환하고, 실제 상태 반영은 `main.py`의 `update_stage()`(A)가 호출해서 처리한다. `get_guide()`는 상태를 변경하지 않는다.
- **세션 URL**: 프론트는 문자열 그대로의 `{id}`가 아니라 실제 `sessionId` 값을 템플릿 리터럴에 넣어 호출한다.

## Git 워크플로우

브랜치: `main`(발표용 안정 브랜치, 함부로 push 금지) / `dev/A` / `dev/B` / `dev/C`

**아침 시작 시**:
```bash
git checkout dev/A          # 본인 브랜치 (B는 dev/B, C는 dev/C)
git fetch origin
git merge origin/main
```

**저녁 종료 시**:
```bash
git add .
git commit -m "Day2: 위험분석 노드 1차 완료"   # 그날 한 일 요약
git push origin dev/A

# 하루 1번, 저녁에 A → B → C 순서로 main에 merge
git checkout main
git merge dev/A
git push origin main
git checkout dev/A
```

- merge 순서는 항상 **A → B → C**. 충돌 나면 **A가 해결 담당**.
- 충돌 발생 시: `git status`로 CONFLICT 파일 확인 → VS Code에서 `<<<<<` 부분 직접 수정 → `git add .` → `git commit -m "충돌 해결"`.
- `.env`는 절대 커밋하지 않는다 (`.gitignore` 포함 여부를 매번 확인).
- requirements.txt에 새 라이브러리가 필요하면, 그 자리에서 쓴 사람이 직접 추가하고 함께 push.

## Claude Code 사용 시 이렇게 행동할 것

- 작업을 시작하기 전, 요청받은 파일이 위 "파일 소유권" 표에서 **현재 대화 상대의 담당 파일이 맞는지** 확인한다. 아니라면 바로 수정하지 말고 확인부터 구한다.
- `agent/state.py`를 수정해야 하는 요청이 A가 아닌 사람에게서 오면, 코드를 짜기 전에 "이건 A 담당 파일이라 먼저 협의가 필요합니다"라고 안내한다.
- `schedule/deadlines.py`(A)가 아직 없는 상태에서 B가 `get_guide()`를 완성해야 하는 상황이면, 이 의존성을 먼저 언급하고 필요시 임시 스텁(stub) 함수로 진행 여부를 확인한다.
- 커밋 메시지는 `Day{N}: {한 일 요약}` 형식을 따른다.
- 코드에 등장하는 변수명이 위 "변수·함수명 통일 기준"과 다르면, 그 이름을 그대로 따르도록 고치고 이유를 짧게 언급한다.
- `.env` 파일 내용을 출력하거나 커밋 대상에 포함시키지 않는다.

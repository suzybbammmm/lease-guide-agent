# CLAUDE.md (v2 — 4-Phase 구조 반영)

이 파일은 Claude Code가 이 저장소에서 작업할 때 항상 참고하는 프로젝트 컨텍스트입니다.
**이전 버전(9단계 State)에서 4단계 Phase + 계약취소 구조로 전면 개편되었습니다.**
파일을 수정하기 전에 반드시 아래 "파일 소유권"과 "변수명 통일 기준"을 먼저 확인하세요.

## 프로젝트 개요

- **서비스명**: 계약할래말래 — 사회초년생을 위한 AI 임대차 계약 가이드 챗봇
- **팀**: 노모어 피자 (전공자 A, 전공자 B, 비전공자 C)
- **변경 배경**: 현직자 멘토링 피드백으로 "9단계 State 기반 계약 동행"에서 **"4단계 Phase를 순서대로 진행 + 언제든 가능한 계약취소"** 구조로 전환. 자동 절차 대행처럼 보이던 부분은 안내형으로 명확히 하고, 법조항 자유 Q&A는 축소, 건물 리포트(외부 공공데이터 연동)와 계약 리포트 추출 기능을 신규 추가.

## ⚠️ 작업 시작 전 필수 확인 (철칙 3가지는 이전과 동일)

1. 내 파일만 건드린다. 남의 파일을 고쳐야 하면 먼저 협의부터 구한다.
2. 하루 끝나면 반드시 push.
3. 기능 동결일 이후엔 새 기능이 아니라 버그 수정만.

## 4단계 Phase 구조 (9단계 State 완전 폐기)

```mermaid
flowchart LR
  P1[Phase 1 - 등기부등본 분석]
  P2[Phase 2 - 계약서 검토·분석]
  P3[Phase 3 - 계약 진행 체크리스트]
  P4[Phase 4 - 계약 리포트 추출]
  P1 --> P2 --> P3 --> P4
  CANCEL[계약취소 - 사이드바, 언제든 가능]
  CANCEL -.문서·진행데이터 전부 삭제.-> P1
```

- Phase는 **순서대로 진행**하되, `계약취소`는 **어느 Phase에서든 호출 가능한 전역 액션**이다.
- 계약취소 호출 시: 업로드된 모든 문서(등기부등본, 계약서)와 진행 데이터를 전부 삭제하고 Phase 1로 되돌린다.
- 예전의 "집찾는중 → ... → 계약종료예정" 9단계 문자열은 코드에서 완전히 제거한다. 남아있으면 버그의 원인이 된다.

## 파일 소유권 (감사 결과 반영)

| 역할 | 파일 | 현재 상태 | 이번에 할 일 |
| --- | --- | --- | --- |
| A | `agent/state.py` | 수정 필요 | `VALID_STAGES`를 4개 Phase 값으로 교체, `ui_step`도 재정의, `reset_state()`·`update_stage()` 검증 로직 수정 |
| A | `schedule/deadlines.py` | 수정 필요 | `stage_mapping`을 새 Phase 이름 기준으로 재작성 (9단계 중 불필요해진 매핑 삭제) |
| A | `main.py`의 `/sessions/messages`, `/sessions/{id}/notifications` | 수정 필요 | `detect_stage_transition()` 호출부와 알림 로직을 새 Phase 기준으로 조정 |
| A | `main.py`의 `/analyze`, `/terms/{term}`, `/cross-check`, `/sessions/{id}/cancel` | **그대로 재사용** | 변경 불필요 |
| A | `agent/graph.py` | 수정 필요 | 선형 파이프라인은 유지, Phase별로 필요한 노드만 선택 실행하는 분기 추가 (Phase1은 `analyze_risk`만, Phase2는 `check_required_fields`+`summarize_contract`+`compare_clauses` 실행) |
| B | `agent/nodes.py`의 `analyze_risk`, `check_required_fields`, `summarize_contract`, `compare_clauses`, `cross_check`, `calculate_risk_ratio`, `summarize_registry_ocr` | **그대로 재사용** | 변경 불필요. Phase1/2가 이 함수들을 그대로 호출 |
| B | `agent/nodes.py`의 `detect_stage_transition()`, `get_guide()` | 수정 필요 | `_STAGE_KEYWORDS` 딕셔너리를 새 Phase 이름으로, `get_guide()` 안내 로직도 4단계 기준으로 재작성 |
| B | `agent/qa_node.py` | **그대로 재사용** | 변경 불필요 |
| B | `rag/loader.py`, `rag/retriever.py` | **그대로 재사용** | 변경 불필요 |
| B | 신규: 건물 리포트 모듈(가칭 `building/report.py`) | 신규 개발 | 건축HUB 건축물대장 API + 국토부 실거래가 API 연동, Phase1의 종합 위험도 판정에 결합 |
| C | `ocr/extractor.py` | **그대로 재사용** | 변경 불필요 (A 소유이지만 C도 참고) |
| C | `static/script.js`의 `analyze()`, `renderAnalyzeResult()`, `renderRiskBadge()`, `renderRiskRatio()`, `renderMissingFields()`, `renderClauseRisks()`, `renderRegistrySummary()`, `loadGlossary()`, `highlightGlossaryTermsInText()` | **그대로 재사용** | 변경 불필요 |
| C | `static/script.js`의 `goToStep()`, `updateProgressIndicator()`, `initWizardActions()`, `renderDeadlineCards()` | 수정 필요 | Step 번호를 4단계 기준으로, 버튼 이벤트도 새 단계에 맞게 재배치 |
| C | `static/index.html`의 좌측 진행 단계 배너, 중앙 Step Wizard, 우측 일정 배너 | **삭제 후 재설계** | 9단계/8단계/"계약 전·중·후" 3단 구조를 전부 걷어내고, 4-Phase 상단 탭 + 계약취소 사이드바 버튼 구조로 새로 제작 |
| C | `agent/question_node.py` | 비어있음, 보류 | 새 기획에서 질문 생성 기능이 필요한지 먼저 결정. 불필요하면 파일 삭제 |

## 지금 뭐부터 해야 하는지 (작업 우선순위)

감사 결과를 그대로 순서로 바꾸면 이렇게 돼요. **위에서부터 순서대로 진행하세요** — 아래 항목이 위 항목에 의존해요.

1. **(A) `state.py`의 `VALID_STAGES`를 4개 Phase 값으로 확정** — 이 이름이 확정돼야 B/C 작업이 안 어긋남. 확정 즉시 팀 채팅방에 새 Phase 문자열 값 공유.
2. **(A) `schedule/deadlines.py`의 `stage_mapping` 수정** — 1번에서 정한 이름 그대로 사용.
3. **(B) `nodes.py`의 `_STAGE_KEYWORDS`, `get_guide()` 수정** — 1번 이름 기준.
4. **(B) 건물 리포트 신규 모듈 개발** — 기존 `analyze_risk`와 별개로 개발 후, Phase1에서 같이 호출되게 연결.
5. **(C) `index.html`/`script.js` 전면 재설계** — 1~4번이 어느 정도 자리 잡은 뒤 진행해야, 새 API 응답 구조에 맞춰 화면을 짤 수 있음.
6. **(C) `question_node.py` 존치 여부 결정** — 우선순위 가장 낮음, 팀 회의에서 5분 안에 결정하고 넘어갈 것.

## 변수·함수명 통일 기준 (신규/변경분만)

- `VALID_STAGES`(신규 값, 예시): `"등기부등본분석중"`, `"계약서검토중"`, `"체크리스트진행중"`, `"리포트추출중"`, `"계약취소"`. **A가 확정하는 즉시 이 파일의 이 목록도 함께 갱신할 것.**
- `stage` 필드명 자체는 유지, 값만 위 5개로 제한한다.
- `_STAGE_KEYWORDS`, `stage_mapping` 두 딕셔너리는 반드시 **같은 Phase 이름 문자열**을 키로 사용한다 (오타 하나로 안내 문구가 안 뜨는 버그가 생김).
- 신규 건물 리포트 모듈의 반환값은 기존 `analyze_risk`와 같은 위험도 표기(`안전`/`주의`/`위험`)를 그대로 따른다. 새 등급 체계를 임의로 만들지 않는다.

## Git 워크플로우, 철칙, .env 규칙

(이전 CLAUDE.md와 동일하게 유지 — 변경 없음)
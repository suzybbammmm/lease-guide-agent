> 이전 개발 단계의 작업 기록입니다. 현재 기능·실행 방법은 [README](../../README.md)를 기준으로 확인하세요. 아래의 미완료 목록·화면 순서·시세 입력 안내는 현재 구현과 다를 수 있습니다.

# Step Wizard UI 구현 요약

## 개요
등기부등본·계약서 검토 프로세스를 Step-by-Step Wizard 형태로 개선했습니다.

## 수정된 파일 목록

### 1. agent/state.py
- `ui_step` 필드 추가 (UI 진행 단계 관리)
- `VALID_UI_STEPS` 상수 (6단계: STEP_UPLOAD_REGISTRY → STEP_COMPLETE)
- `update_ui_step()` 함수 추가

### 2. static/index.html (완전히 재작성)
**주요 변경사항:**
- Progress Indicator 추가 (1-6단계 시각화)
- 6개 Step으로 재구성:
  - Step 1: 등기부등본 업로드
  - Step 2: OCR 결과 확인 및 수정
  - Step 3: 계약서 업로드
  - Step 4: 계약서 검토
  - Step 5: 교차검증
  - Step 6: 완료
- Accordion 추가 (표제부/갑구/을구)
- 원본 이미지 미리보기 Modal 추가
- 각 Step마다 "다음 단계" 버튼

### 3. static/style.css
**추가된 스타일:**
- **Progress Indicator**: 진행 단계 시각화 (active/completed 상태)
- **Wizard Step Container**: 각 Step 패널 스타일
- **Accordion**: 접고 펼치기 기능
- **위험도 Progress Bar**: 그라데이션 Progress Bar (안전-주의-위험)
- **OCR 입력 개선**:
  - border-radius: 8px
  - focus 효과 (파란색 ring)
  - hover 효과
  - transition 애니메이션
  - shadow 효과
  - placeholder 색상
- **Segment Button 개선**:
  - 선택된 버튼: 파란색
  - "있음" (위험): 빨간색
  - "없음" (안전): 초록색
  - "미확인": 회색
- **이미지 미리보기 Modal**: 원본 이미지 확대 보기
- **Completion Card**: 완료 화면

### 4. static/script.js (수정 필요)
**구현 필요 기능:**
- Step 전환 로직 (goToStep)
- Progress Indicator 업데이트
- Accordion 토글
- 이미지 미리보기 Modal
- 위험도 Progress Bar 애니메이션
- "다음 단계" 버튼 핸들러

### 5. main.py (수정 필요)
**구현 필요 사항:**
- `/analyze` 엔드포인트 응답에 `ui_step` 포함
- `/sessions/messages` 응답에 `ui_step` 포함
- Step 기반 흐름 제어

## 새로운 UI 구조

```
Step 1: 등기부등본 업로드
  ↓ [업로드 및 분석 시작]
Step 2: OCR 결과 확인
  ├─ 위험도 분석 결과 (Progress Bar)
  ├─ 등기부등본 인식 결과 (Accordion)
  │   ├─ ▼ 표제부 (소재지, 면적)
  │   ├─ ▼ 갑구 (소유자 정보)
  │   └─ ▼ 을구 (근저당권, 전세권)
  └─ [다음 단계: 계약서 검토]
Step 3: 계약서 업로드
  ↓ [계약서 업로드 및 분석]
Step 4: 계약서 검토
  ├─ 계약서 요약
  ├─ 필수 기재사항 확인
  ├─ 특약사항 검토 (Accordion)
  └─ 계약서 OCR 결과
  └─ [다음 단계: 교차검증]
Step 5: 교차검증
  └─ 소유자·임대인 비교
  └─ [검토 완료]
Step 6: 완료 ✓
```

## UI 개선 사항 상세

### 1. Progress Indicator
- 현재 진행 중인 단계를 시각적으로 표시
- 완료된 단계는 초록색 체크
- 진행 중인 단계는 파란색 + ring 효과
- 아직 진행하지 않은 단계는 회색 (opacity: 0.4)

### 2. Accordion (접고 펼치기)
- 표제부/갑구/을구를 섹션별로 구분
- 클릭하면 펼쳐지고 다시 클릭하면 접힘
- 초기 상태: 표제부만 펼쳐짐

### 3. 위험도 Progress Bar
```
[■■■■■■■■□□] 68%  [위험]
 초록    노랑   빨강
```
- 0-30%: 안전 (초록)
- 31-60%: 주의 (노랑)
- 61-80%: 위험 (빨강)
- 81-100%: 심각 (진한 빨강)

### 4. OCR 신뢰도 표시
기존: "신뢰도 82%"
개선:
```
[████████░░] 82%
```
Progress Bar 형태로 시각화

### 5. 있음/없음/미확인 버튼
기존: 기본 버튼
개선: Segment Button (Bootstrap 스타일)
- 선택 안 됨: 흰색 배경
- 선택됨 (일반): 파란색
- 있음 (위험): 빨간색
- 없음 (안전): 초록색
- 미확인: 회색

### 6. 원본 이미지 대조
기존: 반복되는 "원본 이미지 대조 보기" 링크
개선: 클릭 시 Modal로 확대 보기
- 이미지 확대
- X 버튼으로 닫기
- 배경 클릭으로 닫기

## 실행 방법

### 1. 서버 실행
```bash
cd /Users/jesuji/Documents/lease-guide-agent
uvicorn main:app --reload
```

### 2. 브라우저 접속
```
http://localhost:8000
```

### 3. 테스트 흐름
1. 등기부등본 PDF 업로드 + 시세 입력 → "업로드 및 분석 시작"
2. OCR 결과 확인 → Accordion 펼쳐서 확인 → "다음 단계"
3. 계약서 PDF 업로드 → "계약서 업로드 및 분석"
4. 계약서 검토 결과 확인 → "다음 단계"
5. 교차검증 확인 → "검토 완료"
6. 완료 화면 표시

## 남은 작업

### 필수
1. **script.js 완성**
   - goToStep() 함수
   - updateProgressIndicator() 함수
   - initAccordions() 함수
   - initImagePreviewModal() 함수
   - updateRiskProgress() 함수
   - Wizard 버튼 이벤트 핸들러

2. **main.py 수정**
   - `/analyze` 응답에 `ui_step: "STEP_REGISTRY_REVIEW"` 추가
   - `/sessions/messages` 응답에 `ui_step` 추가

### 선택 (시간 여유 시)
1. OCR 신뢰도 Progress Bar 렌더링
2. 특약사항 Accordion 동적 생성
3. 계약서 업로드 로직 구현
4. 애니메이션 효과 개선

## 추가 개선하면 좋은 사항

1. **Step 자동 저장**: 새로고침 시에도 현재 Step 유지 (localStorage 활용)
2. **진행 상황 백분율**: Progress Indicator 위에 "50% 완료" 표시
3. **Step 건너뛰기 방지**: 이전 Step 미완료 시 다음 Step 진입 차단
4. **뒤로 가기**: "이전" 버튼으로 Step 돌아가기
5. **키보드 내비게이션**: Tab, Enter 키로 Step 이동
6. **모바일 최적화**: Progress Indicator 가로 스크롤
7. **오류 처리 개선**: 업로드 실패 시 명확한 에러 메시지
8. **로딩 애니메이션**: Step 전환 시 부드러운 전환 효과
9. **도움말 툴팁**: 각 입력 항목에 설명 추가
10. **다크 모드**: 야간 모드 지원

## 디자인 기준

- **Primary Color**: #2563EB (파란색)
- **Success Color**: #16A34A (초록색)
- **Warning Color**: #B45309 (주황색)
- **Danger Color**: #DC2626 (빨간색)
- **Border Radius**: 8-12px (Card UI)
- **Font**: Pretendard, Apple SD Gothic Neo
- **애니메이션**: 0.2-0.3s ease

## 기술 스택

- **Backend**: FastAPI + LangGraph
- **Frontend**: Pure HTML/CSS/JavaScript (No Framework)
- **OCR**: CLOVA OCR API
- **State Management**: Python TypedDict + MemorySaver
- **UI Pattern**: Step Wizard + Accordion + Modal + Progress Bar

## 호환성

- **브라우저**: Chrome, Safari, Firefox (최신 버전)
- **모바일**: iOS Safari, Chrome (반응형 디자인)
- **화면 크기**: 360px ~ 1920px

## 주의사항

1. **기능 동결**: Day 3 저녁부터 새 기능 추가 금지
2. **파일 소유권**:
   - A: main.py, agent/state.py
   - B: agent/nodes.py, rag/*
   - C: static/*
3. **기존 기능 유지**: 모든 OCR, 분석, 교차검증 기능은 그대로 유지
4. **브라우저 콘솔 확인**: JavaScript 에러 여부 체크

## 문의사항

Step Wizard UI 관련 질문이나 버그 발견 시:
1. 브라우저 개발자 도구 콘솔 확인
2. 해당 Step의 HTML/CSS/JS 코드 검토
3. State 값 확인 (ui_step)

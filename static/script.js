// [SCRIPT] C담당. 각 엔드포인트는 main.py(A)가 담당. 다른 파일 건드리지 않음.
//
// 참고: 원래 명세서는 탭(tab-chat 등) 구조를 가정했지만, 실제 index.html은
// 탭이 아니라 "좌측 단계배너 + 중앙 챗봇 + 우측 일정배너" 구조라서
// 이 파일은 실제 index.html의 id/class에 맞춰 작성했습니다. (사용자 확인 완료)
//
// 채팅 요청 JSON은 CLAUDE.md 통일 기준에 따라 { message } 로 보냅니다.
// (명세서의 { question }이 아님 — A의 main.py TODO 모델도 message 필드로 정의돼 있음)

(function () {
  "use strict";

  // ============================================
  // 공통 상수 / 상태
  // ============================================

  // 세션 ID: 아직 세션 생성 API가 없어 A의 임시 모델 기본값과 동일하게 고정.
  // 추후 세션 발급 엔드포인트가 생기면 이 값을 그 응답의 sessionId로 교체해야 함.
  const SESSION_ID = "default";

  // 용어 설명 캐시 (같은 단어를 여러 번 요청하지 않도록)
  const glossaryCache = {};

  // ============================================
  // 공통 유틸
  // ============================================

  function $(selector) {
    return document.querySelector(selector);
  }

  // 로딩 오버레이 표시/숨김 (#loading-overlay는 index.html에 이미 있음)
  function setLoading(visible, message) {
    const overlay = $("#loading-overlay");
    if (!overlay) return;
    if (message) {
      const msgEl = $("#loading-message");
      if (msgEl) msgEl.textContent = message;
    }
    overlay.classList.toggle("hidden", !visible);
  }

  // 채팅창에 말풍선 하나를 추가합니다. role은 'assistant' | 'user'
  function appendChatBubble(role, html) {
    const history = $("#chat-history");
    if (!history) return null;

    const wrap = document.createElement("div");
    wrap.className = "chat-message " + role;

    const avatar = document.createElement("div");
    avatar.className = "chat-avatar";
    avatar.textContent = role === "assistant" ? "AI" : "나";

    const bubble = document.createElement("div");
    bubble.className = "chat-bubble";
    bubble.innerHTML = html;

    wrap.appendChild(avatar);
    wrap.appendChild(bubble);
    history.appendChild(wrap);
    history.scrollTop = history.scrollHeight;

    return bubble;
  }

  // ============================================
  // [업로드 탭] 등기부등본 업로드 및 분석 (기존 기능, F-3/F-5)
  // ============================================

  async function analyze() {
    const fileInput = $("#file-input-deed");
    const marketPriceInput = $("#input-market-price");
    const priorAmountInput = $("#input-prior-amount");

    const file = fileInput && fileInput.files[0];
    const marketPrice = marketPriceInput ? marketPriceInput.value : "";

    // 필수 입력값 검증: PDF, 사용자 시세(필수)
    if (!file) {
      alert("등기부등본 PDF 파일을 선택해 주세요.");
      return;
    }
    if (!marketPrice) {
      alert("사용자 시세(필수 입력)를 입력해 주세요.");
      return;
    }

    const formData = new FormData();
    formData.append("file", file);
    formData.append("market_price", marketPrice);
    // 선순위 금액은 선택 입력 (미입력 시 0으로 계산 - main.py 기본값과 동일)
    formData.append("senior_claim_amount", priorAmountInput && priorAmountInput.value ? priorAmountInput.value : "0");

    setLoading(true, "문서 분석 중입니다.");

    try {
      const res = await fetch("/analyze", { method: "POST", body: formData });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "분석 요청이 실패했습니다.");
      }
      const data = await res.json();
      renderAnalyzeResult(data);
    } catch (e) {
      appendChatBubble("assistant", "죄송해요, 분석 중 오류가 발생했어요: " + e.message);
    } finally {
      setLoading(false);
    }
  }

  // 분석 결과를 화면 각 패널에 반영합니다.
  function renderAnalyzeResult(data) {
    // 1) 위험도 배지 색상 (#risk-ratio-panel .risk-badge)
    renderRiskBadge(data.risk_level);

    // 2) 위험 항목 목록 (risk_items)
    renderRiskItems(data.risk_items);

    // 3) 계약서 요약 (contract_summary) - 채팅창에 AI 응답 형태로 표시
    if (data.contract_summary) {
      appendChatBubble("assistant", escapeHtml(data.contract_summary));
    }

    // 4) 필수 기재사항 누락 안내 (missing_fields)
    renderMissingFields(data.missing_fields);

    // 5) 저신뢰 OCR 필드 -> 수정 가능한 입력칸 (low_confidence_fields)
    renderLowConfidenceFields(data.low_confidence_fields);

    // 6) 특약 위험 하이라이트 (F-5) - 백엔드 그래프가 아직 완성 전이라 없을 수 있음
    renderClauseRisks(data.clause_risks);

    // 관련 패널들을 보이게 전환
    ["#required-fields-panel", "#special-terms-panel", "#risk-ratio-panel"].forEach((sel) => {
      const el = $(sel);
      if (el) el.classList.remove("hidden");
    });
  }

  // risk_level("높음"/"중간"/"낮음" 또는 "high"/"medium"/"low" 모두 대응)에 따라
  // #risk-ratio-panel 안의 .risk-badge 색상을 바꿉니다.
  function renderRiskBadge(riskLevel) {
    const badge = $(".risk-ratio-panel .risk-badge") || $("#risk-ratio-panel .risk-badge");
    if (!badge || !riskLevel) return;

    const normalized = String(riskLevel).trim();
    const isHigh = ["높음", "high", "고위험"].includes(normalized);
    const isMid = ["중간", "medium", "보통"].includes(normalized);
    const isLow = ["낮음", "low", "저위험"].includes(normalized);

    badge.textContent = riskLevel;

    if (isHigh) {
      badge.style.background = "#FEF2F2";
      badge.style.color = "#DC2626"; // 높음 = 빨강
    } else if (isMid) {
      badge.style.background = "#FFFBEB";
      badge.style.color = "#B45309"; // 중간 = 노랑
    } else if (isLow) {
      badge.style.background = "#F0FDF4";
      badge.style.color = "#16A34A"; // 낮음 = 초록
    } else {
      // "분석중" 등 그 외 상태값은 기본 톤 유지
      badge.style.background = "";
      badge.style.color = "";
    }
  }

  // risk_items 배열을 위험 비율 패널 아래 목록으로 표시
  function renderRiskItems(riskItems) {
    const panel = $("#risk-ratio-panel");
    if (!panel || !Array.isArray(riskItems)) return;

    let list = $("#risk-items-list");
    if (!list) {
      list = document.createElement("ul");
      list.id = "risk-items-list";
      list.className = "checklist";
      panel.appendChild(list);
    }
    list.innerHTML = "";

    riskItems.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = typeof item === "string" ? item : JSON.stringify(item);
      list.appendChild(li);
    });
  }

  // missing_fields -> "동/호수가 안 써있어요" 형태로 #required-fields-panel에 표시
  function renderMissingFields(missingFields) {
    const panel = $("#required-fields-panel");
    if (!panel) return;
    const checklist = panel.querySelector(".checklist");
    if (!checklist || !Array.isArray(missingFields)) return;

    checklist.innerHTML = "";

    if (missingFields.length === 0) {
      const li = document.createElement("li");
      li.className = "check-ok";
      li.textContent = "✔ 필수 기재사항이 모두 확인됐어요";
      checklist.appendChild(li);
      return;
    }

    missingFields.forEach((field) => {
      const li = document.createElement("li");
      li.className = "field-missing";
      li.textContent = "⚠ " + field + "가 안 써있어요";
      checklist.appendChild(li);
    });
  }

  // low_confidence_fields -> 수정 가능한 입력칸으로 렌더링
  // (index.html에는 전용 컨테이너가 없어서 업로드 패널 아래 동적으로 생성)
  function renderLowConfidenceFields(fields) {
    if (!Array.isArray(fields) || fields.length === 0) return;

    let container = $("#low-confidence-fields");
    if (!container) {
      container = document.createElement("section");
      container.id = "low-confidence-fields";
      container.className = "panel-card";

      const title = document.createElement("h3");
      title.className = "panel-title";
      title.textContent = "인식이 불확실한 항목 (직접 확인해 주세요)";
      container.appendChild(title);

      const uploadPanel = $("#doc-upload-panel");
      if (uploadPanel && uploadPanel.parentNode) {
        uploadPanel.parentNode.insertBefore(container, uploadPanel.nextSibling);
      } else {
        document.body.appendChild(container);
      }
    }

    // 매 분석마다 새로 그림
    const title = container.querySelector(".panel-title");
    container.innerHTML = "";
    if (title) container.appendChild(title);

    fields.forEach((field, index) => {
      const wrap = document.createElement("div");
      wrap.className = "upload-field";

      const label = document.createElement("label");
      label.textContent = field.field + " (신뢰도 " + Math.round((field.confidence || 0) * 100) + "%)";

      const input = document.createElement("input");
      input.type = "text";
      input.value = field.value || "";
      input.dataset.index = String(index);

      wrap.appendChild(label);
      wrap.appendChild(input);
      container.appendChild(wrap);
    });
  }

  // clause_risks -> 특약 위험 카드 (F-5). 밑줄 + 이유 + 수정 제안 문구
  function renderClauseRisks(clauseRisks) {
    if (!Array.isArray(clauseRisks) || clauseRisks.length === 0) return;

    const panel = $("#special-terms-panel");
    if (!panel) return;

    let container = $("#clause-cards");
    if (!container) {
      container = document.createElement("div");
      container.id = "clause-cards";
      panel.appendChild(container);
    }
    container.innerHTML = "";

    clauseRisks.forEach((risk) => {
      // 문자열만 오는 경우 / { clause, reason, suggestion } 객체로 오는 경우 모두 대응
      const clauseText = typeof risk === "string" ? risk : risk.clause || "";
      const reason = typeof risk === "string" ? "" : risk.reason || "";
      const suggestion = typeof risk === "string" ? "" : risk.suggestion || "";

      const card = document.createElement("div");
      card.className = "term-risk";

      const clauseEl = document.createElement("p");
      clauseEl.innerHTML = "<u>" + escapeHtml(clauseText) + "</u>";
      card.appendChild(clauseEl);

      if (reason) {
        const reasonEl = document.createElement("p");
        reasonEl.textContent = "이유: " + reason;
        card.appendChild(reasonEl);
      }
      if (suggestion) {
        const suggestionEl = document.createElement("p");
        suggestionEl.textContent = "이렇게 수정 요청해보세요: " + suggestion;
        card.appendChild(suggestionEl);
      }

      container.appendChild(card);
    });
  }

  // ============================================
  // [교차검증] F-6 신규
  // ============================================

  // index.html의 #cross-check-panel에는 트리거 버튼이 없어서
  // "다시 확인" 버튼을 패널 안에 동적으로 하나 추가합니다.
  function ensureCrossCheckButton() {
    const panel = $("#cross-check-panel");
    if (!panel || $("#cross-check-btn")) return;

    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "cross-check-btn";
    btn.className = "secondary-btn";
    btn.textContent = "소유자·임대인 다시 확인";
    btn.addEventListener("click", runCrossCheck);
    panel.appendChild(btn);
  }

  async function runCrossCheck() {
    const panel = $("#cross-check-panel");
    if (!panel) return;

    try {
      const res = await fetch("/cross-check", { method: "POST" });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "교차검증 요청이 실패했습니다.");
      }
      const data = await res.json();
      renderCrossCheckResult(data);
    } catch (e) {
      renderCrossCheckResult({ status: "error", result: e.message });
    }
  }

  function renderCrossCheckResult(data) {
    const panel = $("#cross-check-panel");
    if (!panel) return;

    let resultEl = panel.querySelector(".cross-check-result");
    if (!resultEl) {
      resultEl = document.createElement("div");
      resultEl.className = "cross-check-result";
      panel.appendChild(resultEl);
    }
    resultEl.id = "cross-check-result";

    const isMismatch = data.status === "mismatch" || data.match === false;
    resultEl.classList.toggle("mismatch", isMismatch);
    resultEl.classList.toggle("match", !isMismatch);

    resultEl.innerHTML =
      '<p class="cross-check-label">소유자 확인</p><p class="' +
      (isMismatch ? "check-warn" : "check-ok") +
      '">' +
      (isMismatch ? "⚠ " : "✔ ") +
      escapeHtml(data.result || (isMismatch ? "소유자와 임대인이 일치하지 않습니다." : "동일")) +
      "</p>";
  }

  // ============================================
  // [계약취소] F-9 신규
  // ============================================

  function initCancelFlow() {
    const openBtn = $("#contract-cancel-btn");
    const modal = $("#cancel-confirm-modal");
    const closeBtn = $("#cancel-close-btn");
    const agreeCheckbox = $("#cancel-agree-checkbox");
    const confirmBtn = $("#cancel-confirm-btn");

    if (!openBtn || !modal || !closeBtn || !agreeCheckbox || !confirmBtn) return;

    openBtn.addEventListener("click", () => {
      modal.classList.remove("hidden");
    });

    closeBtn.addEventListener("click", () => {
      modal.classList.add("hidden");
      agreeCheckbox.checked = false;
      confirmBtn.disabled = true;
    });

    // 유의사항 확인 체크 전에는 확인 버튼 비활성화
    agreeCheckbox.addEventListener("change", () => {
      confirmBtn.disabled = !agreeCheckbox.checked;
    });

    confirmBtn.addEventListener("click", cancelContract);
  }

  async function cancelContract() {
    // 명세서 기준 재확인 문구 (모달 자체 안내와 별개로 최종 확인 1회 더 요청)
    const ok = confirm("취소하시면 지금까지의 진행 내용이 모두 초기화돼요, 계속하시겠어요?");
    if (!ok) return;

    try {
      const res = await fetch("/sessions/" + SESSION_ID + "/cancel", { method: "POST" });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "계약 취소 요청이 실패했습니다.");
      }
      // 화면 전체를 초기 상태로 리셋 (부분 상태값이 남지 않도록 새로고침)
      location.reload();
    } catch (e) {
      alert("계약 취소 처리 중 오류가 발생했어요: " + e.message);
    }
  }

  // ============================================
  // [채팅] F-1, F-7, F-2(용어사전), F-8(중개수수료 링크)
  // ============================================

  function initChat() {
    const sendBtn = $("#chat-send-btn");
    const input = $("#chat-input");
    if (!sendBtn || !input) return;

    sendBtn.addEventListener("click", sendChatMessage);
    input.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendChatMessage();
      }
    });
  }

  async function sendChatMessage() {
    const input = $("#chat-input");
    if (!input) return;

    const text = input.value.trim();
    if (!text) return;

    appendChatBubble("user", escapeHtml(text));
    input.value = "";

    // F-8: 중개수수료 질문은 백엔드 호출 없이 프론트에서 바로 안내
    // (정확한 딥링크 경로는 확인이 필요해 마이홈포털 최상위 도메인만 안내합니다)
    if (text.includes("중개수수료")) {
      appendChatBubble(
        "assistant",
        '정확한 중개수수료 상한은 마이홈포털 중개수수료 계산기에서 확인해보세요. ' +
          '<a href="https://www.myhome.go.kr" target="_blank" rel="noopener noreferrer">마이홈포털 바로가기</a>'
      );
      return;
    }

    try {
      const res = await fetch("/sessions/messages", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        // CLAUDE.md 통일 기준: 채팅 요청 JSON은 { message } 사용
        body: JSON.stringify({ message: text, session_id: SESSION_ID }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "메시지 전송이 실패했습니다.");
      }
      const data = await res.json();
      handleChatResponse(text, data);
    } catch (e) {
      appendChatBubble("assistant", "죄송해요, 답변을 가져오지 못했어요: " + e.message);
    }
  }

  function handleChatResponse(question, data) {
    const reply = data.reply || data.answer || "";
    const bubble = appendChatBubble("assistant", escapeHtml(reply));

    // F-2: 응답에 실린 용어사전 등재 단어마다 토글 버튼 삽입
    if (bubble && Array.isArray(data.glossary_terms)) {
      data.glossary_terms.forEach((term) => attachGlossaryToggle(bubble, term));
    }

    // 상태전환 확인 메시지인지 판단해서 일정탭을 새로고침
    // (백엔드가 명시적 플래그(stage_changed)를 주면 그것을 우선 사용,
    //  없으면 "~로 변경했어요" 문구로 임시 판단)
    const stageChanged = data.stage_changed === true || /로 변경했어요/.test(reply);
    if (stageChanged) {
      refreshDeadlines();
    }
  }

  // 답변 말풍선 아래에 "[단어가 뭐예요?]" 토글 버튼과 접이식 설명 영역을 붙입니다.
  function attachGlossaryToggle(bubble, term) {
    const toggleBtn = document.createElement("button");
    toggleBtn.type = "button";
    toggleBtn.className = "glossary-toggle-btn secondary-btn";
    toggleBtn.textContent = "[" + term + "가 뭐예요?]";
    toggleBtn.style.marginTop = "8px";
    toggleBtn.style.marginRight = "6px";

    const defBox = document.createElement("div");
    defBox.className = "glossary-definition hidden";
    defBox.style.marginTop = "6px";
    defBox.style.fontSize = "13px";
    defBox.style.color = "var(--color-text-muted)";

    toggleBtn.addEventListener("click", async () => {
      const isHidden = defBox.classList.contains("hidden");

      if (isHidden && !glossaryCache[term]) {
        toggleBtn.disabled = true;
        try {
          const res = await fetch("/terms/" + encodeURIComponent(term));
          if (!res.ok) throw new Error("용어 설명을 불러오지 못했습니다.");
          const data = await res.json();
          glossaryCache[term] = data.definition || data.description || "설명을 찾을 수 없어요.";
        } catch (e) {
          glossaryCache[term] = "용어 설명을 불러오지 못했어요: " + e.message;
        } finally {
          toggleBtn.disabled = false;
        }
      }

      defBox.textContent = glossaryCache[term] || "";
      defBox.classList.toggle("hidden", !isHidden);
    });

    bubble.appendChild(toggleBtn);
    bubble.appendChild(defBox);
  }

  // ============================================
  // [일정 탭] F-10 표시 신규
  // ============================================

  // #right-schedule-banner 안에 D-day 카드 컨테이너를 만들고,
  // 8단계 STEP 목록(#schedule-list)보다 위에 붙입니다.
  function ensureDeadlineCardsContainer() {
    let container = $("#deadline-cards");
    if (container) return container;

    const banner = $("#right-schedule-banner");
    const scheduleList = $("#schedule-list");
    if (!banner) return null;

    container = document.createElement("div");
    container.id = "deadline-cards";
    container.style.display = "flex";
    container.style.flexDirection = "column";
    container.style.gap = "8px";
    container.style.marginBottom = "14px";

    if (scheduleList) {
      banner.insertBefore(container, scheduleList);
    } else {
      banner.appendChild(container);
    }
    return container;
  }

  async function refreshDeadlines() {
    const container = ensureDeadlineCardsContainer();
    if (!container) return;

    try {
      const res = await fetch("/sessions/" + SESSION_ID + "/notifications");
      if (!res.ok) throw new Error("일정 정보를 불러오지 못했습니다.");
      const data = await res.json();

      renderDeadlineCards(container, data.deadlines);

      // get_step_banner() 형태의 배열([{step,label,status}])이 함께 오면
      // index.html에 이미 구현된 renderScheduleBanner()를 그대로 재사용
      if (Array.isArray(data.banner) && typeof window.renderScheduleBanner === "function") {
        window.renderScheduleBanner(data.banner);
      }
    } catch (e) {
      container.innerHTML = '<p class="field-hint">일정 정보를 불러오지 못했어요.</p>';
    }
  }

  // deadlines: { "전입신고": "2026-07-21", ... } 형태의 dict를 가정하고
  // "D-7 전입신고 마감" 형태의 카드로 표시합니다.
  function renderDeadlineCards(container, deadlines) {
    container.innerHTML = "";
    if (!deadlines || typeof deadlines !== "object") return;

    const today = new Date();
    today.setHours(0, 0, 0, 0);

    Object.keys(deadlines).forEach((label) => {
      const dateValue = deadlines[label];
      const target = new Date(dateValue);
      const dDay = Math.round((target - today) / (1000 * 60 * 60 * 24));
      const dDayText = dDay === 0 ? "D-DAY" : dDay > 0 ? "D-" + dDay : "D+" + Math.abs(dDay);

      const card = document.createElement("div");
      card.className = "cross-check-result"; // 기존 카드 스타일 재사용
      card.textContent = dDayText + " " + label + " 마감";
      container.appendChild(card);
    });
  }

  // ============================================
  // HTML 이스케이프 (사용자 입력/서버 응답을 innerHTML로 넣기 전 처리)
  // ============================================

  function escapeHtml(str) {
    const div = document.createElement("div");
    div.textContent = String(str);
    return div.innerHTML;
  }

  // ============================================
  // 초기화
  // ============================================

  document.addEventListener("DOMContentLoaded", () => {
    const uploadBtn = $("#doc-upload-submit-btn");
    if (uploadBtn) uploadBtn.addEventListener("click", analyze);

    ensureCrossCheckButton();
    initCancelFlow();
    initChat();

    // 페이지 진입 시 일정 카드 최초 1회 로드 (엔드포인트 미구현 시 조용히 무시)
    refreshDeadlines();
  });
})();

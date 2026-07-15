// [SCRIPT] C담당. Step Wizard UI 개선
// Step-by-Step 진행 방식으로 변경

(function () {
  "use strict";

  // ============================================
  // 공통 상수 / 상태
  // ============================================

  const SESSION_ID = "default";
  const glossaryCache = {};

  // 현재 Wizard Step (1-6)
  let currentWizardStep = 1;

  // ============================================
  // F-2: 용어사전 관련 함수들 (전역 스코프)
  // ============================================

  // 용어사전 로드 및 캐싱
  async function loadGlossary() {
    try {
      const response = await fetch('/data/docs/glossary/real_estate_glossary.md');
      if (!response.ok) {
        console.warn('[용어사전] 파일 로드 실패:', response.status);
        return;
      }

      const text = await response.text();
      parseGlossary(text);
      console.log('[용어사전] 로드 완료. 총', Object.keys(glossaryCache).length, '개 용어');
    } catch (error) {
      console.error('[용어사전] 로드 중 오류:', error);
    }
  }

  // Markdown 파싱: "## 용어명" 단위로 분리하여 캐시에 저장
  function parseGlossary(markdown) {
    const sections = markdown.split(/^## /m).filter(s => s.trim());

    sections.forEach(section => {
      const lines = section.split('\n').filter(l => l.trim());
      if (lines.length === 0) return;

      const term = lines[0].trim();
      const contentLines = lines.slice(1).filter(l => !l.startsWith('---'));

      let definition = '';
      let example = '';
      let firstParagraph = true;

      for (let i = 0; i < contentLines.length; i++) {
        const line = contentLines[i].trim();
        if (!line) continue;

        if (firstParagraph) {
          definition += (definition ? ' ' : '') + line;
          if (i + 1 < contentLines.length && !contentLines[i + 1].trim()) {
            firstParagraph = false;
          }
        } else {
          example += (example ? ' ' : '') + line;
        }
      }

      glossaryCache[term] = {
        term: term,
        definition: definition || '정의를 찾을 수 없습니다.',
        example: example || ''
      };
    });
  }

  // 정규식 이스케이프 헬퍼
  function escapeRegex(str) {
    return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  }

  // 텍스트에서 용어를 찾아 토글 버튼을 삽입
  function highlightGlossaryTermsInText(text) {
    if (Object.keys(glossaryCache).length === 0) {
      return text;
    }

    const terms = Object.keys(glossaryCache).sort((a, b) => b.length - a.length);
    let result = text;
    const replacements = [];

    terms.forEach(term => {
      const regex = new RegExp(`(^|[\\s.,!?;:()\\[\\]{}'"「」『』《》〈〉])${escapeRegex(term)}(?=[\\s.,!?;:()\\[\\]{}'"「」『』《》〈〉]|$)`, 'g');
      let match;

      while ((match = regex.exec(text)) !== null) {
        const startIdx = match.index + match[1].length;
        const endIdx = startIdx + term.length;

        const overlap = replacements.some(r =>
          (startIdx >= r.startIdx && startIdx < r.endIdx) ||
          (endIdx > r.startIdx && endIdx <= r.endIdx)
        );

        if (!overlap) {
          const uniqueId = 'glossary-' + Math.random().toString(36).substr(2, 9);
          const escapedTermForAttr = term.replace(/'/g, '&#39;').replace(/"/g, '&quot;');
          const replacement = `<span class="glossary-term-inline" data-term="${escapedTermForAttr}" data-id="${uniqueId}">${term}<button class="glossary-toggle-btn" data-id="${uniqueId}" onclick="window.toggleGlossary('${uniqueId}', '${escapedTermForAttr}')">?</button></span>`;

          replacements.push({
            startIdx: startIdx,
            endIdx: endIdx,
            replacement: replacement,
            term: term
          });
        }
      }
    });

    replacements.sort((a, b) => b.startIdx - a.startIdx);
    replacements.forEach(r => {
      result = result.substring(0, r.startIdx) + r.replacement + result.substring(r.endIdx);
    });

    return result;
  }

  // 토글 버튼 클릭 핸들러 (전역 함수로 노출)
  window.toggleGlossary = function(id, term) {
    const termEl = document.querySelector(`[data-id="${id}"]`);
    if (!termEl) return;

    const existingBox = document.getElementById('glossary-box-' + id);
    if (existingBox) {
      existingBox.remove();
      return;
    }

    const decodedTerm = term.replace(/&#39;/g, "'").replace(/&quot;/g, '"');
    const glossaryData = glossaryCache[decodedTerm];
    if (!glossaryData) {
      console.warn('[용어사전] 용어를 찾을 수 없습니다:', decodedTerm);
      return;
    }

    const box = document.createElement('div');
    box.id = 'glossary-box-' + id;
    box.className = 'glossary-explanation-box';

    const header = document.createElement('div');
    header.className = 'glossary-box-header';

    const title = document.createElement('strong');
    title.textContent = glossaryData.term;

    const closeBtn = document.createElement('button');
    closeBtn.className = 'glossary-box-close';
    closeBtn.textContent = '×';
    closeBtn.onclick = function() { box.remove(); };

    header.appendChild(title);
    header.appendChild(closeBtn);

    const body = document.createElement('div');
    body.className = 'glossary-box-body';

    const defPara = document.createElement('p');
    defPara.innerHTML = '<strong>쉬운 설명:</strong> ' + escapeHtml(glossaryData.definition);
    body.appendChild(defPara);

    if (glossaryData.example) {
      const exPara = document.createElement('p');
      exPara.innerHTML = '<strong>예시:</strong> ' + escapeHtml(glossaryData.example);
      body.appendChild(exPara);
    }

    box.appendChild(header);
    box.appendChild(body);

    termEl.parentNode.insertBefore(box, termEl.nextSibling);
  };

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

    // F-2: assistant 응답일 때 용어사전 하이라이팅 적용
    if (role === "assistant") {
      bubble.innerHTML = highlightGlossaryTermsInText(html);
    } else {
      bubble.innerHTML = html;
    }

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
    formData.append("registry_file", file);  // main.py가 기대하는 필드명으로 수정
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

      // 백엔드 응답 전체 로깅 (디버깅용)
      console.log('=== /analyze 응답 데이터 ===');
      console.log(JSON.stringify(data, null, 2));
      console.log('===========================');

      renderAnalyzeResult(data);

      // Step 2로 자동 이동
      goToStep(2);
    } catch (e) {
      appendChatBubble("assistant", "죄송해요, 분석 중 오류가 발생했어요: " + e.message);
    } finally {
      setLoading(false);
    }
  }

  // 분석 결과를 화면 각 패널에 반영합니다.
  function renderAnalyzeResult(data) {
    console.log("=== renderAnalyzeResult 호출됨 ===");
    console.log("전체 데이터:", data);
    console.log("risk_level:", data.risk_level);
    console.log("risk_ratio:", data.risk_ratio);

    // 1) 위험도 배지 색상 및 비율 표시
    renderRiskBadge(data.risk_level);
    renderRiskRatio(data.risk_ratio);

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

    // 7) 등기부등본 요약 렌더링 (LLM으로 정리된 내용)
    if (data.registry_summary) {
      renderRegistrySummary(data.registry_summary);
    } else if (data.registry_ocr_data) {
      // 요약이 없으면 원문 표시 (폴백)
      renderRegistryOcrData(data.registry_ocr_data);
    }

    // 8) 계약서 OCR 원시 데이터 렌더링
    if (data.contract_ocr_data) {
      renderContractOcrData(data.contract_ocr_data);
    }

    // 9) 건물 리포트 카드 + 원형 종합 위험도 게이지 (Phase 1 우측)
    // data.risk_ratio는 agent/nodes.py의 calculate_risk_ratio() 값을 그대로 사용(실データ).
    // data.building_report는 building/report.py의 calculate_overall_risk() 등이 완성되면
    // 백엔드가 채워줄 자리이며, 아직 없으므로 DUMMY_BUILDING_REPORT로 대체한다.
    renderBuildingReport(Object.assign(
      {},
      DUMMY_BUILDING_REPORT,
      data.building_report,
      { risk_ratio: data.risk_ratio }
    ));

    // 관련 패널들을 보이게 전환
    ["#required-fields-panel", "#special-terms-panel", "#risk-ratio-panel"].forEach((sel) => {
      const el = $(sel);
      if (el) el.classList.remove("hidden");
    });
  }

  // building/report.py가 아직 없어 임시로 채워두는 더미 값.
  // B가 calculate_overall_risk() 등을 완성해 /analyze 응답에
  // building_report: { overall_risk, insurance_availability, building_info, registry_risk_summary }
  // 형태로 실어 보내면, 위 renderAnalyzeResult()의 Object.assign이 이 더미값을 실제값으로 자동 덮어쓴다.
  // (risk_ratio만 이미 실제 calculate_risk_ratio() 값을 쓰고 있음)
  const DUMMY_BUILDING_REPORT = {
    overall_risk: "주의", // calculate_overall_risk() 반환값: "안전" | "주의" | "위험"
    insurance_availability: "가입 가능",
    building_info: "위반 건축물 아님 · 최근 실거래가 4.8억",
    registry_risk_summary: "근저당 1건 · 채권최고액 2.4억",
  };

  // overall_risk("안전"/"주의"/"위험")와 risk_ratio(근저당비율 숫자)를 받아
  // 원형 위험도 게이지(#phase1-risk-gauge)와 건물 리포트 2x2 카드를 채웁니다.
  function renderBuildingReport(report) {
    report = report || {};
    const overallRisk = String(report.overall_risk || "").trim();

    const gauge = $("#phase1-risk-gauge");
    const gaugeValue = $("#phase1-risk-gauge-value");
    const gaugeNote = $("#phase1-risk-gauge-note");

    if (gauge && gaugeValue) {
      gauge.classList.remove("risk-safe", "risk-caution", "risk-danger");

      // "안전"→--risk-safe, "주의"→--risk-caution, "위험"→--risk-danger
      if (overallRisk === "안전") gauge.classList.add("risk-safe");
      else if (overallRisk === "주의") gauge.classList.add("risk-caution");
      else if (overallRisk === "위험") gauge.classList.add("risk-danger");

      gaugeValue.textContent = overallRisk || "분석 대기";
    }

    if (gaugeNote) {
      const noteByRisk = {
        "안전": "특별한 위험 요소가 발견되지 않았어요.",
        "주의": "일부 위험 요소가 있어 보증보험 가입 등을 함께 확인하는 걸 권장해요.",
        "위험": "위험 요소가 확인되어 계약 전 반드시 확인이 필요해요.",
      };
      gaugeNote.textContent = noteByRisk[overallRisk] || "등기부등본을 업로드하면 AI가 종합 위험도를 판단해드려요.";
    }

    const ratio = Number(report.risk_ratio);
    const priceRatioText = isNaN(ratio) ? "" : "전세가율 " + ratio.toFixed(1) + "%";

    setBuildingReportItem("#report-insurance-value", report.insurance_availability);
    setBuildingReportItem("#report-building-value", report.building_info);
    setBuildingReportItem("#report-registry-risk-value", report.registry_risk_summary);
    setBuildingReportItem("#report-price-ratio-value", priceRatioText);
  }

  function setBuildingReportItem(selector, text) {
    const el = $(selector);
    if (!el) return;
    el.textContent = text || "분석 후 표시됩니다";
  }

  // risk_level("위험"/"주의"/"안전" 또는 "높음"/"중간"/"낮음" 또는 "high"/"medium"/"low" 모두 대응)에 따라
  // #risk-ratio-panel 안의 .risk-badge 색상을 바꿉니다.
  function renderRiskBadge(riskLevel) {
    const badge = $("#risk-badge");
    if (!badge || !riskLevel) return;

    const normalized = String(riskLevel).trim();
    const isHigh = ["위험", "높음", "high", "고위험"].includes(normalized);
    const isMid = ["주의", "중간", "medium", "보통"].includes(normalized);
    const isLow = ["안전", "낮음", "low", "저위험"].includes(normalized);

    badge.textContent = riskLevel;

    if (isHigh) {
      badge.style.background = "#FEF2F2";
      badge.style.color = "#DC2626"; // 위험 = 빨강
    } else if (isMid) {
      badge.style.background = "#FFFBEB";
      badge.style.color = "#B45309"; // 주의 = 노랑/오렌지
    } else if (isLow) {
      badge.style.background = "#F0FDF4";
      badge.style.color = "#16A34A"; // 안전 = 초록
    } else {
      // "분석중" 등 그 외 상태값은 기본 톤 유지
      badge.style.background = "#F3F4F6";
      badge.style.color = "#6B7280";
    }
  }

  // 위험 비율을 화면에 표시하고 막대바 인디케이터를 업데이트합니다.
  function renderRiskRatio(riskRatio) {
    const percentageEl = $("#risk-percentage");
    const indicator = $("#risk-bar-indicator");

    if (!percentageEl) {
      console.warn("risk-percentage 요소를 찾을 수 없습니다.");
      return;
    }

    // 디버깅: riskRatio 값 확인
    console.log("renderRiskRatio 호출됨:", riskRatio, "타입:", typeof riskRatio);

    // riskRatio가 null이거나 undefined이면 "계산 불가" 표시
    if (riskRatio === null || riskRatio === undefined) {
      console.warn("riskRatio가 null 또는 undefined입니다. 시세 정보가 없거나 근저당 금액을 추출하지 못했습니다.");
      percentageEl.textContent = "계산 불가";
      if (indicator) {
        indicator.style.left = "0%";
      }
      return;
    }

    let ratio = Number(riskRatio);
    if (isNaN(ratio)) {
      console.error("riskRatio가 숫자가 아닙니다:", riskRatio);
      percentageEl.textContent = "오류";
      if (indicator) {
        indicator.style.left = "0%";
      }
      return;
    }

    // 소수점 1자리로 포맷
    const displayText = ratio.toFixed(1) + "%";
    console.log("표시할 텍스트:", displayText);

    percentageEl.textContent = displayText;

    // 막대바 인디케이터 위치 업데이트 (0-100% 범위)
    if (indicator) {
      const indicatorPosition = Math.min(Math.max(ratio, 0), 100);
      indicator.style.left = indicatorPosition + "%";
      console.log("인디케이터 위치 설정:", indicatorPosition + "%");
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
    const panel = $("#special-terms-panel");
    if (!panel) return;

    let container = $("#clause-cards");
    if (!container) {
      container = document.createElement("div");
      container.id = "clause-cards";
      panel.appendChild(container);
    }
    container.innerHTML = "";

    // 특약이 없거나 비어있는 경우
    if (!Array.isArray(clauseRisks) || clauseRisks.length === 0) {
      const safeCard = document.createElement("div");
      safeCard.className = "term-safe";
      safeCard.style.background = "#F0FDF4";
      safeCard.style.border = "1px solid #16A34A";
      safeCard.style.borderRadius = "8px";
      safeCard.style.padding = "16px";
      safeCard.style.marginTop = "12px";
      safeCard.innerHTML = `
        <p style="color: #16A34A; font-weight: 600; margin: 0 0 8px 0;">✓ 특약사항 없음</p>
        <p style="color: #15803D; margin: 0; font-size: 14px;">특약 사항이 없고 표준 조건대로 적용되는 안전한 계약입니다.</p>
      `;
      container.appendChild(safeCard);
      return;
    }

    // 특약이 있지만 위험 조항이 없는 경우 체크
    const hasRisk = clauseRisks.some(risk => {
      if (typeof risk === "string") return risk.length > 0;
      return risk.clause && risk.clause.length > 0;
    });

    if (!hasRisk) {
      const safeCard = document.createElement("div");
      safeCard.className = "term-safe";
      safeCard.style.background = "#F0FDF4";
      safeCard.style.border = "1px solid #16A34A";
      safeCard.style.borderRadius = "8px";
      safeCard.style.padding = "16px";
      safeCard.style.marginTop = "12px";
      safeCard.innerHTML = `
        <p style="color: #16A34A; font-weight: 600; margin: 0 0 8px 0;">✓ 위험한 특약 없음</p>
        <p style="color: #15803D; margin: 0; font-size: 14px;">특약 사항을 검토한 결과 세입자에게 불리한 조항이 없는 안전한 계약입니다.</p>
      `;
      container.appendChild(safeCard);
      return;
    }

    // 위험 조항이 있는 경우 기존 로직
    clauseRisks.forEach((risk) => {
      // 문자열만 오는 경우 / { clause, reason, suggestion } 객체로 오는 경우 모두 대응
      const clauseText = typeof risk === "string" ? risk : risk.clause || "";
      const reason = typeof risk === "string" ? "" : risk.reason || "";
      const suggestion = typeof risk === "string" ? "" : risk.suggestion || "";

      if (!clauseText) return; // 빈 조항은 건너뛰기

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
  // OCR 원시 데이터 렌더링
  // ============================================

  // 등기부등본 LLM 요약 렌더링 (간결한 버전)
  function renderRegistrySummary(summary) {
    console.log('등기부등본 요약:', summary);

    // 용어사전 정보를 전역으로 저장 (클릭 이벤트에서 사용)
    const glossaryMap = {};
    if (summary.glossary_terms) {
      summary.glossary_terms.forEach(item => {
        glossaryMap[item.term] = item.definition;
      });
    }

    // 표제부 섹션
    const titleSection = document.getElementById('registry-field-group-title');
    if (titleSection && summary.title_summary) {
      const highlightedTitle = highlightGlossaryTerms(summary.title_summary, glossaryMap);
      titleSection.innerHTML = `
        <div class="ocr-field">
          <div class="ocr-field-head">
            <span class="ocr-field-label">표제부 (건물의 표시)</span>
          </div>
          <div class="summary-content" style="background: #F9FAFB; padding: 16px; border-radius: 8px; font-size: 14px; line-height: 1.8;">
            ${highlightedTitle}
          </div>
        </div>
      `;
    }

    // 갑구 섹션
    const ownerSection = document.getElementById('registry-field-group-owner');
    if (ownerSection && summary.gap_summary) {
      const highlightedGap = highlightGlossaryTerms(summary.gap_summary, glossaryMap);
      ownerSection.innerHTML = `
        <div class="ocr-field">
          <div class="ocr-field-head">
            <span class="ocr-field-label">갑구 (소유권에 관한 사항)</span>
          </div>
          <div class="summary-content" style="background: #F9FAFB; padding: 16px; border-radius: 8px; font-size: 14px; line-height: 1.8;">
            ${highlightedGap}
          </div>
        </div>
      `;
    }

    // 을구 섹션
    const mortgageSection = document.getElementById('registry-field-group-rights');
    if (mortgageSection && summary.eul_summary) {
      const highlightedEul = highlightGlossaryTerms(summary.eul_summary, glossaryMap);
      mortgageSection.innerHTML = `
        <div class="ocr-field">
          <div class="ocr-field-head">
            <span class="ocr-field-label">을구 (소유권 이외의 권리에 관한 사항)</span>
          </div>
          <div class="summary-content" style="background: #F9FAFB; padding: 16px; border-radius: 8px; font-size: 14px; line-height: 1.8;">
            ${highlightedEul}
          </div>
        </div>
      `;
    }

    // 용어 클릭 이벤트 등록
    attachGlossaryClickEvents();
  }

  // 용어사전 용어를 하이라이트하는 함수
  function highlightGlossaryTerms(text, glossaryMap) {
    if (!glossaryMap || Object.keys(glossaryMap).length === 0) {
      return escapeHtml(text);
    }

    // 용어를 길이 내림차순으로 정렬 (긴 용어가 먼저 매칭되도록)
    const terms = Object.keys(glossaryMap).sort((a, b) => b.length - a.length);

    let result = escapeHtml(text);

    terms.forEach(term => {
      const escapedTerm = escapeHtml(term);
      const regex = new RegExp(escapedTerm, 'g');

      result = result.replace(regex, (match) => {
        return `<span class="glossary-term" data-term="${escapeHtml(term)}" data-definition="${escapeHtml(glossaryMap[term])}">${match}</span>`;
      });
    });

    return result;
  }

  // 용어 클릭 이벤트 등록
  function attachGlossaryClickEvents() {
    document.querySelectorAll('.glossary-term').forEach(termEl => {
      termEl.addEventListener('click', function(e) {
        e.stopPropagation();

        const term = this.dataset.term;
        const definition = this.dataset.definition;

        // 기존 토글 박스가 있으면 제거
        const existingTooltip = document.querySelector('.glossary-tooltip');
        if (existingTooltip && existingTooltip.dataset.term === term) {
          existingTooltip.remove();
          return;
        }

        // 모든 토글 박스 제거
        document.querySelectorAll('.glossary-tooltip').forEach(el => el.remove());

        // 새 토글 박스 생성
        const tooltip = document.createElement('div');
        tooltip.className = 'glossary-tooltip';
        tooltip.dataset.term = term;
        tooltip.innerHTML = `
          <div class="glossary-tooltip-header">
            <strong>${escapeHtml(term)}</strong>
            <button class="glossary-tooltip-close" onclick="this.parentElement.parentElement.remove()">×</button>
          </div>
          <div class="glossary-tooltip-body">
            ${escapeHtml(definition)}
          </div>
        `;

        // 용어 바로 아래에 삽입
        this.parentNode.insertBefore(tooltip, this.nextSibling);
      });
    });

    // 문서 클릭 시 모든 토글 닫기
    document.addEventListener('click', function(e) {
      if (!e.target.closest('.glossary-term') && !e.target.closest('.glossary-tooltip')) {
        document.querySelectorAll('.glossary-tooltip').forEach(el => el.remove());
      }
    });
  }

  // 등기부등본 OCR 원문 렌더링 (폴백용)
  function renderRegistryOcrData(ocrData) {
    console.log('등기부등본 OCR 데이터:', ocrData);

    if (!ocrData || !ocrData.full_text) {
      console.warn('OCR 데이터가 없습니다.');
      return;
    }

    // 전체 텍스트를 표제부/갑구/을구로 파싱
    const sections = parseRegistrySections(ocrData.full_text);

    // 표제부 섹션
    const titleSection = document.getElementById('registry-field-group-title');
    if (titleSection) {
      if (sections.title) {
        titleSection.innerHTML = `
          <div class="ocr-field">
            <div class="ocr-field-head">
              <span class="ocr-field-label">표제부 (건물의 표시)</span>
            </div>
            <div style="background: #F9FAFB; padding: 12px; border-radius: 8px; font-size: 13px; line-height: 1.6; white-space: pre-wrap;">
              ${escapeHtml(sections.title)}
            </div>
          </div>
        `;
      } else {
        titleSection.innerHTML = '<p class="field-hint">표제부 정보를 찾을 수 없습니다.</p>';
      }
    }

    // 갑구 섹션 (소유권에 관한 사항)
    const ownerSection = document.getElementById('registry-field-group-owner');
    if (ownerSection) {
      if (sections.gap) {
        ownerSection.innerHTML = `
          <div class="ocr-field">
            <div class="ocr-field-head">
              <span class="ocr-field-label">갑구 (소유권에 관한 사항)</span>
            </div>
            <div style="background: #F9FAFB; padding: 12px; border-radius: 8px; font-size: 13px; line-height: 1.6; white-space: pre-wrap;">
              ${escapeHtml(sections.gap)}
            </div>
          </div>
        `;
      } else {
        ownerSection.innerHTML = '<p class="field-hint">갑구 정보를 찾을 수 없습니다.</p>';
      }
    }

    // 을구 섹션 (소유권 이외의 권리에 관한 사항)
    const mortgageSection = document.getElementById('registry-field-group-rights');
    if (mortgageSection) {
      if (sections.eul) {
        mortgageSection.innerHTML = `
          <div class="ocr-field">
            <div class="ocr-field-head">
              <span class="ocr-field-label">을구 (소유권 이외의 권리에 관한 사항)</span>
            </div>
            <div style="background: #F9FAFB; padding: 12px; border-radius: 8px; font-size: 13px; line-height: 1.6; white-space: pre-wrap;">
              ${escapeHtml(sections.eul)}
            </div>
          </div>
        `;
      } else {
        mortgageSection.innerHTML = '<p class="field-hint">을구 정보를 찾을 수 없습니다. (근저당권이 없을 수 있습니다)</p>';
      }
    }
  }

  // 등기부등본 텍스트를 표제부/갑구/을구로 파싱
  function parseRegistrySections(fullText) {
    const sections = {
      title: '',
      gap: '',
      eul: ''
    };

    // 구분 키워드 패턴
    const titlePattern = /【\s*표\s*제\s*부\s*】|표\s*제\s*부/i;
    const gapPattern = /【\s*갑\s*구\s*】|갑\s*구/i;
    const eulPattern = /【\s*을\s*구\s*】|을\s*구/i;

    // 각 섹션의 시작 위치 찾기
    const titleMatch = fullText.match(titlePattern);
    const gapMatch = fullText.match(gapPattern);
    const eulMatch = fullText.match(eulPattern);

    const titleIndex = titleMatch ? titleMatch.index : -1;
    const gapIndex = gapMatch ? gapMatch.index : -1;
    const eulIndex = eulMatch ? eulMatch.index : -1;

    console.log('섹션 인덱스:', { titleIndex, gapIndex, eulIndex });

    // 표제부 추출
    if (titleIndex !== -1) {
      const endIndex = gapIndex !== -1 ? gapIndex : (eulIndex !== -1 ? eulIndex : fullText.length);
      sections.title = fullText.substring(titleIndex, endIndex).trim();
    }

    // 갑구 추출
    if (gapIndex !== -1) {
      const endIndex = eulIndex !== -1 ? eulIndex : fullText.length;
      sections.gap = fullText.substring(gapIndex, endIndex).trim();
    }

    // 을구 추출
    if (eulIndex !== -1) {
      sections.eul = fullText.substring(eulIndex).trim();
    }

    return sections;
  }

  function renderContractOcrData(ocrData) {
    console.log('계약서 OCR 데이터:', ocrData);

    const contractSection = document.getElementById('contract-field-group');
    if (contractSection && ocrData.full_text) {
      contractSection.innerHTML = `
        <div class="ocr-field">
          <div class="ocr-field-head">
            <span class="ocr-field-label">계약서 전체 텍스트</span>
          </div>
          <div style="background: #F9FAFB; padding: 12px; border-radius: 8px; font-size: 13px; line-height: 1.6; white-space: pre-wrap;">
            ${escapeHtml(ocrData.full_text)}
          </div>
        </div>
      `;
    }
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

      // 확인 모달 닫기
      const modal = $("#cancel-confirm-modal");
      const agreeCheckbox = $("#cancel-agree-checkbox");
      const confirmBtn = $("#cancel-confirm-btn");
      if (modal) modal.classList.add("hidden");
      if (agreeCheckbox) agreeCheckbox.checked = false;
      if (confirmBtn) confirmBtn.disabled = true;

      // 업로드된 파일 목록 비우기
      const deedInput = $("#file-input-deed");
      const contractInput = $("#file-input-contract");
      if (deedInput) deedInput.value = "";
      if (contractInput) contractInput.value = "";

      // 화면을 1번 탭(Phase 1: 등기부등본 분석)으로 초기화
      goToStep(1);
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

  // Phase 3(#deadline-panel) 안에 D-day 카드 컨테이너를 만듭니다.
  // (예전 8단계 STEP 목록(#schedule-list)은 4-Phase 구조로 개편하며 제거됨)
  function ensureDeadlineCardsContainer() {
    let container = $("#deadline-cards");
    if (container) return container;

    const panel = $("#deadline-panel");
    if (!panel) return null;

    container = document.createElement("div");
    container.id = "deadline-cards";
    container.style.display = "flex";
    container.style.flexDirection = "column";
    container.style.gap = "8px";

    panel.appendChild(container);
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
  // 금액 포맷 (콤마 추가)
  // ============================================

  function formatNumber(num) {
    if (num === null || num === undefined || num === '') return '0';
    const number = typeof num === 'string' ? parseFloat(num.replace(/,/g, '')) : num;
    if (isNaN(number)) return '0';
    return number.toLocaleString('ko-KR');
  }

  // 전역에서 사용 가능하도록 window에 추가
  window.formatNumber = formatNumber;

  // ============================================
  // Step Wizard 관리 함수
  // ============================================

  // Step Wizard(1~6)는 4-Phase 구조 안에서 Phase 1/2에 나뉘어 들어있습니다.
  // (Phase 3/4는 아직 준비 중 화면만 있어 Step에 대응되지 않습니다.)
  const STEP_TO_PHASE = { 1: 1, 2: 1, 3: 2, 4: 2, 5: 2, 6: 2 };

  function goToStep(stepNumber) {
    // 모든 Step 숨기기
    document.querySelectorAll('.wizard-step-container').forEach(el => {
      el.classList.add('hidden');
    });

    // 현재 Step만 표시
    const currentStepEl = document.querySelector(`[data-wizard-step="${stepNumber}"]`);
    if (currentStepEl) {
      currentStepEl.classList.remove('hidden');
    }

    // 해당 Step이 속한 Phase의 탭/패널 갱신
    updateProgressIndicator(STEP_TO_PHASE[stepNumber] || 1);

    // 스크롤 최상단으로
    const scrollArea = document.getElementById('chat-scroll-area');
    if (scrollArea) scrollArea.scrollTop = 0;
  }

  // phaseNumber(1~4)에 해당하는 Phase 패널만 보여주고, 상단 Phase 탭의
  // 진행 중/완료/대기 상태를 갱신합니다.
  function updateProgressIndicator(phaseNumber) {
    document.querySelectorAll('.phase-panel').forEach(el => {
      const phase = Number(el.dataset.phaseIndex);
      el.classList.toggle('hidden', phase !== phaseNumber);
    });

    document.querySelectorAll('.phase-tab').forEach(el => {
      const phase = Number(el.dataset.phaseIndex);
      const statusEl = el.querySelector('.phase-tab-status');
      el.classList.toggle('active', phase === phaseNumber);
      if (statusEl) {
        statusEl.textContent = phase === phaseNumber ? '진행 중' : (phase < phaseNumber ? '완료' : '대기');
      }
    });
  }

  function initAccordions() {
    document.querySelectorAll('.accordion-header').forEach(btn => {
      btn.addEventListener('click', function() {
        const accordionId = this.dataset.accordion;
        const content = document.getElementById('accordion-' + accordionId);

        if (content) {
          content.classList.toggle('hidden');

          // 화살표 방향 변경
          const title = this.querySelector('.accordion-title');
          if (title) {
            const icon = content.classList.contains('hidden') ? '▼' : '▶';
            title.textContent = title.textContent.replace(/^[▼▶]\s*/, icon + ' ');
          }
        }
      });
    });
  }

  // ============================================
  // 사이드바 뷰 전환: 홈 대시보드 <-> Q&A 채팅
  // ============================================

  function showDashboardView() {
    const dashboardView = document.getElementById('dashboard-view');
    const qaView = document.getElementById('qa-view');
    const homeBtn = document.getElementById('sidebar-menu-home');
    const qaBtn = document.getElementById('sidebar-menu-qa');

    if (dashboardView) dashboardView.classList.remove('hidden');
    if (qaView) qaView.classList.add('hidden');

    if (homeBtn) { homeBtn.classList.add('active'); homeBtn.setAttribute('aria-pressed', 'true'); }
    if (qaBtn) { qaBtn.classList.remove('active'); qaBtn.setAttribute('aria-pressed', 'false'); }
  }

  function showQaView() {
    const dashboardView = document.getElementById('dashboard-view');
    const qaView = document.getElementById('qa-view');
    const homeBtn = document.getElementById('sidebar-menu-home');
    const qaBtn = document.getElementById('sidebar-menu-qa');

    if (dashboardView) dashboardView.classList.add('hidden');
    if (qaView) qaView.classList.remove('hidden');

    if (homeBtn) { homeBtn.classList.remove('active'); homeBtn.setAttribute('aria-pressed', 'false'); }
    if (qaBtn) { qaBtn.classList.add('active'); qaBtn.setAttribute('aria-pressed', 'true'); }

    scrollChatToBottom();
    const input = document.getElementById('chat-input');
    if (input) input.focus();
  }

  function initSidebarNav() {
    const homeBtn = document.getElementById('sidebar-menu-home');
    const qaBtn = document.getElementById('sidebar-menu-qa');
    if (homeBtn) homeBtn.addEventListener('click', showDashboardView);
    if (qaBtn) qaBtn.addEventListener('click', showQaView);
  }

  function initWizardActions() {
    // Step 2 버튼
    const step2Next = document.getElementById('step-2-next-btn');
    const step2Prev = document.getElementById('step-2-prev-btn');
    if (step2Next) step2Next.addEventListener('click', () => goToStep(3));
    if (step2Prev) step2Prev.addEventListener('click', () => goToStep(1));

    // Step 3 버튼
    const step3Prev = document.getElementById('step-3-prev-btn');
    if (step3Prev) step3Prev.addEventListener('click', () => goToStep(2));

    // Step 4 버튼
    const step4Next = document.getElementById('step-4-next-btn');
    const step4Prev = document.getElementById('step-4-prev-btn');
    if (step4Next) step4Next.addEventListener('click', () => goToStep(5));
    if (step4Prev) step4Prev.addEventListener('click', () => goToStep(3));

    // Step 5 버튼
    const step5Next = document.getElementById('step-5-next-btn');
    const step5Prev = document.getElementById('step-5-prev-btn');
    if (step5Next) step5Next.addEventListener('click', () => goToStep(6));
    if (step5Prev) step5Prev.addEventListener('click', () => goToStep(4));

    // 계약서 업로드 버튼
    const contractUploadBtn = document.getElementById('contract-upload-submit-btn');
    if (contractUploadBtn) contractUploadBtn.addEventListener('click', uploadAndAnalyzeContract);
  }

  async function uploadAndAnalyzeContract() {
    const fileInput = document.getElementById('file-input-contract');
    const file = fileInput && fileInput.files[0];

    if (!file) {
      alert('계약서 PDF 파일을 선택해 주세요.');
      return;
    }

    setLoading(true, '계약서 분석 중입니다.');

    try {
      const formData = new FormData();
      formData.append('contract_file', file);
      formData.append('market_price', document.getElementById('input-market-price')?.value || '0');
      formData.append('senior_claim_amount', document.getElementById('input-prior-amount')?.value || '0');

      const res = await fetch('/analyze', { method: 'POST', body: formData });
      if (!res.ok) throw new Error('계약서 분석 실패');

      const data = await res.json();
      renderContractAnalysis(data);
      goToStep(4);
    } catch (e) {
      alert('계약서 분석 중 오류가 발생했습니다: ' + e.message);
    } finally {
      setLoading(false);
    }
  }

  function renderContractAnalysis(data) {
    // 계약서 요약
    const summaryEl = document.getElementById('contract-summary-content');
    if (summaryEl && data.contract_summary) {
      summaryEl.innerHTML = '<p>' + escapeHtml(data.contract_summary) + '</p>';
    }

    // 필수 기재사항
    if (data.missing_fields) {
      renderMissingFields(data.missing_fields);
    }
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

    // Step Wizard 초기화 (버튼 이벤트 등록)
    initWizardActions();
    initAccordions();
    initSidebarNav();

    // 용어사전 로드 (F-2)
    loadGlossary();

    // 페이지 진입 시 일정 카드 최초 1회 로드 (엔드포인트 미구현 시 조용히 무시)
    refreshDeadlines();

    // 초기 단계로 이동
    goToStep(1);
  });
})();

// ============================================
// 추가 함수들 (index.html에서 이동)
// ============================================

// 현재 단계(step)와 관련된 날짜 입력칸만 노출합니다.
function showDateFieldsForStage(step) {
  document.querySelectorAll("#right-schedule-banner .date-field").forEach((el) => {
    el.classList.toggle("is-active", Number(el.dataset.step) === Number(step));
  });
}

// 지금 진행중인 단계 번호(1~8)를 어디서든 참조할 수 있도록 저장해둡니다.
window.currentActiveStep = 2;

// data-step-visible="N" 이 붙은 패널을 "현재 단계가 N 이상이면 노출"로 관리합니다.
function applyStepVisibility(step) {
  window.currentActiveStep = Number(step);
  document.querySelectorAll("#chat-scroll-area [data-step-visible]").forEach((el) => {
    const threshold = Number(el.dataset.stepVisible);
    el.classList.toggle("hidden", Number(step) < threshold);
  });
  scrollChatToBottom();
}

// 대화창을 맨 아래로 스크롤합니다.
function scrollChatToBottom() {
  const scrollArea = document.getElementById("qa-scroll-area");
  if (!scrollArea) return;
  requestAnimationFrame(() => {
    scrollArea.scrollTop = scrollArea.scrollHeight;
  });
}

// 예외 상황 카드 표시
function showExceptionCard(type) {
  const card = document.querySelector(`.exception-card[data-type="${type}"]`);
  if (!card) return;
  card.classList.remove("hidden");
  scrollChatToBottom();
}

function hideExceptionCard(type) {
  const card = document.querySelector(`.exception-card[data-type="${type}"]`);
  if (!card) return;
  card.classList.add("hidden");
}

// 백엔드 get_step_banner()의 반환값을 받아 일정 배너를 렌더링합니다.
window.renderScheduleBanner = function renderScheduleBanner(bannerItems) {
  let currentStep = null;

  bannerItems.forEach((item) => {
    const li = document.querySelector(
      `#schedule-list .schedule-item[data-step="${item.step}"]`
    );
    if (!li) return;

    const btn = li.querySelector(".schedule-step-btn");
    li.classList.remove("is-done", "is-current", "is-upcoming", "is-skipped");

    switch (item.status) {
      case "완료":
        li.classList.add("is-done");
        btn.disabled = false;
        break;
      case "진행중":
        li.classList.add("is-current");
        btn.disabled = false;
        currentStep = item.step;
        break;
      case "건너뜀":
        li.classList.add("is-skipped");
        btn.disabled = true;
        break;
      default: // 예정
        li.classList.add("is-upcoming");
        btn.disabled = true;
    }
  });

  if (currentStep !== null) {
    showDateFieldsForStage(currentStep);
    applyStepVisibility(currentStep);
  }
};

// ============================================
// OCR 인식 결과 수정 UI 관련 함수들
// ============================================

const OCR_REVIEW_CONFIDENCE_THRESHOLD = 0.9;

window.fieldEditLog = [];
function recordFieldEdit(fieldId, label, ocrValue, userValue) {
  window.fieldEditLog.push({
    fieldId,
    label,
    ocrValue: ocrValue ?? null,
    userValue,
    editedAt: new Date().toISOString(),
  });
}
window.getFieldEditLog = () => window.fieldEditLog;

function escapeHtmlForOcr(str) {
  return String(str ?? "").replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]
  ));
}

// 등기부등본 자동인식 항목
const REGISTRY_FIELD_DEFS = [
  { id: "reg_location", label: "소재지/지번", source: "표제부 OCR", inputType: "text", trigger: "특수문자·번지 표기 불일치" },
  { id: "reg_area", label: "전유면적", source: "표제부 OCR", inputType: "number-unit", unit: "㎡", step: "0.01", trigger: "소수점 인식 오류" },
  { id: "reg_owner_name", label: "소유자 성명", source: "갑구 OCR", inputType: "text", trigger: "한자/이체자, 흐린 스캔" },
  { id: "reg_owner_ssn_front", label: "소유자 주민번호 앞자리", source: "갑구 OCR", inputType: "masked-digits", length: 6, trigger: "마스킹·번짐" },
  { id: "reg_acquire_date", label: "소유권 취득일", source: "갑구 OCR", inputType: "date", trigger: "날짜 포맷 다양(YY.MM.DD 등)" },
  { id: "reg_seizure", label: "압류/가압류/가처분/경매개시 여부", source: "갑구 키워드 매칭", inputType: "risk-toggle", trigger: "키워드 미검출·저신뢰도 매칭", risk: true },
  { id: "reg_mortgage", label: "근저당권 설정 여부", source: "을구 OCR", inputType: "risk-toggle-amount", trigger: "다건 병기, 줄바꿈 깨짐", risk: true },
  { id: "reg_mortgage_max_amount", label: "채권최고액", source: "을구 OCR", inputType: "number-unit", unit: "원", trigger: "금액 자릿수 오인식(가장 흔한 오류)" },
  { id: "reg_mortgagee_name", label: "근저당권자명", source: "을구 OCR", inputType: "text", trigger: "은행명 축약 표기" },
  { id: "reg_jeonse_right", label: "전세권/임차권 설정 여부", source: "을구 OCR", inputType: "toggle-priority", trigger: "설정일자 순서 오인식" },
  { id: "reg_issue_date", label: "등기부 발급일자", source: "헤더 OCR", inputType: "date", trigger: "열람일 vs 발급일 혼동" },
];

// 표준계약서 자동인식 항목
const CONTRACT_FIELD_DEFS = [
  { id: "ct_landlord", label: "임대인 성명/주민번호/주소", source: "계약서 상단 OCR", inputType: "text-multi", subLabels: ["성명", "주민번호", "주소"], trigger: "자필 서명란 근접 텍스트 오인식" },
  { id: "ct_tenant", label: "임차인 성명/주민번호", source: "계약서 상단 OCR", inputType: "text-multi", subLabels: ["성명", "주민번호"], trigger: "동일" },
  { id: "ct_deposit", label: "보증금", source: "본문 OCR", inputType: "number-unit", unit: "원", trigger: "금액 오인식 최다 발생 지점" },
  { id: "ct_rent", label: "월세/차임", source: "본문 OCR", inputType: "number-unit", unit: "원", trigger: "동일" },
  { id: "ct_period", label: "계약기간(시작/종료)", source: "본문 OCR", inputType: "date-range", trigger: "연도 2자리 표기 등" },
  { id: "ct_balance_date", label: "잔금 지급일", source: "본문 OCR", inputType: "date", trigger: "표 형태 셀 인식 오류" },
  { id: "ct_special_terms", label: "특약사항 전문", source: "본문 OCR", inputType: "multiline-with-image", trigger: "줄바꿈·표 구조 깨짐 최다 발생" }
];

// 교차검증 항목
const CROSS_CHECK_FIELD_DEFS = [
  { id: "cc_owner_landlord_name", label: "소유자 성명 ↔ 임대인 성명", sourceA: "등기부 갑구", sourceB: "계약서" },
  { id: "cc_owner_landlord_ssn", label: "소유자 주민번호 ↔ 임대인 주민번호", sourceA: "등기부 갑구", sourceB: "계약서" },
  { id: "cc_address", label: "소재지 주소", sourceA: "등기부 표제부", sourceB: "계약서 부동산표시" },
];

// 위험 항목 토글
function riskToggleHtml(fieldId, current) {
  const value = current || "미확인";
  const choices = ["있음", "없음", "미확인"];
  return `
    <div class="risk-toggle-group" role="radiogroup" aria-label="${fieldId}-toggle" data-field-id="${fieldId}" data-value="${value}">
      ${choices.map((c) => `
        <button type="button" class="risk-toggle-btn" data-choice="${c}"
          aria-pressed="${c === value}" onclick="setRiskToggle('${fieldId}', '${c}', this)">${c}</button>
      `).join("")}
    </div>`;
}

function setRiskToggle(fieldId, choice, btnEl) {
  const group = btnEl.closest(".risk-toggle-group");
  const prevValue = group.dataset.value;
  group.dataset.value = choice;
  group.querySelectorAll(".risk-toggle-btn").forEach((b) => {
    b.setAttribute("aria-pressed", String(b.dataset.choice === choice));
  });
  const field = group.closest(".ocr-field");
  const note = field ? field.querySelector(".risk-unconfirmed-note") : null;
  if (note) note.classList.toggle("hidden", choice !== "미확인");
  if (prevValue !== choice) {
    const label = field ? field.dataset.label : fieldId;
    recordFieldEdit(fieldId, label, prevValue, choice);
  }
  const amountWrap = field ? field.querySelector(".risk-amount-wrap") : null;
  if (amountWrap) amountWrap.classList.toggle("hidden", choice !== "있음");
}

function inputChangeHandler(el, fieldId, label) {
  el.addEventListener("change", () => {
    const ocrValue = el.dataset.ocrValue || "";
    if (el.value !== ocrValue) recordFieldEdit(fieldId, label, ocrValue, el.value);
  });
}

// 원본 이미지 대조 기능 삭제됨

function renderFieldRow(def, value) {
  value = value || {};
  const confidence = typeof value.confidence === "number" ? value.confidence : null;
  const needsReview = confidence !== null && confidence < OCR_REVIEW_CONFIDENCE_THRESHOLD;
  const classes = ["ocr-field"];
  if (needsReview) classes.push("needs-review");
  if (def.risk) classes.push("risk-field");

  let inputHtml = "";
  switch (def.inputType) {
    case "text":
      inputHtml = `<input type="text" value="${escapeHtmlForOcr(value.text)}" data-ocr-value="${escapeHtmlForOcr(value.text)}" id="f_${def.id}" />`;
      break;
    case "number-unit":
      const displayValue = def.unit === "원" ? formatNumber(value.text) : escapeHtmlForOcr(value.text);
      inputHtml = `<div class="input-with-unit">
        <input type="text" ${def.unit !== "원" ? `step="${def.step || 1}"` : ''} value="${displayValue}" data-ocr-value="${escapeHtmlForOcr(value.text)}" id="f_${def.id}"
          ${def.unit === "원" ? `onkeyup="this.value = formatNumber(this.value.replace(/,/g, ''))"` : ''} />
        <span class="field-unit">${def.unit}</span>
      </div>`;
      break;
    case "masked-digits":
      inputHtml = `<input type="text" inputmode="numeric" maxlength="${def.length}" pattern="[0-9]{${def.length}}"
        value="${escapeHtmlForOcr(value.text)}" data-ocr-value="${escapeHtmlForOcr(value.text)}" id="f_${def.id}" placeholder="${def.length}자리 숫자" />`;
      break;
    case "date":
      inputHtml = `<input type="date" value="${escapeHtmlForOcr(value.text)}" data-ocr-value="${escapeHtmlForOcr(value.text)}" id="f_${def.id}" />`;
      break;
    case "date-range":
      inputHtml = `<div class="field-sub-row">
        <div><span class="field-sub-label">시작일</span><input type="date" value="${escapeHtmlForOcr(value.start)}" data-ocr-value="${escapeHtmlForOcr(value.start)}" id="f_${def.id}_start" /></div>
        <div><span class="field-sub-label">종료일</span><input type="date" value="${escapeHtmlForOcr(value.end)}" data-ocr-value="${escapeHtmlForOcr(value.end)}" id="f_${def.id}_end" /></div>
      </div>`;
      break;
    case "text-multi":
      inputHtml = `<div class="field-sub-row">
        ${def.subLabels.map((sl, i) => `
          <div><span class="field-sub-label">${sl}</span>
            <input type="text" value="${escapeHtmlForOcr((value.parts || [])[i])}" data-ocr-value="${escapeHtmlForOcr((value.parts || [])[i])}" id="f_${def.id}_${i}" />
          </div>`).join("")}
      </div>`;
      break;
    case "multiline-with-image":
      inputHtml = `
        <textarea rows="4" style="width:100%;resize:vertical;" data-ocr-value="${escapeHtmlForOcr(value.text)}" id="f_${def.id}">${escapeHtmlForOcr(value.text)}</textarea>`;
      break;
    case "checkbox":
      inputHtml = `<label style="font-size:13px;"><input type="checkbox" ${value.checked ? "checked" : ""} id="f_${def.id}" /> 첨부됨</label>`;
      break;
    case "risk-toggle":
      inputHtml = riskToggleHtml(def.id, value.text);
      break;
    case "risk-toggle-amount":
      const amountDisplayValue = formatNumber(value.amount);
      inputHtml = `
        ${riskToggleHtml(def.id, value.text)}
        <div class="risk-amount-wrap ${value.text === "있음" ? "" : "hidden"}" style="margin-top:6px;">
          <span class="field-sub-label">설정금액</span>
          <div class="input-with-unit">
            <input type="text" value="${amountDisplayValue}" data-ocr-value="${escapeHtmlForOcr(value.amount)}" id="f_${def.id}_amount"
              onkeyup="this.value = formatNumber(this.value.replace(/,/g, ''))" />
            <span class="field-unit">원</span>
          </div>
        </div>`;
      break;
    case "toggle-priority":
      inputHtml = `
        ${riskToggleHtml(def.id, value.text)}
        <div style="margin-top:6px;">
          <span class="field-sub-label">순위</span>
          <input type="number" min="1" style="width:80px;" value="${escapeHtmlForOcr(value.priority)}" data-ocr-value="${escapeHtmlForOcr(value.priority)}" id="f_${def.id}_priority" />
        </div>`;
      break;
    default:
      inputHtml = `<input type="text" value="${escapeHtmlForOcr(value.text)}" id="f_${def.id}" />`;
  }

  const badge = needsReview
    ? `<span class="confidence-badge">확인 필요 · ${Math.round(confidence * 100)}%</span>`
    : (confidence !== null ? `<span class="ocr-field-source">신뢰도 ${Math.round(confidence * 100)}%</span>` : "");

  const riskNote = def.risk
    ? `<p class="risk-unconfirmed-note ${(value.text || "미확인") !== "미확인" ? "hidden" : ""}">
         ⚠ 아직 확인되지 않았습니다. "있음/없음" 중 하나를 직접 선택해야 다음 단계로 진행할 수 있어요.
       </p>`
    : "";

  return `
    <div class="${classes.join(" ")}" data-field-id="${def.id}" data-label="${escapeHtmlForOcr(def.label)}">
      <div class="ocr-field-head">
        <span class="ocr-field-label">${escapeHtmlForOcr(def.label)}</span>
        <span class="ocr-field-source">${escapeHtmlForOcr(def.source || "")}</span>
        ${badge}
      </div>
      ${inputHtml}
      ${needsReview ? `<p class="field-hint-text">⚠ ${escapeHtmlForOcr(def.trigger || "자동 인식 결과를 확인해주세요.")}</p>` : ""}
      ${riskNote}
    </div>`;
}

function renderFieldGroup(containerId, defs, valuesById) {
  const container = document.getElementById(containerId);
  if (!container) return;
  valuesById = valuesById || {};
  container.innerHTML = defs.map((def) => renderFieldRow(def, valuesById[def.id])).join("");
  defs.forEach((def) => {
    container.querySelectorAll(`[data-field-id="${def.id}"] input, [data-field-id="${def.id}"] textarea`)
      .forEach((el) => inputChangeHandler(el, def.id, def.label));
  });
}

window.renderRegistryFields = function renderRegistryFields(registryData) {
  renderFieldGroup("registry-field-group", REGISTRY_FIELD_DEFS, registryData);
};

window.renderContractFields = function renderContractFields(contractData) {
  renderFieldGroup("contract-field-group", CONTRACT_FIELD_DEFS, contractData);
};

window.renderCrossCheckFields = function renderCrossCheckFields(valuesById) {
  const container = document.getElementById("cross-check-field-group");
  if (!container) return;
  valuesById = valuesById || {};
  container.innerHTML = CROSS_CHECK_FIELD_DEFS.map((def) => {
    const v = valuesById[def.id] || {};
    const match = v.a && v.b && v.a === v.b;
    const mismatchCls = v.a && v.b && !match ? "mismatch" : "";
    return `
      <div class="ocr-field ${mismatchCls}" data-field-id="${def.id}">
        <div class="ocr-field-head">
          <span class="ocr-field-label">${escapeHtmlForOcr(def.label)}</span>
          ${match ? `<span class="ocr-field-source" style="color:#2a9d5c;">✔ 일치</span>` : (v.a && v.b ? `<span class="confidence-badge">⚠ 불일치</span>` : "")}
        </div>
        <div class="cross-compare-row">
          <div class="cross-compare-value"><span class="source-tag">${escapeHtmlForOcr(def.sourceA)}</span>${escapeHtmlForOcr(v.a) || "-"}</div>
          <div class="cross-compare-value"><span class="source-tag">${escapeHtmlForOcr(def.sourceB)}</span>${escapeHtmlForOcr(v.b) || "-"}</div>
        </div>
        ${!match ? `
          <div class="cross-compare-choice">
            <label><input type="radio" name="choice_${def.id}" value="a" onchange="recordFieldEdit('${def.id}', '${escapeHtmlForOcr(def.label)}', null, '${escapeHtmlForOcr(v.a)}(등기부 값 채택)')" /> 등기부 값 사용</label>
            <label><input type="radio" name="choice_${def.id}" value="b" onchange="recordFieldEdit('${def.id}', '${escapeHtmlForOcr(def.label)}', null, '${escapeHtmlForOcr(v.b)}(계약서 값 채택)')" /> 계약서 값 사용</label>
            <input type="text" placeholder="직접 입력" onchange="recordFieldEdit('${def.id}', '${escapeHtmlForOcr(def.label)}', null, this.value)" />
          </div>` : ""}
      </div>`;
  }).join("");
};

function hasUnconfirmedRiskFields(containerId) {
  const container = document.getElementById(containerId);
  if (!container) return false;
  return Array.from(container.querySelectorAll(".risk-toggle-group"))
    .some((g) => g.dataset.value === "미확인" || !g.dataset.value);
}

window.canProceedFromRegistryFields = function canProceedFromRegistryFields() {
  return !hasUnconfirmedRiskFields("registry-field-group");
};

// 데모용 초기 렌더링
document.addEventListener("DOMContentLoaded", () => {
  if (typeof window.renderRegistryFields === "function") {
    window.renderRegistryFields({
      reg_location: { text: "서울특별시 강남구 테헤란로 123", confidence: 0.97 },
      reg_area: { text: "59.82", confidence: 0.94 },
      reg_owner_name: { text: "김철수", confidence: 0.82 },
      reg_owner_ssn_front: { text: "800101", confidence: 0.65 },
      reg_acquire_date: { text: "2019-05-14", confidence: 0.88 },
      reg_mortgage_max_amount: { text: "120000000", confidence: 0.6 },
      reg_mortgagee_name: { text: "국민은행", confidence: 0.91 },
      reg_issue_date: { text: "2026-07-01", confidence: 0.99 },
    });
  }
  if (typeof window.renderContractFields === "function") {
    window.renderContractFields({
      ct_deposit: { text: "300000000", confidence: 0.7 },
      ct_rent: { text: "0", confidence: 0.95 },
      ct_period: { start: "2026-08-01", end: "2028-07-31" },
      ct_balance_date: { text: "2026-07-31", confidence: 0.85 },
      ct_special_terms: { text: "임차인은 원상복구 의무를 지며...", confidence: 0.55 }
    });
  }
  if (typeof window.renderCrossCheckFields === "function") {
    window.renderCrossCheckFields({
      cc_owner_landlord_name: { a: "김철수", b: "김철수" },
      cc_address: { a: "서울특별시 강남구 테헤란로 123", b: "서울 강남구 테헤란로 123" },
    });
  }

  // 앱 초기화 시 용어사전 로드 (이미 상단에 정의된 함수 사용)
  loadGlossary();
});

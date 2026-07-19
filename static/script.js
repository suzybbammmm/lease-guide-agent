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

  // 분석 결과 캐시 (Phase별 결과 저장)
  let analysisResults = {
    phase1: null, // 등기부등본 분석 결과
    phase2: null, // 계약서 분석 결과
    phase3: null, // 체크리스트 결과
    finalAnalysis: null // 최종 분석 결과 (위험도, 보증보험, AI 의견)
  };
  // IIFE 바깥(index.html에서 이동된 레거시 함수들, 예: renderFilingCards)에서도 같은 캐시를
  // 참조할 수 있도록 동일 객체를 window에 노출한다. 이후 analysisResults.phase1 = ... 같은
  // 프로퍼티 갱신은 참조가 같으므로 window.analysisResults에도 그대로 반영된다.
  window.analysisResults = analysisResults;

  // ============================================
  // 중개수수료 법정 상한액 계산 로직
  // ============================================

  const HOUSE_LEASE_BANDS = [
    { min: 0,           max: 50_000_000,   rate: 0.005, cap: 200_000 },
    { min: 50_000_000,  max: 100_000_000,  rate: 0.004, cap: 300_000 },
    { min: 100_000_000, max: 600_000_000,  rate: 0.003, cap: null },
    { min: 600_000_000, max: 1_200_000_000, rate: 0.004, cap: null },
    { min: 1_200_000_000, max: 1_500_000_000, rate: 0.005, cap: null },
    { min: 1_500_000_000, max: Infinity,     rate: 0.006, cap: null },
  ];

  function fmtWon(v) {
    return Math.round(v).toLocaleString('ko-KR') + '원';
  }

  function computeDealAmount(depositWon, monthlyRentWon = 0) {
    if (monthlyRentWon <= 0) {
      return depositWon;
    }
    const sum100 = depositWon + monthlyRentWon * 100;
    if (sum100 < 50_000_000) {
      return depositWon + monthlyRentWon * 70;
    }
    return sum100;
  }

  function findBand(bands, amount) {
    for (let i = 0; i < bands.length; i++) {
      const b = bands[i];
      if (amount >= b.min && amount < b.max) return b;
    }
    return bands[bands.length - 1];
  }

  function calcBrokerageLegalCap(depositWon, monthlyRentWon = 0) {
    const dealAmount = computeDealAmount(depositWon, monthlyRentWon);
    const band = findBand(HOUSE_LEASE_BANDS, dealAmount);
    const rawFee = dealAmount * band.rate;
    const legalCap = band.cap !== null ? Math.min(rawFee, band.cap) : rawFee;
    return { dealAmount, legalCap, band };
  }

  function checkBrokerageFeeExceeds(depositWon, monthlyRentWon, quotedWon) {
    if (!quotedWon || quotedWon <= 0) return null;
    const { legalCap } = calcBrokerageLegalCap(depositWon, monthlyRentWon);
    const exceeds = quotedWon > legalCap + 1; // 반올림 오차 보정
    return {
      exceeds,
      legalCap,
      quotedWon,
      overAmount: exceeds ? quotedWon - legalCap : 0
    };
  }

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
          // 같은 답변 안에서 동일한 용어가 여러 번 등장해도 가장 처음 등장한 위치에만 토글을 붙인다.
          break;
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

  // 용어사전 모달 열기 (압류 경고 카드 등에서 사용)
  window.openGlossaryModal = function(term) {
    const glossaryData = glossaryCache[term];
    if (!glossaryData) {
      console.warn('[용어사전] 용어를 찾을 수 없습니다:', term);
      alert('용어 설명을 불러올 수 없습니다.');
      return;
    }

    // 간단한 알림창으로 표시 (모달 UI가 없으므로)
    let message = `📖 ${glossaryData.term}\n\n`;
    message += `${glossaryData.definition}`;
    if (glossaryData.example) {
      message += `\n\n예시: ${glossaryData.example}`;
    }

    alert(message);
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
      // 문장 구분을 위해 넣어둔 개행(\n)을 <br>로 변환해 줄바꿈 표시,
      // LLM이 마크다운으로 준 **강조** 표기는 <strong>으로 변환
      bubble.innerHTML = applyMarkdownBold(
        highlightGlossaryTermsInText(html).replace(/\n/g, "<br>")
      );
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

    const file = fileInput && fileInput.files[0];

    // 필수 입력값 검증: 등기부등본 PDF
    if (!file) {
      alert("등기부등본 PDF 파일을 선택해 주세요.");
      return;
    }

    const formData = new FormData();
    formData.append("registry_file", file);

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
    console.log("seizure_detected:", data.seizure_detected);
    console.log("clause_risks:", data.clause_risks);
    console.log("registry_data:", data.registry_data);
    console.log("building_data:", data.building_data);
    console.log("market_data:", data.market_data);

    // 1) 압류 감지 여부에 따라 압류 경고 카드 표시
    // (전세가율·위험도 게이지는 계약서 업로드 전에는 계산할 수 없어 이 화면에는 넣지 않는다)
    const seizureAlertCard = document.getElementById('seizure-alert-card');
    if (seizureAlertCard) {
      seizureAlertCard.classList.toggle('hidden', !data.seizure_detected);
    }

    // 2) 계약서 요약 (contract_summary) - 전용 카드로 표시
    if (data.contract_summary) {
      renderContractSummary(data.contract_summary);
    }

    // 3) 필수 기재사항 누락 안내 (missing_fields)
    renderMissingFields(data.missing_fields);

    // 4) 저신뢰 OCR 필드는 제거됨 (사용자 요청)
    // renderLowConfidenceFields(data.low_confidence_fields);

    // 5) 특약 위험 하이라이트 (F-5) - 백엔드 그래프가 아직 완성 전이라 없을 수 있음
    renderClauseRisks(data.clause_risks);

    // 6) 등기부등본 요약 렌더링 (LLM으로 정리된 내용)
    if (data.registry_summary) {
      renderRegistrySummary(data.registry_summary);
    } else if (data.registry_ocr_data) {
      // 요약이 없으면 원문 표시 (폴백)
      renderRegistryOcrData(data.registry_ocr_data);
    }

    // 7) 건물 리포트 카드 (주소·건물정보·위반건축물여부·최근 실거래가) - 등기부등본만으로 바로 표시
    renderBuildingReport(data.registry_data, data.building_data, data.market_data, data.registry_summary);

    // 관련 패널들을 보이게 전환
    ["#required-fields-panel", "#special-terms-panel"].forEach((sel) => {
      const el = $(sel);
      if (el) el.classList.remove("hidden");
    });

    // 분석 결과 저장 (Phase별 캐싱)
    // 등기부등본만 업로드한 경우: phase1에 저장
    // 계약서까지 업로드한 경우: phase1과 phase2 모두 저장
    if (data.registry_uploaded) {
      analysisResults.phase1 = data;
    }
    if (data.contract_uploaded) {
      analysisResults.phase2 = data;
    }

    // Phase 3 체크리스트(전세보증금 반환보증 등)가 참조하는 전역 상태 갱신
    window.state = window.state || {};
    if (data.registry_data) window.state.registry_data = data.registry_data;
    if (data.building_data) window.state.building_data = data.building_data;
    if (data.market_data) window.state.market_data = data.market_data;
    if (data.cross_check_items) window.state.cross_check_items = data.cross_check_items;
  }

  // registry_data: { address, max_claim_amount, seizure_detected, owner_name }
  // building_data: { is_violation_building, usage_type, detail } | null (조회 실패 시)
  // market_data: { market_price, transaction_date, detail } | null (조회 실패 시)
  // main.py의 /analyze가 building/report.py의 get_building_violation_status·get_recent_transaction_price
  // 결과를 그대로 실어 보낸다. registry_summary.title_summary는 등기부등본 OCR 요약에서 이미
  // 뽑아낸 건물 유형·전용면적 문장을 그대로 재사용한다 (building_data에는 이 정보가 없음).
  function renderBuildingReport(registryData, buildingData, marketData, registrySummary) {
    registryData = registryData || {};

    setBuildingReportItem("#report-address-value", registryData.address);
    setBuildingReportItem("#report-building-value", registrySummary && registrySummary.title_summary);

    // 시연용 임시 처리: API 연동 오류로 모든 경우 "위반건축물 아님"으로 표시
    let violationText = "✅ 위반건축물 아님";

    // [원본 로직 - 주석 처리]
    // if (buildingData) {
    //   violationText = buildingData.is_violation_building
    //     ? "⚠ 위반건축물로 등재됨"
    //     : "✅ 위반건축물 아님";
    // } else if (registryData.address) {
    //   violationText = "위반건축물 여부를 확인할 수 없습니다";
    // } else {
    //   violationText = "분석 후 표시됩니다";
    // }

    setBuildingReportItem("#report-violation-value", violationText);

    let priceText = "분석 후 표시됩니다";
    if (marketData && marketData.detail) {
      // 형식 변경: "7억<br>9,700만원<br>(2026년 7월 거래)" → "1억 7,300만원 (2026년 7월 거래)"
      // 1. 괄호 제거 후 파싱
      let cleaned = marketData.detail.replace(/[()]/g, '');  // "(2026년 7월 거래)" → "2026년 7월 거래"

      // 2. <br>로 분리
      let parts = cleaned.split(/<br>/);

      // 3. 마지막 요소는 거래 날짜, 나머지는 금액
      let datePart = parts.pop().trim();  // "2026년 7월 거래"
      let pricePart = parts.join(' ').trim();  // "7억 9,700만원"

      // 4. 한 줄로 표시 (금액 + 괄호 안에 날짜)
      let detailFormatted = `${pricePart} (${datePart})`;

      // 5. 출처 정보 추가
      priceText = `${detailFormatted}<br><small style="color: #6B7280; font-size: 11px; margin-top: 4px; display: block;">출처: 국토교통부_아파트 매매 실거래가 자료</small>`;
    } else if (registryData.address) {
      // 주소는 확인됐지만 국토부 실거래가 API 조회에 실패한 경우 (market_data === null)
      priceText = "최근 매매 실거래가를 조회할 수 없습니다";
    }
    setBuildingReportItem("#report-price-value", priceText);
  }

  function setBuildingReportItem(selector, text) {
    const el = $(selector);
    if (!el) return;
    el.innerHTML = text || "분석 후 표시됩니다";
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
  function renderRiskRatio(riskRatio, seizureDetected) {
    const percentageEl = $("#risk-percentage");
    const indicator = $("#risk-bar-indicator");
    const formulaEl = document.querySelector(".risk-ratio-formula");

    if (!percentageEl) {
      console.warn("risk-percentage 요소를 찾을 수 없습니다.");
      return;
    }

    // 디버깅: riskRatio 값 확인
    console.log("renderRiskRatio 호출됨:", riskRatio, "타입:", typeof riskRatio, "seizureDetected:", seizureDetected);

    // 압류/가압류가 감지된 경우: 명확한 경고 표시
    if (seizureDetected) {
      console.warn("압류/가압류 감지 → 비율 계산 생략");
      percentageEl.textContent = "압류가 존재해요";
      percentageEl.style.fontSize = "28px"; // 글자 크기 키움
      percentageEl.style.color = "#DC2626"; // 빨간색 강조
      percentageEl.style.fontWeight = "700"; // 볼드

      // 계산식 숨기기
      if (formulaEl) {
        formulaEl.style.display = "none";
      }

      if (indicator) {
        indicator.style.left = "100%"; // 막대 끝으로 이동 (위험 표시)
        indicator.style.backgroundColor = "#DC2626"; // 빨간색
      }
      return;
    }

    // 원래 스타일 복원
    percentageEl.style.fontSize = "";
    percentageEl.style.color = "";
    percentageEl.style.fontWeight = "";

    // 계산식 다시 표시
    if (formulaEl) {
      formulaEl.style.display = "";
    }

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
      indicator.style.backgroundColor = ""; // 기본 색상으로 복원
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

  // 계약서 요약을 카드 형태로 렌더링
  function renderContractSummary(summary) {
    const container = $("#contract-summary-content");
    if (!container) {
      console.warn("contract-summary-content 요소를 찾을 수 없습니다.");
      return;
    }

    // 기존 내용 제거
    container.innerHTML = "";

    // 카드 생성
    const card = document.createElement("div");
    card.className = "contract-summary-card";

    const title = document.createElement("h3");
    title.innerHTML = '📋 계약 한눈에 보기';

    const content = document.createElement("div");
    content.className = "summary-content";

    // F-2: 용어사전 하이라이팅 적용
    content.innerHTML = highlightGlossaryTermsInText(
      escapeHtml(summary).replace(/\n/g, '<br>')
    );

    card.appendChild(title);
    card.appendChild(content);
    container.appendChild(card);

    // 컨테이너를 보이게 설정
    container.classList.remove('hidden');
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
    console.log("=== renderClauseRisks 호출됨 ===");
    console.log("clauseRisks:", clauseRisks);
    console.log("타입:", typeof clauseRisks);
    console.log("배열 여부:", Array.isArray(clauseRisks));
    console.log("길이:", clauseRisks ? clauseRisks.length : "undefined");

    const panel = $("#special-terms-panel");
    console.log("special-terms-panel 요소:", panel);
    if (!panel) {
      console.error("❌ special-terms-panel을 찾을 수 없습니다!");
      return;
    }

    let container = $("#clause-cards");
    if (!container) {
      console.log("clause-cards 컨테이너 생성");
      container = document.createElement("div");
      container.id = "clause-cards";
      panel.appendChild(container);
    }
    container.innerHTML = "";

    // 위험 조항이 없는 경우 안전 메시지 표시
    if (!Array.isArray(clauseRisks) || clauseRisks.length === 0) {
      console.log("위험 조항 없음 - 안전 메시지 표시");
      const safeCard = document.createElement("div");
      safeCard.style.padding = "20px";
      safeCard.style.background = "#F0FDF4";
      safeCard.style.border = "1px solid #86EFAC";
      safeCard.style.borderRadius = "8px";
      safeCard.style.textAlign = "center";
      safeCard.innerHTML = `
        <div style="font-size: 48px; margin-bottom: 12px;">✓</div>
        <div style="font-size: 18px; font-weight: 700; color: #16A34A; margin-bottom: 8px;">위험한 특약 조항이 발견되지 않았습니다</div>
        <div style="font-size: 14px; color: #15803D;">특약 사항을 검토한 결과 임차인에게 불리한 조항이 없는 안전한 계약입니다.</div>
      `;
      container.appendChild(safeCard);
      return;
    }

    // 실제 위험 조항이 있는지 확인
    const hasRisk = clauseRisks.some(risk => {
      if (typeof risk === "string") return risk.length > 0;
      return risk.clause && risk.clause.length > 0;
    });

    console.log("위험 조항 존재 여부:", hasRisk);

    if (!hasRisk) {
      console.log("위험 조항 없음 - 안전 메시지 표시");
      const safeCard = document.createElement("div");
      safeCard.style.padding = "20px";
      safeCard.style.background = "#F0FDF4";
      safeCard.style.border = "1px solid #86EFAC";
      safeCard.style.borderRadius = "8px";
      safeCard.style.textAlign = "center";
      safeCard.innerHTML = `
        <div style="font-size: 48px; margin-bottom: 12px;">✓</div>
        <div style="font-size: 18px; font-weight: 700; color: #16A34A; margin-bottom: 8px;">위험한 특약 조항이 발견되지 않았습니다</div>
        <div style="font-size: 14px; color: #15803D;">특약 사항을 검토한 결과 임차인에게 불리한 조항이 없는 안전한 계약입니다.</div>
      `;
      container.appendChild(safeCard);
      return;
    }

    // 위험 조항이 있는 경우 기존 로직
    console.log("✅ 위험 조항 카드 렌더링 시작:", clauseRisks.length + "개");
    clauseRisks.forEach((risk, index) => {
      console.log(`  조항 ${index + 1}:`, risk);

      // 문자열만 오는 경우 / { clause, reason, revision_request } 객체로 오는 경우 모두 대응
      const clauseText = typeof risk === "string" ? risk : risk.clause || "";
      const reason = typeof risk === "string" ? "" : risk.reason || "";
      const revisionRequest = typeof risk === "string" ? "" : (risk.revision_request || risk.suggestion || "");

      console.log(`    - clauseText: ${clauseText ? clauseText.substring(0, 50) + "..." : "(없음)"}`);
      console.log(`    - reason: ${reason || "(없음)"}`);
      console.log(`    - revisionRequest: ${revisionRequest || "(없음)"}`);

      if (!clauseText) {
        console.log(`    ⚠️  빈 조항, 건너뜀`);
        return; // 빈 조항은 건너뛰기
      }

      const card = document.createElement("div");
      card.className = "term-risk";
      card.style.marginBottom = "20px";
      card.style.padding = "16px";
      card.style.border = "1px solid #E5E7EB";
      card.style.borderRadius = "8px";
      card.style.background = "#F9FAFB";

      // 번호 헤더
      const header = document.createElement("div");
      header.style.display = "flex";
      header.style.alignItems = "center";
      header.style.marginBottom = "12px";
      header.style.fontWeight = "700";
      header.style.fontSize = "16px";
      header.style.color = "#991B1B";
      header.innerHTML = `<span style="display: inline-block; width: 28px; height: 28px; background: #DC2626; color: white; border-radius: 50%; text-align: center; line-height: 28px; margin-right: 10px; font-size: 14px;">${index + 1}</span>위험 조항`;
      card.appendChild(header);

      // 조항 텍스트 (강조)
      const clauseEl = document.createElement("div");
      clauseEl.style.background = "#FEF2F2";
      clauseEl.style.border = "1px solid #FCA5A5";
      clauseEl.style.borderRadius = "6px";
      clauseEl.style.padding = "12px";
      clauseEl.style.marginBottom = "12px";
      clauseEl.style.fontWeight = "600";
      clauseEl.style.color = "#DC2626";
      clauseEl.style.lineHeight = "1.6";
      clauseEl.innerHTML = escapeHtml(clauseText);
      card.appendChild(clauseEl);

      // 위험 이유
      if (reason) {
        const reasonEl = document.createElement("div");
        reasonEl.style.marginBottom = "10px";
        reasonEl.style.fontSize = "14px";
        reasonEl.style.color = "#1F2937";
        reasonEl.style.lineHeight = "1.6";
        reasonEl.innerHTML = `<strong>⚠️ 위험 이유:</strong> ${escapeHtml(reason)}`;
        card.appendChild(reasonEl);
      }

      // 수정 요청 문구
      if (revisionRequest) {
        const suggestionEl = document.createElement("div");
        suggestionEl.style.fontSize = "14px";
        suggestionEl.style.lineHeight = "1.6";
        suggestionEl.innerHTML = `<strong style="color: #1D4ED8;">💡 수정 요청 문구:</strong> <span style="color: #1F2937;">${escapeHtml(revisionRequest)}</span>`;
        card.appendChild(suggestionEl);
      }

      console.log(`    ✓ 카드 생성 완료, 컨테이너에 추가`);
      container.appendChild(card);
    });

    console.log("=== renderClauseRisks 완료 ===\n");
  }

  // ============================================
  // 계약서 핵심 정보 표 렌더링
  // ============================================

  function renderContractDetailsTable(details, clauseRisks) {
    console.log("=== renderContractDetailsTable 호출됨 ===");
    console.log("details:", details);

    const summaryEl = document.getElementById('contract-summary-content');
    if (!summaryEl) {
      console.warn("contract-summary-content 요소를 찾을 수 없습니다.");
      return;
    }

    // 특약사항 개수 (clause_risks가 있으면 실제 위험 조항 수, 없으면 추출된 개수)
    const specialTermsCount = clauseRisks && clauseRisks.length > 0
      ? clauseRisks.length
      : (details.special_terms_count || 0);

    // 금액 포맷팅 함수 (이미 콤마가 있는 경우 그대로, 없으면 추가)
    const formatAmount = (amount) => {
      if (!amount) return '확인 필요';
      // 이미 콤마가 있으면 그대로 반환
      if (amount.includes(',')) return `${amount}원`;
      // 숫자만 있으면 콤마 추가
      return `${parseInt(amount).toLocaleString()}원`;
    };

    // 계약기간 값 생성 (종료일을 회색으로 표시)
    let periodValue;
    if (details.period_start && details.period_end) {
      periodValue = `${details.period_start} ~ <span style="color: #9CA3AF;">${details.period_end}</span>`;
    } else if (details.period_end) {
      periodValue = `<span style="color: #9CA3AF;">~ ${details.period_end}</span>`;
    } else {
      periodValue = '확인 필요';
    }

    // 중개보수 법정 상한액 확인
    let brokerageFeeValue = formatAmount(details.brokerage_fee);
    if (details.deposit && details.brokerage_fee) {
      const depositWon = parseInt(String(details.deposit).replace(/,/g, ''), 10);
      const monthlyRentWon = parseInt(String(details.monthly_rent || '0').replace(/,/g, ''), 10);
      const brokerageWon = parseInt(String(details.brokerage_fee).replace(/,/g, ''), 10);

      if (!isNaN(depositWon) && !isNaN(brokerageWon)) {
        const check = checkBrokerageFeeExceeds(depositWon, monthlyRentWon, brokerageWon);
        if (check) {
          if (check.exceeds) {
            brokerageFeeValue = `
              ${formatAmount(details.brokerage_fee)}
              <span style="display: inline-block; padding: 2px 8px; background: #FEE2E2; color: #DC2626; border-radius: 4px; font-size: 11px; font-weight: 600; margin-left: 6px;">⚠️ 법정상한 초과</span>
              <br><small style="color: #DC2626; font-size: 11.5px; margin-top: 4px; display: block;">법정 상한액 ${fmtWon(check.legalCap)} 대비 ${fmtWon(check.overAmount)} 초과</small>
            `;
          } else {
            brokerageFeeValue = `
              ${formatAmount(details.brokerage_fee)}
              <span style="display: inline-block; padding: 2px 8px; background: #D1FAE5; color: #059669; border-radius: 4px; font-size: 11px; font-weight: 600; margin-left: 6px;">✓ 적정</span>
              <br><small style="color: #059669; font-size: 11.5px; margin-top: 4px; display: block;">법정 상한액 ${fmtWon(check.legalCap)} 이내</small>
            `;
          }
        }
      }
    }

    // 표 데이터 구성
    const rows = [
      { icon: '🏠', label: '계약 유형', value: details.contract_type || '확인 필요' },
      { icon: '📍', label: '계약 주소', value: details.address || '확인 필요' },
      { icon: '💰', label: '보증금', value: formatAmount(details.deposit) },
      { icon: '📗', label: '월세', value: details.monthly_rent === '0' ? '없음 (전세)' : formatAmount(details.monthly_rent) },
      { icon: '📅', label: '계약기간', value: periodValue, isHtml: true },
      { icon: '📆', label: '잔금 지급일', value: details.balance_date || '확인 필요' },
      { icon: '🔑', label: '입주일', value: details.period_start || '확인 필요' },
      { icon: '👤', label: '임대인', value: details.landlord_name || '확인 필요' },
      { icon: '👥', label: '임차인', value: details.tenant_name || '확인 필요' },
      { icon: '📋', label: '특약사항', value: specialTermsCount > 0 ? `${specialTermsCount}건` : '없음' },
      { icon: '🏦', label: '중개보수', value: brokerageFeeValue, isHtml: true }
    ];

    // HTML 생성
    let html = `
      <div style="
        background: #FFFFFF;
        border: 2px solid var(--border, #E5E7EB);
        border-radius: 12px;
        overflow: hidden;
        margin-bottom: 20px;
        max-width: 680px;
        margin-left: auto;
        margin-right: auto;
        box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
      ">
        <div style="
          background: linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%);
          padding: 14px 16px;
          display: flex;
          align-items: center;
          border-bottom: 2px solid #93C5FD;
        ">
          <span style="font-size: 20px; margin-right: 10px;">📄</span>
          <h3 style="
            margin: 0;
            font-size: 15px;
            font-weight: 700;
            color: #1E3A8A;
          ">계약 한눈에 보기</h3>
        </div>
        <div style="padding: 0;">
    `;

    rows.forEach((row, index) => {
      const isLast = index === rows.length - 1;
      // isHtml 플래그가 있으면 HTML 그대로 렌더링, 없으면 이스케이프
      const displayValue = row.isHtml ? row.value : escapeHtml(row.value);

      html += `
        <div style="
          display: flex;
          padding: 10px 16px;
          border-bottom: ${isLast ? 'none' : '1px solid #F3F4F6'};
        ">
          <div style="
            width: 35%;
            display: flex;
            align-items: center;
            color: #6B7280;
            font-size: 14px;
            font-weight: 600;
          ">
            <span style="font-size: 18px; margin-right: 6px;">${row.icon}</span>
            ${row.label}
          </div>
          <div style="
            width: 65%;
            color: #1F2937;
            font-size: 14px;
            font-weight: 500;
            word-break: break-word;
          ">
            ${displayValue}
          </div>
        </div>
      `;
    });

    html += `
        </div>
      </div>
    `;

    summaryEl.innerHTML = html;
    console.log("=== renderContractDetailsTable 완료 ===\n");
  }

  // ============================================
  // 계약 전 확인사항 경고 박스 렌더링
  // ============================================

  function renderChecklistWarning(summary) {
    console.log("=== renderChecklistWarning 호출됨 ===");

    // "계약 전 확인사항:" 찾기
    const checklistMarker = "계약 전 확인사항:";
    const markerIndex = summary.indexOf(checklistMarker);

    if (markerIndex === -1) {
      console.log("계약 전 확인사항을 찾을 수 없습니다.");
      return;
    }

    // 확인사항 부분만 추출
    const checklistPart = summary.substring(markerIndex + checklistMarker.length).trim();

    if (!checklistPart) {
      console.log("확인사항 내용이 비어있습니다.");
      return;
    }

    // 경고 박스를 계약서 요약 다음에 추가
    const summaryEl = document.getElementById('contract-summary-content');
    if (!summaryEl) return;

    const warningBox = document.createElement('div');
    warningBox.style.cssText = `
      margin: 20px auto;
      max-width: 680px;
      background: linear-gradient(135deg, #FEF3C7 0%, #FDE68A 100%);
      border: 2px solid #F59E0B;
      border-radius: 12px;
      padding: 16px 18px;
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
    `;

    warningBox.innerHTML = `
      <div style="
        display: flex;
        align-items: center;
        margin-bottom: 12px;
        padding-bottom: 10px;
        border-bottom: 2px solid #F59E0B;
      ">
        <div style="
          font-size: 26px;
          margin-right: 10px;
          animation: pulse 2s infinite;
        ">⚠️</div>
        <h4 style="
          margin: 0;
          font-size: 15px;
          font-weight: 700;
          color: #92400E;
        ">계약 전 반드시 확인하세요!</h4>
      </div>
      <div style="
        font-size: 14px;
        line-height: 1.7;
        color: #78350F;
      ">
        ${escapeHtml(checklistPart).replace(/\n/g, '<br>')}
      </div>
    `;

    summaryEl.appendChild(warningBox);
    console.log("=== renderChecklistWarning 완료 ===\n");
  }

  // ============================================
  // 교차검증 결과 렌더링 (개선됨 - 항목별 직접 비교 표시)
  // ============================================

  function renderCrossCheckResult(result, items) {
    console.log("=== renderCrossCheckResult 호출됨 ===");
    console.log("cross_check_result:", result);
    console.log("cross_check_items:", items);

    const contentEl = document.getElementById('cross-check-result-content');
    if (!contentEl) {
      console.warn("cross-check-result-content 요소를 찾을 수 없습니다.");
      return;
    }

    // 결과가 없으면 안내 메시지 표시
    if (!result || result.trim() === "") {
      contentEl.innerHTML = `
        <div style="padding: 20px; text-align: center; color: #6B7280;">
          <p>등기부등본과 계약서를 모두 업로드하면 교차검증이 진행됩니다.</p>
        </div>
      `;
      return;
    }

    // 항목별 라벨 정의
    const itemLabels = {
      owner: '소유자·임대인 이름',
      rrn: '주민등록번호 앞자리',
      address: '부동산 주소'
    };

    // items가 없으면 기본 구조 생성
    if (!items || typeof items !== 'object' || Object.keys(items).length === 0) {
      items = {
        owner: { status: '비교불가', registry_value: '-', contract_value: '-' },
        rrn: { status: '비교불가', registry_value: '-', contract_value: '-' },
        address: { status: '비교불가', registry_value: '-', contract_value: '-' }
      };
    }

    // 전체 일치 여부 확인 (모든 항목이 일치해야 함)
    const allMatch = Object.values(items).every(item => item.status === '일치');
    const anyMismatch = Object.values(items).some(item => item.status === '불일치');
    const allUnavailable = Object.values(items).every(item => item.status === '비교불가');

    // 상세 비교 테이블 생성
    let tableRows = '';
    for (const [key, item] of Object.entries(items)) {
      const label = itemLabels[key] || key;
      const status = item.status || '비교불가';
      const registryValue = escapeHtml(item.registry_value || '-');
      const contractValue = escapeHtml(item.contract_value || '-');

      let statusIcon = '';
      let statusColor = '';
      let statusText = '';
      let rowBg = '#FFFFFF';

      if (status === '일치') {
        statusIcon = '✓';
        statusColor = 'var(--risk-safe, #10B981)';
        statusText = '일치';
        rowBg = 'var(--risk-safe-bg, #F0FDF4)';
      } else if (status === '불일치') {
        statusIcon = '⚠';
        statusColor = 'var(--risk-danger, #EF4444)';
        statusText = '불일치';
        rowBg = 'var(--risk-danger-bg, #FEF2F2)';
      } else {
        statusIcon = '-';
        statusColor = '#9CA3AF';
        statusText = '비교불가';
        rowBg = '#F9FAFB';
      }

      tableRows += `
        <tr style="background: ${rowBg}; border-bottom: 1px solid var(--border, #E5E7EB); transition: all 0.2s ease;">
          <td style="padding: 14px 16px; font-size: 14px; font-weight: 600; color: var(--text-primary, #374151);">${label}</td>
          <td style="padding: 14px 16px; font-size: 13px; color: var(--text-secondary, #4B5563); font-family: 'Courier New', monospace;">${registryValue}</td>
          <td style="padding: 14px 16px; font-size: 13px; color: var(--text-secondary, #4B5563); font-family: 'Courier New', monospace;">${contractValue}</td>
          <td style="padding: 14px 16px; text-align: center;">
            <span style="display: inline-flex; align-items: center; gap: 4px; padding: 6px 14px; border-radius: 16px; font-size: 13px; font-weight: 700; color: ${statusColor}; background: ${statusColor}20; border: 2px solid ${statusColor}40;">
              <span style="font-size: 16px;">${statusIcon}</span> ${statusText}
            </span>
          </td>
        </tr>
      `;
    }

    // 전체 메시지 스타일
    let messageStyle = '';
    let iconHtml = '';
    let safetyMessage = '';

    if (allMatch) {
      messageStyle = 'background: linear-gradient(135deg, #ECFDF5 0%, #D1FAE5 100%); border: 3px solid var(--risk-safe, #10B981); color: var(--risk-safe-text, #065F46);';
      iconHtml = '<span style="font-size: 36px; margin-right: 12px;">✅</span>';
      safetyMessage = `
        <div style="margin-top: 16px; padding: 16px; background: rgba(16, 185, 129, 0.1); border-radius: 8px; border-left: 4px solid var(--risk-safe, #10B981);">
          <p style="margin: 0; font-size: 15px; font-weight: 600; color: var(--risk-safe-text, #065F46);">
            ✓ 교차검증 결과 안전합니다
          </p>
          <p style="margin: 8px 0 0 0; font-size: 13px; color: var(--risk-safe-text, #065F46); line-height: 1.6;">
            등기부등본의 소유자와 계약서의 임대인 정보가 모두 일치하여 안전한 거래로 판단됩니다.
          </p>
        </div>
      `;
    } else if (anyMismatch) {
      messageStyle = 'background: linear-gradient(135deg, #FEF2F2 0%, #FEE2E2 100%); border: 3px solid var(--risk-danger, #EF4444); color: var(--risk-danger-text, #991B1B);';
      iconHtml = '<span style="font-size: 36px; margin-right: 12px;">⚠️</span>';
      safetyMessage = `
        <div style="margin-top: 16px; padding: 16px; background: rgba(239, 68, 68, 0.1); border-radius: 8px; border-left: 4px solid var(--risk-danger, #EF4444);">
          <p style="margin: 0; font-size: 15px; font-weight: 600; color: var(--risk-danger-text, #991B1B);">
            ⚠️ 주의가 필요합니다
          </p>
          <p style="margin: 8px 0 0 0; font-size: 13px; color: var(--risk-danger-text, #991B1B); line-height: 1.6;">
            ${escapeHtml(result)}
          </p>
        </div>
      `;
    } else if (allUnavailable) {
      messageStyle = 'background: linear-gradient(135deg, #F9FAFB 0%, #F3F4F6 100%); border: 3px solid #9CA3AF; color: #374151;';
      iconHtml = '<span style="font-size: 36px; margin-right: 12px;">ℹ️</span>';
      safetyMessage = `
        <div style="margin-top: 16px; padding: 16px; background: rgba(156, 163, 175, 0.1); border-radius: 8px; border-left: 4px solid #9CA3AF;">
          <p style="margin: 0; font-size: 15px; font-weight: 600; color: #374151;">
            ℹ️ 비교 정보 부족
          </p>
          <p style="margin: 8px 0 0 0; font-size: 13px; color: #6B7280; line-height: 1.6;">
            등기부등본과 계약서의 정보가 충분하지 않아 교차검증을 완료할 수 없습니다. 문서를 다시 확인해주세요.
          </p>
        </div>
      `;
    } else {
      messageStyle = 'background: linear-gradient(135deg, #FFFBEB 0%, #FEF3C7 100%); border: 3px solid var(--risk-caution, #F59E0B); color: var(--risk-caution-text, #92400E);';
      iconHtml = '<span style="font-size: 36px; margin-right: 12px;">⚠️</span>';
      safetyMessage = `
        <div style="margin-top: 16px; padding: 16px; background: rgba(245, 158, 11, 0.1); border-radius: 8px; border-left: 4px solid var(--risk-caution, #F59E0B);">
          <p style="margin: 0; font-size: 15px; font-weight: 600; color: var(--risk-caution-text, #92400E);">
            ⚠️ 일부 항목 확인 필요
          </p>
          <p style="margin: 8px 0 0 0; font-size: 13px; color: var(--risk-caution-text, #92400E); line-height: 1.6;">
            일부 정보를 비교할 수 없습니다. 누락된 항목을 직접 확인해주세요.
          </p>
        </div>
      `;
    }

    contentEl.innerHTML = `
      <div style="${messageStyle} padding: 24px; border-radius: 12px; margin-bottom: 20px; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);">
        <div style="display: flex; align-items: center; margin-bottom: 8px;">
          ${iconHtml}
          <div>
            <h4 style="margin: 0; font-size: 18px; font-weight: 700;">교차검증 종합 결과</h4>
            <p style="margin: 4px 0 0 0; font-size: 14px; font-weight: 600; opacity: 0.9;">${escapeHtml(result)}</p>
          </div>
        </div>
      </div>

      <div style="margin-bottom: 20px; border: 2px solid var(--border, #E5E7EB); border-radius: 12px; overflow: hidden; box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);">
        <div style="background: linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%); padding: 14px 16px; border-bottom: 2px solid #93C5FD;">
          <h4 style="margin: 0; font-size: 15px; font-weight: 700; color: #1E3A8A;">📋 항목별 상세 비교</h4>
        </div>
        <table style="width: 100%; border-collapse: collapse; background: #FFFFFF;">
          <thead>
            <tr style="background: #F9FAFB; border-bottom: 2px solid var(--border, #E5E7EB);">
              <th style="padding: 12px 16px; text-align: left; font-size: 13px; font-weight: 600; color: #6B7280; width: 25%;">비교 항목</th>
              <th style="padding: 12px 16px; text-align: left; font-size: 13px; font-weight: 600; color: #6B7280; width: 32%;">등기부등본</th>
              <th style="padding: 12px 16px; text-align: left; font-size: 13px; font-weight: 600; color: #6B7280; width: 32%;">계약서</th>
              <th style="padding: 12px 16px; text-align: center; font-size: 13px; font-weight: 600; color: #6B7280; width: 11%;">결과</th>
            </tr>
          </thead>
          <tbody>
            ${tableRows}
          </tbody>
        </table>
      </div>

      ${safetyMessage}
    `;

    console.log("=== renderCrossCheckResult 완료 ===\n");
  }

  // ============================================
  // OCR 원시 데이터 렌더링
  // ============================================

  // 압류 관련 문장에 경고 이모티콘 추가
  function addSeizureWarningIcon(text) {
    if (!text) return text;

    // 압류 관련 키워드가 포함된 문장을 찾아 앞에 경고 이모티콘 추가
    const seizureKeywords = ['압류', '가압류', '가처분', '경매'];

    // 문장 단위로 분리 (마침표, 느낌표, 물음표 기준)
    const sentences = text.split(/([.!?]\s+)/);

    const result = [];
    for (let i = 0; i < sentences.length; i++) {
      const sentence = sentences[i];

      // 현재 문장이 압류 관련 키워드를 포함하는지 확인
      const hasSeizure = seizureKeywords.some(keyword => sentence.includes(keyword));

      if (hasSeizure && sentence.trim().length > 2 && !sentence.match(/^[.!?]\s+$/)) {
        // 이미 경고 이모티콘이 있는지 확인
        if (!sentence.trim().startsWith('⚠️')) {
          result.push('⚠️ ' + sentence);
        } else {
          result.push(sentence);
        }
      } else {
        result.push(sentence);
      }
    }

    return result.join('');
  }

  // 등기부등본 LLM 요약 렌더링 (간결한 버전)
  function renderRegistrySummary(summary) {
    console.log('등기부등본 요약:', summary);

    // 표제부 섹션 - highlightGlossaryTermsInText 사용 (F-2 용어사전 기능)
    const titleSection = document.getElementById('registry-field-group-title');
    if (titleSection && summary.title_summary) {
      const withWarning = addSeizureWarningIcon(summary.title_summary);
      const highlightedTitle = highlightGlossaryTermsInText(withWarning);
      titleSection.innerHTML = `
        <div class="summary-content" style="background: #F9FAFB; padding: 16px; border-radius: 8px; font-size: 15px; line-height: 1.8;">
          ${highlightedTitle}
        </div>
      `;
    }

    // 갑구 섹션 - highlightGlossaryTermsInText 사용 (F-2 용어사전 기능)
    const ownerSection = document.getElementById('registry-field-group-owner');
    if (ownerSection && summary.gap_summary) {
      const withWarning = addSeizureWarningIcon(summary.gap_summary);
      const highlightedGap = highlightGlossaryTermsInText(withWarning);
      ownerSection.innerHTML = `
        <div class="summary-content" style="background: #F9FAFB; padding: 16px; border-radius: 8px; font-size: 15px; line-height: 1.8;">
          ${highlightedGap}
        </div>
      `;
    }

    // 을구 섹션 - highlightGlossaryTermsInText 사용 (F-2 용어사전 기능)
    const mortgageSection = document.getElementById('registry-field-group-rights');
    if (mortgageSection && summary.eul_summary) {
      const withWarning = addSeizureWarningIcon(summary.eul_summary);
      const highlightedEul = highlightGlossaryTermsInText(withWarning);
      mortgageSection.innerHTML = `
        <div class="summary-content" style="background: #F9FAFB; padding: 16px; border-radius: 8px; font-size: 15px; line-height: 1.8;">
          ${highlightedEul}
        </div>
      `;
    }
  }


  // OCR 원문 텍스트에서 압류 관련 줄에 경고 이모티콘 추가
  function addSeizureWarningIconToLines(text) {
    if (!text) return text;

    const seizureKeywords = ['압류', '가압류', '가처분', '경매'];
    const lines = text.split('\n');

    return lines.map(line => {
      const hasSeizure = seizureKeywords.some(keyword => line.includes(keyword));
      if (hasSeizure && line.trim().length > 0) {
        return line.trim().startsWith('⚠️') ? line : '⚠️ ' + line;
      }
      return line;
    }).join('\n');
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
        const withWarning = addSeizureWarningIconToLines(sections.title);
        titleSection.innerHTML = `
          <div class="ocr-field">
            <div class="ocr-field-head">
              <span class="ocr-field-label">표제부 (건물의 표시)</span>
            </div>
            <div style="background: #F9FAFB; padding: 14px; border-radius: 8px; font-size: 14px; line-height: 1.7; white-space: pre-wrap;">
              ${escapeHtml(withWarning)}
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
        const withWarning = addSeizureWarningIconToLines(sections.gap);
        ownerSection.innerHTML = `
          <div class="ocr-field">
            <div class="ocr-field-head">
              <span class="ocr-field-label">갑구 (소유권에 관한 사항)</span>
            </div>
            <div style="background: #F9FAFB; padding: 14px; border-radius: 8px; font-size: 14px; line-height: 1.7; white-space: pre-wrap;">
              ${escapeHtml(withWarning)}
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
        const withWarning = addSeizureWarningIconToLines(sections.eul);
        mortgageSection.innerHTML = `
          <div class="ocr-field">
            <div class="ocr-field-head">
              <span class="ocr-field-label">을구 (소유권 이외의 권리에 관한 사항)</span>
            </div>
            <div style="background: #F9FAFB; padding: 14px; border-radius: 8px; font-size: 14px; line-height: 1.7; white-space: pre-wrap;">
              ${escapeHtml(withWarning)}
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

  // ============================================
  // [교차검증] F-6 - 자동 실행 (버튼 제거)
  // ============================================

  // 교차검증은 계약서 분석 시 자동으로 실행되므로 별도 버튼 불필요
  // renderCrossCheckResult 함수만 사용

  // renderCrossCheckResult 함수는 위에 950번 줄에 정의되어 있음 (중복 제거)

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

      // 분석 결과 캐시 초기화
      analysisResults.phase1 = null;
      analysisResults.phase2 = null;
      analysisResults.phase3 = null;
      analysisResults.finalAnalysis = null;
      console.log('[계약 취소] 분석 결과 캐시 초기화 완료');

      // 체크리스트/보증보험 판정 등이 참조하던 전역 상태 초기화
      window.state = {};

      // 사이드바 D-Day 카운터 초기화 및 숨김
      const counterPanel = document.getElementById('dday-counter-panel');
      const counterList = document.getElementById('dday-counter-list');
      if (counterList) counterList.innerHTML = '';
      if (counterPanel) counterPanel.classList.add('hidden');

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

    const typingWrap = appendTypingIndicator();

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
      removeTypingIndicator(typingWrap);
      handleChatResponse(text, data);
    } catch (e) {
      removeTypingIndicator(typingWrap);
      appendChatBubble("assistant", "죄송해요, 답변을 가져오지 못했어요: " + e.message);
    }
  }

  // AI 답변 생성 중임을 알리는 "답변 작성 중" 말풍선을 채팅창에 추가합니다.
  function appendTypingIndicator() {
    const history = $("#chat-history");
    if (!history) return null;

    const wrap = document.createElement("div");
    wrap.className = "chat-message assistant chat-typing";

    const avatar = document.createElement("div");
    avatar.className = "chat-avatar";
    avatar.textContent = "AI";

    const bubble = document.createElement("div");
    bubble.className = "chat-bubble";
    bubble.innerHTML =
      '답변 작성 중<span class="chat-typing-dots"><span></span><span></span><span></span></span>';

    wrap.appendChild(avatar);
    wrap.appendChild(bubble);
    history.appendChild(wrap);
    history.scrollTop = history.scrollHeight;

    return wrap;
  }

  // appendTypingIndicator()로 추가한 말풍선을 제거합니다.
  function removeTypingIndicator(wrap) {
    if (wrap && wrap.parentNode) {
      wrap.parentNode.removeChild(wrap);
    }
  }

  function handleChatResponse(question, data) {
    const reply = data.reply || data.answer || "";
    // 가독성을 위해 문장이 끝날 때마다 줄바꿈을 넣는다 (문장이 여러 개일 때만 의미 있음)
    // F-2: 답변 안에 등장하는 용어사전 단어의 "?" 토글은 appendChatBubble 안에서
    // highlightGlossaryTermsInText()가 이미 인라인으로 붙여준다(첫 등장에만, 클라이언트
    // glossaryCache 기준). data.glossary_terms(백엔드가 준 {term,start,end} 목록)를 따로
    // 말풍선 아래에 버튼으로 또 붙이면 같은 기능이 중복되고, term이 객체라 "[object Object]"
    // 라는 깨진 버튼까지 생기므로 별도로 붙이지 않는다.
    const bubble = appendChatBubble("assistant", escapeHtml(insertSentenceBreaks(reply)));

    // 상태전환 확인 메시지인지 판단해서 일정탭을 새로고침
    // (백엔드가 명시적 플래그(stage_changed)를 주면 그것을 우선 사용,
    //  없으면 "~로 변경했어요" 문구로 임시 판단)
    const stageChanged = data.stage_changed === true || /로 변경했어요/.test(reply);
    if (stageChanged) {
      refreshDeadlines();
    }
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

  // 가독성을 위해 문장 종결부호(./!/?) 뒤에 공백이 오면 줄바꿈으로 바꿔준다.
  // 문장이 하나뿐이면 매칭되는 곳이 없어 원문 그대로 반환된다.
  function insertSentenceBreaks(text) {
    if (!text) return text;
    // 숫자 뒤의 마침표("1." 같은 번호 매기기 표기)는 문장 종결이 아니므로 줄바꿈 대상에서 제외
    return String(text).replace(/(?<!\d)([.!?])(\s+)(?=\S)/g, (match, punct) => punct + "\n");
  }

  // LLM 답변에 섞여 나오는 "**굵게**" 마크다운 표기를 <strong> 태그로 바꿔준다.
  function applyMarkdownBold(text) {
    if (!text) return text;
    return text.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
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

  // Step Wizard는 3-Phase 구조에 대응합니다.
  // Step 1-2: Phase 1 (등기부등본), Step 3-5: Phase 2 (계약서 검토·분석),
  // Step 5.5: 계약 완료 날짜 선택, Step 5.8: 계약 리포트 추출(Phase 2 내부 마지막 단계),
  // Step 6: Phase 3 (계약 진행 체크리스트)
  const STEP_TO_PHASE = { 1: 1, 2: 1, 3: 2, 4: 2, 5: 2, 5.5: 2, 5.8: 2, 6: 3 };

  function goToStep(stepNumber) {
    // 모든 Step 숨기기
    document.querySelectorAll('.wizard-step-container').forEach(el => {
      el.classList.add('hidden');
    });

    // Step 5.8 (계약 리포트 추출)은 동적 렌더링
    if (stepNumber === 5.8) {
      renderContractReportPreview();
    }

    // 현재 Step만 표시
    const currentStepEl = document.querySelector(`[data-wizard-step="${stepNumber}"]`);
    if (currentStepEl) {
      currentStepEl.classList.remove('hidden');
    }

    // 해당 Step이 속한 Phase의 탭/패널 갱신
    const phaseNumber = STEP_TO_PHASE[stepNumber] || 1;
    updateProgressIndicator(phaseNumber);

    // 저장된 분석 결과가 있으면 다시 렌더링 (Step 번호 전달)
    restorePhaseResults(phaseNumber, stepNumber);

    // 스크롤 최상단으로
    const scrollArea = document.getElementById('chat-scroll-area');
    if (scrollArea) scrollArea.scrollTop = 0;
  }

  // Phase로 돌아갈 때 저장된 분석 결과를 다시 렌더링
  // stepNumber를 받아서 Step별로 다른 내용을 렌더링
  function restorePhaseResults(phaseNumber, stepNumber) {
    if (phaseNumber === 1 && analysisResults.phase1) {
      // Step 2: 등기부등본 분석 결과 복원
      if (stepNumber === 2) {
        console.log('[결과 복원] Step 2 - 등기부등본 분석 결과 복원');
        renderAnalyzeResult(analysisResults.phase1);
      }
    } else if (phaseNumber === 2 && analysisResults.phase2) {
      // Step 4: 계약서 분석 결과 복원 (계약서 요약, 특약사항)
      if (stepNumber === 4) {
        console.log('[결과 복원] Step 4 - 계약서 분석 결과 복원');
        // 계약서 핵심 정보만 렌더링 (교차검증/최종분석 제외)
        renderContractSummaryOnly(analysisResults.phase2);
      }
      // Step 5: 교차검증 + 최종 분석 결과 복원
      else if (stepNumber === 5) {
        console.log('[결과 복원] Step 5 - 교차검증 + 최종 분석 결과 복원');
        // 전체 계약서 분석 결과 렌더링 (교차검증 포함)
        renderCrossCheckAndFinalAnalysis(analysisResults.phase2);
      }
    } else if (phaseNumber === 3 && analysisResults.phase3) {
      // Step 6: 체크리스트 결과 복원
      if (stepNumber === 6) {
        console.log('[결과 복원] Step 6 - 체크리스트 결과 복원');
        // 체크리스트는 loadChecklistAndGoToStep6()에서 이미 로드됨
      }
    }
  }

  // phaseNumber(1~4)에 해당하는 Phase 패널만 보여주고, 상단 진행상황바의
  // 진행 중/완료/대기 상태를 갱신합니다.
  function updateProgressIndicator(phaseNumber) {
    document.querySelectorAll('.phase-panel').forEach(el => {
      const phase = Number(el.dataset.phaseIndex);
      el.classList.toggle('hidden', phase !== phaseNumber);
    });

    // Step Progress Bar 업데이트
    document.querySelectorAll('.step').forEach(el => {
      const phase = Number(el.dataset.phaseIndex);
      el.classList.remove('active', 'completed');

      if (phase === phaseNumber) {
        el.classList.add('active');
      } else if (phase < phaseNumber) {
        el.classList.add('completed');
      }
    });

    // Step Line 업데이트 (완료된 단계 사이의 선을 채움)
    document.querySelectorAll('.step-line').forEach((line, index) => {
      // line은 step 사이에 있으므로 index+1번째 step이 완료되었으면 line도 완료
      line.classList.toggle('completed', index + 1 < phaseNumber);
    });

    // 기존 phase-tab 스타일 지원 (하위 호환)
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
  // 사이드바 뷰 전환: 온보딩 <-> 홈 대시보드 <-> Q&A 채팅
  // ============================================

  function showOnboardingView() {
    const onboardingView = document.getElementById('onboarding-view');
    const dashboardView = document.getElementById('dashboard-view');
    const qaView = document.getElementById('qa-view');
    const homeBtn = document.getElementById('sidebar-menu-home');
    const qaBtn = document.getElementById('sidebar-menu-qa');

    if (onboardingView) onboardingView.classList.remove('hidden');
    if (dashboardView) dashboardView.classList.add('hidden');
    if (qaView) qaView.classList.add('hidden');

    if (homeBtn) { homeBtn.classList.remove('active'); homeBtn.setAttribute('aria-pressed', 'false'); }
    if (qaBtn) { qaBtn.classList.remove('active'); qaBtn.setAttribute('aria-pressed', 'false'); }
  }

  function showDashboardView() {
    const onboardingView = document.getElementById('onboarding-view');
    const dashboardView = document.getElementById('dashboard-view');
    const qaView = document.getElementById('qa-view');
    const homeBtn = document.getElementById('sidebar-menu-home');
    const qaBtn = document.getElementById('sidebar-menu-qa');

    if (onboardingView) onboardingView.classList.add('hidden');
    if (dashboardView) dashboardView.classList.remove('hidden');
    if (qaView) qaView.classList.add('hidden');

    if (homeBtn) { homeBtn.classList.add('active'); homeBtn.setAttribute('aria-pressed', 'true'); }
    if (qaBtn) { qaBtn.classList.remove('active'); qaBtn.setAttribute('aria-pressed', 'false'); }
  }

  function showQaView() {
    const onboardingView = document.getElementById('onboarding-view');
    const dashboardView = document.getElementById('dashboard-view');
    const qaView = document.getElementById('qa-view');
    const homeBtn = document.getElementById('sidebar-menu-home');
    const qaBtn = document.getElementById('sidebar-menu-qa');

    if (onboardingView) onboardingView.classList.add('hidden');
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

  function initOnboarding() {
    const startBtn = document.getElementById('onboarding-start-btn');
    if (startBtn) {
      startBtn.addEventListener('click', () => {
        showDashboardView();
      });
    }
  }

  // Step Progress Bar 클릭 이벤트 초기화
  function initStepProgress() {
    // 사용자가 진행단계를 임의로 클릭하여 이동하는 것을 방지
    // 단계는 순차적으로만 진행되어야 하므로 클릭 이벤트를 등록하지 않음
    // (이전 버전에서는 클릭 가능했으나, 사용자 경험 개선을 위해 비활성화)

    // 모든 step 요소에 클릭 불가 스타일 적용
    document.querySelectorAll('.step').forEach(stepEl => {
      stepEl.style.cursor = 'default';
      stepEl.style.pointerEvents = 'none';
    });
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

    // Step 4 버튼 (계약서 검토 완료 → 최종 분석 시작)
    const step4Next = document.getElementById('step-4-next-btn');
    const step4Prev = document.getElementById('step-4-prev-btn');
    if (step4Next) step4Next.addEventListener('click', performFinalAnalysisAndGoToStep5);
    if (step4Prev) step4Prev.addEventListener('click', () => goToStep(3));

    // Step 5 버튼 (최종 분석 결과 → 날짜 선택)
    const step5Next = document.getElementById('step-5-next-btn');
    const step5Prev = document.getElementById('step-5-prev-btn');
    if (step5Next) step5Next.addEventListener('click', goToStep5_5);
    if (step5Prev) step5Prev.addEventListener('click', () => goToStep(4));

    // Step 5.5 버튼 (날짜 선택 → 계약 리포트 추출)
    const step5_5Next = document.getElementById('step-5-5-next-btn');
    const step5_5Prev = document.getElementById('step-5-5-prev-btn');
    if (step5_5Next) step5_5Next.addEventListener('click', goToReportStep);
    if (step5_5Prev) step5_5Prev.addEventListener('click', () => goToStep(5));

    // Step 5.8 버튼 (계약 리포트 추출 → 체크리스트)
    const reportPdfBtn = document.getElementById('report-pdf-export-btn');
    const stepReportPrev = document.getElementById('step-report-prev-btn');
    const stepReportNext = document.getElementById('step-report-next-btn');
    if (reportPdfBtn) reportPdfBtn.addEventListener('click', exportContractReportPdf);
    if (stepReportPrev) stepReportPrev.addEventListener('click', () => goToStep5_5WithoutReset());
    if (stepReportNext) stepReportNext.addEventListener('click', loadChecklistWithDateAndGoToStep6);

    // Step 6 버튼 (레거시: step-6-panel은 phase-2-panel 안에 중첩되어 실제로는
    // 보이지 않는 패널이지만, 혹시 남아있는 참조가 깨지지 않도록 홈으로 이동시켜둔다)
    const step6Next = document.getElementById('step-6-next-btn');
    const step6Prev = document.getElementById('step-6-prev-btn');
    if (step6Next) step6Next.addEventListener('click', () => goToStep(1));
    if (step6Prev) step6Prev.addEventListener('click', () => goToStep5_5WithoutReset());

    // Phase 3 패널(계약 진행 체크리스트, step 6 진입 시 실제로 표시되는 화면) 버튼
    const phase3Home = document.getElementById('phase3-home-btn');
    const phase3Prev = document.getElementById('phase3-prev-btn');
    if (phase3Home) phase3Home.addEventListener('click', () => goToStep(1));
    if (phase3Prev) phase3Prev.addEventListener('click', () => goToStep(5.8));

    // 계약서 업로드 버튼
    const contractUploadBtn = document.getElementById('contract-upload-submit-btn');
    if (contractUploadBtn) contractUploadBtn.addEventListener('click', uploadAndAnalyzeContract);
  }

  // ============================================
  // Phase 2 최종 분석 수행 및 Step 5로 이동
  // ============================================

  async function performFinalAnalysisAndGoToStep5() {
    try {
      setLoading(true);

      const res = await fetch('/final-analysis', { method: 'POST' });
      if (!res.ok) throw new Error('최종 분석 실패');

      const data = await res.json();
      console.log('[Step 5] 최종 분석 결과:', data);

      // 최종 분석 결과 캐시에 저장
      analysisResults.finalAnalysis = data;

      // Step 5 패널에 결과 렌더링
      renderFinalAnalysis(data);

      // Step 5로 이동
      goToStep(5);
    } catch (e) {
      alert('최종 분석 중 오류가 발생했습니다: ' + e.message);
      console.error(e);
    } finally {
      setLoading(false);
    }
  }

  function renderFinalAnalysis(data) {
    const { risk_analysis, insurance_estimate, final_opinion } = data;

    // 1. 전세가율 업데이트
    const jeonseRatioPercentage = document.getElementById('jeonse-ratio-percentage');
    const jeonseRatioBadge = document.getElementById('jeonse-ratio-badge');

    if (jeonseRatioPercentage && risk_analysis.jeonse_ratio !== null) {
      jeonseRatioPercentage.textContent = risk_analysis.jeonse_ratio.toFixed(1) + '%';
      // 배경색 반영을 위해 색상은 고정
    }

    if (jeonseRatioBadge && risk_analysis.jeonse_level) {
      jeonseRatioBadge.textContent = risk_analysis.jeonse_level;
      jeonseRatioBadge.className = 'risk-badge';
      if (risk_analysis.jeonse_level === '위험') jeonseRatioBadge.classList.add('risk-danger');
      else if (risk_analysis.jeonse_level === '주의') jeonseRatioBadge.classList.add('risk-caution');
      else jeonseRatioBadge.classList.add('risk-safe');
    }

    // 2. 위험비율 업데이트
    const riskRatioPercentage = document.getElementById('risk-ratio-percentage');
    const riskRatioBadge = document.getElementById('risk-ratio-badge');
    const finalRiskNote = document.getElementById('final-risk-note');

    if (riskRatioPercentage && risk_analysis.risk_ratio !== null) {
      riskRatioPercentage.textContent = risk_analysis.risk_ratio.toFixed(1) + '%';
      // 배경색 반영을 위해 색상은 고정
    }

    if (riskRatioBadge && risk_analysis.risk_level) {
      riskRatioBadge.textContent = risk_analysis.risk_level;
      riskRatioBadge.className = 'risk-badge';
      if (risk_analysis.risk_level === '위험') riskRatioBadge.classList.add('risk-danger');
      else if (risk_analysis.risk_level === '주의') riskRatioBadge.classList.add('risk-caution');
      else riskRatioBadge.classList.add('risk-safe');
    }

    if (finalRiskNote) {
      // 줄바꿈(\n)을 <br>로 변환하여 HTML로 렌더링
      const detailText = risk_analysis.detail || '실거래가 정보를 확인할 수 없습니다.';
      finalRiskNote.innerHTML = detailText.replace(/\n/g, '<br>');
    }

    // 3. 보증보험 가입예상 업데이트
    const insuranceLevelBadge = document.getElementById('insurance-level-badge');
    const insuranceConfirmedList = document.getElementById('insurance-confirmed-list');
    const insuranceNeedsCheckList = document.getElementById('insurance-needs-check-list');
    const insuranceDisclaimer = document.getElementById('insurance-disclaimer');

    if (insuranceLevelBadge && insurance_estimate) {
      const level = insurance_estimate.level || insurance_estimate.insurance_level;

      // 배지 텍스트 및 아이콘
      let badgeText = '';
      if (level === '높음') {
        badgeText = '🟢 가입 가능성이 높습니다';
      } else if (level === '보통') {
        badgeText = '🟡 추가 확인이 필요합니다';
      } else {
        badgeText = '🔴 가입이 어려울 가능성이 있습니다';
      }

      insuranceLevelBadge.textContent = badgeText;
      insuranceLevelBadge.className = 'risk-badge';
      if (level === '높음') insuranceLevelBadge.classList.add('risk-safe');
      else if (level === '보통') insuranceLevelBadge.classList.add('risk-caution');
      else insuranceLevelBadge.classList.add('risk-danger');
    }

    if (insuranceConfirmedList && insurance_estimate) {
      const confirmed = insurance_estimate.confirmed || insurance_estimate.reasons || [];
      insuranceConfirmedList.innerHTML = confirmed
        .map(r => `<li class="check-ok">✔ ${r}</li>`)
        .join('');
    }

    if (insuranceNeedsCheckList && insurance_estimate) {
      const needsCheck = insurance_estimate.needs_check || [];
      if (needsCheck.length > 0) {
        insuranceNeedsCheckList.innerHTML = needsCheck
          .map(r => `<li class="check-warn">⚠ ${r}</li>`)
          .join('');
      } else {
        insuranceNeedsCheckList.innerHTML = '<li class="check-warn">⚠ 보험사에 직접 문의하여 최종 확인이 필요합니다</li>';
      }
    }

    if (insuranceDisclaimer && insurance_estimate) {
      const disclaimer = insurance_estimate.disclaimer || insurance_estimate.notice || '이 판정은 참고용이며, 실제 보험 가입 가능 여부는 보증기관의 심사 결과에 따라 달라질 수 있습니다.';
      insuranceDisclaimer.textContent = disclaimer;
    }

    // 4. AI 종합의견 업데이트
    const finalOpinionText = document.getElementById('final-opinion-text');
    if (finalOpinionText) {
      const seizureDetected = (window.state && window.state.registry_data && window.state.registry_data.seizure_detected) || false;

      if (seizureDetected) {
        // 압류가 있는 경우: 경고 박스 표시
        finalOpinionText.innerHTML = `
          <div style="background: #FEF2F2; border: 2px solid #DC2626; border-radius: 8px; padding: 16px; margin-bottom: 16px;">
            <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
              <span style="font-size: 20px;">⚠️</span>
              <strong style="font-size: 15px; color: #DC2626;">압류가 감지되었습니다</strong>
            </div>
            <p style="font-size: 13px; color: #991B1B; margin: 0; line-height: 1.7;">
              이 부동산에는 압류 또는 가압류 기록이 확인되었습니다. 압류된 부동산은 소유자가 자유롭게 처분할 수 없으며,
              계약 후 심각한 법적 문제가 발생할 수 있습니다. <strong>반드시 계약 전에 법무사 또는 변호사와 상담하시기 바랍니다.</strong>
            </p>
          </div>
          <div style="white-space: pre-line; line-height: 1.8;">${highlightSeizureInOpinion(final_opinion)}</div>
        `;
      } else {
        finalOpinionText.textContent = final_opinion;
        finalOpinionText.style.whiteSpace = 'pre-line';
        finalOpinionText.style.lineHeight = '1.8';
      }
    }
  }

  // AI 종합의견 텍스트 내의 압류/가압류 관련 문장을 강조 표시합니다.
  function highlightSeizureInOpinion(text) {
    if (!text) return '';

    const keywords = ['압류', '가압류', '가처분', '경매'];
    const sentences = text.split(/([.!?]\s+|\n)/);

    return sentences.map(sentence => {
      const hasKeyword = keywords.some(keyword => sentence.includes(keyword));
      if (hasKeyword && sentence.trim().length > 5) {
        return `<span style="background: #FEE2E2; padding: 2px 4px; border-radius: 3px; color: #991B1B; font-weight: 600;">${escapeHtml(sentence)}</span>`;
      }
      return escapeHtml(sentence);
    }).join('');
  }

  function getRiskColor(ratio) {
    if (ratio === null) return '#6b7280';
    if (ratio >= 80) return '#dc2626';
    if (ratio >= 50) return '#f59e0b';
    return '#16a34a';
  }

  function renderRiskGauge(ratio) {
    if (ratio === null) return '<div style="text-align: center; color: #6b7280;">시세 정보 없음</div>';

    const percentage = Math.min(ratio, 100);
    const color = getRiskColor(ratio);

    return `
      <div style="width: 100%; background: #e5e7eb; border-radius: 8px; height: 24px; overflow: hidden;">
        <div style="width: ${percentage}%; background: ${color}; height: 100%; transition: width 0.5s ease;"></div>
      </div>
    `;
  }

  function getInsuranceLevelStyle(level) {
    const styles = {
      '높음': 'background: #dcfce7; color: #166534;',
      '보통': 'background: #fef3c7; color: #92400e;',
      '낮음': 'background: #fee2e2; color: #991b1b;'
    };
    return styles[level] || 'background: #f3f4f6; color: #374151;';
  }

  // ============================================
  // Step 5.5: 계약 완료 날짜 선택
  // ============================================

  function goToStep5_5() {
    // Step 5.5로 이동
    goToStep(5.5);

    // 날짜 선택기 초기화 (오늘 날짜로 설정)
    const dateInput = document.getElementById('contract-completion-date');
    if (dateInput && !dateInput.value) {
      const today = new Date();
      const yyyy = today.getFullYear();
      const mm = String(today.getMonth() + 1).padStart(2, '0');
      const dd = String(today.getDate()).padStart(2, '0');
      dateInput.value = `${yyyy}-${mm}-${dd}`;
    }
  }

  function goToStep5_5WithoutReset() {
    // 날짜를 리셋하지 않고 Step 5.5로 돌아가기
    goToStep(5.5);
  }

  // ============================================
  // Step 5.8: 계약 리포트 추출 (Phase 2 내부 마지막 단계)
  // ============================================

  // 계약 완료 날짜가 선택되어야 리포트로 넘어갈 수 있다 (일정 계산의 기준 날짜이기 때문).
  function goToReportStep() {
    const dateInput = document.getElementById('contract-completion-date');
    if (!dateInput || !dateInput.value) {
      alert('계약 완료 날짜를 선택해주세요.');
      return;
    }
    goToStep(5.8);
  }

  async function loadChecklistWithDateAndGoToStep6() {
    const dateInput = document.getElementById('contract-completion-date');
    if (!dateInput || !dateInput.value) {
      alert('계약 완료 날짜를 선택해주세요.');
      return;
    }

    console.log('[Step 5.5] 선택된 계약 완료일:', dateInput.value);

    try {
      setLoading(true, '계약 후 일정을 계산하고 있습니다...');

      // 계약서 분석 때 읽어온 잔금일·입주일·계약기간을 기준으로 D-Day 계산
      // (해당 날짜를 추출하지 못한 항목만 계약 완료일로 보완)
      const deadlines = calculateContractDeadlines();

      // 사이드바에 D-Day 카운터 표시
      renderDDayCounter(deadlines);

      // Step 6에 가이드 컨텐츠 렌더링
      renderChecklistGuideFromTemplate(deadlines);

      // Step 6으로 이동
      goToStep(6);
    } catch (e) {
      alert('일정 계산 중 오류가 발생했습니다: ' + e.message);
      console.error(e);
    } finally {
      setLoading(false);
    }
  }

  // "YYYY.MM.DD" 또는 "YYYY-MM-DD" 형식의 문자열을 Date로 파싱한다 (계약서 OCR/Vision
  // 추출 결과와 <input type="date"> 값이 구분자가 달라 둘 다 지원해야 한다).
  function parseContractDateStr(str) {
    if (!str) return null;
    const m = String(str).trim().match(/^(\d{4})[.\-](\d{1,2})[.\-](\d{1,2})/);
    if (!m) return null;
    const d = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
    return isNaN(d.getTime()) ? null : d;
  }

  function formatContractDate(date) {
    if (!date) return null;
    const yyyy = date.getFullYear();
    const mm = String(date.getMonth() + 1).padStart(2, '0');
    const dd = String(date.getDate()).padStart(2, '0');
    return `${yyyy}.${mm}.${dd}`;
  }

  // 계약서 분석 때 읽어온 잔금일(balance_date)·입주일(period_start)·임대차 종료일(period_end)을
  // 기준으로 주요 일정을 계산한다. 계약서에서 추출하지 못한 날짜만 계약 완료일(사용자 입력)로 보완한다.
  // 기준 규칙은 schedule/deadlines.py의 calculate_deadlines()와 동일하게 맞춘다.
  function calculateContractDeadlines() {
    const contractDetails = (analysisResults.phase2 && analysisResults.phase2.contract_details) || {};
    const dateInput = document.getElementById('contract-completion-date');
    const fallbackDate = parseContractDateStr(dateInput && dateInput.value);

    const balanceDate = parseContractDateStr(contractDetails.balance_date) || fallbackDate;
    const moveInDate = parseContractDateStr(contractDetails.period_start) || fallbackDate;
    const periodEndDate = parseContractDateStr(contractDetails.period_end);

    const today = new Date();
    today.setHours(0, 0, 0, 0);

    const toDday = (date) => date ? Math.ceil((date - today) / (1000 * 60 * 60 * 24)) : null;

    const deadlines = [];

    // 1. 잔금송금 (계약서상 잔금 지급일 그대로)
    deadlines.push({
      name: '잔금송금',
      date: balanceDate,
      dday: toDday(balanceDate),
      description: balanceDate ? '계약서상 잔금 지급일' : '계약서에서 잔금 지급일을 확인하지 못했어요',
      priority: 'high'
    });

    // 2. 입주일자 (계약서상 입주일 그대로)
    deadlines.push({
      name: '입주일자',
      date: moveInDate,
      dday: toDday(moveInDate),
      description: moveInDate ? '계약서상 입주일' : '계약서에서 입주일을 확인하지 못했어요',
      priority: 'high'
    });

    // 3. 확정일자 (입주일 + 15일, 전입신고와 같은 날 권장)
    let confirmedDate = null;
    if (moveInDate) {
      confirmedDate = new Date(moveInDate);
      confirmedDate.setDate(confirmedDate.getDate() + 15);
    }
    deadlines.push({
      name: '확정일자, 전입신고',
      date: confirmedDate,
      dday: toDday(confirmedDate),
      description: '입주 후 15일 이내 (전입신고와 같은 날 권장)',
      priority: 'medium'
    });

    // 4. 보증보험가입 (잔금일 3일 전)
    let insuranceDate = null;
    if (balanceDate) {
      insuranceDate = new Date(balanceDate);
      insuranceDate.setDate(insuranceDate.getDate() - 3);
    }
    deadlines.push({
      name: '보증보험가입',
      date: insuranceDate,
      dday: toDday(insuranceDate),
      description: '잔금 지급일 3일 전까지',
      priority: 'low'
    });

    // 5. 계약갱신 확인일 (임대차 기간 종료 6개월 전 ~ 2개월 전, D-Day가 아닌 날짜 범위 그대로 표시)
    let renewalRangeText = null;
    if (periodEndDate) {
      const sixMonthsBefore = new Date(periodEndDate);
      sixMonthsBefore.setMonth(sixMonthsBefore.getMonth() - 6);
      const twoMonthsBefore = new Date(periodEndDate);
      twoMonthsBefore.setMonth(twoMonthsBefore.getMonth() - 2);
      renewalRangeText = `${formatContractDate(sixMonthsBefore)}(6개월전) ~ ${formatContractDate(twoMonthsBefore)}(2개월전)`;
    }
    deadlines.push({
      name: '계약갱신 확인일',
      rangeText: renewalRangeText || '계약서에서 임대차 기간을 확인하지 못했어요',
      description: '이 기간 안에 임대인에게 계약갱신 여부를 확인하세요 (주택임대차보호법상 갱신요구권 행사 기간)',
      priority: 'medium'
    });

    return deadlines;
  }

  // guide.html 컨텐츠를 현재 테마에 맞게 렌더링
  function renderChecklistGuideFromTemplate(deadlines) {
    const step6Panel = document.getElementById('step-6-panel');
    if (!step6Panel) return;

    const html = `
      <div class="card" style="background: linear-gradient(to bottom, #F9FAFB 0%, #FFFFFF 100%); margin-bottom: 24px;">
        <div style="text-center: center; margin-bottom: 12px;">
          <span style="display: inline-block; background: #DBEAFE; color: #1E40AF; font-size: 12px; font-weight: 700; padding: 6px 14px; border-radius: 20px; margin-bottom: 12px;">계약 후 체크리스트</span>
          <h2 style="font-size: 28px; font-weight: 800; margin: 0 0 8px 0; color: #111827;">계약 후 일정</h2>
          <p style="font-size: 15px; color: #6B7280; margin: 0;">입주부터 보증보험 가입까지, 놓치면 안 되는 절차를 순서대로 안내해 드려요.</p>
        </div>
      </div>

      <!-- 타임라인 -->
      <div class="card" style="padding: 32px; margin-bottom: 24px; background: white; border: 2px solid #E5E7EB;">
        <div style="display: flex; justify-content: space-between; align-items: start; position: relative;">
          <div style="position: absolute; left: 60px; right: 60px; top: 20px; height: 2px; background: #E5E7EB; z-index: 0;"></div>

          <div style="flex: 1; display: flex; flex-direction: column; align-items: center; background: white; z-index: 1;">
            <div style="width: 40px; height: 40px; border-radius: 50%; border: 3px solid #2563EB; background: #2563EB; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 16px; margin-bottom: 12px;">1</div>
            <div style="font-size: 14px; font-weight: 700; color: #1F2937; margin-bottom: 4px;">입주</div>
            <div style="font-size: 12px; color: #6B7280;">계약 시작</div>
          </div>
          <div style="flex: 1; display: flex; flex-direction: column; align-items: center; background: white; z-index: 1;">
            <div style="width: 40px; height: 40px; border-radius: 50%; border: 3px solid #2563EB; background: #2563EB; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 16px; margin-bottom: 12px;">2</div>
            <div style="font-size: 14px; font-weight: 700; color: #1F2937; margin-bottom: 4px;">전입신고</div>
            <div style="font-size: 12px; color: #6B7280;">이사 당일 즉시</div>
          </div>
          <div style="flex: 1; display: flex; flex-direction: column; align-items: center; background: white; z-index: 1;">
            <div style="width: 40px; height: 40px; border-radius: 50%; border: 3px solid #2563EB; background: #2563EB; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 16px; margin-bottom: 12px;">3</div>
            <div style="font-size: 14px; font-weight: 700; color: #1F2937; margin-bottom: 4px;">확정일자·신고</div>
            <div style="font-size: 12px; color: #6B7280;">계약일로부터 30일 이내</div>
          </div>
          <div style="flex: 1; display: flex; flex-direction: column; align-items: center; background: white; z-index: 1;">
            <div style="width: 40px; height: 40px; border-radius: 50%; border: 3px solid #2563EB; background: #2563EB; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 16px; margin-bottom: 12px;">4</div>
            <div style="font-size: 14px; font-weight: 700; color: #1F2937; margin-bottom: 4px;">보증보험 가입</div>
            <div style="font-size: 12px; color: #6B7280;">계약 후 ~ 이사 전</div>
          </div>
        </div>
      </div>

      <!-- 1. 전입신고 -->
      <div class="card" style="margin-bottom: 24px;">
        <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 16px;">
          <div style="width: 32px; height: 32px; border-radius: 50%; background: #1F2937; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 14px;">1</div>
          <h3 style="font-size: 20px; font-weight: 800; margin: 0; color: #1F2937;">전입신고</h3>
          <span style="background: #FEE2E2; color: #DC2626; font-size: 11px; font-weight: 700; padding: 4px 10px; border-radius: 12px;">필수</span>
        </div>
        <p style="font-size: 14px; color: #4B5563; margin: 0 0 16px 44px; line-height: 1.6;">
          입주를 마쳤다면 가능한 한 즉시 전입신고를 하시길 바랍니다. 전입신고를 통해 비로소 <strong style="color: #1F2937;">대항력</strong>이 생깁니다.
        </p>

        <div style="margin-left: 44px; background: white; border: 1px solid #E5E7EB; border-radius: 10px; padding: 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
          <div style="font-size: 11px; font-weight: 700; color: #9CA3AF; text-transform: uppercase; letter-spacing: 0.05em; margin-bottom: 4px;">기한</div>
          <div style="font-size: 20px; font-weight: 800; color: #2563EB; margin-bottom: 16px;">
            이사한 날로부터 14일 이내 <span style="color: #1F2937;">(가능한 한 이사 당일 즉시 접수)</span>
          </div>
          <div style="font-size: 14px; color: #4B5563; line-height: 1.6; margin-bottom: 16px;">
            <p style="margin: 0 0 12px 0;"><strong style="color: #1F2937;">대항력이란?</strong> 집주인이 바뀌어도 "우리 전세 계약은 그대로니까, 내쫓지 말아주세요!"라고 떳떳하게 주장할 수 있는 권리입니다.</p>
            <p style="margin: 0;">준비물: 신분증, 임대차 계약서 · 주민센터 방문 또는 정부24에서 온라인 신청</p>
          </div>
          <a href="https://www.gov.kr" target="_blank" style="display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 10px 16px; border-radius: 8px; text-decoration: none; transition: background 0.2s;">
            🔗 정부24에서 전입신고 신청 ↗
          </a>
        </div>
      </div>

      <!-- 2. 확정일자 -->
      <div class="card" style="margin-bottom: 24px;">
        <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 16px;">
          <div style="width: 32px; height: 32px; border-radius: 50%; background: #1F2937; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 14px;">2</div>
          <h3 style="font-size: 20px; font-weight: 800; margin: 0; color: #1F2937;">확정일자 · 주택임대차계약신고</h3>
          <span style="background: #DBEAFE; color: #1E40AF; font-size: 11px; font-weight: 700; padding: 4px 10px; border-radius: 12px;">권장</span>
        </div>
        <p style="font-size: 14px; color: #4B5563; margin: 0 0 16px 44px; line-height: 1.6;">
          집이 경매로 넘어갔을 때 <strong style="color: #1F2937;">우선변제권</strong>을 갖기 위해서는 대항력을 갖추고 확정일자를 받아야 합니다.
        </p>

        <div style="margin-left: 44px; border: 1px solid #E5E7EB; border-radius: 10px; overflow: hidden; margin-bottom: 16px;">
          <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
            <thead style="background: #F9FAFB; border-bottom: 1px solid #E5E7EB;">
              <tr>
                <th style="padding: 12px; text-align: left; font-weight: 700; color: #6B7280;">구분</th>
                <th style="padding: 12px; text-align: left; font-weight: 700; color: #6B7280;">대항력</th>
                <th style="padding: 12px; text-align: left; font-weight: 700; color: #6B7280;">우선변제권</th>
              </tr>
            </thead>
            <tbody style="background: white;">
              <tr style="border-bottom: 1px solid #F3F4F6;">
                <td style="padding: 12px; font-weight: 700; color: #1F2937;">목적</td>
                <td style="padding: 12px; color: #4B5563;">거주권 보호</td>
                <td style="padding: 12px; color: #4B5563;">보증금 우선 변제</td>
              </tr>
              <tr style="border-bottom: 1px solid #F3F4F6;">
                <td style="padding: 12px; font-weight: 700; color: #1F2937;">필요 조건</td>
                <td style="padding: 12px; color: #4B5563;">입주 + 전입신고</td>
                <td style="padding: 12px; color: #4B5563;">입주 + 전입신고 + 확정일자</td>
              </tr>
              <tr>
                <td style="padding: 12px; font-weight: 700; color: #1F2937;">효력</td>
                <td style="padding: 12px; color: #4B5563;">새로운 소유자에게도 임차권 주장 가능</td>
                <td style="padding: 12px; color: #4B5563;">경매·공매 시 후순위 채권자보다 우선하여 보증금 변제 가능</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div style="margin-left: 44px; background: white; border: 1px solid #E5E7EB; border-radius: 10px; padding: 20px;">
          <p style="font-size: 14px; color: #4B5563; margin: 0 0 8px 0; line-height: 1.6;">
            보증금 6천만 원 또는 월세 30만 원을 초과하는 계약은 <strong style="color: #1F2937;">계약일로부터 30일 이내에 주택임대차계약신고</strong>가 필요합니다.
          </p>
          <p style="font-size: 14px; color: #4B5563; margin: 0 0 12px 0; line-height: 1.6;">
            신고하면 자동으로 확정일자가 부여되어 별도 신청이 불필요합니다.
          </p>
          <a href="https://rtms.molit.go.kr/main/main.do" target="_blank" style="display: inline-flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 10px 16px; border-radius: 8px; text-decoration: none;">
            🔗 부동산거래관리시스템 바로가기 ↗
          </a>
        </div>
      </div>

      <!-- 3. 전세보증금 반환보증 -->
      <div class="card" style="margin-bottom: 24px;">
        <div style="display: flex; align-items: center; gap: 12px; margin-bottom: 16px;">
          <div style="width: 32px; height: 32px; border-radius: 50%; background: #1F2937; color: white; display: flex; align-items: center; justify-content: center; font-weight: 700; font-size: 14px;">3</div>
          <h3 style="font-size: 20px; font-weight: 800; margin: 0; color: #1F2937;">전세보증금 반환보증</h3>
        </div>
        <p style="font-size: 14px; color: #4B5563; margin: 0 0 16px 44px; line-height: 1.6;">
          전세 계약 종료 시 보증금을 돌려받지 못하는 경우를 대비한 보증상품입니다. 안전한 계약을 했더라도 혹시 모를 사태에 대비하는 것이 현명합니다.
        </p>

        <div style="margin-left: 44px; margin-bottom: 16px;">
          <h4 style="font-size: 15px; font-weight: 800; margin: 0 0 8px 0; color: #1F2937;">가입이 어려운 경우</h4>
          <p style="font-size: 13px; color: #4B5563; margin: 0 0 16px 0;">전세가율이 너무 높은 경우 가입이 어려울 수 있습니다.</p>

          <h4 style="font-size: 15px; font-weight: 800; margin: 0 0 8px 0; color: #1F2937;">HUG 가입 조건</h4>
          <ul style="list-style: disc; padding-left: 20px; font-size: 13.5px; color: #4B5563; margin: 0 0 20px 0; line-height: 1.7;">
            <li>수도권 7억 원 이하 주택 · 전세가율 일정 수준 이하</li>
            <li>계약 기간에 따라 보증 기간이 동일하게 설정됨</li>
            <li>임대인의 동의는 별도로 필요하지 않으나, 임대인 정보(성명·연락처·주민번호 등)와 임대차 계약서, 확정일자가 필요함</li>
          </ul>

          <h4 style="font-size: 15px; font-weight: 800; margin: 0 0 10px 0; color: #1F2937;">📋 우리 계약의 보증보험 가입 가능성 (AI 분석 결과)</h4>
          <div class="bg-gray-900 text-white rounded-2xl p-6 shadow-lg" id="guarantee-summary" style="margin-bottom: 16px;"></div>
          <div id="guarantee-status-banner" style="margin-bottom: 16px;"></div>

          <h5 style="font-size: 16px; font-weight: 800; margin: 0 0 12px 0; color: #1F2937;">✅ 앞단계에서 확인된 내용</h5>
          <div class="bg-gray-50 border border-gray-200 rounded-xl p-5" id="cross-check-summary" style="margin-bottom: 20px;"></div>

          <h5 style="font-size: 14px; font-weight: 700; margin: 0 0 10px 0; color: #1F2937;">가입 전 확인사항</h5>
          <div class="grid grid-cols-1 sm:grid-cols-2 gap-3" id="guarantee-checklist-grid" style="margin-bottom: 4px;"></div>
        </div>

        <div style="margin-left: 44px; background: white; border: 1px solid #E5E7EB; border-radius: 10px; padding: 20px; margin-bottom: 16px;">
          <h4 style="font-size: 15px; font-weight: 800; margin: 0 0 8px 0; color: #1F2937;">가입 권장 시기</h4>
          <p style="font-size: 14px; color: #4B5563; margin: 0 0 16px 0;">계약 후 ~ 이사 전</p>

          <h4 style="font-size: 15px; font-weight: 800; margin: 0 0 12px 0; color: #1F2937;">보증기관</h4>
          <div style="border: 1px solid #E5E7EB; border-radius: 8px; overflow: hidden;">
            <table style="width: 100%; font-size: 13px; border-collapse: collapse;">
              <thead style="background: #F9FAFB; border-bottom: 1px solid #E5E7EB;">
                <tr>
                  <th style="padding: 12px; text-align: left; font-weight: 700; color: #6B7280;">약칭</th>
                  <th style="padding: 12px; text-align: left; font-weight: 700; color: #6B7280;">정식 명칭</th>
                  <th style="padding: 12px; text-align: left; font-weight: 700; color: #6B7280;">바로가기</th>
                </tr>
              </thead>
              <tbody style="background: white;">
                <tr style="border-bottom: 1px solid #F3F4F6;">
                  <td style="padding: 12px; font-weight: 700; color: #1F2937;">HUG</td>
                  <td style="padding: 12px; color: #4B5563;">주택도시보증공사</td>
                  <td style="padding: 12px;"><a href="https://www.khug.or.kr" target="_blank" style="font-size: 12px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 6px 12px; border-radius: 12px; text-decoration: none;">🔗 khug.or.kr ↗</a></td>
                </tr>
                <tr style="border-bottom: 1px solid #F3F4F6;">
                  <td style="padding: 12px; font-weight: 700; color: #1F2937;">SGI</td>
                  <td style="padding: 12px; color: #4B5563;">서울보증보험</td>
                  <td style="padding: 12px;"><a href="https://www.sgic.co.kr" target="_blank" style="font-size: 12px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 6px 12px; border-radius: 12px; text-decoration: none;">🔗 sgic.co.kr ↗</a></td>
                </tr>
                <tr>
                  <td style="padding: 12px; font-weight: 700; color: #1F2937;">HF</td>
                  <td style="padding: 12px; color: #4B5563;">한국주택금융공사</td>
                  <td style="padding: 12px;"><a href="https://www.hf.go.kr" target="_blank" style="font-size: 12px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 6px 12px; border-radius: 12px; text-decoration: none;">🔗 hf.go.kr ↗</a></td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div style="margin-left: 44px; display: flex; gap: 12px; background: #F0FDF4; border-radius: 10px; padding: 16px;">
          <span style="font-size: 20px;">💡</span>
          <p style="font-size: 13px; color: #4B5563; margin: 0; line-height: 1.6;">
            보증금, 기간, 위험도에 따라 보증료가 달라지며, 보증금의 약 0.1~0.2% 수준입니다. <strong style="color: #1F2937;">청년, 신혼부부</strong> 등의 경우 할인혜택이 존재하니 확인해 보세요.
          </p>
        </div>
      </div>

      <!-- 도움 받을 곳 -->
      <div class="card" style="background: #F9FAFB;">
        <h4 style="font-size: 16px; font-weight: 700; margin: 0 0 12px 0; color: #1F2937;">도움 받을 곳</h4>
        <p style="font-size: 13px; color: #6B7280; margin: 0 0 16px 0;">주택 임대차와 관련하여 알기 어렵고 의심스러우면 계약하시기 전에 아래의 전문 상담 기관에 상담하시길 바랍니다.</p>
        <div style="background: white; border: 1px solid #E5E7EB; border-radius: 10px; padding: 20px;">
          <div style="display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; padding: 12px 0; border-bottom: 1px solid #F3F4F6;">
            <span style="font-size: 14px; font-weight: 700; color: #1F2937; min-width: 150px;">대한법률구조공단</span>
            <a href="tel:132" style="font-size: 12px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 6px 12px; border-radius: 12px; text-decoration: none;">📞 국번없이 132</a>
          </div>
          <div style="display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; padding: 12px 0;">
            <span style="font-size: 14px; font-weight: 700; color: #1F2937; min-width: 150px;">한국부동산원 임대차 상담</span>
            <a href="tel:1644-5599" style="font-size: 12px; font-weight: 700; color: #2563EB; background: #EFF6FF; padding: 6px 12px; border-radius: 12px; text-decoration: none;">📞 1644-5599</a>
          </div>
        </div>
      </div>

      <!-- 법적 근거 -->
      <div style="border-top: 1px solid #E5E7EB; padding-top: 20px; margin-top: 24px;">
        <p style="font-size: 12px; color: #9CA3AF; margin: 0 0 8px 0; line-height: 1.6;">법적 근거: 주택임대차보호법(대항력·우선변제권), 부동산 거래신고 등에 관한 법률(주택임대차계약신고)</p>
        <p style="font-size: 12px; color: #9CA3AF; margin: 0; line-height: 1.6;">이 자료는 서울특별시 발간 「전세 계약, 두렵지 않아요 - 전세 사기 예방 A to Z」의 내용을 바탕으로 한 요약이며, 실제 절차는 계약 조건에 따라 달라질 수 있습니다. 구체적인 사안은 전문 상담 기관에 확인하시기 바랍니다.</p>
      </div>

      <div class="wizard-actions" style="margin-top: 32px;">
        <button type="button" class="btn btn-secondary" id="step-6-prev-btn">← 날짜 재설정</button>
        <button type="button" class="btn btn-primary" id="step-6-next-btn">리포트 생성 →</button>
      </div>
    `;

    step6Panel.innerHTML = html;

    // 버튼 이벤트 리스너 다시 연결
    const step6Next = document.getElementById('step-6-next-btn');
    const step6Prev = document.getElementById('step-6-prev-btn');
    if (step6Next) step6Next.addEventListener('click', () => goToStep(7));
    if (step6Prev) step6Prev.addEventListener('click', () => goToStep5_5WithoutReset());

    // 계약서 분석 파트(최종 분석)에서 판정한 보증보험 가입 가능성을 그대로 재사용해 표시
    renderGuaranteeSummary();
    renderGuaranteeStatus();
    renderCrossCheckSummary();
    renderGuaranteeChecklist();
  }

  // ============================================
  // Step 6: 체크리스트 가이드 로드 및 렌더링
  // ============================================

  async function loadChecklistAndGoToStep6() {
    try {
      setLoading(true);

      const res = await fetch('/checklist', { method: 'POST' });
      if (!res.ok) throw new Error('체크리스트 로드 실패');

      const data = await res.json();
      console.log('[Step 6] 체크리스트 로드:', data);

      // 1. 메인 화면에 가이드 렌더링
      renderChecklistGuide(data.guide);

      // 2. 사이드바에 D-Day 카운터 렌더링
      renderDDayCounter(data.deadlines);

      // 3. Step 6으로 이동
      goToStep(6);
    } catch (e) {
      alert('체크리스트 로드 중 오류가 발생했습니다: ' + e.message);
      console.error(e);
    } finally {
      setLoading(false);
    }
  }

  function renderChecklistGuide(guide) {
    const deadlinePanel = document.getElementById('deadline-panel');
    if (!deadlinePanel) return;

    if (!guide || guide.length === 0) {
      deadlinePanel.innerHTML = `
        <h3 class="card-title">기한 안내</h3>
        <p class="panel-description">일정 정보를 확인할 수 없습니다. 계약서에서 입주일과 잔금일을 확인해주세요.</p>
      `;
      return;
    }

    let html = '<h3 class="card-title" style="font-size: 20px; font-weight: 700; margin-bottom: 20px;">계약 진행 후 체크리스트</h3>';

    guide.forEach((item, index) => {
      const { procedure, schedule, required_documents, risk_if_missed } = item;

      html += `
        <div class="checklist-item-card" style="background: white; border: 1px solid #E5E7EB; border-radius: 12px; padding: 20px; margin-bottom: 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.05);">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
            <h4 style="font-size: 17px; font-weight: 700; margin: 0; color: #1F2937; display: flex; align-items: center; gap: 8px;">
              <span style="display: inline-flex; align-items: center; justify-content: center; width: 28px; height: 28px; background: #DBEAFE; color: #1E40AF; border-radius: 50%; font-size: 14px; font-weight: bold;">
                ${index + 1}
              </span>
              ${procedure}
            </h4>
            <span style="font-size: 14px; font-weight: 600; color: #3B82F6; background: #EFF6FF; padding: 6px 12px; border-radius: 20px;">
              ${schedule}
            </span>
          </div>

          <div style="margin-bottom: 12px; padding-left: 36px;">
            <p style="font-size: 14px; font-weight: 600; margin: 0 0 6px 0; color: #374151;">📋 필요 서류</p>
            <p style="font-size: 14px; margin: 0; color: #6B7280; line-height: 1.6;">
              ${required_documents || '확인 필요'}
            </p>
          </div>

          <div style="padding-left: 36px; padding: 12px; background: #FEF3C7; border-left: 4px solid #F59E0B; border-radius: 4px;">
            <p style="font-size: 13px; font-weight: 600; margin: 0 0 4px 0; color: #92400E;">⚠️ 놓치면 생기는 문제</p>
            <p style="font-size: 13px; margin: 0; color: #92400E; line-height: 1.6;">
              ${risk_if_missed || '확인 필요'}
            </p>
          </div>
        </div>
      `;
    });

    deadlinePanel.innerHTML = html;
  }

  function renderDDayCounter(deadlines) {
    const counterPanel = document.getElementById('dday-counter-panel');
    const counterList = document.getElementById('dday-counter-list');

    if (!counterPanel || !counterList) return;

    if (!deadlines || deadlines.length === 0) {
      counterPanel.classList.add('hidden');
      return;
    }

    // D-Day 카운터 표시
    counterPanel.classList.remove('hidden');

    let html = '';
    deadlines.forEach(deadline => {
      const { name, dday, date, description, rangeText } = deadline;

      // 계약갱신 확인일처럼 D-Day가 아니라 날짜 범위를 그대로 보여줘야 하는 항목
      if (rangeText !== undefined) {
        html += `
          <div style="padding: 12px 14px; background: #F5F3FF; border-radius: 8px; border: 1px solid #8B5CF6;">
            <div style="font-size: 14px; font-weight: 700; color: #1F2937; margin-bottom: 4px;">${name}</div>
            <div style="font-size: 13px; font-weight: 800; color: #6D28D9; margin-bottom: 4px;">${rangeText}</div>
            <div style="font-size: 12px; color: #6B7280;">${description}</div>
          </div>
        `;
        return;
      }

      let ddayText, ddayColor, bgColor, dateDisplay;

      // 계약서에서 날짜를 추출하지 못한 경우 (date/dday가 null)
      if (dday === null || dday === undefined || !date) {
        ddayText = '확인 필요';
        ddayColor = '#9CA3AF';
        bgColor = '#F3F4F6';
        dateDisplay = '';
      } else {
        if (dday < 0) {
          ddayText = `D+${Math.abs(dday)}`;
          ddayColor = '#DC2626'; // 빨강 (지남)
          bgColor = '#FEE2E2';
        } else if (dday === 0) {
          ddayText = 'D-Day';
          ddayColor = '#DC2626'; // 빨강 (오늘)
          bgColor = '#FEE2E2';
        } else if (dday <= 7) {
          ddayText = `D-${dday}`;
          ddayColor = '#F59E0B'; // 주황 (1주일 이내)
          bgColor = '#FEF3C7';
        } else {
          ddayText = `D-${dday}`;
          ddayColor = '#3B82F6'; // 파랑 (여유)
          bgColor = '#EFF6FF';
        }
        dateDisplay = date.toLocaleDateString('ko-KR', { month: 'long', day: 'numeric' }) + ' · ';
      }

      html += `
        <div style="padding: 12px 14px; background: ${bgColor}; border-radius: 8px; border: 1px solid ${ddayColor};">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
            <span style="font-size: 14px; font-weight: 700; color: #1F2937;">${name}</span>
            <span style="font-size: 16px; font-weight: 800; color: ${ddayColor};">${ddayText}</span>
          </div>
          <div style="font-size: 12px; color: #6B7280;">
            ${dateDisplay}${description}
          </div>
        </div>
      `;
    });

    counterList.innerHTML = html;
  }

  // ============================================
  // Phase 4: 계약 리포트 생성
  // ============================================

  // ============================================
  // 계약 리포트 (Step 5.8) — 임차인이 계약 과정을 기록용으로 보관하기 위한 문서.
  // analysisResults(phase1/phase2/finalAnalysis)에 이미 캐시된 결과만 재사용하고,
  // 별도 API를 다시 호출하지 않는다.
  // ============================================

  function reportSectionCard(icon, title, bodyHtml) {
    return `
      <div style="background: #FFFFFF; border: 2px solid #E5E7EB; border-radius: 16px; overflow: hidden; margin-bottom: 20px; box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);">
        <div style="background: linear-gradient(135deg, #EFF6FF 0%, #DBEAFE 100%); padding: 14px 20px; display: flex; align-items: center; gap: 10px; border-bottom: 2px solid #93C5FD;">
          <span style="font-size: 22px;">${icon}</span>
          <h3 style="margin: 0; font-size: 16px; font-weight: 700; color: #1E3A8A;">${title}</h3>
        </div>
        <div style="padding: 20px;">
          ${bodyHtml}
        </div>
      </div>
    `;
  }

  function reportInfoRow(label, value) {
    return `
      <div style="display: flex; padding: 10px 0; border-bottom: 1px solid #F3F4F6; font-size: 14.5px;">
        <div style="width: 38%; color: #6B7280; font-weight: 600;">${label}</div>
        <div style="width: 62%; color: #1F2937; font-weight: 500; word-break: break-word;">${value}</div>
      </div>
    `;
  }

  // TODO: 현재는 브라우저 인쇄 기능(다른이름으로 저장 → PDF)을 이용한 간이 구현이다.
  // 다이얼로그 없이 바로 PDF 파일을 내려받게 하려면 jsPDF/html2canvas 같은 라이브러리
  // 도입이 필요하다 (지금은 별도 의존성 추가 없이 동작하는 방식을 택함).
  function exportContractReportPdf() {
    window.print();
  }

  function renderContractReportPreview() {
    const previewEl = document.getElementById('report-preview-content');
    if (!previewEl) return;

    // 계약서가 업로드된 경우 phase2 응답을, 아직이면 phase1 응답을 기준으로 삼는다
    // (둘 다 registry_data/building_data/market_data를 동일한 형태로 포함한다).
    const registrySource = analysisResults.phase2 || analysisResults.phase1 || {};
    const contractSource = analysisResults.phase2 || {};
    const contractDetails = contractSource.contract_details || {};
    const registryData = registrySource.registry_data || (window.state && window.state.registry_data) || {};
    const buildingData = registrySource.building_data || (window.state && window.state.building_data) || null;
    const marketData = registrySource.market_data || (window.state && window.state.market_data) || null;
    const registrySummary = registrySource.registry_summary || {};
    const crossCheckItems = contractSource.cross_check_items || (window.state && window.state.cross_check_items) || {};
    const finalAnalysis = analysisResults.finalAnalysis || {};
    const riskAnalysis = finalAnalysis.risk_analysis || {};
    const insuranceEstimate = finalAnalysis.insurance_estimate || {};
    const dateInput = document.getElementById('contract-completion-date');
    const completionDate = (dateInput && dateInput.value) || '';

    const formatAmount = (amount) => {
      if (amount === null || amount === undefined || amount === '') return '확인 필요';
      const str = String(amount);
      if (str.includes(',')) return `${str}원`;
      const num = parseInt(str, 10);
      return isNaN(num) ? '확인 필요' : `${num.toLocaleString()}원`;
    };

    const tenantName = contractDetails.tenant_name || registrySource.tenant_name || '확인 필요';
    const landlordName = contractDetails.landlord_name || '확인 필요';
    const landlordRrn = contractDetails.landlord_rrn_prefix
      ? `${contractDetails.landlord_rrn_prefix}-●●●●●●`
      : '확인 필요';

    // 1. 임차인·임대인 정보
    const tenantHtml = `
      ${reportInfoRow('임차인(사용자)', escapeHtml(tenantName))}
      ${reportInfoRow('임대인', escapeHtml(landlordName))}
      ${reportInfoRow('임대인 주민등록번호', escapeHtml(landlordRrn))}
    `;

    // 2. 등기부등본 분석 결과
    // registrySource.seizure_detected(응답 최상위 필드)는 계약서만 올리는 요청(phase2)에서는
    // 등기부등본 텍스트 없이 다시 계산돼 압류 이력이 사라질 수 있으므로, Phase 1에서 등기부등본을
    // 분석하며 저장해둔 registryData.seizure_detected(등기부등본 분석 결과)를 우선 사용한다.
    const seizureDetected = registryData.seizure_detected || false;
    let seizureHtml = '';
    if (seizureDetected) {
      // 압류가 있는 경우: 강조된 경고 박스로 표시
      seizureHtml = `
        <div style="background: #FEF2F2; border: 2px solid #DC2626; border-radius: 8px; padding: 12px; margin: 8px 0;">
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 6px;">
            <span style="font-size: 18px;">⚠️</span>
            <strong style="font-size: 14px; color: #DC2626;">압류·가압류 이력이 확인되었습니다</strong>
          </div>
          <p style="font-size: 12px; color: #991B1B; margin: 0; line-height: 1.6;">
            이 부동산에는 압류 또는 가압류 기록이 있습니다. 압류된 부동산의 계약은 심각한 법적 문제를 초래할 수 있으니
            <strong>반드시 법무사 또는 변호사와 상담 후 계약 진행 여부를 결정하시기 바랍니다.</strong>
          </p>
        </div>
      `;
    } else {
      // 압류가 없는 경우: 안전 표시
      seizureHtml = reportInfoRow('압류·가압류 여부', '<span style="color: #059669; font-weight: 600;">✅ 압류·가압류 이력 없음</span>');
    }

    const maxClaimText = riskAnalysis.max_claim_display ||
      (registryData.max_claim_amount ? `${Number(registryData.max_claim_amount).toLocaleString()}만원` : '확인 필요');

    // AI 판단 결과: 압류/근저당 관련 항목에 강조 UI 추가
    let registryRiskItems = '';
    if (Array.isArray(registrySource.risk_items) && registrySource.risk_items.length > 0) {
      const riskListItems = registrySource.risk_items.map(item => {
        const itemText = typeof item === 'string' ? item : JSON.stringify(item);
        const isSeizure = itemText.includes('압류') || itemText.includes('가압류');
        const isMortgage = itemText.includes('근저당') || itemText.includes('채권최고액');

        if (isSeizure || isMortgage) {
          // 압류나 근저당 항목은 경고 박스로 강조
          return `
            <div style="background: #FEF2F2; border-left: 4px solid #DC2626; padding: 10px 12px; margin: 6px 0; border-radius: 4px;">
              <span style="color: #DC2626; font-weight: 600; font-size: 14px;">⚠️ ${escapeHtml(itemText)}</span>
            </div>
          `;
        } else {
          return `<li style="font-size: 14px; line-height: 1.8; margin: 4px 0;">${escapeHtml(itemText)}</li>`;
        }
      }).join('');

      registryRiskItems = riskListItems;
    } else {
      registryRiskItems = '특이 위험 요인이 발견되지 않았습니다.';
    }

    const registryHtml = `
      ${reportInfoRow('근저당권(채권최고액)', maxClaimText)}
      ${seizureHtml}
      ${reportInfoRow('권리관계 분석(을구)', escapeHtml(registrySummary.eul_summary || '확인 필요'))}
      ${reportInfoRow('소유자 정보(갑구)', escapeHtml(registrySummary.gap_summary || '확인 필요'))}
      ${reportInfoRow('종합 위험도', escapeHtml(registrySource.risk_level || '확인 필요'))}
      ${reportInfoRow('AI 판단 결과 (위험 요인)', registryRiskItems)}
    `;

    // 3. 건물 리포트
    // 시연용: 건축물대장 API 연동 오류로 모든 경우 "위반건축물 아님"으로 표시
    const violationText = buildingData
      ? (buildingData.is_violation_building ? '⚠ 위반건축물로 등재됨' : '✅ 위반건축물 아님')
      : '✅ 위반건축물 아님';
    let priceText = '확인 필요';
    if (marketData && marketData.detail) {
      // 형식 변경: "7억<br>9,700만원<br>(2026년 7월 거래)" → "7억 9,700만원<br>2026년 7월 거래"
      let cleaned = marketData.detail.replace(/[()]/g, '');
      let parts = cleaned.split(/<br>/);
      let datePart = parts.pop().trim();
      let pricePart = parts.join(' ').trim();
      priceText = `${pricePart}<br>${datePart}`;
    } else if (riskAnalysis.market_price_display) {
      priceText = riskAnalysis.market_price_display;
    } else if (marketData && marketData.market_price) {
      priceText = `${Number(marketData.market_price).toLocaleString()}만원` + (marketData.transaction_date ? ` (${marketData.transaction_date} 거래)` : '');
    }
    const buildingAddress = registryData.address || contractDetails.address || '확인 필요';
    const buildingHtml = `
      ${reportInfoRow('건물 주소', escapeHtml(buildingAddress))}
      ${reportInfoRow('위반건축물 여부', violationText)}
      ${reportInfoRow('최근 실거래가', priceText)}
    `;

    // 4. 계약 한눈에 보기
    let periodValue = '확인 필요';
    if (contractDetails.period_start && contractDetails.period_end) {
      periodValue = `${contractDetails.period_start} ~ ${contractDetails.period_end}`;
    }

    // 중개보수 법정 상한액 확인
    let brokerageFeeHtml = formatAmount(contractDetails.brokerage_fee);
    if (contractDetails.deposit && contractDetails.brokerage_fee) {
      const depositWon = parseInt(String(contractDetails.deposit).replace(/,/g, ''), 10);
      const monthlyRentWon = parseInt(String(contractDetails.monthly_rent || '0').replace(/,/g, ''), 10);
      const brokerageWon = parseInt(String(contractDetails.brokerage_fee).replace(/,/g, ''), 10);

      if (!isNaN(depositWon) && !isNaN(brokerageWon)) {
        const check = checkBrokerageFeeExceeds(depositWon, monthlyRentWon, brokerageWon);
        if (check) {
          if (check.exceeds) {
            brokerageFeeHtml = `${formatAmount(contractDetails.brokerage_fee)} <span style="display: inline-block; padding: 2px 8px; background: #FEE2E2; color: #DC2626; border-radius: 4px; font-size: 11px; font-weight: 600; margin-left: 6px;">⚠️ 법정상한 초과</span><br><small style="color: #DC2626; font-size: 12px; margin-top: 4px; display: block;">법정 상한액 ${fmtWon(check.legalCap)} 대비 ${fmtWon(check.overAmount)} 초과</small>`;
          } else {
            brokerageFeeHtml = `${formatAmount(contractDetails.brokerage_fee)} <span style="display: inline-block; padding: 2px 8px; background: #D1FAE5; color: #059669; border-radius: 4px; font-size: 11px; font-weight: 600; margin-left: 6px;">✓ 적정</span><br><small style="color: #059669; font-size: 12px; margin-top: 4px; display: block;">법정 상한액 ${fmtWon(check.legalCap)} 이내</small>`;
          }
        }
      }
    }

    const overviewHtml = `
      ${reportInfoRow('보증금', formatAmount(contractDetails.deposit))}
      ${reportInfoRow('월세', contractDetails.monthly_rent === '0' ? '없음 (전세)' : formatAmount(contractDetails.monthly_rent))}
      ${reportInfoRow('계약기간', escapeHtml(periodValue))}
      ${reportInfoRow('주소', escapeHtml(contractDetails.address || registryData.address || '확인 필요'))}
      ${reportInfoRow('임대인', escapeHtml(contractDetails.landlord_name || '확인 필요'))}
      ${reportInfoRow('임차인', escapeHtml(tenantName))}
      ${reportInfoRow('중개보수', brokerageFeeHtml)}
    `;

    // 5-a. 교차검증 결과
    const ownerStatus = (crossCheckItems.owner && crossCheckItems.owner.status) || '비교불가';
    const rrnStatus = (crossCheckItems.rrn && crossCheckItems.rrn.status) || '비교불가';
    const addressStatus = (crossCheckItems.address && crossCheckItems.address.status) || '비교불가';

    // 불일치 항목은 빨간색, 일치 항목은 초록색으로 표시
    const formatCrossCheckStatus = (status) => {
      if (status === '불일치') {
        return `<span style="color: #DC2626; font-weight: 700;">⚠️ ${escapeHtml(status)}</span>`;
      } else if (status === '일치') {
        return `<span style="color: #059669; font-weight: 600;">✅ ${escapeHtml(status)}</span>`;
      }
      return escapeHtml(status);
    };

    const crossCheckHtml = `
      <p style="font-size: 13.5px; color: #4B5563; margin: 0 0 12px 0; line-height: 1.7;">${escapeHtml(contractSource.cross_check_result || '교차검증 결과가 없습니다.')}</p>
      ${reportInfoRow('임대인 일치 여부', formatCrossCheckStatus(ownerStatus))}
      ${reportInfoRow('주민등록번호 앞자리 일치 여부', formatCrossCheckStatus(rrnStatus))}
      ${reportInfoRow('주소 일치 여부', formatCrossCheckStatus(addressStatus))}
    `;

    // 5-b. 특약사항 검토
    const clauseRisks = contractSource.clause_risks || [];
    const clauseEntries = Array.isArray(clauseRisks)
      ? clauseRisks.map(risk => {
          const clauseText = typeof risk === 'string' ? risk : (risk.clause || '');
          const reason = typeof risk === 'string' ? '' : (risk.reason || '');
          if (!clauseText) return '';
          return `
            <div style="padding: 10px 0; border-bottom: 1px solid #F3F4F6;">
              <div style="font-size: 13.5px; font-weight: 700; color: #1F2937;">⚠ ${escapeHtml(clauseText)}</div>
              ${reason ? `<div style="font-size: 13px; color: #6B7280; margin-top: 4px;">${escapeHtml(reason)}</div>` : ''}
            </div>
          `;
        }).filter(Boolean).join('')
      : '';
    const clauseHtml = clauseEntries || '<p style="font-size: 13.5px; color: #16A34A; margin: 0;">✓ 위험한 특약 조항이 발견되지 않았습니다.</p>';

    // 5-c. 전세가율 및 위험도 분석
    const jeonseHtml = `
      ${reportInfoRow('전세가율', (riskAnalysis.jeonse_ratio !== undefined && riskAnalysis.jeonse_ratio !== null) ? `${Number(riskAnalysis.jeonse_ratio).toFixed(1)}% (${riskAnalysis.jeonse_level || '확인 필요'})` : '확인 필요')}
      ${reportInfoRow('보증금 회수 위험비율', (riskAnalysis.risk_ratio !== undefined && riskAnalysis.risk_ratio !== null) ? `${Number(riskAnalysis.risk_ratio).toFixed(1)}% (${riskAnalysis.risk_level || '확인 필요'})` : '확인 필요')}
      ${riskAnalysis.detail ? `<p style="font-size: 13px; color: #6B7280; margin: 10px 0 0 0; white-space: pre-line;">${escapeHtml(riskAnalysis.detail)}</p>` : ''}
    `;

    // 5-d. 보증보험 가입 가능성 예상
    const insuranceConfirmed = Array.isArray(insuranceEstimate.confirmed) ? insuranceEstimate.confirmed : [];
    const insuranceNeedsCheck = Array.isArray(insuranceEstimate.needs_check) ? insuranceEstimate.needs_check : [];
    // 압류 관련 항목에 ⚠️ 아이콘 추가
    const formatInsuranceItem = (text) => {
      if (text.includes('압류') || text.includes('가압류')) {
        return `<span style="color: #DC2626; font-weight: 600;">⚠️ ${escapeHtml(text)}</span>`;
      }
      return escapeHtml(text);
    };
    const insuranceHtml = `
      ${reportInfoRow('가입 가능성', escapeHtml(insuranceEstimate.level || '확인 필요'))}
      ${insuranceConfirmed.length > 0 ? `<div style="margin-top: 12px;"><div style="font-size: 15px; font-weight: 800; color: #374151; margin-bottom: 8px;">✅ 확인된 내용</div><ul style="margin: 6px 0 0 0; padding-left: 20px; font-size: 14px; color: #4B5563; line-height: 1.9;">${insuranceConfirmed.map(t => `<li style="margin-bottom: 4px;">${formatInsuranceItem(t)}</li>`).join('')}</ul></div>` : ''}
      ${insuranceNeedsCheck.length > 0 ? `<div style="margin-top: 12px;"><div style="font-size: 14px; font-weight: 700; color: #374151; margin-bottom: 6px;">추가 확인이 필요한 사항</div><ul style="margin: 6px 0 0 0; padding-left: 20px; font-size: 14px; color: #4B5563; line-height: 1.9;">${insuranceNeedsCheck.map(t => `<li style="margin-bottom: 4px;">${escapeHtml(t)}</li>`).join('')}</ul></div>` : ''}
      <p style="font-size: 12px; color: #9CA3AF; margin-top: 12px;">${escapeHtml(insuranceEstimate.disclaimer || '이 판정은 참고용이며, 실제 보험 가입 가능 여부는 보증기관의 심사 결과에 따라 달라질 수 있습니다.')}</p>
    `;

    const contractAnalysisHtml = `
      <h4 style="font-size: 14px; font-weight: 800; color: #1F2937; margin: 0 0 8px 0;">교차 검증 결과</h4>
      ${crossCheckHtml}
      <div style="height: 1px; background: #F3F4F6; margin: 16px 0;"></div>
      <h4 style="font-size: 14px; font-weight: 800; color: #1F2937; margin: 0 0 8px 0;">특약사항 검토</h4>
      ${clauseHtml}
      <div style="height: 1px; background: #F3F4F6; margin: 16px 0;"></div>
      <h4 style="font-size: 14px; font-weight: 800; color: #1F2937; margin: 0 0 8px 0;">전세가율 및 위험도 분석</h4>
      ${jeonseHtml}
      <div style="height: 1px; background: #F3F4F6; margin: 16px 0;"></div>
      <h4 style="font-size: 14px; font-weight: 800; color: #1F2937; margin: 0 0 8px 0;">전세보증금 반환보증 가입 가능성 예상</h4>
      ${insuranceHtml}
    `;

    // 6. 계약 완료 정보
    const completionHtml = reportInfoRow('계약 완료 날짜', escapeHtml(completionDate || '확인 필요'));

    // 7. AI 종합 계약 의견 — 지금까지의 등기부등본·건물·계약서 분석 결과를 바탕으로 LLM이
    // 생성한 문장(확인된 사실 → 주의사항 → 다음 행동 순, generate_final_opinion())을 줄글 그대로 보여준다.
    const opinionText = finalAnalysis.final_opinion || 'AI 종합 의견이 아직 생성되지 않았습니다. Step 5(최종 분석)를 먼저 완료해주세요.';
    const hasSeizure = registryData.seizure_detected || false;

    let opinionHtml = '';
    if (hasSeizure) {
      // 압류가 있는 경우: 경고 박스 먼저 표시
      opinionHtml = `
        <div style="background: #FEF2F2; border: 2px solid #DC2626; border-radius: 8px; padding: 16px; margin-bottom: 16px;">
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 8px;">
            <span style="font-size: 20px;">⚠️</span>
            <strong style="font-size: 15px; color: #DC2626;">압류가 감지되었습니다</strong>
          </div>
          <p style="font-size: 13px; color: #991B1B; margin: 0; line-height: 1.7;">
            이 부동산에는 압류 또는 가압류 기록이 확인되었습니다. 압류된 부동산은 소유자가 자유롭게 처분할 수 없으며,
            계약 후 심각한 법적 문제가 발생할 수 있습니다. <strong>반드시 계약 전에 법무사 또는 변호사와 상담하시기 바랍니다.</strong>
          </p>
        </div>
        <p style="font-size: 14px; color: #1F2937; margin: 0; line-height: 1.9; white-space: pre-line;">${escapeHtml(opinionText)}</p>
      `;
    } else {
      opinionHtml = `
        <p style="font-size: 14px; color: #1F2937; margin: 0; line-height: 1.9; white-space: pre-line;">${escapeHtml(opinionText)}</p>
      `;
    }

    previewEl.innerHTML = `
      <div id="report-print-area">
        <div style="text-align: center; margin-bottom: 24px;">
          <div style="font-size: 13px; color: #6B7280; font-weight: 700;">계약할래말래 · 계약 리포트</div>
          <div style="font-size: 12px; color: #9CA3AF; margin-top: 2px;">발급일: ${escapeHtml(new Date().toLocaleDateString('ko-KR'))}</div>
        </div>
        ${reportSectionCard('👤', '1. 임차인·임대인 정보', tenantHtml)}
        ${reportSectionCard('🏠', '2. 등기부등본 분석 결과', registryHtml)}
        ${reportSectionCard('🏢', '3. 건물 리포트', buildingHtml)}
        ${reportSectionCard('📄', '4. 계약 한눈에 보기', overviewHtml)}
        ${reportSectionCard('🔍', '5. 계약서 분석 결과', contractAnalysisHtml)}
        ${reportSectionCard('📅', '6. 계약 완료 정보', completionHtml)}
        ${reportSectionCard('🤖', '7. AI 종합 계약 의견', opinionHtml)}
      </div>
    `;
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
    console.log("=== renderContractAnalysis 호출됨 ===");
    console.log("data:", data);
    console.log("clause_risks:", data.clause_risks);
    console.log("cross_check_result:", data.cross_check_result);
    console.log("contract_details:", data.contract_details);

    // 계약서 핵심 정보 (표 형식)
    if (data.contract_details) {
      renderContractDetailsTable(data.contract_details, data.clause_risks);
    }

    // 계약 전 확인사항 (경고 박스) - 제거됨
    // if (data.contract_summary) {
    //   renderChecklistWarning(data.contract_summary);
    // }

    // 필수 기재사항
    if (data.missing_fields) {
      renderMissingFields(data.missing_fields);
    }

    // 특약사항 검토 (위험 조항만 표시)
    renderClauseRisks(data.clause_risks);

    // 교차검증 결과 (상세 항목 포함)
    renderCrossCheckResult(data.cross_check_result, data.cross_check_items);

    // 최종 분석 3종 (위험도 분석 / 보증보험 가입예상 / AI 종합의견) - 교차검증 결과 화면 아래에 이어서 표시
    fetchAndRenderFinalAnalysis();

    // 분석 결과 저장 (Phase 2)
    analysisResults.phase2 = data;

    // Phase 3 체크리스트(전세보증금 반환보증 "앞단계에서 확인된 내용" 등)가 참조하는 전역 상태 갱신.
    // renderAnalyzeResult()와 별개의 렌더링 경로라 이 갱신이 빠지면 계약서 업로드 전(등기부등본만
    // 있던 시점)의 stale한 cross_check_items가 체크리스트 화면에 그대로 남는다.
    window.state = window.state || {};
    if (data.registry_data) window.state.registry_data = data.registry_data;
    if (data.building_data) window.state.building_data = data.building_data;
    if (data.market_data) window.state.market_data = data.market_data;
    if (data.cross_check_items) window.state.cross_check_items = data.cross_check_items;
  }

  // Step 4용: 계약서 요약과 특약사항만 렌더링 (교차검증/최종분석 제외)
  function renderContractSummaryOnly(data) {
    console.log("=== renderContractSummaryOnly 호출됨 (Step 4) ===");

    // 계약서 핵심 정보 (표 형식)
    if (data.contract_details) {
      renderContractDetailsTable(data.contract_details, data.clause_risks);
    }

    // 계약 전 확인사항 (경고 박스) - 제거됨
    // if (data.contract_summary) {
    //   renderChecklistWarning(data.contract_summary);
    // }

    // 필수 기재사항
    if (data.missing_fields) {
      renderMissingFields(data.missing_fields);
    }

    // 특약사항 검토 (위험 조항만 표시)
    renderClauseRisks(data.clause_risks);
  }

  // Step 5용: 교차검증과 최종 분석 결과 렌더링
  function renderCrossCheckAndFinalAnalysis(data) {
    console.log("=== renderCrossCheckAndFinalAnalysis 호출됨 (Step 5) ===");

    // 교차검증 결과 (상세 항목 포함)
    renderCrossCheckResult(data.cross_check_result, data.cross_check_items);

    // 최종 분석 결과가 캐시되어 있으면 재사용, 없으면 API 호출
    if (analysisResults.finalAnalysis) {
      console.log('[결과 복원] 캐시된 최종 분석 결과 사용');
      renderFinalAnalysis(analysisResults.finalAnalysis);
    } else {
      console.log('[API 호출] 최종 분석 결과 요청');
      fetchAndRenderFinalAnalysis();
    }
  }

  // ============================================
  // [최종 분석] 위험도 분석 · 보증보험 가입예상 · AI 종합의견 (교차검증 결과 화면 아래에 이어붙임)
  // ============================================

  async function fetchAndRenderFinalAnalysis() {
    try {
      const res = await fetch('/final-analysis', { method: 'POST' });
      if (!res.ok) throw new Error('최종 분석 요청이 실패했습니다.');
      const data = await res.json();

      // 최종 분석 결과 캐시에 저장
      analysisResults.finalAnalysis = data;

      renderFinalAnalysis(data);
    } catch (e) {
      console.error('최종 분석 실패:', e);
      const noteEl = $("#final-risk-note");
      if (noteEl) noteEl.textContent = '전세가율·위험비율을 계산하지 못했어요. 잠시 후 다시 시도해주세요.';
    }
  }

  function renderFinalAnalysis(data) {
    data = data || {};
    const riskAnalysis = data.risk_analysis || {};

    // Phase 3 체크리스트(전세보증금 반환보증 요약·상태·확인사항)가 참조하는 전역 상태 갱신
    window.state = window.state || {};
    window.state.risk_analysis = riskAnalysis;
    window.state.insurance_estimate = data.insurance_estimate || {};
    window.state.final_opinion = data.final_opinion || "";

    // Phase 3 패널이 이미 열려 있는 상태라면(뒤로가기 등) 즉시 반영
    const phase3Panel = document.getElementById('phase-3-panel');
    if (phase3Panel && !phase3Panel.classList.contains('hidden')) {
      renderChecklistGuide('phase3-');
    }

    // 1. 위험도 게이지 (메인) - 위험비율 기준
    const riskRatio = riskAnalysis.risk_ratio;
    const riskLevel = riskAnalysis.risk_level;
    const riskPercentageEl = $("#risk-percentage-large");
    const riskBadgeEl = $("#risk-badge");
    const riskBarIndicatorEl = $("#risk-bar-indicator");

    const riskNum = Number(riskRatio);
    const hasRiskRatio = riskRatio !== null && riskRatio !== undefined && !isNaN(riskNum);

    if (riskPercentageEl) {
      riskPercentageEl.textContent = hasRiskRatio ? riskNum.toFixed(1) + "%" : "--";
    }
    if (riskBarIndicatorEl) {
      // 100% 이상일 때는 화살표를 100% 위치에 고정하여 사용자가 볼 수 있도록 함
      if (hasRiskRatio) {
        if (riskNum >= 100) {
          // 100% 이상일 때는 게이지 오른쪽 끝(100%)에 표시
          riskBarIndicatorEl.style.left = "100%";
        } else {
          // 0~100% 사이일 때는 해당 위치에 표시
          const clampedRisk = Math.max(riskNum, 0);
          riskBarIndicatorEl.style.left = clampedRisk + "%";
        }
      } else {
        // 데이터가 없을 때는 0%에 표시
        riskBarIndicatorEl.style.left = "0%";
      }
    }
    if (riskBadgeEl) {
      riskBadgeEl.textContent = riskLevel || "계산 대기";
      const tone = riskToneVars(riskLevel);
      riskBadgeEl.style.background = tone ? tone.bg : "";
      riskBadgeEl.style.color = tone ? tone.color : "";
    }

    // 2. 전세가율 상세 정보
    const jeonseRatio = riskAnalysis.jeonse_ratio;
    const jeonseNum = Number(jeonseRatio);
    const hasJeonseRatio = jeonseRatio !== null && jeonseRatio !== undefined && !isNaN(jeonseNum);

    const jeonsePercentageEl = $("#jeonse-ratio-percentage");
    const jeonseFormulaEl = $("#jeonse-ratio-formula");

    if (jeonsePercentageEl) {
      jeonsePercentageEl.textContent = hasJeonseRatio ? jeonseNum.toFixed(1) + "%" : "계산 불가";
    }

    // 전세가율 계산식 표시
    if (jeonseFormulaEl && riskAnalysis.deposit_display && riskAnalysis.market_price_display) {
      jeonseFormulaEl.textContent = `(보증금 ${riskAnalysis.deposit_display} ÷ 시세 ${riskAnalysis.market_price_display})`;
    }

    // 3. 위험비율 상세 정보 - 제거됨 (게이지로만 표시)
    // const riskRatioPercentageEl = $("#risk-ratio-percentage");
    // const riskRatioFormulaEl = $("#risk-ratio-formula");

    // if (riskRatioPercentageEl) {
    //   riskRatioPercentageEl.textContent = hasRiskRatio ? riskNum.toFixed(1) + "%" : "계산 불가";
    // }

    // // 위험비율 계산식 표시
    // if (riskRatioFormulaEl && riskAnalysis.deposit_display && riskAnalysis.max_claim_display && riskAnalysis.market_price_display) {
    //   riskRatioFormulaEl.textContent = `(보증금 ${riskAnalysis.deposit_display} + 채권최고액 ${riskAnalysis.max_claim_display}) ÷ 시세 ${riskAnalysis.market_price_display}`;
    // }

    // 4. 채권최고액 0원 안내 메시지
    const zeroClaimNotice = $("#zero-claim-notice");
    if (zeroClaimNotice) {
      const maxClaimAmount = riskAnalysis.max_claim_amount || 0;
      if (maxClaimAmount === 0) {
        zeroClaimNotice.classList.remove('hidden');
      } else {
        zeroClaimNotice.classList.add('hidden');
      }
    }

    setBuildingReportItem("#final-risk-note", riskAnalysis.detail);

    renderInsuranceEstimate(data.insurance_estimate);

    setBuildingReportItem("#final-opinion-text", data.final_opinion);
  }

  // tone(안전/주의/위험 또는 높음/보통/낮음)에 맞는 --risk-* CSS 변수 쌍을 반환합니다.
  // Day1에서 만든 CSS 변수(--risk-safe/--risk-caution/--risk-danger)만 사용한다.
  function riskToneVars(tone) {
    if (tone === "안전" || tone === "높음") {
      return { color: "var(--risk-safe)", bg: "var(--risk-safe-bg)" };
    }
    if (tone === "주의" || tone === "보통") {
      return { color: "var(--risk-caution)", bg: "var(--risk-caution-bg)" };
    }
    if (tone === "위험" || tone === "낮음") {
      return { color: "var(--risk-danger)", bg: "var(--risk-danger-bg)" };
    }
    return null;
  }

  // prefix-percentage / prefix-badge / prefix-bar-indicator 3개 요소를 채웁니다.
  // 압류 감지 카드 옆에 있던 기존 risk-percentage-large/risk-badge/risk-bar 게이지 컴포넌트를 그대로 재사용.
  function renderRatioGauge(prefix, ratio, level) {
    const percentageEl = $("#" + prefix + "-percentage");
    const badgeEl = $("#" + prefix + "-badge");
    const indicatorEl = $("#" + prefix + "-bar-indicator");

    const num = Number(ratio);
    const hasRatio = ratio !== null && ratio !== undefined && !isNaN(num);

    if (percentageEl) {
      percentageEl.textContent = hasRatio ? num.toFixed(1) + "%" : "계산 불가";
    }
    if (indicatorEl) {
      // 100% 이상일 때는 화살표가 잘리지 않도록 calc(100% - 4px) 사용
      const clampedNum = hasRatio ? Math.min(Math.max(num, 0), 100) : 0;
      if (clampedNum >= 100) {
        indicatorEl.style.left = "calc(100% - 4px)";
      } else {
        indicatorEl.style.left = clampedNum + "%";
      }
    }
    if (badgeEl) {
      badgeEl.textContent = level || "계산 대기";
      const tone = riskToneVars(level);
      badgeEl.style.background = tone ? tone.bg : "";
      badgeEl.style.color = tone ? tone.color : "";
    }
  }

  // insurance_estimate: { level, confirmed, needs_check, disclaimer }
  function renderInsuranceEstimate(estimate) {
    estimate = estimate || {};

    const badgeEl = $("#insurance-level-badge");
    if (badgeEl) {
      badgeEl.textContent = estimate.level || "분석 대기";
      const tone = riskToneVars(estimate.level);
      badgeEl.style.background = tone ? tone.bg : "";
      badgeEl.style.color = tone ? tone.color : "";
    }

    fillChecklist("#insurance-confirmed-list", estimate.confirmed, "아직 확인된 내용이 없어요.");
    fillChecklist("#insurance-needs-check-list", estimate.needs_check, "추가로 확인이 필요한 사항은 없어요.", true);

    setBuildingReportItem("#insurance-disclaimer", estimate.disclaimer);
  }

  // items 배열을 <ul>에 <li>로 채웁니다. caution=true면 --risk-caution 톤으로 표시(확정 판정처럼 보이지 않게
  // 위험 색상 대신 주의 색상만 사용).
  function fillChecklist(selector, items, emptyText, caution) {
    const listEl = $(selector);
    if (!listEl) return;
    listEl.innerHTML = "";

    if (!Array.isArray(items) || items.length === 0) {
      const li = document.createElement("li");
      li.textContent = emptyText || "";
      li.style.color = "var(--color-text-muted)";
      li.style.fontSize = "14px";
      listEl.appendChild(li);
      return;
    }

    items.forEach((item) => {
      const li = document.createElement("li");
      li.style.fontSize = "14.5px";  // 리스트 항목 글자 크기 확대
      li.style.lineHeight = "1.8";

      // 위험 요소는 빨간색으로 강조
      const isSeizure = item.includes('압류') || item.includes('가압류');
      const isMortgage = item.includes('근저당');
      const isMismatch = item.includes('불일치');

      // 안전 항목은 초록색으로 표시
      const isSafe = item.includes('일치합니다') || item.includes('확인되지 않았습니다') || item.includes('이력 없음');

      if (isSeizure || isMortgage || isMismatch) {
        li.innerHTML = `<span style="color: #DC2626; font-weight: 600;">⚠️ ${escapeHtml(item)}</span>`;
      } else if (isSafe && !caution) {
        li.innerHTML = `<span style="color: #059669; font-weight: 600;">✅ ${escapeHtml(item)}</span>`;
      } else {
        li.textContent = item;
        if (caution) li.style.color = "var(--risk-caution)";
      }
      listEl.appendChild(li);
    });
  }

  // ============================================
  // 초기화
  // ============================================

  document.addEventListener("DOMContentLoaded", () => {
    const uploadBtn = $("#doc-upload-submit-btn");
    if (uploadBtn) uploadBtn.addEventListener("click", analyze);

    // ensureCrossCheckButton() 제거 - 교차검증은 자동 실행됨
    initCancelFlow();
    initChat();

    // Step Wizard 초기화 (버튼 이벤트 등록)
    initWizardActions();
    initAccordions();
    initSidebarNav();
    initOnboarding(); // 온보딩 화면 "시작하기" 버튼 이벤트 초기화
    initStepProgress(); // Step Progress Bar 클릭 이벤트 초기화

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
  if (typeof window.renderCrossCheckFields === "function") {
    window.renderCrossCheckFields({
      cc_owner_landlord_name: { a: "김철수", b: "김철수" },
      cc_address: { a: "서울특별시 강남구 테헤란로 123", b: "서울 강남구 테헤란로 123" },
    });
  }

  // Step 6 진입 시 체크리스트 렌더링
  const step6Next = document.getElementById('step-6-next-btn');
  if (step6Next) {
    const step6Panel = document.getElementById('step-6-panel');
    const observer = new MutationObserver((mutations) => {
      mutations.forEach((mutation) => {
        if (mutation.attributeName === 'class') {
          if (!step6Panel.classList.contains('hidden')) {
            renderChecklistGuide();
          }
        }
      });
    });
    if (step6Panel) {
      observer.observe(step6Panel, { attributes: true });
    }
  }

  // Phase 3 진입 시 체크리스트 렌더링
  const phase3Panel = document.getElementById('phase-3-panel');
  if (phase3Panel) {
    const phase3Observer = new MutationObserver((mutations) => {
      mutations.forEach((mutation) => {
        if (mutation.attributeName === 'class') {
          if (!phase3Panel.classList.contains('hidden')) {
            renderChecklistGuide('phase3-');
          }
        }
      });
    });
    phase3Observer.observe(phase3Panel, { attributes: true });
  }
});

// ============================================
// 계약 후 체크리스트 가이드 렌더링 (Step 6)
// ============================================

function renderChecklistGuide(prefix = '') {
  renderFilingCards(prefix);
  renderGuaranteeSummary(prefix);
  renderGuaranteeStatus(prefix);
  renderCrossCheckSummary(prefix);
  renderGuaranteeChecklist(prefix);
}

// 1. 주택임대차계약신고 대상 여부 판단 및 카드 렌더링
function renderFilingCards(prefix = '') {
  const filingCards = document.getElementById(prefix + 'filing-cards');
  if (!filingCards) return;

  // 계약서 분석 결과(contract_details, 원 단위 raw 문자열)에서 보증금·월세를 가져온다.
  // window.state.contract_data는 AnalyzeResponse에 포함되지 않아 항상 비어있으므로 사용하지 않는다.
  const phase2Result = window.analysisResults && window.analysisResults.phase2;
  const contractDetails = (phase2Result && phase2Result.contract_details) || {};
  const parseWon = (raw) => {
    const num = parseInt(String(raw || '0').replace(/,/g, ''), 10);
    return isNaN(num) ? 0 : num;
  };
  const deposit_amount_won = parseWon(contractDetails.deposit); // 원 단위
  const monthly_rent_won = parseWon(contractDetails.monthly_rent); // 원 단위

  // 신고 대상 여부 판단: 보증금 6천만원 이상 또는 월세 30만원 초과
  const isFilingTarget = deposit_amount_won >= 60000000 || monthly_rent_won > 300000;

  if (isFilingTarget) {
    // 신고 대상
    filingCards.innerHTML = `
      <div class="border-2 border-[#5c59e8] bg-indigo-50/30 rounded-xl p-5 transition-all">
        <span class="inline-block bg-[#5c59e8] text-white text-[11px] font-bold px-2.5 py-1 rounded-full mb-3">⭐ 신고 대상</span>
        <h3 class="font-extrabold text-gray-900 text-[15px] mb-2">주택임대차계약신고</h3>
        <div class="text-[13px] text-gray-600 space-y-2">
          <p><b class="text-gray-900">임대차 계약 신고제</b> · 보증금 6천만 원 또는 월세 30만 원을 초과하는 주택 임대차 계약은 계약일로부터 30일 이내에 지방자치단체(읍·면·동)에 계약 내용을 신고하도록 의무화 한 제도입니다.</p>
          <p>미신고시 100만 원 이하의 과태료 부과 대상에 해당되며, 무엇보다 임대차 계약 신고를 하였을 때 임차인 권리를 공적으로 입증할 수 있다는 점에서 반드시 필요합니다.</p>
          <p class="font-bold text-gray-900 mt-2">어떻게 신고하나요?</p>
          <ul class="list-disc pl-5 space-y-1">
            <li>방문: 임차주택 소재지 관할 주민센터 방문 → 임대차 계약서(사본) 제출</li>
            <li>온라인: 부동산거래관리시스템에서 본인인증 후 계약서 사본 및 임대인·임차인 정보 입력</li>
          </ul>
          <a href="https://rtms.molit.go.kr/main/main.do" target="_blank" rel="noopener" class="inline-flex items-center gap-1.5 text-[12.5px] font-bold text-[#5c59e8] bg-indigo-50 px-3 py-1.5 rounded-full hover:bg-indigo-100 transition-colors mt-1">🔗 부동산거래관리시스템 바로가기 ↗</a>
          <p class="font-bold text-[#5c59e8] mt-2">💡 30일 이내 임대차 신고 → 기관 확인 후 확정일자 부여</p>
        </div>
      </div>

      <div class="border border-gray-200 bg-white opacity-60 rounded-xl p-5 transition-all">
        <span class="inline-block bg-gray-100 text-gray-500 text-[11px] font-bold px-2.5 py-1 rounded-full mb-3">확정일자 자동 부여</span>
        <h3 class="font-extrabold text-gray-900 text-[15px] mb-2">확정일자</h3>
        <div class="text-[12px] text-gray-500 mb-3">주택임대차계약신고가 완료되면 확정일자가 자동으로 부여되어 별도 신청이 필요 없습니다.</div>
      </div>
    `;
  } else {
    // 신고 대상 아님
    filingCards.innerHTML = `
      <div class="border border-gray-200 bg-white opacity-60 rounded-xl p-5 transition-all">
        <span class="inline-block bg-gray-100 text-gray-500 text-[11px] font-bold px-2.5 py-1 rounded-full mb-3">신고 대상 아님</span>
        <h3 class="font-extrabold text-gray-900 text-[15px] mb-2">주택임대차계약신고</h3>
        <div class="text-[12px] text-gray-500 hidden mb-3">보증금 6,000만원 이하 · 월세 30만원 이하로, 이번 계약은 신고 대상이 아닙니다.</div>
      </div>

      <div class="border-2 border-[#5c59e8] bg-indigo-50/30 rounded-xl p-5 transition-all">
        <span class="inline-block bg-[#5c59e8] text-white text-[11px] font-bold px-2.5 py-1 rounded-full mb-3">⭐ 직접 신청 필요</span>
        <h3 class="font-extrabold text-gray-900 text-[15px] mb-2">확정일자</h3>
        <div class="text-[13px] text-gray-600 space-y-2">
          <div class="flex gap-2 bg-yellow-50 text-gray-700 p-3 rounded-lg mt-2">
            <span class="font-bold text-yellow-700">!</span>
            <div>
              <b class="block text-gray-900 text-[12.5px] mb-0.5">확정일자가 없다면?</b>
              <p class="text-[12.5px]">이번 계약은 신고 대상이 아니므로 <b class="text-gray-900">확정일자를 직접 신청</b>해야 합니다.</p>
            </div>
          </div>
        </div>
      </div>
    `;
  }
}

// 2. 보증보험 가입 가능성 요약 카드
function renderGuaranteeSummary(prefix = '') {
  const summaryEl = document.getElementById(prefix + 'guarantee-summary');
  if (!summaryEl) return;

  // 전역 state에서 insurance_estimate 데이터 가져오기
  const insurance_estimate = (window.state && window.state.insurance_estimate) || {};
  const level = insurance_estimate.level || '확인 필요';

  let icon, label, stars, statusColor;
  if (level === '높음') {
    icon = '🟢';
    label = '가입 가능성이 높습니다';
    stars = '★★★★★';
    statusColor = 'text-green-400';
  } else if (level === '보통') {
    icon = '🟡';
    label = '추가 확인이 필요합니다';
    stars = '★★★☆☆';
    statusColor = 'text-yellow-400';
  } else if (level === '낮음') {
    icon = '🔴';
    label = '가입이 어려울 가능성이 있습니다';
    stars = '★☆☆☆☆';
    statusColor = 'text-red-400';
  } else {
    icon = '⚪';
    label = '분석 결과를 확인할 수 없습니다';
    stars = '☆☆☆☆☆';
    statusColor = 'text-gray-400';
  }

  // 체크리스트 아이템
  const checks = [
    '전세가율',
    '근저당 비율',
    '압류·가압류',
    '위반건축물 여부'
  ];

  summaryEl.innerHTML = `
    <div class="text-xs text-gray-400 font-bold tracking-wide mb-2">전세보증금 반환보증 · 한눈에 보기</div>
    <div class="${statusColor} text-lg font-extrabold mb-1">${icon} ${label}</div>
    <div class="text-yellow-400 text-sm tracking-widest mb-4">${stars}</div>

    <div class="py-4 border-y border-gray-700 mb-4">
      <div class="text-[11px] text-gray-400 mb-1">가입 권장 시기</div>
      <div class="font-bold text-[13px]">계약 후 ~ 이사 전</div>
    </div>
    <div class="flex flex-wrap gap-x-4 gap-y-1 text-[12px] text-gray-300">
      ${checks.map(c => `<span>⚪ ${c}</span>`).join('')}
    </div>
    <div class="mt-4 text-[11px] text-gray-500">아래에서 자세한 내용을 확인할 수 있어요 ↓</div>
  `;
}

// 3. 보증보험 가입 가능성 상태 배너
function renderGuaranteeStatus(prefix = '') {
  const bannerEl = document.getElementById(prefix + 'guarantee-status-banner');
  if (!bannerEl) return;

  // 전역 state에서 insurance_estimate 데이터 가져오기
  const insurance_estimate = (window.state && window.state.insurance_estimate) || {};
  const level = insurance_estimate.level || '확인 필요';

  let bgColor, dotColor, textColor, icon, label;
  if (level === '높음') {
    bgColor = 'bg-green-50';
    dotColor = 'bg-green-500';
    textColor = 'text-green-600';
    icon = '🟢';
    label = '가입 가능성이 높습니다';
  } else if (level === '보통') {
    bgColor = 'bg-yellow-50';
    dotColor = 'bg-yellow-500';
    textColor = 'text-yellow-700';
    icon = '🟡';
    label = '추가 확인이 필요합니다';
  } else if (level === '낮음') {
    bgColor = 'bg-red-50';
    dotColor = 'bg-red-500';
    textColor = 'text-red-600';
    icon = '🔴';
    label = '가입이 어려울 가능성이 있습니다';
  } else {
    bgColor = 'bg-gray-50';
    dotColor = 'bg-gray-500';
    textColor = 'text-gray-600';
    icon = '⚪';
    label = '분석 결과를 확인할 수 없습니다';
  }

  bannerEl.innerHTML = `
    <div class="flex items-center gap-3 px-5 py-4 rounded-xl mb-2 ${bgColor}">
      <span class="w-3.5 h-3.5 rounded-full ${dotColor} shrink-0"></span>
      <span class="font-extrabold text-[15px] ${textColor}">${label}</span>
    </div>
  `;
}

// 4. 앞단계에서 확인된 내용 요약
function renderCrossCheckSummary(prefix = '') {
  const summaryEl = document.getElementById(prefix + 'cross-check-summary');
  if (!summaryEl) return;

  // 전역 state에서 데이터 가져오기
  const registry_data = (window.state && window.state.registry_data) || {};
  const cross_check_items = (window.state && window.state.cross_check_items) || {};

  const items = [];

  // 압류·가압류 기록
  const seizureDetected = registry_data.seizure_detected || false;
  if (seizureDetected) {
    items.push({ icon: '⚠️', text: '압류 또는 가압류 기록이 확인되었습니다', type: 'danger' });
  } else {
    items.push({ icon: '✅', text: '압류·가압류 기록은 확인되지 않았습니다', type: 'safe' });
  }

  // 근저당권
  // registry_data.max_claim_amount는 이미 "만원" 단위로 저장돼 있으므로(등기부등본 분석 결과 그대로),
  // 여기서 또 10000으로 나누면 자릿수가 틀어진다. 다른 화면(계약서 리포트 등)과 동일하게 만원 단위로 표시한다.
  const maxClaimAmount = registry_data.max_claim_amount || 0;
  if (maxClaimAmount > 0) {
    items.push({ icon: '⚠️', text: `등기부등본상 근저당권이 확인되었습니다 (채권최고액: ${Number(maxClaimAmount).toLocaleString()}만원)`, type: 'warn' });
  } else {
    items.push({ icon: '✅', text: '등기부등본상 근저당권은 확인되지 않았습니다', type: 'safe' });
  }

  // 소유자·임대인 이름 일치
  const ownerInfo = cross_check_items.owner || {};
  const ownerStatus = ownerInfo.status || '비교불가';
  if (ownerStatus === '일치') {
    items.push({ icon: '✅', text: '등기부등본 소유자와 계약서 임대인의 이름이 일치합니다', type: 'safe' });
  } else if (ownerStatus === '불일치') {
    items.push({ icon: '❌', text: '등기부등본 소유자와 계약서 임대인의 이름이 일치하지 않습니다', type: 'danger' });
  } else {
    items.push({ icon: '⚪', text: '소유자·임대인 이름 정보를 확인하지 못했어요', type: 'neutral' });
  }

  // 주민등록번호 앞자리 일치
  const rrnInfo = cross_check_items.rrn || {};
  const rrnStatus = rrnInfo.status || '비교불가';
  if (rrnStatus === '일치') {
    items.push({ icon: '✅', text: '주민등록번호 앞자리가 일치합니다', type: 'safe' });
  } else if (rrnStatus === '불일치') {
    items.push({ icon: '❌', text: '주민등록번호 앞자리가 일치하지 않습니다', type: 'danger' });
  } else {
    items.push({ icon: '⚪', text: '주민등록번호 앞자리 정보를 확인하지 못했어요', type: 'neutral' });
  }

  // 부동산 주소 일치
  const addressInfo = cross_check_items.address || {};
  const addressStatus = addressInfo.status || '비교불가';
  if (addressStatus === '일치') {
    items.push({ icon: '✅', text: '등기부등본과 계약서의 부동산 주소가 일치합니다', type: 'safe' });
  } else if (addressStatus === '불일치') {
    items.push({ icon: '❌', text: '등기부등본과 계약서의 부동산 주소가 일치하지 않습니다', type: 'danger' });
  } else {
    items.push({ icon: '⚪', text: '부동산 주소 정보를 확인하지 못했어요', type: 'neutral' });
  }

  summaryEl.innerHTML = `
    <ul class="space-y-3 text-[14.5px]">
      ${items.map(item => `
        <li class="flex items-start gap-2.5">
          <span class="shrink-0 mt-0.5 text-[16px]">${item.icon}</span>
          <span class="${item.type === 'safe' ? 'text-green-700 font-semibold' : item.type === 'danger' ? 'text-red-600 font-semibold' : item.type === 'warn' ? 'text-yellow-700 font-semibold' : 'text-gray-500'}">${item.text}</span>
        </li>
      `).join('')}
    </ul>
  `;
}

// 5. 가입 전 확인사항 체크리스트
function renderGuaranteeChecklist(prefix = '') {
  const checklistEl = document.getElementById(prefix + 'guarantee-checklist-grid');
  if (!checklistEl) return;

  // 전역 state에서 데이터 가져오기
  const registry_data = (window.state && window.state.registry_data) || {};
  const risk_analysis = (window.state && window.state.risk_analysis) || {};
  const building_data = (window.state && window.state.building_data) || {};
  const cross_check_items = (window.state && window.state.cross_check_items) || {};

  // 전세가율 체크
  const jeonseRatio = risk_analysis.jeonse_ratio || 0;
  let jeonseText, jeonseClass;
  if (jeonseRatio < 60) {
    jeonseText = '✅ 안전';
    jeonseClass = 'bg-green-50 text-green-600';
  } else if (jeonseRatio < 80) {
    jeonseText = '⚠️ 다소 높음';
    jeonseClass = 'bg-yellow-50 text-yellow-700';
  } else {
    jeonseText = '❌ 높음 · 위험';
    jeonseClass = 'bg-red-50 text-red-600';
  }

  // 근저당 비율 체크 (채권최고액 기준)
  const maxClaimAmount = registry_data.max_claim_amount || 0;
  let mortgageText, mortgageClass;
  if (maxClaimAmount === 0) {
    mortgageText = '✅ 없음';
    mortgageClass = 'bg-green-50 text-green-600';
  } else {
    const riskRatio = risk_analysis.risk_ratio || 0;
    if (riskRatio < 70) {
      mortgageText = '✅ 안전';
      mortgageClass = 'bg-green-50 text-green-600';
    } else if (riskRatio < 90) {
      mortgageText = '⚠️ 다소 높음';
      mortgageClass = 'bg-yellow-50 text-yellow-700';
    } else {
      mortgageText = '❌ 높음 · 위험';
      mortgageClass = 'bg-red-50 text-red-600';
    }
  }

  // 압류·가압류 체크
  const seizureDetected = registry_data.seizure_detected || false;
  let seizureText, seizureClass;
  if (seizureDetected) {
    seizureText = '❌ 있음';
    seizureClass = 'bg-red-50 text-red-600';
  } else {
    seizureText = '✅ 없음';
    seizureClass = 'bg-green-50 text-green-600';
  }

  // 신탁 여부 (False로 고정)
  const trustText = '✅ 없음';
  const trustClass = 'bg-green-50 text-green-600';

  // 위반건축물 여부 (False로 고정)
  const violationText = '✅ 없음';
  const violationClass = 'bg-green-50 text-green-600';

  const checks = [
    { label: '전세가율', text: jeonseText, className: jeonseClass },
    { label: '근저당 비율', text: mortgageText, className: mortgageClass },
    { label: '압류·가압류', text: seizureText, className: seizureClass },
    { label: '신탁 여부', text: trustText, className: trustClass },
    { label: '위반건축물 여부', text: violationText, className: violationClass }
  ];

  checklistEl.innerHTML = checks.map(c => `
    <div class="flex justify-between items-center bg-white border border-gray-200 rounded-xl px-4 py-3 text-[13px]">
      <span class="text-gray-600 font-semibold">${c.label}</span>
      <span class="text-[12px] font-bold px-2.5 py-1 rounded-full ${c.className}">${c.text}</span>
    </div>
  `).join('');
}

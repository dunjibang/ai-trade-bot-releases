(function () {
  if (window.__aiTradeBotFooterLoaded) return;
  window.__aiTradeBotFooterLoaded = true;

  var CSS = [
    "footer.site-footer {",
    "  display: flex;",
    "  flex-direction: column;",
    "  align-items: stretch;",
    "  gap: 14px;",
    "  width: min(1080px, 100% - 32px);",
    "  margin: 48px auto 0;",
    "  padding: 24px 0 38px;",
    "  border-top: 1px solid #223041;",
    "  color: #64748b;",
    "  font-size: 12px;",
    "  position: relative;",
    "  z-index: 1;",
    "}",
    "footer.site-footer .footer-top {",
    "  display: flex;",
    "  flex-wrap: wrap;",
    "  justify-content: space-between;",
    "  align-items: center;",
    "  gap: 12px;",
    "}",
    "footer.site-footer .footer-links {",
    "  display: flex;",
    "  flex-wrap: wrap;",
    "  gap: 14px;",
    "  font-size: 12.5px;",
    "}",
    "footer.site-footer .footer-links a {",
    "  color: #94a3b8;",
    "  text-decoration: none;",
    "}",
    "footer.site-footer .footer-links a:hover { color: #f7a600; }",
    "footer.site-footer .footer-links button {",
    "  background: none;",
    "  border: none;",
    "  padding: 0;",
    "  color: #cbd5e1;",
    "  font: inherit;",
    "  cursor: pointer;",
    "  text-decoration: underline;",
    "  text-underline-offset: 3px;",
    "}",
    "footer.site-footer .footer-links button:hover { color: #f7a600; }",
    "footer.site-footer .footer-biz {",
    "  font-size: 11.5px;",
    "  line-height: 1.85;",
    "  color: #64748b;",
    "  padding-top: 60px;",
    "  padding-bottom: 16px;",
    "}",
    "footer.site-footer .footer-biz a {",
    "  color: #94a3b8;",
    "  text-decoration: underline;",
    "}",
    "footer.site-footer .footer-biz a:hover { color: #f7a600; }",
    ".legal-modal-bg {",
    "  display: none;",
    "  position: fixed;",
    "  inset: 0;",
    "  z-index: 90;",
    "  background: rgba(2, 6, 23, 0.78);",
    "  align-items: center;",
    "  justify-content: center;",
    "  padding: 20px;",
    "}",
    ".legal-modal-bg.open { display: flex; }",
    ".legal-modal {",
    "  width: min(680px, 100%);",
    "  max-height: 82vh;",
    "  display: flex;",
    "  flex-direction: column;",
    "  background: #111827;",
    "  border: 1px solid #334155;",
    "  border-radius: 16px;",
    "  overflow: hidden;",
    "  box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);",
    "}",
    ".legal-modal-head {",
    "  display: flex;",
    "  align-items: center;",
    "  justify-content: space-between;",
    "  gap: 12px;",
    "  padding: 14px 18px;",
    "  border-bottom: 1px solid #1e293b;",
    "}",
    ".legal-tabs { display: flex; gap: 8px; flex-wrap: wrap; }",
    ".legal-tab {",
    "  padding: 6px 12px;",
    "  border-radius: 8px;",
    "  border: 1px solid #334155;",
    "  background: transparent;",
    "  color: #cbd5e1;",
    "  font-size: 12.5px;",
    "  font-weight: 700;",
    "  cursor: pointer;",
    "}",
    ".legal-tab.active { background: #f7a600; border-color: #f7a600; color: #111827; }",
    ".legal-close {",
    "  background: none;",
    "  border: none;",
    "  color: #94a3b8;",
    "  font-size: 20px;",
    "  cursor: pointer;",
    "  padding: 2px 6px;",
    "}",
    ".legal-body {",
    "  padding: 18px 20px;",
    "  overflow-y: auto;",
    "  font-size: 13px;",
    "  line-height: 1.7;",
    "  color: #cbd5e1;",
    "}",
    ".legal-body h4 { margin: 14px 0 6px; font-size: 13.5px; color: #f8fafc; }",
    ".legal-body h4:first-child { margin-top: 0; }",
    ".legal-body p, .legal-body li { margin: 4px 0; }",
    ".legal-body ul { padding-left: 18px; margin: 4px 0 10px; }"
  ].join("\n");

  var FOOTER_HTML = [
    '<footer class="site-footer">',
    '  <div class="footer-top">',
    '    <div>© AI Trade Bot (둔지방). All rights reserved.</div>',
    '    <div class="footer-links">',
    '      <a href="./beta.html">베타 테스터 모집</a>',
    '      <a href="./reviews.html">전체 후기</a>',
    '      <a href="./releases.html">릴리스 내역</a>',
    '      <button type="button" data-legal-open="terms">이용약관</button>',
    '      <button type="button" data-legal-open="privacy">개인정보처리방침</button>',
    '      <button type="button" data-legal-open="refund">환불 규정</button>',
    '    </div>',
    '  </div>',
    '  <div class="footer-biz">',
    '    상호: 둔지방 · 대표자: 강희자 · 사업자등록번호: 114-04-94391 · 통신판매업 신고번호: 제 2014-5230084-30-2-00014 호<br />',
    '    사업장 소재지: 경상북도 예천군 용문면 용문사길 171-13 · 서비스명: AI Trade Bot (aitradebot.kr) · 고객센터: <a href="mailto:support@aitradebot.kr">support@aitradebot.kr</a>',
    '  </div>',
    '</footer>'
  ].join("\n");

  var MODAL_HTML = [
    '<div class="legal-modal-bg" id="legal-modal-bg" role="dialog" aria-modal="true" aria-label="약관 및 정책 안내">',
    '  <div class="legal-modal">',
    '    <div class="legal-modal-head">',
    '      <div class="legal-tabs">',
    '        <button type="button" class="legal-tab active" data-legal-tab="terms">이용약관</button>',
    '        <button type="button" class="legal-tab" data-legal-tab="privacy">개인정보처리방침</button>',
    '        <button type="button" class="legal-tab" data-legal-tab="refund">환불 규정</button>',
    '      </div>',
    '      <button type="button" class="legal-close" id="legal-close" aria-label="닫기">&times;</button>',
    '    </div>',
    '    <div class="legal-body" id="legal-body-terms">',
    '      <h4>제1조 (서비스의 성격)</h4>',
    '      <p>AI Trade Bot(이하 "서비스")은 이용자가 선택한 거래소 API를 통해 차트 분석·수급 정보·수동 및 자동 주문 실행을 보조하는 Windows용 소프트웨어입니다. 본 서비스는 투자자문·일임 서비스가 아니며, 수익을 보장하지 않습니다.</p>',
    '      <h4>제2조 (이용 책임 및 유의사항)</h4>',
    '      <p>가상자산 거래는 원금 손실 위험이 수반됩니다. API 키 관리, 매매 설정, 주문 실행 및 그에 따른 손익의 모든 책임은 이용자 본인에게 있습니다.</p>',
    '      <h4>제3조 (계정 및 이용 한도)</h4>',
    '      <ul>',
    '        <li>FREE·LITE·PRO 등급은 동시 접속 1PC·연결 1계좌, VIP 등급은 동시 접속 3PC·최대 3계좌까지 이용할 수 있습니다.</li>',
    '        <li>실전 자동 진입 한도는 현물 자동 매수금과 선물 투입 증거금의 통합 합계 기준이며, 첫 실전 자동 진입 시각 기준 24시간마다 0으로 초기화됩니다(미사용분 이월 없음).</li>',
    '        <li>타인에게 계정을 공유·양도하거나 한도 우회·비정상 접근을 시도하는 경우 이용이 제한될 수 있습니다.</li>',
    '      </ul>',
    '    </div>',
    '    <div class="legal-body" id="legal-body-privacy" style="display:none;">',
    '      <h4>1. 수집하는 개인정보 항목</h4>',
    '      <ul>',
    '        <li>회원가입·로그인: 이메일, 닉네임, 접속 기기 식별자(HWID), 기기명</li>',
    '        <li>유료 구독·결제 시: 결제 상태, 주문번호, 구독 등급 및 만료일, PG사 빌링키 참조값(카드 원본 번호·CVC는 저장하지 않음)</li>',
    '        <li>피드백·버그 제보 시: 작성 내용, 앱 버전, 선택 첨부 로그(API 키 마스킹 처리)</li>',
    '      </ul>',
    '      <h4>2. 이용 목적</h4>',
    '      <p>회원 인증, 단일/다중 세션 관리, 구독 등급 및 1일 자동 진입 한도 확인, 고객 문의 대응, 서비스 개선</p>',
    '      <h4>3. 보유 기간 및 파기</h4>',
    '      <p>회원 탈퇴 시 계정 및 프로필 정보는 즉시 영구 삭제됩니다. 단, 전자상거래 등 관련 법령에 따라 보존이 필요한 결제·계약 기록은 법정 기간 동안 보관 후 파기합니다.</p>',
    '    </div>',
    '    <div class="legal-body" id="legal-body-refund" style="display:none;">',
    '      <h4>1. 정기결제 및 해지</h4>',
    '      <p>월간 정기결제는 해지 신청 시 다음 결제일부터 자동 청구가 중단되며, 이미 결제된 당월 이용 기간 만료일까지는 정상 이용할 수 있습니다.</p>',
    '      <h4>2. 청약철회 및 환불 기준</h4>',
    '      <ul>',
    '        <li><strong>미사용 결제 건:</strong> 결제일로부터 7일 이내에 유료 기능(실전 자동 진입 등)을 사용하지 않은 경우 전액 환불됩니다.</li>',
    '        <li><strong>사용 개시 후:</strong> 소프트웨어 및 디지털 콘텐츠 특성상 유료 기능 사용이 개시된 경우, 결제금액에서 이용 기간(일할 기준) 및 결제 수수료 등 정당한 공제액을 제외한 잔여 금액 또는 전자상거래법에 따른 기준으로 환불을 안내합니다.</li>',
    '        <li><strong>중복 결제·서비스 장애:</strong> 회사 귀책 사유로 인한 중복 결제 또는 장기간의 정상 이용 불가 시 확인 후 환불 또는 기간 연장으로 보상합니다.</li>',
    '      </ul>',
    '    </div>',
    '  </div>',
    '</div>'
  ].join("\n");

  function injectStyle() {
    if (document.getElementById("site-footer-style")) return;
    var style = document.createElement("style");
    style.id = "site-footer-style";
    style.textContent = CSS;
    document.head.appendChild(style);
  }

  function mountFooter() {
    injectStyle();
    var target = document.getElementById("site-footer");
    if (target) {
      target.outerHTML = FOOTER_HTML;
    } else if (!document.querySelector("footer.site-footer")) {
      document.body.insertAdjacentHTML("beforeend", FOOTER_HTML);
    }
    if (!document.getElementById("legal-modal-bg")) {
      document.body.insertAdjacentHTML("beforeend", MODAL_HTML);
    }
    bindModal();
  }

  function bindModal() {
    var bg = document.getElementById("legal-modal-bg");
    var closeBtn = document.getElementById("legal-close");
    if (!bg || bg.dataset.bound === "1") return;
    bg.dataset.bound = "1";

    var tabs = bg.querySelectorAll("[data-legal-tab]");
    var bodies = {
      terms: document.getElementById("legal-body-terms"),
      privacy: document.getElementById("legal-body-privacy"),
      refund: document.getElementById("legal-body-refund")
    };

    function selectTab(key) {
      tabs.forEach(function (t) {
        t.classList.toggle("active", t.dataset.legalTab === key);
      });
      Object.keys(bodies).forEach(function (k) {
        if (bodies[k]) bodies[k].style.display = k === key ? "block" : "none";
      });
    }

    function openModal(key) {
      selectTab(key || "terms");
      bg.classList.add("open");
    }

    function closeModal() {
      bg.classList.remove("open");
    }

    document.querySelectorAll("[data-legal-open]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        openModal(btn.dataset.legalOpen);
      });
    });

    tabs.forEach(function (t) {
      t.addEventListener("click", function () {
        selectTab(t.dataset.legalTab);
      });
    });

    if (closeBtn) closeBtn.addEventListener("click", closeModal);
    bg.addEventListener("click", function (e) {
      if (e.target === bg) closeModal();
    });
    window.addEventListener("keydown", function (e) {
      if (e.key === "Escape") closeModal();
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountFooter);
  } else {
    mountFooter();
  }
})();

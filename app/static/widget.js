/* Embeddable Enterprise Knowledge Chat Widget — Shadow DOM Web Component (XSS-safe, zero CSS collision)
 * Usage: <script src="/static/widget.js" data-api-key="rag_live_..." data-tenant="abc-corp"></script>
 */
(function () {
  const scriptEl = document.currentScript;
  const apiKey = (scriptEl && scriptEl.getAttribute("data-api-key")) || "";
  const tenant = (scriptEl && scriptEl.getAttribute("data-tenant")) || "abc-corp";
  const baseUrl = (scriptEl && scriptEl.getAttribute("data-base-url")) || "";

  class TrustworthyRagWidget extends HTMLElement {
    connectedCallback() {
      if (this.shadowRoot) return;
      const shadow = this.attachShadow({ mode: "open" });

      const style = document.createElement("style");
      style.textContent = `
        :host { all: initial; font-family: system-ui, -apple-system, sans-serif; }
        .fab { position:fixed; right:20px; bottom:20px; z-index:99999; padding:10px 16px; border-radius:999px;
               border:none; background:#0f766e; color:#fff; font-weight:600; cursor:pointer;
               box-shadow:0 8px 24px rgba(15,23,42,.24); font-size:13px; }
        .panel { display:none; position:fixed; right:20px; bottom:72px; width:380px; max-width:92vw; height:470px;
                 z-index:99999; background:#fff; border:1px solid #cbd5e1; border-radius:14px;
                 box-shadow:0 18px 42px rgba(15,23,42,.22); flex-direction:column; overflow:hidden; }
        .panel.open { display:flex; }
        .hdr { padding:12px 14px; background:#0f172a; color:#fff; font-weight:600; font-size:13px; display:flex; justify-content:space-between; align-items:center; }
        .badge { font-size:10px; background:#14b8a6; color:#042f2e; padding:2px 7px; border-radius:999px; font-weight:700; }
        .log { flex:1; padding:12px; overflow-y:auto; font-size:13px; color:#0f172a; background:#f8fafc; }
        .row { margin-bottom:10px; line-height:1.45; white-space:pre-wrap; word-break:break-word; }
        .frm { display:flex; gap:6px; padding:10px; border-top:1px solid #e2e8f0; background:#fff; }
        .inp { flex:1; padding:8px 10px; border:1px solid #cbd5e1; border-radius:8px; font-size:13px; }
        .snd { padding:8px 12px; border:none; border-radius:8px; background:#0f766e; color:#fff; font-weight:600; cursor:pointer; }
      `;

      const fab = document.createElement("button");
      fab.className = "fab";
      fab.textContent = "💬 Trợ lý Tri thức AI";

      const panel = document.createElement("div");
      panel.className = "panel";

      const hdr = document.createElement("div");
      hdr.className = "hdr";
      const titleSpan = document.createElement("span");
      titleSpan.textContent = "Enterprise AI (" + tenant + ")";
      const badge = document.createElement("span");
      badge.className = "badge";
      badge.textContent = "EU AI Act Art.50 · RLS";
      hdr.append(titleSpan, badge);

      const log = document.createElement("div");
      log.className = "log";

      const frm = document.createElement("form");
      frm.className = "frm";
      const inp = document.createElement("input");
      inp.className = "inp";
      inp.placeholder = "Nhập câu hỏi nội bộ...";
      const snd = document.createElement("button");
      snd.className = "snd";
      snd.type = "submit";
      snd.textContent = "Gửi";
      frm.append(inp, snd);

      panel.append(hdr, log, frm);
      shadow.append(style, fab, panel);

      function addLine(prefix, text) {
        const row = document.createElement("div");
        row.className = "row";
        const strong = document.createElement("strong");
        strong.textContent = prefix + ": ";
        const span = document.createElement("span");
        span.textContent = text;
        row.append(strong, span);
        log.appendChild(row);
        log.scrollTop = log.scrollHeight;
      }

      fab.addEventListener("click", function () {
        panel.classList.toggle("open");
      });

      frm.addEventListener("submit", async function (ev) {
        ev.preventDefault();
        const q = inp.value.trim();
        if (!q) return;
        inp.value = "";
        addLine("Bạn", q);
        try {
          const traceId = (crypto.randomUUID ? crypto.randomUUID().replace(/-/g, "") : "0".repeat(32)).slice(0, 32);
          const spanId = "1234567890abcdef";
          const headers = {
            "Content-Type": "application/json",
            "traceparent": "00-" + traceId + "-" + spanId + "-01",
            "Idempotency-Key": "widget-" + Date.now() + "-" + Math.random().toString(36).slice(2, 8),
          };
          if (apiKey) headers["X-API-Key"] = apiKey;
          const res = await fetch(baseUrl + "/api/v1/rag/ask", {
            method: "POST",
            headers: headers,
            body: JSON.stringify({ question: q, top_k: 3, use_db: false, tenant_slug: tenant }),
          });
          const data = await res.json();
          if (!res.ok) {
            addLine("Lỗi", data.detail || data.message || String(res.status));
            return;
          }
          addLine("AI (" + data.status + ")", data.answer || "");
        } catch (_err) {
          addLine("Lỗi", "Không kết nối được máy chủ AI.");
        }
      });
    }
  }

  if (!customElements.get("trustworthy-rag-widget")) {
    customElements.define("trustworthy-rag-widget", TrustworthyRagWidget);
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (!document.querySelector("trustworthy-rag-widget")) {
      document.body.appendChild(document.createElement("trustworthy-rag-widget"));
    }
  });
})();

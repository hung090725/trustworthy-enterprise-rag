/* Embeddable Enterprise Knowledge Chat Widget (XSS-safe, zero dependencies)
 * Usage: <script src="/static/widget.js" data-api-key="rag_live_..." data-tenant="abc-corp"></script>
 */
(function () {
  const scriptEl = document.currentScript;
  const apiKey = (scriptEl && scriptEl.getAttribute("data-api-key")) || "";
  const tenant = (scriptEl && scriptEl.getAttribute("data-tenant")) || "abc-corp";
  const baseUrl = (scriptEl && scriptEl.getAttribute("data-base-url")) || "";

  const btn = document.createElement("button");
  btn.textContent = "💬 Hỏi AI Tri thức";
  btn.style.cssText =
    "position:fixed;right:20px;bottom:20px;z-index:9999;padding:10px 16px;border-radius:999px;" +
    "border:none;background:#1d4ed8;color:#fff;font-family:system-ui,sans-serif;font-weight:600;cursor:pointer;" +
    "box-shadow:0 8px 24px rgba(15,23,42,.22);";

  const panel = document.createElement("div");
  panel.style.cssText =
    "display:none;position:fixed;right:20px;bottom:72px;width:360px;max-width:92vw;height:440px;z-index:9999;" +
    "background:#fff;border:1px solid #cbd5e1;border-radius:12px;box-shadow:0 16px 40px rgba(15,23,42,.2);" +
    "flex-direction:column;font-family:system-ui,sans-serif;overflow:hidden;";

  const header = document.createElement("div");
  header.textContent = "Enterprise Knowledge AI (" + tenant + ")";
  header.style.cssText = "padding:12px 14px;background:#0f172a;color:#fff;font-weight:600;font-size:14px;";

  const log = document.createElement("div");
  log.style.cssText = "flex:1;padding:12px;overflow-y:auto;font-size:13px;color:#0f172a;background:#f8fafc;";

  const form = document.createElement("form");
  form.style.cssText = "display:flex;gap:6px;padding:10px;border-top:1px solid #e2e8f0;background:#fff;";
  const input = document.createElement("input");
  input.placeholder = "Nhập câu hỏi nội bộ...";
  input.style.cssText = "flex:1;padding:8px 10px;border:1px solid #cbd5e1;border-radius:8px;font-size:13px;";
  const send = document.createElement("button");
  send.type = "submit";
  send.textContent = "Gửi";
  send.style.cssText = "padding:8px 12px;border:none;border-radius:8px;background:#1d4ed8;color:#fff;cursor:pointer;";
  form.append(input, send);
  panel.append(header, log, form);

  function addLine(prefix, text) {
    const row = document.createElement("div");
    row.style.cssText = "margin-bottom:10px;line-height:1.45;white-space:pre-wrap;";
    const strong = document.createElement("strong");
    strong.textContent = prefix + ": ";
    const span = document.createElement("span");
    span.textContent = text;
    row.append(strong, span);
    log.appendChild(row);
    log.scrollTop = log.scrollHeight;
  }

  btn.addEventListener("click", function () {
    panel.style.display = panel.style.display === "none" ? "flex" : "none";
  });

  form.addEventListener("submit", async function (ev) {
    ev.preventDefault();
    const q = input.value.trim();
    if (!q) return;
    input.value = "";
    addLine("Bạn", q);
    try {
      const headers = { "Content-Type": "application/json" };
      if (apiKey) headers["X-API-Key"] = apiKey;
      const res = await fetch(baseUrl + "/api/v1/rag/ask", {
        method: "POST",
        headers: headers,
        body: JSON.stringify({ question: q, top_k: 3, use_db: false, tenant_slug: tenant }),
      });
      const data = await res.json();
      if (!res.ok) {
        addLine("Lỗi", data.message || String(res.status));
        return;
      }
      addLine("AI (" + data.status + ")", data.answer || "");
    } catch (e) {
      addLine("Lỗi", "Không kết nối được máy chủ AI.");
    }
  });

  document.addEventListener("DOMContentLoaded", function () {
    document.body.append(btn, panel);
  });
})();

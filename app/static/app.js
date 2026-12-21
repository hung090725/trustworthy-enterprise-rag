/* Strict CSP external script for Trustworthy Enterprise RAG Portal (zero inline eval/handlers). */
let PROFILES = [];
let JWT_TOKEN = "";
let DOC_PAGE = 1;
const CHAT_HISTORY = [];

function escapeHtml(val) {
  return String(val ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function renderErrorWithRetry(msg, retryAction) {
  const retryBtn = retryAction
    ? ` <button class="secondary" data-retry="${escapeHtml(retryAction)}">Thử lại</button>`
    : "";
  return `<div style="margin-top:8px"><span class="status-pill pill-error">Lỗi</span> ${escapeHtml(msg)}${retryBtn}</div>`;
}

function switchTab(tabId, btn) {
  document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
  document.querySelectorAll("#mainNav button").forEach((b) => {
    b.classList.remove("active");
    b.setAttribute("aria-selected", "false");
  });
  const target = document.getElementById("tab-" + tabId);
  if (target) target.classList.add("active");
  if (btn) {
    btn.classList.add("active");
    btn.setAttribute("aria-selected", "true");
  }
  if (tabId === "docs") {
    loadDocuments(DOC_PAGE);
    loadJobs();
  }
  if (tabId === "dashboard") loadMetrics();
  if (tabId === "eval") loadEvalHistory();
  if (tabId === "admin") loadAdminPanels();
}

function selectedProfile() {
  const id = document.getElementById("profileSelect").value;
  return (
    PROFILES.find((p) => p.id === id) || {
      tenant_slug: "abc-corp",
      role: "viewer",
      department: "sales",
      description: "",
    }
  );
}

function authHeaders(extra = {}) {
  const p = selectedProfile();
  const h = {
    ...extra,
    "X-Demo-Tenant": p.tenant_slug,
    "X-Demo-Role": p.role,
    "X-Demo-Department": p.department || "",
  };
  if (JWT_TOKEN) h["Authorization"] = "Bearer " + JWT_TOKEN;
  return h;
}

function updateProfileNote() {
  const p = selectedProfile();
  document.getElementById("profileNote").textContent = p.description || "";
  const isAdmin = ["admin", "org_admin", "super_admin", "auditor"].includes(p.role);
  document.getElementById("navAdminBtn").classList.toggle("hidden", !isAdmin && !JWT_TOKEN);
}

async function loadInit() {
  const badge = document.getElementById("healthBadge");
  try {
    const res = await fetch("/health/ready");
    const data = await res.json();
    const db = data.database || {};
    if (db.reachable && db.pgvector) {
      badge.textContent = "Neon PostgreSQL + pgvector: Sẵn sàng";
      badge.className = "badge ok";
    } else {
      badge.textContent = "Chế độ Local";
      badge.className = "badge warn";
    }
  } catch {
    badge.textContent = "Lỗi kết nối";
    badge.className = "badge warn";
  }

  try {
    const pRes = await fetch("/api/v1/rag/demo-profiles");
    PROFILES = await pRes.json();
    document.getElementById("profileSelect").innerHTML = PROFILES.map(
      (p) => `<option value="${escapeHtml(p.id)}">${escapeHtml(p.label)}</option>`
    ).join("");
    updateProfileNote();
  } catch {}
}

async function askQuestion() {
  const q = document.getElementById("questionInput").value.trim();
  const box = document.getElementById("askResult");
  const btn = document.getElementById("askBtn");
  if (!q) {
    box.innerHTML = '<div class="answer-box">Vui lòng nhập câu hỏi.</div>';
    return;
  }
  const p = selectedProfile();
  btn.disabled = true;
  box.innerHTML =
    '<div class="muted" style="margin-top:10px">Đang truy xuất theo quyền RBAC &amp; kiểm chứng trích dẫn...</div>';
  try {
    const res = await fetch("/api/v1/rag/ask", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        question: q,
        top_k: 3,
        use_db: document.getElementById("useDbToggle").checked,
        tenant_slug: p.tenant_slug,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = `<div style="margin-top:10px"><span class="status-pill pill-error">${escapeHtml(
        data.error_code || res.status
      )}</span> ${escapeHtml(data.message || "")}</div>`;
      return;
    }
    const pillCls = data.status === "verified" ? "pill-verified" : "pill-insufficient";
    const claimsHtml = (data.verified_claims || [])
      .map(
        (c) =>
          `<div class="citation">
            <div><strong>Citation Viewer:</strong> <code>${escapeHtml(
              c.source_location || c.source_file + "#chunk-" + c.chunk_index
            )}</code> | Loại: <code>${escapeHtml(c.evidence_type || "direct_evidence")}</code></div>
            <div><strong>Trích nguyên văn:</strong> "${escapeHtml(c.quote)}"</div>
          </div>`
      )
      .join("");
    const warn = data.has_contradiction
      ? `<div class="status-pill pill-error" style="margin-top:8px">Cảnh báo mâu thuẫn: ${escapeHtml(
          data.contradiction_note
        )}</div>`
      : "";
    box.innerHTML = `
      <div style="margin-top:10px">
        <span class="status-pill ${pillCls}">${escapeHtml(data.status)}</span>
        <span class="muted">Nguồn: <code>${escapeHtml(data.data_source)}</code> | Quyền: <code>${escapeHtml(
      data.active_tenant
    )}/${escapeHtml(data.active_role)}</code> | Kiểm chứng: ${Math.round(
      (data.verification_ratio || 0) * 100
    )}%</span>
      </div>
      ${warn}
      <div class="answer-box">${escapeHtml(data.answer)}</div>
      <div class="row" id="feedbackRow">
        <span class="muted">Đánh giá câu trả lời:</span>
        <button class="secondary" data-feedback="helpful" data-msg-id="${escapeHtml(data.message_id || "")}">Hữu ích</button>
        <button class="secondary" data-feedback="inaccurate" data-msg-id="${escapeHtml(data.message_id || "")}">Chưa chính xác</button>
      </div>
      ${claimsHtml}
    `;
    CHAT_HISTORY.unshift({ q, status: data.status, answer: data.answer });
    renderChatHistory(CHAT_HISTORY);
  } catch {
    box.innerHTML = renderErrorWithRetry("Lỗi kết nối mạng hoặc máy chủ không phản hồi.", "askQuestion");
  } finally {
    btn.disabled = false;
  }
}

function renderChatHistory(items) {
  const box = document.getElementById("chatHistoryBox");
  if (!items || !items.length) {
    box.textContent = "Chưa có lịch sử hội thoại.";
    return;
  }
  box.innerHTML =
    "<strong>Lịch sử hội thoại (" +
    items.length +
    "):</strong>" +
    items
      .slice(0, 6)
      .map(
        (h) =>
          `<div class="citation"><strong>Q:</strong> ${escapeHtml(
            h.question || h.q || ""
          )} <span class="status-pill">${escapeHtml(h.status || "")}</span></div>`
      )
      .join("");
}

async function loadChatHistory() {
  try {
    const p = selectedProfile();
    const res = await fetch(
      `/api/v1/rag/history?tenant_slug=${encodeURIComponent(p.tenant_slug)}`,
      { headers: authHeaders() }
    );
    if (!res.ok) return;
    const data = await res.json();
    if (data.items && data.items.length) renderChatHistory(data.items);
  } catch {}
}

async function recordFeedback(rating, msgId) {
  const row = document.getElementById("feedbackRow");
  const numericRating = rating === "helpful" ? 1 : -1;
  if (msgId) {
    try {
      const p = selectedProfile();
      await fetch(`/api/v1/rag/feedback?tenant_slug=${encodeURIComponent(p.tenant_slug)}`, {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ message_id: msgId, rating: numericRating }),
      });
    } catch {}
  }
  if (row) {
    row.innerHTML = `<span class="status-pill pill-verified">Đã lưu phản hồi (${
      msgId ? "PostgreSQL" : "phiên"
    }): ${escapeHtml(rating)}</span>`;
  }
}

async function uploadDoc() {
  const fileInput = document.getElementById("fileInput");
  const out = document.getElementById("uploadResult");
  const btn = document.getElementById("uploadBtn");
  if (!fileInput.files.length) {
    out.textContent = "Hãy chọn file trước.";
    return;
  }
  const p = selectedProfile();
  btn.disabled = true;
  out.textContent = "Đang xử lý & tạo embedding...";
  try {
    const form = new FormData();
    form.append("file", fileInput.files[0]);
    form.append("chunk_size", document.getElementById("chunkSize").value);
    form.append("chunk_overlap", document.getElementById("chunkOverlap").value);
    form.append("chunk_strategy", document.getElementById("chunkStrategy").value);
    form.append("enable_office_formats", "true");
    form.append("persist_to_db", document.getElementById("persistDbToggle").checked ? "true" : "false");
    form.append("tenant_slug", p.tenant_slug === "other-corp" ? "abc-corp" : p.tenant_slug);
    form.append("classification", document.getElementById("docClass").value);
    form.append("department", document.getElementById("docDept").value);
    const res = await fetch("/api/v1/ingestion/upload", { method: "POST", headers: authHeaders(), body: form });
    const data = await res.json();
    if (!res.ok) {
      out.innerHTML = `<span class="status-pill pill-error">${escapeHtml(
        data.error_code || res.status
      )}</span> ${escapeHtml(data.message)}`;
      return;
    }
    out.innerHTML = `<strong>${escapeHtml(data.source_file)}</strong>: ${escapeHtml(
      data.total_chunks
    )} chunks (${escapeHtml(data.cleaned_char_count)} ký tự)`;
    loadDocuments(1);
    loadJobs();
  } catch {
    out.innerHTML = renderErrorWithRetry("Upload thất bại do lỗi mạng.", "uploadDoc");
  } finally {
    btn.disabled = false;
  }
}

async function loadDocuments(page = 1) {
  DOC_PAGE = page;
  const q = encodeURIComponent(document.getElementById("docSearchInput").value.trim());
  const box = document.getElementById("docTableBox");
  box.textContent = "Đang tải tài liệu được phép...";
  try {
    const res = await fetch(`/api/v1/admin/documents?q=${q}&page=${page}&page_size=5`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = renderErrorWithRetry(data.message || "Không thể tải danh sách tài liệu.", "loadDocuments");
      return;
    }
    if (!data.items || !data.items.length) {
      box.textContent = "Không có tài liệu phù hợp hoặc bạn không có quyền.";
      return;
    }
    box.innerHTML =
      `<table><tr><th>Tên file</th><th>Phân loại</th><th>Phòng</th><th></th></tr>` +
      data.items
        .map(
          (d) =>
            `<tr><td><code>${escapeHtml(d.source_file)}</code></td><td>${escapeHtml(
              d.classification
            )}</td><td>${escapeHtml(d.department || "-")}</td><td><button class="secondary" data-doc-id="${escapeHtml(
              d.id
            )}">Chi tiết</button></td></tr>`
        )
        .join("") +
      `</table>`;
    const pages = Math.max(1, Math.ceil(data.total / 5));
    document.getElementById("docPager").innerHTML =
      `<span class="muted">Trang ${page}/${pages}</span>` +
      (page > 1 ? `<button class="secondary" data-page="${page - 1}">Trước</button>` : "") +
      (page < pages ? `<button class="secondary" data-page="${page + 1}">Sau</button>` : "");
  } catch {
    box.innerHTML = renderErrorWithRetry("Lỗi kết nối khi tải tài liệu.", "loadDocuments");
  }
}

async function viewDoc(id) {
  const box = document.getElementById("docDetailBox");
  box.textContent = "Đang tải chi tiết...";
  try {
    const res = await fetch(`/api/v1/admin/documents/${encodeURIComponent(id)}`, { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) {
      box.innerHTML = `<span class="status-pill pill-error">${escapeHtml(
        data.error_code || res.status
      )}</span> ${escapeHtml(data.message)}`;
      return;
    }
    box.innerHTML =
      `<div><strong>${escapeHtml(data.source_file)}</strong> (${escapeHtml(data.classification)})</div>` +
      (data.chunks || [])
        .slice(0, 5)
        .map(
          (c) =>
            `<div class="citation"><strong>Chunk #${escapeHtml(c.chunk_index)}</strong>: ${escapeHtml(
              String(c.content || "").slice(0, 180)
            )}...</div>`
        )
        .join("");
  } catch {
    box.textContent = "Lỗi kết nối khi tải chi tiết tài liệu.";
  }
}

async function loadJobs() {
  const box = document.getElementById("jobsBox");
  try {
    const res = await fetch("/api/v1/admin/jobs", { headers: authHeaders() });
    const data = await res.json();
    if (!res.ok) {
      box.textContent = data.message || "Không thể tải ingestion jobs.";
      return;
    }
    if (!data.items || !data.items.length) {
      box.textContent = "Chưa có ingestion job nào trong DB.";
      return;
    }
    box.innerHTML =
      `<table><tr><th>File</th><th>Trạng thái</th><th>Chunks</th></tr>` +
      data.items
        .slice(0, 8)
        .map(
          (j) =>
            `<tr><td><code>${escapeHtml(j.source_file)}</code></td><td>${escapeHtml(
              j.status
            )}</td><td>${escapeHtml(j.total_chunks)}</td></tr>`
        )
        .join("") +
      `</table>`;
  } catch {
    box.textContent = "Lỗi kết nối khi tải ingestion jobs.";
  }
}

async function loadMetrics() {
  const box = document.getElementById("metricsBox");
  try {
    const res = await fetch("/metrics");
    const m = await res.json();
    box.innerHTML = `
      <div class="kpi"><div class="val">${escapeHtml(m.http.total_requests)}</div><div class="lbl">HTTP Requests (${escapeHtml(m.http.avg_latency_ms)} ms)</div></div>
      <div class="kpi"><div class="val">${escapeHtml(m.embedding.calls_total)}</div><div class="lbl">Embedding Calls (${escapeHtml(m.circuit_breakers.embedding)})</div></div>
      <div class="kpi"><div class="val">${escapeHtml(m.llm.calls_total)}</div><div class="lbl">LLM Calls (${escapeHtml(m.circuit_breakers.llm)})</div></div>
      <div class="kpi"><div class="val">${escapeHtml(m.rag.verified)} / ${escapeHtml(m.rag.insufficient_evidence)}</div><div class="lbl">Verified / Abstained</div></div>
    `;
  } catch {
    box.textContent = "Không thể tải chỉ số hệ thống.";
  }
}

async function runEvalSummary() {
  const box = document.getElementById("evalResultBox");
  box.textContent = "Đang chạy bộ kiểm chuẩn...";
  try {
    const res = await fetch("/api/v1/rag/eval/summary", { headers: authHeaders() });
    const d = await res.json();
    if (!res.ok) {
      box.innerHTML = renderErrorWithRetry(d.message || "Không có quyền hoặc lỗi eval.", "runEvalSummary");
      return;
    }
    box.innerHTML = `<div class="grid4">
      <div class="kpi"><div class="val">${escapeHtml(d.mean_recall_at_k)}</div><div class="lbl">Recall@${escapeHtml(d.top_k)}</div></div>
      <div class="kpi"><div class="val">${escapeHtml(d.mean_mrr)}</div><div class="lbl">MRR</div></div>
      <div class="kpi"><div class="val">${escapeHtml(d.mean_ndcg_at_k)}</div><div class="lbl">NDCG@${escapeHtml(d.top_k)}</div></div>
      <div class="kpi"><div class="val">${escapeHtml(d.abstention_accuracy)}</div><div class="lbl">Abstention Acc (${d.passed_gate ? "PASS" : "FAIL"})</div></div>
    </div>`;
  } catch {
    box.innerHTML = renderErrorWithRetry("Lỗi kết nối khi chạy đánh giá.", "runEvalSummary");
  }
}

async function loadEvalHistory() {
  try {
    const res = await fetch("/api/v1/rag/eval/history", { headers: authHeaders() });
    if (!res.ok) return;
    const d = await res.json();
    if (!d.total_runs) return;
    document.getElementById("evalResultBox").textContent = `Đã lưu ${d.total_runs} phiên bản đánh giá.`;
  } catch {}
}

async function loadAdminPanels() {
  try {
    const [uRes, rRes, oRes, aRes, sRes] = await Promise.all([
      fetch("/api/v1/admin/users", { headers: authHeaders() }),
      fetch("/api/v1/admin/roles"),
      fetch("/api/v1/admin/organizations", { headers: authHeaders() }),
      fetch("/api/v1/admin/audit-logs", { headers: authHeaders() }),
      fetch("/api/v1/admin/settings", { headers: authHeaders() }),
    ]);
    const u = await uRes.json();
    const r = await rRes.json();
    const o = await oRes.json();
    const a = await aRes.json();
    const s = await sRes.json();
    document.getElementById("usersBox").innerHTML = uRes.ok
      ? (u.items || [])
          .map((x) => `<div>• ${escapeHtml(x.email)} (<code>${escapeHtml(x.role)}</code>)</div>`)
          .join("") || "Chưa có user DB."
      : escapeHtml(u.message);
    document.getElementById("rolesBox").innerHTML = (r.items || [])
      .map(
        (x) =>
          `<div>• <code>${escapeHtml(x.role)}</code>: ${escapeHtml((x.permissions || []).join(", "))}</div>`
      )
      .join("");
    document.getElementById("orgsBox").innerHTML = (o.items || [])
      .map(
        (x) =>
          `<div><strong>${escapeHtml(x.name)}</strong> (<code>${escapeHtml(x.slug)}</code>) — ${escapeHtml(
            x.isolation
          )}</div>`
      )
      .join("");
    document.getElementById("auditBox").innerHTML = aRes.ok
      ? (a.items || [])
          .slice(0, 8)
          .map(
            (x) =>
              `<div>• <code>${escapeHtml(x.action)}</code> [${escapeHtml(x.outcome)}] (${escapeHtml(
                x.request_id
              )})</div>`
          )
          .join("") || "Chưa có log."
      : escapeHtml(a.message);
    document.getElementById("settingsBox").innerHTML = sRes.ok
      ? `<pre style="margin:0;font-size:12px">${escapeHtml(JSON.stringify(s, null, 2))}</pre>`
      : escapeHtml(s.message);
  } catch {
    document.getElementById("usersBox").textContent = "Lỗi kết nối khi tải bảng quản trị.";
  }
}

async function doLogin() {
  const msg = document.getElementById("loginMsg");
  try {
    const res = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        tenant_slug: document.getElementById("loginTenant").value,
        email: document.getElementById("loginEmail").value,
        password: document.getElementById("loginPass").value,
      }),
    });
    const d = await res.json();
    if (!res.ok) {
      msg.innerHTML = `<span class="status-pill pill-error">${escapeHtml(
        d.error_code || res.status
      )}</span> ${escapeHtml(d.message)}`;
      return;
    }
    JWT_TOKEN = d.access_token;
    document.getElementById("authBadge").textContent = `JWT: ${d.role}`;
    document.getElementById("authBadge").className = "badge ok";
    msg.textContent = "Đăng nhập thành công!";
    updateProfileNote();
  } catch {
    msg.textContent = "Lỗi kết nối khi đăng nhập.";
  }
}

async function doLogout() {
  try {
    if (JWT_TOKEN) await fetch("/api/v1/auth/logout", { method: "POST", headers: authHeaders() });
  } catch {}
  JWT_TOKEN = "";
  document.getElementById("authBadge").textContent = "Chế độ Demo RBAC";
  document.getElementById("authBadge").className = "badge";
  document.getElementById("loginMsg").textContent = "Đã thu hồi phiên đăng nhập.";
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("profileSelect").addEventListener("change", updateProfileNote);
  document.getElementById("askBtn").addEventListener("click", askQuestion);
  document.getElementById("uploadBtn").addEventListener("click", uploadDoc);
  document.getElementById("docSearchBtn").addEventListener("click", () => loadDocuments(1));
  document.getElementById("refreshMetricsBtn").addEventListener("click", loadMetrics);
  document.getElementById("runEvalBtn").addEventListener("click", runEvalSummary);
  document.getElementById("evalHistoryBtn").addEventListener("click", loadEvalHistory);
  document.getElementById("loginBtn").addEventListener("click", doLogin);
  document.getElementById("logoutBtn").addEventListener("click", doLogout);

  document.querySelectorAll("#mainNav button[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab, btn));
  });
  document.querySelectorAll("button[data-sample]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("questionInput").value = btn.dataset.sample || "";
    });
  });

  document.getElementById("questionInput").addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      askQuestion();
    }
  });

  document.body.addEventListener("click", (e) => {
    const target = e.target;
    if (!(target instanceof HTMLElement)) return;
    if (target.dataset.docId) viewDoc(target.dataset.docId);
    if (target.dataset.page) loadDocuments(Number(target.dataset.page));
    if (target.dataset.feedback) recordFeedback(target.dataset.feedback, target.dataset.msgId || "");
    if (target.dataset.retry === "askQuestion") askQuestion();
    if (target.dataset.retry === "uploadDoc") uploadDoc();
    if (target.dataset.retry === "loadDocuments") loadDocuments(DOC_PAGE);
    if (target.dataset.retry === "runEvalSummary") runEvalSummary();
  });

  loadInit().then(() => loadChatHistory());
});

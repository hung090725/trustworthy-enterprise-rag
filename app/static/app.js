/* Strict CSP external script for Trustworthy Enterprise RAG Portal (zero inline handlers). */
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
  if (tabId === "chat") loadChatHistory();
  if (tabId === "docs") {
    loadDocuments(DOC_PAGE);
    loadJobs();
  }
  if (tabId === "dashboard") loadMetrics();
  if (tabId === "eval") loadEvalHistory();
  if (tabId === "admin") loadAdminPanels();
}

function selectedProfile() {
  const sel = document.getElementById("profileSelect");
  const id = sel ? sel.value : "";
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

function renderChatHistory(items) {
  const box = document.getElementById("chatHistoryBox");
  if (!items || !items.length) {
    box.innerHTML = '<div class="empty-state">Chưa có lịch sử hội thoại trong cơ sở dữ liệu.</div>';
    return;
  }
  box.innerHTML =
    `<div class="muted" style="margin-bottom:6px">Hiển thị ${items.length} trao đổi gần nhất:</div>` +
    items
      .slice(0, 8)
      .map((h) => {
        const cls = h.status === "verified" ? "pill-verified" : "pill-insufficient";
        return `<div class="citation">
          <div><strong>Q:</strong> ${escapeHtml(h.question || h.q || "")}</div>
          <div class="row" style="margin-top:6px;justify-content:space-between">
            <span class="status-pill ${cls}">${escapeHtml(h.status || "")}</span>
            <span class="muted">${escapeHtml((h.created_at || "Phiên hiện tại").slice(0, 19).replace("T", " "))}</span>
          </div>
        </div>`;
      })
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

let ACTIVE_CONVERSATION_ID = null;
let RECENT_TURNS = [];

async function askQuestion() {
  const q = document.getElementById("questionInput").value.trim();
  const box = document.getElementById("askResult");
  const btn = document.getElementById("askBtn");
  if (!q) {
    box.innerHTML = '<div class="answer-box">Vui lòng nhập câu hỏi trước khi gửi.</div>';
    return;
  }
  const p = selectedProfile();
  btn.disabled = true;
  box.innerHTML =
    '<div class="muted" style="margin-top:12px">Đang truy xuất theo quyền RBAC &amp; kiểm chứng trích dẫn...</div>';
  try {
    const payloadBody = JSON.stringify({
      question: q,
      top_k: 3,
      use_db: document.getElementById("useDbToggle").checked,
      tenant_slug: p.tenant_slug,
      conversation_id: ACTIVE_CONVERSATION_ID,
      history: RECENT_TURNS.slice(-6),
    });
    const res = await fetch("/api/v1/rag/ask/stream", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: payloadBody,
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => ({}));
      box.innerHTML = `<div style="margin-top:12px"><span class="status-pill pill-error">${escapeHtml(
        errData.error_code || res.status
      )}</span> ${escapeHtml(errData.message || "")}</div>`;
      return;
    }
    let data = null;
    const ctype = res.headers.get("content-type") || "";
    if (ctype.includes("text/event-stream") && res.body && res.body.getReader) {
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const parts = buf.split("\n\n");
        buf = parts.pop() || "";
        for (const frame of parts) {
          let evName = "message";
          let evData = "";
          for (const line of frame.split("\n")) {
            if (line.startsWith("event:")) evName = line.slice(6).trim();
            else if (line.startsWith("data:")) evData += line.slice(5).trim();
          }
          if (!evData) continue;
          const parsed = JSON.parse(evData);
          if (evName === "status") {
            box.innerHTML = `<div class="muted" style="margin-top:12px">⏳ <strong>${escapeHtml(
              parsed.stage || ""
            )}</strong>: ${escapeHtml(parsed.message || "")}</div>`;
          } else if (evName === "result") {
            data = parsed;
          } else if (evName === "error") {
            box.innerHTML = `<div style="margin-top:12px"><span class="status-pill pill-error">${escapeHtml(
              parsed.error || "ERROR"
            )}</span> ${escapeHtml(parsed.message || "")}</div>`;
            return;
          }
        }
      }
    } else {
      data = await res.json();
    }
    if (!data) {
      box.innerHTML = '<div class="muted" style="margin-top:12px">Không nhận được dữ liệu phản hồi.</div>';
      return;
    }
    if (data.conversation_id) ACTIVE_CONVERSATION_ID = data.conversation_id;
    RECENT_TURNS.push({ role: "user", content: q }, { role: "assistant", content: data.answer || "" });
    if (RECENT_TURNS.length > 12) RECENT_TURNS = RECENT_TURNS.slice(-12);
    const pillCls = data.status === "verified" ? "pill-verified" : "pill-insufficient";
    const claimsHtml = (data.verified_claims || [])
      .map(
        (c) =>
          `<div class="citation" data-help="Trích dẫn đã được backend đối chiếu khớp nguyên văn với tài liệu nguồn.">
            <div><strong>Citation Viewer:</strong> <code>${escapeHtml(
              c.source_location || c.source_file + "#chunk-" + c.chunk_index
            )}</code> <span class="status-pill">${escapeHtml(c.evidence_type || "direct_evidence")}</span></div>
            <div class="citation-quote">"${escapeHtml(c.quote)}"</div>
          </div>`
      )
      .join("");
    const warn = data.has_contradiction
      ? `<div class="status-pill pill-error" style="margin-top:8px">Cảnh báo mâu thuẫn: ${escapeHtml(
          data.contradiction_note
        )}</div>`
      : "";
    box.innerHTML = `
      <div class="row" style="margin-top:12px">
        <span class="status-pill ${pillCls}">${escapeHtml(data.status)}</span>
        <span class="muted">Nguồn: <code>${escapeHtml(data.data_source)}</code> · Quyền: <code>${escapeHtml(
      data.active_tenant
    )}/${escapeHtml(data.active_role)}</code> · Kiểm chứng: <strong>${Math.round(
      (data.verification_ratio || 0) * 100
    )}%</strong></span>
      </div>
      ${warn}
      <div class="answer-box">${escapeHtml(data.answer)}</div>
      <div class="row" id="feedbackRow">
        <span class="muted">Đánh giá câu trả lời:</span>
        <button class="secondary" data-feedback="helpful" data-msg-id="${escapeHtml(data.message_id || "")}" data-help="Đánh dấu câu trả lời chính xác (+1) và lưu vào bảng feedback trong PostgreSQL.">Hữu ích</button>
        <button class="secondary" data-feedback="inaccurate" data-msg-id="${escapeHtml(data.message_id || "")}" data-help="Báo cáo câu trả lời chưa chính xác (-1) để lưu vào bảng feedback phục vụ rà soát.">Chưa chính xác</button>
      </div>
      ${claimsHtml}
    `;
    CHAT_HISTORY.unshift({ question: q, status: data.status, answer: data.answer });
    if (data.message_id) loadChatHistory();
    else renderChatHistory(CHAT_HISTORY);
  } catch {
    box.innerHTML = renderErrorWithRetry("Lỗi kết nối mạng hoặc máy chủ không phản hồi.", "askQuestion");
  } finally {
    btn.disabled = false;
  }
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

async function pollBackgroundJob(jobId, outEl) {
  for (let i = 0; i < 30; i++) {
    await new Promise((r) => setTimeout(r, 400));
    try {
      const res = await fetch(`/api/v1/ingestion/jobs/${encodeURIComponent(jobId)}`, { headers: authHeaders() });
      if (!res.ok) break;
      const st = await res.json();
      if (st.state === "completed") {
        outEl.innerHTML = `<span class="status-pill pill-verified">Hoàn tất nền</span> <strong>${escapeHtml(
          st.source_file
        )}</strong>: ${escapeHtml(st.total_chunks)} chunks.`;
        loadDocuments(1);
        loadJobs();
        return;
      }
      if (st.state === "failed" || st.state === "dead_letter") {
        outEl.innerHTML = `<span class="status-pill pill-error">${escapeHtml(st.state)}</span> ${escapeHtml(
          st.last_error || "Lỗi xử lý nền"
        )}`;
        return;
      }
    } catch {
      break;
    }
  }
}

async function uploadDoc() {
  const fileInput = document.getElementById("fileInput");
  const out = document.getElementById("uploadResult");
  const btn = document.getElementById("uploadBtn");
  if (!fileInput.files.length) {
    out.innerHTML = '<span class="status-pill pill-insufficient">Thiếu tệp</span> Hãy chọn tệp trước khi Upload.';
    return;
  }
  const p = selectedProfile();
  const isBg = document.getElementById("bgUploadToggle").checked;
  btn.disabled = true;
  out.textContent = isBg ? "Đang đẩy tệp vào hàng đợi nền..." : "Đang phân tích, cắt chunk & tạo embedding 768d...";
  try {
    const form = new FormData();
    form.append("file", fileInput.files[0]);
    form.append("chunk_size", document.getElementById("chunkSize").value);
    form.append("chunk_overlap", document.getElementById("chunkOverlap").value);
    form.append("chunk_strategy", document.getElementById("chunkStrategy").value);
    form.append("enable_office_formats", "true");
    form.append("persist_to_db", document.getElementById("persistDbToggle").checked ? "true" : "false");
    form.append("background", isBg ? "true" : "false");
    form.append("enable_ocr", document.getElementById("ocrUploadToggle").checked ? "true" : "false");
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
    if (isBg && data.job_id) {
      out.innerHTML = `<span class="status-pill">Đã xếp hàng nền</span> Job <code>${escapeHtml(data.job_id)}</code> đang xử lý...`;
      pollBackgroundJob(data.job_id, out);
      return;
    }
    out.innerHTML = `<span class="status-pill pill-verified">Thành công</span> <strong>${escapeHtml(
      data.source_file
    )}</strong>: ${escapeHtml(data.total_chunks)} chunks (${escapeHtml(data.cleaned_char_count)} ký tự)`;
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
      box.innerHTML = '<div class="empty-state">Không có tài liệu phù hợp hoặc vai trò hiện tại không có quyền xem.</div>';
      document.getElementById("docPager").innerHTML = "";
      return;
    }
    box.innerHTML =
      `<table><tr><th>Tên file</th><th>Phân loại</th><th>Phòng</th><th>Thao tác</th></tr>` +
      data.items
        .map(
          (d) =>
            `<tr><td><code>${escapeHtml(d.source_file)}</code></td><td><span class="status-pill">${escapeHtml(
              d.classification
            )}</span></td><td>${escapeHtml(d.department || "-")}</td><td><button class="secondary" data-doc-id="${escapeHtml(
              d.id
            )}" data-help="Mở xem metadata và 5 chunk đầu tiên của tài liệu này (có kiểm tra quyền RBAC).">Chi tiết</button></td></tr>`
        )
        .join("") +
      `</table>`;
    const pages = Math.max(1, Math.ceil(data.total / 5));
    document.getElementById("docPager").innerHTML =
      `<span class="muted">Trang ${page}/${pages} (${data.total} tài liệu)</span>` +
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
      `<div style="margin-bottom:8px"><strong>${escapeHtml(data.source_file)}</strong> <span class="status-pill">${escapeHtml(
        data.classification
      )}</span></div>` +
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
      box.innerHTML = `<div class="empty-state">${escapeHtml(data.message || "Không thể tải ingestion jobs.")}</div>`;
      return;
    }
    if (!data.items || !data.items.length) {
      box.innerHTML = '<div class="empty-state">Chưa có ingestion job nào trong DB.</div>';
      return;
    }
    box.innerHTML =
      `<table><tr><th>File</th><th>Trạng thái</th><th>Chunks</th></tr>` +
      data.items
        .slice(0, 8)
        .map(
          (j) =>
            `<tr><td><code>${escapeHtml(j.source_file)}</code></td><td><span class="status-pill pill-verified">${escapeHtml(
              j.status
            )}</span></td><td>${escapeHtml(j.total_chunks)}</td></tr>`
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
    const res = await fetch("/metrics", { headers: authHeaders() });
    const m = await res.json();
    if (!res.ok) {
      box.innerHTML = `<div class="empty-state">${escapeHtml(m.message || "Cần quyền xem /metrics.")}</div>`;
      return;
    }
    const cost = m.cost_and_tokens || {};
    box.innerHTML = `
      <div class="kpi"><div class="val">${escapeHtml(m.http.total_requests)}</div><div class="lbl">HTTP Requests (${escapeHtml(m.http.avg_latency_ms)} ms avg)</div></div>
      <div class="kpi"><div class="val">${escapeHtml(m.embedding.calls_total)}</div><div class="lbl">Embedding Calls (CB: ${escapeHtml(m.circuit_breakers.embedding)})</div></div>
      <div class="kpi"><div class="val">${escapeHtml(m.llm.calls_total)}</div><div class="lbl">LLM Calls (CB: ${escapeHtml(m.circuit_breakers.llm)})</div></div>
      <div class="kpi"><div class="val">${escapeHtml(m.rag.verified)} / ${escapeHtml(m.rag.insufficient_evidence)}</div><div class="lbl">Verified / Abstained</div></div>
      <div class="kpi"><div class="val">${escapeHtml((cost.llm_input_tokens_total || 0) + (cost.llm_output_tokens_total || 0))}</div><div class="lbl">LLM Tokens (In + Out)</div></div>
      <div class="kpi"><div class="val">$${escapeHtml(cost.estimated_cost_usd_total || 0)}</div><div class="lbl">Estimated Cost (USD)</div></div>
    `;
  } catch {
    box.textContent = "Không thể tải chỉ số hệ thống.";
  }
}

async function runEvalSummary() {
  const box = document.getElementById("evalResultBox");
  box.textContent = "Đang chạy bộ kiểm chuẩn Golden QA...";
  try {
    const res = await fetch("/api/v1/rag/eval/summary", { headers: authHeaders() });
    const d = await res.json();
    if (!res.ok) {
      box.innerHTML = renderErrorWithRetry(d.message || "Không có quyền hoặc lỗi eval.", "runEvalSummary");
      return;
    }
    const gateCls = d.passed_gate ? "pill-verified" : "pill-error";
    box.innerHTML = `
      <div class="row" style="margin-top:0;margin-bottom:10px">
        <span class="status-pill ${gateCls}">${d.passed_gate ? "PASSED GATE" : "FAILED GATE"}</span>
        <span class="muted">Dataset: <code>${escapeHtml(d.dataset_name)}</code> (${escapeHtml(d.total_cases)} cases · ${escapeHtml(d.avg_latency_ms)} ms avg)</span>
      </div>
      <div class="grid4">
        <div class="kpi"><div class="val">${escapeHtml(d.mean_recall_at_k)}</div><div class="lbl">Recall@${escapeHtml(d.top_k)}</div></div>
        <div class="kpi"><div class="val">${escapeHtml(d.mean_mrr)}</div><div class="lbl">MRR</div></div>
        <div class="kpi"><div class="val">${escapeHtml(d.mean_ndcg_at_k)}</div><div class="lbl">NDCG@${escapeHtml(d.top_k)}</div></div>
        <div class="kpi"><div class="val">${escapeHtml(d.abstention_accuracy)}</div><div class="lbl">Abstention Accuracy</div></div>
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
    document.getElementById("evalResultBox").innerHTML = `<div class="empty-state">Đã lưu <strong>${escapeHtml(
      d.total_runs
    )}</strong> phiên bản đánh giá. Bấm <strong>Chạy Benchmark Golden QA</strong> để đo lại ngay.</div>`;
  } catch {}
}

async function loadAdminPanels() {
  try {
    const [uRes, rRes, oRes, aRes, sRes, anRes] = await Promise.all([
      fetch("/api/v1/admin/users", { headers: authHeaders() }),
      fetch("/api/v1/admin/roles"),
      fetch("/api/v1/admin/organizations", { headers: authHeaders() }),
      fetch("/api/v1/admin/audit-logs", { headers: authHeaders() }),
      fetch("/api/v1/admin/settings", { headers: authHeaders() }),
      fetch("/api/v1/admin/analytics", { headers: authHeaders() }),
    ]);
    const u = await uRes.json();
    const r = await rRes.json();
    const o = await oRes.json();
    const a = await aRes.json();
    const s = await sRes.json();
    const an = await anRes.json();
    const anBox = document.getElementById("analyticsBox");
    if (anBox && anRes.ok) {
      anBox.innerHTML = `
        <div class="kpi"><div class="val">${escapeHtml(an.total_documents)} / ${escapeHtml(an.total_chunks)}</div><div class="lbl">Tài liệu / Chunks</div></div>
        <div class="kpi"><div class="val">${escapeHtml(an.total_conversations)} / ${escapeHtml(an.total_messages)}</div><div class="lbl">Hội thoại / Trả lời</div></div>
        <div class="kpi"><div class="val">${escapeHtml(an.helpful_feedback)} / ${escapeHtml(an.inaccurate_feedback)}</div><div class="lbl">Feedback (+ / -)</div></div>
      `;
    }
    document.getElementById("usersBox").innerHTML = uRes.ok
      ? (u.items || [])
          .map(
            (x) =>
              `<div class="row" style="justify-content:space-between;margin-top:6px">` +
              `<span>• ${escapeHtml(x.email)} (<code>${escapeHtml(x.role)}</code>${x.department ? "/" + escapeHtml(x.department) : ""})</span>` +
              `<button class="secondary" data-toggle-user="${escapeHtml(x.id)}" data-active="${x.is_active ? "true" : "false"}" data-help="Bật hoặc khóa trạng thái hoạt động của tài khoản này ngay lập tức.">${x.is_active ? "Khóa" : "Mở khóa"}</button>` +
              `</div>`
          )
          .join("") || '<div class="empty-state">Chưa có tài khoản trong DB.</div>'
      : `<div class="empty-state">${escapeHtml(u.message)}</div>`;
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
          .join("") || '<div class="empty-state">Chưa có bản ghi audit log.</div>'
      : `<div class="empty-state">${escapeHtml(a.message)}</div>`;
    document.getElementById("settingsBox").innerHTML = sRes.ok
      ? `<pre style="margin:0;font-size:12px;overflow:auto">${escapeHtml(JSON.stringify(s, null, 2))}</pre>`
      : `<div class="empty-state">${escapeHtml(s.message)}</div>`;
  } catch {
    document.getElementById("usersBox").textContent = "Lỗi kết nối khi tải bảng quản trị.";
  }
}

async function createAdminUser() {
  const msg = document.getElementById("createUserMsg");
  try {
    const res = await fetch("/api/v1/admin/users", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        email: document.getElementById("createUserEmail").value,
        full_name: document.getElementById("createUserName").value,
        password: document.getElementById("createUserPass").value,
        role: document.getElementById("createUserRole").value,
        department: document.getElementById("createUserDept").value,
      }),
    });
    const d = await res.json();
    if (!res.ok) {
      msg.innerHTML = `<span class="status-pill pill-error">${escapeHtml(d.error_code || res.status)}</span> ${escapeHtml(d.message)}`;
      return;
    }
    msg.innerHTML = `<span class="status-pill pill-verified">Đã tạo</span> ${escapeHtml(d.email)} (${escapeHtml(d.role)})`;
    loadAdminPanels();
  } catch {
    msg.textContent = "Lỗi kết nối khi tạo tài khoản.";
  }
}

async function toggleUserActive(userId, currentlyActive) {
  try {
    const res = await fetch(`/api/v1/admin/users/${encodeURIComponent(userId)}`, {
      method: "PATCH",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ is_active: !currentlyActive }),
    });
    if (res.ok) loadAdminPanels();
  } catch {}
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
    msg.innerHTML = '<span class="status-pill pill-verified">Đăng nhập thành công!</span>';
    updateProfileNote();
    loadChatHistory();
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
  document.getElementById("authBadge").className = "badge info";
  document.getElementById("loginMsg").textContent = "Đã thu hồi phiên đăng nhập.";
  updateProfileNote();
}

document.addEventListener("DOMContentLoaded", () => {
  document.getElementById("profileSelect").addEventListener("change", () => {
    updateProfileNote();
    loadChatHistory();
  });
  document.getElementById("askBtn").addEventListener("click", askQuestion);
  document.getElementById("refreshHistoryBtn").addEventListener("click", loadChatHistory);
  document.getElementById("uploadBtn").addEventListener("click", uploadDoc);
  document.getElementById("docSearchBtn").addEventListener("click", () => loadDocuments(1));
  document.getElementById("refreshMetricsBtn").addEventListener("click", loadMetrics);
  document.getElementById("runEvalBtn").addEventListener("click", runEvalSummary);
  document.getElementById("evalHistoryBtn").addEventListener("click", loadEvalHistory);
  document.getElementById("loginBtn").addEventListener("click", doLogin);
  document.getElementById("logoutBtn").addEventListener("click", doLogout);
  const createUserBtn = document.getElementById("createUserBtn");
  if (createUserBtn) createUserBtn.addEventListener("click", createAdminUser);
  const purgeBtn = document.getElementById("purgeBtn");
  if (purgeBtn) purgeBtn.addEventListener("click", async () => {
    try {
      const res = await fetch("/api/v1/admin/retention/purge?retention_days=90", { method: "POST", headers: authHeaders() });
      if (res.ok) loadAdminPanels();
    } catch {}
  });
  document.getElementById("quickGuideBtn").addEventListener("click", () => {
    const guideBtn = document.querySelector('#mainNav button[data-tab="guide"]');
    switchTab("guide", guideBtn);
  });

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
    if (target.dataset.toggleUser) toggleUserActive(target.dataset.toggleUser, target.dataset.active === "true");
    if (target.dataset.feedback) recordFeedback(target.dataset.feedback, target.dataset.msgId || "");
    if (target.dataset.retry === "askQuestion") askQuestion();
    if (target.dataset.retry === "uploadDoc") uploadDoc();
    if (target.dataset.retry === "loadDocuments") loadDocuments(DOC_PAGE);
    if (target.dataset.retry === "runEvalSummary") runEvalSummary();
  });

  loadInit().then(() => loadChatHistory());

  const tip = document.getElementById("smartTooltip");
  const helpTextEl = document.getElementById("hoverHelpText");
  const defaultHelp =
    "Di chuột vào bất kỳ nút, ô nhập liệu hay chỉ số nào (giữ ~0.5 giây) để xem hướng dẫn chi tiết.";
  let hoverTimer = null;
  const HOVER_DELAY_MS = 550;

  function positionTooltip(clientX, clientY) {
    if (!tip) return;
    const pad = 14;
    const rect = tip.getBoundingClientRect();
    let left = clientX + pad;
    let top = clientY + pad;
    if (left + rect.width > window.innerWidth - 10) left = Math.max(10, clientX - rect.width - pad);
    if (top + rect.height > window.innerHeight - 10) top = Math.max(10, clientY - rect.height - pad);
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }

  function showHelp(msg, x, y) {
    if (helpTextEl) helpTextEl.textContent = msg;
    if (tip) {
      tip.textContent = msg;
      tip.classList.add("visible");
      tip.setAttribute("aria-hidden", "false");
      if (typeof x === "number" && typeof y === "number") positionTooltip(x, y);
    }
  }

  function hideHelp() {
    if (hoverTimer) {
      clearTimeout(hoverTimer);
      hoverTimer = null;
    }
    if (helpTextEl) helpTextEl.textContent = defaultHelp;
    if (tip) {
      tip.classList.remove("visible");
      tip.setAttribute("aria-hidden", "true");
    }
  }

  document.body.addEventListener("mouseover", (e) => {
    const el = e.target instanceof Element ? e.target.closest("[data-help]") : null;
    if (!el) return;
    if (hoverTimer) clearTimeout(hoverTimer);
    const msg = el.getAttribute("data-help") || defaultHelp;
    let lastX = e.clientX;
    let lastY = e.clientY;
    hoverTimer = setTimeout(() => showHelp(msg, lastX, lastY), HOVER_DELAY_MS);
  });
  document.body.addEventListener("mousemove", (e) => {
    if (tip && tip.classList.contains("visible")) positionTooltip(e.clientX, e.clientY);
  });
  document.body.addEventListener("mouseout", (e) => {
    const el = e.target instanceof Element ? e.target.closest("[data-help]") : null;
    if (el) hideHelp();
  });
  document.body.addEventListener("mousedown", hideHelp);
  document.body.addEventListener("focusin", (e) => {
    const el = e.target instanceof Element ? e.target.closest("[data-help]") : null;
    if (el) {
      const r = el.getBoundingClientRect();
      if (hoverTimer) clearTimeout(hoverTimer);
      const msg = el.getAttribute("data-help") || defaultHelp;
      hoverTimer = setTimeout(() => showHelp(msg, r.left, r.bottom + 4), HOVER_DELAY_MS);
    }
  });
  document.body.addEventListener("focusout", hideHelp);

  // Studio, Agentic Workflows & Zero-Trust UI bindings
  const showToast = (title, desc = "", variant = "success") => {
    const c = document.getElementById("toastContainer");
    if (!c) return;
    const item = document.createElement("div");
    item.className = `toast-item ${variant}`;
    const t = document.createElement("div");
    t.className = "toast-title";
    t.textContent = title;
    const d = document.createElement("div");
    d.className = "toast-desc";
    d.textContent = desc;
    item.append(t);
    if (desc) item.append(d);
    c.appendChild(item);
    setTimeout(() => {
      item.style.opacity = "0";
      item.style.transform = "translateY(8px)";
      item.style.transition = "opacity 0.2s ease, transform 0.2s ease";
      setTimeout(() => item.remove(), 220);
    }, 3400);
  };
  let lastHitlActionId = null;
  const bindClick = (id, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener("click", fn);
  };

  bindClick("studioMdBtn", async () => {
    const out = document.getElementById("studioOut");
    const topic = (document.getElementById("studioTopic")?.value || "nghỉ phép").trim();
    out.textContent = "Đang tổng hợp báo cáo Markdown...";
    const res = await fetch("/api/v1/studio/generate-report", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ title: "Báo cáo " + topic, topic, format: "markdown" }),
    });
    const d = await res.json();
    out.textContent = res.ok ? (d.markdown || JSON.stringify(d, null, 2)) : JSON.stringify(d, null, 2);
  });

  bindClick("studioDocxBtn", async () => {
    const topic = (document.getElementById("studioTopic")?.value || "nghỉ phép").trim();
    const res = await fetch("/api/v1/studio/generate-report", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ title: "Báo cáo " + topic, topic, format: "docx" }),
    });
    if (res.ok) {
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "verified_report.docx";
      a.click();
      showToast("Đã xuất báo cáo Word (.docx)", "File đã được tải về máy với đầy đủ trích dẫn nguồn.");
    }
  });

  bindClick("studioQuizBtn", async () => {
    const out = document.getElementById("studioOut");
    const topic = (document.getElementById("studioTopic")?.value || "nghỉ phép").trim();
    out.textContent = "Đang tạo câu hỏi trắc nghiệm...";
    const res = await fetch("/api/v1/studio/generate-quiz", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ topic, num_questions: 3 }),
    });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  bindClick("diffBtn", async () => {
    const out = document.getElementById("workflowOut");
    const old_text = document.getElementById("diffOld")?.value || "";
    const new_text = document.getElementById("diffNew")?.value || "";
    const res = await fetch("/api/v1/rag/workflows/diff", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ old_label: "Bản cũ 2026", new_label: "Bản mới 2027", old_text, new_text }),
    });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  bindClick("diffXlsxBtn", async () => {
    const old_text = document.getElementById("diffOld")?.value || "";
    const new_text = document.getElementById("diffNew")?.value || "";
    const res = await fetch("/api/v1/studio/export-comparison-xlsx", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ old_label: "Bản cũ 2026", new_label: "Bản mới 2027", old_text, new_text }),
    });
    if (res.ok) {
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "policy_diff.xlsx";
      a.click();
    }
  });

  bindClick("auditBtn", async () => {
    const out = document.getElementById("workflowOut");
    const draft_text = document.getElementById("diffNew")?.value || "";
    const res = await fetch("/api/v1/rag/workflows/compliance-audit", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ draft_text, top_k: 3 }),
    });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  bindClick("hitlDraftBtn", async () => {
    const out = document.getElementById("workflowOut");
    const res = await fetch("/api/v1/rag/workflows/actions/draft", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        action_type: "leave_request",
        title: "Đơn xin nghỉ phép năm (2 ngày)",
        payload: { days: 2, reason: "Việc cá nhân" },
      }),
    });
    const d = await res.json();
    out.textContent = JSON.stringify(d, null, 2);
    if (res.ok && d.action_id) {
      lastHitlActionId = d.action_id;
      const appBtn = document.getElementById("hitlApproveBtn");
      if (appBtn) appBtn.style.display = "inline-block";
    }
  });

  bindClick("hitlApproveBtn", async () => {
    if (!lastHitlActionId) return;
    const out = document.getElementById("workflowOut");
    const res = await fetch(`/api/v1/rag/workflows/actions/${lastHitlActionId}/confirm`, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ decision: "approve", comment: "Đã kiểm tra và duyệt trên Web UI" }),
    });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  bindClick("redTeamBtn", async () => {
    const out = document.getElementById("zeroTrustOut");
    const res = await fetch("/api/v1/admin/security/red-team", { method: "POST", headers: authHeaders() });
    const d = await res.json();
    out.textContent = JSON.stringify(d, null, 2);
    showToast("Automated Red-Teaming hoàn tất", `Tỷ lệ chặn: ${Math.round((d.pass_rate || 0) * 100)}%`);
  });

  bindClick("isoExportBtn", async () => {
    const out = document.getElementById("zeroTrustOut");
    const res = await fetch("/api/v1/admin/security/compliance-export", { headers: authHeaders() });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  bindClick("gapsBtn", async () => {
    const out = document.getElementById("zeroTrustOut");
    const res = await fetch("/api/v1/admin/llmops/knowledge-gaps", { headers: authHeaders() });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  bindClick("scaleStatusBtn", async () => {
    const out = document.getElementById("zeroTrustOut");
    const res = await fetch("/api/v1/admin/scale-status", { headers: authHeaders() });
    out.textContent = JSON.stringify(await res.json(), null, 2);
  });

  // ===== SHADCN/UI DARK/LIGHT THEME TOGGLE =====
  const themeBtn = document.getElementById("themeToggleBtn");
  const applyTheme = (mode) => {
    document.documentElement.setAttribute("data-theme", mode);
    localStorage.setItem("rag_ui_theme", mode);
    if (themeBtn) themeBtn.textContent = mode === "dark" ? "☀️ Chế độ Sáng" : "🌙 Chế độ Tối";
  };
  applyTheme(localStorage.getItem("rag_ui_theme") || "light");
  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      applyTheme(next);
      showToast(next === "dark" ? "Đã bật Chế độ Tối (shadcn Zinc)" : "Đã bật Chế độ Sáng (shadcn Zinc)", "");
    });
  }

  // ===== DRAGON LIGHT-RIBBON 60FPS CANVAS ENGINE =====
  const canvas = document.getElementById("dragonCanvas");
  if (canvas && canvas.getContext) {
    const ctx = canvas.getContext("2d");
    let w = (canvas.width = window.innerWidth);
    let h = (canvas.height = window.innerHeight);
    window.addEventListener("resize", () => {
      w = canvas.width = window.innerWidth;
      h = canvas.height = window.innerHeight;
    });

    const SEGMENTS = 34;
    const pts = Array.from({ length: SEGMENTS }, (_, i) => ({ x: w * 0.2 - i * 8, y: h * 0.35 }));
    let t = 0;
    let boost = 0;
    let pointerX = null;
    let pointerY = null;

    window.addEventListener("mousemove", (e) => {
      pointerX = e.clientX;
      pointerY = e.clientY;
    });

    const triggerDragonDash = () => {
      boost = 1.0;
    };
    document.addEventListener("click", (e) => {
      if (e.target instanceof Element && e.target.closest("button")) triggerDragonDash();
    });

    const animateDragon = () => {
      ctx.clearRect(0, 0, w, h);
      t += 0.022 + boost * 0.085;
      boost *= 0.94;

      // Flowing figure-8 + dragon swoop trajectory
      const autoX = w * 0.55 + Math.cos(t * 0.9) * (w * 0.38);
      const autoY = h * 0.45 + Math.sin(t * 1.65) * (h * 0.28) + Math.sin(t * 3.1) * 28;
      const targetX = pointerX !== null ? autoX * 0.72 + pointerX * 0.28 : autoX;
      const targetY = pointerY !== null ? autoY * 0.72 + pointerY * 0.28 : autoY;

      pts[0].x += (targetX - pts[0].x) * (0.12 + boost * 0.14);
      pts[0].y += (targetY - pts[0].y) * (0.12 + boost * 0.14);

      for (let i = 1; i < SEGMENTS; i++) {
        const prev = pts[i - 1];
        const cur = pts[i];
        const dx = prev.x - cur.x;
        const dy = prev.y - cur.y;
        const dist = Math.hypot(dx, dy) || 1;
        const segLen = 11 + boost * 4;
        if (dist > segLen) {
          cur.x = prev.x - (dx / dist) * segLen;
          cur.y = prev.y - (dy / dist) * segLen;
        }
      }

      const isDark = document.documentElement.getAttribute("data-theme") === "dark";
      ctx.save();
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      for (let i = 1; i < SEGMENTS; i++) {
        const ratio = 1 - i / SEGMENTS;
        const hue = (205 + i * 2.8 + t * 18) % 360;
        ctx.beginPath();
        ctx.moveTo(pts[i - 1].x, pts[i - 1].y);
        ctx.lineTo(pts[i].x, pts[i].y);
        ctx.strokeStyle = `hsla(${hue}, 92%, ${isDark ? 64 : 52}%, ${ratio * (isDark ? 0.55 : 0.34)})`;
        ctx.lineWidth = Math.max(1.2, ratio * (11 + boost * 6));
        ctx.shadowColor = `hsla(${hue}, 95%, 60%, ${ratio * 0.55})`;
        ctx.shadowBlur = 14 * ratio;
        ctx.stroke();
      }
      // Glowing dragon head spark
      ctx.beginPath();
      ctx.arc(pts[0].x, pts[0].y, 4.5 + boost * 3, 0, Math.PI * 2);
      ctx.fillStyle = isDark ? "rgba(165, 243, 252, 0.9)" : "rgba(37, 99, 235, 0.65)";
      ctx.shadowColor = "#38bdf8";
      ctx.shadowBlur = 18;
      ctx.fill();
      ctx.restore();

      requestAnimationFrame(animateDragon);
    };
    requestAnimationFrame(animateDragon);
  }
});

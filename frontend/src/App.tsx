import React, { useEffect, useState } from "react";
import {
  BarChart3,
  BookOpen,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  FileText,
  LogIn,
  MessageSquare,
  Palette,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Upload,
} from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";

interface DemoProfile {
  id: string;
  label: string;
  tenant_slug: string;
  role: string;
  department: string | null;
  description: string;
}

interface CitationItem {
  statement: string;
  quote: string;
  source_file?: string;
  source_location?: string;
  chunk_index?: number;
  evidence_type?: string;
}

interface AskResult {
  status: string;
  answer: string;
  data_source: string;
  active_tenant: string;
  active_role: string;
  verification_ratio: number;
  verified_claims: CitationItem[];
  has_contradiction?: boolean;
  contradiction_note?: string;
  conversation_id?: string | null;
}

type TabKey = "chat" | "docs" | "studio" | "security" | "login";

const PALETTES = [
  { id: "emerald", label: "Xanh Ngọc (Dịu mắt)" },
  { id: "ocean", label: "Xanh Đại Dương" },
  { id: "violet", label: "Tím Thanh Lịch" },
  { id: "dark", label: "Tối Dịu Mắt" },
] as const;

export default function App() {
  const [tab, setTab] = useState<TabKey>("chat");
  const [palette, setPalette] = useState<string>(() => localStorage.getItem("rag_palette") || "emerald");
  const [profiles, setProfiles] = useState<DemoProfile[]>([]);
  const [profileId, setProfileId] = useState<string>("");
  const [jwtToken, setJwtToken] = useState<string>(() => localStorage.getItem("rag_jwt") || "");
  const [healthText, setHealthText] = useState<string>("Đang kiểm tra DB...");
  const [healthOk, setHealthOk] = useState<boolean>(false);

  // Chat state
  const [question, setQuestion] = useState<string>("");
  const [useDb, setUseDb] = useState<boolean>(true);
  const [asking, setAsking] = useState<boolean>(false);
  const [streamStage, setStreamStage] = useState<string>("");
  const [askResult, setAskResult] = useState<AskResult | null>(null);
  const [history, setHistory] = useState<Array<{ question?: string; answer?: string; status?: string; created_at?: string }>>([]);

  // Upload & Docs state
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [classification, setClassification] = useState<string>("internal");
  const [enableOffice, setEnableOffice] = useState<boolean>(true);
  const [enableOcr, setEnableOcr] = useState<boolean>(false);
  const [uploading, setUploading] = useState<boolean>(false);
  const [docs, setDocs] = useState<Array<{ id: string; source_file: string; classification: string; status: string }>>([]);

  // Studio & Workflows state
  const [studioTopic, setStudioTopic] = useState<string>("nghỉ phép");
  const [studioOut, setStudioOut] = useState<string>("Bấm một nút phía trên để tạo báo cáo hoặc câu hỏi trắc nghiệm.");
  const [diffOld, setDiffOld] = useState<string>("Nhân viên chính thức được hưởng 12 ngày nghỉ phép năm.");
  const [diffNew, setDiffNew] = useState<string>("Nhân viên chính thức được hưởng 15 ngày nghỉ phép năm.");
  const [workflowOut, setWorkflowOut] = useState<string>("Kết quả so sánh phiên bản, kiểm tra tuân thủ hoặc phê duyệt HITL sẽ hiện ở đây.");
  const [hitlActionId, setHitlActionId] = useState<string | null>(null);

  // Security & LLMOps state
  const [secOut, setSecOut] = useState<string>("Bấm nút phía trên để kiểm tra trực tiếp Red-Teaming, ISO 27001/42001, Golden Eval hoặc Scale Status.");

  // Login state
  const [loginTenant, setLoginTenant] = useState("abc-corp");
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPassword, setLoginPassword] = useState("");

  useEffect(() => {
    document.documentElement.setAttribute("data-palette", palette);
    document.documentElement.classList.toggle("dark", palette === "dark");
    localStorage.setItem("rag_palette", palette);
  }, [palette]);

  const activeProfile = profiles.find((p) => p.id === profileId) || profiles[0];

  const authHeaders = (extra: Record<string, string> = {}): Record<string, string> => {
    const h: Record<string, string> = { ...extra };
    if (jwtToken) {
      h["Authorization"] = `Bearer ${jwtToken}`;
    } else if (activeProfile) {
      h["X-Demo-Tenant"] = activeProfile.tenant_slug === "abc-corp" ? "tenant-abc-demo" : activeProfile.tenant_slug;
      h["X-Demo-Role"] = activeProfile.role;
      if (activeProfile.department) h["X-Demo-Department"] = activeProfile.department;
    }
    return h;
  };

  useEffect(() => {
    fetch("/health/ready")
      .then((r) => r.json())
      .then((d) => {
        const db = d.database || {};
        if (db.reachable && db.pgvector) {
          setHealthOk(true);
          setHealthText("Neon PostgreSQL + pgvector: Sẵn sàng");
        } else {
          setHealthOk(false);
          setHealthText("Chế độ In-Memory Demo");
        }
      })
      .catch(() => setHealthText("Không kết nối được backend"));

    fetch("/api/v1/rag/demo-profiles")
      .then((r) => r.json())
      .then((list: DemoProfile[]) => {
        setProfiles(list);
        if (list.length > 0) setProfileId(list[0].id);
      })
      .catch(() => {});
  }, []);

  const loadHistory = async () => {
    try {
      const slug = activeProfile?.tenant_slug || "abc-corp";
      const res = await fetch(`/api/v1/rag/history?tenant_slug=${encodeURIComponent(slug)}&limit=8`, {
        headers: authHeaders(),
      });
      if (res.ok) {
        const d = await res.json();
        setHistory(d.items || []);
      }
    } catch {
      // ignore
    }
  };

  const loadDocs = async () => {
    try {
      const slug = activeProfile?.tenant_slug || "abc-corp";
      const res = await fetch(`/api/v1/admin/documents?tenant_slug=${encodeURIComponent(slug)}&page_size=20`, {
        headers: authHeaders(),
      });
      if (res.ok) {
        const d = await res.json();
        setDocs(d.items || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (activeProfile) {
      loadHistory();
      loadDocs();
    }
  }, [profileId, jwtToken]);

  const handleAsk = async (overrideQ?: string) => {
    const q = (overrideQ ?? question).trim();
    if (!q) {
      toast.error("Vui lòng nhập câu hỏi trước khi gửi.");
      return;
    }
    if (overrideQ) setQuestion(overrideQ);
    setAsking(true);
    setStreamStage("Đang kết nối luồng kiểm chứng SSE...");
    try {
      const res = await fetch("/api/v1/rag/ask/stream", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          question: q,
          top_k: 3,
          use_db: useDb,
          tenant_slug: activeProfile?.tenant_slug || "abc-corp",
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        toast.error(err.message || `Lỗi HTTP ${res.status}`);
        setAsking(false);
        return;
      }
      const reader = res.body?.getReader();
      if (!reader) return;
      const decoder = new TextDecoder();
      let buf = "";
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const frames = buf.split("\n\n");
        buf = frames.pop() || "";
        for (const frame of frames) {
          let ev = "message";
          let dataStr = "";
          for (const line of frame.split("\n")) {
            if (line.startsWith("event:")) ev = line.slice(6).trim();
            else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
          }
          if (!dataStr) continue;
          const parsed = JSON.parse(dataStr);
          if (ev === "status") {
            setStreamStage(`${parsed.stage}: ${parsed.message}`);
          } else if (ev === "result") {
            setAskResult(parsed);
            toast.success("Đã hoàn tất kiểm chứng trích dẫn!");
            loadHistory();
          } else if (ev === "error") {
            toast.error(parsed.message || "Lỗi xử lý truy vấn");
          }
        }
      }
    } catch {
      toast.error("Không thể kết nối máy chủ API.");
    } finally {
      setAsking(false);
      setStreamStage("");
    }
  };

  const handleUpload = async () => {
    if (!uploadFile) {
      toast.error("Vui lòng chọn tệp tài liệu trước.");
      return;
    }
    setUploading(true);
    try {
      const fd = new FormData();
      fd.append("file", uploadFile);
      fd.append("classification", classification);
      fd.append("enable_office_formats", String(enableOffice));
      fd.append("enable_ocr", String(enableOcr));
      fd.append("persist_to_db", String(useDb));
      fd.append("tenant_slug", activeProfile?.tenant_slug || "abc-corp");
      const res = await fetch("/api/v1/ingestion/upload", {
        method: "POST",
        headers: authHeaders(),
        body: fd,
      });
      const d = await res.json();
      if (!res.ok) {
        toast.error(d.message || "Tải lên thất bại");
      } else {
        toast.success(`Đã nạp ${d.source_file} (${d.total_chunks} chunks)`);
        setUploadFile(null);
        loadDocs();
      }
    } catch {
      toast.error("Lỗi kết nối khi tải tài liệu.");
    } finally {
      setUploading(false);
    }
  };

  const downloadBinary = async (url: string, body: unknown, filename: string) => {
    const res = await fetch(url, {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      toast.error("Không thể xuất tệp.");
      return;
    }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    toast.success(`Đã tải về ${filename}`);
  };

  const handleLogin = async () => {
    const res = await fetch("/api/v1/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tenant_slug: loginTenant, email: loginEmail, password: loginPassword }),
    });
    const d = await res.json();
    if (!res.ok) {
      toast.error(d.message || "Đăng nhập thất bại");
      return;
    }
    localStorage.setItem("rag_jwt", d.access_token);
    setJwtToken(d.access_token);
    toast.success("Đăng nhập JWT thành công!");
  };

  const handleLogout = () => {
    localStorage.removeItem("rag_jwt");
    setJwtToken("");
    toast.success("Đã đăng xuất về chế độ Demo RBAC.");
  };

  const navItems: Array<{ id: TabKey; label: string; icon: React.ReactNode }> = [
    { id: "chat", label: "AI Chat & Trích dẫn", icon: <MessageSquare className="h-4 w-4" /> },
    { id: "docs", label: "Tài liệu & Upload", icon: <FileText className="h-4 w-4" /> },
    { id: "studio", label: "Studio & Workflows", icon: <Sparkles className="h-4 w-4" /> },
    { id: "security", label: "Bảo mật & LLMOps", icon: <ShieldCheck className="h-4 w-4" /> },
    { id: "login", label: "Đăng nhập JWT", icon: <LogIn className="h-4 w-4" /> },
  ];

  return (
    <div className="flex min-h-screen bg-background text-foreground">
      {/* Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col justify-between border-r bg-card p-4 md:flex">
        <div className="space-y-6">
          <div className="flex items-center gap-2.5 px-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-primary text-primary-foreground shadow-sm">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight">Trustworthy RAG</div>
              <div className="text-[11px] text-muted-foreground">shadcn/ui · Enterprise AI</div>
            </div>
          </div>

          <nav className="space-y-1">
            {navItems.map((item) => (
              <button
                key={item.id}
                onClick={() => setTab(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
                  tab === item.id
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
                }`}
              >
                {item.icon}
                <span>{item.label}</span>
              </button>
            ))}
          </nav>
        </div>

        <div className="space-y-2 rounded-lg border bg-muted/50 p-3">
          <label className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            Hồ sơ Quyền (Demo RBAC)
          </label>
          <select
            className="w-full rounded-md border bg-card px-2.5 py-1.5 text-xs"
            value={profileId}
            onChange={(e) => setProfileId(e.target.value)}
          >
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </select>
          {activeProfile && (
            <p className="text-[11px] leading-relaxed text-muted-foreground">{activeProfile.description}</p>
          )}
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b bg-card/95 px-6 py-3">
          <div>
            <h1 className="text-base font-semibold tracking-tight">
              Nền tảng AI Tri thức Doanh nghiệp Có Kiểm chứng
            </h1>
            <p className="text-xs text-muted-foreground">
              PostgreSQL + pgvector (768d) · Evidence-first Citations · Multi-Tenant FORCE RLS
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={healthOk ? "success" : "warning"}>
              <Database className="h-3 w-3" /> {healthText}
            </Badge>
            <Badge tone="secondary">{jwtToken ? "Đã đăng nhập JWT" : "Chế độ Demo RBAC"}</Badge>
            <div className="flex items-center gap-1.5 rounded-full border bg-card px-2.5 py-1 text-xs">
              <Palette className="h-3.5 w-3.5 text-muted-foreground" />
              <select
                className="bg-transparent text-xs font-medium outline-none"
                value={palette}
                onChange={(e) => {
                  setPalette(e.target.value);
                  toast.success("Đã đổi bảng màu giao diện");
                }}
              >
                {PALETTES.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
            <Button variant="outline" size="sm" asChild>
              <a href="/docs" target="_blank" rel="noreferrer">
                <BookOpen className="h-3.5 w-3.5" /> Swagger (/docs)
              </a>
            </Button>
          </div>
        </header>

        <main className="mx-auto w-full max-w-6xl flex-1 p-6">
          {/* TAB 1: CHAT */}
          {tab === "chat" && (
            <div className="grid gap-6 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader>
                  <CardTitle>AI Chat &amp; Citation Viewer (SSE Streaming)</CardTitle>
                  <CardDescription>
                    Mọi câu trả lời đều lọc quyền RBAC/Tenant trước và đối chiếu nguyên văn trích dẫn.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <Textarea
                    value={question}
                    onChange={(e) => setQuestion(e.target.value)}
                    placeholder="Nhập câu hỏi về chính sách nghỉ phép, quy trình IT, bảo mật..."
                    onKeyDown={(e) => {
                      if (e.ctrlKey && e.key === "Enter") handleAsk();
                    }}
                  />
                  <div className="flex flex-wrap items-center gap-3">
                    <Button onClick={() => handleAsk()} disabled={asking}>
                      <Send className="h-4 w-4" /> {asking ? "Đang xử lý..." : "Hỏi & Kiểm chứng"}
                    </Button>
                    <label className="flex items-center gap-2 text-xs text-muted-foreground">
                      <input type="checkbox" checked={useDb} onChange={(e) => setUseDb(e.target.checked)} />
                      Truy vấn Neon PostgreSQL + pgvector
                    </label>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button variant="outline" size="sm" onClick={() => handleAsk("Chính sách nghỉ phép năm của công ty quy định như thế nào?")}>
                      Phép năm (HR)
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => handleAsk("Quy trình xử lý sự cố P1 của phòng IT là gì?")}>
                      SLA sự cố P1 (IT)
                    </Button>
                    <Button variant="outline" size="sm" onClick={() => handleAsk("Giá cổ phiếu công ty ngày mai tăng bao nhiêu?")}>
                      Ngoài phạm vi (Abstain)
                    </Button>
                  </div>

                  {streamStage && (
                    <div className="rounded-md border bg-muted/60 px-3 py-2 text-xs text-muted-foreground">
                      {streamStage}
                    </div>
                  )}

                  {askResult && (
                    <div className="space-y-3 rounded-lg border bg-muted/30 p-4">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={askResult.status === "verified" ? "success" : "warning"}>
                          <CheckCircle2 className="h-3 w-3" /> {askResult.status}
                        </Badge>
                        <span className="text-xs text-muted-foreground">
                          Nguồn: <code>{askResult.data_source}</code> · Kiểm chứng:{" "}
                          <strong>{Math.round((askResult.verification_ratio || 0) * 100)}%</strong>
                        </span>
                      </div>
                      <div className="whitespace-pre-wrap text-sm leading-relaxed">{askResult.answer}</div>
                      {askResult.verified_claims?.length > 0 && (
                        <div className="space-y-2 pt-2">
                          <div className="text-xs font-semibold text-muted-foreground">Trích dẫn đã kiểm chứng:</div>
                          {askResult.verified_claims.map((c, idx) => (
                            <div key={idx} className="rounded-md border bg-card p-3 text-xs">
                              <div className="font-mono text-[11px] text-primary">
                                {c.source_location || `${c.source_file}#chunk-${c.chunk_index ?? 0}`}
                              </div>
                              <div className="mt-1 italic text-muted-foreground">"{c.quote}"</div>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-center justify-between space-y-0">
                  <div>
                    <CardTitle>Lịch sử Hội thoại</CardTitle>
                    <CardDescription>Lưu bền vững trên PostgreSQL</CardDescription>
                  </div>
                  <Button variant="outline" size="sm" onClick={loadHistory}>
                    <RefreshCw className="h-3.5 w-3.5" />
                  </Button>
                </CardHeader>
                <CardContent className="space-y-2.5">
                  {history.length === 0 ? (
                    <p className="text-xs text-muted-foreground">Chưa có lịch sử hội thoại nào.</p>
                  ) : (
                    history.map((item, idx) => (
                      <div key={idx} className="rounded-md border bg-muted/30 p-2.5 text-xs">
                        <div className="font-medium line-clamp-2">{item.question || "Truy vấn RAG"}</div>
                        <div className="mt-1 flex items-center justify-between text-[11px] text-muted-foreground">
                          <Badge tone={item.status === "verified" ? "success" : "secondary"}>{item.status || "ok"}</Badge>
                          <span>{item.created_at?.slice(0, 16).replace("T", " ") || ""}</span>
                        </div>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>
          )}

          {/* TAB 2: DOCS & UPLOAD */}
          {tab === "docs" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Upload &amp; Nạp Tài liệu Đa định dạng</CardTitle>
                  <CardDescription>Hỗ trợ TXT, PDF, DOCX, XLSX, MD, HTML, CSV và OCR PDF scan.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <Input type="file" onChange={(e) => setUploadFile(e.target.files?.[0] || null)} />
                  <div className="grid grid-cols-2 gap-3">
                    <div>
                      <label className="mb-1 block text-xs font-medium">Mức độ bảo mật</label>
                      <select
                        className="h-9 w-full rounded-md border bg-card px-3 text-sm"
                        value={classification}
                        onChange={(e) => setClassification(e.target.value)}
                      >
                        <option value="public">public</option>
                        <option value="internal">internal</option>
                        <option value="confidential">confidential</option>
                        <option value="restricted">restricted</option>
                      </select>
                    </div>
                    <div className="flex flex-col justify-end gap-1.5 text-xs">
                      <label className="flex items-center gap-2">
                        <input type="checkbox" checked={enableOffice} onChange={(e) => setEnableOffice(e.target.checked)} />
                        Cho phép PDF/DOCX/XLSX
                      </label>
                      <label className="flex items-center gap-2">
                        <input type="checkbox" checked={enableOcr} onChange={(e) => setEnableOcr(e.target.checked)} />
                        Bật OCR cho PDF scan
                      </label>
                    </div>
                  </div>
                  <Button onClick={handleUpload} disabled={uploading}>
                    <Upload className="h-4 w-4" /> {uploading ? "Đang nạp..." : "Upload & Nạp tri thức"}
                  </Button>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-center justify-between space-y-0">
                  <div>
                    <CardTitle>Tài liệu được cấp quyền ({docs.length})</CardTitle>
                    <CardDescription>Tự động ẩn toàn bộ tài liệu vượt quyền RBAC/Tenant</CardDescription>
                  </div>
                  <Button variant="outline" size="sm" onClick={loadDocs}>
                    <RefreshCw className="h-3.5 w-3.5" />
                  </Button>
                </CardHeader>
                <CardContent className="space-y-2 max-h-80 overflow-auto">
                  {docs.length === 0 ? (
                    <p className="text-xs text-muted-foreground">Không có tài liệu nào trong phạm vi quyền hiện tại.</p>
                  ) : (
                    docs.map((d) => (
                      <div key={d.id} className="flex items-center justify-between rounded-md border px-3 py-2 text-xs">
                        <span className="font-medium truncate">{d.source_file}</span>
                        <Badge tone="secondary">{d.classification}</Badge>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>
          )}

          {/* TAB 3: STUDIO & WORKFLOWS */}
          {tab === "studio" && (
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Verified Document Studio</CardTitle>
                  <CardDescription>Xuất báo cáo Word (.docx), Markdown có trích dẫn và Quiz đào tạo.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <Input value={studioTopic} onChange={(e) => setStudioTopic(e.target.value)} placeholder="Nhập chủ đề (vd: nghỉ phép)" />
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      onClick={async () => {
                        const r = await fetch("/api/v1/studio/generate-report", {
                          method: "POST",
                          headers: authHeaders({ "Content-Type": "application/json" }),
                          body: JSON.stringify({ title: `Báo cáo ${studioTopic}`, topic: studioTopic, format: "markdown" }),
                        });
                        const d = await r.json();
                        setStudioOut(d.markdown || JSON.stringify(d, null, 2));
                        toast.success("Đã tạo báo cáo Markdown!");
                      }}
                    >
                      Báo cáo Markdown
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() =>
                        downloadBinary(
                          "/api/v1/studio/generate-report",
                          { title: `Báo cáo ${studioTopic}`, topic: studioTopic, format: "docx" },
                          "verified_report.docx"
                        )
                      }
                    >
                      Tải Word (.docx)
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={async () => {
                        const r = await fetch("/api/v1/studio/generate-quiz", {
                          method: "POST",
                          headers: authHeaders({ "Content-Type": "application/json" }),
                          body: JSON.stringify({ topic: studioTopic, num_questions: 3 }),
                        });
                        setStudioOut(JSON.stringify(await r.json(), null, 2));
                        toast.success("Đã tạo bộ câu hỏi Quiz!");
                      }}
                    >
                      Tạo Quiz Đào tạo
                    </Button>
                  </div>
                  <pre className="max-h-60 overflow-auto rounded-md border bg-muted/60 p-3 text-xs whitespace-pre-wrap">{studioOut}</pre>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Agentic Workflows (Diff, Compliance &amp; HITL)</CardTitle>
                  <CardDescription>So sánh phiên bản, kiểm tra tuân thủ và phê duyệt tác vụ an toàn.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="grid grid-cols-2 gap-2">
                    <Textarea value={diffOld} onChange={(e) => setDiffOld(e.target.value)} />
                    <Textarea value={diffNew} onChange={(e) => setDiffNew(e.target.value)} />
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      onClick={async () => {
                        const r = await fetch("/api/v1/rag/workflows/diff", {
                          method: "POST",
                          headers: authHeaders({ "Content-Type": "application/json" }),
                          body: JSON.stringify({ old_label: "Bản 2026", new_label: "Bản 2027", old_text: diffOld, new_text: diffNew }),
                        });
                        setWorkflowOut(JSON.stringify(await r.json(), null, 2));
                        toast.success("Đã so sánh xong 2 phiên bản!");
                      }}
                    >
                      So sánh Diff
                    </Button>
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() =>
                        downloadBinary(
                          "/api/v1/studio/export-comparison-xlsx",
                          { old_label: "Bản 2026", new_label: "Bản 2027", old_text: diffOld, new_text: diffNew },
                          "policy_diff.xlsx"
                        )
                      }
                    >
                      <FileSpreadsheet className="h-3.5 w-3.5" /> Tải Excel (.xlsx)
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={async () => {
                        const r = await fetch("/api/v1/rag/workflows/compliance-audit", {
                          method: "POST",
                          headers: authHeaders({ "Content-Type": "application/json" }),
                          body: JSON.stringify({ draft_text: diffNew, top_k: 3 }),
                        });
                        setWorkflowOut(JSON.stringify(await r.json(), null, 2));
                        toast.success("Đã hoàn tất kiểm tra tuân thủ!");
                      }}
                    >
                      Compliance Audit
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={async () => {
                        const r = await fetch("/api/v1/rag/workflows/actions/draft", {
                          method: "POST",
                          headers: authHeaders({ "Content-Type": "application/json" }),
                          body: JSON.stringify({
                            action_type: "leave_request",
                            title: "Đơn xin nghỉ phép 2 ngày",
                            payload: { days: 2 },
                          }),
                        });
                        const d = await r.json();
                        setWorkflowOut(JSON.stringify(d, null, 2));
                        if (d.action_id) {
                          setHitlActionId(d.action_id);
                          toast.info("Đã tạo bản nháp chờ phê duyệt (HITL)");
                        }
                      }}
                    >
                      Tạo Nháp HITL
                    </Button>
                    {hitlActionId && (
                      <Button
                        size="sm"
                        onClick={async () => {
                          const r = await fetch(`/api/v1/rag/workflows/actions/${hitlActionId}/confirm`, {
                            method: "POST",
                            headers: authHeaders({ "Content-Type": "application/json" }),
                            body: JSON.stringify({ decision: "approve", comment: "Duyệt từ shadcn/ui" }),
                          });
                          setWorkflowOut(JSON.stringify(await r.json(), null, 2));
                          setHitlActionId(null);
                          toast.success("Đã phê duyệt & thực thi tác vụ!");
                        }}
                      >
                        Phê duyệt &amp; Thực thi
                      </Button>
                    )}
                  </div>
                  <pre className="max-h-56 overflow-auto rounded-md border bg-muted/60 p-3 text-xs whitespace-pre-wrap">{workflowOut}</pre>
                </CardContent>
              </Card>
            </div>
          )}

          {/* TAB 4: SECURITY & LLMOPS */}
          {tab === "security" && (
            <Card>
              <CardHeader>
                <CardTitle>Zero-Trust Security, Evaluation &amp; Scale Observability</CardTitle>
                <CardDescription>
                  Chạy Automated Red-Teaming, xuất hồ sơ ISO/IEC 27001 &amp; 42001, xem Golden QA Eval và trạng thái Scale.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    onClick={async () => {
                      const r = await fetch("/api/v1/admin/security/red-team", { method: "POST", headers: authHeaders() });
                      const d = await r.json();
                      setSecOut(JSON.stringify(d, null, 2));
                      toast.success(`Red-Teaming xong — Tỷ lệ chặn: ${Math.round((d.pass_rate || 0) * 100)}%`);
                    }}
                  >
                    <ShieldCheck className="h-4 w-4" /> Chạy Red-Teaming
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={async () => {
                      const r = await fetch("/api/v1/admin/security/compliance-export", { headers: authHeaders() });
                      setSecOut(JSON.stringify(await r.json(), null, 2));
                      toast.success("Đã xuất hồ sơ ISO 27001 & 42001!");
                    }}
                  >
                    Xuất Hồ sơ ISO 27001/42001
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      const r = await fetch("/api/v1/rag/eval/summary", { headers: authHeaders() });
                      setSecOut(JSON.stringify(await r.json(), null, 2));
                      toast.success("Đã chạy bộ Golden QA Evaluation!");
                    }}
                  >
                    <BarChart3 className="h-4 w-4" /> Chạy Golden QA Eval
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      const r = await fetch("/api/v1/admin/llmops/knowledge-gaps", { headers: authHeaders() });
                      setSecOut(JSON.stringify(await r.json(), null, 2));
                    }}
                  >
                    Khoảng trống Tri thức
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={async () => {
                      const r = await fetch("/api/v1/admin/scale-status", { headers: authHeaders() });
                      setSecOut(JSON.stringify(await r.json(), null, 2));
                    }}
                  >
                    Trạng thái Scale
                  </Button>
                </div>
                <pre className="max-h-96 overflow-auto rounded-md border bg-muted/60 p-4 text-xs whitespace-pre-wrap">{secOut}</pre>
              </CardContent>
            </Card>
          )}

          {/* TAB 5: LOGIN */}
          {tab === "login" && (
            <Card className="max-w-md">
              <CardHeader>
                <CardTitle>Đăng nhập Doanh nghiệp (JWT)</CardTitle>
                <CardDescription>Xác thực bằng tài khoản PostgreSQL để dùng JWT thay cho Demo RBAC.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <Input value={loginTenant} onChange={(e) => setLoginTenant(e.target.value)} placeholder="Tenant slug (vd: abc-corp)" />
                <Input type="email" value={loginEmail} onChange={(e) => setLoginEmail(e.target.value)} placeholder="Email doanh nghiệp" />
                <Input type="password" value={loginPassword} onChange={(e) => setLoginPassword(e.target.value)} placeholder="Mật khẩu" />
                <div className="flex gap-2">
                  <Button onClick={handleLogin}>Đăng nhập</Button>
                  <Button variant="outline" onClick={handleLogout}>Đăng xuất</Button>
                </div>
              </CardContent>
            </Card>
          )}
        </main>
      </div>
    </div>
  );
}

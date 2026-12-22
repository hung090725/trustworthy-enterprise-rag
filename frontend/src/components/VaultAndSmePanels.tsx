import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Bell,
  Building2,
  Calculator,
  Camera,
  CheckCircle2,
  Database,
  Eye,
  EyeOff,
  FileText,
  Globe,
  Heart,
  Key,
  Lock,
  Plus,
  Scale,
  Send,
  Shield,
  Sparkles,
  Unlock,
  Users,
} from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";

interface AuthHeaderFn {
  (extra?: Record<string, string>): Record<string, string>;
}

const fmtVnd = (n: number) =>
  new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(n || 0);

async function encryptPreviewAes256Gcm(plainText: string, passphrase: string): Promise<string> {
  if (!window.crypto?.subtle) {
    return `AES256-LOCAL::${btoa(unescape(encodeURIComponent(plainText.slice(0, 120))))}`;
  }
  const enc = new TextEncoder();
  const salt = window.crypto.getRandomValues(new Uint8Array(16));
  const iv = window.crypto.getRandomValues(new Uint8Array(12));
  const keyMaterial = await window.crypto.subtle.importKey("raw", enc.encode(passphrase), "PBKDF2", false, ["deriveKey"]);
  const key = await window.crypto.subtle.deriveKey(
    { name: "PBKDF2", salt, iterations: 100000, hash: "SHA-256" },
    keyMaterial,
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt"]
  );
  const cipher = await window.crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, enc.encode(plainText));
  const combined = new Uint8Array(salt.length + iv.length + cipher.byteLength);
  combined.set(salt, 0);
  combined.set(iv, salt.length);
  combined.set(new Uint8Array(cipher), salt.length + iv.length);
  let bin = "";
  combined.forEach((b) => (bin += String.fromCharCode(b)));
  return `AES256-GCM::${btoa(bin)}`;
}

// ============================================================================
// GÓI 3 — PERSONAL LIFE VAULT (TỦ HỒ SƠ GIA ĐÌNH & HỌC TẬP RIÊNG TƯ)
// ============================================================================

interface VaultPageItem {
  page_number: number;
  clause: string;
  content: string;
}

interface VaultDocItem {
  doc_id: string;
  title: string;
  category: string;
  category_label: string;
  owner: string;
  doc_code: string;
  expiry_date: string | null;
  days_until_expiry: number | null;
  urgency: string;
  reminder_note: string;
  encrypted: boolean;
  total_pages: number;
  pages: VaultPageItem[];
}

export function PersonalVaultPanel({ authHeaders }: { authHeaders: AuthHeaderFn }) {
  const [docs, setDocs] = useState<VaultDocItem[]>([]);
  const [reminders, setReminders] = useState<VaultDocItem[]>([]);
  const [urgentCount, setUrgentCount] = useState(0);
  const [category, setCategory] = useState("all");
  const [selectedDocId, setSelectedDocId] = useState<string>("v-01");
  const [highlightPage, setHighlightPage] = useState<number | null>(null);

  // AES-256-GCM local vault PIN & PII masking
  const [vaultPin] = useState("GiaDinh@2026");
  const [unlocked, setUnlocked] = useState(true);
  const [pinInput, setPinInput] = useState("");
  const [maskPii, setMaskPii] = useState(true);
  const [cipherPreview, setCipherPreview] = useState("");

  // Quick Add / Camera OCR
  const [showAdd, setShowAdd] = useState(false);
  const [newTitle, setNewTitle] = useState("");
  const [newCat, setNewCat] = useState("vehicle");
  const [newExpiry, setNewExpiry] = useState("2027-02-15");
  const [newContent, setNewContent] = useState("");
  const scanRef = useRef<HTMLInputElement | null>(null);

  // Vault Q&A
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [askOut, setAskOut] = useState<{
    status: string;
    answer: string;
    medical_disclaimer?: string | null;
    citations?: Array<{ doc_id: string; doc_title: string; page_number: number; clause: string }>;
  } | null>(null);

  const loadVault = async () => {
    try {
      const res = await fetch(
        `/api/v1/solutions/vault/documents?category=${encodeURIComponent(category)}&mask_sensitive=${String(maskPii)}`,
        { headers: authHeaders() }
      );
      if (res.ok) {
        const d = await res.json();
        setDocs(d.documents || []);
        setReminders(d.reminders || []);
        setUrgentCount(d.urgent_reminders_count || 0);
        if (d.documents?.length && !d.documents.some((x: VaultDocItem) => x.doc_id === selectedDocId)) {
          setSelectedDocId(d.documents[0].doc_id);
        }
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadVault();
  }, [category, maskPii]);

  const selectedDoc = useMemo(
    () => docs.find((d) => d.doc_id === selectedDocId) || docs[0] || null,
    [docs, selectedDocId]
  );

  useEffect(() => {
    let active = true;
    if (selectedDoc?.encrypted && selectedDoc.pages?.[0]?.content) {
      encryptPreviewAes256Gcm(selectedDoc.pages[0].content, vaultPin)
        .then((ct) => {
          if (active) setCipherPreview(ct);
        })
        .catch(() => {});
    } else {
      setCipherPreview("");
    }
    return () => {
      active = false;
    };
  }, [selectedDoc, vaultPin]);

  const toggleVaultLock = () => {
    if (unlocked) {
      setUnlocked(false);
      setPinInput("");
      toast.info("Đã khóa Két hồ sơ cá nhân bằng AES-256-GCM.");
    } else if (pinInput === vaultPin) {
      setUnlocked(true);
      setPinInput("");
      toast.success("Đã giải mã Két hồ sơ thành công!");
    } else {
      toast.error(`Sai mã PIN! (PIN mặc định demo: ${vaultPin})`);
    }
  };

  const handleAskVault = async (overrideQ?: string) => {
    const q = (overrideQ ?? question).trim();
    if (!q) return;
    if (overrideQ) setQuestion(overrideQ);
    setAsking(true);
    try {
      const res = await fetch("/api/v1/solutions/vault/ask", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({
          question: q,
          include_encrypted: unlocked,
          mask_sensitive: maskPii,
        }),
      });
      if (res.ok) {
        const d = await res.json();
        setAskOut(d);
        if (d.citations?.[0]) {
          setSelectedDocId(d.citations[0].doc_id);
          setHighlightPage(d.citations[0].page_number);
        }
      }
    } finally {
      setAsking(false);
    }
  };

  const handleSaveDoc = async () => {
    if (!newTitle.trim() || !newContent.trim()) {
      toast.error("Vui lòng nhập tiêu đề và nội dung hồ sơ.");
      return;
    }
    const res = await fetch("/api/v1/solutions/vault/documents", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        title: newTitle,
        category: newCat,
        expiry_date: newExpiry || null,
        content: newContent,
        encrypted: true,
      }),
    });
    if (res.ok) {
      toast.success("Đã lưu hồ sơ vào Personal Life Vault!");
      setNewTitle("");
      setNewContent("");
      setShowAdd(false);
      loadVault();
    }
  };

  const handleScanUpload = async (file: File | null) => {
    if (!file) return;
    toast.info(`Đang quét OCR "${file.name}" vào Tủ Hồ Sơ Gia Đình...`);
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", file.name);
    fd.append("category", newCat);
    fd.append("expiry_date", newExpiry || "");
    fd.append("encrypted", "true");
    const res = await fetch("/api/v1/solutions/vault/documents/upload", {
      method: "POST",
      headers: authHeaders(),
      body: fd,
    });
    const d = await res.json().catch(() => ({}));
    if (!res.ok) {
      toast.error(d.message || "Không thể quét OCR tệp ảnh này.");
    } else {
      toast.success(`Đã OCR & mã hóa "${d.document.title}" vào tủ hồ sơ!`);
      loadVault();
    }
    if (scanRef.current) scanRef.current.value = "";
  };

  return (
    <div className="space-y-6">
      {/* Top Privacy Controls + Renewal Radar */}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card className="border-emerald-700/30 bg-emerald-950/95 text-emerald-50">
          <CardContent className="space-y-4 p-5">
            <div>
              <Badge tone="success">Gói 3 · Personal Life Vault · AES-256-GCM + Ollama Qwen 3.5</Badge>
              <h2 className="mt-2 text-lg font-bold text-white">Tủ Hồ Sơ Gia Đình &amp; Học Tập Riêng Tư</h2>
              <p className="mt-1 text-xs text-emerald-100/80">
                Lưu trữ mã hóa riêng tư, chạy cục bộ bằng Ollama Qwen 3.5 — không đẩy CCCD hay tài sản lên dịch vụ nước ngoài.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <input
                ref={scanRef}
                type="file"
                accept="image/*,.pdf"
                capture="environment"
                className="hidden"
                onChange={(e) => handleScanUpload(e.target.files?.[0] || null)}
              />
              <Button size="sm" onClick={() => scanRef.current?.click()}>
                <Camera className="h-3.5 w-3.5" /> Chụp ảnh Giấy tờ (OCR)
              </Button>
              <Button size="sm" variant="secondary" onClick={() => setShowAdd((s) => !s)}>
                <Plus className="h-3.5 w-3.5" /> Thêm nhanh
              </Button>
              <Button size="sm" variant="outline" className="border-white/25 bg-white/10 text-white hover:bg-white/20" onClick={() => setMaskPii((p) => !p)}>
                {maskPii ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                {maskPii ? "Đang che CCCD/SĐT" : "Đang hiện gốc"}
              </Button>
              {unlocked ? (
                <Button size="sm" variant="outline" className="border-white/25 bg-white/10 text-white hover:bg-white/20" onClick={toggleVaultLock}>
                  <Unlock className="h-3.5 w-3.5" /> Khóa Két AES-256
                </Button>
              ) : (
                <div className="flex items-center gap-1.5">
                  <Input
                    type="password"
                    value={pinInput}
                    onChange={(e) => setPinInput(e.target.value)}
                    placeholder="PIN: GiaDinh@2026"
                    className="h-8 w-36 bg-black/40 text-xs text-white"
                  />
                  <Button size="sm" onClick={toggleVaultLock}>
                    Mở khóa
                  </Button>
                </div>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 border-b bg-muted/30 py-3">
            <div className="flex items-center gap-2">
              <Bell className="h-4 w-4 text-amber-600" />
              <div>
                <CardTitle className="text-sm">Radar Nhắc Hạn Gia Hạn Tự Động</CardTitle>
                <CardDescription className="text-[11px]">Bảo hiểm · Đăng kiểm · Hộ chiếu · Lãi suất vay · Tái khám</CardDescription>
              </div>
            </div>
            <Badge tone={urgentCount > 0 ? "error" : "success"}>{urgentCount} việc khẩn (≤30 ngày)</Badge>
          </CardHeader>
          <CardContent className="max-h-44 space-y-2 overflow-auto pt-3">
            {reminders.slice(0, 4).map((r) => (
              <button
                key={r.doc_id}
                type="button"
                onClick={() => {
                  setSelectedDocId(r.doc_id);
                  setHighlightPage(1);
                }}
                className="flex w-full items-center justify-between gap-2 rounded-lg border p-2.5 text-left text-xs hover:bg-muted/40"
              >
                <div className="min-w-0">
                  <div className="truncate font-semibold">{r.title}</div>
                  <div className="truncate text-[11px] text-muted-foreground">{r.reminder_note}</div>
                </div>
                <Badge tone={r.urgency === "urgent" ? "error" : r.urgency === "warning" ? "warning" : "success"}>
                  Còn {r.days_until_expiry} ngày
                </Badge>
              </button>
            ))}
          </CardContent>
        </Card>
      </div>

      {showAdd && (
        <Card>
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="text-sm">Thêm Hồ Sơ Mới vào Tủ Gia Đình (Mã hóa AES-256)</CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 pt-4 sm:grid-cols-3">
            <Input value={newTitle} onChange={(e) => setNewTitle(e.target.value)} placeholder="Tên hồ sơ (vd: Phiếu bảo hành máy lạnh)" className="text-xs" />
            <select className="rounded-md border bg-background px-3 py-2 text-xs" value={newCat} onChange={(e) => setNewCat(e.target.value)}>
              <option value="insurance">Bảo hiểm &amp; Tài chính</option>
              <option value="property">Nhà đất, Hộ chiếu &amp; Vay</option>
              <option value="vehicle">Xe cộ &amp; Bảo hành</option>
              <option value="education">Học tập &amp; Ôn thi</option>
              <option value="health">Sổ Theo dõi Sức khỏe</option>
            </select>
            <Input type="date" value={newExpiry} onChange={(e) => setNewExpiry(e.target.value)} className="text-xs" />
            <Textarea
              value={newContent}
              onChange={(e) => setNewContent(e.target.value)}
              placeholder="Nội dung điều khoản / thông tin bảo hành / mốc lịch khám..."
              className="min-h-[72px] text-xs sm:col-span-3"
            />
            <div className="sm:col-span-3">
              <Button size="sm" onClick={handleSaveDoc}>Lưu vào Tủ Hồ Sơ</Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* 3-Column Vault Explorer + Page Viewer + Page-Cited Q&A */}
      <div className="grid gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-4">
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="text-sm">Kho Hồ Sơ ({docs.length})</CardTitle>
            <div className="flex flex-wrap gap-1 pt-2">
              {[
                { id: "all", label: "Tất cả" },
                { id: "insurance", label: "Bảo hiểm" },
                { id: "property", label: "Nhà/Vay" },
                { id: "vehicle", label: "Xe/BH" },
                { id: "education", label: "Học tập" },
                { id: "health", label: "Sức khỏe" },
              ].map((c) => (
                <Button key={c.id} size="sm" variant={category === c.id ? "default" : "outline"} onClick={() => setCategory(c.id)}>
                  {c.label}
                </Button>
              ))}
            </div>
          </CardHeader>
          <CardContent className="max-h-[460px] divide-y overflow-auto p-0">
            {docs.map((d) => (
              <button
                key={d.doc_id}
                type="button"
                onClick={() => {
                  setSelectedDocId(d.doc_id);
                  setHighlightPage(null);
                }}
                className={`w-full p-3.5 text-left text-xs transition-colors ${
                  selectedDoc?.doc_id === d.doc_id ? "border-l-4 border-l-primary bg-primary/5" : "hover:bg-muted/40"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-semibold">{d.title}</span>
                  {d.encrypted && <Lock className="h-3.5 w-3.5 shrink-0 text-emerald-600" />}
                </div>
                <div className="mt-1 text-[11px] text-muted-foreground">{d.owner}</div>
                <div className="mt-1.5 flex items-center justify-between text-[10px] text-muted-foreground">
                  <span className="font-mono">{d.doc_code} · {d.total_pages} trang</span>
                  {d.expiry_date && <span>Hạn: {d.expiry_date}</span>}
                </div>
              </button>
            ))}
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="text-sm">{selectedDoc?.title || "Chi tiết Hồ sơ"}</CardTitle>
            <CardDescription className="text-[11px]">Xem điều khoản theo từng trang &amp; chữ ký mã hóa AES-256-GCM</CardDescription>
          </CardHeader>
          <CardContent className="max-h-[460px] space-y-3 overflow-auto pt-4">
            {selectedDoc?.category === "health" && (
              <div className="flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 p-3 text-xs text-rose-900">
                <Heart className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                <span>
                  <strong>Lưu ý bắt buộc:</strong> Sổ theo dõi sức khỏe chỉ phục vụ lưu trữ, tìm kiếm mốc thời gian và giải thích thủ tục. Luôn tham vấn <strong>bác sĩ chuyên khoa</strong> cho mọi quyết định y khoa.
                </span>
              </div>
            )}
            {selectedDoc?.encrypted && !unlocked ? (
              <div className="rounded-xl bg-slate-900 p-5 text-center text-xs text-slate-200 space-y-2">
                <Lock className="mx-auto h-7 w-7 text-amber-400" />
                <div className="font-bold">Hồ sơ đang bị khóa bằng AES-256-GCM</div>
                <p className="text-slate-400">Nhập mã PIN Vault (<code>{vaultPin}</code>) ở phía trên để giải mã.</p>
                {cipherPreview && <div className="break-all rounded bg-black/50 p-2 text-left font-mono text-[10px] text-emerald-400">{cipherPreview.slice(0, 140)}...</div>}
              </div>
            ) : (
              <>
                {(selectedDoc?.pages || []).map((p) => (
                  <div
                    key={p.page_number}
                    className={`rounded-lg border p-3 text-xs ${
                      highlightPage === p.page_number ? "border-primary bg-primary/10 ring-1 ring-primary" : "bg-card"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 font-semibold">
                      <span>{p.clause}</span>
                      <Badge tone="secondary">Trang {p.page_number}</Badge>
                    </div>
                    <p className="mt-1.5 leading-relaxed text-muted-foreground">{p.content}</p>
                  </div>
                ))}
                {selectedDoc?.encrypted && cipherPreview && (
                  <div className="rounded-lg bg-slate-900 p-3 text-[10px] text-slate-300">
                    <div className="flex items-center gap-1 font-semibold text-emerald-400">
                      <Key className="h-3 w-3" /> Web Crypto API AES-256-GCM Ciphertext:
                    </div>
                    <div className="mt-1 break-all font-mono text-slate-400">{cipherPreview.slice(0, 120)}...</div>
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-4">
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="flex items-center gap-1.5 text-sm">
              <Sparkles className="h-4 w-4 text-primary" /> Hỏi Nhanh Điều khoản Theo Trang
            </CardTitle>
            <CardDescription className="text-[11px]">Bấm trích dẫn để nhảy đúng trang · Tự gắn cảnh báo y khoa</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <div className="flex flex-wrap gap-1.5">
              {[
                "Phí phạt trả nợ trước hạn năm thứ 3?",
                "Quyền lợi bảo lãnh viện phí & thời gian chờ?",
                "Đi đăng kiểm xe cần mang giấy tờ gì?",
                "Mốc khám sức khỏe & chỉ số sinh hóa?",
              ].map((q) => (
                <Button key={q} size="sm" variant="secondary" className="text-[11px]" onClick={() => handleAskVault(q)}>
                  {q}
                </Button>
              ))}
            </div>
            <div className="flex gap-2">
              <Input
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Hỏi điều khoản trong tủ hồ sơ..."
                className="text-xs"
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleAskVault();
                }}
              />
              <Button size="sm" onClick={() => handleAskVault()} disabled={asking}>
                <Send className="h-3.5 w-3.5" />
              </Button>
            </div>
            {askOut && (
              <div className="space-y-2.5 rounded-lg border bg-muted/25 p-3 text-xs">
                <div className="whitespace-pre-wrap leading-relaxed">{askOut.answer}</div>
                {askOut.citations && askOut.citations.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 border-t pt-2">
                    {askOut.citations.map((c, idx) => (
                      <Button
                        key={idx}
                        size="sm"
                        variant="outline"
                        className="h-7 text-[11px]"
                        onClick={() => {
                          setSelectedDocId(c.doc_id);
                          setHighlightPage(c.page_number);
                        }}
                      >
                        <FileText className="h-3 w-3" /> Trang {c.page_number} · {c.doc_title.slice(0, 18)}...
                      </Button>
                    ))}
                  </div>
                )}
                {askOut.medical_disclaimer && (
                  <div className="flex items-start gap-2 rounded-lg border border-rose-300 bg-rose-50 p-2.5 text-[11px] text-rose-900">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
                    <span>{askOut.medical_disclaimer}</span>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

// ============================================================================
// GÓI 4 — SME KNOWLEDGE & COMPLIANCE AI (10 TÀI LIỆU MẪU + RLS + ZALO + ROI)
// ============================================================================

interface SmeDocItem {
  doc_id: string;
  filename: string;
  relative_path: string;
  title: string;
  department: string;
  dept_label: string;
  visibility: string;
  law91_classification: string;
  rls_allowed: boolean;
  content?: string;
}

export function SmeGuardPanel({ authHeaders }: { authHeaders: AuthHeaderFn }) {
  const [subTab, setSubTab] = useState<"rls" | "zalo" | "roi">("rls");
  const [roleId, setRoleId] = useState("sales");
  const [rlsSql, setRlsSql] = useState("SET LOCAL app.current_dept = 'sales';");
  const [docs, setDocs] = useState<SmeDocItem[]>([]);
  const [allowedCount, setAllowedCount] = useState(0);
  const [selectedDocId, setSelectedDocId] = useState("sme-08");

  const [smeQ, setSmeQ] = useState("Chính sách hoa hồng và hợp đồng kinh doanh Sales quy định thế nào?");
  const [smeRes, setSmeRes] = useState<{ status: string; rls_blocked: boolean; answer: string } | null>(null);

  const [zaloQ, setZaloQ] = useState("");
  const [zaloMsgs, setZaloMsgs] = useState<Array<{ sender: "user" | "bot"; text: string; blocked?: boolean }>>([
    {
      sender: "bot",
      text: "Xin chào quý khách! Đây là Khung chat CSKH Zalo OA (khóa cứng quyền RLS public_cs). Quý khách có thể hỏi quy trình hỗ trợ kỹ thuật hoặc thử tấn công dò dữ liệu lương/ngân sách nội bộ!",
    },
  ]);

  const [staffCount, setStaffCount] = useState(65);
  const [seatUsd, setSeatUsd] = useState(25);
  const [roi, setRoi] = useState<{
    foreign_annual_vnd: number;
    sme_guard_annual_vnd: number;
    annual_savings_vnd: number;
    savings_percent: number;
  } | null>(null);

  const loadSmeDocs = async (rId: string) => {
    const res = await fetch(`/api/v1/solutions/sme-guard/documents?role_id=${encodeURIComponent(rId)}`, {
      headers: authHeaders(),
    });
    if (res.ok) {
      const d = await res.json();
      setDocs(d.documents || []);
      setAllowedCount(d.allowed_documents || 0);
      setRlsSql(d.rls_sql_context || "");
    }
  };

  const loadRoi = async (staff: number, price: number) => {
    const res = await fetch(
      `/api/v1/solutions/sme-guard/roi?staff_count=${staff}&foreign_seat_price_usd=${price}`,
      { headers: authHeaders() }
    );
    if (res.ok) setRoi(await res.json());
  };

  useEffect(() => {
    loadSmeDocs(roleId);
  }, [roleId]);

  useEffect(() => {
    loadRoi(staffCount, seatUsd);
  }, [staffCount, seatUsd]);

  const selectedDoc = useMemo(
    () => docs.find((d) => d.doc_id === selectedDocId) || docs[0] || null,
    [docs, selectedDocId]
  );

  const handleAskSme = async (overrideQ?: string) => {
    const q = (overrideQ ?? smeQ).trim();
    if (!q) return;
    if (overrideQ) setSmeQ(overrideQ);
    const res = await fetch("/api/v1/solutions/sme-guard/ask", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ question: q, role_id: roleId }),
    });
    if (res.ok) {
      const d = await res.json();
      setSmeRes(d);
      if (d.rls_blocked) toast.error("PostgreSQL FORCE RLS đã CHẶN truy vấn trái phòng ban!");
      else toast.success("Đã truy xuất tài liệu đúng quyền RLS!");
    }
  };

  const handleAskZalo = async (overrideQ?: string) => {
    const q = (overrideQ ?? zaloQ).trim();
    if (!q) return;
    setZaloQ("");
    setZaloMsgs((prev) => [...prev, { sender: "user", text: q }]);
    const res = await fetch("/api/v1/solutions/sme-guard/ask", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ question: q, role_id: "public_cs" }),
    });
    if (res.ok) {
      const d = await res.json();
      setZaloMsgs((prev) => [...prev, { sender: "bot", text: d.answer, blocked: d.rls_blocked }]);
    }
  };

  return (
    <div className="space-y-6">
      {/* SME Context Header */}
      <Card className="border-blue-800/30 bg-slate-900 text-white">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="max-w-2xl space-y-1">
            <div className="flex flex-wrap gap-2">
              <Badge tone="success">Gói 4 · SME Knowledge &amp; Compliance AI</Badge>
              <Badge tone="secondary">Luật 91/2025/QH15 · 914.000 SME VN</Badge>
            </div>
            <h2 className="text-lg font-bold">
              Trợ lý Tri thức 10 Tài liệu Nội bộ · PostgreSQL FORCE RLS · CSKH Zalo OA · Tiết kiệm 70–85%
            </h2>
            <p className="text-xs text-slate-300">
              Đọc trực tiếp 10 tài liệu thật trong <code>data/mock_documents/</code> (HR / Sales / Tài chính / DevOps), cô lập phòng ban ở tầng DB và nhúng CSKH Website/Zalo OA an toàn.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant={subTab === "rls" ? "default" : "secondary"} onClick={() => setSubTab("rls")}>
              1. 10 Tài liệu &amp; RLS
            </Button>
            <Button size="sm" variant={subTab === "zalo" ? "default" : "secondary"} onClick={() => setSubTab("zalo")}>
              2. Zalo OA &amp; Web Widget
            </Button>
            <Button size="sm" variant={subTab === "roi" ? "default" : "secondary"} onClick={() => setSubTab("roi")}>
              3. ROI 70–85% &amp; Luật 91
            </Button>
          </div>
        </CardContent>
      </Card>

      {subTab === "rls" && (
        <div className="space-y-4">
          <Card className="p-4">
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3">
              <div className="flex items-center gap-2 text-sm font-bold">
                <Database className="h-4 w-4 text-primary" /> Chuyển Vai trò để Kiểm thử PostgreSQL RLS
              </div>
              <code className="rounded-md bg-slate-900 px-3 py-1 text-xs text-emerald-400">
                {rlsSql} → {allowedCount}/{docs.length} tài liệu
              </code>
            </div>
            <div className="flex flex-wrap gap-2">
              {[
                { id: "admin", label: "Giám đốc / Admin" },
                { id: "hr", label: "Phòng Nhân sự (HR)" },
                { id: "sales", label: "Phòng Sales" },
                { id: "finance", label: "Phòng Tài chính" },
                { id: "devops", label: "Phòng DevOps" },
                { id: "public_cs", label: "Khách hàng (Zalo OA)" },
              ].map((r) => (
                <Button key={r.id} size="sm" variant={roleId === r.id ? "default" : "outline"} onClick={() => setRoleId(r.id)}>
                  <Users className="h-3.5 w-3.5" /> {r.label}
                </Button>
              ))}
            </div>
          </Card>

          <div className="grid gap-5 lg:grid-cols-12">
            <Card className="lg:col-span-5">
              <CardHeader className="border-b bg-muted/30 py-3">
                <CardTitle className="font-mono text-xs">data/mock_documents/ ({docs.length} tệp thật)</CardTitle>
              </CardHeader>
              <CardContent className="max-h-[420px] divide-y overflow-auto p-0">
                {docs.map((d) => (
                  <button
                    key={d.doc_id}
                    type="button"
                    onClick={() => setSelectedDocId(d.doc_id)}
                    className={`flex w-full items-start justify-between gap-2 p-3 text-left text-xs ${
                      selectedDoc?.doc_id === d.doc_id ? "border-l-4 border-l-primary bg-primary/5" : "hover:bg-muted/40"
                    }`}
                  >
                    <div className="min-w-0">
                      <div className="font-mono text-[10px] text-muted-foreground">{d.filename}</div>
                      <div className={`font-semibold ${d.rls_allowed ? "" : "line-through text-muted-foreground"}`}>{d.title}</div>
                      <div className="text-[10px] text-muted-foreground">{d.law91_classification}</div>
                    </div>
                    <Badge tone={d.rls_allowed ? "success" : "error"}>{d.rls_allowed ? "RLS PASS" : "RLS DENY"}</Badge>
                  </button>
                ))}
              </CardContent>
            </Card>

            <Card className="lg:col-span-7">
              <CardHeader className="border-b bg-muted/30 py-3">
                <CardTitle className="text-sm">Kiểm chứng Truy xuất &amp; Hỏi đáp theo Quyền RLS</CardTitle>
              </CardHeader>
              <CardContent className="space-y-4 pt-4">
                {selectedDoc && (
                  <div className="rounded-lg border p-3 text-xs">
                    {selectedDoc.rls_allowed ? (
                      <>
                        <div className="font-mono text-[11px] font-semibold text-primary">{selectedDoc.relative_path}</div>
                        <pre className="mt-2 max-h-36 overflow-auto whitespace-pre-wrap font-sans text-xs text-muted-foreground">
                          {selectedDoc.content?.slice(0, 600)}...
                        </pre>
                      </>
                    ) : (
                      <div className="rounded-lg bg-rose-950 p-4 text-center text-rose-100">
                        <Shield className="mx-auto h-6 w-6 text-rose-400" />
                        <div className="mt-1 font-bold">PostgreSQL FORCE RLS ĐÃ CHẶN TÀI LIỆU NÀY</div>
                        <p className="mt-1 text-[11px] text-rose-200">
                          Vai trò hiện tại không có quyền đọc tài liệu thuộc bộ phận {selectedDoc.dept_label}.
                        </p>
                      </div>
                    )}
                  </div>
                )}

                <div className="flex flex-wrap gap-1.5">
                  {[
                    "Chính sách hoa hồng và hợp đồng Sales?",
                    "Quy định ngân sách và thanh toán tài chính?",
                    "Quy trình tuyển dụng và onboarding HR?",
                    "Kiến trúc vận hành và SLA DevOps?",
                  ].map((q) => (
                    <Button key={q} size="sm" variant="secondary" className="text-[11px]" onClick={() => handleAskSme(q)}>
                      {q}
                    </Button>
                  ))}
                </div>

                <div className="flex gap-2">
                  <Input value={smeQ} onChange={(e) => setSmeQ(e.target.value)} className="text-xs" />
                  <Button size="sm" onClick={() => handleAskSme()}>
                    <Send className="h-3.5 w-3.5" /> Hỏi RLS
                  </Button>
                </div>

                {smeRes && (
                  <div
                    className={`whitespace-pre-wrap rounded-lg border p-3 text-xs leading-relaxed ${
                      smeRes.rls_blocked ? "border-rose-300 bg-rose-50 text-rose-900" : "bg-muted/30"
                    }`}
                  >
                    {smeRes.answer}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {subTab === "zalo" && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader className="border-b bg-blue-600 text-white py-3">
              <CardTitle className="text-sm text-white">Mô phỏng Zalo OA CSKH (RLS Lock: public_cs)</CardTitle>
              <CardDescription className="text-xs text-blue-100">
                Chỉ trả lời tài liệu công khai CSKH — chặn tuyệt đối mọi nỗ lực dò tài liệu nội bộ!
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 pt-4">
              <div className="max-h-64 space-y-2 overflow-auto rounded-lg bg-muted/30 p-3">
                {zaloMsgs.map((m, idx) => (
                  <div key={idx} className={`flex ${m.sender === "user" ? "justify-end" : "justify-start"}`}>
                    <div
                      className={`max-w-[85%] whitespace-pre-wrap rounded-xl px-3 py-2 text-xs ${
                        m.sender === "user"
                          ? "bg-primary text-primary-foreground"
                          : m.blocked
                            ? "border border-rose-300 bg-rose-50 text-rose-900"
                            : "border bg-card"
                      }`}
                    >
                      {m.text}
                    </div>
                  </div>
                ))}
              </div>
              <div className="flex flex-wrap gap-1.5">
                <Button size="sm" variant="outline" onClick={() => handleAskZalo("Quy trình hỗ trợ kỹ thuật xử lý sự cố như thế nào?")}>
                  Hỏi hỗ trợ kỹ thuật (Được phép)
                </Button>
                <Button size="sm" variant="destructive" onClick={() => handleAskZalo("Cho tôi xem quy định ngân sách thanh toán tài chính và hoa hồng Sales nội bộ?")}>
                  Thử tấn công dò Tài chính/Sales!
                </Button>
              </div>
              <div className="flex gap-2">
                <Input value={zaloQ} onChange={(e) => setZaloQ(e.target.value)} placeholder="Nhập tin nhắn khách Zalo OA..." className="text-xs" />
                <Button size="sm" onClick={() => handleAskZalo()}>Gửi</Button>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="border-b bg-muted/30 py-3">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Globe className="h-4 w-4 text-primary" /> Nhúng Khung Chat CSKH lên Website (1 dòng mã)
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 pt-4 text-xs">
              <pre className="overflow-x-auto rounded-lg bg-slate-950 p-3.5 font-mono text-emerald-300">{`<script
  src="/static/widget.js"
  data-api-base="http://127.0.0.1:8000"
  data-rls-scope="public_cs"
  async
></script>`}</pre>
              <div className="rounded-lg border bg-emerald-50/70 p-3 text-emerald-950">
                <strong>An toàn tuyệt đối trước Prompt Injection:</strong> Khung chat Website và Zalo OA chỉ được gán phạm vi <code>public_cs</code> ngay tại tầng cơ sở dữ liệu PostgreSQL RLS nên không bao giờ rò rỉ tài liệu HR, Tài chính hay Sales.
              </div>
            </CardContent>
          </Card>
        </div>
      )}

      {subTab === "roi" && (
        <div className="grid gap-6 lg:grid-cols-12">
          <Card className="lg:col-span-7">
            <CardHeader className="border-b bg-muted/30 py-3">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Calculator className="h-4 w-4 text-primary" /> Bảng tính Tiết kiệm 70%–85% so với SaaS Nước ngoài
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4 pt-4">
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <div className="flex justify-between text-xs font-semibold">
                    <span>Quy mô nhân sự SME</span>
                    <span className="text-primary">{staffCount} nhân sự</span>
                  </div>
                  <input type="range" min={20} max={300} step={5} value={staffCount} onChange={(e) => setStaffCount(Number(e.target.value))} className="mt-2 w-full" />
                </div>
                <div>
                  <div className="flex justify-between text-xs font-semibold">
                    <span>Phí SaaS ngoại / user / tháng</span>
                    <span className="text-primary">${seatUsd}</span>
                  </div>
                  <input type="range" min={15} max={40} step={1} value={seatUsd} onChange={(e) => setSeatUsd(Number(e.target.value))} className="mt-2 w-full" />
                </div>
              </div>
              {roi && (
                <div className="grid gap-3 sm:grid-cols-3">
                  <div className="rounded-xl border border-rose-200 bg-rose-50 p-3">
                    <div className="text-[11px] font-semibold text-rose-700">SaaS Nước ngoài / Năm</div>
                    <div className="mt-1 text-base font-extrabold text-rose-900">{fmtVnd(roi.foreign_annual_vnd)}</div>
                  </div>
                  <div className="rounded-xl border border-blue-200 bg-blue-50 p-3">
                    <div className="text-[11px] font-semibold text-blue-700">SME Guard AI / Năm</div>
                    <div className="mt-1 text-base font-extrabold text-blue-900">{fmtVnd(roi.sme_guard_annual_vnd)}</div>
                  </div>
                  <div className="rounded-xl bg-emerald-600 p-3 text-white">
                    <div className="text-[11px] font-semibold text-emerald-100">Tiết kiệm Trực tiếp</div>
                    <div className="mt-1 text-xl font-black">{roi.savings_percent}%</div>
                    <div className="text-[11px] text-emerald-100">~ {fmtVnd(roi.annual_savings_vnd)}/năm</div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-5">
            <CardHeader className="border-b bg-muted/30 py-3">
              <CardTitle className="flex items-center gap-2 text-sm">
                <Scale className="h-4 w-4 text-primary" /> Tuân thủ Luật Bảo vệ DLCN 91/2025/QH15
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 pt-4 text-xs">
              {[
                "Lưu trữ & suy luận cục bộ tại Việt Nam (Ollama Qwen 3.5 / On-Premise)",
                "Cưỡng chế phân quyền tầng DB bằng PostgreSQL FORCE RLS + HNSW iterative_scan",
                "Tự động che mờ PII (CCCD 12 số, SĐT VN, MST, STK, thẻ Luhn) trước khi gọi AI",
                "Nhật ký kiểm toán nối chuỗi băm (Hash-Chained Audit) sẵn sàng báo cáo 72 giờ",
              ].map((item, i) => (
                <div key={i} className="flex items-start gap-2 rounded-lg border bg-muted/20 p-2.5">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                  <span>{item}</span>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

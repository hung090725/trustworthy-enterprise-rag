import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Camera,
  CheckCircle2,
  Download,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  Landmark,
  Receipt,
  Scale,
  Send,
  ShieldAlert,
  Store,
} from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";

interface AuthHeaderFn {
  (extra?: Record<string, string>): Record<string, string>;
}

interface DeadlineItem {
  code: string;
  title: string;
  due_date: string;
  days_remaining: number;
  severity: string;
  legal_basis: string;
  action_required: string;
}

interface LedgerEntryItem {
  entry_id: string;
  entry_type: string;
  invoice_date: string;
  invoice_no: string;
  item_name: string;
  total_amount_vnd: number;
  tax_category_label: string;
  source_channel: string;
}

interface HouseholdSummary {
  total_entries: number;
  total_revenue_vnd: number;
  total_expense_vnd: number;
  net_cashflow_vnd: number;
  e_invoice_threshold_percent: number;
  requires_pos_e_invoice: boolean;
  estimated_total_tax_vnd: number;
  deadlines: DeadlineItem[];
  entries: LedgerEntryItem[];
}

const fmtVnd = (n: number) => `${(n || 0).toLocaleString("vi-VN")} ₫`;

export function HouseholdTaxPanel({ authHeaders }: { authHeaders: AuthHeaderFn }) {
  const [summary, setSummary] = useState<HouseholdSummary | null>(null);
  const [quickText, setQuickText] = useState("Bán 5 thùng sữa tươi Vinamilk giá 1.450.000đ ngày 22/12/2026");
  const [entryType, setEntryType] = useState<"ban_hang" | "mua_hang">("ban_hang");
  const [taxCategory, setTaxCategory] = useState("phan_phoi_hang_hoa");
  const [businessName, setBusinessName] = useState("Hộ Kinh Doanh Tạp Hóa Minh Anh");
  const [saving, setSaving] = useState(false);
  const [ocrLoading, setOcrLoading] = useState(false);
  const receiptInputRef = useRef<HTMLInputElement | null>(null);

  const [taxQ, setTaxQ] = useState("Từ 01/01/2026 hộ kinh doanh còn nộp thuế khoán không và hạn thông báo doanh thu năm 2026 là ngày nào?");
  const [taxAnswer, setTaxAnswer] = useState<{ answer: string; excluded_obsolete_regulations?: Array<{ doc_code: string; warning: string }> } | null>(null);

  const loadSummary = async () => {
    try {
      const res = await fetch("/api/v1/solutions/household-tax/summary", { headers: authHeaders() });
      if (res.ok) setSummary(await res.json());
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadSummary();
  }, []);

  const handleAddText = async () => {
    if (!quickText.trim()) return;
    setSaving(true);
    try {
      const res = await fetch("/api/v1/solutions/household-tax/invoices/text", {
        method: "POST",
        headers: authHeaders({ "Content-Type": "application/json" }),
        body: JSON.stringify({ raw_text: quickText, entry_type: entryType, tax_category: taxCategory }),
      });
      const d = await res.json();
      if (!res.ok) {
        toast.error(d.message || "Không thể ghi nhận hóa đơn.");
      } else {
        toast.success(`Đã ghi sổ ${d.entry.invoice_no}: ${fmtVnd(d.entry.total_amount_vnd)}`);
        loadSummary();
      }
    } finally {
      setSaving(false);
    }
  };

  const handleReceiptOcr = async (file: File | null) => {
    if (!file) return;
    setOcrLoading(true);
    toast.info(`Đang quét OCR hóa đơn "${file.name}"...`);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("entry_type", entryType);
      fd.append("tax_category", taxCategory);
      const res = await fetch("/api/v1/solutions/household-tax/invoices/upload", {
        method: "POST",
        headers: authHeaders(),
        body: fd,
      });
      const d = await res.json().catch(() => ({}));
      if (!res.ok) {
        toast.error(d.message || "Không thể quét OCR ảnh hóa đơn này.");
      } else {
        toast.success(`Đã OCR & ghi sổ: ${d.entry.item_name} (${fmtVnd(d.entry.total_amount_vnd)})`);
        loadSummary();
      }
    } finally {
      setOcrLoading(false);
      if (receiptInputRef.current) receiptInputRef.current.value = "";
    }
  };

  const handleExportExcel = async () => {
    const res = await fetch(
      `/api/v1/solutions/household-tax/export-xlsx?business_name=${encodeURIComponent(businessName)}`,
      { headers: authHeaders() }
    );
    if (!res.ok) {
      toast.error("Xuất Excel thất bại.");
      return;
    }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "bang_ke_doanh_thu_hkd_2026.xlsx";
    a.click();
    toast.success("Đã tải Sổ Doanh Thu & Kê Khai Thuế 2026 (.xlsx)!");
  };

  const handleAskTax = async () => {
    const res = await fetch("/api/v1/solutions/household-tax/ask", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ question: taxQ }),
    });
    if (res.ok) {
      setTaxAnswer(await res.json());
      toast.success("Đã đối chiếu quy định thuế còn hiệu lực 2026!");
    }
  };

  const revPercent = Math.min(100, summary?.e_invoice_threshold_percent || 0);

  return (
    <div className="space-y-6">
      {/* KPI Row for Household Business */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Doanh thu 2026 lũy kế</span>
            <Store className="h-4 w-4 text-emerald-600" />
          </div>
          <div className="mt-2 text-xl font-bold">{fmtVnd(summary?.total_revenue_vnd || 0)}</div>
          <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-muted">
            <div className="h-full bg-emerald-600" style={{ width: `${revPercent}%` }} />
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">
            {summary?.e_invoice_threshold_percent || 0}% ngưỡng 1 tỷ HĐĐT máy tính tiền
          </p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Chi phí đầu vào đã ghi</span>
            <Receipt className="h-4 w-4 text-blue-600" />
          </div>
          <div className="mt-2 text-xl font-bold">{fmtVnd(summary?.total_expense_vnd || 0)}</div>
          <p className="mt-1 text-[11px] text-muted-foreground">{summary?.total_entries || 0} chứng từ trong sổ</p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Thuế ước tính tham khảo</span>
            <FileSpreadsheet className="h-4 w-4 text-amber-600" />
          </div>
          <div className="mt-2 text-xl font-bold">{fmtVnd(summary?.estimated_total_tax_vnd || 0)}</div>
          <p className="mt-1 text-[11px] text-muted-foreground">Tự kê khai theo NQ 198/2025/QH15</p>
        </Card>

        <Card className="p-4">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>Mốc 31/01/2027 (DT ≤ 1 tỷ)</span>
            <CalendarClock className="h-4 w-4 text-rose-600" />
          </div>
          <div className="mt-2 text-xl font-bold">
            {summary?.deadlines?.[0] ? `Còn ${summary.deadlines[0].days_remaining} ngày` : "--"}
          </div>
          <p className="mt-1 text-[11px] text-muted-foreground">Thông báo doanh thu thực tế 2026</p>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Capture Receipt / Quick Entry */}
        <Card className="lg:col-span-5">
          <CardHeader className="border-b bg-muted/30">
            <CardTitle>Ghi Sổ Hóa đơn &amp; Chụp ảnh OCR</CardTitle>
            <CardDescription>
              Chụp ảnh phiếu bán/hóa đơn mua hàng hoặc nhập nhanh (tương thích Zalo OA).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <input
              ref={receiptInputRef}
              type="file"
              accept="image/*,.pdf"
              capture="environment"
              className="hidden"
              onChange={(e) => handleReceiptOcr(e.target.files?.[0] || null)}
            />
            <div className="grid grid-cols-2 gap-2">
              <Button
                type="button"
                variant={entryType === "ban_hang" ? "default" : "outline"}
                size="sm"
                onClick={() => setEntryType("ban_hang")}
              >
                Bán hàng (Doanh thu)
              </Button>
              <Button
                type="button"
                variant={entryType === "mua_hang" ? "default" : "outline"}
                size="sm"
                onClick={() => setEntryType("mua_hang")}
              >
                Mua hàng (Chi phí)
              </Button>
            </div>
            <select
              className="w-full rounded-md border bg-background px-3 py-2 text-xs"
              value={taxCategory}
              onChange={(e) => setTaxCategory(e.target.value)}
            >
              <option value="phan_phoi_hang_hoa">Bán lẻ / Phân phối hàng hóa (GTGT 1% + TNCN 0.5%)</option>
              <option value="san_xuat_van_tai_an_uong">Ăn uống / Sản xuất / Vận tải (GTGT 3% + TNCN 1.5%)</option>
              <option value="dich_vu_xay_dung_khong_bao_thau">Dịch vụ không bao thầu (GTGT 5% + TNCN 2%)</option>
              <option value="kinh_doanh_khac">Kinh doanh khác (GTGT 2% + TNCN 1%)</option>
            </select>
            <Textarea
              value={quickText}
              onChange={(e) => setQuickText(e.target.value)}
              placeholder="Ví dụ: Bán 3 thùng nước ngọt 690.000đ ngày 22/12/2026"
              className="min-h-[76px] text-xs"
            />
            <div className="flex flex-wrap gap-2">
              <Button size="sm" onClick={handleAddText} disabled={saving}>
                <Receipt className="h-4 w-4" /> {saving ? "Đang lưu..." : "Ghi vào sổ"}
              </Button>
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={ocrLoading}
                onClick={() => receiptInputRef.current?.click()}
              >
                <Camera className="h-4 w-4" /> {ocrLoading ? "Đang OCR..." : "Chụp ảnh Hóa đơn"}
              </Button>
            </div>

            <div className="border-t pt-3 space-y-2">
              <label className="text-xs font-medium text-muted-foreground">Tên hộ kinh doanh trên Bảng kê Excel</label>
              <div className="flex gap-2">
                <Input value={businessName} onChange={(e) => setBusinessName(e.target.value)} className="h-8 text-xs" />
                <Button variant="secondary" size="sm" onClick={handleExportExcel}>
                  <Download className="h-3.5 w-3.5" /> Xuất Excel (.xlsx)
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Deadlines & Ledger Table */}
        <Card className="lg:col-span-7">
          <CardHeader className="border-b bg-muted/30">
            <CardTitle>Lịch Nhắc Mốc Kê Khai &amp; Sổ Doanh Thu 2026</CardTitle>
            <CardDescription>
              Chống phạt chậm nộp / thiếu hóa đơn theo NQ 198/2025/QH15 &amp; NĐ 70/2025/NĐ-CP.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 pt-4">
            <div className="space-y-2">
              {(summary?.deadlines || []).map((dl) => (
                <div key={dl.code} className="rounded-lg border bg-muted/20 p-3 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold">{dl.title}</span>
                    <Badge tone={dl.severity === "urgent" ? "error" : dl.severity === "warning" ? "warning" : "secondary"}>
                      {dl.due_date}
                    </Badge>
                  </div>
                  <p className="mt-1 text-muted-foreground">{dl.action_required}</p>
                  <p className="mt-0.5 text-[11px] font-medium text-primary">Căn cứ: {dl.legal_basis}</p>
                </div>
              ))}
            </div>

            <div className="max-h-52 overflow-auto rounded-lg border">
              <table className="w-full text-left text-xs">
                <thead className="sticky top-0 border-b bg-muted/60 text-[11px]">
                  <tr>
                    <th className="px-3 py-2">Ngày</th>
                    <th className="px-3 py-2">Nội dung</th>
                    <th className="px-3 py-2">Loại</th>
                    <th className="px-3 py-2 text-right">Số tiền</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {(summary?.entries || []).length === 0 ? (
                    <tr>
                      <td colSpan={4} className="p-4 text-center text-muted-foreground">
                        Chưa có giao dịch nào — bấm "Ghi vào sổ" hoặc chụp ảnh hóa đơn để bắt đầu.
                      </td>
                    </tr>
                  ) : (
                    (summary?.entries || []).map((e) => (
                      <tr key={e.entry_id}>
                        <td className="px-3 py-2 whitespace-nowrap">{e.invoice_date}</td>
                        <td className="px-3 py-2 max-w-[200px] truncate">{e.item_name}</td>
                        <td className="px-3 py-2">
                          <Badge tone={e.entry_type === "ban_hang" ? "success" : "secondary"}>
                            {e.entry_type === "ban_hang" ? "Bán" : "Mua"}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-right font-semibold">{fmtVnd(e.total_amount_vnd)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Temporal Tax Q&A */}
      <Card>
        <CardHeader className="border-b bg-muted/30">
          <CardTitle>Hỏi Quy định Thuế 2026 Chuẩn Hiệu lực (Loại bỏ Thuế khoán cũ)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 pt-4">
          <div className="flex flex-wrap gap-2">
            <Input value={taxQ} onChange={(e) => setTaxQ(e.target.value)} className="flex-1 text-xs" />
            <Button size="sm" onClick={handleAskTax}>
              <Send className="h-3.5 w-3.5" /> Đối chiếu Luật 2026
            </Button>
          </div>
          {taxAnswer && (
            <div className="whitespace-pre-wrap rounded-lg border bg-muted/30 p-3.5 text-xs leading-relaxed">
              {taxAnswer.answer}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

export function CivicLegalPanel({ authHeaders }: { authHeaders: AuthHeaderFn }) {
  const [domain, setDomain] = useState("all");
  const [civicQ, setCivicQ] = useState("Sau 01/07/2025 bỏ cấp huyện thì tôi nộp hồ sơ làm sổ đỏ đất đai và hộ tịch ở đâu?");
  const [civicRes, setCivicRes] = useState<{ answer: string; excluded_obsolete_provisions?: Array<{ doc_code: string }> } | null>(null);

  const [contractType, setContractType] = useState<"thue_nha" | "lao_dong">("thue_nha");
  const [contractText, setContractText] = useState(
    "Bên cho thuê có quyền đơn phương lấy lại nhà bất cứ lúc nào mà không cần báo trước. Bên thuê phải đặt cọc 2 tháng tiền nhà và sẽ mất cọc vô điều kiện trong mọi trường hợp. Giá điện tính 5.000đ/kWh."
  );
  const [auditRes, setAuditRes] = useState<{
    risk_level: string;
    summary: string;
    findings: Array<{ severity: string; clause_issue: string; legal_citation: string; recommendation: string }>;
  } | null>(null);

  const [formType, setFormType] = useState("don_dang_ky_bien_dong_dat_dai");
  const [fullName, setFullName] = useState("Nguyễn Văn An");
  const [cccd, setCccd] = useState("001095012345");
  const [province, setProvince] = useState("Thành phố Hà Nội");
  const [commune, setCommune] = useState("Phường Cầu Giấy");
  const [detail, setDetail] = useState("");

  const handleAskCivic = async () => {
    const res = await fetch("/api/v1/solutions/civic-legal/ask", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ question: civicQ, domain }),
    });
    if (res.ok) {
      setCivicRes(await res.json());
      toast.success("Đã tra cứu theo địa giới hành chính 2 cấp (từ 01/07/2025)!");
    }
  };

  const handleAuditContract = async () => {
    const res = await fetch("/api/v1/solutions/civic-legal/audit-contract", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ contract_type: contractType, contract_text: contractText }),
    });
    if (res.ok) {
      setAuditRes(await res.json());
      toast.success("Đã hoàn tất rà soát rủi ro hợp đồng!");
    }
  };

  const handleDownloadForm = async () => {
    const res = await fetch("/api/v1/solutions/civic-legal/forms/generate-docx", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({
        form_type: formType,
        full_name: fullName,
        cccd,
        province_city: province,
        commune_ward: commune,
        request_detail: detail,
      }),
    });
    if (!res.ok) {
      toast.error("Không thể tạo mẫu đơn Word.");
      return;
    }
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${formType}.docx`;
    a.click();
    toast.success("Đã tải Mẫu đơn chuẩn 2 cấp (.docx)!");
  };

  return (
    <div className="space-y-6">
      {/* Post-2025-07-01 2-Tier Admin Search */}
      <Card>
        <CardHeader className="border-b bg-muted/30">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Landmark className="h-4 w-4 text-primary" /> Tra cứu Thủ tục Hành chính 2 cấp (Sau 01/07/2025)
              </CardTitle>
              <CardDescription>
                34 tỉnh/thành · 3.321 đơn vị cấp xã (bỏ cấp huyện) — tự động loại bỏ quy định cũ tránh trộn cũ–mới.
              </CardDescription>
            </div>
            <Badge tone="success">Temporal Filter: Active</Badge>
          </div>
        </CardHeader>
        <CardContent className="space-y-3 pt-4">
          <div className="flex flex-wrap gap-2">
            {[
              { id: "all", label: "Tất cả" },
              { id: "dat_dai", label: "Đất đai / Sổ đỏ" },
              { id: "ho_tich", label: "Hộ tịch" },
              { id: "bhxh", label: "BHXH / BHYT" },
              { id: "cu_tru", label: "Cư trú / VNeID" },
            ].map((d) => (
              <Button key={d.id} size="sm" variant={domain === d.id ? "default" : "outline"} onClick={() => setDomain(d.id)}>
                {d.label}
              </Button>
            ))}
          </div>
          <div className="flex flex-wrap gap-2">
            <Input value={civicQ} onChange={(e) => setCivicQ(e.target.value)} className="flex-1 text-xs" />
            <Button size="sm" onClick={handleAskCivic}>
              <Send className="h-3.5 w-3.5" /> Tra cứu Hiệu lực
            </Button>
          </div>
          {civicRes && (
            <div className="whitespace-pre-wrap rounded-lg border bg-muted/30 p-3.5 text-xs leading-relaxed">
              {civicRes.answer}
            </div>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Life Contract Risk Audit */}
        <Card>
          <CardHeader className="border-b bg-muted/30">
            <CardTitle className="flex items-center gap-2">
              <Scale className="h-4 w-4 text-primary" /> Kiểm tra Rủi ro Hợp đồng Đời sống
            </CardTitle>
            <CardDescription>Trích dẫn chính xác Điều/Khoản Luật Nhà ở 2023 &amp; Bộ luật Lao động 2019.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <div className="flex gap-2">
              <Button
                size="sm"
                variant={contractType === "thue_nha" ? "default" : "outline"}
                onClick={() => {
                  setContractType("thue_nha");
                  setContractText(
                    "Bên cho thuê có quyền đơn phương lấy lại nhà bất cứ lúc nào mà không cần báo trước. Bên thuê phải đặt cọc 2 tháng tiền nhà và sẽ mất cọc vô điều kiện trong mọi trường hợp. Giá điện tính 5.000đ/kWh."
                  );
                }}
              >
                Hợp đồng Thuê nhà
              </Button>
              <Button
                size="sm"
                variant={contractType === "lao_dong" ? "default" : "outline"}
                onClick={() => {
                  setContractType("lao_dong");
                  setContractText(
                    "Nhân viên phải nộp bản chính CCCD và bằng đại học gốc khi nhận việc, đặt cọc tiền bảo đảm thực hiện hợp đồng 5 triệu. Thử việc 90 ngày hưởng 70% lương, phạt tiền trừ lương 500.000đ nếu đi muộn."
                  );
                }}
              >
                Hợp đồng Lao động
              </Button>
            </div>
            <Textarea value={contractText} onChange={(e) => setContractText(e.target.value)} className="min-h-[96px] text-xs" />
            <Button size="sm" onClick={handleAuditContract}>
              <ShieldAlert className="h-4 w-4" /> Quét Rủi ro Pháp lý
            </Button>

            {auditRes && (
              <div className="space-y-2 pt-1">
                <div className="flex items-center gap-2 text-xs font-semibold">
                  {auditRes.risk_level === "high" ? (
                    <AlertTriangle className="h-4 w-4 text-rose-600" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  )}
                  <span>{auditRes.summary}</span>
                </div>
                {auditRes.findings.map((f, idx) => (
                  <div key={idx} className="rounded-lg border border-l-4 border-l-rose-500 bg-card p-3 text-xs">
                    <div className="font-semibold">{f.clause_issue}</div>
                    <div className="mt-1 font-mono text-[11px] text-primary">Căn cứ: {f.legal_citation}</div>
                    <div className="mt-1 text-muted-foreground">Khuyến nghị: {f.recommendation}</div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Ready-to-Print 2-Tier Word Form Generator */}
        <Card>
          <CardHeader className="border-b bg-muted/30">
            <CardTitle className="flex items-center gap-2">
              <FileCheck2 className="h-4 w-4 text-primary" /> Tạo Mẫu Đơn Hành chính 2 cấp (.docx)
            </CardTitle>
            <CardDescription>Đã cập nhật Quốc hiệu – Địa danh 2 cấp (bỏ dòng Quận/Huyện cũ), sẵn sàng in.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <select
              className="w-full rounded-md border bg-background px-3 py-2 text-xs"
              value={formType}
              onChange={(e) => setFormType(e.target.value)}
            >
              <option value="don_dang_ky_bien_dong_dat_dai">Đơn đề nghị giải quyết thủ tục Đất đai (Trung tâm PVHCC xã / VPĐKĐĐ)</option>
              <option value="to_khai_ho_tich">Tờ khai Đăng ký / Trích lục Hộ tịch (UBND cấp xã)</option>
              <option value="don_de_nghi_bhxh">Đơn đề nghị giải quyết chế độ BHXH (BHXH khu vực / VssID)</option>
              <option value="phu_luc_sua_doi_hop_dong">Văn bản đề nghị chỉnh sửa điều khoản Hợp đồng</option>
            </select>
            <div className="grid grid-cols-2 gap-2">
              <Input value={fullName} onChange={(e) => setFullName(e.target.value)} placeholder="Họ và tên" className="text-xs" />
              <Input value={cccd} onChange={(e) => setCccd(e.target.value)} placeholder="Số CCCD / Định danh" className="text-xs" />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Input value={commune} onChange={(e) => setCommune(e.target.value)} placeholder="Xã / Phường / Đặc khu" className="text-xs" />
              <Input value={province} onChange={(e) => setProvince(e.target.value)} placeholder="Tỉnh / Thành phố (34 tỉnh)" className="text-xs" />
            </div>
            <Textarea
              value={detail}
              onChange={(e) => setDetail(e.target.value)}
              placeholder="Nội dung yêu cầu cụ thể (để trống sẽ dùng nội dung mẫu chuẩn)..."
              className="min-h-[68px] text-xs"
            />
            <Button className="w-full" size="sm" onClick={handleDownloadForm}>
              <FileText className="h-4 w-4" /> Tải Mẫu Đơn Chuẩn Word (.docx)
            </Button>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}

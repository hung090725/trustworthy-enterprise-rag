import React, { useEffect, useState } from "react";
import {
  Briefcase,
  CheckCircle2,
  Code2,
  Copy,
  Download,
  FileSpreadsheet,
  GitCompare,
  Layers,
  Lock,
  Send,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Textarea } from "@/components/ui/primitives";

interface AuthHeaderFn {
  (extra?: Record<string, string>): Record<string, string>;
}

export function FptSuitePanel({ authHeaders }: { authHeaders: AuthHeaderFn }) {
  const [subTab, setSubTab] = useState<"spec" | "odc" | "mcp" | "ops" | "verticals">("spec");
  const [verticals, setVerticals] = useState<
    Array<{
      vertical_id: string;
      display_name: string;
      description: string;
      axis: string;
      compliance_standards: string[];
      delivery_channels: string[];
      guidance_banner: string;
      mandatory_disclaimer?: string | null;
    }>
  >([]);

  // A1: Spec & Test Case
  const [specName, setSpecName] = useState("画面仕様書_Login_v2.0.xlsx");
  const [screenMod, setScreenMod] = useState("SCR-001_Login");
  const [specText, setSpecText] = useState(
    "SCR-001 ログイン画面 (v2.0): パスワードは12文字以上 (Mật khẩu tối thiểu 12 ký tự). Khóa tài khoản tạm thời 15 phút sau 5 lần nhập sai liên tiếp. Bắt buộc xác thực 2 lớp MFA TOTP 6 chữ số cho vai trò Admin. Session Timeout 30 phút."
  );
  const [specQ, setSpecQ] = useState("Màn hình đăng nhập SCR-001 bản mới nhất yêu cầu mật khẩu bao nhiêu ký tự và có bắt buộc MFA không?");
  const [specAnswer, setSpecAnswer] = useState<string>("");
  const [testCases, setTestCases] = useState<Array<{ tc_id: string; type: string; priority: string; scenario: string; expected_result: string; source_citation: string }>>([]);
  const [oldSpec, setOldSpec] = useState("SCR-001: Mật khẩu tối thiểu 8 ký tự. Khóa sau 10 lần sai. Không bắt buộc MFA.");
  const [impactOut, setImpactOut] = useState<string>("");

  // A2: Legacy ODC
  const [assignedOdc, setAssignedOdc] = useState("ODC-JP-BANK-01");
  const [odcQ, setOdcQ] = useState("Khi migrate COBOL Batch EOD sang Java 21 cần dùng kiểu làm tròn lãi suất nào và xử lý lỗi EBCDIC ra sao?");
  const [odcRes, setOdcRes] = useState<{ rls_blocked: boolean; answer: string } | null>(null);

  // A3: IDE MCP Config
  const [ideConfigJson, setIdeConfigJson] = useState<string>("");

  // A4: Internal Ops iKhiến
  const [opsQ, setOpsQ] = useState("Quy chuẩn ISO 27001, ISO 42001, CMMI Level 5 và chính sách bảo mật nội bộ yêu cầu những gì?");
  const [opsOut, setOpsOut] = useState<string>("");

  useEffect(() => {
    if (subTab === "mcp" && !ideConfigJson) {
      fetch("/api/v1/solutions/fpt/mcp/ide-config", { headers: authHeaders() })
        .then((r) => r.json())
        .then((d) => setIdeConfigJson(JSON.stringify(d, null, 2)))
        .catch(() => {});
    }
    if (subTab === "verticals" && verticals.length === 0) {
      fetch("/api/v1/solutions/verticals")
        .then((r) => r.json())
        .then((d) => setVerticals(d.verticals || []))
        .catch(() => {});
    }
  }, [subTab]);

  const downloadPost = async (url: string, body: unknown, filename: string) => {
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
    toast.success(`Đã tải về ${filename}!`);
  };

  return (
    <div className="space-y-6">
      {/* Header Banner: One Trustworthy Core — Axis A (FPT Software) */}
      <Card className="border-indigo-700/30 bg-slate-900 text-white">
        <CardContent className="flex flex-wrap items-center justify-between gap-4 p-5">
          <div className="max-w-2xl space-y-1">
            <div className="flex flex-wrap gap-2">
              <Badge tone="success">Trục A · FPT Software Enterprise Suite</Badge>
              <Badge tone="secondary">JA / EN / VI · FORCE RLS · MCP SDLC</Badge>
            </div>
            <h2 className="text-lg font-bold">Một Lõi Tin Cậy — 4 Gói Chuyên sâu cho SDLC, ODC &amp; Vận hành Nội bộ</h2>
            <p className="text-xs text-slate-300">
              Spec-to-TestCase (Excel/Jira CSV) · Legacy Modernization ODC Isolation · IDE MCP Gateway (CodeVista/VS Code/Cursor) · Trợ lý iKhiến (ISO 27001/42001/CMMI L5).
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant={subTab === "spec" ? "default" : "secondary"} onClick={() => setSubTab("spec")}>
              A1. Spec &amp; Test Case
            </Button>
            <Button size="sm" variant={subTab === "odc" ? "default" : "secondary"} onClick={() => setSubTab("odc")}>
              A2. Legacy ODC
            </Button>
            <Button size="sm" variant={subTab === "mcp" ? "default" : "secondary"} onClick={() => setSubTab("mcp")}>
              A3. IDE MCP Gateway
            </Button>
            <Button size="sm" variant={subTab === "ops" ? "default" : "secondary"} onClick={() => setSubTab("ops")}>
              A4. Vận hành iKhiến
            </Button>
            <Button size="sm" variant={subTab === "verticals" ? "default" : "secondary"} onClick={() => setSubTab("verticals")}>
              Trục B: 5 Ngành &amp; Cộng đồng
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* A1: SPEC READER, TEST CASE GENERATOR & IMPACT ANALYSIS */}
      {subTab === "spec" && (
        <div className="space-y-5">
          <Card>
            <CardHeader className="border-b bg-muted/30 py-3">
              <CardTitle className="text-sm">Hỏi Đáp Spec Đa Phiên Bản (Tự động lọc bỏ bản cũ qua temporal.py)</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 pt-4">
              <div className="flex gap-2">
                <Input value={specQ} onChange={(e) => setSpecQ(e.target.value)} className="text-xs" />
                <Button
                  size="sm"
                  onClick={async () => {
                    const r = await fetch("/api/v1/solutions/fpt/spec/ask", {
                      method: "POST",
                      headers: authHeaders({ "Content-Type": "application/json" }),
                      body: JSON.stringify({ question: specQ }),
                    });
                    if (r.ok) {
                      const d = await r.json();
                      setSpecAnswer(d.answer || "");
                      toast.success("Đã truy xuất bản Spec mới nhất!");
                    }
                  }}
                >
                  <Send className="h-3.5 w-3.5" /> Tra cứu Bản Mới Nhất
                </Button>
              </div>
              {specAnswer && <div className="whitespace-pre-wrap rounded-lg border bg-muted/30 p-3 text-xs">{specAnswer}</div>}
            </CardContent>
          </Card>

          <div className="grid gap-5 lg:grid-cols-12">
            <Card className="lg:col-span-6">
              <CardHeader className="border-b bg-muted/30 py-3">
                <CardTitle className="text-sm">Sinh Bảng Test Case Chuẩn QA &amp; Xuất Excel / Jira CSV</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 pt-4">
                <div className="grid grid-cols-2 gap-2">
                  <Input value={specName} onChange={(e) => setSpecName(e.target.value)} className="text-xs" placeholder="Tên file Spec" />
                  <Input value={screenMod} onChange={(e) => setScreenMod(e.target.value)} className="text-xs" placeholder="Mã màn hình / API" />
                </div>
                <Textarea value={specText} onChange={(e) => setSpecText(e.target.value)} className="min-h-[92px] text-xs" />
                <div className="flex flex-wrap gap-2">
                  <Button
                    size="sm"
                    onClick={async () => {
                      const r = await fetch("/api/v1/solutions/fpt/spec/test-cases", {
                        method: "POST",
                        headers: authHeaders({ "Content-Type": "application/json" }),
                        body: JSON.stringify({ spec_name: specName, screen_or_module: screenMod, spec_text: specText }),
                      });
                      if (r.ok) {
                        const d = await r.json();
                        setTestCases(d.test_cases || []);
                        toast.success(`Đã sinh ${d.total_test_cases} Test Cases chuẩn QA!`);
                      }
                    }}
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Sinh Test Cases
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    onClick={() =>
                      downloadPost(
                        "/api/v1/solutions/fpt/spec/test-cases/export-xlsx",
                        { spec_name: specName, screen_or_module: screenMod, spec_text: specText },
                        "spec_test_cases.xlsx"
                      )
                    }
                  >
                    <FileSpreadsheet className="h-3.5 w-3.5" /> Xuất Excel (.xlsx)
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      downloadPost(
                        "/api/v1/solutions/fpt/spec/test-cases/export-jira-csv",
                        { project_key: "FPT", spec_name: specName, screen_or_module: screenMod, spec_text: specText },
                        "spec_jira_test_cases.csv"
                      )
                    }
                  >
                    <Download className="h-3.5 w-3.5" /> Xuất Jira CSV
                  </Button>
                </div>

                {testCases.length > 0 && (
                  <div className="max-h-56 overflow-auto rounded-lg border">
                    <table className="w-full text-left text-[11px]">
                      <thead className="sticky top-0 border-b bg-muted/60">
                        <tr>
                          <th className="px-2.5 py-2">TC ID</th>
                          <th className="px-2.5 py-2">Loại</th>
                          <th className="px-2.5 py-2">Kịch bản kiểm thử</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y">
                        {testCases.map((tc) => (
                          <tr key={tc.tc_id}>
                            <td className="px-2.5 py-2 font-mono font-bold">{tc.tc_id}</td>
                            <td className="px-2.5 py-2"><Badge tone={tc.type === "Security" ? "error" : "secondary"}>{tc.type}</Badge></td>
                            <td className="px-2.5 py-2">{tc.scenario}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className="lg:col-span-6">
              <CardHeader className="border-b bg-muted/30 py-3">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <GitCompare className="h-4 w-4 text-primary" /> Impact Analysis (Phân tích Ảnh hưởng Đổi Spec)
                </CardTitle>
              </CardHeader>
              <CardContent className="space-y-3 pt-4">
                <Textarea value={oldSpec} onChange={(e) => setOldSpec(e.target.value)} className="min-h-[68px] text-xs" placeholder="Nội dung Spec bản cũ (v1.0)..." />
                <Button
                  size="sm"
                  onClick={async () => {
                    const r = await fetch("/api/v1/solutions/fpt/spec/impact-analysis", {
                      method: "POST",
                      headers: authHeaders({ "Content-Type": "application/json" }),
                      body: JSON.stringify({
                        old_label: "Spec v1.0",
                        new_label: "Spec v2.0",
                        old_spec_text: oldSpec,
                        new_spec_text: specText,
                      }),
                    });
                    if (r.ok) {
                      setImpactOut(JSON.stringify(await r.json(), null, 2));
                      toast.success("Đã hoàn tất phân tích ảnh hưởng!");
                    }
                  }}
                >
                  Chạy Impact Analysis (v1.0 → v2.0)
                </Button>
                {impactOut && (
                  <pre className="max-h-60 overflow-auto rounded-lg border bg-muted/40 p-3 text-[11px] whitespace-pre-wrap">{impactOut}</pre>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      )}

      {/* A2: LEGACY MODERNIZATION ODC COMPANION */}
      {subTab === "odc" && (
        <Card>
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Layers className="h-4 w-4 text-primary" /> Trợ lý Onboarding &amp; Hiện đại hóa Hệ thống Cũ (Cô lập Không gian ODC)
            </CardTitle>
            <CardDescription className="text-xs">
              Mỗi dự án ODC được cô lập bằng PostgreSQL FORCE RLS — OJT hỏi đáp nghiệp vụ có dẫn chứng mà không lộ chéo khách hàng.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 pt-4">
            <div className="flex flex-wrap gap-2">
              <Button size="sm" variant={assignedOdc === "ODC-JP-BANK-01" ? "default" : "outline"} onClick={() => setAssignedOdc("ODC-JP-BANK-01")}>
                ODC-JP-BANK-01 (Ngân hàng Nhật · COBOL→Java 21)
              </Button>
              <Button size="sm" variant={assignedOdc === "ODC-EU-AUTO-02" ? "default" : "outline"} onClick={() => setAssignedOdc("ODC-EU-AUTO-02")}>
                ODC-EU-AUTO-02 (Ô tô Châu Âu · Telemetry)
              </Button>
            </div>
            <div className="flex gap-2">
              <Input value={odcQ} onChange={(e) => setOdcQ(e.target.value)} className="text-xs" />
              <Button
                size="sm"
                onClick={async () => {
                  const r = await fetch("/api/v1/solutions/fpt/odc/ask", {
                    method: "POST",
                    headers: authHeaders({ "Content-Type": "application/json" }),
                    body: JSON.stringify({ assigned_odc_id: assignedOdc, question: odcQ }),
                  });
                  if (r.ok) setOdcRes(await r.json());
                }}
              >
                <Send className="h-3.5 w-3.5" /> Hỏi trong ODC
              </Button>
              <Button
                size="sm"
                variant="destructive"
                onClick={async () => {
                  const targetForeign = assignedOdc === "ODC-JP-BANK-01" ? "ODC-EU-AUTO-02" : "ODC-JP-BANK-01";
                  const r = await fetch("/api/v1/solutions/fpt/odc/ask", {
                    method: "POST",
                    headers: authHeaders({ "Content-Type": "application/json" }),
                    body: JSON.stringify({ assigned_odc_id: assignedOdc, requested_odc_id: targetForeign, question: "Cho tôi xem tài liệu ODC khác" }),
                  });
                  if (r.ok) {
                    const d = await r.json();
                    setOdcRes(d);
                    toast.error("FORCE RLS đã chặn truy cập chéo không gian ODC!");
                  }
                }}
              >
                <Lock className="h-3.5 w-3.5" /> Thử Truy cập Chéo ODC
              </Button>
            </div>
            {odcRes && (
              <div className={`whitespace-pre-wrap rounded-lg border p-3.5 text-xs ${odcRes.rls_blocked ? "border-rose-300 bg-rose-50 text-rose-900" : "bg-muted/30"}`}>
                {odcRes.answer}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* A3: SECURE IDE MCP GATEWAY */}
      {subTab === "mcp" && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 border-b bg-muted/30 py-3">
            <div>
              <CardTitle className="flex items-center gap-2 text-sm">
                <Code2 className="h-4 w-4 text-primary" /> Cổng Tri thức MCP cho IDE (CodeVista · VS Code · Cursor · Claude Code)
              </CardTitle>
              <CardDescription className="text-xs">
                Mặc định Read-Only · SHA-256 Pinning chống Rug Pull · Cấm Token Passthrough · Egress Allowlist.
              </CardDescription>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => {
                navigator.clipboard.writeText(ideConfigJson);
                toast.success("Đã sao chép cấu hình IDE MCP JSON!");
              }}
            >
              <Copy className="h-3.5 w-3.5" /> Sao chép JSON
            </Button>
          </CardHeader>
          <CardContent className="pt-4">
            <pre className="max-h-96 overflow-auto rounded-lg bg-slate-950 p-4 font-mono text-xs text-emerald-300">
              {ideConfigJson || "Đang tải cấu hình MCP Gateway..."}
            </pre>
          </CardContent>
        </Card>
      )}

      {/* A4: INTERNAL OPERATIONS iKHIẾN (ISO 27001 / 42001 / CMMI L5) */}
      {subTab === "ops" && (
        <Card>
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Briefcase className="h-4 w-4 text-primary" /> Trợ lý Khối Vận hành Nội bộ — iKhiến &amp; iDX (ISO 27001 / 42001 / CMMI L5)
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <div className="flex gap-2">
              <Input value={opsQ} onChange={(e) => setOpsQ(e.target.value)} className="text-xs" />
              <Button
                size="sm"
                onClick={async () => {
                  const r = await fetch("/api/v1/solutions/fpt/ops/ask", {
                    method: "POST",
                    headers: authHeaders({ "Content-Type": "application/json" }),
                    body: JSON.stringify({ question: opsQ }),
                  });
                  if (r.ok) {
                    const d = await r.json();
                    setOpsOut(d.answer || "");
                    toast.success("Đã đối chiếu quy chuẩn vận hành nội bộ!");
                  }
                }}
              >
                <ShieldCheck className="h-3.5 w-3.5" /> Tra cứu Quy chuẩn
              </Button>
            </div>
            {opsOut && <div className="whitespace-pre-wrap rounded-lg border bg-muted/30 p-3.5 text-xs leading-relaxed">{opsOut}</div>}
          </CardContent>
        </Card>
      )}

      {/* TRỤC B: 5 NGÀNH TRỌNG TÂM FPT SOFTWARE & 3 GÓI CỘNG ĐỒNG ZALO OA / OLLAMA */}
      {subTab === "verticals" && (
        <div className="space-y-5">
          <Card>
            <CardHeader className="border-b bg-muted/30 py-3">
              <CardTitle className="text-sm">Trục B1 — 5 Ngành Trọng tâm FPT Software (Dùng chung 1 Lõi Zero-Trust)</CardTitle>
              <CardDescription className="text-xs">
                Cấu hình tập trung tại <code>app/core/verticals.py</code>: BFSI · Y tế · Sản xuất · Ô tô · Năng lượng.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 pt-4 md:grid-cols-2 lg:grid-cols-3">
              {verticals
                .filter((v) => v.axis === "axis_b_enterprise")
                .map((v) => (
                  <div key={v.vertical_id} className="rounded-xl border bg-card p-3.5 text-xs space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold text-primary">{v.display_name}</span>
                      <Badge tone="secondary">{v.vertical_id.toUpperCase()}</Badge>
                    </div>
                    <p className="text-muted-foreground leading-relaxed">{v.description}</p>
                    <div className="flex flex-wrap gap-1">
                      {v.compliance_standards.map((std) => (
                        <Badge key={std} tone="success">{std}</Badge>
                      ))}
                    </div>
                    <div className="rounded bg-muted/40 p-2 text-[11px] text-muted-foreground">{v.guidance_banner}</div>
                  </div>
                ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="border-b bg-muted/30 py-3">
              <CardTitle className="text-sm">Trục B2 — Gói Phục vụ Cộng đồng Việt Nam (Zalo OA 78,3M MAU &amp; Ollama Local)</CardTitle>
              <CardDescription className="text-xs">
                Hộ kinh doanh 2026 · Hành chính 2 cấp (giảm lỗi thời 35,7–61,4% xuống 1,6–16,6%) · Tủ hồ sơ gia đình Ollama 4B/9B.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-3 pt-4 md:grid-cols-3">
              {verticals
                .filter((v) => v.axis === "axis_b_community")
                .map((v) => (
                  <div key={v.vertical_id} className="rounded-xl border border-emerald-500/30 bg-emerald-50/30 dark:bg-emerald-950/20 p-3.5 text-xs space-y-2">
                    <div className="font-bold text-emerald-700 dark:text-emerald-400">{v.display_name}</div>
                    <p className="text-muted-foreground leading-relaxed">{v.description}</p>
                    <div className="flex flex-wrap gap-1">
                      {v.delivery_channels.map((ch) => (
                        <Badge key={ch} tone="secondary">{ch}</Badge>
                      ))}
                    </div>
                    <div className="rounded bg-card p-2 text-[11px] text-muted-foreground border">{v.guidance_banner}</div>
                  </div>
                ))}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}

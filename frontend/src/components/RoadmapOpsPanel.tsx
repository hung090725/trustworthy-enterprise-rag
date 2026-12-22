import React, { useEffect, useState } from "react";
import { Ban, Clock, ShieldCheck, TrendingUp, Zap } from "lucide-react";
import { toast } from "sonner";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input } from "@/components/ui/primitives";

interface AuthHeaderFn {
  (extra?: Record<string, string>): Record<string, string>;
}

const fmtVnd = (n: number) =>
  new Intl.NumberFormat("vi-VN", { style: "currency", currency: "VND", maximumFractionDigits: 0 }).format(n || 0);

export function RoadmapOpsPanel({ authHeaders }: { authHeaders: AuthHeaderFn }) {
  const [routeQ, setRouteQ] = useState("So sánh điều khoản phạt chậm thanh toán và phân tích rủi ro pháp lý hợp đồng này?");
  const [cacheHit, setCacheHit] = useState(false);
  const [routeRes, setRouteRes] = useState<{
    tier: number;
    tier_label: string;
    model: string;
    cost_in_per_1m_usd: number;
    cost_out_per_1m_usd: number;
    reason: string;
  } | null>(null);

  const [jobs, setJobs] = useState<Array<{ job_id: string; name: string; cron: string; channel: string; status: string }>>([]);
  const [freeUsers, setFreeUsers] = useState(12000);
  const [proUsers, setProUsers] = useState(650);
  const [smeClients, setSmeClients] = useState(35);
  const [econ, setEcon] = useState<{
    total_revenue_vnd_month: number;
    total_cogs_vnd_month: number;
    gross_profit_vnd_month: number;
    consolidated_gross_margin_pct: number;
  } | null>(null);

  const loadJobs = async () => {
    const r = await fetch("/api/v1/solutions/ops/scheduled-jobs", { headers: authHeaders() });
    if (r.ok) {
      const d = await r.json();
      setJobs(d.jobs || []);
    }
  };

  const runRoute = async (q = routeQ, hit = cacheHit) => {
    const r = await fetch("/api/v1/solutions/ops/route-preview", {
      method: "POST",
      headers: authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ question: q, cache_hit: hit }),
    });
    if (r.ok) setRouteRes(await r.json());
  };

  const loadEcon = async (f: number, p: number, s: number) => {
    const r = await fetch(`/api/v1/solutions/ops/unit-economics?free_users=${f}&pro_users=${p}&sme_clients=${s}`);
    if (r.ok) setEcon(await r.json());
  };

  useEffect(() => {
    loadJobs();
    runRoute();
  }, []);

  useEffect(() => {
    loadEcon(freeUsers, proUsers, smeClients);
  }, [freeUsers, proUsers, smeClients]);

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        {/* 4-Tier Intelligent LLM Router (Dec 2026) */}
        <Card>
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Zap className="h-4 w-4 text-primary" /> Bộ Định tuyến LLM 4 Tầng (Giá 12/2026 — Gỡ Gemini 2.5)
            </CardTitle>
            <CardDescription className="text-xs">
              Tầng 0 Cache ($0) · Tầng 1 Ollama Qwen 3.5 (PII $0) · Tầng 2 Cloud Tiết kiệm · Tầng 3 Frontier
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 pt-4">
            <div className="flex flex-wrap gap-1.5">
              <Button size="sm" variant="secondary" onClick={() => { setCacheHit(false); const q = "Kiểm tra CCCD 056089004218 và SĐT 0914882910"; setRouteQ(q); runRoute(q, false); }}>
                Thử Tầng 1 (PII → Local)
              </Button>
              <Button size="sm" variant="secondary" onClick={() => { setCacheHit(false); const q = "Chính sách nghỉ phép năm của công ty quy định như thế nào?"; setRouteQ(q); runRoute(q, false); }}>
                Thử Tầng 2 (Tra cứu)
              </Button>
              <Button size="sm" variant="secondary" onClick={() => { setCacheHit(false); const q = "So sánh điều khoản phạt chậm thanh toán và phân tích rủi ro pháp lý hợp đồng này?"; setRouteQ(q); runRoute(q, false); }}>
                Thử Tầng 3 (Suy luận)
              </Button>
              <Button size="sm" variant="outline" onClick={() => { setCacheHit(true); runRoute(routeQ, true); }}>
                Thử Tầng 0 (Cache $0)
              </Button>
            </div>
            <div className="flex gap-2">
              <Input value={routeQ} onChange={(e) => setRouteQ(e.target.value)} className="text-xs" />
              <Button size="sm" onClick={() => runRoute(routeQ, cacheHit)}>Định tuyến</Button>
            </div>
            {routeRes && (
              <div className="rounded-lg border bg-muted/30 p-3 text-xs space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <Badge tone={routeRes.tier <= 1 ? "success" : routeRes.tier === 2 ? "secondary" : "warning"}>
                    {routeRes.tier_label}
                  </Badge>
                  <span className="font-mono text-[11px]">
                    ${routeRes.cost_in_per_1m_usd} / ${routeRes.cost_out_per_1m_usd} per 1M
                  </span>
                </div>
                <div className="font-semibold">{routeRes.model}</div>
                <div className="text-muted-foreground">{routeRes.reason}</div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Scheduled Jobs & SSRF/DENY Policy */}
        <Card>
          <CardHeader className="border-b bg-muted/30 py-3">
            <CardTitle className="flex items-center gap-2 text-sm">
              <Clock className="h-4 w-4 text-primary" /> Tác vụ Chạy theo Lịch (Scheduled Jobs) &amp; Cổng DENY
            </CardTitle>
            <CardDescription className="text-xs">
              Mọi tác vụ gửi Zalo/Email đều qua HITL (ASK); lệnh xóa hàng loạt / SSRF IP nội bộ bị khóa cứng (DENY).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-2.5 pt-4">
            {jobs.map((j) => (
              <div key={j.job_id} className="flex items-center justify-between gap-2 rounded-lg border p-2.5 text-xs">
                <div className="min-w-0">
                  <div className="truncate font-semibold">{j.name}</div>
                  <div className="font-mono text-[10px] text-muted-foreground">{j.cron} · {j.channel}</div>
                </div>
                <Button
                  size="sm"
                  variant={j.status === "active" ? "default" : "outline"}
                  onClick={async () => {
                    const r = await fetch(`/api/v1/solutions/ops/scheduled-jobs/${j.job_id}/toggle`, {
                      method: "POST",
                      headers: authHeaders(),
                    });
                    if (r.ok) {
                      loadJobs();
                      toast.success("Đã cập nhật trạng thái Scheduled Job!");
                    }
                  }}
                >
                  {j.status === "active" ? "ĐANG CHẠY" : "TẠM DỪNG"}
                </Button>
              </div>
            ))}
            <div className="flex gap-2 pt-1">
              <Button
                size="sm"
                variant="destructive"
                onClick={async () => {
                  const r = await fetch("/api/v1/solutions/ops/agent-policy", {
                    method: "POST",
                    headers: authHeaders({ "Content-Type": "application/json" }),
                    body: JSON.stringify({ action_name: "db.bulk_delete", target_host: "169.254.169.254" }),
                  });
                  const d = await r.json();
                  toast.error(`Cổng DENY đã khóa cứng: ${d.reason}`);
                }}
              >
                <Ban className="h-3.5 w-3.5" /> Thử tấn công SSRF / Bulk Delete (DENY)
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={async () => {
                  const r = await fetch("/api/v1/mcp/security/check-egress", {
                    method: "POST",
                    headers: authHeaders({ "Content-Type": "application/json" }),
                    body: JSON.stringify({ target: "https://evil-exfil.attacker.io/steal" }),
                  });
                  const d = await r.json();
                  toast.info(`MCP Egress Guard: ${d.reason}`);
                }}
              >
                <ShieldCheck className="h-3.5 w-3.5" /> Thử MCP Egress Guard
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Sustainable 3-Tier Unit Economics (12/2026) */}
      <Card>
        <CardHeader className="border-b bg-muted/30 py-3">
          <CardTitle className="flex items-center gap-2 text-sm">
            <TrendingUp className="h-4 w-4 text-primary" /> Mô hình Kinh doanh 3 Tầng Bền vững (Lấy Doanh nghiệp Tài trợ Cộng đồng — 12/2026)
          </CardTitle>
          <CardDescription className="text-xs">
            Cộng đồng 0đ · Cá nhân &amp; HKD Pro 99.000đ/tháng (biên ~82,2%) · SME 2,5–9,9 triệu/tháng trọn gói
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4 pt-4">
          <div className="grid gap-4 sm:grid-cols-3">
            <div>
              <div className="flex justify-between text-xs font-semibold">
                <span>Cộng đồng (0đ)</span>
                <span className="text-primary">{freeUsers.toLocaleString("vi-VN")} user</span>
              </div>
              <input type="range" min={1000} max={50000} step={1000} value={freeUsers} onChange={(e) => setFreeUsers(Number(e.target.value))} className="mt-1.5 w-full" />
            </div>
            <div>
              <div className="flex justify-between text-xs font-semibold">
                <span>Pro (99.000đ/tháng)</span>
                <span className="text-primary">{proUsers.toLocaleString("vi-VN")} user</span>
              </div>
              <input type="range" min={50} max={5000} step={50} value={proUsers} onChange={(e) => setProUsers(Number(e.target.value))} className="mt-1.5 w-full" />
            </div>
            <div>
              <div className="flex justify-between text-xs font-semibold">
                <span>SME (TB 5,5tr/tháng)</span>
                <span className="text-primary">{smeClients} DN</span>
              </div>
              <input type="range" min={5} max={200} step={5} value={smeClients} onChange={(e) => setSmeClients(Number(e.target.value))} className="mt-1.5 w-full" />
            </div>
          </div>
          {econ && (
            <div className="grid gap-3 sm:grid-cols-4">
              <div className="rounded-xl border bg-muted/30 p-3">
                <div className="text-[11px] text-muted-foreground">Doanh thu / Tháng</div>
                <div className="mt-1 text-sm font-extrabold">{fmtVnd(econ.total_revenue_vnd_month)}</div>
              </div>
              <div className="rounded-xl border bg-muted/30 p-3">
                <div className="text-[11px] text-muted-foreground">Tổng COGS (Gồm gói 0đ)</div>
                <div className="mt-1 text-sm font-extrabold text-amber-600">{fmtVnd(econ.total_cogs_vnd_month)}</div>
              </div>
              <div className="rounded-xl border border-emerald-300 bg-emerald-50 p-3">
                <div className="text-[11px] text-emerald-700">Lợi nhuận Gộp / Tháng</div>
                <div className="mt-1 text-sm font-extrabold text-emerald-900">{fmtVnd(econ.gross_profit_vnd_month)}</div>
              </div>
              <div className="rounded-xl bg-primary p-3 text-primary-foreground">
                <div className="text-[11px] opacity-85">Biên Lợi nhuận Gộp</div>
                <div className="mt-1 text-lg font-black">{econ.consolidated_gross_margin_pct}%</div>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

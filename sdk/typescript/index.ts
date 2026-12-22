/**
 * Official TypeScript SDK for Trustworthy Enterprise RAG Platform (OpenAPI 3.1 aligned).
 * Supports W3C traceparent propagation, Idempotency-Key, backoff retries, and SSE streaming.
 */

export interface RagAskRequest {
  question: string;
  top_k?: number;
  use_db?: boolean;
  tenant_slug?: string;
}

export interface VerifiedClaim {
  statement: string;
  evidence_id: string;
  quote: string;
  source_file?: string;
  source_location?: string;
}

export interface RagAskResponse {
  status: "verified" | "partially_verified" | "insufficient_evidence";
  answer: string;
  verification_ratio: number;
  verified_claims: VerifiedClaim[];
}

export interface ClientOptions {
  baseUrl?: string;
  apiKey?: string;
  bearerToken?: string;
  maxRetries?: number;
}

function makeTraceparent(): string {
  const hex = (len: number) =>
    Array.from({ length: len }, () => Math.floor(Math.random() * 16).toString(16)).join("");
  return `00-${hex(32)}-${hex(16)}-01`;
}

export class TrustworthyRagClient {
  private readonly baseUrl: string;
  private readonly apiKey: string;
  private readonly bearerToken: string;
  private readonly maxRetries: number;

  constructor(opts: ClientOptions = {}) {
    this.baseUrl = (opts.baseUrl ?? "http://127.0.0.1:8000").replace(/\/+$/, "");
    this.apiKey = opts.apiKey ?? "";
    this.bearerToken = opts.bearerToken ?? "";
    this.maxRetries = Math.max(0, opts.maxRetries ?? 2);
  }

  private buildHeaders(idempotencyKey?: string, traceparent?: string): Record<string, string> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      Accept: "application/json",
      traceparent: traceparent ?? makeTraceparent(),
      "Idempotency-Key": idempotencyKey ?? `ts-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`,
    };
    if (this.apiKey) headers["X-API-Key"] = this.apiKey;
    if (this.bearerToken) headers["Authorization"] = `Bearer ${this.bearerToken}`;
    return headers;
  }

  async ask(req: RagAskRequest, opts?: { idempotencyKey?: string; traceparent?: string }): Promise<RagAskResponse> {
    const headers = this.buildHeaders(opts?.idempotencyKey, opts?.traceparent);
    for (let attempt = 0; attempt <= this.maxRetries; attempt++) {
      const res = await fetch(`${this.baseUrl}/api/v1/rag/ask`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          question: req.question,
          top_k: req.top_k ?? 5,
          use_db: req.use_db ?? false,
          tenant_slug: req.tenant_slug ?? "abc-corp",
        }),
      });
      if ([429, 502, 503, 504].includes(res.status) && attempt < this.maxRetries) {
        await new Promise((r) => setTimeout(r, 250 * 2 ** attempt));
        continue;
      }
      if (!res.ok) {
        throw new Error(`RAG API error HTTP ${res.status}`);
      }
      return (await res.json()) as RagAskResponse;
    }
    throw new Error("RAG API retries exhausted");
  }
}

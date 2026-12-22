/** Official TypeScript SDK for Trustworthy Enterprise RAG Platform. */
export interface AskOptions {
  top_k?: number;
  use_db?: boolean;
  conversation_id?: string;
}

export class TrustworthyRagClient {
  constructor(
    private readonly baseUrl: string,
    private readonly apiKey?: string,
    private readonly bearerToken?: string,
  ) {}

  private headers(): Record<string, string> {
    const h: Record<string, string> = { "Content-Type": "application/json" };
    if (this.apiKey) h["X-API-Key"] = this.apiKey;
    if (this.bearerToken) h["Authorization"] = `Bearer ${this.bearerToken}`;
    return h;
  }

  async ask(question: string, opts: AskOptions = {}): Promise<Record<string, unknown>> {
    const res = await fetch(`${this.baseUrl.replace(/\/$/, "")}/api/v1/rag/ask`, {
      method: "POST",
      headers: this.headers(),
      body: JSON.stringify({ question, top_k: opts.top_k ?? 3, use_db: opts.use_db ?? false, conversation_id: opts.conversation_id }),
    });
    if (!res.ok) throw new Error(`RAG API failed: ${res.status}`);
    return res.json();
  }
}

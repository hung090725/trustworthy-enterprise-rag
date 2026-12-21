# Security Architecture

> Tham chiếu hướng dẫn kỹ thuật từ OWASP ASVS, OWASP API Security Top 10, OWASP Top 10 for LLM Applications và NIST AI RMF (không tự tuyên bố đạt chứng nhận chính thức).

## 1. Authentication Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant API as Auth API (/api/v1/auth)
    participant Guard as LoginProtectionGuard
    participant DB as PostgreSQL (users)

    C->>API: POST /login (tenant_slug, email, password)
    API->>Guard: check_allowed(ip:tenant:email)
    API->>DB: SELECT user JOIN tenant
    API->>API: verify_password(scrypt + hmac.compare_digest)
    alt Invalid credentials
        API->>Guard: record_failure() (lockout after 5 fails)
        API-->>C: 401 AuthenticationError
    else Valid credentials
        API->>Guard: record_success()
        API-->>C: Access JWT + Refresh JWT (jti, iss, aud, exp)
    end
```

## 2. Authorization Flow (Fail-Closed RBAC + Tenant Isolation)

```mermaid
flowchart TD
    Req["Request + AuthenticatedUser"] --> Tenant{"user.tenant_id == doc.tenant_id?"}
    Tenant -->|No| Deny["DENY (403 / Excluded)"]
    Tenant -->|Yes| Admin{"role in super_admin/org_admin/admin?"}
    Admin -->|Yes| Allow["ALLOW"]
    Admin -->|No| Mgr{"department_manager & same dept & not restricted?"}
    Mgr -->|Yes| Allow
    Mgr -->|No| Pub{"read & public/internal?"}
    Pub -->|Yes| Allow
    Pub -->|No| Grant{"Explicit grant in document_access_grants?"}
    Grant -->|Yes| Allow
    Grant -->|No| Deny
```

## 3. Security Boundaries

```mermaid
flowchart LR
    Internet["Untrusted Client Input"] -->|"64KB Stream / 10MB Cap / Rate Limit / Headers"| GW["FastAPI Boundary"]
    GW -->|"JWT + RBAC Check"| Core["Application Core"]
    Core -->|"untrusted_document_evidence + PI Sanitizer"| LLM["External / Local LLM"]
    LLM -->|"JSON Claims Only"| Verifier["Backend Verifier + PII Masker"]
    Core -->|"Tenant RLS + Parameterized SQL"| PG[("PostgreSQL + pgvector")]
```

"""Vietnam Specialized Product Suites: Gói 1 (Household Tax 2026) & Gói 2 (Civic Admin & Life Legal)."""

from app.solutions.civic_legal import (
    CIVIC_FORM_TEMPLATES,
    CIVIC_LEGAL_KB,
    audit_life_contract_risks,
    chunk_vietnamese_legal_text,
    generate_civic_form_docx,
    query_civic_legal_temporal,
)
from app.solutions.household_tax import (
    HOUSEHOLD_TAX_REGULATIONS_KB,
    InvoiceEntry,
    export_household_ledger_xlsx,
    extract_invoice_from_image_bytes,
    get_upcoming_tax_deadlines,
    household_ledger_store,
    parse_invoice_from_text,
    query_tax_regulations_temporal,
)
from app.solutions.personal_vault import (
    MEDICAL_DISCLAIMER_VI,
    VAULT_CATEGORIES,
    is_medical_query,
    personal_vault_store,
)
from app.solutions.sme_guard import (
    SME_ROLE_PROFILES,
    ask_sme_guard,
    calculate_sme_saas_roi,
    list_sme_documents_for_role,
    load_sme_mock_documents,
)

__all__ = [
    "CIVIC_FORM_TEMPLATES",
    "CIVIC_LEGAL_KB",
    "HOUSEHOLD_TAX_REGULATIONS_KB",
    "InvoiceEntry",
    "audit_life_contract_risks",
    "chunk_vietnamese_legal_text",
    "export_household_ledger_xlsx",
    "extract_invoice_from_image_bytes",
    "generate_civic_form_docx",
    "get_upcoming_tax_deadlines",
    "household_ledger_store",
    "parse_invoice_from_text",
    "query_civic_legal_temporal",
    "query_tax_regulations_temporal",
]

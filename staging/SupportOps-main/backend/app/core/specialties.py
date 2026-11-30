from typing import Any

# Intent to Specialty Mapping
INTENT_TO_SPECIALTY_MAPPING: dict[str, str] = {
    "shipping_delay": "shipping_support",
    "lost_package": "shipping_support",
    "delivery_exception": "shipping_support",
    "tracking_issue": "shipping_support",

    "billing_issue": "billing_support",
    "invoice_question": "billing_support",
    "unexpected_charge": "billing_support",
    "payment_failed": "billing_support",

    "refund_request": "refund_support",
    "refund_status": "refund_support",

    "replacement_request": "returns_replacement",
    "damaged_item": "returns_replacement",
    "wrong_item": "returns_replacement",

    "fraud_report": "fraud_review",
    "account_takeover": "fraud_review",
    "suspicious_transaction": "fraud_review",

    "technical_issue": "technical_support",
    "integration_error": "technical_support",
    "product_bug": "technical_support",

    "subscription_change": "subscription_support",
    "plan_question": "subscription_support",
    "renewal_issue": "subscription_support",

    "cancellation_request": "cancellation_retention",
    "retention_risk": "cancellation_retention",

    "vip_request": "vip_support",
    "high_value_customer": "vip_support",
    
    "account_security": "account_access",
    "password_problem": "account_access",
    
    "payment_risk": "payment_risk",

    "unknown": "general_support",
    "general_question": "general_support",
}

# Fallback Configuration
SPECIALTY_COMPATIBILITY: dict[str, list[str]] = {
    "shipping_support": ["general_support"],
    "returns_replacement": ["shipping_support", "general_support"],
    "fraud_review": ["supervisor_review"], # Strict fallback
    "payment_risk": ["supervisor_review"], # Strict fallback
    "account_access": ["supervisor_review"], # Strict fallback
    "billing_support": ["general_support"],
    "refund_support": ["billing_support", "general_support"],
    "technical_support": ["general_support"],
    "subscription_support": ["general_support"],
    "cancellation_retention": ["general_support"],
    "vip_support": ["supervisor_review"],
    "general_support": [],
}

# AI Specialist Catalog
AI_SPECIALISTS: dict[str, dict[str, Any]] = {
    "general_support": {
        "display_name": "General Support AI",
        "description": "Handles general inquiries and routing.",
        "primary_specialty_id": "general_support",
        "knowledge_scope": "general company policies, basic product info",
        "supported_intents": ["unknown", "general_question"],
    },
    "shipping_support": {
        "display_name": "Shipping Support AI",
        "description": "Handles delayed orders, lost packages, and tracking issues.",
        "primary_specialty_id": "shipping_support",
        "knowledge_scope": "shipping policies, carrier guidance, delivery exceptions, replacement-after-loss guidance",
        "supported_intents": ["shipping_delay", "lost_package", "tracking_issue", "delivery_exception"],
    },
    "billing_support": {
        "display_name": "Billing Support AI",
        "description": "Handles invoices, unexpected charges, and payments.",
        "primary_specialty_id": "billing_support",
        "knowledge_scope": "invoice formatting, billing dates, payment processors",
        "supported_intents": ["billing_issue", "invoice_question", "unexpected_charge", "payment_failed"],
    },
    "returns_replacement": {
        "display_name": "Returns and Replacement AI",
        "description": "Handles wrong or damaged items and replacement requests.",
        "primary_specialty_id": "returns_replacement",
        "knowledge_scope": "return requirements, replacement eligibility, damaged items process",
        "supported_intents": ["replacement_request", "damaged_item", "wrong_item"],
    },
    "refund_support": {
        "display_name": "Refund Support AI",
        "description": "Handles refund processing and status.",
        "primary_specialty_id": "refund_support",
        "knowledge_scope": "refund timelines, cancellation policies",
        "supported_intents": ["refund_request", "refund_status"],
    },
    "fraud_review": {
        "display_name": "Fraud Review AI",
        "description": "Investigates fraud and account takeovers.",
        "primary_specialty_id": "fraud_review",
        "knowledge_scope": "fraud detection processes, account securing procedures",
        "supported_intents": ["fraud_report", "account_takeover", "suspicious_transaction"],
    },
    "payment_risk": {
        "display_name": "Payment Risk AI",
        "description": "Investigates high-risk payments.",
        "primary_specialty_id": "payment_risk",
        "knowledge_scope": "payment holding, risk verification",
        "supported_intents": ["payment_risk"],
    },
    "account_access": {
        "display_name": "Account Access AI",
        "description": "Handles security and login issues.",
        "primary_specialty_id": "account_access",
        "knowledge_scope": "password resets, two-factor authentication recovery",
        "supported_intents": ["account_security", "password_problem"],
    },
    "technical_support": {
        "display_name": "Technical Support AI",
        "description": "Handles product bugs and integration errors.",
        "primary_specialty_id": "technical_support",
        "knowledge_scope": "API docs, troubleshooting guides, known issues",
        "supported_intents": ["technical_issue", "integration_error", "product_bug"],
    },
    "subscription_support": {
        "display_name": "Subscription Support AI",
        "description": "Handles subscription plans and renewals.",
        "primary_specialty_id": "subscription_support",
        "knowledge_scope": "plan tiers, renewal policies, upgrade paths",
        "supported_intents": ["subscription_change", "plan_question", "renewal_issue"],
    },
    "cancellation_retention": {
        "display_name": "Cancellation and Retention AI",
        "description": "Handles cancellation requests and retention.",
        "primary_specialty_id": "cancellation_retention",
        "knowledge_scope": "retention offers, cancellation impact, off-boarding",
        "supported_intents": ["cancellation_request", "retention_risk"],
    },
    "vip_support": {
        "display_name": "VIP Support AI",
        "description": "Dedicated handling for high-value customers.",
        "primary_specialty_id": "vip_support",
        "knowledge_scope": "VIP SLAs, white-glove procedures",
        "supported_intents": ["vip_request", "high_value_customer"],
    },
}

def resolve_ai_specialty(intent: str) -> dict[str, Any]:
    specialty_id = INTENT_TO_SPECIALTY_MAPPING.get(intent, "general_support")
    return AI_SPECIALISTS.get(specialty_id, AI_SPECIALISTS["general_support"])

def get_specialty_fallback_chain(specialty_id: str) -> list[str]:
    chain = [specialty_id]
    fallbacks = SPECIALTY_COMPATIBILITY.get(specialty_id, [])
    chain.extend(fallbacks)
    return chain

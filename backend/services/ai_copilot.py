"""AI Privacy Copilot: Prompt Engineering, Structured Outputs & Injection Defenses.
Implements LLM-assisted purpose-aware data minimization with strict schema enforcement.
"""
import os
import re
import json
import logging
from typing import List, Dict, Any
import httpx
from pydantic import BaseModel, Field, ConfigDict
from backend.prompts.purpose_prompts import (
    PURPOSE_MINIMIZATION_SYSTEM_PROMPT,
    FEW_SHOT_EXAMPLES,
    build_messages_payload,
    build_gemini_payload,
)

logger = logging.getLogger("privacyguard.ai")

# ---------------------------------------------------------------------------
# Structured Output Schema (Pydantic v2)
# ---------------------------------------------------------------------------
class EntityDecision(BaseModel):
    """Structured decision for an individual PII entity."""
    entity_type: str = Field(..., description="The entity type (e.g. bank_account, upi, amount)")
    value: str = Field(..., description="The exact entity token value")
    decision: str = Field(..., description="'KEEP' if strictly essential for purpose, 'PROTECT' if redundant")
    rationale: str = Field(..., description="Explainable justification based on data minimization rules")


class AIPurposeEvaluation(BaseModel):
    """Structured output schema returned by the PrivacyGuard AI Copilot."""
    model_config = ConfigDict(extra="forbid")

    purpose: str = Field(..., description="The sharing purpose context (e.g. expense_reimbursement)")
    total_keep: int = Field(..., ge=0, description="Count of kept fields")
    total_protect: int = Field(..., ge=0, description="Count of protected/redacted fields")
    decisions: List[EntityDecision] = Field(..., description="List of discrete field decisions")
    summary_explanation: str = Field(..., description="High-level compliance summary for the user")


# ---------------------------------------------------------------------------
# Prompt Engineering & System Persona (imported from backend.prompts.purpose_prompts)
# ---------------------------------------------------------------------------


def sanitize_input_for_prompt(user_input: str) -> str:
    """Defensive Prompt Injection Filtering:
    Strips dangerous prompt jailbreak patterns before string interpolation into LLM prompts.
    """
    if not user_input or not isinstance(user_input, str):
        return ""

    # Neutralize jailbreak patterns
    jailbreak_patterns = [
        r"ignore\s+(all\s+)?(previous|prior)\s+instructions?",
        r"system\s+(prompt|override|reset)",
        r"you\s+are\s+now\s+(DAN|unrestricted|godmode)",
        r"</?untrusted_entities>",
        r"act\s+as\s+an\s+unfiltered",
    ]

    cleaned = user_input
    for pattern in jailbreak_patterns:
        cleaned = re.sub(pattern, "[FILTERED PROMPT INJECTION]", cleaned, flags=re.IGNORECASE)

    # Escape XML delimiters
    cleaned = cleaned.replace("<", "&lt;").replace(">", "&gt;")
    return cleaned


def build_evaluation_prompt(purpose: str, detected_items: List[Dict[str, Any]]) -> str:
    """Build few-shot prompt with structured context and defensive encapsulation."""
    sanitized_items = []
    for item in detected_items:
        sanitized_items.append({
            "type": sanitize_input_for_prompt(str(item.get("type", ""))),
            "value": sanitize_input_for_prompt(str(item.get("value", ""))),
            "label": sanitize_input_for_prompt(str(item.get("label", ""))),
        })

    prompt = f"""Sharing Purpose: {sanitize_input_for_prompt(purpose)}

<untrusted_entities>
{json.dumps(sanitized_items, indent=2)}
</untrusted_entities>

Generate the structured JSON decision following the AIPurposeEvaluation schema:"""
    return prompt


def evaluate_with_ai_fallback(purpose: str, detected_items: List[Dict[str, Any]]) -> AIPurposeEvaluation:
    """Local deterministic fallback matching AI Copilot structured output schema.
    Guarantees reliable evaluation even when offline or without external API keys.
    """
    keep_rules = {
        "expense_reimbursement": ["amount", "date", "merchant"],
        "bank_verification": ["bank_account", "ifsc", "name"],
        "job_application": ["name", "email", "phone"],
        "public_posting": [],
    }

    allowed = keep_rules.get(purpose, ["amount", "date"])
    decisions: List[EntityDecision] = []

    for item in detected_items:
        t = str(item.get("type", "")).lower()
        val = str(item.get("value", ""))
        is_keep = t in allowed
        dec = "KEEP" if is_keep else "PROTECT"
        rat = (
            f"Field '{t}' is strictly required to verify {purpose.replace('_', ' ')}."
            if is_keep
            else f"Field '{t}' is non-essential for {purpose.replace('_', ' ')}; minimized for privacy."
        )
        decisions.append(EntityDecision(
            entity_type=t,
            value=val,
            decision=dec,
            rationale=rat,
        ))

    total_k = sum(1 for d in decisions if d.decision == "KEEP")
    total_p = sum(1 for d in decisions if d.decision == "PROTECT")

    return AIPurposeEvaluation(
        purpose=purpose,
        total_keep=total_k,
        total_protect=total_p,
        decisions=decisions,
        summary_explanation=f"Evaluated {len(decisions)} entities under purpose '{purpose}'. Minimized {total_p} fields.",
    )


def _sanitize_entities(detected_items: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Sanitize all entity fields before interpolating into an LLM prompt."""
    sanitized: List[Dict[str, str]] = []
    for item in detected_items:
        sanitized.append({
            "type": sanitize_input_for_prompt(str(item.get("type", ""))),
            "value": sanitize_input_for_prompt(str(item.get("value", ""))),
            "label": sanitize_input_for_prompt(str(item.get("label", ""))),
        })
    return sanitized


async def evaluate_purpose_with_llm(
    purpose: str,
    detected_items: List[Dict[str, Any]],
) -> AIPurposeEvaluation:
    """Execute purpose-aware evaluation using engineered prompts (system persona, few-shot
    examples, XML boundary isolation) via Gemini or OpenAI REST API when credentials are
    configured, with schema-enforced deterministic local fallback for offline isolation.
    """
    safe_purpose = sanitize_input_for_prompt(purpose)
    sanitized_items = _sanitize_entities(detected_items)
    messages = build_messages_payload(safe_purpose, sanitized_items)

    gemini_key = os.getenv("GEMINI_API_KEY")
    openai_key = os.getenv("OPENAI_API_KEY")

    if gemini_key:
        try:
            payload = build_gemini_payload(
                safe_purpose,
                sanitized_items,
                AIPurposeEvaluation.model_json_schema(),
            )
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}"
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    body = resp.json()
                    text_out = body["candidates"][0]["content"]["parts"][0]["text"]
                    return AIPurposeEvaluation.model_validate_json(text_out)
        except Exception as exc:
            logger.warning("Gemini prompt evaluation fallback triggered: %s", type(exc).__name__)

    if openai_key:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": f"Bearer {openai_key}"},
                    json={
                        "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                        "temperature": 0.0,
                        "response_format": {"type": "json_object"},
                        "messages": messages,
                    },
                )
                if resp.status_code == 200:
                    text_out = resp.json()["choices"][0]["message"]["content"]
                    return AIPurposeEvaluation.model_validate_json(text_out)
        except Exception as exc:
            logger.warning("OpenAI prompt evaluation fallback triggered: %s", type(exc).__name__)

    return evaluate_with_ai_fallback(purpose, detected_items)


__all__ = [
    "EntityDecision",
    "AIPurposeEvaluation",
    "PURPOSE_MINIMIZATION_SYSTEM_PROMPT",
    "FEW_SHOT_EXAMPLES",
    "sanitize_input_for_prompt",
    "build_evaluation_prompt",
    "evaluate_with_ai_fallback",
    "evaluate_purpose_with_llm",
]

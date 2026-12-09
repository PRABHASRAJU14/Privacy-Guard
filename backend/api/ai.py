"""API router for AI-Assisted Purpose Minimization & LLM Evaluation."""
import logging
from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import List, Dict, Any
from backend.services.ai_copilot import (
    AIPurposeEvaluation,
    build_evaluation_prompt,
    evaluate_purpose_with_llm,
    PURPOSE_MINIMIZATION_SYSTEM_PROMPT,
    PRIVACY_GUARD_TOOLS,
    VectorKnowledgeBase,
    run_autonomous_agent,
    stream_ai_evaluation,
    run_llm_eval_benchmark,
    _shared_cost_monitor,
)
from backend.prompts.purpose_prompts import FEW_SHOT_EXAMPLES, build_messages_payload

logger = logging.getLogger("privacyguard.api.ai")
router = APIRouter(prefix="/api/ai", tags=["AI Copilot & Structured Evaluation"])


class AIEvaluationRequest(BaseModel):
    purpose: str = Field(default="expense_reimbursement", description="Sharing purpose")
    detected: List[Dict[str, Any]] = Field(default_factory=list, description="List of detected PII entities")


@router.post(
    "/evaluate-purpose",
    response_model=AIPurposeEvaluation,
    status_code=status.HTTP_200_OK,
    summary="Evaluate purpose minimization via structured AI Copilot",
)
async def evaluate_purpose_ai(payload: AIEvaluationRequest) -> AIPurposeEvaluation:
    """Evaluates detected entities using structured prompt engineering and defensive encapsulation.
    Returns typed AIPurposeEvaluation schema with zero raw data leakage.
    """
    try:
        engineered_prompt = build_evaluation_prompt(payload.purpose, payload.detected)
        logger.info(
            "AI Copilot evaluating purpose '%s' on %d entities (prompt_chars=%d)",
            payload.purpose,
            len(payload.detected),
            len(engineered_prompt),
        )
        return await evaluate_purpose_with_llm(payload.purpose, payload.detected)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("AI evaluation failure: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to evaluate purpose via AI Copilot.",
        )


@router.get(
    "/prompt-template",
    status_code=status.HTTP_200_OK,
    summary="Inspect prompt engineering system template and injection defenses",
)
async def get_prompt_template():
    """Returns the system prompt and defense configuration for audit inspection."""
    return {
        "system_prompt": PURPOSE_MINIMIZATION_SYSTEM_PROMPT,
        "few_shot_examples": FEW_SHOT_EXAMPLES,
        "sample_messages_payload": build_messages_payload(
            "expense_reimbursement",
            [{"type": "amount", "value": "₹1,200", "label": "Transaction Amount"}],
        ),
        "defense_mechanisms": [
            "Encapsulation inside <untrusted_entities> delimiters",
            "Jailbreak regex pattern sanitization",
            "Few-shot role-delimited system/user/assistant framing",
            "Pydantic strict schema validation (extra='forbid')",
            "Deterministic fallback pipeline",
        ],
    }


class AgentRequest(BaseModel):
    text: str = Field(..., min_length=1)
    purpose: str = Field(default="expense_reimbursement")


class RagQueryRequest(BaseModel):
    query: str = Field(default="expense reimbursement")
    top_k: int = Field(default=2, ge=1, le=5)


@router.get("/tools", status_code=status.HTTP_200_OK, summary="List declared AI function-calling tools")
async def list_ai_tools():
    return {"tools": PRIVACY_GUARD_TOOLS}


@router.post("/agent", status_code=status.HTTP_200_OK, summary="Run multi-step autonomous ReAct agent")
async def run_agent(payload: AgentRequest):
    return await run_autonomous_agent(payload.text, payload.purpose)


@router.get("/eval", status_code=status.HTTP_200_OK, summary="Run LLM evaluation benchmark set")
async def get_eval_results():
    return run_llm_eval_benchmark()


@router.get("/stream", summary="Stream real-time AI compliance chunks via SSE")
async def stream_ai(text: str = Query(default="Merchant Uber Amount ₹2,850 Bank 482100987712"), purpose: str = Query(default="expense_reimbursement")):
    return StreamingResponse(stream_ai_evaluation(text, purpose), media_type="text/event-stream")


@router.post("/rag", status_code=status.HTTP_200_OK, summary="Retrieve policy documents using RAG vector similarity")
async def rag_search(payload: RagQueryRequest):
    kb = VectorKnowledgeBase()
    return {"query": payload.query, "matches": kb.retrieve(payload.query, top_k=payload.top_k)}


@router.get("/cost", status_code=status.HTTP_200_OK, summary="Inspect token and cost monitoring telemetry")
async def get_token_cost():
    return _shared_cost_monitor.summary()

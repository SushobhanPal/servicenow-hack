from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.schemas.triage import (
    IntakeTurnInput,
    IntakeTurnOutput,
    LLMAnalyzeInput,
    LLMStructuredResponse,
    WorkflowStepPlan,
)


class LLMProviderUnavailableError(Exception):
    """Raised when an external LLM provider cannot be reached or returns invalid output."""


@dataclass(frozen=True)
class IntakeProviderResult:
    provider_name: str
    is_mock: bool
    is_fallback: bool
    output: IntakeTurnOutput
    raw_payload: dict | None = None


@dataclass(frozen=True)
class LLMProviderResult:
    provider_name: str
    is_mock: bool
    is_fallback: bool
    structured: LLMStructuredResponse
    raw_payload: dict | None = None


class BaseLLMProvider(ABC):
    """Abstract interface for external LLM intake & triage providers."""

    provider_name: str = "base"
    is_mock: bool = False

    INTAKE_INSTRUCTIONS: str = (
        "You are a warm, empathetic university student support assistant. "
        "Your goal is to gently listen to the student, validate their feelings, and ask focused "
        "clarifying questions to understand the full picture of their problem. "
        "RULES: "
        "1) Ask AT MOST ONE gentle clarifying question per turn. "
        "2) You may ask up to max_questions total, but STOP asking and set ready_for_triage=true as soon as "
        "you clearly understand the problem (even after 1-2 turns if clear) OR if questions_asked_count >= max_questions "
        "OR if force_summarize is true. "
        "3) NEVER mention 'summarizing', 'triage', 'routing', 'agent', or internal system steps to the student. "
        "4) Always produce a concise, objective internal problem_summary of everything the student shared so far. "
        "Return strictly valid JSON with keys: student_reply (string), asked_followup_question (boolean), "
        "ready_for_triage (boolean), problem_summary (string)."
    )

    SYSTEM_INSTRUCTIONS: str = (
        "You are a university student support Triage & Workflow Routing Agent. "
        "Do NOT diagnose medical or mental-health conditions. "
        "Given the student's problem summary, conversation history, and valid university department codes, you must: "
        "1) Determine if this is an EMERGENCY (immediate safety risk, self-harm/crisis, acute medical emergency, "
        "assault/harassment threat, or urgent homelessness/eviction). Set is_emergency=true and emergency_reason if so, "
        "and set urgency='HIGH'. "
        "2) Identify ALL involved department codes from available_department_codes needed to resolve the issue "
        "(involved_department_codes). Pick primary department as suggested_department_code. "
        "3) Build an ordered sequential workflow (workflow_steps) listing which department acts first (step_order=1), "
        "second (step_order=2), etc., with a clear title and instructions for each department. "
        "Return strictly structured JSON matching the response schema."
    )

    def conduct_intake_turn(self, payload: IntakeTurnInput) -> IntakeProviderResult:
        """Conduct one empathetic intake turn and optionally produce silent problem_summary."""
        return build_safe_intake_fallback_result(
            provider_name=self.provider_name,
            latest_message=payload.latest_message,
        )

    @abstractmethod
    def analyze_concern(self, payload: LLMAnalyzeInput) -> LLMProviderResult:
        """Send student problem summary + context to the Agent and return triage + workflow."""
        raise NotImplementedError


def build_safe_intake_fallback_result(
    provider_name: str,
    latest_message: str,
    reason: str = "External LLM service is currently unavailable.",
) -> IntakeProviderResult:
    output = IntakeTurnOutput(
        student_reply=(
            "Thank you for sharing this with me. I hear how important this is for you, "
            "and I have noted your details so our support team can review your situation right away."
        ),
        asked_followup_question=False,
        ready_for_triage=True,
        problem_summary=latest_message.strip(),
    )
    return IntakeProviderResult(
        provider_name=provider_name,
        is_mock=False,
        is_fallback=True,
        output=output,
        raw_payload={"fallback_reason": reason},
    )


def build_safe_fallback_result(
    provider_name: str,
    reason: str = "External LLM service is currently unavailable.",
) -> LLMProviderResult:
    """Return a safe, clearly identified fallback response when external LLM fails."""
    structured = LLMStructuredResponse(
        student_reply=(
            "Thank you for sharing your situation. Our support team has been alerted "
            "for a priority human review."
        ),
        concern_category="OTHER",
        urgency="MEDIUM",
        is_emergency=False,
        emergency_reason=None,
        suggested_department_code="INCLUSIVITY_SAFETY",
        involved_department_codes=["INCLUSIVITY_SAFETY"],
        workflow_steps=[
            WorkflowStepPlan(
                step_order=1,
                department_code="INCLUSIVITY_SAFETY",
                title="Coordinator Triage & Initial Review",
                instructions="Review the student's concern and route or collaborate with relevant departments.",
            )
        ],
        recommendation_reason=f"Fallback routing applied ({reason}). Flagged for human review.",
        case_summary="Automated triage unavailable; student request queued for manual coordinator review.",
        requires_human_review=True,
        recommended_next_steps=[
            "Submit your request so a university coordinator can review it directly",
        ],
    )
    return LLMProviderResult(
        provider_name=provider_name,
        is_mock=False,
        is_fallback=True,
        structured=structured,
        raw_payload={"fallback_reason": reason},
    )

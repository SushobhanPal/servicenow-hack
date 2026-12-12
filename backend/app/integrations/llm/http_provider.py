import json
import httpx
from pydantic import ValidationError

from app.core.config import get_settings
from app.integrations.llm.base import (
    BaseLLMProvider,
    IntakeProviderResult,
    LLMProviderResult,
    LLMProviderUnavailableError,
)
from app.schemas.triage import (
    IntakeTurnInput,
    IntakeTurnOutput,
    LLMAnalyzeInput,
    LLMStructuredResponse,
)


class HTTPExternalLLMProvider(BaseLLMProvider):
    """
    Adapter for OpenAI-compatible chat completions endpoints (Groq, OpenAI, or custom HTTP).
    Configured via explicit constructor args or environment settings.
    """

    def __init__(
        self,
        *,
        provider_name: str = "http_external",
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        settings = get_settings()
        self.provider_name = provider_name
        self.is_mock = False
        self.base_url = (base_url if base_url is not None else settings.LLM_API_BASE_URL).strip()
        self.api_key = (api_key if api_key is not None else settings.LLM_API_KEY).strip()
        self.model = (model if model is not None else settings.LLM_MODEL).strip()
        self.timeout_seconds = (
            timeout_seconds if timeout_seconds is not None else settings.LLM_TIMEOUT_SECONDS
        )

    def _post_chat_json(self, messages: list[dict[str, str]], *, temperature: float = 0.2) -> tuple[dict, dict]:
        if not self.base_url or not self.api_key or not self.model:
            raise LLMProviderUnavailableError(
                f"LLM provider '{self.provider_name}' is not fully configured."
            )

        endpoint = self.base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                response = client.post(endpoint, headers=headers, json=body)
                response.raise_for_status()
                raw_data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise LLMProviderUnavailableError(
                f"{self.provider_name} request failed: {exc}"
            ) from exc

        try:
            content = raw_data["choices"][0]["message"]["content"]
            parsed = json.loads(content) if isinstance(content, str) else content
        except (KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMProviderUnavailableError(
                f"{self.provider_name} returned invalid JSON content: {exc}"
            ) from exc

        return parsed, raw_data

    def conduct_intake_turn(self, payload: IntakeTurnInput) -> IntakeProviderResult:
        system_prompt = (
            f"{self.INTAKE_INSTRUCTIONS}\n\n"
            f"State: questions_asked_count={payload.questions_asked_count}, "
            f"max_questions={payload.max_questions}, "
            f"force_summarize={str(payload.force_summarize).lower()}.\n"
            f"Available university departments (for internal context only—do not list or route in chat): "
            f"{', '.join(payload.available_department_codes)}."
        )
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for msg in payload.conversation_history[-12:]:
            role = "user" if msg.sender_type == "STUDENT" else "assistant"
            messages.append({"role": role, "content": msg.content})
        messages.append({"role": "user", "content": payload.latest_message})

        parsed, raw_data = self._post_chat_json(messages, temperature=0.35)
        try:
            output = IntakeTurnOutput.model_validate(parsed)
        except ValidationError as exc:
            raise LLMProviderUnavailableError(
                f"{self.provider_name} intake output validation failed: {exc}"
            ) from exc

        if payload.force_summarize or payload.questions_asked_count >= payload.max_questions:
            output = output.model_copy(
                update={
                    "ready_for_triage": True,
                    "asked_followup_question": False,
                    "problem_summary": output.problem_summary or payload.latest_message,
                }
            )

        return IntakeProviderResult(
            provider_name=self.provider_name,
            is_mock=False,
            is_fallback=False,
            output=output,
            raw_payload={"model": self.model, "usage": raw_data.get("usage")},
        )

    def analyze_concern(self, payload: LLMAnalyzeInput) -> LLMProviderResult:
        valid_depts = ", ".join(payload.available_department_codes)
        system_prompt = (
            f"{self.SYSTEM_INSTRUCTIONS}\n\n"
            f"Valid department codes (ONLY use codes from this list): {valid_depts}.\n"
            "Return strictly valid JSON with keys:\n"
            "- student_reply (string, empathetic reassurance for the student)\n"
            "- concern_category (one of the valid department codes or OTHER)\n"
            "- urgency ('LOW' | 'MEDIUM' | 'HIGH')\n"
            "- is_emergency (boolean)\n"
            "- emergency_reason (string or null)\n"
            "- suggested_department_code (primary department code from valid list)\n"
            "- involved_department_codes (non-empty list of ALL involved department codes in priority/workflow order)\n"
            "- workflow_steps (list of {step_order: int starting at 1, department_code: str, title: str, instructions: str})\n"
            "- recommendation_reason (string)\n"
            "- case_summary (string, concise structured summary for staff)\n"
            "- requires_human_review (boolean)\n"
            "- recommended_next_steps (list of strings)"
        )
        messages: list[dict[str, str]] = [{"role": "system", "content": system_prompt}]
        for msg in payload.conversation_history[-12:]:
            role = "user" if msg.sender_type == "STUDENT" else "assistant"
            messages.append({"role": role, "content": msg.content})

        summary_block = (
            f"Silent Problem Summary:\n{payload.problem_summary}\n\nLatest Student Input:\n{payload.latest_message}"
            if payload.problem_summary
            else payload.latest_message
        )
        messages.append({"role": "user", "content": summary_block})

        parsed, raw_data = self._post_chat_json(messages, temperature=0.15)
        try:
            structured = LLMStructuredResponse.model_validate(parsed)
        except ValidationError as exc:
            raise LLMProviderUnavailableError(
                f"{self.provider_name} agent output validation failed: {exc}"
            ) from exc

        return LLMProviderResult(
            provider_name=self.provider_name,
            is_mock=False,
            is_fallback=False,
            structured=structured,
            raw_payload={"model": self.model, "usage": raw_data.get("usage")},
        )

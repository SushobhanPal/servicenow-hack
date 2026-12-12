from app.integrations.llm.base import (
    BaseLLMProvider,
    IntakeProviderResult,
    LLMProviderResult,
)
from app.models.enums import ConcernCategory, UrgencyLevel
from app.schemas.triage import (
    IntakeTurnInput,
    IntakeTurnOutput,
    LLMAnalyzeInput,
    LLMStructuredResponse,
    WorkflowStepPlan,
)


class MockLLMProvider(BaseLLMProvider):
    """
    Deterministic mock LLM provider for local development and automated tests.
    Simulates both empathetic intake questioning (up to 5 questions) and
    multi-department workflow triage.
    """

    provider_name = "mock"
    is_mock = True

    _CATEGORY_KEYWORDS: dict[ConcernCategory, tuple[str, ...]] = {
        ConcernCategory.MENTAL_HEALTH: (
            "anxious",
            "anxiety",
            "stress",
            "depress",
            "panic",
            "counsel",
            "mental",
            "overwhelm",
            "burnout",
            "sleep",
            "lonely",
            "crisis",
            "self-harm",
            "hopeless",
        ),
        ConcernCategory.ACADEMIC_WELFARE: (
            "exam",
            "grade",
            "assignment",
            "course",
            "tutor",
            "study",
            "academic",
            "extension",
            "thesis",
            "professor",
            "probation",
            "failing",
            "deadline",
            "attendance",
        ),
        ConcernCategory.FINANCIAL_AID: (
            "tuition",
            "fee",
            "scholarship",
            "bursary",
            "loan",
            "money",
            "financial",
            "afford",
            "grant",
            "stipend",
            "debt",
        ),
        ConcernCategory.GRIEVANCE_REDRESSAL: (
            "complaint",
            "grievance",
            "unfair",
            "dispute",
            "appeal",
            "misconduct",
            "disciplinary",
            "re-evaluation",
        ),
        ConcernCategory.HEALTH_MEDICAL: (
            "sick",
            "fever",
            "hospital",
            "doctor",
            "clinic",
            "medical",
            "injury",
            "ambulance",
            "illness",
            "bleeding",
            "faint",
        ),
        ConcernCategory.HOSTEL_ACCOMMODATION: (
            "hostel",
            "housing",
            "roommate",
            "dorm",
            "accommodation",
            "mess",
            "water",
            "electricity",
            "evict",
            "rent",
        ),
        ConcernCategory.CAREER_PLACEMENT: (
            "placement",
            "internship",
            "job",
            "resume",
            "cv",
            "career",
            "interview",
            "recruiter",
        ),
        ConcernCategory.WOMEN_GENDER_WELFARE: (
            "women",
            "gender",
            "maternity",
            "sexual harassment",
            "eve teasing",
            "stalking",
            "posh",
        ),
        ConcernCategory.SPORTS_CULTURE: (
            "sports",
            "gym",
            "tournament",
            "club",
            "cultural",
            "fest",
            "event",
            "team",
        ),
        ConcernCategory.INCLUSIVITY_SAFETY: (
            "disability",
            "accessibility",
            "accommodation",
            "wheelchair",
            "adhd",
            "dyslexia",
            "ragging",
            "bully",
            "safety",
            "discrimination",
            "harass",
            "emergency",
        ),
    }

    _EMERGENCY_KEYWORDS: tuple[str, ...] = (
        "self-harm",
        "suicide",
        "kill myself",
        "crisis",
        "unsafe",
        "danger",
        "assault",
        "ambulance",
        "bleeding",
        "fainted",
        "evicted tonight",
        "panic attack",
        "urgent",
        "emergency",
        "immediate",
        "severe",
        "harassment",
        "ragging",
    )

    _MEDIUM_URGENCY_KEYWORDS: tuple[str, ...] = (
        "deadline",
        "tomorrow",
        "this week",
        "failing",
        "behind",
        "cannot pay",
        "struggling",
        "worried",
        "extension",
        "hostel",
    )

    _DEPARTMENT_STEP_TEMPLATES: dict[str, tuple[str, str]] = {
        "HEALTH_MEDICAL": (
            "Medical Assessment & Documentation",
            "Assess student's medical condition and issue medical certificate or urgent care if needed.",
        ),
        "MENTAL_HEALTH": (
            "Counselling & Wellbeing Support",
            "Provide confidential emotional wellbeing intake and crisis/stress support.",
        ),
        "WOMEN_GENDER_WELFARE": (
            "Women & Gender Welfare Protection",
            "Provide confidential support, safety measures, and committee escalation if required.",
        ),
        "INCLUSIVITY_SAFETY": (
            "Safety & Inclusion Review",
            "Ensure campus safety, accessibility accommodations, or anti-discrimination intervention.",
        ),
        "HOSTEL_ACCOMMODATION": (
            "Hostel & Accommodation Action",
            "Resolve residential, room allocation, or hostel safety/maintenance issues.",
        ),
        "ACADEMIC_WELFARE": (
            "Academic Relief & Scheduling",
            "Review exam/assignment extensions, attendance waivers, or academic advising.",
        ),
        "FINANCIAL_AID": (
            "Financial Aid & Fee Assessment",
            "Evaluate emergency bursary, scholarship, or tuition installment options.",
        ),
        "GRIEVANCE_REDRESSAL": (
            "Formal Grievance Review",
            "Investigate formal complaint or appeal and coordinate resolution.",
        ),
        "CAREER_PLACEMENT": (
            "Career & Placement Guidance",
            "Assist with internship, placement eligibility, or career counselling.",
        ),
        "SPORTS_CULTURE": (
            "Sports & Student Engagement Support",
            "Coordinate sports, club, or cultural participation and leave permissions.",
        ),
    }

    def _detect_categories(self, text_lower: str) -> list[ConcernCategory]:
        scored: list[tuple[int, ConcernCategory]] = []
        for category, keywords in self._CATEGORY_KEYWORDS.items():
            hits = sum(1 for kw in keywords if kw in text_lower)
            if hits > 0:
                scored.append((hits, category))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [cat for _, cat in scored]

    def _build_silent_summary(self, payload: IntakeTurnInput) -> str:
        student_parts = [
            m.content.strip()
            for m in payload.conversation_history
            if m.sender_type == "STUDENT" and m.content.strip()
        ]
        if payload.latest_message.strip():
            student_parts.append(payload.latest_message.strip())
        combined = " | ".join(student_parts)
        return combined[:900] if len(combined) > 900 else combined

    def conduct_intake_turn(self, payload: IntakeTurnInput) -> IntakeProviderResult:
        summary = self._build_silent_summary(payload)
        text_lower = summary.lower()
        is_emergency = any(kw in text_lower for kw in self._EMERGENCY_KEYWORDS)

        if payload.force_summarize or is_emergency or payload.questions_asked_count >= payload.max_questions:
            reply = (
                "I'm really glad you reached out right away. Your safety and wellbeing come first, "
                "and I'm getting this prioritized for immediate support."
                if is_emergency
                else "Thank you for sharing all of that with me. I understand what you're going through, "
                "and we can move forward with getting the right university teams to help you."
            )
            return IntakeProviderResult(
                provider_name=self.provider_name,
                is_mock=True,
                is_fallback=False,
                output=IntakeTurnOutput(
                    student_reply=reply,
                    asked_followup_question=False,
                    ready_for_triage=True,
                    problem_summary=summary,
                ),
            )

        # If detailed enough (>= 160 chars or >= 2 student turns with clear topic), finish early
        student_msgs = [
            m for m in payload.conversation_history if m.sender_type == "STUDENT"
        ]
        if len(payload.latest_message.strip()) >= 180 or (
            len(student_msgs) >= 1 and len(summary) >= 120
        ):
            return IntakeProviderResult(
                provider_name=self.provider_name,
                is_mock=True,
                is_fallback=False,
                output=IntakeTurnOutput(
                    student_reply=(
                        "Thank you for explaining that clearly—it sounds like a lot to handle at once. "
                        "I have enough context to connect you with the right support teams now."
                    ),
                    asked_followup_question=False,
                    ready_for_triage=True,
                    problem_summary=summary,
                ),
            )

        questions = [
            "I hear you, and I'm sorry you're dealing with this. Could you share a bit more about what happened and how long this has been affecting you?",
            "Thank you for telling me more. Is there an upcoming deadline, exam, or urgent date we should keep in mind?",
            "I understand. Has this also been affecting your academics, hostel/living situation, or finances?",
            "That makes complete sense. Have you already spoken with any faculty member, warden, or advisor about this?",
            "One last check so we can support you properly—is there anything else you'd like the team to know?",
        ]
        idx = min(payload.questions_asked_count, len(questions) - 1)
        return IntakeProviderResult(
            provider_name=self.provider_name,
            is_mock=True,
            is_fallback=False,
            output=IntakeTurnOutput(
                student_reply=questions[idx],
                asked_followup_question=True,
                ready_for_triage=False,
                problem_summary=summary,
            ),
        )

    def analyze_concern(self, payload: LLMAnalyzeInput) -> LLMProviderResult:
        history_text = " ".join(
            m.content for m in payload.conversation_history if m.sender_type == "STUDENT"
        )
        full_text = f"{history_text} {payload.problem_summary or ''} {payload.latest_message}".strip()
        text_lower = full_text.lower()

        detected = self._detect_categories(text_lower)
        primary_category = detected[0] if detected else ConcernCategory.OTHER

        is_emergency = any(kw in text_lower for kw in self._EMERGENCY_KEYWORDS)
        if is_emergency:
            urgency = UrgencyLevel.HIGH
            emergency_reason = "Detected high-distress, safety, medical, or urgent crisis indicators."
        elif any(kw in text_lower for kw in self._MEDIUM_URGENCY_KEYWORDS):
            urgency = UrgencyLevel.MEDIUM
            emergency_reason = None
        else:
            urgency = UrgencyLevel.LOW
            emergency_reason = None

        available = set(payload.available_department_codes or [])
        involved_codes: list[str] = []
        for cat in detected:
            code = cat.value
            if (not available or code in available) and code not in involved_codes:
                involved_codes.append(code)

        if not involved_codes:
            fallback_code = "INCLUSIVITY_SAFETY" if (not available or "INCLUSIVITY_SAFETY" in available) else next(iter(available), "INCLUSIVITY_SAFETY")
            involved_codes = [fallback_code]

        # Build sequential workflow steps in logical priority order
        priority_order = [
            "HEALTH_MEDICAL",
            "MENTAL_HEALTH",
            "WOMEN_GENDER_WELFARE",
            "INCLUSIVITY_SAFETY",
            "HOSTEL_ACCOMMODATION",
            "ACADEMIC_WELFARE",
            "FINANCIAL_AID",
            "GRIEVANCE_REDRESSAL",
            "CAREER_PLACEMENT",
            "SPORTS_CULTURE",
        ]
        ordered_codes = [c for c in priority_order if c in involved_codes]
        for c in involved_codes:
            if c not in ordered_codes:
                ordered_codes.append(c)

        workflow_steps: list[WorkflowStepPlan] = []
        for idx, code in enumerate(ordered_codes, start=1):
            title, instructions = self._DEPARTMENT_STEP_TEMPLATES.get(
                code,
                ("Department Review", "Review the student's request and provide appropriate support."),
            )
            workflow_steps.append(
                WorkflowStepPlan(
                    step_order=idx,
                    department_code=code,
                    title=title,
                    instructions=instructions,
                )
            )

        primary_dept_code = ordered_codes[0]
        summary_source = (payload.problem_summary or payload.latest_message).strip()
        summary = summary_source[:400] + ("..." if len(summary_source) > 400 else "")

        structured = LLMStructuredResponse(
            student_reply=(
                "We've prepared a prioritized support plan for you across the relevant university teams."
                if is_emergency
                else "We've matched your concern with the right university support departments."
            ),
            concern_category=primary_category,
            urgency=urgency,
            is_emergency=is_emergency,
            emergency_reason=emergency_reason,
            suggested_department_code=primary_dept_code,
            involved_department_codes=ordered_codes,
            workflow_steps=workflow_steps,
            recommendation_reason=(
                f"Matched based on student concern ({primary_category.value}) involving "
                f"{', '.join(ordered_codes)}."
            ),
            case_summary=f"[{primary_category.value} | {urgency.value}] {summary}",
            requires_human_review=(urgency == UrgencyLevel.HIGH or is_emergency),
            recommended_next_steps=[
                f"Step {s.step_order} ({s.department_code}): {s.title}"
                for s in workflow_steps
            ],
        )

        return LLMProviderResult(
            provider_name=self.provider_name,
            is_mock=True,
            is_fallback=False,
            structured=structured,
            raw_payload={"detector": "mock_workflow_agent"},
        )

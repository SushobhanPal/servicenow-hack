import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import NotFoundError, PermissionDeniedError, ValidationAppError
from app.integrations.llm import (
    BaseLLMProvider,
    LLMProviderUnavailableError,
    build_safe_fallback_result,
)
from app.models.chat import ChatMessage, ChatSession
from app.models.department import Department, RoutingRule
from app.models.enums import ConcernCategory, MessageSenderType, UrgencyLevel
from app.models.triage import TriageAssessment
from app.schemas.triage import (
    LLMAnalyzeInput,
    LLMContextMessage,
    RecommendationItem,
    TriageAnalyzeRequest,
    TriageAssessmentRead,
    WorkflowStepPlan,
)
from app.services.recommendation_service import build_recommendations

_URGENCY_RANK: dict[UrgencyLevel, int] = {
    UrgencyLevel.LOW: 1,
    UrgencyLevel.MEDIUM: 2,
    UrgencyLevel.HIGH: 3,
}


def _max_urgency(a: UrgencyLevel, b: UrgencyLevel) -> UrgencyLevel:
    return a if _URGENCY_RANK[a] >= _URGENCY_RANK[b] else b


def _select_matching_rule(
    db: Session,
    *,
    category: ConcernCategory,
    urgency: UrgencyLevel,
    concern_text: str,
) -> RoutingRule | None:
    rules = db.scalars(
        select(RoutingRule)
        .options(joinedload(RoutingRule.target_department))
        .where(
            RoutingRule.is_active.is_(True),
            RoutingRule.concern_category == category,
        )
        .order_by(RoutingRule.priority.asc(), RoutingRule.created_at.asc())
    ).all()

    text_lower = concern_text.lower()
    for rule in rules:
        if not rule.target_department or not rule.target_department.is_active:
            continue
        if _URGENCY_RANK[urgency] < _URGENCY_RANK[rule.min_urgency]:
            continue
        if rule.keywords:
            if not any(str(kw).lower() in text_lower for kw in rule.keywords):
                continue
        return rule
    return None


def _resolve_target_department(
    db: Session,
    *,
    rule: RoutingRule | None,
    llm_dept_code: str,
    concern_category: ConcernCategory,
) -> Department:
    if rule and rule.target_department and rule.target_department.is_active:
        return rule.target_department

    dept = db.scalar(
        select(Department)
        .options(joinedload(Department.services))
        .where(
            Department.code == llm_dept_code.upper(),
            Department.is_active.is_(True),
        )
    )
    if dept:
        return dept

    fallback_code = (
        concern_category.value
        if concern_category != ConcernCategory.OTHER
        else "INCLUSIVITY_SAFETY"
    )
    dept = db.scalar(
        select(Department)
        .options(joinedload(Department.services))
        .where(
            Department.code == fallback_code,
            Department.is_active.is_(True),
        )
    )
    if dept:
        return dept

    any_active = db.scalar(
        select(Department)
        .options(joinedload(Department.services))
        .where(Department.is_active.is_(True))
        .order_by(Department.created_at.asc())
    )
    if not any_active:
        raise ValidationAppError("No active support departments are configured.")
    return any_active


def _detect_secondary_departments(
    *,
    concern_text: str,
    primary_code: str,
    rule: RoutingRule | None,
) -> list[str]:
    """Identify potential secondary departments for coordinated multi-department support."""
    secondary: list[str] = []
    if rule and rule.secondary_department_codes:
        secondary.extend(str(c).upper() for c in rule.secondary_department_codes)

    text_lower = concern_text.lower()
    overlap_hints: dict[str, tuple[str, ...]] = {
        "ACADEMIC_WELFARE": ("exam", "assignment", "grade", "course", "extension", "deadline", "attendance"),
        "MENTAL_HEALTH": ("anxious", "anxiety", "stress", "depress", "counselling", "panic", "overwhelm"),
        "FINANCIAL_AID": ("tuition", "fee", "financial", "scholarship", "afford", "grant", "bursary"),
        "HEALTH_MEDICAL": ("sick", "fever", "hospital", "doctor", "medical", "injury", "clinic"),
        "HOSTEL_ACCOMMODATION": ("hostel", "housing", "roommate", "dorm", "accommodation", "rent"),
        "GRIEVANCE_REDRESSAL": ("grievance", "complaint", "unfair", "appeal", "dispute"),
        "CAREER_PLACEMENT": ("placement", "internship", "job", "resume", "career"),
        "WOMEN_GENDER_WELFARE": ("women", "gender", "posh", "stalking"),
        "SPORTS_CULTURE": ("sports", "tournament", "club", "cultural", "fest"),
        "INCLUSIVITY_SAFETY": ("disability", "accessibility", "ragging", "safety", "harass", "discrimination"),
    }
    for code, keywords in overlap_hints.items():
        if code != primary_code and any(kw in text_lower for kw in keywords):
            if code not in secondary:
                secondary.append(code)
    return secondary


def analyze_session_concern(
    db: Session,
    *,
    student_id: uuid.UUID,
    payload: TriageAnalyzeRequest,
    llm_provider: BaseLLMProvider,
) -> TriageAssessmentRead:
    session = db.scalar(
        select(ChatSession)
        .execution_options(populate_existing=True)
        .options(joinedload(ChatSession.messages))
        .where(ChatSession.id == payload.session_id)
    )
    if not session:
        raise NotFoundError("Chat session not found.")
    if session.student_id != student_id:
        raise PermissionDeniedError("You can only analyze your own chat sessions.")

    student_messages = [m for m in session.messages if m.sender_type == MessageSenderType.STUDENT]

    if payload.concern_text is not None:
        concern_text = payload.concern_text.strip()
        if not student_messages or student_messages[-1].content != concern_text:
            updated_msg = ChatMessage(
                session_id=session.id,
                sender_type=MessageSenderType.STUDENT,
                content=concern_text,
                metadata_json={"source": "triage_update"},
            )
            db.add(updated_msg)
            db.flush()
    else:
        if not student_messages:
            raise ValidationAppError(
                "Please describe your concern in a message or provide concern_text before running triage."
            )
        concern_text = student_messages[-1].content

    history = [
        LLMContextMessage(sender_type=m.sender_type.value, content=m.content)
        for m in session.messages[-10:]
    ]
    active_dept_codes = list(
        db.scalars(select(Department.code).where(Department.is_active.is_(True))).all()
    )

    llm_input = LLMAnalyzeInput(
        latest_message=concern_text,
        conversation_history=history,
        available_department_codes=active_dept_codes,
        problem_summary=session.problem_summary,
    )

    try:
        llm_result = llm_provider.analyze_concern(llm_input)
    except LLMProviderUnavailableError as exc:
        llm_result = build_safe_fallback_result(
            provider_name=llm_provider.provider_name,
            reason=str(exc),
        )

    structured = llm_result.structured

    # Validate and apply university routing and escalation rules from PostgreSQL
    matched_rule = _select_matching_rule(
        db,
        category=structured.concern_category,
        urgency=structured.urgency,
        concern_text=concern_text,
    )

    final_urgency = structured.urgency
    if matched_rule and matched_rule.escalate_to_urgency:
        final_urgency = _max_urgency(final_urgency, matched_rule.escalate_to_urgency)

    is_emergency = bool(structured.is_emergency)
    emergency_reason = structured.emergency_reason
    if is_emergency:
        final_urgency = UrgencyLevel.HIGH
        if not emergency_reason:
            emergency_reason = "Flagged as emergency by triage agent."

    # High-urgency or emergency concerns must always be flagged for human review
    requires_human_review = (
        structured.requires_human_review
        or is_emergency
        or final_urgency == UrgencyLevel.HIGH
        or (matched_rule.force_human_review if matched_rule else False)
    )

    primary_department = _resolve_target_department(
        db,
        rule=matched_rule,
        llm_dept_code=structured.suggested_department_code,
        concern_category=structured.concern_category,
    )
    # Reload with services for recommendation building
    primary_department = db.scalar(
        select(Department)
        .options(joinedload(Department.services))
        .where(Department.id == primary_department.id)
    ) or primary_department

    active_dept_set = set(active_dept_codes)
    # Normalize workflow steps to valid active departments
    normalized_steps: list[WorkflowStepPlan] = []
    for step in sorted(structured.workflow_steps, key=lambda s: s.step_order):
        dept_code = step.department_code.strip().upper()
        if dept_code in active_dept_set:
            normalized_steps.append(
                WorkflowStepPlan(
                    step_order=len(normalized_steps) + 1,
                    department_code=dept_code,
                    title=step.title,
                    instructions=step.instructions,
                )
            )

    involved_codes: list[str] = []
    for code in [
        *(s.department_code for s in normalized_steps),
        *structured.involved_department_codes,
        primary_department.code,
    ]:
        c = code.strip().upper()
        if c in active_dept_set and c not in involved_codes:
            involved_codes.append(c)

    if not normalized_steps:
        for idx, code in enumerate(involved_codes, start=1):
            normalized_steps.append(
                WorkflowStepPlan(
                    step_order=idx,
                    department_code=code,
                    title=f"Review & Action ({code.replace('_', ' ').title()})",
                    instructions=structured.case_summary,
                )
            )

    # If no explicit matched_rule overrode the department, align primary_department with Step 1
    if not matched_rule:
        step1_dept = db.scalar(
            select(Department)
            .options(joinedload(Department.services))
            .where(Department.code == normalized_steps[0].department_code, Department.is_active.is_(True))
        )
        if step1_dept:
            primary_department = step1_dept
    elif normalized_steps[0].department_code != primary_department.code:
        normalized_steps.insert(
            0,
            WorkflowStepPlan(
                step_order=1,
                department_code=primary_department.code,
                title=f"Review & Action ({primary_department.name})",
                instructions=structured.case_summary,
            ),
        )
        for idx, s in enumerate(normalized_steps, start=1):
            s.step_order = idx

    secondary_codes = [c for c in involved_codes if c != primary_department.code]
    for sec in _detect_secondary_departments(
        concern_text=concern_text,
        primary_code=primary_department.code,
        rule=matched_rule,
    ):
        if sec in active_dept_set and sec not in secondary_codes and sec != primary_department.code:
            secondary_codes.append(sec)

    recommendations = build_recommendations(
        db,
        primary_department=primary_department,
        secondary_department_codes=secondary_codes,
        recommendation_reason=structured.recommendation_reason,
        next_steps=structured.recommended_next_steps,
    )

    assessment = TriageAssessment(
        session_id=session.id,
        student_id=student_id,
        concern_text=concern_text,
        llm_provider=llm_result.provider_name,
        is_fallback=llm_result.is_fallback,
        student_reply=structured.student_reply,
        concern_category=structured.concern_category,
        urgency=final_urgency,
        is_emergency=is_emergency,
        emergency_reason=emergency_reason,
        suggested_department_id=primary_department.id,
        suggested_department_code=primary_department.code,
        involved_department_codes=involved_codes,
        workflow_plan_snapshot=[s.model_dump(mode="json") for s in normalized_steps],
        recommendation_reason=structured.recommendation_reason,
        case_summary=structured.case_summary,
        requires_human_review=requires_human_review,
        recommended_next_steps=list(structured.recommended_next_steps),
        recommendations_snapshot=[rec.model_dump(mode="json") for rec in recommendations],
        raw_llm_payload=llm_result.raw_payload,
    )
    db.add(assessment)
    session.latest_concern_summary = structured.case_summary

    db.commit()
    db.refresh(assessment)

    return _to_assessment_read(assessment, recommendations)


def _to_assessment_read(
    assessment: TriageAssessment,
    recommendations: list[RecommendationItem] | None = None,
) -> TriageAssessmentRead:
    recs = (
        recommendations
        if recommendations is not None
        else [RecommendationItem.model_validate(item) for item in assessment.recommendations_snapshot]
    )
    return TriageAssessmentRead(
        id=assessment.id,
        session_id=assessment.session_id,
        student_id=assessment.student_id,
        concern_text=assessment.concern_text,
        llm_provider=assessment.llm_provider,
        is_fallback=assessment.is_fallback,
        student_reply=assessment.student_reply,
        concern_category=assessment.concern_category,
        urgency=assessment.urgency,
        is_emergency=assessment.is_emergency,
        emergency_reason=assessment.emergency_reason,
        suggested_department_id=assessment.suggested_department_id,
        suggested_department_code=assessment.suggested_department_code,
        involved_department_codes=list(assessment.involved_department_codes or []),
        workflow_steps=[
            WorkflowStepPlan.model_validate(item)
            for item in (assessment.workflow_plan_snapshot or [])
        ],
        recommendation_reason=assessment.recommendation_reason,
        case_summary=assessment.case_summary,
        requires_human_review=assessment.requires_human_review,
        recommended_next_steps=list(assessment.recommended_next_steps),
        recommendations=recs,
        created_at=assessment.created_at,
    )


def get_student_assessment(
    db: Session,
    *,
    student_id: uuid.UUID,
    assessment_id: uuid.UUID,
) -> TriageAssessmentRead:
    assessment = db.scalar(
        select(TriageAssessment).where(TriageAssessment.id == assessment_id)
    )
    if not assessment:
        raise NotFoundError("Triage assessment not found.")
    if assessment.student_id != student_id:
        raise PermissionDeniedError("You can only view your own triage assessments.")
    return _to_assessment_read(assessment)


def get_student_assessment_recommendations(
    db: Session,
    *,
    student_id: uuid.UUID,
    assessment_id: uuid.UUID,
) -> list[RecommendationItem]:
    assessment_read = get_student_assessment(
        db,
        student_id=student_id,
        assessment_id=assessment_id,
    )
    return assessment_read.recommendations

from datetime import datetime, timedelta, timezone
import secrets
import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationAppError,
)
from app.integrations.llm import BaseLLMProvider
from app.models.case_activity import CaseActivity
from app.models.chat import ChatSession
from app.models.department import Department, DepartmentMembership
from app.models.enums import (
    ActivityUpdateType,
    ActivityVisibility,
    CaseStatus,
    IntakePhase,
    NotificationType,
    UrgencyLevel,
    UserRole,
    WorkflowStepStatus,
)
from app.models.support_case import (
    CaseAssignment,
    CaseDepartmentLink,
    CaseParticipant,
    CaseWorkflowStep,
    SupportCase,
)
from app.models.triage import TriageAssessment
from app.models.user import User
from app.schemas.chat import ChatMessageRead
from app.schemas.support_case import (
    CaseActivityRead,
    CaseAddParticipantRequest,
    CaseAssignmentRead,
    CaseDepartmentLinkRead,
    CaseParticipantRead,
    CaseStatusUpdateRequest,
    CaseStudentChatSessionRead,
    CaseUpdateNoteRequest,
    CaseWorkflowStepRead,
    SupportCaseCreateRequest,
    SupportCaseStaffDetail,
    SupportCaseStaffRead,
    SupportCaseStudentDetail,
    SupportCaseStudentRead,
    WorkflowCompleteStepRequest,
)
from app.schemas.triage import TriageAnalyzeRequest, WorkflowStepPlan
from app.services.audit_service import record_audit_event
from app.services.notification_service import (
    create_notification,
    notify_department_staff,
)
from app.services.triage_service import analyze_session_concern

_ALLOWED_STATUS_TRANSITIONS: dict[CaseStatus, set[CaseStatus]] = {
    CaseStatus.NEW: {
        CaseStatus.TRIAGED,
        CaseStatus.AWAITING_REVIEW,
        CaseStatus.ASSIGNED,
        CaseStatus.CLOSED,
    },
    CaseStatus.TRIAGED: {
        CaseStatus.AWAITING_REVIEW,
        CaseStatus.ASSIGNED,
        CaseStatus.IN_PROGRESS,
        CaseStatus.CLOSED,
    },
    CaseStatus.AWAITING_REVIEW: {
        CaseStatus.TRIAGED,
        CaseStatus.ASSIGNED,
        CaseStatus.IN_PROGRESS,
        CaseStatus.CLOSED,
    },
    CaseStatus.ASSIGNED: {
        CaseStatus.AWAITING_REVIEW,
        CaseStatus.IN_PROGRESS,
        CaseStatus.WAITING_FOR_STUDENT,
        CaseStatus.RESOLVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.IN_PROGRESS: {
        CaseStatus.ASSIGNED,
        CaseStatus.WAITING_FOR_STUDENT,
        CaseStatus.RESOLVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.WAITING_FOR_STUDENT: {
        CaseStatus.ASSIGNED,
        CaseStatus.IN_PROGRESS,
        CaseStatus.RESOLVED,
        CaseStatus.CLOSED,
    },
    CaseStatus.RESOLVED: {
        CaseStatus.IN_PROGRESS,
        CaseStatus.CLOSED,
    },
    CaseStatus.CLOSED: {
        CaseStatus.IN_PROGRESS,
    },
}


def generate_unique_case_reference(db: Session) -> str:
    """Generate a unique, non-guessable public Support Case Reference (e.g. CASE-PS1-8F29A1)."""
    prefix = get_settings().CASE_REFERENCE_PREFIX.strip().upper()
    for _ in range(10):
        token = secrets.token_hex(3).upper()
        ref = f"{prefix}-{token}"
        exists = db.scalar(select(SupportCase.id).where(SupportCase.case_reference == ref))
        if not exists:
            return ref
    return f"{prefix}-{secrets.token_hex(4).upper()}"


def _calculate_due_at(urgency: UrgencyLevel) -> datetime:
    now = datetime.now(timezone.utc)
    default_hours = get_settings().SLA_OVERDUE_HOURS
    hours_map = {
        UrgencyLevel.HIGH: 4,
        UrgencyLevel.MEDIUM: default_hours,
        UrgencyLevel.LOW: max(default_hours * 2, 48),
    }
    return now + timedelta(hours=hours_map[urgency])


def _load_case_full(db: Session, case_reference: str) -> SupportCase:
    case = db.scalar(
        select(SupportCase)
        .execution_options(populate_existing=True)
        .options(
            joinedload(SupportCase.student),
            joinedload(SupportCase.assigned_staff),
            joinedload(SupportCase.primary_department),
            joinedload(SupportCase.recommended_department),
            joinedload(SupportCase.department_links).joinedload(CaseDepartmentLink.department),
            joinedload(SupportCase.participants).joinedload(CaseParticipant.user),
            joinedload(SupportCase.participants).joinedload(CaseParticipant.department),
            joinedload(SupportCase.assignments).joinedload(CaseAssignment.assigned_to),
            joinedload(SupportCase.assignments).joinedload(CaseAssignment.department),
            joinedload(SupportCase.activities).joinedload(CaseActivity.department),
            joinedload(SupportCase.activities).joinedload(CaseActivity.staff_user),
            joinedload(SupportCase.workflow_steps).joinedload(CaseWorkflowStep.department),
            joinedload(SupportCase.workflow_steps).joinedload(CaseWorkflowStep.completed_by_user),
        )
        .where(SupportCase.case_reference == case_reference.strip().upper())
    )
    if not case:
        raise NotFoundError("Support case not found.")
    return case


def _get_user_department_ids(db: Session, user_id: uuid.UUID) -> set[uuid.UUID]:
    return set(
        db.scalars(
            select(DepartmentMembership.department_id).where(
                DepartmentMembership.user_id == user_id,
                DepartmentMembership.is_active.is_(True),
            )
        ).all()
    )


def _authorize_staff_or_admin(
    db: Session,
    user: User,
    case: SupportCase,
) -> set[uuid.UUID]:
    """
    Verify that a department staff member or admin is authorized to access the case.
    Knowing a case_reference alone NEVER grants access.
    Returns the user's active department IDs.
    """
    user_dept_ids = _get_user_department_ids(db, user.id)

    if user.role == UserRole.ADMIN:
        return user_dept_ids

    if user.role != UserRole.DEPARTMENT_STAFF:
        raise PermissionDeniedError("Insufficient role to access department cases.")

    linked_dept_ids = {link.department_id for link in case.department_links}
    participant_user_ids = {p.user_id for p in case.participants if p.is_active}

    if (
        (user_dept_ids & linked_dept_ids)
        or (user.id in participant_user_ids)
        or (case.assigned_staff_id == user.id)
    ):
        return user_dept_ids

    raise PermissionDeniedError(
        "Your department is not an authorized participant on this support case."
    )


def _filter_activities_for_user(
    activities: list[CaseActivity],
    *,
    user: User,
    user_dept_ids: set[uuid.UUID],
) -> list[CaseActivityRead]:
    visible: list[CaseActivityRead] = []
    for act in activities:
        if user.role == UserRole.STUDENT:
            if act.visibility != ActivityVisibility.STUDENT_VISIBLE:
                continue
        elif user.role == UserRole.DEPARTMENT_STAFF:
            if act.visibility == ActivityVisibility.INTERNAL_DEPARTMENT:
                if act.department_id not in user_dept_ids:
                    continue
        visible.append(
            CaseActivityRead(
                id=act.id,
                case_id=act.case_id,
                department_id=act.department_id,
                department_code=act.department.code if act.department else None,
                staff_user_id=act.staff_user_id,
                staff_name=act.staff_user.full_name if act.staff_user else None,
                update_type=act.update_type,
                content=act.content,
                visibility=act.visibility,
                previous_status=act.previous_status,
                new_status=act.new_status,
                created_at=act.created_at,
            )
        )
    return visible


def _serialize_workflow_steps(case: SupportCase) -> list[CaseWorkflowStepRead]:
    steps = sorted(case.workflow_steps, key=lambda s: s.step_order)
    return [
        CaseWorkflowStepRead(
            id=step.id,
            case_id=step.case_id,
            step_order=step.step_order,
            department_id=step.department_id,
            department_code=step.department.code,
            department_name=step.department.name,
            title=step.title,
            instructions=step.instructions,
            status=step.status,
            handoff_notes=step.handoff_notes,
            activated_at=step.activated_at,
            completed_at=step.completed_at,
            completed_by_user_id=step.completed_by_user_id,
            completed_by_name=(
                step.completed_by_user.full_name if step.completed_by_user else None
            ),
        )
        for step in steps
    ]


def _get_active_step(case: SupportCase) -> CaseWorkflowStep | None:
    for step in sorted(case.workflow_steps, key=lambda s: s.step_order):
        if step.status == WorkflowStepStatus.ACTIVE:
            return step
    return None


def _compute_my_dept_step_status(
    case: SupportCase,
    user_dept_ids: set[uuid.UUID],
) -> str | None:
    if not case.workflow_steps:
        return None
    if not user_dept_ids:
        active = _get_active_step(case)
        return "YOUR_TURN" if active else "COMPLETED"
    dept_steps = [s for s in case.workflow_steps if s.department_id in user_dept_ids]
    if not dept_steps:
        return None
    if any(s.status == WorkflowStepStatus.ACTIVE for s in dept_steps):
        return "YOUR_TURN"
    if any(s.status == WorkflowStepStatus.PENDING for s in dept_steps):
        return "PENDING_PREVIOUS"
    return "COMPLETED"


def _to_student_read(case: SupportCase) -> SupportCaseStudentRead:
    active_step = _get_active_step(case)
    return SupportCaseStudentRead(
        id=case.id,
        case_reference=case.case_reference,
        chat_session_id=case.chat_session_id,
        concern_category=case.concern_category,
        urgency=case.urgency,
        is_emergency=case.is_emergency,
        emergency_reason=case.emergency_reason,
        primary_department_id=case.primary_department_id,
        primary_department_name=case.primary_department.name,
        primary_department_code=case.primary_department.code,
        status=case.status,
        current_step_order=case.current_step_order,
        current_step_department_name=(
            active_step.department.name if active_step and active_step.department else None
        ),
        total_workflow_steps=len(case.workflow_steps),
        case_summary=case.case_summary,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def _to_student_detail(case: SupportCase, student: User) -> SupportCaseStudentDetail:
    links = [
        CaseDepartmentLinkRead(
            id=link.id,
            department_id=link.department_id,
            department_code=link.department.code,
            department_name=link.department.name,
            is_primary=link.is_primary,
            reason=link.reason,
            created_at=link.created_at,
        )
        for link in case.department_links
    ]
    updates = _filter_activities_for_user(
        list(case.activities),
        user=student,
        user_dept_ids=set(),
    )
    return SupportCaseStudentDetail(
        **_to_student_read(case).model_dump(),
        original_concern=case.original_concern,
        participating_departments=links,
        workflow_steps=_serialize_workflow_steps(case),
        updates=updates,
    )


def _is_case_overdue(case: SupportCase) -> bool:
    if case.status in (CaseStatus.RESOLVED, CaseStatus.CLOSED):
        return False
    if not case.due_at:
        return False
    due = case.due_at
    if due.tzinfo is None:
        due = due.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) > due


def _to_staff_read(
    case: SupportCase,
    *,
    user_dept_ids: set[uuid.UUID] | None = None,
) -> SupportCaseStaffRead:
    active_step = _get_active_step(case)
    return SupportCaseStaffRead(
        id=case.id,
        case_reference=case.case_reference,
        student_id=case.student_id,
        student_university_id=case.student.university_id,
        student_name=case.student.full_name,
        chat_session_id=case.chat_session_id,
        original_concern=case.original_concern,
        case_summary=case.case_summary,
        concern_category=case.concern_category,
        urgency=case.urgency,
        is_emergency=case.is_emergency,
        emergency_reason=case.emergency_reason,
        primary_department_id=case.primary_department_id,
        primary_department_code=case.primary_department.code,
        primary_department_name=case.primary_department.name,
        recommended_department_id=case.recommended_department_id,
        assigned_staff_id=case.assigned_staff_id,
        assigned_professional_name=(
            case.assigned_staff.full_name if case.assigned_staff else None
        ),
        status=case.status,
        current_step_order=case.current_step_order,
        current_step_department_code=(
            active_step.department.code if active_step and active_step.department else None
        ),
        current_step_department_name=(
            active_step.department.name if active_step and active_step.department else None
        ),
        total_workflow_steps=len(case.workflow_steps),
        my_department_step_status=(
            _compute_my_dept_step_status(case, user_dept_ids)
            if user_dept_ids is not None
            else None
        ),
        requires_human_review=case.requires_human_review,
        is_overdue=_is_case_overdue(case),
        due_at=case.due_at,
        created_at=case.created_at,
        updated_at=case.updated_at,
    )


def _load_student_chat_sessions(
    db: Session,
    *,
    student_id: uuid.UUID,
    originating_session_id: uuid.UUID | None,
) -> list[CaseStudentChatSessionRead]:
    sessions = db.scalars(
        select(ChatSession)
        .options(joinedload(ChatSession.messages))
        .where(ChatSession.student_id == student_id)
        .order_by(ChatSession.created_at.asc())
    ).unique().all()

    return [
        CaseStudentChatSessionRead(
            id=s.id,
            title=s.title,
            status=s.status,
            latest_concern_summary=s.latest_concern_summary,
            is_originating_session=(s.id == originating_session_id),
            created_at=s.created_at,
            updated_at=s.updated_at,
            messages=[ChatMessageRead.model_validate(m) for m in s.messages],
        )
        for s in sessions
    ]


def _to_staff_detail(
    case: SupportCase,
    *,
    db: Session,
    user: User,
    user_dept_ids: set[uuid.UUID],
) -> SupportCaseStaffDetail:
    links = [
        CaseDepartmentLinkRead(
            id=link.id,
            department_id=link.department_id,
            department_code=link.department.code,
            department_name=link.department.name,
            is_primary=link.is_primary,
            reason=link.reason,
            created_at=link.created_at,
        )
        for link in case.department_links
    ]
    participants = [
        CaseParticipantRead(
            id=p.id,
            user_id=p.user_id,
            user_full_name=p.user.full_name,
            user_email=p.user.email,
            department_id=p.department_id,
            department_code=p.department.code,
            role_in_case=p.role_in_case,
            can_view_full_concern=p.can_view_full_concern,
            is_active=p.is_active,
            created_at=p.created_at,
        )
        for p in case.participants
    ]
    assignments = [
        CaseAssignmentRead(
            id=a.id,
            department_id=a.department_id,
            department_code=a.department.code,
            assigned_to_user_id=a.assigned_to_user_id,
            assigned_to_name=a.assigned_to.full_name,
            assigned_by_user_id=a.assigned_by_user_id,
            task_description=a.task_description,
            status=a.status,
            assigned_at=a.assigned_at,
            completed_at=a.completed_at,
        )
        for a in case.assignments
    ]
    activities = _filter_activities_for_user(
        list(case.activities),
        user=user,
        user_dept_ids=user_dept_ids,
    )
    student_chats = _load_student_chat_sessions(
        db,
        student_id=case.student_id,
        originating_session_id=case.chat_session_id,
    )
    return SupportCaseStaffDetail(
        **_to_staff_read(case, user_dept_ids=user_dept_ids).model_dump(),
        conversation_context=case.conversation_context,
        student_chat_sessions=student_chats,
        participating_departments=links,
        participants=participants,
        assignments=assignments,
        activities=activities,
        workflow_steps=_serialize_workflow_steps(case),
    )


def create_support_case(
    db: Session,
    *,
    student: User,
    session_id: uuid.UUID,
    payload: SupportCaseCreateRequest,
    ip_address: str | None = None,
    llm_provider: BaseLLMProvider | None = None,
) -> SupportCaseStudentDetail:
    """
    Create ONE centralized Support Case after explicit student confirmation.
    Runs atomically inside a single database transaction.
    """
    if not payload.confirm_submission:
        raise ValidationAppError(
            "Explicit student confirmation (confirm_submission=true) is required to submit a support case."
        )

    session = db.scalar(
        select(ChatSession)
        .options(joinedload(ChatSession.messages))
        .where(ChatSession.id == session_id)
    )
    if not session:
        raise NotFoundError("Chat session not found.")
    if session.student_id != student.id:
        raise PermissionDeniedError("You can only submit support cases from your own chat sessions.")

    if payload.triage_assessment_id:
        assessment = db.scalar(
            select(TriageAssessment).where(
                TriageAssessment.id == payload.triage_assessment_id,
                TriageAssessment.session_id == session.id,
                TriageAssessment.student_id == student.id,
            )
        )
        if not assessment:
            raise NotFoundError("Specified triage assessment was not found for this session.")
    else:
        assessment = db.scalar(
            select(TriageAssessment)
            .where(
                TriageAssessment.session_id == session.id,
                TriageAssessment.student_id == student.id,
            )
            .order_by(TriageAssessment.created_at.desc())
        )
        if not assessment:
            if llm_provider is None:
                raise ValidationAppError(
                    "No triage assessment exists for this chat session. Please run triage analysis first."
                )
            analyze_session_concern(
                db,
                student_id=student.id,
                payload=TriageAnalyzeRequest(session_id=session.id),
                llm_provider=llm_provider,
            )
            assessment = db.scalar(
                select(TriageAssessment)
                .where(
                    TriageAssessment.session_id == session.id,
                    TriageAssessment.student_id == student.id,
                )
                .order_by(TriageAssessment.created_at.desc())
            )
            if not assessment:
                raise ValidationAppError("Could not generate triage assessment for this session.")

    if payload.chosen_department_code:
        primary_dept = db.scalar(
            select(Department).where(
                Department.code == payload.chosen_department_code.strip().upper(),
                Department.is_active.is_(True),
            )
        )
        if not primary_dept:
            raise ValidationAppError("Chosen department does not exist or is inactive.")
    elif assessment.suggested_department_id:
        primary_dept = db.scalar(
            select(Department).where(Department.id == assessment.suggested_department_id)
        )
        if not primary_dept or not primary_dept.is_active:
            raise ValidationAppError("Recommended department is no longer active.")
    else:
        raise ValidationAppError("Could not resolve a target support department.")

    recommended_dept_id = assessment.suggested_department_id or primary_dept.id

    all_student_sessions = db.scalars(
        select(ChatSession)
        .options(joinedload(ChatSession.messages))
        .where(ChatSession.student_id == student.id)
        .order_by(ChatSession.created_at.asc())
    ).unique().all()

    context_blocks: list[str] = []
    primary_lines = [f"{m.sender_type.value}: {m.content}" for m in session.messages[-12:]]
    if primary_lines:
        context_blocks.append(
            f"[Primary Case Session: {session.title or str(session.id)}]\n"
            + "\n".join(primary_lines)
        )
    for other in all_student_sessions:
        if other.id == session.id or not other.messages:
            continue
        other_lines = [f"{m.sender_type.value}: {m.content}" for m in other.messages[-10:]]
        context_blocks.append(
            f"[Additional Student Chat: {other.title or str(other.id)}]\n"
            + "\n".join(other_lines)
        )

    conversation_context = "\n\n".join(context_blocks)
    original_concern = assessment.concern_text
    if payload.additional_notes:
        original_concern = f"{original_concern}\n\nAdditional Student Notes: {payload.additional_notes.strip()}"

    initial_status = (
        CaseStatus.AWAITING_REVIEW
        if assessment.requires_human_review
        else CaseStatus.TRIAGED
    )

    raw_steps = [
        WorkflowStepPlan.model_validate(item)
        for item in (assessment.workflow_plan_snapshot or [])
    ]
    if not raw_steps:
        raw_steps = [
            WorkflowStepPlan(
                step_order=1,
                department_code=primary_dept.code,
                title=f"Initial Review ({primary_dept.name})",
                instructions=assessment.case_summary,
            )
        ]

    # Resolve all involved departments from the workflow steps + chosen primary_dept
    dept_by_code: dict[str, Department] = {primary_dept.code: primary_dept}
    needed_codes = [s.department_code for s in raw_steps] + list(
        assessment.involved_department_codes or []
    )
    for code in needed_codes:
        c = code.strip().upper()
        if c not in dept_by_code:
            d = db.scalar(
                select(Department).where(Department.code == c, Department.is_active.is_(True))
            )
            if d:
                dept_by_code[c] = d

    valid_steps = [s for s in raw_steps if s.department_code in dept_by_code]
    if not valid_steps:
        valid_steps = [
            WorkflowStepPlan(
                step_order=1,
                department_code=primary_dept.code,
                title=f"Initial Review ({primary_dept.name})",
                instructions=assessment.case_summary,
            )
        ]

    now_ts = datetime.now(timezone.utc)

    try:
        case_ref = generate_unique_case_reference(db)
        support_case = SupportCase(
            case_reference=case_ref,
            student_id=student.id,
            chat_session_id=session.id,
            triage_assessment_id=assessment.id,
            original_concern=original_concern,
            conversation_context=conversation_context,
            case_summary=assessment.case_summary,
            concern_category=assessment.concern_category,
            urgency=assessment.urgency,
            is_emergency=assessment.is_emergency,
            emergency_reason=assessment.emergency_reason,
            current_step_order=1,
            primary_department_id=primary_dept.id,
            recommended_department_id=recommended_dept_id,
            status=initial_status,
            requires_human_review=assessment.requires_human_review,
            student_confirmed_at=now_ts,
            due_at=_calculate_due_at(assessment.urgency),
        )
        db.add(support_case)
        db.flush()

        # Link primary and all workflow-involved departments (never duplicate the case)
        linked_dept_ids: set[uuid.UUID] = set()
        for dept_code, dept_obj in dept_by_code.items():
            if dept_obj.id in linked_dept_ids:
                continue
            linked_dept_ids.add(dept_obj.id)
            is_prim = dept_obj.id == primary_dept.id
            db.add(
                CaseDepartmentLink(
                    case_id=support_case.id,
                    department_id=dept_obj.id,
                    is_primary=is_prim,
                    added_by_user_id=student.id,
                    reason=(
                        "Primary department (Step 1) in support workflow."
                        if is_prim
                        else "Involved department in multi-department support workflow."
                    ),
                )
            )

        # Create ordered workflow steps (Step 1 ACTIVE, Steps 2+ PENDING)
        for idx, step_plan in enumerate(valid_steps, start=1):
            step_dept = dept_by_code[step_plan.department_code]
            is_first = idx == 1
            db.add(
                CaseWorkflowStep(
                    case_id=support_case.id,
                    step_order=idx,
                    department_id=step_dept.id,
                    title=step_plan.title,
                    instructions=step_plan.instructions,
                    status=WorkflowStepStatus.ACTIVE if is_first else WorkflowStepStatus.PENDING,
                    activated_at=now_ts if is_first else None,
                )
            )

        session.intake_phase = IntakePhase.CASE_SUBMITTED

        db.add(
            CaseActivity(
                case_id=support_case.id,
                department_id=primary_dept.id,
                staff_user_id=student.id,
                update_type=ActivityUpdateType.CASE_CREATED,
                content=(
                    f"Support case {case_ref} created"
                    + (" [EMERGENCY]" if assessment.is_emergency else "")
                    + f" with a {len(valid_steps)}-step workflow starting at {primary_dept.name}."
                ),
                visibility=ActivityVisibility.STUDENT_VISIBLE,
                previous_status=None,
                new_status=initial_status,
            )
        )

        notify_type = (
            NotificationType.HIGH_URGENCY_ALERT
            if (assessment.is_emergency or assessment.urgency == UrgencyLevel.HIGH)
            else NotificationType.CASE_CREATED
        )
        prefix_tag = "[EMERGENCY] " if assessment.is_emergency else ""
        notified_dept_ids: set[uuid.UUID] = set()
        for idx, step_plan in enumerate(valid_steps, start=1):
            step_dept = dept_by_code[step_plan.department_code]
            if step_dept.id in notified_dept_ids:
                continue
            notified_dept_ids.add(step_dept.id)
            if idx == 1:
                msg = (
                    f"{prefix_tag}Case {case_ref} requires your department's action first "
                    f"(Step 1 of {len(valid_steps)}: {step_plan.title})."
                )
                n_type = notify_type
            else:
                msg = (
                    f"{prefix_tag}Case {case_ref} includes your department at Step {idx} "
                    f"(currently pending earlier steps)."
                )
                n_type = NotificationType.WORKFLOW_TURN
            notify_department_staff(
                db,
                department_id=step_dept.id,
                notification_type=n_type,
                title=f"{prefix_tag}New workflow case: {case_ref}",
                message=msg,
                case_id=support_case.id,
            )

        record_audit_event(
            db,
            actor_user_id=student.id,
            action="SUPPORT_CASE_CREATED",
            resource_type="support_case",
            resource_id=case_ref,
            ip_address=ip_address,
            details={
                "primary_department_code": primary_dept.code,
                "urgency": assessment.urgency.value,
                "is_emergency": assessment.is_emergency,
                "workflow_steps": len(valid_steps),
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    loaded = _load_case_full(db, case_ref)
    return _to_student_detail(loaded, student)


def list_student_cases(db: Session, *, student_id: uuid.UUID) -> list[SupportCaseStudentRead]:
    cases = db.scalars(
        select(SupportCase)
        .options(joinedload(SupportCase.primary_department))
        .where(SupportCase.student_id == student_id)
        .order_by(SupportCase.created_at.desc())
    ).all()
    return [_to_student_read(c) for c in cases]


def get_student_case_detail(
    db: Session,
    *,
    student: User,
    case_reference: str,
) -> SupportCaseStudentDetail:
    case = _load_case_full(db, case_reference)
    if case.student_id != student.id:
        raise PermissionDeniedError("You can only view your own support cases.")
    return _to_student_detail(case, student)


def list_department_cases(
    db: Session,
    *,
    user: User,
    status_filter: CaseStatus | None = None,
    urgency_filter: UrgencyLevel | None = None,
    department_code: str | None = None,
    overdue_only: bool = False,
    emergency_only: bool = False,
) -> list[SupportCaseStaffRead]:
    user_dept_ids = _get_user_department_ids(db, user.id)

    stmt = select(SupportCase).options(
        joinedload(SupportCase.student),
        joinedload(SupportCase.assigned_staff),
        joinedload(SupportCase.primary_department),
        joinedload(SupportCase.department_links).joinedload(CaseDepartmentLink.department),
        joinedload(SupportCase.workflow_steps).joinedload(CaseWorkflowStep.department),
    )

    if user.role == UserRole.DEPARTMENT_STAFF:
        participant_clause = SupportCase.participants.any(
            (CaseParticipant.user_id == user.id) & (CaseParticipant.is_active.is_(True))
        )
        if not user_dept_ids:
            stmt = stmt.where(
                or_(
                    participant_clause,
                    SupportCase.assigned_staff_id == user.id,
                )
            )
        else:
            stmt = stmt.where(
                or_(
                    SupportCase.department_links.any(
                        CaseDepartmentLink.department_id.in_(user_dept_ids)
                    ),
                    participant_clause,
                    SupportCase.assigned_staff_id == user.id,
                )
            )
    elif user.role != UserRole.ADMIN:
        raise PermissionDeniedError("Insufficient permissions to view department cases.")

    if department_code:
        code_upper = department_code.strip().upper()
        if user.role == UserRole.DEPARTMENT_STAFF:
            matching_dept = db.scalar(select(Department).where(Department.code == code_upper))
            if not matching_dept or matching_dept.id not in user_dept_ids:
                raise PermissionDeniedError("You do not belong to the requested department.")
        stmt = stmt.where(
            SupportCase.department_links.any(
                CaseDepartmentLink.department.has(Department.code == code_upper)
            )
        )

    if status_filter:
        stmt = stmt.where(SupportCase.status == status_filter)
    if urgency_filter:
        stmt = stmt.where(SupportCase.urgency == urgency_filter)
    if emergency_only:
        stmt = stmt.where(SupportCase.is_emergency.is_(True))

    stmt = stmt.order_by(SupportCase.is_emergency.desc(), SupportCase.created_at.desc())
    cases = db.scalars(stmt).unique().all()

    urgency_order = {UrgencyLevel.HIGH: 0, UrgencyLevel.MEDIUM: 1, UrgencyLevel.LOW: 2}
    results = [_to_staff_read(c, user_dept_ids=user_dept_ids) for c in cases]
    if overdue_only:
        results = [r for r in results if r.is_overdue]
    results.sort(
        key=lambda r: (
            not r.is_emergency,
            r.my_department_step_status != "YOUR_TURN",
            urgency_order.get(r.urgency, 3),
            -r.created_at.timestamp(),
        )
    )
    return results


def get_department_case_detail(
    db: Session,
    *,
    user: User,
    case_reference: str,
) -> SupportCaseStaffDetail:
    case = _load_case_full(db, case_reference)
    user_dept_ids = _authorize_staff_or_admin(db, user, case)
    return _to_staff_detail(case, db=db, user=user, user_dept_ids=user_dept_ids)


def add_case_update(
    db: Session,
    *,
    user: User,
    case_reference: str,
    payload: CaseUpdateNoteRequest,
    ip_address: str | None = None,
) -> CaseActivityRead:
    case = _load_case_full(db, case_reference)
    user_dept_ids = _authorize_staff_or_admin(db, user, case)

    linked_dept_ids = {link.department_id for link in case.department_links}
    matching_depts = sorted(user_dept_ids & linked_dept_ids)
    acting_dept_id = matching_depts[0] if matching_depts else case.primary_department_id

    try:
        activity = CaseActivity(
            case_id=case.id,
            department_id=acting_dept_id,
            staff_user_id=user.id,
            update_type=ActivityUpdateType.NOTE,
            content=payload.content.strip(),
            visibility=payload.visibility,
        )
        db.add(activity)
        record_audit_event(
            db,
            actor_user_id=user.id,
            action="SUPPORT_CASE_NOTE_ADDED",
            resource_type="support_case",
            resource_id=case.case_reference,
            ip_address=ip_address,
            details={"visibility": payload.visibility.value},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(activity)
    dept = db.scalar(select(Department).where(Department.id == acting_dept_id))
    return CaseActivityRead(
        id=activity.id,
        case_id=activity.case_id,
        department_id=activity.department_id,
        department_code=dept.code if dept else None,
        staff_user_id=activity.staff_user_id,
        staff_name=user.full_name,
        update_type=activity.update_type,
        content=activity.content,
        visibility=activity.visibility,
        previous_status=activity.previous_status,
        new_status=activity.new_status,
        created_at=activity.created_at,
    )


def update_case_status(
    db: Session,
    *,
    user: User,
    case_reference: str,
    payload: CaseStatusUpdateRequest,
    ip_address: str | None = None,
) -> SupportCaseStaffDetail:
    case = _load_case_full(db, case_reference)
    user_dept_ids = _authorize_staff_or_admin(db, user, case)

    current_status = case.status
    target_status = payload.status
    if current_status == target_status:
        raise ValidationAppError(f"Case is already in status {target_status.value}.")

    allowed_next = _ALLOWED_STATUS_TRANSITIONS.get(current_status, set())
    if target_status not in allowed_next:
        raise ValidationAppError(
            f"Invalid status transition from {current_status.value} to {target_status.value}."
        )
    if current_status == CaseStatus.CLOSED and user.role != UserRole.ADMIN:
        raise PermissionDeniedError("Only an administrator can reopen a closed case.")

    linked_dept_ids = {link.department_id for link in case.department_links}
    matching_depts = sorted(user_dept_ids & linked_dept_ids)
    acting_dept_id = matching_depts[0] if matching_depts else case.primary_department_id

    note_text = (
        payload.note.strip()
        if payload.note
        else f"Case status updated from {current_status.value} to {target_status.value}."
    )

    try:
        case.status = target_status
        if target_status in (CaseStatus.RESOLVED, CaseStatus.CLOSED):
            case.resolved_at = datetime.now(timezone.utc)
        elif current_status in (CaseStatus.RESOLVED, CaseStatus.CLOSED):
            case.resolved_at = None

        db.add(
            CaseActivity(
                case_id=case.id,
                department_id=acting_dept_id,
                staff_user_id=user.id,
                update_type=ActivityUpdateType.STATUS_CHANGE,
                content=note_text,
                visibility=payload.visibility,
                previous_status=current_status,
                new_status=target_status,
            )
        )

        if payload.visibility == ActivityVisibility.STUDENT_VISIBLE:
            create_notification(
                db,
                recipient_user_id=case.student_id,
                case_id=case.id,
                notification_type=NotificationType.CASE_STATUS_UPDATED,
                title=f"Case {case.case_reference} status updated",
                message=f"Your support case status is now {target_status.value}.",
            )

        record_audit_event(
            db,
            actor_user_id=user.id,
            action="SUPPORT_CASE_STATUS_UPDATED",
            resource_type="support_case",
            resource_id=case.case_reference,
            ip_address=ip_address,
            details={
                "from": current_status.value,
                "to": target_status.value,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    reloaded = _load_case_full(db, case.case_reference)
    return _to_staff_detail(reloaded, db=db, user=user, user_dept_ids=user_dept_ids)


def complete_workflow_step(
    db: Session,
    *,
    user: User,
    case_reference: str,
    payload: WorkflowCompleteStepRequest,
    ip_address: str | None = None,
) -> SupportCaseStaffDetail:
    """
    Complete the currently ACTIVE workflow step and hand off to the next department,
    or resolve the case if it was the final step.
    """
    case = _load_case_full(db, case_reference)
    user_dept_ids = _authorize_staff_or_admin(db, user=user, case=case)

    active_step = _get_active_step(case)
    if not active_step:
        raise ValidationAppError("There is no active workflow step remaining on this case.")

    if user.role != UserRole.ADMIN and active_step.department_id not in user_dept_ids:
        raise PermissionDeniedError(
            f"Only {active_step.department.name} (or Admin) can complete Step {active_step.step_order}."
        )

    now_ts = datetime.now(timezone.utc)
    handoff_notes = payload.handoff_notes.strip() if payload.handoff_notes else None
    steps_sorted = sorted(case.workflow_steps, key=lambda s: s.step_order)
    next_step = next(
        (s for s in steps_sorted if s.step_order > active_step.step_order and s.status == WorkflowStepStatus.PENDING),
        None,
    )

    try:
        active_step.status = WorkflowStepStatus.COMPLETED
        active_step.completed_at = now_ts
        active_step.completed_by_user_id = user.id
        active_step.handoff_notes = handoff_notes

        if next_step:
            next_step.status = WorkflowStepStatus.ACTIVE
            next_step.activated_at = now_ts
            case.current_step_order = next_step.step_order
            if case.status in (CaseStatus.NEW, CaseStatus.TRIAGED, CaseStatus.AWAITING_REVIEW, CaseStatus.ASSIGNED):
                case.status = CaseStatus.IN_PROGRESS

            activity_msg = (
                f"Step {active_step.step_order} ({active_step.department.name}) completed by "
                f"{user.full_name}. Handed off to Step {next_step.step_order} ({next_step.department.name})."
            )
            if handoff_notes:
                activity_msg += f" Handoff notes: {handoff_notes}"

            db.add(
                CaseActivity(
                    case_id=case.id,
                    department_id=active_step.department_id,
                    staff_user_id=user.id,
                    update_type=ActivityUpdateType.WORKFLOW_HANDOFF,
                    content=activity_msg,
                    visibility=ActivityVisibility.STUDENT_VISIBLE,
                    previous_status=case.status,
                    new_status=case.status,
                )
            )
            prefix_tag = "[EMERGENCY] " if case.is_emergency else ""
            notify_department_staff(
                db,
                department_id=next_step.department_id,
                notification_type=NotificationType.WORKFLOW_TURN,
                title=f"{prefix_tag}Your turn on case {case.case_reference}",
                message=(
                    f"{active_step.department.name} completed Step {active_step.step_order}. "
                    f"Step {next_step.step_order} ({next_step.title}) is now active for your department."
                ),
                case_id=case.id,
            )
            create_notification(
                db,
                recipient_user_id=case.student_id,
                case_id=case.id,
                notification_type=NotificationType.CASE_STATUS_UPDATED,
                title=f"Case {case.case_reference} moved to {next_step.department.name}",
                message=(
                    f"{active_step.department.name} completed their part. Your request is now with "
                    f"{next_step.department.name} (Step {next_step.step_order} of {len(steps_sorted)})."
                ),
            )
        else:
            prev_status = case.status
            case.status = CaseStatus.RESOLVED
            case.resolved_at = now_ts
            case.current_step_order = None
            activity_msg = (
                f"Final workflow step {active_step.step_order} ({active_step.department.name}) "
                f"completed by {user.full_name}. Case marked RESOLVED."
            )
            if handoff_notes:
                activity_msg += f" Summary: {handoff_notes}"

            db.add(
                CaseActivity(
                    case_id=case.id,
                    department_id=active_step.department_id,
                    staff_user_id=user.id,
                    update_type=ActivityUpdateType.WORKFLOW_HANDOFF,
                    content=activity_msg,
                    visibility=ActivityVisibility.STUDENT_VISIBLE,
                    previous_status=prev_status,
                    new_status=CaseStatus.RESOLVED,
                )
            )
            create_notification(
                db,
                recipient_user_id=case.student_id,
                case_id=case.id,
                notification_type=NotificationType.CASE_STATUS_UPDATED,
                title=f"Case {case.case_reference} resolved",
                message="All departments in your support workflow have completed their actions.",
            )

        record_audit_event(
            db,
            actor_user_id=user.id,
            action="WORKFLOW_STEP_COMPLETED",
            resource_type="support_case",
            resource_id=case.case_reference,
            ip_address=ip_address,
            details={
                "completed_step": active_step.step_order,
                "next_step": next_step.step_order if next_step else None,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    reloaded = _load_case_full(db, case.case_reference)
    return _to_staff_detail(reloaded, db=db, user=user, user_dept_ids=user_dept_ids)


def add_case_participant_or_department(
    db: Session,
    *,
    user: User,
    case_reference: str,
    payload: CaseAddParticipantRequest,
    ip_address: str | None = None,
) -> SupportCaseStaffDetail:
    """
    Add another authorized department and/or staff member to the SAME centralized SupportCase.
    Never creates a duplicate case.
    """
    case = _load_case_full(db, case_reference)
    user_dept_ids = _authorize_staff_or_admin(db, user, case)

    if not payload.department_code and not payload.department_id and not payload.staff_user_id:
        raise ValidationAppError(
            "Provide at least department_code, department_id, or staff_user_id."
        )

    target_dept: Department | None = None
    if payload.department_id:
        target_dept = db.scalar(select(Department).where(Department.id == payload.department_id))
    elif payload.department_code:
        target_dept = db.scalar(
            select(Department).where(Department.code == payload.department_code.strip().upper())
        )

    staff_user: User | None = None
    if payload.staff_user_id:
        staff_user = db.scalar(select(User).where(User.id == payload.staff_user_id))
        if not staff_user or not staff_user.is_active:
            raise NotFoundError("Target staff user not found or inactive.")
        if staff_user.role != UserRole.DEPARTMENT_STAFF:
            raise ValidationAppError("Participant must be a department staff member.")
        if not target_dept:
            membership = db.scalar(
                select(DepartmentMembership)
                .options(joinedload(DepartmentMembership.department))
                .where(
                    DepartmentMembership.user_id == staff_user.id,
                    DepartmentMembership.is_active.is_(True),
                )
            )
            if not membership:
                raise ValidationAppError(
                    "Target staff member has no active department; specify department_id or department_code."
                )
            target_dept = membership.department

    if not target_dept or not target_dept.is_active:
        raise NotFoundError("Target department not found or inactive.")

    existing_link = db.scalar(
        select(CaseDepartmentLink).where(
            CaseDepartmentLink.case_id == case.id,
            CaseDepartmentLink.department_id == target_dept.id,
        )
    )
    existing_participant = (
        db.scalar(
            select(CaseParticipant).where(
                CaseParticipant.case_id == case.id,
                CaseParticipant.user_id == staff_user.id,
            )
        )
        if staff_user
        else None
    )

    if existing_link and not staff_user:
        raise ConflictError(
            f"Department {target_dept.code} is already a participant on case {case.case_reference}."
        )
    if existing_participant and existing_participant.is_active:
        raise ConflictError(
            f"User {staff_user.full_name} is already an active participant on case {case.case_reference}."
        )

    linked_dept_ids = {link.department_id for link in case.department_links}
    matching_depts = sorted(user_dept_ids & linked_dept_ids)
    acting_dept_id = matching_depts[0] if matching_depts else case.primary_department_id

    try:
        if not existing_link:
            db.add(
                CaseDepartmentLink(
                    case_id=case.id,
                    department_id=target_dept.id,
                    is_primary=False,
                    added_by_user_id=user.id,
                    reason=payload.reason.strip(),
                )
            )
            db.add(
                CaseActivity(
                    case_id=case.id,
                    department_id=acting_dept_id,
                    staff_user_id=user.id,
                    update_type=ActivityUpdateType.DEPARTMENT_SHARED,
                    content=(
                        f"Authorized department {target_dept.name} ({target_dept.code}) "
                        f"added to centralized case. Reason: {payload.reason.strip()}"
                    ),
                    visibility=ActivityVisibility.SHARED_DEPARTMENTS,
                )
            )
            notify_department_staff(
                db,
                department_id=target_dept.id,
                notification_type=NotificationType.CASE_SHARED,
                title=f"Shared case access granted: {case.case_reference}",
                message=(
                    f"{target_dept.name} has been added as an authorized participant on "
                    f"case {case.case_reference}."
                ),
                case_id=case.id,
            )

        if staff_user:
            if existing_participant:
                existing_participant.is_active = True
                existing_participant.department_id = target_dept.id
                existing_participant.role_in_case = payload.role_in_case
                existing_participant.can_view_full_concern = payload.can_view_full_concern
                existing_participant.added_by_user_id = user.id
            else:
                db.add(
                    CaseParticipant(
                        case_id=case.id,
                        user_id=staff_user.id,
                        department_id=target_dept.id,
                        role_in_case=payload.role_in_case,
                        added_by_user_id=user.id,
                        can_view_full_concern=payload.can_view_full_concern,
                        is_active=True,
                    )
                )
            db.add(
                CaseActivity(
                    case_id=case.id,
                    department_id=acting_dept_id,
                    staff_user_id=user.id,
                    update_type=ActivityUpdateType.PARTICIPANT_ADDED,
                    content=(
                        f"Staff participant {staff_user.full_name} ({target_dept.code}) "
                        f"added to case."
                    ),
                    visibility=ActivityVisibility.SHARED_DEPARTMENTS,
                )
            )
            create_notification(
                db,
                recipient_user_id=staff_user.id,
                case_id=case.id,
                notification_type=NotificationType.CASE_SHARED,
                title=f"Added to case {case.case_reference}",
                message=f"You have been added as a participant on case {case.case_reference}.",
            )

        record_audit_event(
            db,
            actor_user_id=user.id,
            action="SUPPORT_CASE_PARTICIPANT_ADDED",
            resource_type="support_case",
            resource_id=case.case_reference,
            ip_address=ip_address,
            details={
                "target_department_code": target_dept.code,
                "staff_user_id": str(staff_user.id) if staff_user else None,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    reloaded = _load_case_full(db, case.case_reference)
    return _to_staff_detail(reloaded, db=db, user=user, user_dept_ids=user_dept_ids)


def complete_workflow_step(
    db: Session,
    *,
    user: User,
    case_reference: str,
    payload: WorkflowCompleteStepRequest,
    ip_address: str | None = None,
) -> SupportCaseStaffDetail:
    """
    Complete the currently ACTIVE workflow step and hand off to the next department,
    or resolve the case if it was the final step.
    """
    case = _load_case_full(db, case_reference)
    user_dept_ids = _authorize_staff_or_admin(db, user=user, case=case)

    active_step = _get_active_step(case)
    if not active_step:
        raise ValidationAppError("There is no active workflow step remaining on this case.")

    if user.role != UserRole.ADMIN and active_step.department_id not in user_dept_ids:
        raise PermissionDeniedError(
            f"Only {active_step.department.name} (or Admin) can complete Step {active_step.step_order}."
        )

    now_ts = datetime.now(timezone.utc)
    handoff_notes = payload.handoff_notes.strip() if payload.handoff_notes else None
    steps_sorted = sorted(case.workflow_steps, key=lambda s: s.step_order)
    next_step = next(
        (s for s in steps_sorted if s.step_order > active_step.step_order and s.status == WorkflowStepStatus.PENDING),
        None,
    )

    try:
        active_step.status = WorkflowStepStatus.COMPLETED
        active_step.completed_at = now_ts
        active_step.completed_by_user_id = user.id
        active_step.handoff_notes = handoff_notes

        if next_step:
            next_step.status = WorkflowStepStatus.ACTIVE
            next_step.activated_at = now_ts
            case.current_step_order = next_step.step_order
            if case.status in (CaseStatus.NEW, CaseStatus.TRIAGED, CaseStatus.AWAITING_REVIEW, CaseStatus.ASSIGNED):
                case.status = CaseStatus.IN_PROGRESS

            activity_msg = (
                f"Step {active_step.step_order} ({active_step.department.name}) completed by "
                f"{user.full_name}. Handed off to Step {next_step.step_order} ({next_step.department.name})."
            )
            if handoff_notes:
                activity_msg += f" Handoff notes: {handoff_notes}"

            db.add(
                CaseActivity(
                    case_id=case.id,
                    department_id=active_step.department_id,
                    staff_user_id=user.id,
                    update_type=ActivityUpdateType.WORKFLOW_HANDOFF,
                    content=activity_msg,
                    visibility=ActivityVisibility.STUDENT_VISIBLE,
                    previous_status=case.status,
                    new_status=case.status,
                )
            )
            prefix_tag = "[EMERGENCY] " if case.is_emergency else ""
            notify_department_staff(
                db,
                department_id=next_step.department_id,
                notification_type=NotificationType.WORKFLOW_TURN,
                title=f"{prefix_tag}Your turn on case {case.case_reference}",
                message=(
                    f"{active_step.department.name} completed Step {active_step.step_order}. "
                    f"Step {next_step.step_order} ({next_step.title}) is now active for your department."
                ),
                case_id=case.id,
            )
            create_notification(
                db,
                recipient_user_id=case.student_id,
                case_id=case.id,
                notification_type=NotificationType.CASE_STATUS_UPDATED,
                title=f"Case {case.case_reference} moved to {next_step.department.name}",
                message=(
                    f"{active_step.department.name} completed their part. Your request is now with "
                    f"{next_step.department.name} (Step {next_step.step_order} of {len(steps_sorted)})."
                ),
            )
        else:
            prev_status = case.status
            case.status = CaseStatus.RESOLVED
            case.resolved_at = now_ts
            case.current_step_order = None
            activity_msg = (
                f"Final workflow step {active_step.step_order} ({active_step.department.name}) "
                f"completed by {user.full_name}. Case marked RESOLVED."
            )
            if handoff_notes:
                activity_msg += f" Summary: {handoff_notes}"

            db.add(
                CaseActivity(
                    case_id=case.id,
                    department_id=active_step.department_id,
                    staff_user_id=user.id,
                    update_type=ActivityUpdateType.WORKFLOW_HANDOFF,
                    content=activity_msg,
                    visibility=ActivityVisibility.STUDENT_VISIBLE,
                    previous_status=prev_status,
                    new_status=CaseStatus.RESOLVED,
                )
            )
            create_notification(
                db,
                recipient_user_id=case.student_id,
                case_id=case.id,
                notification_type=NotificationType.CASE_STATUS_UPDATED,
                title=f"Case {case.case_reference} resolved",
                message="All departments in your support workflow have completed their actions.",
            )

        record_audit_event(
            db,
            actor_user_id=user.id,
            action="WORKFLOW_STEP_COMPLETED",
            resource_type="support_case",
            resource_id=case.case_reference,
            ip_address=ip_address,
            details={
                "completed_step": active_step.step_order,
                "next_step": next_step.step_order if next_step else None,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    reloaded = _load_case_full(db, case.case_reference)
    return _to_staff_detail(reloaded, db=db, user=user, user_dept_ids=user_dept_ids)

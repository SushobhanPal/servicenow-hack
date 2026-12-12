import type { ChatMessage } from "./chat";
import type { ConcernCategory, UrgencyLevel } from "./triage";

export type CaseStatus =
  | "NEW"
  | "TRIAGED"
  | "AWAITING_REVIEW"
  | "ASSIGNED"
  | "IN_PROGRESS"
  | "WAITING_FOR_STUDENT"
  | "RESOLVED"
  | "CLOSED";

export type ActivityVisibility =
  | "INTERNAL_DEPARTMENT"
  | "SHARED_DEPARTMENTS"
  | "STUDENT_VISIBLE";

export type ActivityUpdateType =
  | "CASE_CREATED"
  | "TRIAGE_LINKED"
  | "NOTE"
  | "STATUS_CHANGE"
  | "ASSIGNMENT"
  | "PARTICIPANT_ADDED"
  | "DEPARTMENT_SHARED"
  | "ESCALATION"
  | "WORKFLOW_HANDOFF";

export type WorkflowStepStatus = "PENDING" | "ACTIVE" | "COMPLETED" | "SKIPPED";

export interface CaseWorkflowStep {
  id: string;
  case_id: string;
  step_order: number;
  department_id: string;
  department_code: string;
  department_name: string;
  title: string;
  instructions: string;
  status: WorkflowStepStatus;
  handoff_notes: string | null;
  activated_at: string | null;
  completed_at: string | null;
  completed_by_user_id: string | null;
  completed_by_name: string | null;
}

export interface CaseDepartmentLink {
  id: string;
  department_id: string;
  department_code: string;
  department_name: string;
  is_primary: boolean;
  reason: string | null;
  created_at: string;
}

export interface CaseParticipant {
  id: string;
  user_id: string;
  user_full_name: string;
  user_email: string;
  department_id: string;
  department_code: string;
  role_in_case: string;
  can_view_full_concern: boolean;
  is_active: boolean;
  created_at: string;
}

export interface CaseAssignment {
  id: string;
  department_id: string;
  department_code: string;
  assigned_to_user_id: string;
  assigned_to_name: string;
  assigned_by_user_id: string | null;
  task_description: string | null;
  status: "ACTIVE" | "COMPLETED" | "REASSIGNED";
  assigned_at: string;
  completed_at: string | null;
}

export interface CaseActivity {
  id: string;
  case_id: string;
  department_id: string | null;
  department_code: string | null;
  staff_user_id: string | null;
  staff_name: string | null;
  update_type: ActivityUpdateType;
  content: string;
  visibility: ActivityVisibility;
  previous_status: CaseStatus | null;
  new_status: CaseStatus | null;
  created_at: string;
}

export interface SupportCaseCreateRequest {
  confirm_submission: boolean;
  triage_assessment_id?: string;
  chosen_department_code?: string;
  additional_notes?: string;
}

export interface SupportCaseStudent {
  id: string;
  case_reference: string;
  chat_session_id: string | null;
  concern_category: ConcernCategory;
  urgency: UrgencyLevel;
  is_emergency?: boolean;
  emergency_reason?: string | null;
  primary_department_id: string;
  primary_department_name: string;
  primary_department_code: string;
  status: CaseStatus;
  current_step_order?: number | null;
  current_step_department_name?: string | null;
  total_workflow_steps?: number;
  case_summary: string;
  created_at: string;
  updated_at: string;
}

export interface SupportCaseStudentDetail extends SupportCaseStudent {
  original_concern: string;
  participating_departments: CaseDepartmentLink[];
  workflow_steps?: CaseWorkflowStep[];
  updates: CaseActivity[];
}

export interface SupportCaseStaff {
  id: string;
  case_reference: string;
  student_id: string;
  student_university_id: string;
  student_name: string;
  chat_session_id: string | null;
  original_concern: string;
  case_summary: string;
  concern_category: ConcernCategory;
  urgency: UrgencyLevel;
  is_emergency?: boolean;
  emergency_reason?: string | null;
  primary_department_id: string;
  primary_department_code: string;
  primary_department_name: string;
  recommended_department_id: string | null;
  assigned_staff_id: string | null;
  assigned_professional_name: string | null;
  status: CaseStatus;
  current_step_order?: number | null;
  current_step_department_code?: string | null;
  current_step_department_name?: string | null;
  total_workflow_steps?: number;
  my_department_step_status?: "YOUR_TURN" | "PENDING_PREVIOUS" | "COMPLETED" | null;
  requires_human_review: boolean;
  is_overdue: boolean;
  due_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface CaseStudentChatSession {
  id: string;
  title: string | null;
  status: string;
  latest_concern_summary: string | null;
  is_originating_session: boolean;
  created_at: string;
  updated_at: string;
  messages: ChatMessage[];
}

export interface SupportCaseStaffDetail extends SupportCaseStaff {
  conversation_context: string | null;
  student_chat_sessions: CaseStudentChatSession[];
  participating_departments: CaseDepartmentLink[];
  participants: CaseParticipant[];
  assignments: CaseAssignment[];
  activities: CaseActivity[];
  workflow_steps?: CaseWorkflowStep[];
}

export interface CaseAssignRequest {
  staff_user_id: string;
  department_id?: string;
  task_description?: string;
}

export interface CaseUpdateNoteRequest {
  content: string;
  visibility: ActivityVisibility;
}

export interface CaseStatusUpdateRequest {
  status: CaseStatus;
  note?: string;
  visibility?: ActivityVisibility;
}

export interface CaseAddParticipantRequest {
  department_code?: string;
  department_id?: string;
  staff_user_id?: string;
  role_in_case?: string;
  can_view_full_concern?: boolean;
  reason: string;
}

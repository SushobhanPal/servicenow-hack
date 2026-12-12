export type ConcernCategory =
  | "ACADEMIC_WELFARE"
  | "MENTAL_HEALTH"
  | "FINANCIAL_AID"
  | "GRIEVANCE_REDRESSAL"
  | "HEALTH_MEDICAL"
  | "HOSTEL_ACCOMMODATION"
  | "CAREER_PLACEMENT"
  | "WOMEN_GENDER_WELFARE"
  | "SPORTS_CULTURE"
  | "INCLUSIVITY_SAFETY"
  | "ACADEMIC_SUPPORT"
  | "STUDENT_WELFARE"
  | "ACCESSIBILITY"
  | "OTHER";

export type UrgencyLevel = "LOW" | "MEDIUM" | "HIGH";

export interface WorkflowStepPlan {
  step_order: number;
  department_code: string;
  title: string;
  instructions: string;
}

export interface RecommendationItem {
  department_id: string;
  department_code: string;
  department_name: string;
  service_name: string;
  recommendation_reason: string;
  eligibility_info: string;
  estimated_waiting_time: string;
  next_steps: string[];
  is_primary: boolean;
}

export interface TriageAssessment {
  id: string;
  session_id: string;
  student_id: string;
  concern_text: string;
  llm_provider: string;
  is_fallback: boolean;
  student_reply: string;
  concern_category: ConcernCategory;
  urgency: UrgencyLevel;
  is_emergency?: boolean;
  emergency_reason?: string | null;
  suggested_department_id: string | null;
  suggested_department_code: string;
  involved_department_codes?: string[];
  workflow_steps?: WorkflowStepPlan[];
  recommendation_reason: string;
  case_summary: string;
  requires_human_review: boolean;
  recommended_next_steps: string[];
  recommendations: RecommendationItem[];
  created_at: string;
}

export interface TriageAnalyzeRequest {
  session_id: string;
  concern_text?: string;
}

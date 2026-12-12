import { apiClient } from "./api";
import type {
  CaseActivity,
  CaseAddParticipantRequest,
  CaseAssignRequest,
  CaseStatus,
  CaseStatusUpdateRequest,
  CaseUpdateNoteRequest,
  SupportCaseCreateRequest,
  SupportCaseStaff,
  SupportCaseStaffDetail,
  SupportCaseStudent,
  SupportCaseStudentDetail,
} from "../types/supportCase";
import type { UrgencyLevel } from "../types/triage";

export interface CaseFilterParams {
  status?: CaseStatus | "";
  urgency?: UrgencyLevel | "";
  department_code?: string;
  overdue_only?: boolean;
  emergency_only?: boolean;
}

export const caseService = {
  async createSupportCase(
    sessionId: string,
    payload: SupportCaseCreateRequest
  ): Promise<SupportCaseStudentDetail> {
    const { data } = await apiClient.post<SupportCaseStudentDetail>(
      `/chat/sessions/${sessionId}/support-cases`,
      payload
    );
    return data;
  },

  async listStudentCases(): Promise<SupportCaseStudent[]> {
    const { data } = await apiClient.get<SupportCaseStudent[]>("/student/cases");
    return data;
  },

  async getStudentCaseDetail(caseReference: string): Promise<SupportCaseStudentDetail> {
    const { data } = await apiClient.get<SupportCaseStudentDetail>(
      `/student/cases/${encodeURIComponent(caseReference)}`
    );
    return data;
  },

  async listDepartmentCases(filters?: CaseFilterParams): Promise<SupportCaseStaff[]> {
    const params: Record<string, string | boolean> = {};
    if (filters?.status) params.status = filters.status;
    if (filters?.urgency) params.urgency = filters.urgency;
    if (filters?.department_code) params.department_code = filters.department_code;
    if (filters?.overdue_only) params.overdue_only = filters.overdue_only;
    if (filters?.emergency_only) params.emergency_only = filters.emergency_only;

    const { data } = await apiClient.get<SupportCaseStaff[]>("/departments/me/cases", {
      params,
    });
    return data;
  },

  async getDepartmentCaseDetail(caseReference: string): Promise<SupportCaseStaffDetail> {
    const { data } = await apiClient.get<SupportCaseStaffDetail>(
      `/departments/me/cases/${encodeURIComponent(caseReference)}`
    );
    return data;
  },

  async assignCase(
    caseReference: string,
    payload: CaseAssignRequest
  ): Promise<SupportCaseStaffDetail> {
    const { data } = await apiClient.post<SupportCaseStaffDetail>(
      `/departments/me/cases/${encodeURIComponent(caseReference)}/assign`,
      payload
    );
    return data;
  },

  async addCaseUpdate(
    caseReference: string,
    payload: CaseUpdateNoteRequest
  ): Promise<CaseActivity> {
    const { data } = await apiClient.post<CaseActivity>(
      `/departments/me/cases/${encodeURIComponent(caseReference)}/updates`,
      payload
    );
    return data;
  },

  async updateCaseStatus(
    caseReference: string,
    payload: CaseStatusUpdateRequest
  ): Promise<SupportCaseStaffDetail> {
    const { data } = await apiClient.patch<SupportCaseStaffDetail>(
      `/departments/me/cases/${encodeURIComponent(caseReference)}/status`,
      payload
    );
    return data;
  },

  async addCaseParticipant(
    caseReference: string,
    payload: CaseAddParticipantRequest
  ): Promise<SupportCaseStaffDetail> {
    const { data } = await apiClient.post<SupportCaseStaffDetail>(
      `/departments/me/cases/${encodeURIComponent(caseReference)}/participants`,
      payload
    );
    return data;
  },

  async completeWorkflowStep(
    caseReference: string,
    handoffNotes?: string
  ): Promise<SupportCaseStaffDetail> {
    const { data } = await apiClient.post<SupportCaseStaffDetail>(
      `/departments/me/cases/${encodeURIComponent(caseReference)}/workflow/complete-step`,
      { handoff_notes: handoffNotes || null }
    );
    return data;
  },
};

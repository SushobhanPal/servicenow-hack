import { apiClient } from "./api";
import type { Department } from "../types/department";
import type { CaseFilterParams } from "./caseService";
import type { SupportCaseStaff } from "../types/supportCase";

export const departmentService = {
  async listActiveDepartments(): Promise<Department[]> {
    const { data } = await apiClient.get<Department[]>("/departments");
    return data;
  },

  async listDepartmentDashboardCases(
    departmentCode: string,
    filters?: Omit<CaseFilterParams, "department_code">
  ): Promise<SupportCaseStaff[]> {
    const params: Record<string, string | boolean> = {};
    if (filters?.status) params.status = filters.status;
    if (filters?.urgency) params.urgency = filters.urgency;
    if (filters?.overdue_only) params.overdue_only = filters.overdue_only;
    if (filters?.emergency_only) params.emergency_only = filters.emergency_only;

    const { data } = await apiClient.get<SupportCaseStaff[]>(
      `/departments/${encodeURIComponent(departmentCode)}/cases`,
      { params }
    );
    return data;
  },
};

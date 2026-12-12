import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Building2, RefreshCw } from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorMessage } from "../components/ErrorMessage";
import { Loading } from "../components/Loading";
import {
  EmergencyBadge,
  StatusBadge,
  UrgencyBadge,
  WorkflowTurnBadge,
} from "../components/StatusBadge";
import { useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/api";
import { caseService } from "../services/caseService";
import { departmentService } from "../services/departmentService";
import type { Department } from "../types/department";
import type { CaseStatus, SupportCaseStaff } from "../types/supportCase";
import type { UrgencyLevel } from "../types/triage";

const STATUS_OPTIONS: CaseStatus[] = [
  "NEW",
  "TRIAGED",
  "AWAITING_REVIEW",
  "ASSIGNED",
  "IN_PROGRESS",
  "WAITING_FOR_STUDENT",
  "RESOLVED",
  "CLOSED",
];

export function DepartmentDashboard() {
  const { user } = useAuth();

  const [cases, setCases] = useState<SupportCaseStaff[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [selectedDeptCode, setSelectedDeptCode] = useState<string>("");
  const [statusFilter, setStatusFilter] = useState<CaseStatus | "">("");
  const [urgencyFilter, setUrgencyFilter] = useState<UrgencyLevel | "">("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [emergencyOnly, setEmergencyOnly] = useState(false);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadDepts = async () => {
      try {
        const list = await departmentService.listActiveDepartments();
        setDepartments(list);
      } catch {
        // Non-blocking
      }
    };
    void loadDepts();
  }, []);

  const loadCases = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = selectedDeptCode
        ? await departmentService.listDepartmentDashboardCases(selectedDeptCode, {
            status: statusFilter,
            urgency: urgencyFilter,
            overdue_only: overdueOnly,
            emergency_only: emergencyOnly,
          })
        : await caseService.listDepartmentCases({
            status: statusFilter,
            urgency: urgencyFilter,
            overdue_only: overdueOnly,
            emergency_only: emergencyOnly,
          });
      setCases(data);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [selectedDeptCode, statusFilter, urgencyFilter, overdueOnly, emergencyOnly]);

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  const primaryDeptLabel =
    user?.departments.map((d) => `${d.department_name} (${d.department_code})`).join(", ") ||
    "Authorized Department Scope";

  const newCount = cases.filter((c) =>
    ["NEW", "TRIAGED", "AWAITING_REVIEW"].includes(c.status)
  ).length;
  const inProgressCount = cases.filter((c) =>
    ["ASSIGNED", "IN_PROGRESS", "WAITING_FOR_STUDENT"].includes(c.status)
  ).length;
  const highPriorityCount = cases.filter((c) => c.urgency === "HIGH").length;
  const resolvedCount = cases.filter((c) =>
    ["RESOLVED", "CLOSED"].includes(c.status)
  ).length;

  return (
    <div>
      <div className="card">
        <div className="card-header" style={{ marginBottom: "0.5rem" }}>
          <div>
            <h1 style={{ marginBottom: "0.2rem", fontSize: "1.4rem" }}>
              <Building2 size={22} style={{ verticalAlign: "middle", marginRight: "0.4rem" }} />
              Department Staff Dashboard
            </h1>
            <div className="muted-text">
              Department Membership: <strong>{primaryDeptLabel}</strong>
            </div>
          </div>
          <button type="button" className="btn btn-secondary btn-sm" onClick={() => void loadCases()}>
            <RefreshCw size={14} /> Refresh
          </button>
        </div>
      </div>

      {/* Metrics */}
      <div className="grid-stats">
        <div className="stat-card">
          <div className="stat-label">Accessible Cases</div>
          <div className="stat-value">{cases.length}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">New / Review</div>
          <div className="stat-value">{newCount}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">In Progress</div>
          <div className="stat-value">{inProgressCount}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">High Urgency</div>
          <div className="stat-value">{highPriorityCount}</div>
        </div>
        <div className="stat-card">
          <div className="stat-label">Resolved / Closed</div>
          <div className="stat-value">{resolvedCount}</div>
        </div>
      </div>

      {/* Filters */}
      <section className="card">
        <div className="filters-row">
          <div className="form-group">
            <label htmlFor="deptScope" className="form-label">
              Department Filter
            </label>
            <select
              id="deptScope"
              className="form-select"
              value={selectedDeptCode}
              onChange={(e) => setSelectedDeptCode(e.target.value)}
            >
              <option value="">All My Authorized Cases (/departments/me/cases)</option>
              {departments.map((d) => (
                <option key={d.id} value={d.code}>
                  {d.name} ({d.code})
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="deptStatus" className="form-label">
              Case Status
            </label>
            <select
              id="deptStatus"
              className="form-select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as CaseStatus | "")}
            >
              <option value="">All Statuses</option>
              {STATUS_OPTIONS.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </div>

          <div className="form-group">
            <label htmlFor="deptUrgency" className="form-label">
              Urgency
            </label>
            <select
              id="deptUrgency"
              className="form-select"
              value={urgencyFilter}
              onChange={(e) => setUrgencyFilter(e.target.value as UrgencyLevel | "")}
            >
              <option value="">All Urgencies</option>
              <option value="HIGH">HIGH</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="LOW">LOW</option>
            </select>
          </div>

          <label style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", paddingBottom: "0.5rem" }}>
            <input
              type="checkbox"
              checked={overdueOnly}
              onChange={(e) => setOverdueOnly(e.target.checked)}
            />
            Overdue only
          </label>

          <label style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem", paddingBottom: "0.5rem" }}>
            <input
              type="checkbox"
              checked={emergencyOnly}
              onChange={(e) => setEmergencyOnly(e.target.checked)}
            />
            Emergency only
          </label>
        </div>

        <ErrorMessage message={error} />
        {loading && <Loading label="Loading department cases..." />}

        {!loading && cases.length === 0 && !error && (
          <p className="muted-text">No cases match your current department and filter criteria.</p>
        )}

        {!loading && cases.length > 0 && (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Case Reference</th>
                  <th>Student</th>
                  <th>Summary</th>
                  <th>Category</th>
                  <th>Urgency</th>
                  <th>Workflow</th>
                  <th>Status</th>
                  <th>Assigned To</th>
                  <th>Created</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {cases.map((c) => (
                  <tr key={c.id}>
                    <td className="mono">
                      <strong>{c.case_reference}</strong>
                      <div style={{ display: "flex", gap: "0.25rem", flexWrap: "wrap", marginTop: "0.2rem" }}>
                        <EmergencyBadge isEmergency={c.is_emergency} />
                        {c.is_overdue && <span className="badge badge-red">OVERDUE</span>}
                      </div>
                    </td>
                    <td>
                      <div>{c.student_name}</div>
                      <div className="mono muted-text" style={{ fontSize: "0.78rem" }}>
                        {c.student_university_id}
                      </div>
                    </td>
                    <td style={{ maxWidth: "260px" }}>{c.case_summary}</td>
                    <td>
                      <span className="badge badge-gray">{c.concern_category}</span>
                    </td>
                    <td>
                      <UrgencyBadge urgency={c.urgency} />
                    </td>
                    <td>
                      <WorkflowTurnBadge
                        myStatus={c.my_department_step_status}
                        currentStepOrder={c.current_step_order}
                        currentStepDeptName={c.current_step_department_name}
                        totalSteps={c.total_workflow_steps}
                      />
                    </td>
                    <td>
                      <StatusBadge status={c.status} />
                    </td>
                    <td>{c.assigned_professional_name || "Unassigned"}</td>
                    <td className="muted-text" style={{ whiteSpace: "nowrap" }}>
                      {new Date(c.created_at).toLocaleDateString()}
                    </td>
                    <td>
                      <Link
                        to={`/cases/${c.case_reference}`}
                        className="btn btn-secondary btn-sm"
                      >
                        Open Case <ArrowRight size={14} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

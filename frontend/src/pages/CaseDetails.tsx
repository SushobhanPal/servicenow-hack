import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  Building2,
  CheckCircle2,
  MessageSquarePlus,
  UserCheck,
  UserPlus,
} from "lucide-react";
import { Link, useParams } from "react-router-dom";
import { ErrorMessage } from "../components/ErrorMessage";
import { Loading } from "../components/Loading";
import { EmergencyBadge, StatusBadge, UrgencyBadge } from "../components/StatusBadge";
import { getHomeRouteForRole, useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/api";
import { caseService } from "../services/caseService";
import { departmentService } from "../services/departmentService";
import type { Department } from "../types/department";
import type {
  ActivityVisibility,
  CaseStatus,
  CaseWorkflowStep,
  SupportCaseStaffDetail,
  SupportCaseStudentDetail,
} from "../types/supportCase";

const ACTIONABLE_STATUSES: CaseStatus[] = [
  "IN_PROGRESS",
  "WAITING_FOR_STUDENT",
  "RESOLVED",
  "CLOSED",
];

function getDefaultNextStatus(current: CaseStatus): CaseStatus {
  if (current === "IN_PROGRESS" || current === "WAITING_FOR_STUDENT") {
    return "RESOLVED";
  }
  if (current === "RESOLVED") {
    return "CLOSED";
  }
  return "IN_PROGRESS";
}

export function CaseDetails() {
  const { caseReference } = useParams<{ caseReference: string }>();
  const { user } = useAuth();

  const isStudent = user?.role === "STUDENT";

  const [studentCase, setStudentCase] = useState<SupportCaseStudentDetail | null>(null);
  const [staffCase, setStaffCase] = useState<SupportCaseStaffDetail | null>(null);
  const [departments, setDepartments] = useState<Department[]>([]);

  const [loading, setLoading] = useState(true);
  const [actionBusy, setActionBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Staff / Coordinator action form state
  const [noteContent, setNoteContent] = useState("");
  const [noteVisibility, setNoteVisibility] = useState<ActivityVisibility>("SHARED_DEPARTMENTS");

  const [nextStatus, setNextStatus] = useState<CaseStatus>("IN_PROGRESS");
  const [statusNote, setStatusNote] = useState("");
  const [statusVisibility, setStatusVisibility] = useState<ActivityVisibility>("STUDENT_VISIBLE");

  const [assignUserId, setAssignUserId] = useState("");
  const [assignTaskDesc, setAssignTaskDesc] = useState("");

  const [shareDeptCode, setShareDeptCode] = useState("");
  const [shareReason, setShareReason] = useState("");
  const [handoffNotes, setHandoffNotes] = useState("");

  const loadCase = useCallback(async () => {
    if (!caseReference || !user) return;
    setLoading(true);
    setError(null);
    try {
      if (user.role === "STUDENT") {
        const data = await caseService.getStudentCaseDetail(caseReference);
        setStudentCase(data);
        setStaffCase(null);
      } else {
        const [detail, deptList] = await Promise.all([
          caseService.getDepartmentCaseDetail(caseReference),
          departmentService.listActiveDepartments(),
        ]);
        setStaffCase(detail);
        setStudentCase(null);
        setDepartments(deptList);
        setNextStatus(getDefaultNextStatus(detail.status));
        const linkedCodes = new Set(
          detail.participating_departments.map((d) => d.department_code)
        );
        const firstUnlinked = deptList.find((d) => !linkedCodes.has(d.code));
        setShareDeptCode(firstUnlinked?.code || deptList[0]?.code || "");
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [caseReference, user]);

  useEffect(() => {
    void loadCase();
  }, [loadCase]);

  const handleAddNote = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseReference || !noteContent.trim()) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await caseService.addCaseUpdate(caseReference, {
        content: noteContent.trim(),
        visibility: noteVisibility,
      });
      setNoteContent("");
      setSuccessMsg("Case update added.");
      await loadCase();
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActionBusy(false);
    }
  };

  const handleStatusUpdate = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseReference) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await caseService.updateCaseStatus(caseReference, {
        status: nextStatus,
        note: statusNote.trim() || undefined,
        visibility: statusVisibility,
      });
      setStaffCase(updated);
      setNextStatus(getDefaultNextStatus(updated.status));
      setStatusNote("");
      setSuccessMsg(`Case status updated to ${updated.status}.`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActionBusy(false);
    }
  };

  const handleAssign = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseReference || !assignUserId.trim()) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await caseService.assignCase(caseReference, {
        staff_user_id: assignUserId.trim(),
        task_description: assignTaskDesc.trim() || undefined,
      });
      setStaffCase(updated);
      setAssignTaskDesc("");
      setSuccessMsg("Case assigned successfully.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActionBusy(false);
    }
  };

  const handleAssignToMe = async () => {
    if (!caseReference || !user) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await caseService.assignCase(caseReference, {
        staff_user_id: user.id,
        task_description: "Self-assigned from dashboard",
      });
      setStaffCase(updated);
      setSuccessMsg(`Case assigned to ${user.full_name}.`);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActionBusy(false);
    }
  };

  const handleAddParticipant = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseReference || !shareReason.trim()) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await caseService.addCaseParticipant(caseReference, {
        department_code: shareDeptCode || undefined,
        reason: shareReason.trim(),
      });
      setStaffCase(updated);
      setShareReason("");
      setSuccessMsg("Department added to the centralized case.");
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActionBusy(false);
    }
  };

  const handleCompleteWorkflowStep = async (e: FormEvent) => {
    e.preventDefault();
    if (!caseReference) return;
    setActionBusy(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const updated = await caseService.completeWorkflowStep(
        caseReference,
        handoffNotes.trim() || undefined
      );
      setStaffCase(updated);
      setHandoffNotes("");
      setSuccessMsg(
        updated.current_step_order
          ? `Step completed and handed off to ${updated.current_step_department_name || "next department"}.`
          : "Final workflow step completed. Case resolved!"
      );
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setActionBusy(false);
    }
  };

  const activeWorkflowStep: CaseWorkflowStep | undefined = staffCase?.workflow_steps?.find(
    (s) => s.status === "ACTIVE"
  );
  const canCompleteActiveStep = Boolean(
    activeWorkflowStep &&
      (user?.role === "ADMIN" ||
        user?.departments.some((d) => d.department_code === activeWorkflowStep.department_code))
  );

  const backPath =
    user?.role === "STUDENT"
      ? "/student/cases"
      : user
      ? getHomeRouteForRole(user.role)
      : "/login";

  return (
    <div>
      <div className="card-header">
        <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
          <Link to={backPath} className="btn btn-secondary btn-sm">
            <ArrowLeft size={15} /> Back
          </Link>
          <h1 style={{ margin: 0, fontSize: "1.35rem" }}>
            Case Details: <span className="mono">{caseReference}</span>
          </h1>
        </div>
      </div>

      <ErrorMessage message={error} />
      {successMsg && <div className="alert-success">{successMsg}</div>}
      {loading && <Loading label="Loading centralized case details..." />}

      {/* STUDENT VIEW */}
      {!loading && isStudent && studentCase && (
        <div>
          <section className="card">
            <div className="card-header">
              <div>
                <h2 style={{ margin: 0, fontSize: "1.15rem" }}>
                  {studentCase.primary_department_name}
                </h2>
                <div className="muted-text">
                  Category: <span className="mono">{studentCase.concern_category}</span>
                </div>
              </div>
              <div style={{ display: "flex", gap: "0.5rem" }}>
                <EmergencyBadge isEmergency={studentCase.is_emergency} />
                <UrgencyBadge urgency={studentCase.urgency} />
                <StatusBadge status={studentCase.status} />
              </div>
            </div>

            <p>
              <strong>Case Summary:</strong> {studentCase.case_summary}
            </p>
            <p>
              <strong>Original Concern:</strong> {studentCase.original_concern}
            </p>
            <p className="muted-text" style={{ marginBottom: 0 }}>
              Created: {new Date(studentCase.created_at).toLocaleString()} | Last Updated:{" "}
              {new Date(studentCase.updated_at).toLocaleString()}
            </p>
          </section>

          <section className="card">
            <h2 style={{ fontSize: "1.05rem", marginBottom: "0.65rem" }}>
              Participating Departments ({studentCase.participating_departments.length})
            </h2>
            <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
              {studentCase.participating_departments.map((d) => (
                <span key={d.id} className="badge badge-blue">
                  <Building2 size={12} /> {d.department_name}
                  {d.is_primary ? " (Primary)" : ""}
                </span>
              ))}
            </div>
          </section>

          {studentCase.workflow_steps && studentCase.workflow_steps.length > 0 && (
            <section className="card">
              <h2 style={{ fontSize: "1.05rem", marginBottom: "0.75rem" }}>
                Multi-Department Workflow Progress
              </h2>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                {studentCase.workflow_steps.map((step) => (
                  <div
                    key={step.id}
                    style={{
                      padding: "0.7rem 0.9rem",
                      borderRadius: "8px",
                      border: "1px solid var(--border-color)",
                      background:
                        step.status === "ACTIVE"
                          ? "#eef4ff"
                          : step.status === "COMPLETED"
                          ? "#f0fdf4"
                          : "var(--bg-muted)",
                    }}
                  >
                    <div className="card-header" style={{ marginBottom: "0.25rem" }}>
                      <strong>
                        Step {step.step_order}: {step.department_name} — {step.title}
                      </strong>
                      <span
                        className={`badge ${
                          step.status === "COMPLETED"
                            ? "badge-green"
                            : step.status === "ACTIVE"
                            ? "badge-blue"
                            : "badge-gray"
                        }`}
                      >
                        {step.status}
                      </span>
                    </div>
                    <div className="muted-text" style={{ fontSize: "0.86rem" }}>
                      {step.instructions}
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}

          <section className="card">
            <h2 style={{ fontSize: "1.05rem", marginBottom: "0.75rem" }}>
              Student-Visible Updates ({studentCase.updates.length})
            </h2>
            {studentCase.updates.length === 0 ? (
              <p className="muted-text">No student-visible updates recorded yet.</p>
            ) : (
              <div className="timeline">
                {studentCase.updates.map((act) => (
                  <div key={act.id} className="timeline-item">
                    <div
                      style={{
                        display: "flex",
                        gap: "0.5rem",
                        alignItems: "center",
                        flexWrap: "wrap",
                        marginBottom: "0.25rem",
                      }}
                    >
                      <span className="badge badge-blue">{act.update_type}</span>
                      {act.department_code && (
                        <span className="badge badge-gray">{act.department_code}</span>
                      )}
                      {act.new_status && (
                        <span className="badge badge-green">
                          {act.previous_status ? `${act.previous_status} → ` : ""}
                          {act.new_status}
                        </span>
                      )}
                      <span className="muted-text" style={{ fontSize: "0.8rem" }}>
                        {new Date(act.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div>{act.content}</div>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      )}

      {/* STAFF / COORDINATOR / ADMIN VIEW */}
      {!loading && !isStudent && staffCase && (
        <div>
          <section className="card">
            <div className="card-header">
              <div>
                <h2 style={{ margin: 0, fontSize: "1.15rem" }}>
                  {staffCase.primary_department_name} — {staffCase.student_name} (
                  <span className="mono">{staffCase.student_university_id}</span>)
                </h2>
                <div className="muted-text">
                  Category: <span className="mono">{staffCase.concern_category}</span> |
                  Assigned Professional:{" "}
                  <strong>{staffCase.assigned_professional_name || "Unassigned"}</strong>
                </div>
              </div>
              <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                <UrgencyBadge urgency={staffCase.urgency} />
                <StatusBadge status={staffCase.status} />
                {staffCase.requires_human_review && (
                  <span className="badge badge-red">Human Review</span>
                )}
                {staffCase.is_overdue && <span className="badge badge-red">OVERDUE</span>}
              </div>
            </div>

            <p>
              <strong>Case Summary:</strong> {staffCase.case_summary}
            </p>
            <p>
              <strong>Original Student Concern:</strong> {staffCase.original_concern}
            </p>
            <p className="muted-text" style={{ marginBottom: 0 }}>
              Created: {new Date(staffCase.created_at).toLocaleString()} | Due:{" "}
              {staffCase.due_at ? new Date(staffCase.due_at).toLocaleString() : "—"}
            </p>
          </section>

          {/* Complete Multi-Chat History Shared With Authorized Departments */}
          <section className="card">
            <div className="card-header" style={{ marginBottom: "0.75rem" }}>
              <div>
                <h2 style={{ margin: 0, fontSize: "1.08rem" }}>
                  Student Chat History &amp; Full Context (
                  {staffCase.student_chat_sessions.length}{" "}
                  {staffCase.student_chat_sessions.length === 1 ? "Session" : "Sessions"})
                </h2>
                <div className="muted-text" style={{ fontSize: "0.84rem" }}>
                  All chat sessions created by {staffCase.student_name} are visible here to authorized participating departments so the student does not have to repeat their story.
                </div>
              </div>
            </div>

            {staffCase.student_chat_sessions.length > 0 ? (
              <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
                {staffCase.student_chat_sessions.map((chatSess, idx) => (
                  <div
                    key={chatSess.id}
                    style={{
                      border: "1px solid var(--border-color)",
                      borderRadius: "var(--radius)",
                      padding: "0.9rem",
                      background: chatSess.is_originating_session ? "#f7faff" : "#fafbfd",
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        flexWrap: "wrap",
                        gap: "0.5rem",
                        marginBottom: "0.5rem",
                      }}
                    >
                      <div>
                        <strong>
                          Chat #{idx + 1}: {chatSess.title || "Untitled Chat Session"}
                        </strong>
                        {chatSess.latest_concern_summary && (
                          <div className="muted-text" style={{ fontSize: "0.82rem" }}>
                            Summary: {chatSess.latest_concern_summary}
                          </div>
                        )}
                      </div>
                      <div style={{ display: "flex", gap: "0.4rem", alignItems: "center" }}>
                        {chatSess.is_originating_session ? (
                          <span className="badge badge-blue">Case-Originating Chat</span>
                        ) : (
                          <span className="badge badge-gray">Additional Student Chat</span>
                        )}
                        <span className="muted-text" style={{ fontSize: "0.78rem" }}>
                          {new Date(chatSess.created_at).toLocaleString()}
                        </span>
                      </div>
                    </div>

                    {chatSess.messages.length === 0 ? (
                      <p className="muted-text" style={{ margin: 0, fontSize: "0.85rem" }}>
                        No messages in this session.
                      </p>
                    ) : (
                      <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
                        {chatSess.messages.map((m) => (
                          <div
                            key={m.id}
                            style={{
                              padding: "0.55rem 0.75rem",
                              borderRadius: "6px",
                              background:
                                m.sender_type === "STUDENT" ? "#eef4ff" : "#ffffff",
                              border: "1px solid var(--border-color)",
                              fontSize: "0.88rem",
                            }}
                          >
                            <div
                              style={{
                                display: "flex",
                                justifyContent: "space-between",
                                fontSize: "0.76rem",
                                color: "var(--text-muted)",
                                marginBottom: "0.2rem",
                              }}
                            >
                              <strong>
                                {m.sender_type === "STUDENT"
                                  ? `${staffCase.student_name} (Student)`
                                  : "Triage Assistant"}
                              </strong>
                              <span>{new Date(m.created_at).toLocaleString()}</span>
                            </div>
                            <div style={{ whiteSpace: "pre-wrap" }}>{m.content}</div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : staffCase.conversation_context ? (
              <pre
                style={{
                  background: "var(--bg-muted)",
                  padding: "0.75rem",
                  borderRadius: "6px",
                  whiteSpace: "pre-wrap",
                  fontSize: "0.85rem",
                  margin: 0,
                }}
              >
                {staffCase.conversation_context}
              </pre>
            ) : (
              <p className="muted-text" style={{ margin: 0 }}>
                No conversation history attached.
              </p>
            )}
          </section>

          {/* Multi-Department Workflow Pipeline & Handoff */}
          {staffCase.workflow_steps && staffCase.workflow_steps.length > 0 && (
            <section className="card">
              <div className="card-header" style={{ marginBottom: "0.75rem" }}>
                <h2 style={{ fontSize: "1.05rem", margin: 0 }}>
                  Multi-Department Workflow ({staffCase.workflow_steps.length} Steps)
                </h2>
                <div style={{ display: "flex", gap: "0.4rem" }}>
                  <EmergencyBadge isEmergency={staffCase.is_emergency} />
                  {activeWorkflowStep && (
                    <span className="badge badge-blue">
                      Active: Step {activeWorkflowStep.step_order} ({activeWorkflowStep.department_name})
                    </span>
                  )}
                </div>
              </div>

              <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem", marginBottom: "1rem" }}>
                {staffCase.workflow_steps.map((step) => (
                  <div
                    key={step.id}
                    style={{
                      padding: "0.75rem 0.9rem",
                      borderRadius: "8px",
                      border: "1px solid var(--border-color)",
                      background:
                        step.status === "ACTIVE"
                          ? "#eef4ff"
                          : step.status === "COMPLETED"
                          ? "#f0fdf4"
                          : "var(--bg-muted)",
                    }}
                  >
                    <div className="card-header" style={{ marginBottom: "0.25rem" }}>
                      <strong>
                        Step {step.step_order}: {step.department_name} ({step.department_code}) — {step.title}
                      </strong>
                      <span
                        className={`badge ${
                          step.status === "COMPLETED"
                            ? "badge-green"
                            : step.status === "ACTIVE"
                            ? "badge-blue"
                            : "badge-gray"
                        }`}
                      >
                        {step.status}
                      </span>
                    </div>
                    <div style={{ fontSize: "0.88rem" }}>{step.instructions}</div>
                    {step.handoff_notes && (
                      <div className="muted-text" style={{ fontSize: "0.84rem", marginTop: "0.35rem" }}>
                        <strong>Handoff Notes:</strong> {step.handoff_notes}
                      </div>
                    )}
                  </div>
                ))}
              </div>

              {activeWorkflowStep && canCompleteActiveStep && (
                <form onSubmit={handleCompleteWorkflowStep}>
                  <div className="form-group">
                    <label htmlFor="handoffNotes" className="form-label">
                      Complete Step {activeWorkflowStep.step_order} ({activeWorkflowStep.department_name}) &amp; Hand Off
                    </label>
                    <textarea
                      id="handoffNotes"
                      rows={2}
                      className="form-textarea"
                      placeholder="Optional notes for the next department..."
                      value={handoffNotes}
                      onChange={(e) => setHandoffNotes(e.target.value)}
                    />
                  </div>
                  <button type="submit" className="btn" disabled={actionBusy}>
                    <CheckCircle2 size={15} />
                    {actionBusy
                      ? "Completing Step..."
                      : staffCase.workflow_steps.some(
                          (s) => s.step_order > activeWorkflowStep.step_order
                        )
                      ? "Complete My Step & Send to Next Department"
                      : "Complete Final Step & Resolve Case"}
                  </button>
                </form>
              )}

              {activeWorkflowStep && !canCompleteActiveStep && (
                <div className="alert-info" style={{ marginBottom: 0 }}>
                  Waiting for <strong>{activeWorkflowStep.department_name}</strong> to complete Step{" "}
                  {activeWorkflowStep.step_order} before your department&apos;s turn begins.
                </div>
              )}
            </section>
          )}

          {/* Participating Departments & Staff */}
          <div className="grid-2">
            <section className="card">
              <h2 style={{ fontSize: "1.05rem", marginBottom: "0.65rem" }}>
                Participating Departments ({staffCase.participating_departments.length})
              </h2>
              {staffCase.participating_departments.map((d) => (
                <div
                  key={d.id}
                  style={{
                    padding: "0.45rem 0",
                    borderBottom: "1px solid var(--border-color)",
                  }}
                >
                  <strong>{d.department_name}</strong>{" "}
                  <span className="mono muted-text">({d.department_code})</span>{" "}
                  {d.is_primary && <span className="badge badge-blue">Primary</span>}
                  {d.reason && (
                    <div className="muted-text" style={{ fontSize: "0.83rem" }}>
                      {d.reason}
                    </div>
                  )}
                </div>
              ))}
            </section>

            <section className="card">
              <h2 style={{ fontSize: "1.05rem", marginBottom: "0.65rem" }}>
                Case Participants &amp; Assignments
              </h2>
              {staffCase.participants.length === 0 ? (
                <p className="muted-text">No individual staff participants assigned yet.</p>
              ) : (
                staffCase.participants.map((p) => (
                  <div
                    key={p.id}
                    style={{
                      padding: "0.45rem 0",
                      borderBottom: "1px solid var(--border-color)",
                      fontSize: "0.88rem",
                    }}
                  >
                    <strong>{p.user_full_name}</strong> ({p.department_code}) —{" "}
                    <span className="badge badge-gray">{p.role_in_case}</span>
                    <div className="mono muted-text" style={{ fontSize: "0.78rem" }}>
                      User ID: {p.user_id}
                    </div>
                  </div>
                ))
              )}
            </section>
          </div>

          {/* Actions Grid */}
          <div className="grid-2">
            {/* Add Update */}
            <section className="card">
              <h2 style={{ fontSize: "1.05rem", marginBottom: "0.75rem" }}>
                <MessageSquarePlus size={17} style={{ verticalAlign: "middle", marginRight: "0.35rem" }} />
                Add Case Update
              </h2>
              <form onSubmit={handleAddNote}>
                <div className="form-group">
                  <label htmlFor="noteVis" className="form-label">
                    Visibility Classification
                  </label>
                  <select
                    id="noteVis"
                    className="form-select"
                    value={noteVisibility}
                    onChange={(e) => setNoteVisibility(e.target.value as ActivityVisibility)}
                  >
                    <option value="SHARED_DEPARTMENTS">
                      SHARED_DEPARTMENTS (All participating departments)
                    </option>
                    <option value="INTERNAL_DEPARTMENT">
                      INTERNAL_DEPARTMENT (Private to my department)
                    </option>
                    <option value="STUDENT_VISIBLE">
                      STUDENT_VISIBLE (Visible to student &amp; departments)
                    </option>
                  </select>
                </div>
                <div className="form-group">
                  <label htmlFor="noteContent" className="form-label">
                    Update Content
                  </label>
                  <textarea
                    id="noteContent"
                    rows={3}
                    className="form-textarea"
                    value={noteContent}
                    onChange={(e) => setNoteContent(e.target.value)}
                    required
                  />
                </div>
                <button type="submit" className="btn btn-sm" disabled={actionBusy}>
                  Post Update
                </button>
              </form>
            </section>

            {/* Update Status */}
            <section className="card">
              <h2 style={{ fontSize: "1.05rem", marginBottom: "0.75rem" }}>
                <CheckCircle2 size={17} style={{ verticalAlign: "middle", marginRight: "0.35rem" }} />
                Update Case Status
              </h2>
              <form onSubmit={handleStatusUpdate}>
                <div className="form-group">
                  <label htmlFor="nextStatus" className="form-label">
                    New Status
                  </label>
                  <select
                    id="nextStatus"
                    className="form-select"
                    value={nextStatus}
                    onChange={(e) => setNextStatus(e.target.value as CaseStatus)}
                  >
                    {ACTIONABLE_STATUSES.map((st) => (
                      <option key={st} value={st}>
                        {st}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label htmlFor="statusVis" className="form-label">
                    Status Update Visibility
                  </label>
                  <select
                    id="statusVis"
                    className="form-select"
                    value={statusVisibility}
                    onChange={(e) => setStatusVisibility(e.target.value as ActivityVisibility)}
                  >
                    <option value="STUDENT_VISIBLE">STUDENT_VISIBLE</option>
                    <option value="SHARED_DEPARTMENTS">SHARED_DEPARTMENTS</option>
                  </select>
                </div>
                <div className="form-group">
                  <label htmlFor="statusNote" className="form-label">
                    Transition Note (Optional)
                  </label>
                  <input
                    id="statusNote"
                    type="text"
                    className="form-input"
                    value={statusNote}
                    onChange={(e) => setStatusNote(e.target.value)}
                    placeholder="Reason or progress note..."
                  />
                </div>
                <button type="submit" className="btn btn-sm" disabled={actionBusy}>
                  Update Status
                </button>
              </form>
            </section>

            {/* Assign Case */}
            <section className="card">
              <div className="card-header" style={{ marginBottom: "0.65rem" }}>
                <h2 style={{ margin: 0, fontSize: "1.05rem" }}>
                  <UserCheck size={17} style={{ verticalAlign: "middle", marginRight: "0.35rem" }} />
                  Assign Case
                </h2>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleAssignToMe}
                  disabled={actionBusy}
                >
                  Assign to Me
                </button>
              </div>
              <form onSubmit={handleAssign}>
                <div className="form-group">
                  <label htmlFor="assignUserId" className="form-label">
                    Staff User UUID
                  </label>
                  <input
                    id="assignUserId"
                    type="text"
                    className="form-input mono"
                    placeholder="Paste staff UUID (e.g. from /auth/me)"
                    value={assignUserId}
                    onChange={(e) => setAssignUserId(e.target.value)}
                    required
                  />
                  <span className="muted-text" style={{ fontSize: "0.78rem" }}>
                    Your User UUID: <span className="mono">{user?.id}</span>
                  </span>
                </div>
                <div className="form-group">
                  <label htmlFor="assignTask" className="form-label">
                    Task Description (Optional)
                  </label>
                  <input
                    id="assignTask"
                    type="text"
                    className="form-input"
                    value={assignTaskDesc}
                    onChange={(e) => setAssignTaskDesc(e.target.value)}
                    placeholder="e.g. Initial intake review"
                  />
                </div>
                <button type="submit" className="btn btn-sm" disabled={actionBusy}>
                  Assign Staff
                </button>
              </form>
            </section>

            {/* Add Participating Department */}
            <section className="card">
              <h2 style={{ fontSize: "1.05rem", marginBottom: "0.75rem" }}>
                <UserPlus size={17} style={{ verticalAlign: "middle", marginRight: "0.35rem" }} />
                Share Case with Another Department
              </h2>
              <form onSubmit={handleAddParticipant}>
                <div className="form-group">
                  <label htmlFor="shareDept" className="form-label">
                    Target Department
                  </label>
                  <select
                    id="shareDept"
                    className="form-select"
                    value={shareDeptCode}
                    onChange={(e) => setShareDeptCode(e.target.value)}
                  >
                    {departments.map((d) => (
                      <option key={d.id} value={d.code}>
                        {d.name} ({d.code})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label htmlFor="shareReason" className="form-label">
                    Reason for Multi-Department Sharing
                  </label>
                  <input
                    id="shareReason"
                    type="text"
                    className="form-input"
                    value={shareReason}
                    onChange={(e) => setShareReason(e.target.value)}
                    placeholder="e.g. Coordinate exam deferral without re-explaining"
                    required
                  />
                </div>
                <button type="submit" className="btn btn-sm" disabled={actionBusy}>
                  Add Department to Same Case
                </button>
              </form>
            </section>
          </div>

          {/* Activity Timeline */}
          <section className="card">
            <h2 style={{ fontSize: "1.05rem", marginBottom: "0.75rem" }}>
              Permitted Case Activity Timeline ({staffCase.activities.length})
            </h2>
            <div className="timeline">
              {staffCase.activities.map((act) => (
                <div key={act.id} className="timeline-item">
                  <div
                    style={{
                      display: "flex",
                      gap: "0.45rem",
                      alignItems: "center",
                      flexWrap: "wrap",
                      marginBottom: "0.25rem",
                    }}
                  >
                    <span className="badge badge-blue">{act.update_type}</span>
                    <span
                      className={`badge ${
                        act.visibility === "INTERNAL_DEPARTMENT"
                          ? "badge-amber"
                          : act.visibility === "STUDENT_VISIBLE"
                          ? "badge-green"
                          : "badge-gray"
                      }`}
                    >
                      {act.visibility}
                    </span>
                    {act.department_code && (
                      <span className="badge badge-gray">{act.department_code}</span>
                    )}
                    {act.staff_name && <strong>{act.staff_name}</strong>}
                    {act.new_status && (
                      <span className="badge badge-green">
                        {act.previous_status ? `${act.previous_status} → ` : ""}
                        {act.new_status}
                      </span>
                    )}
                    <span className="muted-text" style={{ fontSize: "0.8rem" }}>
                      {new Date(act.created_at).toLocaleString()}
                    </span>
                  </div>
                  <div>{act.content}</div>
                </div>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

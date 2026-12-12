import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Trash2,
} from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { ErrorMessage } from "../components/ErrorMessage";
import { Loading } from "../components/Loading";
import { EmergencyBadge, UrgencyBadge } from "../components/StatusBadge";
import { extractApiErrorMessage } from "../services/api";
import { caseService } from "../services/caseService";
import { chatService } from "../services/chatService";
import { triageService } from "../services/triageService";
import type { ChatMessage, ChatSession } from "../types/chat";
import type { SupportCaseStudentDetail } from "../types/supportCase";
import type { TriageAssessment } from "../types/triage";

export function Chat() {
  const [searchParams, setSearchParams] = useSearchParams();
  const activeSessionId = searchParams.get("sessionId");

  const [sessions, setSessions] = useState<ChatSession[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [linkedRefs, setLinkedRefs] = useState<string[]>([]);

  const [messageInput, setMessageInput] = useState("");
  const [updatedConcernText, setUpdatedConcernText] = useState("");
  const [additionalNotes, setAdditionalNotes] = useState("");

  const [assessment, setAssessment] = useState<TriageAssessment | null>(null);
  const [questionsAskedCount, setQuestionsAskedCount] = useState<number>(0);
  const [intakePhase, setIntakePhase] = useState<string>("GATHERING_INFO");
  const [selectedDeptCode, setSelectedDeptCode] = useState<string>("");
  const [showConfirmModal, setShowConfirmModal] = useState(false);
  const [createdCase, setCreatedCase] = useState<SupportCaseStudentDetail | null>(null);

  const [loadingSessions, setLoadingSessions] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [sending, setSending] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [submittingCase, setSubmittingCase] = useState(false);
  const [deletingSessionId, setDeletingSessionId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadSessions = useCallback(async () => {
    setLoadingSessions(true);
    try {
      const list = await chatService.listSessions();
      setSessions(list);
      if (!activeSessionId && list.length > 0) {
        setSearchParams({ sessionId: list[0].id }, { replace: true });
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoadingSessions(false);
    }
  }, [activeSessionId, setSearchParams]);

  useEffect(() => {
    void loadSessions();
  }, [loadSessions]);

  const loadSessionDetail = useCallback(async (sessionId: string) => {
    setLoadingMessages(true);
    setError(null);
    setAssessment(null);
    setSelectedDeptCode("");
    setShowConfirmModal(false);
    setCreatedCase(null);
    try {
      const detail = await chatService.getSession(sessionId);
      setMessages(detail.messages);
      setLinkedRefs(detail.linked_case_references);
      setQuestionsAskedCount(detail.questions_asked_count ?? 0);
      setIntakePhase(detail.intake_phase ?? "GATHERING_INFO");
      const lastStudentMsg = [...detail.messages]
        .reverse()
        .find((m) => m.sender_type === "STUDENT");
      if (detail.latest_triage) {
        setAssessment(detail.latest_triage);
        setUpdatedConcernText(detail.latest_triage.concern_text);
        setSelectedDeptCode(
          detail.latest_triage.recommendations[0]?.department_code ||
            detail.latest_triage.suggested_department_code
        );
      } else {
        setUpdatedConcernText(lastStudentMsg?.content || "");
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoadingMessages(false);
    }
  }, []);

  useEffect(() => {
    if (activeSessionId) {
      void loadSessionDetail(activeSessionId);
    } else {
      setMessages([]);
      setLinkedRefs([]);
    }
  }, [activeSessionId, loadSessionDetail]);

  const handleStartNewChat = async () => {
    setError(null);
    try {
      const created = await chatService.createSession();
      setSessions((prev) => [created, ...prev]);
      setSearchParams({ sessionId: created.id });
    } catch (err) {
      setError(extractApiErrorMessage(err));
    }
  };

  const handleDeleteSession = async (targetSessionId: string) => {
    if (
      !window.confirm(
        "Delete this chat session? Any already-submitted support cases will remain open."
      )
    ) {
      return;
    }
    setError(null);
    setDeletingSessionId(targetSessionId);
    try {
      await chatService.deleteSession(targetSessionId);
      const remaining = sessions.filter((s) => s.id !== targetSessionId);
      setSessions(remaining);
      if (activeSessionId === targetSessionId) {
        if (remaining.length > 0) {
          setSearchParams({ sessionId: remaining[0].id }, { replace: true });
        } else {
          setSearchParams({}, { replace: true });
          setMessages([]);
          setLinkedRefs([]);
          setAssessment(null);
          setSelectedDeptCode("");
          setUpdatedConcernText("");
        }
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setDeletingSessionId(null);
    }
  };

  const runTriage = async (sessionId: string, concernOverride?: string) => {
    setAnalyzing(true);
    try {
      const result = await triageService.analyzeConcern({
        session_id: sessionId,
        concern_text: concernOverride,
      });
      setAssessment(result);
      setUpdatedConcernText(result.concern_text);
      setSelectedDeptCode(
        result.recommendations[0]?.department_code || result.suggested_department_code
      );
      setShowConfirmModal(false);
      // Refresh session messages if concernOverride appended a message
      if (concernOverride) {
        const detail = await chatService.getSession(sessionId);
        setMessages(detail.messages);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setAnalyzing(false);
    }
  };

  const handleSendMessage = async (e: FormEvent) => {
    e.preventDefault();
    if (!messageInput.trim()) return;
    setError(null);
    setSending(true);

    try {
      let targetSessionId = activeSessionId;
      if (!targetSessionId) {
        const created = await chatService.createSession();
        setSessions((prev) => [created, ...prev]);
        setSearchParams({ sessionId: created.id });
        targetSessionId = created.id;
      }

      const exchange = await chatService.sendMessage(targetSessionId, messageInput.trim());
      setMessageInput("");

      setMessages((prev) => {
        const next = [...prev, exchange.student_message];
        if (exchange.assistant_message) next.push(exchange.assistant_message);
        return next;
      });
      setUpdatedConcernText(exchange.student_message.content);
      if (exchange.questions_asked_count !== undefined) {
        setQuestionsAskedCount(exchange.questions_asked_count);
      }
      if (exchange.intake_phase) {
        setIntakePhase(exchange.intake_phase);
      }

      if (exchange.latest_triage) {
        setAssessment(exchange.latest_triage);
        setUpdatedConcernText(exchange.latest_triage.concern_text);
        setSelectedDeptCode(
          exchange.latest_triage.recommendations[0]?.department_code ||
            exchange.latest_triage.suggested_department_code
        );
      }
      const updatedList = await chatService.listSessions();
      setSessions(updatedList);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSending(false);
    }
  };

  const handleUpdateConcernAndRetriage = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeSessionId || !updatedConcernText.trim()) return;
    setError(null);
    await runTriage(activeSessionId, updatedConcernText.trim());
  };

  const handleQuickConfirmAndSubmit = async () => {
    if (!activeSessionId) return;
    setSubmittingCase(true);
    setError(null);
    try {
      const created = await caseService.createSupportCase(activeSessionId, {
        confirm_submission: true,
        additional_notes: additionalNotes.trim() || undefined,
      });
      setCreatedCase(created);
      setIntakePhase("CASE_SUBMITTED");
      setLinkedRefs((prev) =>
        prev.includes(created.case_reference) ? prev : [...prev, created.case_reference]
      );
      const detail = await chatService.getSession(activeSessionId);
      if (detail.latest_triage) {
        setAssessment(detail.latest_triage);
      }
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmittingCase(false);
    }
  };

  const handleConfirmCreateCase = async () => {
    if (!activeSessionId || !assessment) return;
    setSubmittingCase(true);
    setError(null);
    try {
      const created = await caseService.createSupportCase(activeSessionId, {
        confirm_submission: true,
        triage_assessment_id: assessment.id,
        chosen_department_code: selectedDeptCode || assessment.suggested_department_code,
        additional_notes: additionalNotes.trim() || undefined,
      });
      setCreatedCase(created);
      setShowConfirmModal(false);
      setLinkedRefs((prev) =>
        prev.includes(created.case_reference) ? prev : [...prev, created.case_reference]
      );
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmittingCase(false);
    }
  };

  const selectedRecommendation = assessment?.recommendations.find(
    (r) => r.department_code === selectedDeptCode
  );

  return (
    <div>
      <div className="card-header">
        <div>
          <h1 style={{ marginBottom: "0.2rem", fontSize: "1.4rem" }}>
            Student Triage Chat
          </h1>
          <p className="muted-text" style={{ margin: 0 }}>
            Messages are processed exclusively through the FastAPI backend and its configured LLM adapter.
          </p>
        </div>
        <button type="button" className="btn" onClick={handleStartNewChat}>
          <MessageSquarePlus size={16} />
          Start New Chat
        </button>
      </div>

      <ErrorMessage message={error} />

      <div className="chat-layout">
        {/* Session History Sidebar */}
        <section className="card" style={{ padding: "0.9rem" }}>
          <h2 style={{ fontSize: "1rem", marginBottom: "0.65rem" }}>Chat History</h2>
          {loadingSessions ? (
            <Loading label="Loading sessions..." />
          ) : sessions.length === 0 ? (
            <p className="muted-text">No sessions yet. Start a new chat or send a message.</p>
          ) : (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.45rem" }}>
              {sessions.map((s) => (
                <div
                  key={s.id}
                  style={{ display: "flex", gap: "0.35rem", alignItems: "center" }}
                >
                  <button
                    type="button"
                    className={`btn btn-sm ${
                      s.id === activeSessionId ? "" : "btn-secondary"
                    }`}
                    style={{
                      flex: 1,
                      minWidth: 0,
                      justifyContent: "flex-start",
                      textAlign: "left",
                    }}
                    onClick={() => setSearchParams({ sessionId: s.id })}
                  >
                    <span
                      style={{
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {s.title || "Untitled Session"}
                    </span>
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    title="Delete chat session"
                    aria-label={`Delete ${s.title || "chat session"}`}
                    disabled={deletingSessionId === s.id}
                    onClick={() => void handleDeleteSession(s.id)}
                    style={{ color: "var(--danger-text)", flexShrink: 0 }}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Active Chat & Triage Panel */}
        <div>
          <section className="card">
            <div className="card-header" style={{ marginBottom: "0.75rem" }}>
              <div>
                <strong>Session ID:</strong>{" "}
                <span className="mono muted-text">
                  {activeSessionId || "New session will be created on send"}
                </span>
              </div>
              <div style={{ display: "flex", gap: "0.45rem", alignItems: "center", flexWrap: "wrap" }}>
                {linkedRefs.map((ref) => (
                  <Link key={ref} to={`/cases/${ref}`} className="badge badge-green">
                    Case: {ref}
                  </Link>
                ))}
                {activeSessionId && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    style={{ color: "var(--danger-text)" }}
                    disabled={deletingSessionId === activeSessionId}
                    onClick={() => void handleDeleteSession(activeSessionId)}
                  >
                    <Trash2 size={14} />
                    {deletingSessionId === activeSessionId ? "Deleting..." : "Delete Chat"}
                  </button>
                )}
              </div>
            </div>

            {loadingMessages ? (
              <Loading label="Loading conversation..." />
            ) : (
              <div className="chat-messages-box">
                {messages.length === 0 ? (
                  <p className="muted-text" style={{ margin: "auto" }}>
                    Describe what you need help with (mental wellbeing, academic deadlines, financial aid, housing, or accessibility).
                  </p>
                ) : (
                  messages.map((msg) => {
                    const isStudent = msg.sender_type === "STUDENT";
                    const meta = msg.metadata_json || {};
                    const isMock = Boolean(meta.is_mock);
                    const isFallback = Boolean(meta.is_fallback);
                    return (
                      <div
                        key={msg.id}
                        className={`chat-bubble ${isStudent ? "student" : "assistant"}`}
                      >
                        <div className="chat-bubble-meta">
                          <strong>{isStudent ? "You" : "Triage Assistant"}</strong>
                          {!isStudent && isMock && (
                            <span className="badge badge-amber">Mock LLM Provider</span>
                          )}
                          {!isStudent && isFallback && (
                            <span className="badge badge-red">Safe Fallback</span>
                          )}
                          {!isStudent && Boolean(meta.concern_category) && (
                            <span className="badge badge-blue">
                              {String(meta.concern_category)}
                            </span>
                          )}
                          {!isStudent && Boolean(meta.urgency) && (
                            <span className="badge badge-gray">
                              Urgency: {String(meta.urgency)}
                            </span>
                          )}
                          <span>{new Date(msg.created_at).toLocaleTimeString()}</span>
                        </div>
                        <div style={{ whiteSpace: "pre-wrap" }}>{msg.content}</div>
                      </div>
                    );
                  })
                )}
              </div>
            )}

            <form onSubmit={handleSendMessage} style={{ display: "flex", gap: "0.65rem" }}>
              <input
                type="text"
                className="form-input"
                placeholder="Describe your concern..."
                value={messageInput}
                onChange={(e) => setMessageInput(e.target.value)}
                disabled={sending || analyzing}
              />
              <button
                type="submit"
                className="btn"
                disabled={sending || analyzing || !messageInput.trim()}
              >
                <Send size={15} />
                {sending ? "Sending..." : "Send"}
              </button>
            </form>

            {(sending || analyzing) && (
              <Loading
                label={
                  sending
                    ? "Sending message to FastAPI..."
                    : "Running structured triage & generating recommendations..."
                }
              />
            )}

            {activeSessionId && messages.length > 0 && !assessment && !analyzing && (
              <div style={{ marginTop: "0.75rem", display: "flex", gap: "0.6rem", alignItems: "center", flexWrap: "wrap" }}>
                <span className="badge badge-gray">
                  Questions: {questionsAskedCount} / 5 ({intakePhase})
                </span>
                <button
                  type="button"
                  className="btn btn-sm"
                  disabled={submittingCase}
                  onClick={() => void handleQuickConfirmAndSubmit()}
                >
                  <CheckCircle2 size={15} />
                  {submittingCase ? "Submitting..." : "Confirm & Submit with Current Info"}
                </button>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => void runTriage(activeSessionId)}
                >
                  <Bot size={15} />
                  Preview Routing Plan
                </button>
              </div>
            )}
          </section>

          {/* Triage Assessment & Recommendations */}
          {assessment && (
            <section className="card">
              <div className="card-header">
                <h2 style={{ margin: 0, fontSize: "1.15rem" }}>
                  Triage Assessment &amp; Recommendations
                </h2>
                <div style={{ display: "flex", gap: "0.45rem", flexWrap: "wrap" }}>
                  {assessment.llm_provider === "mock" && (
                    <span className="badge badge-amber">Provider: mock</span>
                  )}
                  {assessment.is_fallback && (
                    <span className="badge badge-red">Fallback Routing</span>
                  )}
                  <span className="badge badge-blue">{assessment.concern_category}</span>
                  <UrgencyBadge urgency={assessment.urgency} />
                  <EmergencyBadge isEmergency={assessment.is_emergency} />
                  {assessment.requires_human_review && (
                    <span className="badge badge-red">
                      <AlertTriangle size={12} /> Human Review Flagged
                    </span>
                  )}
                </div>
              </div>

              {assessment.is_emergency && (
                <div className="alert-error" style={{ marginBottom: "0.85rem" }}>
                  <strong>EMERGENCY PRIORITY:</strong>{" "}
                  {assessment.emergency_reason ||
                    "This concern has been flagged as an emergency and pushed to the top of department queues."}
                </div>
              )}

              <div className="alert-info">
                <div>
                  <strong>Case Summary:</strong> {assessment.case_summary}
                </div>
                <div style={{ marginTop: "0.35rem" }}>
                  <strong>Recommended Department:</strong>{" "}
                  <span className="mono">{assessment.suggested_department_code}</span> —{" "}
                  {assessment.recommendation_reason}
                </div>
                {assessment.workflow_steps && assessment.workflow_steps.length > 0 && (
                  <div style={{ marginTop: "0.55rem" }}>
                    <strong>Planned Multi-Department Workflow:</strong>
                    <ol style={{ margin: "0.35rem 0 0 1.25rem", padding: 0 }}>
                      {assessment.workflow_steps.map((step) => (
                        <li key={step.step_order} style={{ marginBottom: "0.25rem" }}>
                          <strong>Step {step.step_order} ({step.department_code}):</strong>{" "}
                          {step.title} — <span className="muted-text">{step.instructions}</span>
                        </li>
                      ))}
                    </ol>
                  </div>
                )}
              </div>

              {/* Update concern without creating a new session */}
              <form onSubmit={handleUpdateConcernAndRetriage} style={{ marginBottom: "1.25rem" }}>
                <div className="form-group">
                  <label htmlFor="updateConcern" className="form-label">
                    Update Your Concern &amp; Request Fresh Recommendations (Same Session)
                  </label>
                  <textarea
                    id="updateConcern"
                    rows={2}
                    className="form-textarea"
                    value={updatedConcernText}
                    onChange={(e) => setUpdatedConcernText(e.target.value)}
                  />
                </div>
                <button
                  type="submit"
                  className="btn btn-secondary btn-sm"
                  disabled={analyzing || !updatedConcernText.trim()}
                >
                  <RefreshCw size={14} />
                  Update Concern &amp; Refresh Recommendations
                </button>
              </form>

              {/* Support Recommendation Cards */}
              <h3 style={{ fontSize: "1rem", marginBottom: "0.75rem" }}>
                Available Support Options (Select One to Confirm Request)
              </h3>
              <div className="grid-2" style={{ marginBottom: "1.25rem" }}>
                {assessment.recommendations.map((rec) => {
                  const isSelected = selectedDeptCode === rec.department_code;
                  return (
                    <div
                      key={`${rec.department_code}-${rec.service_name}`}
                      className={`recommendation-card${isSelected ? " selected" : ""}`}
                    >
                      <div className="card-header" style={{ marginBottom: "0.5rem" }}>
                        <div>
                          <div style={{ fontWeight: 700 }}>{rec.department_name}</div>
                          <div className="muted-text" style={{ fontSize: "0.84rem" }}>
                            Service: <strong>{rec.service_name}</strong>
                          </div>
                        </div>
                        {rec.is_primary ? (
                          <span className="badge badge-blue">Primary Match</span>
                        ) : (
                          <span className="badge badge-gray">Coordinated Option</span>
                        )}
                      </div>

                      <p style={{ fontSize: "0.88rem", margin: "0.4rem 0" }}>
                        <strong>Reason:</strong> {rec.recommendation_reason}
                      </p>
                      <p style={{ fontSize: "0.88rem", margin: "0.4rem 0" }}>
                        <strong>Eligibility:</strong> {rec.eligibility_info}
                      </p>
                      <p style={{ fontSize: "0.88rem", margin: "0.4rem 0" }}>
                        <strong>Estimated Waiting Time:</strong> {rec.estimated_waiting_time}
                      </p>
                      {rec.next_steps.length > 0 && (
                        <div style={{ fontSize: "0.86rem", marginTop: "0.45rem" }}>
                          <strong>Next Steps:</strong>
                          <ul style={{ margin: "0.25rem 0 0.65rem 1.2rem", padding: 0 }}>
                            {rec.next_steps.map((step) => (
                              <li key={step}>{step}</li>
                            ))}
                          </ul>
                        </div>
                      )}

                      <button
                        type="button"
                        className={`btn btn-sm ${isSelected ? "" : "btn-secondary"}`}
                        onClick={() => {
                          setSelectedDeptCode(rec.department_code);
                          setShowConfirmModal(true);
                        }}
                      >
                        {isSelected ? "Selected — Review & Confirm" : "Choose This Option"}
                      </button>
                    </div>
                  );
                })}
              </div>

              {/* Explicit Confirmation Step Before Creating Case */}
              {showConfirmModal && selectedDeptCode && !createdCase && (
                <div
                  className="card"
                  style={{
                    borderColor: "var(--primary-blue)",
                    background: "#f7faff",
                    marginBottom: 0,
                  }}
                >
                  <h3 style={{ fontSize: "1.05rem", marginBottom: "0.5rem" }}>
                    Confirm Centralized Support Request
                  </h3>
                  <p style={{ margin: "0 0 0.75rem" }}>
                    Selected Department:{" "}
                    <strong>
                      {selectedRecommendation?.department_name || selectedDeptCode}
                    </strong>{" "}
                    (<span className="mono">{selectedDeptCode}</span>)
                  </p>
                  <div className="form-group">
                    <label htmlFor="additionalNotes" className="form-label">
                      Additional Notes for Support Staff (Optional)
                    </label>
                    <textarea
                      id="additionalNotes"
                      rows={2}
                      className="form-textarea"
                      placeholder="Any extra context you want attached to your single centralized case..."
                      value={additionalNotes}
                      onChange={(e) => setAdditionalNotes(e.target.value)}
                    />
                  </div>
                  <div style={{ display: "flex", gap: "0.65rem", flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="btn"
                      onClick={handleConfirmCreateCase}
                      disabled={submittingCase}
                    >
                      <CheckCircle2 size={16} />
                      {submittingCase
                        ? "Submitting Support Case..."
                        : "Confirm & Submit Support Request"}
                    </button>
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => setShowConfirmModal(false)}
                      disabled={submittingCase}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              {/* Created Case Confirmation */}
              {createdCase && (
                <div className="alert-success" style={{ marginTop: "1rem", marginBottom: 0 }}>
                  <div style={{ fontWeight: 700, marginBottom: "0.3rem" }}>
                    Support Case Created Successfully!
                  </div>
                  <div>
                    Unique Case Reference:{" "}
                    <strong className="mono">{createdCase.case_reference}</strong> | Primary
                    Department: <strong>{createdCase.primary_department_name}</strong> | Status:{" "}
                    <strong>{createdCase.status}</strong>
                  </div>
                  <div style={{ marginTop: "0.65rem" }}>
                    <Link
                      to={`/cases/${createdCase.case_reference}`}
                      className="btn btn-sm"
                    >
                      Open Case Details ({createdCase.case_reference})
                    </Link>
                  </div>
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}

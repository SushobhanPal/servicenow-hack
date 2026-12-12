import { useEffect, useState } from "react";
import { ArrowRight, FolderKanban } from "lucide-react";
import { Link } from "react-router-dom";
import { ErrorMessage } from "../components/ErrorMessage";
import { Loading } from "../components/Loading";
import { EmergencyBadge, StatusBadge, UrgencyBadge } from "../components/StatusBadge";
import { extractApiErrorMessage } from "../services/api";
import { caseService } from "../services/caseService";
import type { SupportCaseStudent } from "../types/supportCase";

export function MyCases() {
  const [cases, setCases] = useState<SupportCaseStudent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    const loadCases = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await caseService.listStudentCases();
        if (active) setCases(data);
      } catch (err) {
        if (active) setError(extractApiErrorMessage(err));
      } finally {
        if (active) setLoading(false);
      }
    };
    void loadCases();
    return () => {
      active = false;
    };
  }, []);

  return (
    <div>
      <div className="card-header">
        <div>
          <h1 style={{ marginBottom: "0.2rem", fontSize: "1.4rem" }}>
            <FolderKanban size={22} style={{ verticalAlign: "middle", marginRight: "0.4rem" }} />
            My Support Cases
          </h1>
          <p className="muted-text" style={{ margin: 0 }}>
            Only your own submitted centralized support cases are returned by the backend.
          </p>
        </div>
        <Link to="/student/chat" className="btn">
          Start New Triage Chat
        </Link>
      </div>

      <ErrorMessage message={error} />
      {loading && <Loading label="Loading your support cases..." />}

      {!loading && (
        <div className="card">
          {cases.length === 0 ? (
            <p className="muted-text">
              You have not submitted any support cases yet.
            </p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Case Reference</th>
                    <th>Primary Department</th>
                    <th>Workflow Progress</th>
                    <th>Urgency</th>
                    <th>Status</th>
                    <th>Summary</th>
                    <th>Created</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {cases.map((c) => (
                    <tr key={c.id}>
                      <td className="mono">
                        <strong>{c.case_reference}</strong>
                        <div>
                          <EmergencyBadge isEmergency={c.is_emergency} />
                        </div>
                      </td>
                      <td>{c.primary_department_name}</td>
                      <td>
                        {c.total_workflow_steps ? (
                          c.current_step_order ? (
                            <span className="badge badge-blue">
                              Step {c.current_step_order}/{c.total_workflow_steps}:{" "}
                              {c.current_step_department_name || "In Progress"}
                            </span>
                          ) : (
                            <span className="badge badge-green">All Steps Completed</span>
                          )
                        ) : (
                          <span className="badge badge-gray">{c.concern_category}</span>
                        )}
                      </td>
                      <td>
                        <UrgencyBadge urgency={c.urgency} />
                      </td>
                      <td>
                        <StatusBadge status={c.status} />
                      </td>
                      <td style={{ maxWidth: "280px" }}>{c.case_summary}</td>
                      <td className="muted-text" style={{ whiteSpace: "nowrap" }}>
                        {new Date(c.created_at).toLocaleDateString()}
                      </td>
                      <td>
                        <Link
                          to={`/cases/${c.case_reference}`}
                          className="btn btn-secondary btn-sm"
                        >
                          Details <ArrowRight size={14} />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

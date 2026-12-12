import type { CaseStatus } from "../types/supportCase";
import type { UrgencyLevel } from "../types/triage";

export function StatusBadge({ status }: { status: CaseStatus }) {
  const clsMap: Record<CaseStatus, string> = {
    NEW: "badge-blue",
    TRIAGED: "badge-blue",
    AWAITING_REVIEW: "badge-amber",
    ASSIGNED: "badge-blue",
    IN_PROGRESS: "badge-amber",
    WAITING_FOR_STUDENT: "badge-amber",
    RESOLVED: "badge-green",
    CLOSED: "badge-gray",
  };
  return <span className={`badge ${clsMap[status] || "badge-gray"}`}>{status}</span>;
}

export function UrgencyBadge({ urgency }: { urgency: UrgencyLevel }) {
  const clsMap: Record<UrgencyLevel, string> = {
    LOW: "badge-green",
    MEDIUM: "badge-amber",
    HIGH: "badge-red",
  };
  return <span className={`badge ${clsMap[urgency] || "badge-gray"}`}>{urgency}</span>;
}

export function EmergencyBadge({ isEmergency }: { isEmergency?: boolean }) {
  if (!isEmergency) return null;
  return (
    <span
      className="badge badge-red"
      style={{ fontWeight: 700, letterSpacing: "0.03em" }}
    >
      EMERGENCY
    </span>
  );
}

export function WorkflowTurnBadge({
  myStatus,
  currentStepOrder,
  currentStepDeptName,
  totalSteps,
}: {
  myStatus?: "YOUR_TURN" | "PENDING_PREVIOUS" | "COMPLETED" | null;
  currentStepOrder?: number | null;
  currentStepDeptName?: string | null;
  totalSteps?: number;
}) {
  if (!totalSteps) return <span className="muted-text">—</span>;
  if (myStatus === "YOUR_TURN") {
    return (
      <span className="badge badge-blue">
        Your Turn (Step {currentStepOrder ?? 1}/{totalSteps})
      </span>
    );
  }
  if (myStatus === "PENDING_PREVIOUS") {
    return (
      <span className="badge badge-amber">
        Pending at {currentStepDeptName || `Step ${currentStepOrder ?? 1}`}
      </span>
    );
  }
  if (myStatus === "COMPLETED") {
    return <span className="badge badge-green">Your Step Done</span>;
  }
  if (currentStepOrder && currentStepDeptName) {
    return (
      <span className="badge badge-gray">
        Step {currentStepOrder}/{totalSteps}: {currentStepDeptName}
      </span>
    );
  }
  return <span className="badge badge-green">Workflow Complete</span>;
}

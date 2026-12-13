import {
  Building2,
  FolderKanban,
  LayoutDashboard,
  MessageSquare,
  ShieldCheck,
  Users,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function Sidebar() {
  const { user } = useAuth();
  if (!user) return null;

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `sidebar-link${isActive ? " active" : ""}`;

  return (
    <aside className="sidebar" aria-label="Primary Navigation">
      {user.role === "STUDENT" && (
        <>
          <div className="sidebar-section-title">Student Portal</div>
          <NavLink to="/student/dashboard" className={linkClass}>
            <LayoutDashboard size={17} />
            Dashboard
          </NavLink>
          <NavLink to="/student/chat" className={linkClass}>
            <MessageSquare size={17} />
            Triage Chat
          </NavLink>
          <NavLink to="/student/cases" className={linkClass}>
            <FolderKanban size={17} />
            My Support Cases
          </NavLink>
        </>
      )}

      {user.role === "DEPARTMENT_STAFF" && (
        <>
          <div className="sidebar-section-title">Department Staff</div>
          <NavLink to="/department/dashboard" className={linkClass}>
            <Building2 size={17} />
            Department Cases
          </NavLink>
        </>
      )}

      {user.role === "ADMIN" && (
        <>
          <div className="sidebar-section-title">Administration</div>
          <NavLink to="/admin/dashboard" className={linkClass}>
            <ShieldCheck size={17} />
            Admin &amp; Staff
          </NavLink>
          <NavLink to="/admin/cases" className={linkClass}>
            <Users size={17} />
            All Support Cases
          </NavLink>
          <NavLink to="/department/dashboard" className={linkClass}>
            <Building2 size={17} />
            Department View
          </NavLink>
        </>
      )}

      <div className="sidebar-help">
        <div className="help-icon">?</div>
        <strong>Confidential Routing</strong>
        <p>
          Concerns are shared only with authorized departments involved in your
          support workflow.
        </p>
      </div>
    </aside>
  );
}

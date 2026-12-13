import { LogOut } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";

export function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <header className="navbar">
      <div className="navbar-brand">
        <div className="brand-logo" aria-hidden="true">
          SC
        </div>
        <div>
          <span className="navbar-brand-title">Student Connect</span>
          <span className="navbar-brand-sub">
            Campus Triage &amp; Multi-Department Routing
          </span>
        </div>
      </div>

      {user && (
        <div className="navbar-user">
          <span className="navbar-user-name">
            <strong>{user.full_name}</strong> ({user.university_id})
          </span>
          <span
            className="badge"
            style={{
              background: "rgba(255, 255, 255, 0.16)",
              color: "#ffffff",
              borderColor: "rgba(255, 255, 255, 0.25)",
            }}
          >
            {user.role}
          </span>
          <button
            type="button"
            className="logout-button"
            onClick={handleLogout}
          >
            <LogOut size={14} />
            Logout
          </button>
        </div>
      )}
    </header>
  );
}

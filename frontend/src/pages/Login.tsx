import { FormEvent, useEffect, useState } from "react";
import { Building2, Eye, EyeOff, GraduationCap, LogIn, ShieldCheck } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ErrorMessage } from "../components/ErrorMessage";
import { getHomeRouteForRole, useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/api";
import type { UserRole } from "../types/auth";

interface LoginLocationState {
  registeredEmail?: string;
  registrationSuccess?: string;
}

interface LoginProps {
  portalRole?: UserRole;
}

const PORTAL_META: Record<
  UserRole,
  {
    title: string;
    subtitle: string;
    identifierLabel: string;
    placeholder: string;
    path: string;
  }
> = {
  STUDENT: {
    title: "Student Login",
    subtitle: "Sign in with your university email address or Student ID.",
    identifierLabel: "Student Email or Student ID",
    placeholder: "name@university.edu",
    path: "/login/student",
  },
  DEPARTMENT_STAFF: {
    title: "Department Staff Login",
    subtitle: "Sign in with your assigned department staff Login ID or email.",
    identifierLabel: "Staff Login ID or Email",
    placeholder: "staff-id or email",
    path: "/login/staff",
  },
  ADMIN: {
    title: "Admin Login",
    subtitle: "Sign in with your administrator Login ID or email.",
    identifierLabel: "Admin Login ID or Email",
    placeholder: "admin-id or email",
    path: "/login/admin",
  },
};

export function Login({ portalRole = "STUDENT" }: LoginProps) {
  const { login, isAuthenticated, user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const state = (location.state as LoginLocationState | null) || null;

  const meta = PORTAL_META[portalRole];

  const [identifier, setIdentifier] = useState(
    portalRole === "STUDENT" ? state?.registeredEmail || "" : ""
  );
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setError(null);
    setPassword("");
    if (portalRole !== "STUDENT") {
      setIdentifier("");
    }
  }, [portalRole]);

  useEffect(() => {
    if (isAuthenticated && user) {
      navigate(getHomeRouteForRole(user.role), { replace: true });
    }
  }, [isAuthenticated, user, navigate]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!identifier.trim() || !password) {
      setError("Please enter your login ID/email and password.");
      return;
    }

    setSubmitting(true);
    try {
      const loggedInUser = await login({
        identifier: identifier.trim(),
        password,
        expected_role: portalRole,
      });
      navigate(getHomeRouteForRole(loggedInUser.role), { replace: true });
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-wrapper">
      <div className="login-decoration decoration-one" />
      <div className="login-decoration decoration-two" />

      <div className="login-layout">
        <div className="login-intro">
          <div className="logo-mark">SC</div>
          <div className="intro-label">University Student Support</div>
          <h1>One place for every student concern.</h1>
          <p className="intro-description">
            Share what you&apos;re going through once. Our empathetic intake
            assistant and routing agent connect the right university departments
            in a single, trackable workflow.
          </p>
          <div className="intro-points">
            <div>
              <span>✓</span> Empathetic guided intake without repeating your story
            </div>
            <div>
              <span>✓</span> Immediate priority escalation for emergencies
            </div>
            <div>
              <span>✓</span> Live multi-department workflow tracking
            </div>
          </div>
        </div>

        <div className="login-card">
          {/* Three Separated Role Entry Points */}
          <nav aria-label="Login Portals" className="login-tabs">
            <Link
              to="/login/student"
              className={`login-tab${portalRole === "STUDENT" ? " selected" : ""}`}
            >
              <GraduationCap size={14} /> Student
            </Link>
            <Link
              to="/login/staff"
              className={`login-tab${portalRole === "DEPARTMENT_STAFF" ? " selected" : ""}`}
            >
              <Building2 size={14} /> Staff
            </Link>
            <Link
              to="/login/admin"
              className={`login-tab${portalRole === "ADMIN" ? " selected" : ""}`}
            >
              <ShieldCheck size={14} /> Admin
            </Link>
          </nav>

          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", marginBottom: "0.4rem" }}>
            <ShieldCheck size={24} color="#17638f" />
            <h1 style={{ margin: 0, fontSize: "1.45rem" }}>{meta.title}</h1>
          </div>
        <p className="muted-text" style={{ marginBottom: "1.2rem" }}>
          {meta.subtitle}
        </p>

        {portalRole === "STUDENT" && state?.registrationSuccess && (
          <div className="alert-success">{state.registrationSuccess}</div>
        )}

        <ErrorMessage message={error} />

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="identifier" className="form-label">
              {meta.identifierLabel}
            </label>
            <input
              id="identifier"
              type="text"
              className="form-input"
              placeholder={meta.placeholder}
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              required
              autoComplete="username"
            />
          </div>

          <div className="form-group">
            <label htmlFor="password" className="form-label">
              Password
            </label>
            <div className="password-input-wrap">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                className="form-input"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                autoComplete="current-password"
              />
              <button
                type="button"
                className="password-toggle-btn"
                aria-label={showPassword ? "Hide password" : "Show password"}
                onClick={() => setShowPassword((prev) => !prev)}
              >
                {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="btn"
            style={{ width: "100%", marginTop: "0.25rem" }}
            disabled={submitting}
          >
            <LogIn size={16} />
            {submitting ? "Signing in..." : `Sign In as ${meta.title.replace(" Login", "")}`}
          </button>
        </form>

        {/* Only Student Registration is publicly available */}
        {portalRole === "STUDENT" && (
          <div className="auth-footer-link">
            New student? <Link to="/signup">Create a Student Account (Sign Up)</Link>
          </div>
        )}
        </div>
      </div>
    </div>
  );
}

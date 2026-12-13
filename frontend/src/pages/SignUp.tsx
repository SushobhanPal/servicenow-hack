import { FormEvent, useEffect, useState } from "react";
import { Eye, EyeOff, ShieldCheck, UserPlus } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { ErrorMessage } from "../components/ErrorMessage";
import { getHomeRouteForRole, useAuth } from "../context/AuthContext";
import { extractApiErrorMessage } from "../services/api";
import { authService } from "../services/authService";

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function SignUp() {
  const { isAuthenticated, user } = useAuth();
  const navigate = useNavigate();

  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [studentId, setStudentId] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  useEffect(() => {
    if (isAuthenticated && user) {
      navigate(getHomeRouteForRole(user.role), { replace: true });
    }
  }, [isAuthenticated, user, navigate]);

  const validateForm = (): string | null => {
    if (fullName.trim().length < 2) {
      return "Full Name must be at least 2 characters.";
    }
    if (!EMAIL_REGEX.test(email.trim())) {
      return "Please enter a valid email address.";
    }
    if (studentId.trim().length < 2) {
      return "Student ID must be at least 2 characters.";
    }
    if (password.length < 8) {
      return "Password must be at least 8 characters long.";
    }
    if (password !== confirmPassword) {
      return "Password and Confirm Password do not match.";
    }
    return null;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);

    const validationError = validateForm();
    if (validationError) {
      setError(validationError);
      return;
    }

    setSubmitting(true);
    try {
      const registeredUser = await authService.register({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        student_id: studentId.trim(),
        password,
        confirm_password: confirmPassword,
      });
      setSuccessMsg(
        `Account created for ${registeredUser.full_name} (${registeredUser.email}). Redirecting to Login...`
      );
      navigate("/login", {
        replace: true,
        state: {
          registeredEmail: registeredUser.email,
          registrationSuccess: "Registration successful! Sign in with your registered email and password.",
        },
      });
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
          <div className="intro-label">Student Registration</div>
          <h1>Get support tailored to your needs.</h1>
          <p className="intro-description">
            Create your Student Connect account to chat confidentially, get
            guided to the right campus departments, and track every step.
          </p>
          <div className="intro-points">
            <div>
              <span>✓</span> Private &amp; secure university account
            </div>
            <div>
              <span>✓</span> Multi-department coordination in one case
            </div>
            <div>
              <span>✓</span> Real-time status &amp; workflow updates
            </div>
          </div>
        </div>

        <div className="login-card">
          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem", marginBottom: "0.5rem" }}>
            <ShieldCheck size={24} color="#17638f" />
            <h1 style={{ margin: 0, fontSize: "1.45rem" }}>
              Student Sign Up
            </h1>
        </div>
        <p className="muted-text" style={{ marginBottom: "1.25rem" }}>
          Create your university student support account.
        </p>

        <ErrorMessage message={error} />
        {successMsg && <div className="alert-success">{successMsg}</div>}

        <form onSubmit={handleSubmit} noValidate>
          <div className="form-group">
            <label htmlFor="fullName" className="form-label">
              Full Name
            </label>
            <input
              id="fullName"
              type="text"
              className="form-input"
              placeholder="Enter your full name"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              required
              autoComplete="name"
            />
          </div>

          <div className="form-group">
            <label htmlFor="email" className="form-label">
              Email Address
            </label>
            <input
              id="email"
              type="email"
              className="form-input"
              placeholder="name@university.edu"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
            />
          </div>

          <div className="form-group">
            <label htmlFor="studentId" className="form-label">
              Student ID
            </label>
            <input
              id="studentId"
              type="text"
              className="form-input"
              placeholder="Enter your university Student ID"
              value={studentId}
              onChange={(e) => setStudentId(e.target.value)}
              required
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
                placeholder="At least 8 characters"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                autoComplete="new-password"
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

          <div className="form-group">
            <label htmlFor="confirmPassword" className="form-label">
              Confirm Password
            </label>
            <div className="password-input-wrap">
              <input
                id="confirmPassword"
                type={showConfirmPassword ? "text" : "password"}
                className="form-input"
                placeholder="Re-enter your password"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                required
                minLength={8}
                autoComplete="new-password"
              />
              <button
                type="button"
                className="password-toggle-btn"
                aria-label={
                  showConfirmPassword ? "Hide confirm password" : "Show confirm password"
                }
                onClick={() => setShowConfirmPassword((prev) => !prev)}
              >
                {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="btn"
            style={{ width: "100%", marginTop: "0.25rem" }}
            disabled={submitting}
          >
            <UserPlus size={16} />
            {submitting ? "Creating Account..." : "Create Student Account"}
          </button>
        </form>

        <div className="auth-footer-link">
          Already have an account? <Link to="/login">Sign In</Link>
        </div>
        </div>
      </div>
    </div>
  );
}

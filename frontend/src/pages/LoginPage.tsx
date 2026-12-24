import { useState, type FormEvent } from "react";
import { AlertCircle, Eye, EyeOff, Loader2 } from "lucide-react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { AuthSplitLayout } from "../components/layout/AuthSplitLayout";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/api";

function toFriendlyLoginError(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 0) {
      return "We couldn't connect right now. Please check your connection and try again.";
    }
    if (err.status === 401 || err.status === 422) {
      return "That email or password didn't match our records. Please double-check and try again.";
    }
    return "Unable to sign in right now. Please try again in a moment.";
  }
  return "Unable to sign in right now. Please try again in a moment.";
}

export function LoginPage() {
  const { login, sessionNotice, clearSessionNotice } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const fromPath = (location.state as { from?: string } | null)?.from || "/";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    clearSessionNotice();

    const trimmedEmail = email.trim();
    if (!trimmedEmail || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmedEmail)) {
      setError("Please enter a valid email address.");
      return;
    }
    if (!password) {
      setError("Please enter your password.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await login({ email: trimmedEmail, password });
      navigate(fromPath, { replace: true });
    } catch (err) {
      setError(toFriendlyLoginError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthSplitLayout>
      <div>
        <h1 className="text-3xl font-bold tracking-tight text-[#F47745] sm:text-[2.25rem]">
          Hungry? Sign in
        </h1>
        <p className="mt-2.5 text-sm leading-relaxed text-[#777777]">
          Sign in to discover your favourite restaurants, track your delivery and enjoy delicious meals.
        </p>

        {sessionNotice && (
          <div className="mt-5 flex items-center gap-2 rounded-xl border border-amber-200 bg-[#FFF8F0] px-3.5 py-2.5 text-xs font-medium text-[#9A3412]">
            <AlertCircle className="h-4 w-4 shrink-0 text-[#E96A32]" />
            <span>Your session ended. Please sign in to continue ordering.</span>
          </div>
        )}

        {error && (
          <div
            role="alert"
            data-testid="login-error"
            className="mt-5 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
          >
            <AlertCircle className="h-4 w-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={(e) => void handleSubmit(e)} noValidate className="mt-7 space-y-5">
          <div>
            <label htmlFor="login-email" className="block text-sm font-semibold text-[#252525]">
              Email address
            </label>
            <input
              id="login-email"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="Enter your email"
              className="mt-1.5 h-12 w-full rounded-xl border border-[#D4D4D8] bg-[#FFFDFB] px-4 text-sm text-[#252525] placeholder:text-[#A3A3A3] transition focus:border-[#F47745] focus:bg-white focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none"
            />
          </div>

          <div>
            <label htmlFor="login-password" className="block text-sm font-semibold text-[#252525]">
              Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="login-password"
                type={showPassword ? "text" : "password"}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Enter your password"
                className="h-12 w-full rounded-xl border border-[#D4D4D8] bg-[#FFFDFB] pl-4 pr-12 text-sm text-[#252525] placeholder:text-[#A3A3A3] transition focus:border-[#F47745] focus:bg-white focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none"
              />
              <button
                type="button"
                data-testid="toggle-password-visibility"
                aria-label={showPassword ? "Hide password" : "Show password"}
                onClick={() => setShowPassword((prev) => !prev)}
                className="absolute inset-y-0 right-0 flex items-center px-3.5 text-[#777777] transition hover:text-[#252525]"
              >
                {showPassword ? <EyeOff className="h-4.5 w-4.5" /> : <Eye className="h-4.5 w-4.5" />}
              </button>
            </div>
          </div>

          <div className="flex items-center justify-end pt-0.5">
            <Link
              to="/forgot-password"
              data-testid="forgot-password-link"
              className="text-xs font-medium text-[#777777] transition hover:text-[#E96A32] hover:underline"
            >
              Forgot password?
            </Link>
          </div>

          <button
            type="submit"
            disabled={submitting}
            data-testid="login-submit-btn"
            className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#F47745] px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#E96A32] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#F47745] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
            {submitting ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <p className="mt-7 text-center text-sm text-[#777777]">
          Don&apos;t have an account?{" "}
          <Link to="/register" className="font-semibold text-[#E96A32] hover:underline">
            Create account
          </Link>
        </p>
      </div>
    </AuthSplitLayout>
  );
}

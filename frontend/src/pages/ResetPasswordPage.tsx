import { useState, type FormEvent } from "react";
import { AlertCircle, ArrowLeft, CheckCircle2, Eye, EyeOff, Loader2 } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { AuthSplitLayout } from "../components/layout/AuthSplitLayout";
import { ApiError, resetPasswordApi } from "../services/api";

export function ResetPasswordPage() {
  const [searchParams] = useSearchParams();
  const initialToken = searchParams.get("token") || "";

  const [token, setToken] = useState(initialToken);
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showNew, setShowNew] = useState(false);
  const [showConfirm, setShowConfirm] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [succeeded, setSucceeded] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim()) {
      setError("Missing reset link. Please request a fresh password reset link.");
      return;
    }
    if (newPassword.length < 8 || !newPassword.trim()) {
      setError("Password must be at least 8 characters long.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setError("Passwords do not match. Please enter the same password twice.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      await resetPasswordApi({ token: token.trim(), new_password: newPassword });
      setSucceeded(true);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 400 || err.status === 422)) {
        setError("This reset link is invalid or has expired. Please request a fresh one.");
      } else {
        setError("Unable to update your password right now. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthSplitLayout>
      {succeeded ? (
        <div data-testid="reset-password-success">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600">
            <CheckCircle2 className="h-6 w-6" />
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-[#F47745]">Password updated</h1>
          <p className="mt-2.5 text-sm leading-relaxed text-[#777777]">
            Your Twiggy account password has been changed successfully. Sign in with your new
            password to start ordering.
          </p>

          <Link
            to="/login"
            data-testid="reset-success-login-link"
            className="mt-7 inline-flex h-12 w-full items-center justify-center rounded-xl bg-[#F47745] px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#E96A32]"
          >
            Back to Sign In
          </Link>
        </div>
      ) : (
        <div>
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#777777] transition hover:text-[#E96A32]"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Sign in
          </Link>

          <h1 className="mt-4 text-3xl font-bold tracking-tight text-[#F47745]">
            Set new password
          </h1>
          <p className="mt-2.5 text-sm leading-relaxed text-[#777777]">
            Choose a strong password (at least 8 characters) to secure your account.
          </p>

          {error && (
            <div
              role="alert"
              data-testid="reset-password-error"
              className="mt-5 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={(e) => void handleSubmit(e)} noValidate className="mt-7 space-y-5">
            {!initialToken && (
              <div>
                <label htmlFor="reset-token" className="block text-sm font-semibold text-[#252525]">
                  Reset token
                </label>
                <input
                  id="reset-token"
                  type="text"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Paste your reset token"
                  className="mt-1.5 h-12 w-full rounded-xl border border-[#D4D4D8] bg-[#FFFDFB] px-4 text-sm text-[#252525] placeholder:text-[#A3A3A3] transition focus:border-[#F47745] focus:bg-white focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label htmlFor="reset-new-password" className="block text-sm font-semibold text-[#252525]">
                New password
              </label>
              <div className="relative mt-1.5">
                <input
                  id="reset-new-password"
                  type={showNew ? "text" : "password"}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters"
                  className="h-12 w-full rounded-xl border border-[#D4D4D8] bg-[#FFFDFB] pl-4 pr-12 text-sm text-[#252525] placeholder:text-[#A3A3A3] transition focus:border-[#F47745] focus:bg-white focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none"
                />
                <button
                  type="button"
                  aria-label={showNew ? "Hide new password" : "Show new password"}
                  onClick={() => setShowNew((v) => !v)}
                  className="absolute inset-y-0 right-0 flex items-center px-3.5 text-[#777777] hover:text-[#252525]"
                >
                  {showNew ? <EyeOff className="h-4.5 w-4.5" /> : <Eye className="h-4.5 w-4.5" />}
                </button>
              </div>
            </div>

            <div>
              <label
                htmlFor="reset-confirm-password"
                className="block text-sm font-semibold text-[#252525]"
              >
                Confirm password
              </label>
              <div className="relative mt-1.5">
                <input
                  id="reset-confirm-password"
                  type={showConfirm ? "text" : "password"}
                  autoComplete="new-password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter your new password"
                  className="h-12 w-full rounded-xl border border-[#D4D4D8] bg-[#FFFDFB] pl-4 pr-12 text-sm text-[#252525] placeholder:text-[#A3A3A3] transition focus:border-[#F47745] focus:bg-white focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none"
                />
                <button
                  type="button"
                  aria-label={showConfirm ? "Hide confirm password" : "Show confirm password"}
                  onClick={() => setShowConfirm((v) => !v)}
                  className="absolute inset-y-0 right-0 flex items-center px-3.5 text-[#777777] hover:text-[#252525]"
                >
                  {showConfirm ? <EyeOff className="h-4.5 w-4.5" /> : <Eye className="h-4.5 w-4.5" />}
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={submitting}
              data-testid="reset-submit-btn"
              className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#F47745] px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#E96A32] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {submitting ? "Updating password..." : "Update Password"}
            </button>
          </form>

          <p className="mt-6 text-center text-xs text-[#777777]">
            Need a fresh link?{" "}
            <Link to="/forgot-password" className="font-semibold text-[#E96A32] hover:underline">
              Request password reset
            </Link>
          </p>
        </div>
      )}
    </AuthSplitLayout>
  );
}

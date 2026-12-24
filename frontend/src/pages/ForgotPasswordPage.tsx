import { useState, type FormEvent } from "react";
import { AlertCircle, ArrowLeft, ArrowRight, CheckCircle2, Loader2, MailCheck } from "lucide-react";
import { Link } from "react-router-dom";
import { AuthSplitLayout } from "../components/layout/AuthSplitLayout";
import { forgotPasswordApi } from "../services/api";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sentTo, setSentTo] = useState<string | null>(null);
  const [previewResetToken, setPreviewResetToken] = useState<string | null>(null);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = email.trim();
    if (!trimmed || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      setError("Please enter a valid email address.");
      return;
    }

    setSubmitting(true);
    setError(null);
    try {
      const res = await forgotPasswordApi({ email: trimmed });
      setSentTo(trimmed);
      setPreviewResetToken(res.preview_reset_token ?? null);
    } catch {
      setError("We couldn't start the password reset right now. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthSplitLayout>
      {sentTo ? (
        <div data-testid="forgot-password-confirmation">
          <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-2xl bg-[#FFF8F0] text-[#E96A32]">
            <MailCheck className="h-6 w-6" />
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-[#F47745]">Check your email</h1>
          <p className="mt-2.5 text-sm leading-relaxed text-[#777777]">
            If an account exists for <strong className="text-[#252525]">{sentTo}</strong>, we have
            prepared password reset instructions valid for the next 15 minutes.
          </p>

          <div className="mt-5 rounded-2xl border border-[#F47745]/25 bg-[#FFF8F0] p-4 text-xs text-[#252525]">
            <div className="flex items-start gap-2">
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#E96A32]" />
              <span>
                Didn&apos;t receive anything? Check your spam folder or try again with another email.
              </span>
            </div>
          </div>

          {previewResetToken && (
            <div className="mt-5 rounded-2xl border border-stone-200 bg-white p-4 shadow-2xs">
              <p className="text-xs font-medium text-[#777777]">
                Ready to update your password right now? Continue with your verified reset link:
              </p>
              <Link
                to={`/reset-password?token=${encodeURIComponent(previewResetToken)}`}
                data-testid="open-reset-link-btn"
                className="mt-3 inline-flex h-11 w-full items-center justify-center gap-2 rounded-xl bg-[#F47745] px-4 text-sm font-semibold text-white transition hover:bg-[#E96A32]"
              >
                Set New Password
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          )}

          <div className="mt-6 flex flex-wrap items-center justify-between gap-3 text-sm">
            <button
              type="button"
              onClick={() => {
                setSentTo(null);
                setPreviewResetToken(null);
              }}
              className="font-medium text-[#777777] hover:text-[#252525]"
            >
              Try another email
            </button>
            <Link
              to="/login"
              className="inline-flex items-center gap-1.5 font-semibold text-[#E96A32] hover:underline"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Sign in
            </Link>
          </div>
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
            Forgot password?
          </h1>
          <p className="mt-2.5 text-sm leading-relaxed text-[#777777]">
            Enter the email address for your Twiggy account and we&apos;ll help you set a fresh password.
          </p>

          {error && (
            <div
              role="alert"
              className="mt-5 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs font-medium text-rose-700"
            >
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={(e) => void handleSubmit(e)} noValidate className="mt-7 space-y-5">
            <div>
              <label htmlFor="forgot-email" className="block text-sm font-semibold text-[#252525]">
                Email address
              </label>
              <input
                id="forgot-email"
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Enter your email"
                className="mt-1.5 h-12 w-full rounded-xl border border-[#D4D4D8] bg-[#FFFDFB] px-4 text-sm text-[#252525] placeholder:text-[#A3A3A3] transition focus:border-[#F47745] focus:bg-white focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              data-testid="forgot-submit-btn"
              className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-[#F47745] px-5 text-sm font-semibold text-white shadow-sm transition hover:bg-[#E96A32] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />}
              {submitting ? "Preparing link..." : "Send Reset Link"}
            </button>
          </form>
        </div>
      )}
    </AuthSplitLayout>
  );
}

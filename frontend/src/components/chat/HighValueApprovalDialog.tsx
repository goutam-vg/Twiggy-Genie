import { AlertTriangle, CheckCircle2, Loader2, ShieldAlert, X } from "lucide-react";
import { formatINR } from "../../utils/format";

export function HighValueApprovalDialog({
  open,
  subtotal,
  restaurantName,
  loading,
  onApprove,
  onClose,
}: {
  open: boolean;
  subtotal: number;
  restaurantName: string;
  loading: boolean;
  onApprove: () => Promise<void>;
  onClose: () => void;
}) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/60 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="High-Value Order Approval"
    >
      <div className="w-full max-w-md rounded-2xl border border-amber-300 bg-white p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5 text-amber-800">
            <ShieldAlert className="h-6 w-6 shrink-0" />
            <h3 className="text-lg font-bold">High-Value Order Approval Required</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close approval modal"
            className="rounded-lg p-1 text-stone-400 hover:bg-stone-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
          <div className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-700" />
            <p>
              This order at <strong>{restaurantName}</strong> totals{" "}
              <strong className="text-sm">{formatINR(subtotal)}</strong>, which exceeds the{" "}
              <strong>₹2,000</strong> safety threshold. Twiggy requires a separate explicit user
              approval before placement can proceed.
            </p>
          </div>
        </div>

        <p className="mt-3 text-xs text-stone-600">
          Clicking approve below records an authenticated backend confirmation for your user account
          only. After Step 1 succeeds, click <strong>Confirm Order</strong> to place it via MCP.
        </p>

        <div className="mt-5 flex flex-col gap-2 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={onClose}
            className="rounded-xl border border-stone-200 px-4 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
          >
            Go Back
          </button>
          <button
            type="button"
            disabled={loading}
            data-testid="confirm-high-value-approve-btn"
            onClick={() => void onApprove()}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-amber-600 px-4 py-2 text-xs font-semibold text-white hover:bg-amber-700 disabled:opacity-60"
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
            Grant High-Value Approval ({formatINR(subtotal)})
          </button>
        </div>
      </div>
    </div>
  );
}

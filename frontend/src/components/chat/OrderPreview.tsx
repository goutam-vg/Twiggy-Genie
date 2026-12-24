import { useState } from "react";
import {
  CheckCircle2,
  Clock,
  Edit3,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useGenie } from "../../context/GenieContext";
import { getDishImage } from "../../services/foodImages";
import { formatINR, formatTimeShort } from "../../utils/format";
import { Badge } from "../ui/Badge";
import { HighValueApprovalDialog } from "./HighValueApprovalDialog";

export function OrderPreviewPanel({ onModifyClick }: { onModifyClick?: () => void }) {
  const { user, effectiveFoodMode } = useAuth();
  const {
    cart,
    orderPreview,
    pendingConfirmation,
    isStreaming,
    highValueApproving,
    approveHighValue,
    confirmOrderViaGenie,
    cancelPreviewViaGenie,
  } = useGenie();

  const [hvModalOpen, setHvModalOpen] = useState(false);

  const activePreview = orderPreview;
  const activeConf = pendingConfirmation;
  if (!activeConf && !activePreview) return null;

  const restName = activePreview?.restaurant_name || activeConf?.restaurant_name || "Selected Kitchen";
  const items = activePreview?.items || activeConf?.items || cart?.items || [];
  const subtotal = activePreview?.subtotal ?? activeConf?.subtotal ?? 0;
  const total = activePreview?.total ?? activeConf?.total ?? subtotal;
  const etaMinutes = activePreview?.eta?.eta_minutes ?? activeConf?.eta_minutes ?? 0;
  const requiresHv = Boolean(
    activePreview?.requires_high_value_approval ?? activeConf?.requires_high_value_approval,
  );
  const hvApproved = Boolean(
    activeConf?.high_value_approved ?? activePreview?.high_value_approved,
  );
  const expiresAt = activePreview?.expires_at || activeConf?.expires_at;

  const handleApproveStep = async () => {
    await approveHighValue();
    setHvModalOpen(false);
  };

  return (
    <div
      data-testid="order-preview-panel"
      className="rounded-2xl border-2 border-orange-200 bg-gradient-to-br from-[#FFF9F4] to-white p-4 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-orange-100 pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="brand">Order Summary</Badge>
            <span className="text-sm font-bold text-stone-900">{restName}</span>
          </div>
          <p className="mt-1 flex flex-wrap items-center gap-3 text-xs text-stone-600">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3.5 w-3.5 text-[#E85D04]" />
              ETA {etaMinutes} mins {activePreview?.eta?.is_estimate ? "(est.)" : ""}
            </span>
            {expiresAt && <span>Valid until {formatTimeShort(expiresAt)}</span>}
          </p>
        </div>

        <div className="text-right">
          <div className="text-lg font-extrabold text-stone-900">{formatINR(total)}</div>
          <div className="text-[11px] text-stone-500">Subtotal: {formatINR(subtotal)}</div>
        </div>
      </div>

      {/* Items */}
      {items.length > 0 && (
        <ul className="my-3 space-y-2 text-xs">
          {items.map((it) => (
            <li key={it.dish_id} className="flex items-center justify-between gap-2 text-stone-700">
              <div className="flex items-center gap-2">
                <img
                  src={getDishImage(it.dish_name)}
                  alt={it.dish_name}
                  className="h-8 w-8 rounded-lg object-cover"
                />
                <span>
                  <strong>{it.quantity}x</strong> {it.dish_name}{" "}
                  <span className="text-stone-400">({formatINR(it.unit_price)} ea)</span>
                </span>
              </div>
              <span className="font-semibold text-stone-900">{formatINR(it.line_total)}</span>
            </li>
          ))}
        </ul>
      )}

      {/* Safety Badges */}
      <div className="flex flex-wrap items-center gap-1.5 border-t border-orange-100 pt-2.5">
        <Badge tone="success">
          <ShieldCheck className="h-3 w-3" />
          Selection:{" "}
          {effectiveFoodMode === "nonveg"
            ? "Non-Veg"
            : effectiveFoodMode === "all"
              ? "All Foods"
              : effectiveFoodMode === "egg"
                ? "Egg"
                : effectiveFoodMode === "jain"
                  ? "Jain"
                  : "Vegetarian"}
        </Badge>
        <Badge tone="success">
          Allergies checked:{" "}
          {user?.profile.allergens.length ? `no ${user.profile.allergens.join(", ")}` : "none"}
        </Badge>
        {requiresHv && !hvApproved && (
          <Badge tone="warning">
            <ShieldAlert className="h-3 w-3" />
            Extra Approval Required (&gt; ₹2,000)
          </Badge>
        )}
        {requiresHv && hvApproved && (
          <Badge tone="info">
            <CheckCircle2 className="h-3 w-3" />
            High-Value Approval Recorded
          </Badge>
        )}
      </div>

      {/* Action Buttons */}
      <div className="mt-4 flex flex-wrap items-center gap-2">
        {requiresHv && !hvApproved ? (
          <button
            type="button"
            disabled={isStreaming || highValueApproving}
            data-testid="open-high-value-approval-btn"
            onClick={() => setHvModalOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-amber-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-amber-700 disabled:opacity-50"
          >
            <ShieldAlert className="h-4 w-4" />
            Step 1: Approve High-Value Order (&gt; ₹2,000)
          </button>
        ) : (
          <button
            type="button"
            disabled={isStreaming}
            data-testid="confirm-order-btn"
            onClick={() => void confirmOrderViaGenie()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-xs hover:bg-emerald-700 disabled:opacity-50"
          >
            {isStreaming ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <CheckCircle2 className="h-4 w-4" />
            )}
            Confirm &amp; Place Order
          </button>
        )}

        <button
          type="button"
          disabled={isStreaming}
          onClick={() => onModifyClick?.()}
          className="inline-flex items-center gap-1 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-medium text-stone-700 hover:bg-stone-50"
        >
          <Edit3 className="h-3.5 w-3.5" />
          Modify Order
        </button>

        <button
          type="button"
          disabled={isStreaming}
          data-testid="cancel-preview-btn"
          onClick={() => void cancelPreviewViaGenie()}
          className="inline-flex items-center gap-1 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-700 hover:bg-rose-100 disabled:opacity-50"
        >
          <XCircle className="h-3.5 w-3.5" />
          Cancel Preview
        </button>
      </div>

      <HighValueApprovalDialog
        open={hvModalOpen}
        subtotal={subtotal}
        restaurantName={restName}
        loading={highValueApproving}
        onApprove={handleApproveStep}
        onClose={() => setHvModalOpen(false)}
      />
    </div>
  );
}

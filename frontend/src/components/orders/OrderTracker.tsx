import { CheckCircle2, Clock, MapPin, Package, Sparkles, XCircle } from "lucide-react";
import type { OrderResponse, OrderStatus } from "../../types/api";
import { formatINR, formatStatusLabel, formatTimeShort } from "../../utils/format";
import { Badge, orderStatusTone } from "../ui/Badge";

const LIFECYCLE_STEPS: OrderStatus[] = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];

const CANCELLABLE: Set<OrderStatus> = new Set(["PLACED", "ACCEPTED", "PREPARING"]);

export function OrderTracker({
  order,
  cancelling,
  onCancel,
  onTrackViaGenie,
}: {
  order: OrderResponse;
  cancelling?: boolean;
  onCancel?: (orderId: string) => void;
  onTrackViaGenie?: (orderId: string) => void;
}) {
  const isCancelled = order.status === "CANCELLED";
  const activeStepIdx = LIFECYCLE_STEPS.indexOf(order.status);
  const canCancel = CANCELLABLE.has(order.status);

  return (
    <div
      data-testid={`order-card-${order.id}`}
      className="rounded-2xl border border-stone-200 bg-white p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-stone-100 pb-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={orderStatusTone(order.status)}>{formatStatusLabel(order.status)}</Badge>
            {order.high_value_approved && <Badge tone="info">High-Value Approved</Badge>}
          </div>
          <h3 className="mt-1 text-lg font-bold text-stone-900">{order.restaurant_name}</h3>
          <p className="mt-0.5 text-xs text-stone-500">
            Placed {formatTimeShort(order.created_at)} • ETA {order.eta_minutes} mins{" "}
            {order.eta_is_estimate ? "(city-centre est.)" : ""}
          </p>
        </div>

        <div className="text-right">
          <div className="text-xl font-bold text-stone-900">{formatINR(order.total)}</div>
          <div className="mt-1 inline-flex items-center gap-1 text-xs text-stone-500">
            <MapPin className="h-3.5 w-3.5" />
            {order.delivery_address}
          </div>
        </div>
      </div>

      {/* Lifecycle Stepper */}
      {isCancelled ? (
        <div className="my-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs font-medium text-rose-800">
          <XCircle className="h-4 w-4 shrink-0" />
          <span>
            Order Cancelled {order.cancelled_at ? `on ${formatTimeShort(order.cancelled_at)}` : ""}
            {order.cancellation_reason ? ` — Reason: ${order.cancellation_reason}` : ""}
          </span>
        </div>
      ) : (
        <div className="my-5 grid grid-cols-5 gap-2">
          {LIFECYCLE_STEPS.map((step, idx) => {
            const reached = activeStepIdx >= idx;
            return (
              <div key={step} className="flex flex-col items-center text-center">
                <div
                  className={`flex h-7 w-7 items-center justify-center rounded-full border text-xs font-bold transition ${
                    reached
                      ? "border-emerald-600 bg-emerald-600 text-white"
                      : "border-stone-300 bg-stone-50 text-stone-400"
                  }`}
                >
                  {reached ? <CheckCircle2 className="h-4 w-4" /> : idx + 1}
                </div>
                <span
                  className={`mt-1.5 text-[10px] font-semibold leading-tight ${
                    reached ? "text-stone-900" : "text-stone-400"
                  }`}
                >
                  {formatStatusLabel(step)}
                </span>
              </div>
            );
          })}
        </div>
      )}

      {/* Items */}
      <div className="rounded-xl bg-stone-50 p-3">
        <div className="mb-1.5 flex items-center gap-1.5 text-xs font-semibold text-stone-700">
          <Package className="h-3.5 w-3.5 text-[#E85D04]" />
          Items ({order.items.reduce((acc, it) => acc + it.quantity, 0)})
        </div>
        <ul className="space-y-1 text-xs text-stone-700">
          {order.items.map((item) => (
            <li key={item.dish_id} className="flex items-center justify-between">
              <span>
                {item.quantity}x {item.dish_name}
              </span>
              <span className="font-medium">{formatINR(item.line_total)}</span>
            </li>
          ))}
        </ul>
      </div>

      {/* Status History */}
      {order.status_history.length > 0 && (
        <div className="mt-4">
          <h4 className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-stone-700">
            <Clock className="h-3.5 w-3.5 text-stone-400" />
            Status History
          </h4>
          <ul className="space-y-1.5 border-l-2 border-stone-200 pl-3 text-xs">
            {order.status_history.map((ev, i) => (
              <li key={i} className="text-stone-600">
                <span className="font-semibold text-stone-800">{formatStatusLabel(ev.status)}</span>{" "}
                <span className="text-stone-400">• {formatTimeShort(ev.timestamp)}</span>
                {ev.note && <span className="block text-[11px] text-stone-500">{ev.note}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Actions */}
      <div className="mt-4 flex flex-wrap items-center justify-end gap-2 border-t border-stone-100 pt-3">
        {onTrackViaGenie && (
          <button
            type="button"
            onClick={() => onTrackViaGenie(order.id)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-orange-200 bg-orange-50 px-3 py-1.5 text-xs font-semibold text-[#C2410C] hover:bg-orange-100"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Track via Genie
          </button>
        )}
        {canCancel && onCancel && (
          <button
            type="button"
            disabled={cancelling}
            onClick={() => onCancel(order.id)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 disabled:opacity-50"
          >
            <XCircle className="h-3.5 w-3.5" />
            {cancelling ? "Cancelling..." : "Cancel Order"}
          </button>
        )}
      </div>
    </div>
  );
}

import type { ReactNode } from "react";
import type { DietType, OrderStatus, VegType } from "../../types/api";

const TONE_MAP = {
  neutral: "bg-stone-100 text-stone-700 border-stone-200",
  brand: "bg-orange-50 text-orange-800 border-orange-200",
  success: "bg-emerald-50 text-emerald-800 border-emerald-200",
  warning: "bg-amber-50 text-amber-800 border-amber-200",
  danger: "bg-rose-50 text-rose-800 border-rose-200",
  info: "bg-sky-50 text-sky-800 border-sky-200",
} as const;

export function Badge({
  children,
  tone = "neutral",
  className = "",
}: {
  children: ReactNode;
  tone?: keyof typeof TONE_MAP;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium ${TONE_MAP[tone]} ${className}`}
    >
      {children}
    </span>
  );
}

export function VegIndicator({ vegType, jainFriendly }: { vegType: VegType; jainFriendly?: boolean }) {
  const borderColor =
    vegType === "veg"
      ? "border-emerald-600"
      : vegType === "egg"
        ? "border-amber-600"
        : "border-rose-600";
  const dotColor =
    vegType === "veg"
      ? "bg-emerald-600"
      : vegType === "egg"
        ? "bg-amber-600"
        : "bg-rose-600";

  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        className={`inline-flex h-4 w-4 items-center justify-center rounded-sm border ${borderColor}`}
        title={vegType}
      >
        <span className={`h-2 w-2 rounded-full ${dotColor}`} />
      </span>
      {jainFriendly && <Badge tone="success">Jain</Badge>}
    </span>
  );
}

export function dietTone(diet: DietType): keyof typeof TONE_MAP {
  if (diet === "veg" || diet === "jain") return "success";
  if (diet === "eggetarian") return "warning";
  return "brand";
}

export function orderStatusTone(status: OrderStatus): keyof typeof TONE_MAP {
  switch (status) {
    case "DELIVERED":
      return "success";
    case "CANCELLED":
      return "danger";
    case "OUT_FOR_DELIVERY":
      return "info";
    case "PREPARING":
    case "ACCEPTED":
      return "warning";
    default:
      return "brand";
  }
}

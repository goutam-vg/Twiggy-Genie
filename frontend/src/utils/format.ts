import type { DietType, OrderStatus } from "../types/api";

export const CITY_OPTIONS = [
  "Bengaluru",
  "Mumbai",
  "Delhi",
  "Hyderabad",
  "Chennai",
  "Pune",
] as const;

export const CUISINE_OPTIONS = [
  "South Indian",
  "North Indian",
  "Biryani",
  "Chinese",
  "Street Food",
  "Healthy",
  "Desserts",
  "Seafood",
] as const;

export const DIET_OPTIONS: { value: DietType; label: string; desc: string }[] = [
  { value: "veg", label: "Vegetarian", desc: "Strictly vegetarian dishes" },
  { value: "jain", label: "Jain", desc: "Strict jain_friendly dishes only" },
  { value: "eggetarian", label: "Eggetarian", desc: "Vegetarian + egg dishes" },
  { value: "nonveg", label: "Non-Veg", desc: "All dishes compatible with your allergies" },
];

export const ALLERGEN_OPTIONS = [
  "peanut",
  "dairy",
  "soy",
  "egg",
  "shellfish",
  "gluten",
  "tree_nut",
] as const;

export function formatINR(amount: number): string {
  return `₹${amount.toLocaleString("en-IN")}`;
}

export function formatTimeShort(iso: string | null | undefined): string {
  if (!iso) return "";
  try {
    const dt = new Date(iso);
    return dt.toLocaleString("en-IN", {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function describeToolStart(toolName: string, args: Record<string, unknown>): string {
  switch (toolName) {
    case "search_restaurants": {
      const bits: string[] = [];
      if (args.cuisine) bits.push(String(args.cuisine));
      if (args.query) bits.push(`"${String(args.query)}"`);
      if (args.max_price) bits.push(`under ${formatINR(Number(args.max_price))}`);
      return bits.length ? `Finding delicious dishes (${bits.join(", ")})...` : "Finding delicious dishes...";
    }
    case "get_menu":
      return "Exploring nearby menu options...";
    case "add_to_cart":
      return "Checking your preferences and updating your cart...";
    case "view_cart":
      return "Checking your cart...";
    case "preview_order":
      return "Preparing your order summary...";
    case "place_order":
      return "Placing your order...";
    case "track_order":
      return "Checking your order status...";
    case "cancel_order":
      return "Updating your order...";
    default:
      return "Preparing your request...";
  }
}

export function sanitizeActivitySummary(summary: string | null | undefined, toolName?: string): string | null {
  if (!summary) return null;
  const s = summary
    .replace(/\b[RD]\d{3,4}\b/g, "")
    .replace(/\bcart\s+v\d+\s*:\s*/gi, "")
    .replace(/\bMCP\b/gi, "")
    .replace(/\s{2,}/g, " ")
    .replace(/\(\s*\)/g, "")
    .trim();

  if (!s) return null;
  if (toolName === "add_to_cart" || /added|subtotal/i.test(s)) {
    return "Updated your cart safely.";
  }
  if (toolName === "preview_order" || /preview|confirmation/i.test(s)) {
    return "Order summary is ready for your review.";
  }
  return s;
}

export function formatStatusLabel(status: OrderStatus): string {
  return status.replace(/_/g, " ");
}

export function priceBandLabel(band: number): string {
  return "₹".repeat(Math.max(1, Math.min(4, band)));
}

export function cuisineAccent(cuisine: string): { bg: string; badge: string } {
  const key = cuisine.toLowerCase();
  if (key.includes("south")) return { bg: "from-amber-50 to-orange-100", badge: "bg-amber-100 text-amber-800" };
  if (key.includes("biryani")) return { bg: "from-orange-50 to-rose-100", badge: "bg-rose-100 text-rose-800" };
  if (key.includes("dessert")) return { bg: "from-pink-50 to-rose-100", badge: "bg-pink-100 text-pink-800" };
  if (key.includes("healthy")) return { bg: "from-emerald-50 to-teal-100", badge: "bg-emerald-100 text-emerald-800" };
  if (key.includes("chinese")) return { bg: "from-red-50 to-amber-100", badge: "bg-red-100 text-red-800" };
  if (key.includes("seafood")) return { bg: "from-sky-50 to-cyan-100", badge: "bg-sky-100 text-sky-800" };
  return { bg: "from-stone-100 to-orange-50", badge: "bg-orange-100 text-orange-800" };
}

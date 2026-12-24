import { Store } from "lucide-react";
import type { RestaurantSummary } from "../../types/api";
import { RestaurantCard } from "./RestaurantCard";

export function RestaurantGrid({
  restaurants,
  loading,
  emptyMessage = "No matching restaurants found for your filters and profile restrictions.",
  onSelectRestaurant,
}: {
  restaurants: RestaurantSummary[];
  loading: boolean;
  emptyMessage?: string;
  onSelectRestaurant: (restaurant: RestaurantSummary) => void;
}) {
  if (loading) {
    return (
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="h-56 animate-pulse rounded-2xl border border-stone-200 bg-white p-4"
          >
            <div className="h-24 rounded-xl bg-stone-100" />
            <div className="mt-4 h-4 w-2/3 rounded bg-stone-100" />
            <div className="mt-2 h-3 w-full rounded bg-stone-100" />
          </div>
        ))}
      </div>
    );
  }

  if (restaurants.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-10 text-center">
        <Store className="mx-auto mb-3 h-9 w-9 text-stone-400" />
        <h3 className="text-sm font-semibold text-stone-800">No Restaurants Available</h3>
        <p className="mt-1 text-xs text-stone-500">{emptyMessage}</p>
      </div>
    );
  }

  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {restaurants.map((rest) => (
        <RestaurantCard key={rest.id} restaurant={rest} onSelect={onSelectRestaurant} />
      ))}
    </div>
  );
}

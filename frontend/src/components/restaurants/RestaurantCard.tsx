import { Clock, MapPin, Star, Store } from "lucide-react";
import type { RestaurantSummary } from "../../types/api";
import { getRestaurantCoverImage } from "../../services/foodImages";
import { formatINR, priceBandLabel } from "../../utils/format";
import { Badge } from "../ui/Badge";

export function RestaurantCard({
  restaurant,
  onSelect,
}: {
  restaurant: RestaurantSummary;
  onSelect: (restaurant: RestaurantSummary) => void;
}) {
  const coverImage = getRestaurantCoverImage(restaurant.cuisine, restaurant.id);

  return (
    <button
      type="button"
      data-testid={`restaurant-card-${restaurant.id}`}
      onClick={() => onSelect(restaurant)}
      className="group flex flex-col overflow-hidden rounded-2xl border border-stone-200/80 bg-white text-left shadow-2xs transition hover:-translate-y-0.5 hover:border-orange-300 hover:shadow-md"
    >
      {/* Representative Cuisine Photography */}
      <div className="relative h-36 w-full overflow-hidden bg-stone-100">
        <img
          src={coverImage}
          alt={`${restaurant.name} — ${restaurant.cuisine}`}
          loading="lazy"
          className="h-full w-full object-cover object-center transition duration-300 group-hover:scale-105"
        />
        <div className="pointer-events-none absolute inset-0 bg-gradient-to-t from-black/55 via-black/15 to-transparent" />

        <div className="absolute left-3 top-3">
          <span className="rounded-full bg-white/95 px-2.5 py-0.5 text-[11px] font-semibold text-[#252525] shadow-xs">
            {restaurant.cuisine}
          </span>
        </div>

        <div className="absolute right-3 top-3">
          <Badge tone={restaurant.is_open ? "success" : "danger"}>
            {restaurant.is_open ? "Open Now" : "Closed"}
          </Badge>
        </div>

        <div className="absolute bottom-2.5 left-3 right-3 flex items-center justify-between text-xs text-white">
          <span className="font-semibold">
            {priceBandLabel(restaurant.price_band)} • {restaurant.open_hours}
          </span>
          <span className="inline-flex items-center gap-1 rounded-lg bg-emerald-600 px-2 py-0.5 text-xs font-bold text-white shadow-xs">
            <Star className="h-3 w-3 fill-white text-white" />
            {restaurant.rating.toFixed(1)}
          </span>
        </div>
      </div>

      <div className="flex flex-1 flex-col justify-between p-4">
        <div>
          <h3 className="text-base font-bold text-[#252525] group-hover:text-[#E96A32]">
            {restaurant.name}
          </h3>
          <p className="mt-0.5 text-xs text-[#777777]">
            Fresh {restaurant.cuisine} favourites • {restaurant.city}
          </p>
        </div>

        <div className="mt-3.5 flex flex-wrap items-center justify-between gap-2 border-t border-stone-100 pt-3 text-xs text-stone-600">
          <span className="inline-flex items-center gap-1 font-medium">
            <Clock className="h-3.5 w-3.5 text-[#F47745]" />
            {restaurant.estimated_eta_minutes} mins
          </span>
          <span className="inline-flex items-center gap-1">
            <MapPin className="h-3.5 w-3.5 text-stone-400" />
            {restaurant.city}
          </span>
          <span className="inline-flex items-center gap-1 font-semibold text-[#252525]">
            <Store className="h-3.5 w-3.5 text-stone-400" />
            {restaurant.eligible_dish_count} dishes
            {restaurant.min_eligible_price !== null && (
              <span className="font-normal text-stone-500">
                • from {formatINR(restaurant.min_eligible_price)}
              </span>
            )}
          </span>
        </div>
      </div>
    </button>
  );
}

import { Clock, Flame, Loader2, Minus, Plus, Star } from "lucide-react";
import type { DiscoveredDishItem } from "../../types/api";
import { getDishImage } from "../../services/foodImages";
import { formatINR } from "../../utils/format";
import { VegIndicator } from "../ui/Badge";

export function DishCard({
  dish,
  cartQuantity = 0,
  adding = false,
  onAdd,
  onUpdateQty,
  onOpenRestaurant,
}: {
  dish: DiscoveredDishItem;
  cartQuantity?: number;
  adding?: boolean;
  onAdd: (dish: DiscoveredDishItem) => void;
  onUpdateQty?: (dish: DiscoveredDishItem, nextQty: number) => void;
  onOpenRestaurant?: (dish: DiscoveredDishItem) => void;
}) {
  const imageUrl = getDishImage(dish.name, dish.restaurant_cuisine, dish.image_key);

  return (
    <article
      data-testid={`dish-card-${dish.id}`}
      className="group flex flex-col overflow-hidden rounded-2xl border border-stone-200/80 bg-white shadow-2xs transition hover:-translate-y-0.5 hover:border-orange-200 hover:shadow-md"
    >
      {/* Prominent 4:3 Food Photograph */}
      <div className="relative aspect-[4/3] w-full overflow-hidden bg-stone-100">
        <img
          src={imageUrl}
          alt={dish.name}
          loading="lazy"
          className="h-full w-full object-cover object-center transition duration-300 group-hover:scale-105"
        />
        <div className="pointer-events-none absolute inset-x-0 bottom-0 h-14 bg-gradient-to-t from-black/45 via-black/10 to-transparent" />

        {/* Dietary Dot Indicator (Top Left) */}
        <div className="absolute left-2.5 top-2.5 flex items-center gap-1 rounded-lg bg-white/95 px-2 py-1 shadow-xs backdrop-blur-xs">
          <VegIndicator vegType={dish.veg_type} jainFriendly={dish.jain_friendly} />
        </div>

        {/* Rating Badge (Top Right) */}
        <div className="absolute right-2.5 top-2.5 inline-flex items-center gap-1 rounded-lg bg-white/95 px-2 py-1 text-xs font-bold text-stone-900 shadow-xs backdrop-blur-xs">
          <Star className="h-3 w-3 fill-amber-400 text-amber-500" />
          {dish.rating.toFixed(1)}
        </div>

        {/* Quick ETA pill bottom-left */}
        <div className="absolute bottom-2 left-2.5 inline-flex items-center gap-1 rounded-full bg-black/65 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur-xs">
          <Clock className="h-3 w-3 text-[#FFA37B]" />
          {dish.eta_minutes} mins
        </div>
      </div>

      {/* Dish Info & Secondary Restaurant Context */}
      <div className="flex flex-1 flex-col justify-between p-3.5">
        <div>
          <div className="flex items-start justify-between gap-2">
            <h3 className="line-clamp-1 text-[15px] font-bold text-[#252525]">{dish.name}</h3>
            {dish.spice_level >= 3 && (
              <span
                title={`Spice level ${dish.spice_level}/5`}
                className="inline-flex shrink-0 items-center text-[#E96A32]"
              >
                <Flame className="h-3.5 w-3.5 fill-[#F47745]" />
              </span>
            )}
          </div>

          <button
            type="button"
            onClick={() => onOpenRestaurant?.(dish)}
            className="mt-0.5 block w-full truncate text-left text-xs text-[#777777] transition hover:text-[#E96A32]"
          >
            {dish.restaurant_name} • {dish.restaurant_cuisine}
          </button>
        </div>

        {/* Price & Quick Add CTA */}
        <div className="mt-3 flex items-center justify-between gap-2 border-t border-stone-100 pt-2.5">
          <div>
            <span className="text-base font-extrabold text-[#252525]">
              {formatINR(dish.price)}
            </span>
          </div>

          {cartQuantity > 0 && onUpdateQty ? (
            <div className="inline-flex items-center rounded-xl border border-[#F47745] bg-[#FFF8F0] shadow-2xs">
              <button
                type="button"
                disabled={adding}
                aria-label={`Decrease ${dish.name}`}
                onClick={() => onUpdateQty(dish, cartQuantity - 1)}
                className="px-2.5 py-1.5 text-[#E96A32] hover:bg-orange-100/70 disabled:opacity-50"
              >
                <Minus className="h-3.5 w-3.5" />
              </button>
              <span className="min-w-6 text-center text-xs font-bold text-[#E96A32]">
                {adding ? <Loader2 className="mx-auto h-3 w-3 animate-spin" /> : cartQuantity}
              </span>
              <button
                type="button"
                disabled={adding || cartQuantity >= 50}
                aria-label={`Increase ${dish.name}`}
                onClick={() => onUpdateQty(dish, cartQuantity + 1)}
                className="px-2.5 py-1.5 text-[#E96A32] hover:bg-orange-100/70 disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <button
              type="button"
              disabled={adding || !dish.restaurant_is_open}
              data-testid={`add-dish-btn-${dish.id}`}
              onClick={() => onAdd(dish)}
              className="inline-flex items-center gap-1 rounded-xl border border-[#F47745]/40 bg-[#FFF8F0] px-3.5 py-1.5 text-xs font-bold text-[#E96A32] transition hover:bg-[#F47745] hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
            >
              {adding ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              {adding ? "Adding..." : "Add"}
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

import { Clock, Plus, Star } from "lucide-react";
import type { DishRecommendationItem } from "../../types/api";
import { getDishImage } from "../../services/foodImages";
import { formatINR } from "../../utils/format";
import { VegIndicator } from "../ui/Badge";

export function DishRecommendationCards({
  recommendations,
  disabled = false,
  onAddDish,
}: {
  recommendations: DishRecommendationItem[];
  disabled?: boolean;
  onAddDish: (item: DishRecommendationItem) => void;
}) {
  if (!recommendations || recommendations.length === 0) return null;

  return (
    <div
      data-testid="genie-recommendations-grid"
      className="mt-2.5 grid grid-cols-1 gap-2.5 sm:grid-cols-2"
    >
      {recommendations.map((item) => {
        const imgUrl = getDishImage(item.name, item.cuisine, item.image_key);
        return (
          <div
            key={item.dish_id}
            data-testid={`genie-rec-${item.dish_id}`}
            className="flex gap-3 rounded-2xl border border-stone-200 bg-white p-2.5 shadow-2xs transition hover:border-orange-200"
          >
            <img
              src={imgUrl}
              alt={item.name}
              className="h-20 w-20 shrink-0 rounded-xl object-cover"
            />
            <div className="flex min-w-0 flex-1 flex-col justify-between">
              <div>
                <div className="flex items-center gap-1.5">
                  <VegIndicator vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                  <p className="truncate text-xs font-bold text-[#252525]">{item.name}</p>
                </div>
                <p className="mt-0.5 truncate text-[11px] text-[#777777]">
                  {item.restaurant_name}
                </p>
                <div className="mt-1 flex items-center gap-2 text-[11px] text-[#666666]">
                  <span className="inline-flex items-center gap-0.5 font-medium text-amber-600">
                    <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                    {item.rating.toFixed(1)}
                  </span>
                  <span>•</span>
                  <span className="inline-flex items-center gap-0.5">
                    <Clock className="h-3 w-3 text-[#F47745]" />
                    {item.eta_minutes}m
                  </span>
                </div>
              </div>

              <div className="mt-2 flex items-center justify-between gap-2">
                <span className="text-xs font-extrabold text-[#252525]">
                  {formatINR(item.price)}
                </span>
                <button
                  type="button"
                  disabled={disabled}
                  data-testid={`genie-rec-add-${item.dish_id}`}
                  onClick={() => onAddDish(item)}
                  className="inline-flex items-center gap-1 rounded-lg bg-[#FFF8F0] px-2.5 py-1 text-[11px] font-bold text-[#E96A32] ring-1 ring-[#F47745]/35 transition hover:bg-[#F47745] hover:text-white disabled:opacity-50"
                >
                  <Plus className="h-3 w-3" />
                  Add
                </button>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

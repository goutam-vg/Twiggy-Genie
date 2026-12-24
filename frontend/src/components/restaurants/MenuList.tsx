import { useEffect, useState } from "react";
import {
  AlertCircle,
  Clock,
  Flame,
  Loader2,
  ShieldAlert,
  Sparkles,
  Star,
  X,
} from "lucide-react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useGenie } from "../../context/GenieContext";
import { fetchRestaurantMenuApi } from "../../services/api";
import { getDishImage } from "../../services/foodImages";
import type { MenuDishItem, MenuResponse, RestaurantSummary } from "../../types/api";
import { formatINR } from "../../utils/format";
import { Badge, VegIndicator } from "../ui/Badge";

export function MenuListModal({
  restaurant,
  onClose,
}: {
  restaurant: RestaurantSummary | null;
  onClose: () => void;
}) {
  const { token, handleUnauthorized } = useAuth();
  const { cart, orderDishViaGenie } = useGenie();
  const navigate = useNavigate();

  const [menu, setMenu] = useState<MenuResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [eligibleOnly, setEligibleOnly] = useState(false);
  const [orderingDishId, setOrderingDishId] = useState<string | null>(null);

  useEffect(() => {
    if (!restaurant || !token) {
      setMenu(null);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);

    fetchRestaurantMenuApi(token, restaurant.id, handleUnauthorized)
      .then((res) => {
        if (!cancelled) setMenu(res);
      })
      .catch((err) => {
        if (!cancelled) setError(err instanceof Error ? err.message : "Failed to load menu.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [restaurant, token, handleUnauthorized]);

  if (!restaurant) return null;

  const displayedDishes: MenuDishItem[] = (menu?.dishes ?? []).filter(
    (d) => !eligibleOnly || d.eligible,
  );

  const handleOrderViaGenie = async (dish: MenuDishItem) => {
    setOrderingDishId(dish.id);
    const conflictOtherRest = Boolean(
      cart?.restaurant_id && cart.restaurant_id !== dish.restaurant_id && cart.items.length > 0,
    );
    onClose();
    navigate("/genie");
    await orderDishViaGenie(dish.id, dish.name, restaurant.name, conflictOtherRest);
    setOrderingDishId(null);
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label={`${restaurant.name} Menu`}
    >
      <div className="flex max-h-[88vh] w-full max-w-3xl flex-col overflow-hidden rounded-2xl bg-white shadow-xl">
        <div className="flex items-start justify-between gap-4 border-b border-stone-200 p-5">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-bold text-stone-900">{restaurant.name}</h2>
              <Badge tone={restaurant.is_open ? "success" : "danger"}>
                {restaurant.is_open ? "Open" : "Closed"}
              </Badge>
            </div>
            <p className="mt-1 text-xs text-stone-500">
              {restaurant.cuisine} • {restaurant.city} • Hours: {restaurant.open_hours} • Rating:{" "}
              {restaurant.rating.toFixed(1)}
            </p>
            {menu && (
              <p className="mt-1 text-[11px] text-stone-500">{menu.eta_assumption}</p>
            )}
          </div>
          <button
            type="button"
            aria-label="Close menu"
            onClick={onClose}
            className="rounded-xl border border-stone-200 p-2 text-stone-500 hover:bg-stone-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex items-center justify-between border-b border-stone-100 bg-stone-50 px-5 py-2.5 text-xs">
          <span className="font-medium text-stone-700">
            {menu
              ? `${menu.eligible_dishes} of ${menu.total_dishes} dishes match your food selection`
              : "Loading menu..."}
          </span>
          <label className="inline-flex cursor-pointer items-center gap-2 font-medium text-stone-700">
            <input
              type="checkbox"
              checked={eligibleOnly}
              onChange={(e) => setEligibleOnly(e.target.checked)}
              className="rounded border-stone-300 text-[#E85D04]"
            />
            Show matching dishes only
          </label>
        </div>

        <div className="flex-1 overflow-y-auto p-5">
          {!restaurant.is_open && (
            <div className="mb-4 flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800">
              <AlertCircle className="h-4 w-4 shrink-0" />
              This restaurant is currently closed and cannot accept new orders.
            </div>
          )}

          {loading ? (
            <div className="flex items-center justify-center py-14 text-sm text-stone-500">
              <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#E85D04]" />
              Fetching authoritative menu from Twiggy backend...
            </div>
          ) : error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700">
              {error}
            </div>
          ) : (
            <div className="space-y-3">
              {displayedDishes.map((dish) => (
                <div
                  key={dish.id}
                  data-testid={`menu-dish-${dish.id}`}
                  className={`flex flex-col justify-between gap-3 rounded-xl border p-3.5 sm:flex-row sm:items-center ${
                    dish.eligible
                      ? "border-stone-200 bg-white"
                      : "border-stone-200 bg-stone-50/80 opacity-85"
                  }`}
                >
                  <div className="flex items-start gap-3">
                    <img
                      src={getDishImage(dish.name, restaurant.cuisine)}
                      alt={dish.name}
                      className="h-16 w-16 shrink-0 rounded-xl object-cover"
                    />
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <VegIndicator vegType={dish.veg_type} jainFriendly={dish.jain_friendly} />
                        <span className="font-semibold text-stone-900">{dish.name}</span>
                      </div>

                    <div className="flex flex-wrap items-center gap-3 text-xs text-stone-600">
                      <span className="font-bold text-stone-900">{formatINR(dish.price)}</span>
                      <span className="inline-flex items-center gap-1">
                        <Clock className="h-3.5 w-3.5 text-stone-400" />
                        {dish.eta_minutes}m delivery ({dish.prep_minutes}m prep)
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Star className="h-3.5 w-3.5 text-amber-500" />
                        {dish.rating.toFixed(1)}
                      </span>
                      <span className="inline-flex items-center gap-0.5 text-orange-700">
                        <Flame className="h-3.5 w-3.5" />
                        Spice {dish.spice_level}/5
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                      {dish.allergens.map((a) => (
                        <Badge key={a} tone="warning">
                          Contains {a}
                        </Badge>
                      ))}
                      {!dish.eligible && dish.ineligibility_reasons.length > 0 && (
                        <Badge tone="danger">
                          <ShieldAlert className="h-3 w-3" />
                          Restricted
                        </Badge>
                      )}
                    </div>
                  </div>
                </div>

                  <div className="shrink-0">
                    <button
                      type="button"
                      disabled={!restaurant.is_open || !dish.eligible || orderingDishId === dish.id}
                      onClick={() => void handleOrderViaGenie(dish)}
                      className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                        restaurant.is_open && dish.eligible
                          ? "bg-[#E85D04] text-white hover:bg-[#D9480F]"
                          : "cursor-not-allowed bg-stone-200 text-stone-500"
                      }`}
                    >
                      <Sparkles className="h-3.5 w-3.5" />
                      {!restaurant.is_open
                        ? "Closed"
                        : dish.eligible
                          ? "Add via Genie"
                          : "Restricted"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

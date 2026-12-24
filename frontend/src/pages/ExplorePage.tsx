import { useEffect, useMemo, useState } from "react";
import { AlertCircle, SlidersHorizontal, Store, UtensilsCrossed } from "lucide-react";
import { DishCard } from "../components/discovery/DishCard";
import { FoodModeSelector } from "../components/discovery/FoodModeSelector";
import { FoodSearchBar } from "../components/discovery/FoodSearchBar";
import { ReplaceCartConfirmModal } from "../components/cart/ReplaceCartConfirmModal";
import { MenuListModal } from "../components/restaurants/MenuList";
import { RestaurantGrid } from "../components/restaurants/RestaurantGrid";
import { useAuth } from "../context/AuthContext";
import { useFoodDiscovery } from "../context/FoodDiscoveryContext";
import { useGenie } from "../context/GenieContext";
import { useDebouncedValue } from "../hooks/useDebouncedValue";
import { discoverDishesApi, fetchRestaurantDetailApi, searchRestaurantsApi } from "../services/api";
import type { DiscoveredDishItem, RestaurantSummary } from "../types/api";
import { CITY_OPTIONS, CUISINE_OPTIONS } from "../utils/format";

export function ExplorePage() {
  const { token, handleUnauthorized } = useAuth();
  const {
    searchQuery,
    selectedCity,
    setSelectedCity,
    selectedCuisine,
    setSelectedCuisine,
    maxPrice,
    setMaxPrice,
    minRating,
    setMinRating,
    maxEta,
    setMaxEta,
    maxSpice,
    setMaxSpice,
    onlyOpen,
    setOnlyOpen,
    activeFoodMode,
    resetFilters,
  } = useFoodDiscovery();
  const { cart, isStreaming, orderDishViaGenie, changeCartQuantityViaGenie } = useGenie();

  const debouncedQuery = useDebouncedValue(searchQuery, 280);
  const [viewMode, setViewMode] = useState<"both" | "dishes" | "restaurants">("both");
  const [dishes, setDishes] = useState<DiscoveredDishItem[]>([]);
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [totalRestaurants, setTotalRestaurants] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedRestaurant, setSelectedRestaurant] = useState<RestaurantSummary | null>(null);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [pendingConflictDish, setPendingConflictDish] = useState<DiscoveredDishItem | null>(null);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);

    const cityParam = selectedCity === "all" ? undefined : selectedCity || undefined;

    Promise.all([
      discoverDishesApi(
        token,
        {
          city: selectedCity || "Bengaluru",
          q: debouncedQuery.trim() || undefined,
          cuisine: selectedCuisine || undefined,
          max_price: maxPrice ? Number(maxPrice) : undefined,
          min_rating: minRating ? Number(minRating) : undefined,
          max_eta: maxEta ? Number(maxEta) : undefined,
          max_spice: maxSpice !== "" ? Number(maxSpice) : undefined,
          is_open: onlyOpen ? true : undefined,
          sort_by: debouncedQuery.trim() ? "relevance" : "popular",
          diverse: false,
          limit: 24,
        },
        handleUnauthorized,
        controller.signal,
      ),
      searchRestaurantsApi(
        token,
        {
          city: cityParam,
          q: debouncedQuery.trim() || undefined,
          cuisine: selectedCuisine || undefined,
          max_price: maxPrice ? Number(maxPrice) : undefined,
          min_rating: minRating ? Number(minRating) : undefined,
          max_eta: maxEta ? Number(maxEta) : undefined,
          max_spice: maxSpice !== "" ? Number(maxSpice) : undefined,
          is_open: onlyOpen ? true : undefined,
          limit: 60,
        },
        handleUnauthorized,
        controller.signal,
      ),
    ])
      .then(([dishRes, restRes]) => {
        setDishes(dishRes.dishes);
        setRestaurants(restRes.restaurants);
        setTotalRestaurants(restRes.total);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        setError(err instanceof Error ? err.message : "Failed to load catalog results.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });

    return () => controller.abort();
  }, [
    token,
    selectedCity,
    debouncedQuery,
    selectedCuisine,
    maxPrice,
    minRating,
    maxEta,
    maxSpice,
    onlyOpen,
    activeFoodMode,
    handleUnauthorized,
  ]);

  const cartQtyByDishId = useMemo(() => {
    const map: Record<string, number> = {};
    for (const it of cart?.items ?? []) map[it.dish_id] = it.quantity;
    return map;
  }, [cart]);

  const handleOpenRestaurantId = async (restaurantId: string) => {
    if (!token) return;
    const hit = restaurants.find((r) => r.id === restaurantId);
    if (hit) {
      setSelectedRestaurant(hit);
      return;
    }
    try {
      const detail = await fetchRestaurantDetailApi(token, restaurantId, handleUnauthorized);
      setSelectedRestaurant({
        ...detail.restaurant,
        estimated_eta_minutes: detail.eta.eta_minutes,
        eta_range_minutes: [detail.eta.eta_minutes, detail.eta.eta_minutes],
        eta_is_estimate: detail.eta.is_estimate,
        eta_assumption: detail.eta.assumption,
        distance_km: detail.eta.distance_km,
        eligible_dish_count: detail.eligible_dish_count,
        min_eligible_price: null,
      });
    } catch {
      // ignore
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-3xl border border-stone-200/90 bg-white p-5 shadow-2xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold text-[#252525]">Explore Dishes &amp; Kitchens</h1>
            <p className="text-xs text-[#777777]">
              Showing {dishes.length} matching dishes and {totalRestaurants} kitchens.
            </p>
          </div>
          <FoodModeSelector compact={false} />
        </div>

        {/* Synchronized Search + Filter Bar */}
        <div className="mt-4 space-y-3">
          <div className="grid gap-3 lg:grid-cols-6">
            <div className="lg:col-span-2">
              <FoodSearchBar
                inputTestId="explore-search-input"
                placeholder="Search dish, cuisine, or restaurant..."
                onSelectRestaurantSuggestion={(rid) => void handleOpenRestaurantId(rid)}
              />
            </div>

            <select
              aria-label="City Filter"
              value={selectedCity}
              onChange={(e) => setSelectedCity(e.target.value)}
              className="h-12 rounded-2xl border border-stone-200 bg-white px-3.5 text-sm text-[#252525] focus:border-[#F47745] focus:outline-none"
            >
              <option value="all">All Cities</option>
              {CITY_OPTIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <select
              aria-label="Cuisine Filter"
              value={selectedCuisine}
              onChange={(e) => setSelectedCuisine(e.target.value)}
              className="h-12 rounded-2xl border border-stone-200 bg-white px-3.5 text-sm text-[#252525] focus:border-[#F47745] focus:outline-none"
            >
              <option value="">All Cuisines</option>
              {CUISINE_OPTIONS.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>

            <input
              type="number"
              min={1}
              placeholder="Max Price (₹)"
              value={maxPrice}
              onChange={(e) => setMaxPrice(e.target.value)}
              className="h-12 rounded-2xl border border-stone-200 px-3.5 text-sm focus:border-[#F47745] focus:outline-none"
            />

            <input
              type="number"
              min={1}
              placeholder="Max ETA (mins)"
              value={maxEta}
              onChange={(e) => setMaxEta(e.target.value)}
              className="h-12 rounded-2xl border border-stone-200 px-3.5 text-sm focus:border-[#F47745] focus:outline-none"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-1 text-xs text-stone-600">
            <div className="flex flex-wrap items-center gap-4">
              <label className="inline-flex items-center gap-1.5">
                <SlidersHorizontal className="h-3.5 w-3.5 text-[#F47745]" />
                <span>Min Rating:</span>
                <select
                  value={minRating}
                  onChange={(e) => setMinRating(e.target.value)}
                  className="rounded-lg border border-stone-200 bg-white px-2 py-1"
                >
                  <option value="">Any</option>
                  <option value="3.5">3.5+</option>
                  <option value="4.0">4.0+</option>
                  <option value="4.5">4.5+</option>
                </select>
              </label>

              <label className="inline-flex items-center gap-1.5">
                <span>Max Spice:</span>
                <select
                  value={maxSpice}
                  onChange={(e) => setMaxSpice(e.target.value)}
                  className="rounded-lg border border-stone-200 bg-white px-2 py-1"
                >
                  <option value="">Any (0-5)</option>
                  <option value="0">0 (Zero spice)</option>
                  <option value="2">≤ 2 (Mild)</option>
                  <option value="3">≤ 3 (Medium)</option>
                </select>
              </label>

              <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium">
                <input
                  type="checkbox"
                  checked={onlyOpen}
                  onChange={(e) => setOnlyOpen(e.target.checked)}
                  className="rounded border-stone-300 text-[#F47745]"
                />
                Open now only
              </label>

              <button
                type="button"
                onClick={resetFilters}
                className="font-semibold text-[#E96A32] hover:underline"
              >
                Reset
              </button>
            </div>

            <div className="inline-flex rounded-xl border border-stone-200 bg-[#FAF7F2] p-0.5">
              {(["both", "dishes", "restaurants"] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setViewMode(tab)}
                  className={`rounded-lg px-3 py-1 text-xs font-semibold capitalize transition ${
                    viewMode === tab
                      ? "bg-white text-[#252525] shadow-2xs"
                      : "text-stone-500 hover:text-[#252525]"
                  }`}
                >
                  {tab === "both" ? "All Results" : tab}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {error}
        </div>
      )}

      {viewMode !== "restaurants" && dishes.length > 0 && (
        <section className="space-y-3">
          <h2 className="flex items-center gap-2 text-base font-bold text-[#252525]">
            <UtensilsCrossed className="h-4 w-4 text-[#F47745]" />
            Matching Dishes ({dishes.length})
          </h2>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
            {dishes.map((dish) => (
              <DishCard
                key={dish.id}
                dish={dish}
                cartQuantity={cartQtyByDishId[dish.id] ?? 0}
                adding={isStreaming && addingDishId === dish.id}
                onAdd={(d) => {
                  const conflict = Boolean(
                    cart?.restaurant_id &&
                      cart.restaurant_id !== d.restaurant_id &&
                      cart.items.length > 0,
                  );
                  if (conflict) {
                    setPendingConflictDish(d);
                    return;
                  }
                  setAddingDishId(d.id);
                  void orderDishViaGenie(d.id, d.name, d.restaurant_name, false).finally(() =>
                    setAddingDishId(null),
                  );
                }}
                onUpdateQty={(d, qty) => {
                  setAddingDishId(d.id);
                  void changeCartQuantityViaGenie(d.id, qty).finally(() => setAddingDishId(null));
                }}
                onOpenRestaurant={(d) => void handleOpenRestaurantId(d.restaurant_id)}
              />
            ))}
          </div>
        </section>
      )}

      {viewMode !== "dishes" && (
        <section className="space-y-3">
          <h2 className="flex items-center gap-2 text-base font-bold text-[#252525]">
            <Store className="h-4 w-4 text-[#F47745]" />
            Restaurants ({totalRestaurants})
          </h2>
          <RestaurantGrid
            restaurants={restaurants}
            loading={loading}
            onSelectRestaurant={(rest) => setSelectedRestaurant(rest)}
          />
        </section>
      )}

      <ReplaceCartConfirmModal
        open={Boolean(pendingConflictDish)}
        currentRestaurantName={cart?.restaurant_name}
        nextDishName={pendingConflictDish?.name ?? ""}
        nextRestaurantName={pendingConflictDish?.restaurant_name ?? ""}
        onCancel={() => setPendingConflictDish(null)}
        onConfirm={() => {
          if (!pendingConflictDish) return;
          const d = pendingConflictDish;
          setPendingConflictDish(null);
          setAddingDishId(d.id);
          void orderDishViaGenie(d.id, d.name, d.restaurant_name, true).finally(() =>
            setAddingDishId(null),
          );
        }}
      />

      <MenuListModal restaurant={selectedRestaurant} onClose={() => setSelectedRestaurant(null)} />
    </div>
  );
}

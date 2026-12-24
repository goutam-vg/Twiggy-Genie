import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  Flame,
  Heart,
  MapPin,
  SearchX,
  ShoppingBag,
  Sparkles,
  Store,
  Timer,
  Utensils,
} from "lucide-react";
import { Link } from "react-router-dom";
import { DishCard } from "../components/discovery/DishCard";
import { FoodModeSelector } from "../components/discovery/FoodModeSelector";
import { FoodSearchBar } from "../components/discovery/FoodSearchBar";
import { MenuListModal } from "../components/restaurants/MenuList";
import { RestaurantGrid } from "../components/restaurants/RestaurantGrid";
import { ReplaceCartConfirmModal } from "../components/cart/ReplaceCartConfirmModal";
import { useAuth } from "../context/AuthContext";
import { useFoodDiscovery } from "../context/FoodDiscoveryContext";
import { useGenie } from "../context/GenieContext";
import { useDebouncedValue } from "../hooks/useDebouncedValue";
import {
  discoverDishesApi,
  fetchOrdersApi,
  fetchRestaurantDetailApi,
  searchRestaurantsApi,
} from "../services/api";
import { FOOD_CATEGORIES } from "../services/foodImages";
import type { DiscoveredDishItem, OrderResponse, RestaurantSummary } from "../types/api";
import { CITY_OPTIONS, formatINR } from "../utils/format";

function DishSectionSkeleton() {
  return (
    <div className="grid grid-cols-2 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <div
          key={i}
          className="h-64 animate-pulse rounded-2xl border border-stone-200/70 bg-white p-3"
        >
          <div className="h-36 rounded-xl bg-stone-100" />
          <div className="mt-3 h-4 w-3/4 rounded bg-stone-100" />
          <div className="mt-2 h-3 w-1/2 rounded bg-stone-100" />
        </div>
      ))}
    </div>
  );
}

export function HomePage() {
  const { token, user, handleUnauthorized } = useAuth();
  const {
    searchQuery,
    selectedCategory,
    setSelectedCategory,
    selectedCity,
    setSelectedCity,
    activeFoodMode,
    switchFoodMode,
    resetFilters,
  } = useFoodDiscovery();
  const {
    cart,
    isStreaming,
    orderDishViaGenie,
    changeCartQuantityViaGenie,
  } = useGenie();

  const debouncedQuery = useDebouncedValue(searchQuery, 260);
  const isFiltered = Boolean(debouncedQuery.trim() || selectedCategory);

  const [popularDishes, setPopularDishes] = useState<DiscoveredDishItem[]>([]);
  const [trendingDishes, setTrendingDishes] = useState<DiscoveredDishItem[]>([]);
  const [quickDishes, setQuickDishes] = useState<DiscoveredDishItem[]>([]);
  const [filteredDishes, setFilteredDishes] = useState<DiscoveredDishItem[]>([]);
  const [matchingRestaurants, setMatchingRestaurants] = useState<RestaurantSummary[]>([]);
  const [exploreRestaurants, setExploreRestaurants] = useState<RestaurantSummary[]>([]);
  const [orders, setOrders] = useState<OrderResponse[]>([]);

  const [loadingFeed, setLoadingFeed] = useState(true);
  const [loadingSearch, setLoadingSearch] = useState(false);
  const [addingDishId, setAddingDishId] = useState<string | null>(null);
  const [selectedRestaurant, setSelectedRestaurant] = useState<RestaurantSummary | null>(null);
  const [pendingConflictDish, setPendingConflictDish] = useState<DiscoveredDishItem | null>(null);

  // Fetch default food-first feed sections + restaurants + order history whenever city or activeFoodMode changes
  useEffect(() => {
    if (!token || !user) return;
    const controller = new AbortController();
    setLoadingFeed(true);

    const cityParam = selectedCity || user.profile.city;
    Promise.all([
      discoverDishesApi(
        token,
        { city: cityParam, sort_by: "popular", diverse: true, limit: 24 },
        handleUnauthorized,
        controller.signal,
      ),
      discoverDishesApi(
        token,
        { city: cityParam, sort_by: "quick", diverse: true, limit: 8 },
        handleUnauthorized,
        controller.signal,
      ),
      searchRestaurantsApi(
        token,
        { city: cityParam === "all" ? undefined : cityParam, is_open: true, limit: 6 },
        handleUnauthorized,
        controller.signal,
      ),
      fetchOrdersApi(token, handleUnauthorized),
    ])
      .then(([popRes, quickRes, restRes, ordRes]) => {
        const allPop = popRes.dishes;
        setPopularDishes(allPop.slice(0, 8));
        // Trending near you: showcase diverse highly rated dishes after popular row cleanly
        const popIds = new Set(allPop.slice(0, 8).map((d) => d.id));
        const trendingPool = allPop.filter((d) => !popIds.has(d.id));
        setTrendingDishes((trendingPool.length >= 4 ? trendingPool : allPop).slice(0, 8));
        setQuickDishes(quickRes.dishes.slice(0, 4));
        setExploreRestaurants(restRes.restaurants);
        setOrders(ordRes.orders);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingFeed(false);
      });

    return () => controller.abort();
  }, [token, user, selectedCity, activeFoodMode, handleUnauthorized]);

  // Fetch search or category results dynamically from backend
  useEffect(() => {
    if (!token || !user || !isFiltered) {
      setFilteredDishes([]);
      setMatchingRestaurants([]);
      return;
    }
    const controller = new AbortController();
    setLoadingSearch(true);

    discoverDishesApi(
      token,
      {
        city: selectedCity || user.profile.city,
        q: debouncedQuery.trim() || undefined,
        category: selectedCategory || undefined,
        sort_by: debouncedQuery.trim() ? "relevance" : "popular",
        diverse: false,
        limit: 40,
      },
      handleUnauthorized,
      controller.signal,
    )
      .then((res) => {
        setFilteredDishes(res.dishes);
        setMatchingRestaurants(res.matching_restaurants);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingSearch(false);
      });

    return () => controller.abort();
  }, [
    token,
    user,
    isFiltered,
    debouncedQuery,
    selectedCategory,
    selectedCity,
    activeFoodMode,
    handleUnauthorized,
  ]);

  // Derive "Your Favourites" from real user order history matched against available dishes
  const favouriteDishes = useMemo(() => {
    if (!orders.length) return [];
    const orderedIds = new Set<string>();
    const orderedNames = new Set<string>();
    for (const ord of orders) {
      for (const it of ord.items) {
        orderedIds.add(it.dish_id);
        orderedNames.add(it.dish_name.toLowerCase());
      }
    }
    const pool = [...popularDishes, ...trendingDishes, ...quickDishes];
    const seen = new Set<string>();
    const matched: DiscoveredDishItem[] = [];
    for (const d of pool) {
      if (seen.has(d.id)) continue;
      if (orderedIds.has(d.id) || orderedNames.has(d.name.toLowerCase())) {
        seen.add(d.id);
        matched.push(d);
      }
      if (matched.length >= 4) break;
    }
    return matched;
  }, [orders, popularDishes, trendingDishes, quickDishes]);

  const cartQtyByDishId = useMemo(() => {
    const map: Record<string, number> = {};
    for (const it of cart?.items ?? []) {
      map[it.dish_id] = it.quantity;
    }
    return map;
  }, [cart]);

  const openMenuForDish = async (dish: DiscoveredDishItem) => {
    if (!token) return;
    const found =
      exploreRestaurants.find((r) => r.id === dish.restaurant_id) ||
      matchingRestaurants.find((r) => r.id === dish.restaurant_id);
    if (found) {
      setSelectedRestaurant(found);
      return;
    }
    try {
      const detail = await fetchRestaurantDetailApi(token, dish.restaurant_id, handleUnauthorized);
      setSelectedRestaurant({
        ...detail.restaurant,
        estimated_eta_minutes: detail.eta.eta_minutes,
        eta_range_minutes: [detail.eta.eta_minutes, detail.eta.eta_minutes],
        eta_is_estimate: detail.eta.is_estimate,
        eta_assumption: detail.eta.assumption,
        distance_km: detail.eta.distance_km,
        eligible_dish_count: detail.eligible_dish_count,
        min_eligible_price: dish.price,
      });
    } catch {
      // ignore transient error
    }
  };

  const handleOpenRestaurantId = async (restaurantId: string) => {
    if (!token) return;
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

  const executeAddDish = async (dish: DiscoveredDishItem, replaceCart = false) => {
    const hasConflict =
      !replaceCart &&
      Boolean(cart?.restaurant_id && cart.restaurant_id !== dish.restaurant_id && cart.items.length > 0);
    if (hasConflict) {
      setPendingConflictDish(dish);
      return;
    }
    setAddingDishId(dish.id);
    try {
      await orderDishViaGenie(dish.id, dish.name, dish.restaurant_name, replaceCart);
    } finally {
      setAddingDishId(null);
    }
  };

  const handleUpdateQty = async (dish: DiscoveredDishItem, nextQty: number) => {
    setAddingDishId(dish.id);
    try {
      await changeCartQuantityViaGenie(dish.id, nextQty);
    } finally {
      setAddingDishId(null);
    }
  };

  const firstName = user?.name?.split(" ")[0] ?? "Foodie";

  return (
    <div className="space-y-8 pb-20">
      {/* Compact Food-First Discovery Header */}
      <section className="rounded-3xl border border-orange-200/70 bg-white p-4 shadow-2xs sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-extrabold tracking-tight text-[#252525] sm:text-2xl">
              What can I eat today, {firstName}?
            </h1>
            <p className="mt-0.5 text-xs text-[#777777] sm:text-sm">
              Fresh dishes near you, matched to your taste and delivered fast.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <label className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-[#FFF8F0] px-3 py-1.5 text-xs font-semibold text-[#252525]">
              <MapPin className="h-3.5 w-3.5 text-[#F47745]" />
              <select
                aria-label="Delivery city"
                value={selectedCity}
                onChange={(e) => setSelectedCity(e.target.value)}
                className="bg-transparent font-semibold text-[#252525] focus:outline-none"
              >
                {CITY_OPTIONS.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
                <option value="all">All Cities</option>
              </select>
            </label>

            {user?.profile.allergens.length ? (
              <span className="rounded-xl bg-emerald-50 px-3 py-1.5 text-xs font-medium text-emerald-800">
                Safely excluding {user.profile.allergens.join(", ")}
              </span>
            ) : null}
          </div>
        </div>

        {/* Prominent Search Bar + Synchronized Veg / Non-Veg Food Mode Selector */}
        <div className="mt-4 flex flex-col gap-3 lg:flex-row lg:items-center">
          <div className="flex-1">
            <FoodSearchBar
              onSelectRestaurantSuggestion={(rid) => void handleOpenRestaurantId(rid)}
            />
          </div>
          <FoodModeSelector />
        </div>

        {/* Horizontally Scrollable Food Categories */}
        <div className="mt-5">
          <div className="mb-2.5 flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-[#777777]">
              Browse by craving
            </span>
            {selectedCategory && (
              <button
                type="button"
                onClick={() => setSelectedCategory(null)}
                className="text-xs font-semibold text-[#E96A32] hover:underline"
              >
                Clear category
              </button>
            )}
          </div>

          <div className="no-scrollbar flex gap-3 overflow-x-auto pb-1">
            {FOOD_CATEGORIES.map((cat) => {
              const active = selectedCategory === cat.queryCategory;
              return (
                <button
                  key={cat.id}
                  type="button"
                  data-testid={`category-pill-${cat.id}`}
                  onClick={() =>
                    setSelectedCategory(active ? null : cat.queryCategory)
                  }
                  className={`group flex w-22 shrink-0 flex-col items-center gap-1.5 rounded-2xl p-2 text-center transition sm:w-24 ${
                    active
                      ? "bg-[#FFF8F0] ring-2 ring-[#F47745]"
                      : "hover:bg-[#FFF8F0]/70"
                  }`}
                >
                  <div className="h-14 w-14 overflow-hidden rounded-full border border-stone-200 shadow-2xs sm:h-16 sm:w-16">
                    <img
                      src={cat.image}
                      alt={cat.label}
                      loading="lazy"
                      className="h-full w-full object-cover transition duration-300 group-hover:scale-105"
                    />
                  </div>
                  <span
                    className={`line-clamp-1 text-xs font-semibold ${
                      active ? "text-[#E96A32]" : "text-[#252525]"
                    }`}
                  >
                    {cat.label}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      </section>

      {/* ACTIVE SEARCH OR CATEGORY FILTER RESULTS (DISHS FIRST) */}
      {isFiltered ? (
        <section className="space-y-6" data-testid="search-results-section">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-xl font-bold text-[#252525]">
                {selectedCategory ? `${selectedCategory} dishes` : `Results for "${debouncedQuery.trim()}"`}
              </h2>
              <p className="text-xs text-[#777777]">
                {loadingSearch
                  ? "Finding matching dishes..."
                  : `${filteredDishes.length} matching dish${filteredDishes.length === 1 ? "" : "es"}`}
              </p>
            </div>
            <button
              type="button"
              onClick={resetFilters}
              className="rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-semibold text-[#555555] hover:border-[#F47745] hover:text-[#E96A32]"
            >
              Reset search
            </button>
          </div>

          {loadingSearch ? (
            <DishSectionSkeleton />
          ) : filteredDishes.length === 0 ? (
            <div
              data-testid="search-empty-state"
              className="rounded-3xl border border-dashed border-stone-300 bg-white p-10 text-center"
            >
              <SearchX className="mx-auto mb-3 h-10 w-10 text-stone-300" />
              <h3 className="text-base font-bold text-[#252525]">No matching dishes found</h3>
              <p className="mx-auto mt-1 max-w-md text-xs text-[#777777]">
                Try clearing your search, browsing across all cities, or switching food mode to
                see more delicious dishes.
              </p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {activeFoodMode !== "all" && (
                  <button
                    type="button"
                    onClick={() => void switchFoodMode("all")}
                    className="rounded-xl bg-[#F47745] px-4 py-2 text-xs font-semibold text-white hover:bg-[#E96A32]"
                  >
                    Switch to All Foods
                  </button>
                )}
                {selectedCity !== "all" && (
                  <button
                    type="button"
                    onClick={() => setSelectedCity("all")}
                    className="rounded-xl border border-stone-200 bg-[#FFF8F0] px-4 py-2 text-xs font-semibold text-[#252525] hover:border-[#F47745]"
                  >
                    Search All Cities
                  </button>
                )}
                <button
                  type="button"
                  onClick={resetFilters}
                  className="rounded-xl border border-stone-200 bg-white px-4 py-2 text-xs font-semibold text-[#555555]"
                >
                  Clear Filters
                </button>
              </div>
            </div>
          ) : (
            <div
              data-testid="filtered-dishes-grid"
              className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4"
            >
              {filteredDishes.map((dish) => (
                <DishCard
                  key={dish.id}
                  dish={dish}
                  cartQuantity={cartQtyByDishId[dish.id] ?? 0}
                  adding={isStreaming && addingDishId === dish.id}
                  onAdd={(d) => void executeAddDish(d)}
                  onUpdateQty={(d, qty) => void handleUpdateQty(d, qty)}
                  onOpenRestaurant={(d) => void openMenuForDish(d)}
                />
              ))}
            </div>
          )}

          {matchingRestaurants.length > 0 && (
            <div className="space-y-3 pt-2">
              <h3 className="flex items-center gap-2 text-base font-bold text-[#252525]">
                <Store className="h-4 w-4 text-[#F47745]" />
                Matching Restaurants
              </h3>
              <RestaurantGrid
                restaurants={matchingRestaurants}
                loading={false}
                onSelectRestaurant={(r) => setSelectedRestaurant(r)}
              />
            </div>
          )}
        </section>
      ) : (
        <>
          {/* PRIMARY FOOD-FIRST SECTION: POPULAR DISHES NEAR YOU */}
          <section className="space-y-4" data-testid="popular-dishes-section">
            <div className="flex items-end justify-between gap-2">
              <div>
                <h2 className="text-xl font-extrabold tracking-tight text-[#252525]">
                  Popular dishes near you
                </h2>
                <p className="text-xs text-[#777777] sm:text-sm">
                  Discover something delicious today.
                </p>
              </div>
              <Link
                to="/explore"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#E96A32] hover:underline"
              >
                Explore menu <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            {loadingFeed ? (
              <DishSectionSkeleton />
            ) : (
              <div
                data-testid="popular-dishes-grid"
                className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4"
              >
                {popularDishes.map((dish) => (
                  <DishCard
                    key={dish.id}
                    dish={dish}
                    cartQuantity={cartQtyByDishId[dish.id] ?? 0}
                    adding={isStreaming && addingDishId === dish.id}
                    onAdd={(d) => void executeAddDish(d)}
                    onUpdateQty={(d, qty) => void handleUpdateQty(d, qty)}
                    onOpenRestaurant={(d) => void openMenuForDish(d)}
                  />
                ))}
              </div>
            )}
          </section>

          {/* SECTION A: TRENDING NEAR YOU */}
          {trendingDishes.length > 0 && (
            <section className="space-y-4">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-bold text-[#252525]">
                  <Flame className="h-5 w-5 text-[#F47745]" />
                  Trending near you
                </h2>
                <p className="text-xs text-[#777777]">Top-rated customer favourites around {selectedCity}.</p>
              </div>
              <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
                {trendingDishes.slice(0, 4).map((dish) => (
                  <DishCard
                    key={`trend-${dish.id}`}
                    dish={dish}
                    cartQuantity={cartQtyByDishId[dish.id] ?? 0}
                    adding={isStreaming && addingDishId === dish.id}
                    onAdd={(d) => void executeAddDish(d)}
                    onUpdateQty={(d, qty) => void handleUpdateQty(d, qty)}
                    onOpenRestaurant={(d) => void openMenuForDish(d)}
                  />
                ))}
              </div>
            </section>
          )}

          {/* SECTION B: QUICK BITES */}
          {quickDishes.length > 0 && (
            <section className="space-y-4">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-bold text-[#252525]">
                  <Timer className="h-5 w-5 text-emerald-600" />
                  Quick bites
                </h2>
                <p className="text-xs text-[#777777]">Shortest prep &amp; fastest delivery to your doorstep.</p>
              </div>
              <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
                {quickDishes.map((dish) => (
                  <DishCard
                    key={`quick-${dish.id}`}
                    dish={dish}
                    cartQuantity={cartQtyByDishId[dish.id] ?? 0}
                    adding={isStreaming && addingDishId === dish.id}
                    onAdd={(d) => void executeAddDish(d)}
                    onUpdateQty={(d, qty) => void handleUpdateQty(d, qty)}
                    onOpenRestaurant={(d) => void openMenuForDish(d)}
                  />
                ))}
              </div>
            </section>
          )}

          {/* SECTION C: YOUR FAVOURITES (ONLY WHEN REAL HISTORY EXISTS) */}
          {favouriteDishes.length > 0 && (
            <section className="space-y-4">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-bold text-[#252525]">
                  <Heart className="h-5 w-5 fill-[#F47745] text-[#F47745]" />
                  Your favourites
                </h2>
                <p className="text-xs text-[#777777]">Quickly reorder dishes you loved recently.</p>
              </div>
              <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
                {favouriteDishes.map((dish) => (
                  <DishCard
                    key={`fav-${dish.id}`}
                    dish={dish}
                    cartQuantity={cartQtyByDishId[dish.id] ?? 0}
                    adding={isStreaming && addingDishId === dish.id}
                    onAdd={(d) => void executeAddDish(d)}
                    onUpdateQty={(d, qty) => void handleUpdateQty(d, qty)}
                    onOpenRestaurant={(d) => void openMenuForDish(d)}
                  />
                ))}
              </div>
            </section>
          )}

          {/* SECTION D: EXPLORE RESTAURANTS (SECONDARY BELOW FOOD SECTIONS) */}
          <section className="space-y-4" data-testid="explore-restaurants-section">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="flex items-center gap-2 text-lg font-bold text-[#252525]">
                  <Utensils className="h-5 w-5 text-[#F47745]" />
                  Explore restaurants
                </h2>
                <p className="text-xs text-[#777777]">
                  Browse full menus from popular kitchens in {selectedCity === "all" ? "India" : selectedCity}.
                </p>
              </div>
              <Link
                to="/explore"
                className="inline-flex items-center gap-1 text-xs font-semibold text-[#E96A32] hover:underline"
              >
                View all <ArrowRight className="h-3.5 w-3.5" />
              </Link>
            </div>

            <RestaurantGrid
              restaurants={exploreRestaurants}
              loading={loadingFeed}
              onSelectRestaurant={(r) => setSelectedRestaurant(r)}
            />
          </section>

          {/* SECTION E: ASK GENIE PROMOTIONAL CARD (WARM CREAM + CORAL) */}
          <section className="rounded-3xl border border-orange-200/80 bg-gradient-to-r from-[#FFF8F0] via-white to-[#FFEBE0] p-6 shadow-2xs sm:p-8">
            <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-center">
              <div className="max-w-xl">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-orange-100 px-3 py-1 text-xs font-bold text-[#E96A32]">
                  <Sparkles className="h-3.5 w-3.5" />
                  Twiggy Genie
                </span>
                <h2 className="mt-2.5 text-xl font-extrabold text-[#252525] sm:text-2xl">
                  Not sure what to eat?
                </h2>
                <p className="mt-1 text-sm text-[#666666]">
                  Tell Genie what you&apos;re craving and discover your next favourite meal.
                </p>
              </div>

              <Link
                to="/genie"
                data-testid="home-chat-genie-btn"
                className="inline-flex shrink-0 items-center gap-2 rounded-2xl bg-[#F47745] px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-[#E96A32]"
              >
                <Sparkles className="h-4 w-4" />
                Chat with Genie
              </Link>
            </div>
          </section>
        </>
      )}

      {/* Floating Cart Summary Pill on Home */}
      {cart && cart.items.length > 0 && (
        <div className="fixed inset-x-4 bottom-4 z-30 mx-auto max-w-2xl">
          <div className="flex items-center justify-between gap-3 rounded-2xl bg-[#252525] px-4 py-3 text-white shadow-xl">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#F47745] text-white">
                <ShoppingBag className="h-4.5 w-4.5" />
              </span>
              <div>
                <p className="text-xs font-bold">
                  {cart.item_count} item{cart.item_count === 1 ? "" : "s"} • {formatINR(cart.subtotal)}
                </p>
                <p className="text-[11px] text-stone-300">{cart.restaurant_name}</p>
              </div>
            </div>
            <Link
              to="/genie"
              className="inline-flex items-center gap-1.5 rounded-xl bg-[#F47745] px-3.5 py-2 text-xs font-bold text-white hover:bg-[#E96A32]"
            >
              Checkout with Genie
              <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        </div>
      )}

      {/* Single-Restaurant Cart Conflict Prompt */}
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
          void executeAddDish(d, true);
        }}
      />

      <MenuListModal restaurant={selectedRestaurant} onClose={() => setSelectedRestaurant(null)} />
    </div>
  );
}

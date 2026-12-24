import { useEffect, useRef, useState } from "react";
import { Clock, Search, Store, Trash2, Utensils, X } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useFoodDiscovery } from "../../context/FoodDiscoveryContext";
import { useDebouncedValue } from "../../hooks/useDebouncedValue";
import { fetchDishSuggestionsApi } from "../../services/api";
import type { SearchSuggestionItem } from "../../types/api";

const POPULAR_SEARCH_CHIPS = [
  "Masala Dosa",
  "Paneer Biryani",
  "Butter Chicken",
  "South Indian",
  "Desserts",
  "Pav Bhaji",
];

export function FoodSearchBar({
  placeholder = "Search for dishes, cuisines or restaurants...",
  onSubmitQuery,
  onSelectRestaurantSuggestion,
  autoFocus = false,
  inputTestId = "food-search-input",
}: {
  placeholder?: string;
  onSubmitQuery?: (q: string) => void;
  onSelectRestaurantSuggestion?: (restaurantId: string, label: string) => void;
  autoFocus?: boolean;
  inputTestId?: string;
}) {
  const { token, handleUnauthorized } = useAuth();
  const {
    searchQuery,
    setSearchQuery,
    selectedCity,
    setSelectedCategory,
    setSelectedCuisine,
    recentSearches,
    addRecentSearch,
    clearRecentSearches,
  } = useFoodDiscovery();

  const [open, setOpen] = useState(false);
  const [suggestions, setSuggestions] = useState<SearchSuggestionItem[]>([]);
  const debounced = useDebouncedValue(searchQuery, 220);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  useEffect(() => {
    if (!token || !open) return;
    const controller = new AbortController();
    fetchDishSuggestionsApi(token, debounced, selectedCity, handleUnauthorized, controller.signal)
      .then((res) => setSuggestions(res.suggestions))
      .catch(() => {
        // ignore abort/transient errors cleanly
      });
    return () => controller.abort();
  }, [token, debounced, selectedCity, open, handleUnauthorized]);

  const applySelection = (label: string, item?: SearchSuggestionItem) => {
    setSearchQuery(label);
    setSelectedCategory(null);
    if (item?.kind === "cuisine") {
      setSelectedCuisine(label);
    } else {
      setSelectedCuisine("");
    }
    addRecentSearch(label);
    setOpen(false);
    if (item?.kind === "restaurant" && item.restaurant_id && onSelectRestaurantSuggestion) {
      onSelectRestaurantSuggestion(item.restaurant_id, label);
    } else {
      onSubmitQuery?.(label);
    }
  };

  return (
    <div ref={containerRef} className="relative w-full">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const trimmed = searchQuery.trim();
          if (trimmed) addRecentSearch(trimmed);
          setOpen(false);
          onSubmitQuery?.(trimmed);
        }}
        className="relative flex items-center"
      >
        <Search className="pointer-events-none absolute left-4 h-5 w-5 text-[#F47745]" />
        <input
          type="text"
          autoFocus={autoFocus}
          value={searchQuery}
          onFocus={() => setOpen(true)}
          onChange={(e) => {
            setSearchQuery(e.target.value);
            setOpen(true);
          }}
          data-testid={inputTestId}
          aria-label="Search for dishes, cuisines or restaurants"
          placeholder={placeholder}
          className="h-12 w-full rounded-2xl border border-stone-200 bg-white pl-12 pr-11 text-sm text-[#252525] placeholder:text-[#8E8E93] shadow-xs transition focus:border-[#F47745] focus:ring-3 focus:ring-[#F47745]/15 focus:outline-none sm:h-13 sm:text-[15px]"
        />
        {searchQuery && (
          <button
            type="button"
            data-testid="clear-search-btn"
            aria-label="Clear search"
            onClick={() => {
              setSearchQuery("");
              setSelectedCuisine("");
              setOpen(false);
            }}
            className="absolute right-3 flex h-7 w-7 items-center justify-center rounded-full text-stone-400 transition hover:bg-stone-100 hover:text-stone-700"
          >
            <X className="h-4 w-4" />
          </button>
        )}
      </form>

      {open && (
        <div
          data-testid="search-suggestions-dropdown"
          className="absolute inset-x-0 top-[calc(100%+0.45rem)] z-40 overflow-hidden rounded-2xl border border-stone-200 bg-white shadow-xl"
        >
          {!searchQuery.trim() && recentSearches.length > 0 && (
            <div className="border-b border-stone-100 p-3">
              <div className="mb-2 flex items-center justify-between text-[11px] font-semibold uppercase tracking-wide text-stone-400">
                <span>Recent Searches</span>
                <button
                  type="button"
                  onClick={clearRecentSearches}
                  className="inline-flex items-center gap-1 text-[11px] font-medium normal-case text-stone-500 hover:text-rose-600"
                >
                  <Trash2 className="h-3 w-3" />
                  Clear
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {recentSearches.map((term) => (
                  <button
                    key={term}
                    type="button"
                    onClick={() => applySelection(term)}
                    className="inline-flex items-center gap-1 rounded-full border border-stone-200 bg-[#FFF8F0] px-3 py-1 text-xs font-medium text-[#252525] hover:border-[#F47745]"
                  >
                    <Clock className="h-3 w-3 text-[#F47745]" />
                    {term}
                  </button>
                ))}
              </div>
            </div>
          )}

          {suggestions.length > 0 && (
            <div className="max-h-72 divide-y divide-stone-100 overflow-y-auto">
              {suggestions.map((item) => (
                <button
                  key={`${item.kind}:${item.label}`}
                  type="button"
                  data-testid="search-suggestion-item"
                  onClick={() => applySelection(item.label, item)}
                  className="flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left transition hover:bg-[#FFF8F0]"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-orange-50 text-[#E96A32]">
                      {item.kind === "restaurant" ? (
                        <Store className="h-4 w-4" />
                      ) : (
                        <Utensils className="h-4 w-4" />
                      )}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-[#252525]">{item.label}</p>
                      {item.subtitle && (
                        <p className="truncate text-xs text-[#777777]">{item.subtitle}</p>
                      )}
                    </div>
                  </div>
                  <span className="shrink-0 rounded-full bg-stone-100 px-2 py-0.5 text-[10px] font-semibold capitalize text-stone-600">
                    {item.kind}
                  </span>
                </button>
              ))}
            </div>
          )}

          {!searchQuery.trim() && (
            <div className="border-t border-stone-100 bg-stone-50/70 p-3">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-stone-400">
                Popular Cravings
              </p>
              <div className="flex flex-wrap gap-1.5">
                {POPULAR_SEARCH_CHIPS.map((chip) => (
                  <button
                    key={chip}
                    type="button"
                    onClick={() => applySelection(chip)}
                    className="rounded-full border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-[#252525] transition hover:border-[#F47745] hover:text-[#E96A32]"
                  >
                    {chip}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

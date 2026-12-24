import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useAuth } from "./AuthContext";
import type { FoodMode } from "../types/api";

interface FoodDiscoveryContextValue {
  searchQuery: string;
  setSearchQuery: (q: string) => void;
  selectedCategory: string | null;
  setSelectedCategory: (cat: string | null) => void;
  selectedCity: string;
  setSelectedCity: (city: string) => void;
  selectedCuisine: string;
  setSelectedCuisine: (cuisine: string) => void;
  maxPrice: string;
  setMaxPrice: (val: string) => void;
  minRating: string;
  setMinRating: (val: string) => void;
  maxEta: string;
  setMaxEta: (val: string) => void;
  maxSpice: string;
  setMaxSpice: (val: string) => void;
  onlyOpen: boolean;
  setOnlyOpen: (val: boolean) => void;
  recentSearches: string[];
  addRecentSearch: (term: string) => void;
  clearRecentSearches: () => void;
  resetFilters: () => void;
  activeFoodMode: FoodMode;
  modeUpdating: boolean;
  switchFoodMode: (mode: FoodMode | null) => Promise<void>;
}

const FoodDiscoveryContext = createContext<FoodDiscoveryContextValue | null>(null);

const RECENT_SEARCH_SESSION_KEY = "twiggy_recent_searches_v1";

function readRecentSearches(): string[] {
  try {
    const raw = window.sessionStorage.getItem(RECENT_SEARCH_SESSION_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed)
      ? parsed.filter((x): x is string => typeof x === "string" && x.trim().length > 0).slice(0, 6)
      : [];
  } catch {
    return [];
  }
}

export function FoodDiscoveryProvider({ children }: { children: ReactNode }) {
  const { user, effectiveFoodMode, setFoodMode } = useAuth();

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedCategory, setSelectedCategory] = useState<string | null>(null);
  const [selectedCity, setSelectedCity] = useState(user?.profile.city ?? "Bengaluru");
  const [selectedCuisine, setSelectedCuisine] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minRating, setMinRating] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [maxSpice, setMaxSpice] = useState("");
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [recentSearches, setRecentSearches] = useState<string[]>(readRecentSearches);
  const [modeUpdating, setModeUpdating] = useState(false);

  useEffect(() => {
    if (user?.profile.city) {
      setSelectedCity(user.profile.city);
    }
  }, [user?.profile.city]);

  const addRecentSearch = useCallback((term: string) => {
    const cleaned = term.trim();
    if (!cleaned || cleaned.length < 2) return;
    setRecentSearches((prev) => {
      const next = [cleaned, ...prev.filter((item) => item.toLowerCase() !== cleaned.toLowerCase())].slice(0, 6);
      try {
        window.sessionStorage.setItem(RECENT_SEARCH_SESSION_KEY, JSON.stringify(next));
      } catch {
        // ignore sessionStorage restrictions
      }
      return next;
    });
  }, []);

  const clearRecentSearches = useCallback(() => {
    setRecentSearches([]);
    try {
      window.sessionStorage.removeItem(RECENT_SEARCH_SESSION_KEY);
    } catch {
      // ignore
    }
  }, []);

  const resetFilters = useCallback(() => {
    setSearchQuery("");
    setSelectedCategory(null);
    setSelectedCuisine("");
    setMaxPrice("");
    setMinRating("");
    setMaxEta("");
    setMaxSpice("");
    setOnlyOpen(true);
    if (user?.profile.city) {
      setSelectedCity(user.profile.city);
    }
  }, [user?.profile.city]);

  const switchFoodMode = useCallback(
    async (mode: FoodMode | null) => {
      setModeUpdating(true);
      try {
        await setFoodMode(mode);
      } finally {
        setModeUpdating(false);
      }
    },
    [setFoodMode],
  );

  const value = useMemo<FoodDiscoveryContextValue>(
    () => ({
      searchQuery,
      setSearchQuery,
      selectedCategory,
      setSelectedCategory,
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
      recentSearches,
      addRecentSearch,
      clearRecentSearches,
      resetFilters,
      activeFoodMode: effectiveFoodMode,
      modeUpdating,
      switchFoodMode,
    }),
    [
      searchQuery,
      selectedCategory,
      selectedCity,
      selectedCuisine,
      maxPrice,
      minRating,
      maxEta,
      maxSpice,
      onlyOpen,
      recentSearches,
      addRecentSearch,
      clearRecentSearches,
      resetFilters,
      effectiveFoodMode,
      modeUpdating,
      switchFoodMode,
    ],
  );

  return <FoodDiscoveryContext.Provider value={value}>{children}</FoodDiscoveryContext.Provider>;
}

export function useFoodDiscovery(): FoodDiscoveryContextValue {
  const ctx = useContext(FoodDiscoveryContext);
  if (!ctx) throw new Error("useFoodDiscovery must be used inside FoodDiscoveryProvider");
  return ctx;
}

import { Loader2, RotateCcw } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useFoodDiscovery } from "../../context/FoodDiscoveryContext";
import { useGenie } from "../../context/GenieContext";
import type { FoodMode } from "../../types/api";

const PRIMARY_MODES: { value: FoodMode; label: string; dotClass: string }[] = [
  { value: "all", label: "All", dotClass: "bg-[#F47745]" },
  { value: "veg", label: "Veg", dotClass: "bg-emerald-600" },
  { value: "nonveg", label: "Non-Veg", dotClass: "bg-rose-600" },
];

export function FoodModeSelector({
  compact = false,
  showExtraModes = true,
  className = "",
}: {
  compact?: boolean;
  showExtraModes?: boolean;
  className?: string;
}) {
  const { user } = useAuth();
  const { activeFoodMode, modeUpdating, switchFoodMode } = useFoodDiscovery();
  const { invalidatePreviewOnProfileChange } = useGenie();

  const handleSelect = async (mode: FoodMode | null) => {
    await switchFoodMode(mode);
    await invalidatePreviewOnProfileChange();
  };

  const savedDietLabel =
    user?.profile.diet === "eggetarian"
      ? "Egg"
      : user?.profile.diet === "jain"
        ? "Jain"
        : user?.profile.diet === "nonveg"
          ? "Non-Veg"
          : "Veg";

  const hasTempOverride = Boolean(user?.profile.active_food_mode);

  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      <div
        role="group"
        aria-label="Food Mode Filter"
        data-testid="food-mode-selector"
        className={`inline-flex flex-wrap items-center gap-0.5 rounded-full border border-stone-200 bg-white shadow-2xs ${
          compact ? "p-0.5" : "p-1"
        }`}
      >
        {PRIMARY_MODES.map(({ value, label, dotClass }) => {
          const active = activeFoodMode === value;
          return (
            <button
              key={value}
              type="button"
              disabled={modeUpdating}
              aria-pressed={active}
              data-testid={`food-mode-${value}`}
              onClick={() => void handleSelect(value)}
              className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full font-semibold transition ${
                compact ? "px-2.5 py-1 text-[11px]" : "px-3 py-1.5 text-xs sm:px-3.5"
              } ${
                active
                  ? value === "veg"
                    ? "bg-emerald-600 text-white shadow-xs"
                    : value === "nonveg"
                      ? "bg-rose-600 text-white shadow-xs"
                      : "bg-[#252525] text-white shadow-xs"
                  : "text-[#555555] hover:bg-[#FFF8F0] hover:text-[#252525]"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 shrink-0 rounded-full ${active ? "bg-white" : dotClass}`}
              />
              <span>{label}</span>
            </button>
          );
        })}

        {showExtraModes && (
          <>
            <button
              type="button"
              disabled={modeUpdating}
              aria-pressed={activeFoodMode === "egg"}
              data-testid="food-mode-egg"
              onClick={() => void handleSelect("egg")}
              className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full font-semibold transition ${
                compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1.5 text-xs sm:px-3"
              } ${
                activeFoodMode === "egg"
                  ? "bg-amber-500 text-white shadow-xs"
                  : "text-[#555555] hover:bg-[#FFF8F0] hover:text-[#252525]"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 shrink-0 rounded-full ${
                  activeFoodMode === "egg" ? "bg-white" : "bg-amber-500"
                }`}
              />
              <span>Egg</span>
            </button>

            <button
              type="button"
              disabled={modeUpdating}
              aria-pressed={activeFoodMode === "jain"}
              data-testid="food-mode-jain"
              onClick={() => void handleSelect("jain")}
              className={`inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full font-semibold transition ${
                compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1.5 text-xs sm:px-3"
              } ${
                activeFoodMode === "jain"
                  ? "bg-teal-600 text-white shadow-xs"
                  : "text-[#555555] hover:bg-[#FFF8F0] hover:text-[#252525]"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-2 w-2 shrink-0 rounded-full ${
                  activeFoodMode === "jain" ? "bg-white" : "bg-teal-600"
                }`}
              />
              <span>Jain</span>
            </button>
          </>
        )}
      </div>

      {modeUpdating && <Loader2 className="h-3.5 w-3.5 animate-spin text-[#F47745]" />}

      {hasTempOverride && !compact && (
        <button
          type="button"
          onClick={() => void handleSelect(null)}
          data-testid="reset-food-mode-btn"
          title={`Return to saved default (${savedDietLabel})`}
          className="inline-flex items-center gap-1 rounded-full border border-orange-200 bg-[#FFF8F0] px-2.5 py-1 text-[11px] font-medium text-[#E96A32] hover:bg-orange-100/70"
        >
          <RotateCcw className="h-3 w-3" />
          Default: {savedDietLabel}
        </button>
      )}
    </div>
  );
}

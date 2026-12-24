export function ReplaceCartConfirmModal({
  open,
  currentRestaurantName,
  nextDishName,
  nextRestaurantName,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  currentRestaurantName: string | null | undefined;
  nextDishName: string;
  nextRestaurantName: string;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-stone-900/50 p-4 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
    >
      <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
        <h3 className="text-base font-bold text-[#252525]">Start a fresh cart?</h3>
        <p className="mt-1.5 text-sm text-[#666666]">
          Your cart currently has items from{" "}
          <strong className="text-[#252525]">{currentRestaurantName || "another kitchen"}</strong>
          . Would you like to replace it with{" "}
          <strong className="text-[#252525]">{nextDishName}</strong> from{" "}
          <strong className="text-[#252525]">{nextRestaurantName}</strong>?
        </p>
        <div className="mt-5 flex justify-end gap-2.5">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-xl border border-stone-200 px-4 py-2 text-xs font-semibold text-[#555555] hover:bg-stone-50"
          >
            Keep Current Cart
          </button>
          <button
            type="button"
            onClick={onConfirm}
            className="rounded-xl bg-[#F47745] px-4 py-2 text-xs font-semibold text-white hover:bg-[#E96A32]"
          >
            Replace &amp; Add Dish
          </button>
        </div>
      </div>
    </div>
  );
}

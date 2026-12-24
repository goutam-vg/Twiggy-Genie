import { Minus, Plus, Trash2 } from "lucide-react";
import type { CartItem as CartItemType } from "../../types/api";
import { getDishImage } from "../../services/foodImages";
import { formatINR } from "../../utils/format";
import { VegIndicator } from "../ui/Badge";

export function CartItemRow({
  item,
  disabled,
  onChangeQuantity,
  onRemove,
}: {
  item: CartItemType;
  disabled: boolean;
  onChangeQuantity: (dishId: string, nextQty: number) => void;
  onRemove: (dishId: string) => void;
}) {
  return (
    <div
      data-testid={`cart-item-${item.dish_id}`}
      className="flex flex-col gap-2 rounded-xl border border-stone-200 bg-white p-3"
    >
      <div className="flex items-start justify-between gap-2.5">
        <div className="flex min-w-0 items-center gap-2.5">
          <img
            src={getDishImage(item.dish_name)}
            alt={item.dish_name}
            className="h-11 w-11 shrink-0 rounded-xl object-cover"
          />
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <VegIndicator vegType={item.veg_type} jainFriendly={item.jain_friendly} />
              <span className="truncate text-sm font-semibold text-stone-900">{item.dish_name}</span>
            </div>
            <div className="mt-0.5 text-[11px] text-stone-500">
              {formatINR(item.unit_price)} each
            </div>
          </div>
        </div>
        <span className="shrink-0 text-sm font-bold text-stone-900">
          {formatINR(item.line_total)}
        </span>
      </div>

      <div className="flex items-center justify-between pt-1">
        <div className="inline-flex items-center rounded-lg border border-stone-200 bg-stone-50">
          <button
            type="button"
            disabled={disabled}
            aria-label={`Decrease ${item.dish_name}`}
            data-testid={`cart-dec-${item.dish_id}`}
            onClick={() => onChangeQuantity(item.dish_id, item.quantity - 1)}
            className="p-1.5 text-stone-600 hover:text-stone-900 disabled:opacity-40"
          >
            <Minus className="h-3.5 w-3.5" />
          </button>
          <span
            data-testid={`cart-qty-${item.dish_id}`}
            className="min-w-7 text-center text-xs font-bold text-stone-900"
          >
            {item.quantity}
          </span>
          <button
            type="button"
            disabled={disabled || item.quantity >= 50}
            aria-label={`Increase ${item.dish_name}`}
            data-testid={`cart-inc-${item.dish_id}`}
            onClick={() => onChangeQuantity(item.dish_id, item.quantity + 1)}
            className="p-1.5 text-stone-600 hover:text-stone-900 disabled:opacity-40"
          >
            <Plus className="h-3.5 w-3.5" />
          </button>
        </div>

        <button
          type="button"
          disabled={disabled}
          aria-label={`Remove ${item.dish_name}`}
          data-testid={`cart-remove-${item.dish_id}`}
          onClick={() => onRemove(item.dish_id)}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-rose-600 hover:bg-rose-50 disabled:opacity-40"
        >
          <Trash2 className="h-3.5 w-3.5" />
          Remove
        </button>
      </div>
    </div>
  );
}

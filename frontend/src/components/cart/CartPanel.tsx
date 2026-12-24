import { AlertTriangle, Clock, Loader2, ShoppingBag, Sparkles, Store } from "lucide-react";
import { useGenie } from "../../context/GenieContext";
import { formatINR } from "../../utils/format";
import { CartItemRow } from "./CartItem";

export function CartPanel({ onActionDone }: { onActionDone?: () => void }) {
  const {
    cart,
    cartLoading,
    isStreaming,
    changeCartQuantityViaGenie,
    removeCartItemViaGenie,
    sendMessage,
  } = useGenie();

  const handleQty = async (dishId: string, nextQty: number) => {
    await changeCartQuantityViaGenie(dishId, nextQty);
    onActionDone?.();
  };

  const handleRemove = async (dishId: string) => {
    await removeCartItemViaGenie(dishId);
    onActionDone?.();
  };

  return (
    <aside
      data-testid="live-cart-panel"
      className="flex h-full flex-col rounded-2xl border border-stone-200 bg-white shadow-sm"
    >
      <div className="flex items-center justify-between border-b border-stone-100 px-4 py-3.5">
        <div className="flex items-center gap-2">
          <ShoppingBag className="h-4 w-4 text-[#F47745]" />
          <h2 className="text-sm font-bold text-stone-900">Your Cart</h2>
        </div>
        {cartLoading && <Loader2 className="h-4 w-4 animate-spin text-stone-400" />}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {!cart || cart.items.length === 0 ? (
          <div className="rounded-xl border border-dashed border-stone-200 bg-stone-50/70 p-6 text-center">
            <ShoppingBag className="mx-auto mb-2 h-8 w-8 text-stone-300" />
            <p className="text-xs font-semibold text-stone-700">Your cart is empty</p>
            <p className="mt-1 text-[11px] text-stone-500">
              Ask Genie or add dishes from Home or Explore to start ordering.
            </p>
          </div>
        ) : (
          <>
            <div className="flex items-center gap-2 rounded-xl bg-[#FFF8F0] px-3 py-2 text-xs">
              <Store className="h-3.5 w-3.5 shrink-0 text-[#E96A32]" />
              <span className="truncate font-semibold text-stone-800">{cart.restaurant_name}</span>
            </div>

            {!cart.is_valid && cart.validation_errors.length > 0 && (
              <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
                <div className="flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="h-4 w-4 shrink-0" />
                  Items Need Attention
                </div>
                <p className="mt-1">
                  Some items in your cart don&apos;t match your current selection or allergy settings.
                </p>
              </div>
            )}

            <div className="space-y-2.5">
              {cart.items.map((item) => (
                <CartItemRow
                  key={item.dish_id}
                  item={item}
                  disabled={isStreaming}
                  onChangeQuantity={(id, q) => void handleQty(id, q)}
                  onRemove={(id) => void handleRemove(id)}
                />
              ))}
            </div>
          </>
        )}
      </div>

      {cart && cart.items.length > 0 && (
        <div className="space-y-3 border-t border-stone-200 bg-stone-50/70 p-4 text-xs">
          {cart.eta && (
            <div className="flex items-center justify-between text-stone-600">
              <span className="inline-flex items-center gap-1.5">
                <Clock className="h-3.5 w-3.5 text-[#E85D04]" />
                Estimated Delivery
              </span>
              <span className="font-semibold text-stone-800">
                {cart.eta.eta_minutes} mins {cart.eta.is_estimate ? "(est.)" : ""}
              </span>
            </div>
          )}
          <div className="flex items-center justify-between text-stone-600">
            <span>Subtotal ({cart.item_count} items)</span>
            <span className="font-semibold text-stone-900">{formatINR(cart.subtotal)}</span>
          </div>
          <div className="flex items-center justify-between border-t border-stone-200 pt-2 text-sm font-bold text-stone-900">
            <span>Total</span>
            <span data-testid="cart-subtotal">{formatINR(cart.subtotal)}</span>
          </div>
          <button
            type="button"
            disabled={isStreaming || !cart.is_valid}
            onClick={() => void sendMessage("Preview my current cart order")}
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-[#F47745] px-3 py-2.5 text-xs font-semibold text-white shadow-xs transition hover:bg-[#E96A32] disabled:opacity-40"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Review Order Summary
          </button>
        </div>
      )}
    </aside>
  );
}

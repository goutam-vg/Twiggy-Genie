import { useCallback, useEffect, useState } from "react";
import { AlertCircle, Loader2, Package, RefreshCw } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { OrderTracker } from "../components/orders/OrderTracker";
import { useAuth } from "../context/AuthContext";
import { useGenie } from "../context/GenieContext";
import { cancelOrderApi, fetchOrdersApi } from "../services/api";
import type { OrderResponse } from "../types/api";

export function OrdersPage() {
  const { token, handleUnauthorized } = useAuth();
  const { sendMessage } = useGenie();
  const navigate = useNavigate();

  const [orders, setOrders] = useState<OrderResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<string | null>(null);

  const loadOrders = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetchOrdersApi(token, handleUnauthorized);
      setOrders(res.orders);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load orders.");
    } finally {
      setLoading(false);
    }
  }, [token, handleUnauthorized]);

  useEffect(() => {
    void loadOrders();
  }, [loadOrders]);

  const handleCancel = async (orderId: string) => {
    if (!token) return;
    setCancellingId(orderId);
    setError(null);
    try {
      const updated = await cancelOrderApi(token, orderId, "Cancelled by user in Orders UI", handleUnauthorized);
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not cancel order.");
    } finally {
      setCancellingId(null);
    }
  };

  const handleTrackViaGenie = (orderId: string) => {
    navigate("/genie");
    void sendMessage(`Track my order ${orderId}`);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-stone-900">Your Orders</h1>
          <p className="text-xs text-stone-500">
            Live order lifecycle (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
          </p>
        </div>

        <button
          type="button"
          onClick={() => void loadOrders()}
          disabled={loading}
          className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3.5 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Status
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading && orders.length === 0 ? (
        <div className="flex items-center justify-center rounded-2xl border border-stone-200 bg-white py-14 text-sm text-stone-500">
          <Loader2 className="mr-2 h-5 w-5 animate-spin text-[#E85D04]" />
          Loading your orders...
        </div>
      ) : orders.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-12 text-center">
          <Package className="mx-auto mb-3 h-10 w-10 text-stone-300" />
          <h2 className="text-sm font-bold text-stone-800">No Orders Placed Yet</h2>
          <p className="mt-1 text-xs text-stone-500">
            Start a conversation with Genie or explore restaurants to place your first verified order.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((ord) => (
            <OrderTracker
              key={ord.id}
              order={ord}
              cancelling={cancellingId === ord.id}
              onCancel={(id) => void handleCancel(id)}
              onTrackViaGenie={handleTrackViaGenie}
            />
          ))}
        </div>
      )}
    </div>
  );
}

import { useState } from "react";
import { History, ShoppingBag, X } from "lucide-react";
import { CartPanel } from "../components/cart/CartPanel";
import { ChatWindow } from "../components/chat/ChatWindow";
import { ConversationHistory } from "../components/chat/ConversationHistory";
import { useGenie } from "../context/GenieContext";

export function GeniePage() {
  const { cart } = useGenie();
  const [mobileDrawer, setMobileDrawer] = useState<"none" | "history" | "cart">("none");

  return (
    <div className="space-y-3">
      {/* Mobile Quick Drawer Toggles */}
      <div className="flex items-center justify-between gap-2 lg:hidden">
        <button
          type="button"
          onClick={() => setMobileDrawer((d) => (d === "history" ? "none" : "history"))}
          className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 shadow-2xs"
        >
          <History className="h-4 w-4 text-[#E85D04]" />
          History
        </button>

        <button
          type="button"
          onClick={() => setMobileDrawer((d) => (d === "cart" ? "none" : "cart"))}
          className="inline-flex items-center gap-1.5 rounded-xl border border-stone-200 bg-white px-3 py-2 text-xs font-semibold text-stone-700 shadow-2xs"
        >
          <ShoppingBag className="h-4 w-4 text-[#E85D04]" />
          Cart ({cart?.item_count ?? 0})
        </button>
      </div>

      {/* Desktop 3-Pane / Mobile Primary Chat Workspace */}
      <div className="grid gap-4 lg:h-[calc(100vh-8.25rem)] lg:grid-cols-[250px_minmax(0,1fr)_330px]">
        <div className="hidden h-full min-h-0 lg:block">
          <ConversationHistory />
        </div>

        <div className="h-[72vh] min-h-0 lg:h-full">
          <ChatWindow />
        </div>

        <div className="hidden h-full min-h-0 lg:block">
          <CartPanel />
        </div>
      </div>

      {/* Mobile Drawer Modal */}
      {mobileDrawer !== "none" && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-stone-900/50 backdrop-blur-xs lg:hidden"
          role="dialog"
          aria-modal="true"
        >
          <div className="flex h-full w-full max-w-sm flex-col bg-[#FAF7F2] p-4 shadow-xl">
            <div className="mb-3 flex items-center justify-between">
              <span className="text-sm font-bold text-stone-900">
                {mobileDrawer === "history" ? "Conversation History" : "Live Cart"}
              </span>
              <button
                type="button"
                aria-label="Close drawer"
                onClick={() => setMobileDrawer("none")}
                className="rounded-xl border border-stone-200 bg-white p-1.5 text-stone-600"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1">
              {mobileDrawer === "history" ? (
                <ConversationHistory onSelectDone={() => setMobileDrawer("none")} />
              ) : (
                <CartPanel onActionDone={() => setMobileDrawer("none")} />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

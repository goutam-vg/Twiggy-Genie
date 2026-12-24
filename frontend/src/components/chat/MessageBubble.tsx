import { useState } from "react";
import { HelpCircle, Sparkles, User } from "lucide-react";
import { useGenie, type ChatTurnMessage } from "../../context/GenieContext";
import type { DishRecommendationItem } from "../../types/api";
import { formatTimeShort } from "../../utils/format";
import { ReplaceCartConfirmModal } from "../cart/ReplaceCartConfirmModal";
import { GenieActivity } from "../tool-trace/ToolTrace";
import { DishRecommendationCards } from "./DishRecommendationCards";

export function MessageBubble({ message }: { message: ChatTurnMessage }) {
  const { cart, isStreaming, orderDishViaGenie, sendMessage } = useGenie();
  const [conflictRec, setConflictRec] = useState<DishRecommendationItem | null>(null);
  const isUser = message.role === "user";

  return (
    <div
      data-testid={isUser ? "chat-msg-user" : "chat-msg-assistant"}
      className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}
    >
      {!isUser && (
        <span className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#F47745] to-[#E96A32] text-white shadow-xs">
          <Sparkles className="h-4 w-4" />
        </span>
      )}

      <div className="max-w-[88%] space-y-1.5 sm:max-w-[80%]">
        <div
          className={`rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
            isUser
              ? "bg-[#252525] text-white shadow-2xs"
              : message.isClarification
                ? "border border-orange-200 bg-[#FFF8F0] text-[#252525]"
                : "border border-stone-200/90 bg-white text-[#252525] shadow-2xs"
          }`}
        >
          {message.isClarification && (
            <div className="mb-1.5 inline-flex items-center gap-1 rounded-full bg-orange-100 px-2.5 py-0.5 text-[10px] font-semibold text-[#E96A32]">
              <HelpCircle className="h-3 w-3" />
              Quick Question
            </div>
          )}
          <p>{message.content}</p>

          {!isUser && message.suggestedModeSwitch && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                type="button"
                disabled={isStreaming}
                data-testid="confirm-mode-switch-btn"
                onClick={() => void sendMessage(`Yes, ${message.suggestedModeSwitch!.action_label}`)}
                className="rounded-xl bg-[#F47745] px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-[#E96A32] disabled:opacity-50"
              >
                Yes, {message.suggestedModeSwitch.action_label}
              </button>
              <button
                type="button"
                disabled={isStreaming}
                onClick={() => void sendMessage("No, keep my current food selection")}
                className="rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-[#555555] hover:bg-stone-50 disabled:opacity-50"
              >
                Keep current selection
              </button>
            </div>
          )}
        </div>

        {!isUser && message.recommendations && message.recommendations.length > 0 && (
          <DishRecommendationCards
            recommendations={message.recommendations}
            disabled={isStreaming}
            onAddDish={(rec) => {
              const conflict = Boolean(
                cart?.restaurant_id &&
                  cart.restaurant_id !== rec.restaurant_id &&
                  cart.items.length > 0,
              );
              if (conflict) {
                setConflictRec(rec);
                return;
              }
              void orderDishViaGenie(rec.dish_id, rec.name, rec.restaurant_name, false);
            }}
          />
        )}

        <ReplaceCartConfirmModal
          open={Boolean(conflictRec)}
          currentRestaurantName={cart?.restaurant_name}
          nextDishName={conflictRec?.name ?? ""}
          nextRestaurantName={conflictRec?.restaurant_name ?? ""}
          onCancel={() => setConflictRec(null)}
          onConfirm={() => {
            if (!conflictRec) return;
            const d = conflictRec;
            setConflictRec(null);
            void orderDishViaGenie(d.dish_id, d.name, d.restaurant_name, true);
          }}
        />

        {!isUser && message.toolTraces && message.toolTraces.length > 0 && (
          <GenieActivity traces={message.toolTraces} defaultExpanded={false} />
        )}

        <div className={`px-1 text-[10px] text-stone-400 ${isUser ? "text-right" : "text-left"}`}>
          {formatTimeShort(message.createdAt)}
        </div>
      </div>

      {isUser && (
        <span className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-stone-200 text-stone-700">
          <User className="h-4 w-4" />
        </span>
      )}
    </div>
  );
}

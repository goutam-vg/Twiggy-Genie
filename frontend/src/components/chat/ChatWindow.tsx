import { useEffect, useRef } from "react";
import { AlertCircle, CheckCircle2, MapPin, RefreshCw, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import { useFoodDiscovery } from "../../context/FoodDiscoveryContext";
import { useGenie } from "../../context/GenieContext";
import { FoodModeSelector } from "../discovery/FoodModeSelector";
import { GenieActivity } from "../tool-trace/ToolTrace";
import { DishRecommendationCards } from "./DishRecommendationCards";
import { MessageBubble } from "./MessageBubble";
import { MessageInput } from "./MessageInput";
import { OrderPreviewPanel } from "./OrderPreview";

export const SUGGESTED_PROMPTS = [
  "Find something spicy.",
  "Veg food under ₹200.",
  "Show non-veg biryani.",
  "Jain-friendly lunch.",
  "Find quick snacks.",
  "Suggest something delicious.",
];

export function ChatWindow() {
  const { user } = useAuth();
  const { selectedCity } = useFoodDiscovery();
  const {
    cart,
    messages,
    liveTraces,
    liveRecommendations,
    streamingText,
    isStreaming,
    latestOrder,
    chatError,
    lastFailedMessage,
    sendMessage,
    orderDishViaGenie,
    retryLastMessage,
    abortStream,
  } = useGenie();

  const bottomRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLTextAreaElement | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streamingText, liveTraces.length, liveRecommendations.length, latestOrder?.id]);

  return (
    <section className="flex h-full flex-col overflow-hidden rounded-2xl border border-stone-200/90 bg-white shadow-sm">
      {/* Friendly Companion Header + Synchronized Food-Mode Selector */}
      <div className="flex flex-wrap items-center justify-between gap-2.5 border-b border-stone-100 bg-[#FFFDFB] px-4 py-3">
        <div className="flex items-center gap-2.5">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-[#F47745] to-[#E96A32] text-white shadow-2xs">
            <Sparkles className="h-4.5 w-4.5" />
          </span>
          <div>
            <h1 className="text-sm font-bold text-[#252525]">Genie</h1>
            <p className="flex items-center gap-1 text-[11px] text-[#777777]">
              <MapPin className="h-3 w-3 text-[#F47745]" />
              <span>Your food companion in {selectedCity}</span>
            </p>
          </div>
        </div>

        <FoodModeSelector compact showExtraModes={false} />
      </div>

      {/* Scrollable Messages */}
      <div className="flex-1 space-y-4 overflow-y-auto bg-[#FAF7F2]/65 p-4 sm:p-5">
        {messages.length === 0 && !isStreaming ? (
          <div className="mx-auto max-w-xl py-8 text-center">
            <span className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-[#F47745] to-[#E96A32] text-white shadow-md">
              <Sparkles className="h-6 w-6" />
            </span>
            <h2 className="text-xl font-bold text-[#252525]">Hi, I&apos;m Genie!</h2>
            <p className="mt-1 text-sm text-[#777777]">
              Tell me what you&apos;re craving today.
            </p>

            {user?.profile.allergens.length ? (
              <p className="mt-2 inline-flex items-center rounded-full bg-[#FFF8F0] px-3 py-1 text-[11px] font-medium text-[#E96A32] ring-1 ring-orange-200/70">
                Always keeping {user.profile.allergens.join(", ")} out of your meals
              </p>
            ) : null}

            <div className="mt-6 grid gap-2 sm:grid-cols-2">
              {SUGGESTED_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => void sendMessage(prompt)}
                  className="rounded-2xl border border-stone-200 bg-white px-4 py-3 text-left text-xs font-semibold text-[#252525] shadow-2xs transition hover:border-[#F47745] hover:bg-[#FFF8F0]"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => <MessageBubble key={msg.id} message={msg} />)
        )}

        {/* Active Streaming Response + Friendly Activity */}
        {isStreaming && (
          <div data-testid="streaming-assistant-box" className="flex justify-start gap-3">
            <span className="mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-[#F47745] to-[#E96A32] text-white">
              <Sparkles className="h-4 w-4 animate-pulse" />
            </span>
            <div className="max-w-[88%] flex-1 space-y-2 sm:max-w-[80%]">
              {liveTraces.length > 0 && (
                <GenieActivity traces={liveTraces} isLive={true} defaultExpanded={true} />
              )}
              <div className="rounded-2xl border border-orange-200 bg-white px-4 py-3 text-sm text-[#252525] shadow-2xs">
                {streamingText ? (
                  <p className="whitespace-pre-wrap">
                    {streamingText}
                    <span className="ml-1 inline-block h-4 w-1.5 animate-pulse-subtle bg-[#F47745] align-middle" />
                  </p>
                ) : (
                  <span className="text-xs text-[#777777]">
                    Finding great dishes for you...
                  </span>
                )}
              </div>
              {liveRecommendations.length > 0 && (
                <DishRecommendationCards
                  recommendations={liveRecommendations}
                  disabled={true}
                  onAddDish={(rec) => {
                    const replace = Boolean(
                      cart?.restaurant_id &&
                        cart.restaurant_id !== rec.restaurant_id &&
                        cart.items.length > 0,
                    );
                    void orderDishViaGenie(rec.dish_id, rec.name, rec.restaurant_name, replace);
                  }}
                />
              )}
            </div>
          </div>
        )}

        {/* Active Order Preview & Confirmation Gate */}
        <OrderPreviewPanel onModifyClick={() => inputRef.current?.focus()} />

        {/* Recent Order Placement Confirmation Banner */}
        {latestOrder && (
          <div
            data-testid="latest-order-banner"
            className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-xs text-emerald-900"
          >
            <div className="flex items-center gap-2">
              <CheckCircle2 className="h-5 w-5 text-emerald-700" />
              <div>
                <p className="font-bold">
                  Order Confirmed • {latestOrder.status}
                </p>
                <p className="text-emerald-800">
                  {latestOrder.restaurant_name} • Arriving in ~{latestOrder.eta_minutes} mins
                </p>
              </div>
            </div>
            <Link
              to="/orders"
              className="rounded-xl bg-emerald-700 px-3 py-1.5 font-semibold text-white hover:bg-emerald-800"
            >
              Track Order
            </Link>
          </div>
        )}

        {/* Friendly Error & Retry */}
        {chatError && (
          <div
            data-testid="genie-error-banner"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs text-rose-800"
          >
            <div className="flex items-center gap-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{chatError}</span>
            </div>
            {lastFailedMessage && (
              <button
                type="button"
                onClick={() => void retryLastMessage()}
                className="inline-flex items-center gap-1 rounded-lg border border-rose-300 bg-white px-2.5 py-1 font-semibold text-rose-700 hover:bg-rose-100"
              >
                <RefreshCw className="h-3 w-3" />
                Retry
              </button>
            )}
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input Area */}
      <div className="border-t border-stone-200 bg-white p-3 sm:p-4">
        <MessageInput
          ref={inputRef}
          disabled={false}
          isStreaming={isStreaming}
          onSend={(txt) => void sendMessage(txt)}
          onStop={abortStream}
        />
      </div>
    </section>
  );
}

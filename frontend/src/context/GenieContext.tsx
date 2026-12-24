import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import {
  approveHighValueApi,
  deleteConversationApi,
  fetchCartApi,
  getConversationApi,
  listConversationsApi,
} from "../services/api";
import { streamGenieChat } from "../services/sse";
import type {
  CartResponse,
  ChatCompletedData,
  ConversationMessage,
  ConversationSummary,
  DishRecommendationItem,
  FoodMode,
  LLMUsage,
  OrderPreview,
  OrderResponse,
  PendingConfirmationState,
  ToolTraceRecord,
} from "../types/api";
import { describeToolStart } from "../utils/format";
import { useAuth } from "./AuthContext";

export interface ChatTurnMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  toolTraces?: ToolTraceRecord[];
  recommendations?: DishRecommendationItem[];
  createdAt: string;
  isClarification?: boolean;
  suggestedModeSwitch?: { suggested_mode: FoodMode; action_label: string } | null;
}

function toCustomerChatError(raw: string): string {
  const low = raw.toLowerCase();
  if (low.includes("allergen") || low.includes("allergy")) {
    return "I found an ingredient you've marked as an allergy, so I kept it out of your cart.";
  }
  if (low.includes("network") || low.includes("reach twiggy")) {
    return "We couldn't reach Twiggy right now. Please check your connection and try again.";
  }
  if (low.includes("closed")) {
    return "That kitchen isn't taking orders right now. Let's pick another open spot nearby!";
  }
  if (low.includes("expired")) {
    return "Your order summary has expired. Let's review your cart again.";
  }
  return "Something didn't go through just now. Let's try again in a moment.";
}

interface GenieContextValue {
  cart: CartResponse | null;
  cartLoading: boolean;
  conversations: ConversationSummary[];
  conversationsLoading: boolean;
  activeConversationId: string | null;
  messages: ChatTurnMessage[];
  liveTraces: ToolTraceRecord[];
  liveRecommendations: DishRecommendationItem[];
  streamingText: string;
  isStreaming: boolean;
  pendingConfirmation: PendingConfirmationState | null;
  orderPreview: OrderPreview | null;
  latestOrder: OrderResponse | null;
  clarificationQuestion: string | null;
  pendingModeSuggestion: { suggested_mode: FoodMode; action_label: string } | null;
  chatError: string | null;
  lastFailedMessage: string | null;
  lastUsage: LLMUsage | null;
  highValueApproving: boolean;
  refreshCart: () => Promise<CartResponse | null>;
  refreshConversations: () => Promise<void>;
  startNewConversation: () => void;
  selectConversation: (conversationId: string) => Promise<void>;
  deleteConversation: (conversationId: string) => Promise<void>;
  sendMessage: (
    text: string,
    opts?: { conversationIdOverride?: string | null; forceNewConversation?: boolean },
  ) => Promise<void>;
  retryLastMessage: () => Promise<void>;
  abortStream: () => void;
  approveHighValue: () => Promise<void>;
  confirmOrderViaGenie: () => Promise<void>;
  cancelPreviewViaGenie: () => Promise<void>;
  orderDishViaGenie: (
    dishId: string,
    dishName: string,
    restaurantName: string,
    replaceCart?: boolean,
  ) => Promise<void>;
  changeCartQuantityViaGenie: (dishId: string, newQuantity: number) => Promise<void>;
  removeCartItemViaGenie: (dishId: string) => Promise<void>;
  invalidatePreviewOnProfileChange: () => Promise<void>;
  clearError: () => void;
}

const GenieContext = createContext<GenieContextValue | null>(null);

function toTurnMessages(stored: ConversationMessage[]): ChatTurnMessage[] {
  return stored
    .filter((m): m is ConversationMessage & { role: "user" | "assistant" } =>
      m.role === "user" || m.role === "assistant",
    )
    .map((m) => ({
      id: m.id,
      role: m.role,
      content: m.content,
      toolTraces: m.tool_calls || [],
      recommendations: m.recommendations || [],
      createdAt: m.created_at,
    }));
}

export function GenieProvider({ children }: { children: ReactNode }) {
  const { token, isAuthenticated, handleUnauthorized, refreshProfile } = useAuth();

  const [cart, setCart] = useState<CartResponse | null>(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationsLoading, setConversationsLoading] = useState(false);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatTurnMessage[]>([]);
  const [liveTraces, setLiveTraces] = useState<ToolTraceRecord[]>([]);
  const [liveRecommendations, setLiveRecommendations] = useState<DishRecommendationItem[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [pendingConfirmation, setPendingConfirmation] = useState<PendingConfirmationState | null>(null);
  const [orderPreview, setOrderPreview] = useState<OrderPreview | null>(null);
  const [latestOrder, setLatestOrder] = useState<OrderResponse | null>(null);
  const [clarificationQuestion, setClarificationQuestion] = useState<string | null>(null);
  const [pendingModeSuggestion, setPendingModeSuggestion] = useState<{
    suggested_mode: FoodMode;
    action_label: string;
  } | null>(null);
  const [chatError, setChatError] = useState<string | null>(null);
  const [lastFailedMessage, setLastFailedMessage] = useState<string | null>(null);
  const [lastUsage, setLastUsage] = useState<LLMUsage | null>(null);
  const [highValueApproving, setHighValueApproving] = useState(false);

  const abortRef = useRef<AbortController | null>(null);
  const activeConvRef = useRef<string | null>(null);
  activeConvRef.current = activeConversationId;

  const resetAllWorkspace = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setCart(null);
    setConversations([]);
    setActiveConversationId(null);
    setMessages([]);
    setLiveTraces([]);
    setLiveRecommendations([]);
    setStreamingText("");
    setIsStreaming(false);
    setPendingConfirmation(null);
    setOrderPreview(null);
    setLatestOrder(null);
    setClarificationQuestion(null);
    setPendingModeSuggestion(null);
    setChatError(null);
    setLastFailedMessage(null);
    setLastUsage(null);
  }, []);

  const refreshCart = useCallback(async () => {
    if (!token) return null;
    setCartLoading(true);
    try {
      const res = await fetchCartApi(token, handleUnauthorized);
      setCart(res);
      return res;
    } catch {
      return null;
    } finally {
      setCartLoading(false);
    }
  }, [token, handleUnauthorized]);

  const refreshConversations = useCallback(async () => {
    if (!token) return;
    setConversationsLoading(true);
    try {
      const res = await listConversationsApi(token, handleUnauthorized);
      setConversations(res.conversations);
    } catch {
      // ignore transient list failure
    } finally {
      setConversationsLoading(false);
    }
  }, [token, handleUnauthorized]);

  useEffect(() => {
    if (!isAuthenticated || !token) {
      resetAllWorkspace();
      return;
    }
    void refreshCart();
    void refreshConversations();
  }, [isAuthenticated, token, resetAllWorkspace, refreshCart, refreshConversations]);

  const startNewConversation = useCallback(() => {
    abortRef.current?.abort();
    setIsStreaming(false);
    setActiveConversationId(null);
    setMessages([]);
    setLiveTraces([]);
    setLiveRecommendations([]);
    setStreamingText("");
    setPendingConfirmation(null);
    setOrderPreview(null);
    setClarificationQuestion(null);
    setPendingModeSuggestion(null);
    setChatError(null);
  }, []);

  const selectConversation = useCallback(
    async (conversationId: string) => {
      if (!token) return;
      abortRef.current?.abort();
      setIsStreaming(false);
      setChatError(null);
      try {
        const detail = await getConversationApi(token, conversationId, handleUnauthorized);
        setActiveConversationId(detail.id);
        setMessages(toTurnMessages(detail.messages));
        setLiveTraces([]);
        setLiveRecommendations([]);
        setStreamingText("");
        setPendingConfirmation(detail.pending_confirmation);
        setClarificationQuestion(detail.pending_clarification?.question ?? null);
        setPendingModeSuggestion(null);
        setOrderPreview(null);
      } catch (err) {
        setChatError(
          toCustomerChatError(err instanceof Error ? err.message : "Could not load conversation."),
        );
      }
    },
    [token, handleUnauthorized],
  );

  const deleteConversation = useCallback(
    async (conversationId: string) => {
      if (!token) return;
      await deleteConversationApi(token, conversationId, handleUnauthorized);
      setConversations((prev) => prev.filter((c) => c.id !== conversationId));
      if (activeConvRef.current === conversationId) {
        startNewConversation();
      }
    },
    [token, handleUnauthorized, startNewConversation],
  );

  const abortStream = useCallback(() => {
    abortRef.current?.abort();
    abortRef.current = null;
    setIsStreaming(false);
  }, []);

  const sendMessage = useCallback(
    async (
      rawText: string,
      opts?: { conversationIdOverride?: string | null; forceNewConversation?: boolean },
    ) => {
      const text = rawText.trim();
      if (!token || !text) return;

      abortRef.current?.abort();
      const controller = new AbortController();
      abortRef.current = controller;

      const targetConvId = opts?.forceNewConversation
        ? null
        : opts?.conversationIdOverride !== undefined
          ? opts.conversationIdOverride
          : activeConvRef.current;

      if (opts?.forceNewConversation) {
        setActiveConversationId(null);
        setMessages([]);
        setPendingConfirmation(null);
        setOrderPreview(null);
      }

      const optimisticUserMsg: ChatTurnMessage = {
        id: `usr_${Date.now()}`,
        role: "user",
        content: text,
        createdAt: new Date().toISOString(),
      };

      setMessages((prev) => [...prev, optimisticUserMsg]);
      setIsStreaming(true);
      setStreamingText("");
      setLiveTraces([]);
      setLiveRecommendations([]);
      setClarificationQuestion(null);
      setPendingModeSuggestion(null);
      setChatError(null);
      setLastFailedMessage(null);

      let resolvedConvId = targetConvId;
      let accumulatedText = "";
      let accumulatedTraces: ToolTraceRecord[] = [];
      let accumulatedRecommendations: DishRecommendationItem[] = [];
      let turnModeSuggestion: { suggested_mode: FoodMode; action_label: string } | null = null;
      let completedReceived = false;

      try {
        await streamGenieChat({
          token,
          message: text,
          conversationId: targetConvId,
          signal: controller.signal,
          onUnauthorized: handleUnauthorized,
          onEvent: (envelope) => {
            if (envelope.conversation_id) {
              resolvedConvId = envelope.conversation_id;
              setActiveConversationId(envelope.conversation_id);
            }

            const data = envelope.data;
            switch (envelope.type) {
              case "message_start":
                break;

              case "message_delta": {
                const delta = String(data.delta || "");
                accumulatedText += delta;
                setStreamingText(accumulatedText);
                break;
              }

              case "tool_call_started": {
                const rec: ToolTraceRecord = {
                  id: String(data.trace_id || `tr_${Date.now()}`),
                  tool_name: String(data.tool_name || ""),
                  arguments: (data.arguments || {}) as Record<string, unknown>,
                  started_at: envelope.timestamp,
                  duration_ms: 0,
                  status: "running",
                  result_summary: describeToolStart(
                    String(data.tool_name || ""),
                    (data.arguments || {}) as Record<string, unknown>,
                  ),
                };
                accumulatedTraces = [...accumulatedTraces, rec];
                setLiveTraces(accumulatedTraces);
                break;
              }

              case "tool_call_completed":
              case "tool_call_failed": {
                const incoming = data as unknown as ToolTraceRecord;
                const idx = accumulatedTraces.findIndex((t) => t.id === incoming.id);
                if (idx >= 0) {
                  accumulatedTraces = [
                    ...accumulatedTraces.slice(0, idx),
                    incoming,
                    ...accumulatedTraces.slice(idx + 1),
                  ];
                } else {
                  accumulatedTraces = [...accumulatedTraces, incoming];
                }
                setLiveTraces(accumulatedTraces);
                break;
              }

              case "cart_updated": {
                const updatedCart = data.cart as CartResponse | undefined;
                if (updatedCart) {
                  setCart(updatedCart);
                  setPendingConfirmation((prev) =>
                    prev && prev.cart_version !== updatedCart.version ? null : prev,
                  );
                  setOrderPreview((prev) =>
                    prev && prev.cart_version !== updatedCart.version ? null : prev,
                  );
                }
                break;
              }

              case "food_mode_updated": {
                void refreshProfile();
                void refreshCart();
                break;
              }

              case "recommendations_created": {
                const recs = (data.recommendations || []) as DishRecommendationItem[];
                accumulatedRecommendations = recs;
                setLiveRecommendations(recs);
                break;
              }

              case "order_preview_created": {
                const preview = data.preview as OrderPreview | undefined;
                if (preview) {
                  setOrderPreview(preview);
                }
                break;
              }

              case "confirmation_required": {
                const confData = data as Partial<PendingConfirmationState>;
                setPendingConfirmation((prev) => ({
                  confirmation_id: String(confData.confirmation_id || prev?.confirmation_id || ""),
                  conversation_id: resolvedConvId || prev?.conversation_id || "",
                  cart_version: prev?.cart_version ?? 1,
                  restaurant_id: prev?.restaurant_id || "",
                  restaurant_name: prev?.restaurant_name || "",
                  items: prev?.items || [],
                  subtotal: Number(confData.subtotal ?? prev?.subtotal ?? 0),
                  total: Number(confData.total ?? prev?.total ?? 0),
                  eta_minutes: prev?.eta_minutes ?? 0,
                  requires_high_value_approval: Boolean(confData.requires_high_value_approval),
                  high_value_approved: Boolean(confData.high_value_approved),
                  expires_at: String(confData.expires_at || prev?.expires_at || ""),
                }));
                break;
              }

              case "order_placed": {
                const placed = data.order as OrderResponse | undefined;
                setPendingConfirmation(null);
                setOrderPreview(null);
                if (placed) {
                  setLatestOrder(placed);
                }
                void refreshCart();
                break;
              }

              case "order_status_updated": {
                const tracked = data.order as OrderResponse | undefined;
                if (tracked) {
                  setLatestOrder(tracked);
                }
                break;
              }

              case "clarification_required": {
                const q = String(data.question || "");
                if (q) setClarificationQuestion(q);
                const sugMode = data.suggested_mode as FoodMode | undefined;
                const actionLabel = data.action_label ? String(data.action_label) : "";
                if (sugMode && actionLabel) {
                  turnModeSuggestion = { suggested_mode: sugMode, action_label: actionLabel };
                  setPendingModeSuggestion(turnModeSuggestion);
                }
                break;
              }

              case "error": {
                const errDetail = toCustomerChatError(
                  String(data.detail || "Unable to complete request."),
                );
                setChatError(errDetail);
                setLastFailedMessage(text);
                break;
              }

              case "message_completed": {
                completedReceived = true;
                const done = data as unknown as ChatCompletedData;
                const finalReply = (done.reply ?? accumulatedText).trim();
                const finalTraces = done.tool_traces || accumulatedTraces;
                const finalRecs = done.recommendations || accumulatedRecommendations;

                if (done.status === "error") {
                  setChatError(toCustomerChatError(done.error || "Genie stream ended with an error."));
                  setLastFailedMessage(text);
                } else {
                  setMessages((prev) => [
                    ...prev,
                    {
                      id: `asst_${Date.now()}`,
                      role: "assistant",
                      content: finalReply,
                      toolTraces: finalTraces,
                      recommendations: finalRecs,
                      createdAt: envelope.timestamp,
                      isClarification: Boolean(done.clarification_required),
                      suggestedModeSwitch: turnModeSuggestion,
                    },
                  ]);
                }

                if (done.cart) setCart(done.cart);
                if (done.preview) setOrderPreview(done.preview);
                if (done.order) setLatestOrder(done.order);
                if (done.active_food_mode) void refreshProfile();
                if (done.pending_confirmation !== undefined) {
                  setPendingConfirmation(done.pending_confirmation);
                }
                if (done.usage) setLastUsage(done.usage);
                setStreamingText("");
                setLiveTraces([]);
                setLiveRecommendations([]);
                break;
              }
            }
          },
        });

        if (!completedReceived && accumulatedText.trim()) {
          setMessages((prev) => [
            ...prev,
            {
              id: `asst_partial_${Date.now()}`,
              role: "assistant",
              content: accumulatedText.trim(),
              toolTraces: accumulatedTraces,
              createdAt: new Date().toISOString(),
            },
          ]);
        }
        await refreshConversations();
        await refreshCart();
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          setMessages((prev) => [
            ...prev,
            {
              id: `asst_abort_${Date.now()}`,
              role: "assistant",
              content: accumulatedText
                ? `${accumulatedText}\n\n_(Response stopped by user — no order was placed.)_`
                : "_Response stopped by user — no order was placed._",
              toolTraces: accumulatedTraces,
              createdAt: new Date().toISOString(),
            },
          ]);
        } else {
          const msg = err instanceof Error ? err.message : "Failed to communicate with Genie.";
          setChatError(msg);
          setLastFailedMessage(text);
        }
      } finally {
        setIsStreaming(false);
        setStreamingText("");
        setLiveTraces([]);
        setLiveRecommendations([]);
        if (abortRef.current === controller) {
          abortRef.current = null;
        }
      }
    },
    [token, handleUnauthorized, refreshCart, refreshConversations, refreshProfile],
  );

  const retryLastMessage = useCallback(async () => {
    if (!lastFailedMessage) return;
    const msg = lastFailedMessage;
    setChatError(null);
    await sendMessage(msg);
  }, [lastFailedMessage, sendMessage]);

  const approveHighValue = useCallback(async () => {
    if (!token || !pendingConfirmation?.confirmation_id) return;
    setHighValueApproving(true);
    setChatError(null);
    try {
      const res = await approveHighValueApi(
        token,
        pendingConfirmation.confirmation_id,
        handleUnauthorized,
      );
      if (res.approved) {
        setPendingConfirmation((prev) => (prev ? { ...prev, high_value_approved: true } : prev));
        setOrderPreview((prev) => (prev ? { ...prev, high_value_approved: true } : prev));
      }
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Could not record high-value approval.");
    } finally {
      setHighValueApproving(false);
    }
  }, [token, pendingConfirmation, handleUnauthorized]);

  const confirmOrderViaGenie = useCallback(async () => {
    await sendMessage("Yes, place the order.");
  }, [sendMessage]);

  const cancelPreviewViaGenie = useCallback(async () => {
    setOrderPreview(null);
    await sendMessage("No, cancel preview.");
  }, [sendMessage]);

  const orderDishViaGenie = useCallback(
    async (dishId: string, dishName: string, restaurantName: string, replaceCart = false) => {
      await sendMessage(
        `Add dish ${dishId} (${dishName}) from ${restaurantName}${replaceCart ? " replace cart" : ""}`,
      );
    },
    [sendMessage],
  );

  const changeCartQuantityViaGenie = useCallback(
    async (dishId: string, newQuantity: number) => {
      if (newQuantity <= 0) {
        await sendMessage(`Remove dish ${dishId} from my cart`);
      } else {
        await sendMessage(`Set dish ${dishId} quantity to ${newQuantity}`);
      }
    },
    [sendMessage],
  );

  const removeCartItemViaGenie = useCallback(
    async (dishId: string) => {
      await sendMessage(`Remove dish ${dishId} from my cart`);
    },
    [sendMessage],
  );

  const invalidatePreviewOnProfileChange = useCallback(async () => {
    setPendingConfirmation(null);
    setOrderPreview(null);
    await refreshCart();
  }, [refreshCart]);

  const value = useMemo<GenieContextValue>(
    () => ({
      cart,
      cartLoading,
      conversations,
      conversationsLoading,
      activeConversationId,
      messages,
      liveTraces,
      liveRecommendations,
      streamingText,
      isStreaming,
      pendingConfirmation,
      orderPreview,
      latestOrder,
      clarificationQuestion,
      pendingModeSuggestion,
      chatError,
      lastFailedMessage,
      lastUsage,
      highValueApproving,
      refreshCart,
      refreshConversations,
      startNewConversation,
      selectConversation,
      deleteConversation,
      sendMessage,
      retryLastMessage,
      abortStream,
      approveHighValue,
      confirmOrderViaGenie,
      cancelPreviewViaGenie,
      orderDishViaGenie,
      changeCartQuantityViaGenie,
      removeCartItemViaGenie,
      invalidatePreviewOnProfileChange,
      clearError: () => setChatError(null),
    }),
    [
      cart,
      cartLoading,
      conversations,
      conversationsLoading,
      activeConversationId,
      messages,
      liveTraces,
      liveRecommendations,
      streamingText,
      isStreaming,
      pendingConfirmation,
      orderPreview,
      latestOrder,
      clarificationQuestion,
      pendingModeSuggestion,
      chatError,
      lastFailedMessage,
      lastUsage,
      highValueApproving,
      refreshCart,
      refreshConversations,
      startNewConversation,
      selectConversation,
      deleteConversation,
      sendMessage,
      retryLastMessage,
      abortStream,
      approveHighValue,
      confirmOrderViaGenie,
      cancelPreviewViaGenie,
      orderDishViaGenie,
      changeCartQuantityViaGenie,
      removeCartItemViaGenie,
      invalidatePreviewOnProfileChange,
    ],
  );

  return <GenieContext.Provider value={value}>{children}</GenieContext.Provider>;
}

export function useGenie(): GenieContextValue {
  const ctx = useContext(GenieContext);
  if (!ctx) throw new Error("useGenie must be used inside GenieProvider");
  return ctx;
}

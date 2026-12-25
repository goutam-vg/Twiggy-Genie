import type {
  AuthResponse,
  CartResponse,
  CatalogSuggestionsResponse,
  ConversationDetailResponse,
  ConversationListResponse,
  DishDiscoveryResponse,
  FoodMode,
  ForgotPasswordPayload,
  ForgotPasswordResponse,
  LoginPayload,
  MenuResponse,
  OrderListResponse,
  OrderResponse,
  ProfileUpdatePayload,
  RegisterPayload,
  ResetPasswordPayload,
  ResetPasswordResponse,
  RestaurantDetailResponse,
  RestaurantSearchResponse,
  UserPublic,
} from "../types/api";

const DEFAULT_LOCAL_API_BASE_URL =
  typeof window !== "undefined" && window.location.hostname === "127.0.0.1"
    ? "http://127.0.0.1:8000"
    : "http://localhost:8000";

export const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || DEFAULT_LOCAL_API_BASE_URL
).replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  isAuthError: boolean;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isAuthError = status === 401;
  }
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    token?: string | null;
    onUnauthorized?: () => void;
    signal?: AbortSignal;
  } = {},
): Promise<T> {
  const { method = "GET", body, token, onUnauthorized, signal } = options;
  const headers: Record<string, string> = {};
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }

  let res: Response;
  try {
    res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new ApiError(0, "Unable to reach Twiggy backend server. Please verify the API is running.");
  }

  if (res.status === 401) {
    onUnauthorized?.();
  }

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  let parsed: unknown = null;
  if (text) {
    try {
      parsed = JSON.parse(text);
    } catch {
      parsed = null;
    }
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    if (parsed && typeof parsed === "object" && "detail" in parsed) {
      const rawDetail = (parsed as { detail: unknown }).detail;
      if (typeof rawDetail === "string") {
        detail = rawDetail;
      } else if (Array.isArray(rawDetail) && rawDetail.length > 0) {
        const first = rawDetail[0] as { msg?: string; loc?: unknown[] };
        detail = first?.msg || detail;
      }
    }
    throw new ApiError(res.status, detail);
  }

  return parsed as T;
}

export function loginApi(payload: LoginPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/login", { method: "POST", body: payload });
}

export function registerApi(payload: RegisterPayload): Promise<AuthResponse> {
  return apiRequest<AuthResponse>("/api/auth/register", { method: "POST", body: payload });
}

export function logoutApi(token: string): Promise<{ message: string }> {
  return apiRequest<{ message: string }>("/api/auth/logout", { method: "POST", token });
}

export function forgotPasswordApi(
  payload: ForgotPasswordPayload,
): Promise<ForgotPasswordResponse> {
  return apiRequest<ForgotPasswordResponse>("/api/auth/forgot-password", {
    method: "POST",
    body: payload,
  });
}

export function resetPasswordApi(
  payload: ResetPasswordPayload,
): Promise<ResetPasswordResponse> {
  return apiRequest<ResetPasswordResponse>("/api/auth/reset-password", {
    method: "POST",
    body: payload,
  });
}

export function fetchProfileApi(token: string, onUnauthorized?: () => void): Promise<UserPublic> {
  return apiRequest<UserPublic>("/api/me", { token, onUnauthorized });
}

export function updateProfileApi(
  token: string,
  payload: ProfileUpdatePayload,
  onUnauthorized?: () => void,
): Promise<UserPublic> {
  return apiRequest<UserPublic>("/api/me", {
    method: "PATCH",
    body: payload,
    token,
    onUnauthorized,
  });
}

export function updateFoodModeApi(
  token: string,
  foodMode: FoodMode | null,
  onUnauthorized?: () => void,
): Promise<UserPublic> {
  return apiRequest<UserPublic>("/api/me/food-mode", {
    method: "PATCH",
    body: { food_mode: foodMode },
    token,
    onUnauthorized,
  });
}

export interface DishFilterParams {
  city?: string;
  q?: string;
  category?: string;
  cuisine?: string;
  food_mode?: FoodMode;
  max_price?: number;
  min_rating?: number;
  max_eta?: number;
  is_open?: boolean;
  max_spice?: number;
  sort_by?: "popular" | "rating" | "quick" | "price_asc" | "relevance";
  diverse?: boolean;
  limit?: number;
}

export function discoverDishesApi(
  token: string,
  params: DishFilterParams,
  onUnauthorized?: () => void,
  signal?: AbortSignal,
): Promise<DishDiscoveryResponse> {
  const qs = new URLSearchParams();
  if (params.city) qs.set("city", params.city);
  if (params.q) qs.set("q", params.q);
  if (params.category) qs.set("category", params.category);
  if (params.cuisine) qs.set("cuisine", params.cuisine);
  if (params.food_mode) qs.set("food_mode", params.food_mode);
  if (params.max_price !== undefined) qs.set("max_price", String(params.max_price));
  if (params.min_rating !== undefined) qs.set("min_rating", String(params.min_rating));
  if (params.max_eta !== undefined) qs.set("max_eta", String(params.max_eta));
  if (params.is_open !== undefined) qs.set("is_open", String(params.is_open));
  if (params.max_spice !== undefined) qs.set("max_spice", String(params.max_spice));
  if (params.sort_by) qs.set("sort_by", params.sort_by);
  if (params.diverse !== undefined) qs.set("diverse", String(params.diverse));
  qs.set("limit", String(params.limit ?? 40));

  return apiRequest<DishDiscoveryResponse>(`/api/dishes?${qs.toString()}`, {
    token,
    onUnauthorized,
    signal,
  });
}

export function fetchDishSuggestionsApi(
  token: string,
  q: string,
  city?: string,
  onUnauthorized?: () => void,
  signal?: AbortSignal,
): Promise<CatalogSuggestionsResponse> {
  const qs = new URLSearchParams();
  if (q.trim()) qs.set("q", q.trim());
  if (city) qs.set("city", city);
  qs.set("limit", "8");
  return apiRequest<CatalogSuggestionsResponse>(`/api/dishes/suggestions?${qs.toString()}`, {
    token,
    onUnauthorized,
    signal,
  });
}

export interface RestaurantFilterParams {
  city?: string;
  q?: string;
  cuisine?: string;
  max_price?: number;
  min_rating?: number;
  max_eta?: number;
  is_open?: boolean;
  max_spice?: number;
  limit?: number;
}

export function searchRestaurantsApi(
  token: string,
  params: RestaurantFilterParams,
  onUnauthorized?: () => void,
  signal?: AbortSignal,
): Promise<RestaurantSearchResponse> {
  const qs = new URLSearchParams();
  if (params.city) qs.set("city", params.city);
  if (params.q) qs.set("q", params.q);
  if (params.cuisine) qs.set("cuisine", params.cuisine);
  if (params.max_price !== undefined) qs.set("max_price", String(params.max_price));
  if (params.min_rating !== undefined) qs.set("min_rating", String(params.min_rating));
  if (params.max_eta !== undefined) qs.set("max_eta", String(params.max_eta));
  if (params.is_open !== undefined) qs.set("is_open", String(params.is_open));
  if (params.max_spice !== undefined) qs.set("max_spice", String(params.max_spice));
  qs.set("limit", String(params.limit ?? 50));

  return apiRequest<RestaurantSearchResponse>(`/api/restaurants?${qs.toString()}`, {
    token,
    onUnauthorized,
    signal,
  });
}

export function fetchRestaurantDetailApi(
  token: string,
  restaurantId: string,
  onUnauthorized?: () => void,
): Promise<RestaurantDetailResponse> {
  return apiRequest<RestaurantDetailResponse>(`/api/restaurants/${restaurantId}`, {
    token,
    onUnauthorized,
  });
}

export function fetchRestaurantMenuApi(
  token: string,
  restaurantId: string,
  onUnauthorized?: () => void,
): Promise<MenuResponse> {
  return apiRequest<MenuResponse>(`/api/restaurants/${restaurantId}/menu`, {
    token,
    onUnauthorized,
  });
}

export function fetchCartApi(token: string, onUnauthorized?: () => void): Promise<CartResponse> {
  return apiRequest<CartResponse>("/api/cart", { token, onUnauthorized });
}

export function approveHighValueApi(
  token: string,
  confirmationId: string,
  onUnauthorized?: () => void,
): Promise<{ approved: boolean; requires_high_value_approval: boolean }> {
  return apiRequest<{ approved: boolean; requires_high_value_approval: boolean }>(
    "/api/orders/confirmations/approve",
    {
      method: "POST",
      body: { confirmation_id: confirmationId },
      token,
      onUnauthorized,
    },
  );
}

export function fetchOrdersApi(token: string, onUnauthorized?: () => void): Promise<OrderListResponse> {
  return apiRequest<OrderListResponse>("/api/orders", { token, onUnauthorized });
}

export function fetchOrderApi(
  token: string,
  orderId: string,
  onUnauthorized?: () => void,
): Promise<OrderResponse> {
  return apiRequest<OrderResponse>(`/api/orders/${orderId}`, { token, onUnauthorized });
}

export function cancelOrderApi(
  token: string,
  orderId: string,
  reason?: string,
  onUnauthorized?: () => void,
): Promise<OrderResponse> {
  return apiRequest<OrderResponse>(`/api/orders/${orderId}/cancel`, {
    method: "POST",
    body: reason ? { reason } : {},
    token,
    onUnauthorized,
  });
}

export function listConversationsApi(
  token: string,
  onUnauthorized?: () => void,
): Promise<ConversationListResponse> {
  return apiRequest<ConversationListResponse>("/api/genie/conversations", {
    token,
    onUnauthorized,
  });
}

export function getConversationApi(
  token: string,
  conversationId: string,
  onUnauthorized?: () => void,
): Promise<ConversationDetailResponse> {
  return apiRequest<ConversationDetailResponse>(`/api/genie/conversations/${conversationId}`, {
    token,
    onUnauthorized,
  });
}

export function deleteConversationApi(
  token: string,
  conversationId: string,
  onUnauthorized?: () => void,
): Promise<void> {
  return apiRequest<void>(`/api/genie/conversations/${conversationId}`, {
    method: "DELETE",
    token,
    onUnauthorized,
  });
}

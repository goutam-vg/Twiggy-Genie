export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export type FoodMode = "all" | "veg" | "nonveg" | "egg" | "jain";

export type VegType = "veg" | "egg" | "nonveg";

export type OrderStatus =
  | "PLACED"
  | "ACCEPTED"
  | "PREPARING"
  | "OUT_FOR_DELIVERY"
  | "DELIVERED"
  | "CANCELLED";

export interface UserProfile {
  city: string;
  delivery_address: string | null;
  delivery_lat: number | null;
  delivery_lng: number | null;
  has_exact_coordinates: boolean;
  diet: DietType;
  active_food_mode?: FoodMode | null;
  allergens: string[];
  default_budget: number | null;
}

export interface UserPublic {
  id: string;
  name: string;
  email: string;
  role: string;
  is_active: boolean;
  profile: UserProfile;
  created_at: string;
  updated_at: string;
}

export interface AuthResponse {
  token: string;
  token_type: string;
  expires_in: number;
  user: UserPublic;
}

export interface LoginPayload {
  email: string;
  password: string;
}

export interface ForgotPasswordPayload {
  email: string;
}

export interface ForgotPasswordResponse {
  message: string;
  preview_reset_token?: string | null;
}

export interface ResetPasswordPayload {
  token: string;
  new_password: string;
}

export interface ResetPasswordResponse {
  message: string;
}

export interface RegisterPayload {
  name: string;
  email: string;
  password: string;
  city: string;
  address?: string;
  diet: DietType;
  allergens: string[];
  budget?: number;
}

export interface ProfileUpdatePayload {
  city?: string;
  address?: string;
  diet?: DietType;
  active_food_mode?: FoodMode | null;
  allergens?: string[];
  budget?: number;
}

export interface ETAEstimate {
  eta_minutes: number;
  prep_minutes: number;
  travel_minutes: number;
  distance_km: number;
  speed_kmph: number;
  delivery_lat: number;
  delivery_lng: number;
  is_estimate: boolean;
  assumption: string;
}

export interface RestaurantDocument {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  estimated_eta_minutes: number;
  eta_range_minutes: number[];
  eta_is_estimate: boolean;
  eta_assumption: string;
  distance_km: number;
  eligible_dish_count: number;
  min_eligible_price: number | null;
}

export interface RestaurantDetailResponse {
  restaurant: RestaurantDocument;
  eta: ETAEstimate;
  eligible_dish_count: number;
  total_dish_count: number;
}

export interface RestaurantSearchResponse {
  total: number;
  restaurants: RestaurantSummary[];
}

export interface MenuDishItem {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  price: number;
  prep_minutes: number;
  rating: number;
  eligible: boolean;
  ineligibility_reasons: string[];
  eta_minutes: number;
  eta_is_estimate: boolean;
}

export interface DiscoveredDishItem {
  id: string;
  name: string;
  price: number;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  prep_minutes: number;
  rating: number;
  eligible: boolean;
  eta_minutes: number;
  eta_is_estimate: boolean;
  distance_km: number;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_city: string;
  restaurant_cuisine: string;
  restaurant_rating: number;
  restaurant_is_open: boolean;
  restaurant_price_band: number;
  image_key: string;
}

export interface DishDiscoveryResponse {
  total: number;
  applied_food_mode: string;
  saved_default_diet: string;
  applied_allergens: string[];
  dishes: DiscoveredDishItem[];
  matching_restaurants: RestaurantSummary[];
}

export interface SearchSuggestionItem {
  kind: "dish" | "cuisine" | "restaurant";
  label: string;
  subtitle?: string | null;
  restaurant_id?: string | null;
}

export interface CatalogSuggestionsResponse {
  suggestions: SearchSuggestionItem[];
}

export interface DishRecommendationItem {
  dish_id: string;
  name: string;
  price: number;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  prep_minutes: number;
  rating: number;
  eta_minutes: number;
  restaurant_id: string;
  restaurant_name: string;
  cuisine: string;
  image_key?: string;
}

export interface MenuResponse {
  restaurant: RestaurantDocument;
  eta_assumption: string;
  eta_is_estimate: boolean;
  travel_minutes: number;
  distance_km: number;
  total_dishes: number;
  eligible_dishes: number;
  dishes: MenuDishItem[];
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
}

export interface CartResponse {
  id: string;
  user_id?: string;
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartItem[];
  version: number;
  subtotal: number;
  item_count: number;
  estimated_prep_minutes: number;
  eta: ETAEstimate | null;
  is_valid: boolean;
  validation_errors: string[];
  updated_at: string;
}

export interface OrderPreview {
  confirmation_id: string;
  restaurant_id: string;
  restaurant_name: string;
  city: string;
  items: CartItem[];
  subtotal: number;
  total: number;
  cart_version: number;
  requires_high_value_approval: boolean;
  high_value_approved: boolean;
  delivery_address: string;
  eta: ETAEstimate;
  expires_at: string;
  safety_checks?: string[];
}

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  veg_type: VegType;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
}

export interface OrderStatusEvent {
  status: OrderStatus;
  timestamp: string;
  note: string | null;
}

export interface OrderResponse {
  id: string;
  user_id?: string;
  restaurant_id: string;
  restaurant_name: string;
  city: string;
  items: OrderItem[];
  subtotal: number;
  total: number;
  status: OrderStatus;
  status_history: OrderStatusEvent[];
  delivery_address: string;
  delivery_lat: number;
  delivery_lng: number;
  eta_minutes: number;
  eta_is_estimate: boolean;
  cart_version: number;
  high_value_approved: boolean;
  cancelled_at: string | null;
  cancellation_reason: string | null;
  created_at: string;
  updated_at: string;
  selection_note?: string | null;
}

export interface OrderListResponse {
  orders: OrderResponse[];
}

export type AgentEventType =
  | "message_start"
  | "message_delta"
  | "tool_call_started"
  | "tool_call_completed"
  | "tool_call_failed"
  | "cart_updated"
  | "food_mode_updated"
  | "recommendations_created"
  | "order_preview_created"
  | "confirmation_required"
  | "order_placed"
  | "order_status_updated"
  | "clarification_required"
  | "error"
  | "message_completed";

export interface ToolTraceRecord {
  id: string;
  tool_name: string;
  arguments: Record<string, unknown>;
  started_at: string;
  completed_at?: string | null;
  duration_ms: number;
  status: "completed" | "failed" | "blocked" | "running";
  result_summary?: string | null;
  error?: string | null;
}

export interface LLMUsage {
  provider: string;
  model: string;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface PendingConfirmationState {
  confirmation_id: string;
  user_id?: string;
  conversation_id: string;
  cart_version: number;
  restaurant_id: string;
  restaurant_name: string;
  items: CartItem[];
  subtotal: number;
  total: number;
  eta_minutes: number;
  requires_high_value_approval: boolean;
  high_value_approved: boolean;
  high_value_prompt_count?: number;
  created_at?: string;
  expires_at: string;
}

export interface ConversationMessage {
  id: string;
  role: "user" | "assistant" | "tool";
  content: string;
  tool_calls: ToolTraceRecord[];
  tool_results: Record<string, unknown>[];
  recommendations?: DishRecommendationItem[];
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string | null;
  message_count: number;
  last_restaurant_id: string | null;
  last_restaurant_name: string | null;
  has_pending_confirmation: boolean;
  created_at: string;
  updated_at: string;
}

export interface ConversationListResponse {
  total: number;
  conversations: ConversationSummary[];
}

export interface ConversationDetailResponse {
  id: string;
  user_id: string;
  title: string | null;
  messages: ConversationMessage[];
  pending_clarification: { question?: string } | null;
  pending_confirmation: PendingConfirmationState | null;
  last_restaurant_id: string | null;
  last_restaurant_name: string | null;
  active_constraints: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
}

export interface SSEEnvelope<T = Record<string, unknown>> {
  type: AgentEventType;
  conversation_id: string;
  timestamp: string;
  data: T;
}

export interface ChatCompletedData {
  conversation_id: string;
  reply: string;
  tool_traces: ToolTraceRecord[];
  recommendations?: DishRecommendationItem[];
  cart: CartResponse | null;
  preview: OrderPreview | null;
  order: OrderResponse | null;
  active_food_mode?: FoodMode | string;
  saved_default_diet?: string;
  clarification_required?: boolean;
  pending_confirmation?: PendingConfirmationState | null;
  usage?: LLMUsage;
  status: "completed" | "error";
  error?: string;
}

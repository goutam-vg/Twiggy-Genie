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
  fetchProfileApi,
  loginApi,
  logoutApi,
  registerApi,
  updateFoodModeApi,
  updateProfileApi,
} from "../services/api";
import type {
  AuthResponse,
  FoodMode,
  LoginPayload,
  ProfileUpdatePayload,
  RegisterPayload,
  UserPublic,
} from "../types/api";

const SESSION_KEY = "twiggy_genie_session_v1";

interface StoredTabSession {
  token: string;
  expiresAtMs: number;
}

interface AuthContextValue {
  token: string | null;
  user: UserPublic | null;
  effectiveFoodMode: FoodMode;
  isLoading: boolean;
  isAuthenticated: boolean;
  sessionNotice: string | null;
  clearSessionNotice: () => void;
  login: (payload: LoginPayload) => Promise<void>;
  register: (payload: RegisterPayload) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<UserPublic | null>;
  updateProfile: (payload: ProfileUpdatePayload) => Promise<UserPublic>;
  setFoodMode: (mode: FoodMode | null) => Promise<UserPublic>;
  handleUnauthorized: (reason?: string) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function readTabSession(): StoredTabSession | null {
  try {
    const raw = window.sessionStorage.getItem(SESSION_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<StoredTabSession>;
    if (!parsed.token || !parsed.expiresAtMs || parsed.expiresAtMs <= Date.now()) {
      window.sessionStorage.removeItem(SESSION_KEY);
      return null;
    }
    return { token: parsed.token, expiresAtMs: parsed.expiresAtMs };
  } catch {
    return null;
  }
}

function writeTabSession(session: StoredTabSession | null): void {
  try {
    if (!session) {
      window.sessionStorage.removeItem(SESSION_KEY);
    } else {
      window.sessionStorage.setItem(SESSION_KEY, JSON.stringify(session));
    }
  } catch {
    // ignore storage errors in restricted contexts
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const initialSession = useRef<StoredTabSession | null>(readTabSession());
  const [token, setToken] = useState<string | null>(initialSession.current?.token ?? null);
  const tokenRef = useRef<string | null>(token);
  tokenRef.current = token;
  const [expiresAtMs, setExpiresAtMs] = useState<number | null>(
    initialSession.current?.expiresAtMs ?? null,
  );
  const [user, setUser] = useState<UserPublic | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(Boolean(initialSession.current?.token));
  const [sessionNotice, setSessionNotice] = useState<string | null>(null);

  const clearAuthState = useCallback((notice?: string) => {
    tokenRef.current = null;
    writeTabSession(null);
    setToken(null);
    setExpiresAtMs(null);
    setUser(null);
    if (notice) {
      setSessionNotice(notice);
    }
  }, []);

  const handleUnauthorized = useCallback(
    (reason = "Your session expired or was revoked. Please sign in again.") => {
      if (!tokenRef.current) return;
      clearAuthState(reason);
    },
    [clearAuthState],
  );

  const applyAuthResponse = useCallback((res: AuthResponse) => {
    const expMs = Date.now() + Math.max(60, res.expires_in) * 1000;
    tokenRef.current = res.token;
    writeTabSession({ token: res.token, expiresAtMs: expMs });
    setToken(res.token);
    setExpiresAtMs(expMs);
    setUser(res.user);
    setSessionNotice(null);
  }, []);

  // Re-validate session on initial mount
  useEffect(() => {
    const activeToken = initialSession.current?.token;
    if (!activeToken) {
      setIsLoading(false);
      return;
    }

    let cancelled = false;
    fetchProfileApi(activeToken, () => {
      if (!cancelled) {
        clearAuthState("Your session expired. Please sign in again.");
      }
    })
      .then((profileUser) => {
        if (!cancelled) {
          setUser(profileUser);
        }
      })
      .catch(() => {
        if (!cancelled) {
          clearAuthState();
        }
      })
      .finally(() => {
        if (!cancelled) {
          setIsLoading(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [clearAuthState]);

  // Schedule auto-expiry timer
  useEffect(() => {
    if (!token || !expiresAtMs) return;
    const remaining = expiresAtMs - Date.now();
    if (remaining <= 0) {
      handleUnauthorized();
      return;
    }
    const timer = window.setTimeout(() => {
      handleUnauthorized("Your session expired after inactivity. Please sign in again.");
    }, remaining);
    return () => window.clearTimeout(timer);
  }, [token, expiresAtMs, handleUnauthorized]);

  const login = useCallback(
    async (payload: LoginPayload) => {
      const res = await loginApi(payload);
      applyAuthResponse(res);
    },
    [applyAuthResponse],
  );

  const register = useCallback(
    async (payload: RegisterPayload) => {
      const res = await registerApi(payload);
      applyAuthResponse(res);
    },
    [applyAuthResponse],
  );

  const logout = useCallback(async () => {
    const activeToken = tokenRef.current;
    tokenRef.current = null;
    if (activeToken) {
      try {
        await logoutApi(activeToken);
      } catch {
        // local state clears cleanly even if backend revocation request fails
      }
    }
    clearAuthState();
  }, [clearAuthState]);

  const refreshProfile = useCallback(async () => {
    if (!token) return null;
    const profileUser = await fetchProfileApi(token, handleUnauthorized);
    setUser(profileUser);
    return profileUser;
  }, [token, handleUnauthorized]);

  const updateProfile = useCallback(
    async (payload: ProfileUpdatePayload) => {
      if (!token) throw new Error("Not authenticated.");
      const updated = await updateProfileApi(token, payload, handleUnauthorized);
      setUser(updated);
      return updated;
    },
    [token, handleUnauthorized],
  );

  const setFoodMode = useCallback(
    async (mode: FoodMode | null) => {
      if (!token) throw new Error("Not authenticated.");
      const updated = await updateFoodModeApi(token, mode, handleUnauthorized);
      setUser(updated);
      return updated;
    },
    [token, handleUnauthorized],
  );

  const effectiveFoodMode: FoodMode = useMemo(() => {
    if (user?.profile.active_food_mode) {
      return user.profile.active_food_mode;
    }
    if (user?.profile.diet === "eggetarian") return "egg";
    if (user?.profile.diet === "jain") return "jain";
    if (user?.profile.diet === "nonveg") return "nonveg";
    return "veg";
  }, [user]);

  const value = useMemo<AuthContextValue>(
    () => ({
      token,
      user,
      effectiveFoodMode,
      isLoading,
      isAuthenticated: Boolean(token && user),
      sessionNotice,
      clearSessionNotice: () => setSessionNotice(null),
      login,
      register,
      logout,
      refreshProfile,
      updateProfile,
      setFoodMode,
      handleUnauthorized,
    }),
    [
      token,
      user,
      effectiveFoodMode,
      isLoading,
      sessionNotice,
      login,
      register,
      logout,
      refreshProfile,
      updateProfile,
      setFoodMode,
      handleUnauthorized,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

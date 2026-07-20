import { create } from "zustand";
import { api } from "./api";
import { setRefreshToken, setToken, clearAuth } from "./api";
import type { TokenResponse, Whoami } from "./types";

interface AuthState {
  username: string | null;
  isAdmin: boolean;
  isLoading: boolean;
  error: string | null;
  login: (username: string, password: string) => Promise<boolean>;
  logout: () => void;
  clearError: () => void;
}

export const useAuth = create<AuthState>((set) => ({
  username: null,
  isAdmin: false,
  isLoading: false,
  error: null,
  login: async (username, password) => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await api.post<TokenResponse>("/auth/login", { username, password });
      setToken(data.access_token);
      if (data.refresh_token) setRefreshToken(data.refresh_token);
      const { data: who } = await api.get<Whoami>("/auth/whoami");
      set({ username: who.username, isAdmin: who.is_admin, isLoading: false });
      return true;
    } catch (err: unknown) {
      const msg =
        (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ??
        "Login failed";
      set({ isLoading: false, error: msg });
      return false;
    }
  },
  logout: () => {
    clearAuth();
    set({ username: null, isAdmin: false });
  },
  clearError: () => set({ error: null }),
}));

export async function bootstrapAuth(): Promise<void> {
  const token = localStorage.getItem("marco_token");
  if (!token) return;
  try {
    const { data } = await api.get<Whoami>("/auth/whoami");
    useAuth.setState({ username: data.username, isAdmin: data.is_admin });
  } catch {
    clearAuth();
  }
}

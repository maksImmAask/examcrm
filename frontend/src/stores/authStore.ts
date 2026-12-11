
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import type { AuthTokens, User } from "../types/auth";

interface AuthState {
  access: string | null;
  refresh: string | null;
  user: User | null;
  isAuthenticated: boolean;
  setTokens: (tokens: AuthTokens) => void;
  setUser: (user: User) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      access: null,
      refresh: null,
      user: null,
      isAuthenticated: false,

      setTokens: (tokens) =>
        set({
          access: tokens.access,
          refresh: tokens.refresh,
          isAuthenticated: true,
        }),

      setUser: (user) => set({ user }),

      logout: () =>
        set({
          access: null,
          refresh: null,
          user: null,
          isAuthenticated: false,
        }),
    }),
    {
      name: "online-exam-auth",
      storage: createJSONStorage(() => sessionStorage),
    },
  ),
);

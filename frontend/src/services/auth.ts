
import api from "./api";
import type { AuthTokens, LoginCredentials, User } from "../types/auth";

export const authService = {
  async login(credentials: LoginCredentials): Promise<AuthTokens> {
    const response = await api.post<AuthTokens>("/auth/login/", credentials);
    return response.data;
  },

  async logout(refresh: string | null): Promise<void> {
    if (!refresh) {
      return;
    }
    try {
      await api.post("/auth/logout/", { refresh });
    } catch {
      return;
    }
  },

  async getMe(): Promise<User> {
    const response = await api.get<User>("/auth/me/");
    return response.data;
  },
};

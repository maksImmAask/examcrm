
import api from "./api";
import type { AuthTokens, LoginCredentials, User } from "../types/auth";

export const authService = {
  async login(credentials: LoginCredentials): Promise<AuthTokens> {
    const response = await api.post<AuthTokens>("/auth/token/", credentials);
    return response.data;
  },

  async getMe(): Promise<User> {
    const response = await api.get<User>("/auth/me/");
    return response.data;
  },
};

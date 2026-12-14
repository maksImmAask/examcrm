
import api from "./api";
import type { User, UserRole } from "../types/auth";

export interface UserPayload {
  username: string;
  password?: string;
  first_name: string;
  last_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
}

interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const usersService = {
  async getAll(params?: {
    search?: string;
    role?: string;
    is_active?: string;
  }): Promise<User[]> {
    const response = await api.get<User[] | PaginatedResponse<User>>(
      "/users/",
      { params },
    );

    return Array.isArray(response.data)
      ? response.data
      : response.data.results;
  },

  async create(data: UserPayload): Promise<User> {
    const response = await api.post<User>("/users/", data);
    return response.data;
  },

  async update(id: number, data: Partial<UserPayload>): Promise<User> {
    const response = await api.patch<User>(`/users/${id}/`, data);
    return response.data;
  },

  async delete(id: number): Promise<void> {
    await api.delete(`/users/${id}/`);
  },
};

import axios from "axios";

export interface ApiErrorBody {
  code?: string;
  detail?: string;
  meta?: Record<string, unknown>;
}

export function getApiError(error: unknown): ApiErrorBody & { status?: number } {
  if (axios.isAxiosError(error)) {
    const data = (error.response?.data ?? {}) as ApiErrorBody;

    return {
      status: error.response?.status,
      code: data.code,
      detail: data.detail,
      meta: data.meta,
    };
  }

  return {};
}

export function isNetworkError(error: unknown): boolean {
  return axios.isAxiosError(error) && !error.response;
}

export function getErrorMessage(error: unknown, fallback: string): string {
  return getApiError(error).detail || fallback;
}

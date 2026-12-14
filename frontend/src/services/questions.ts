
import api from "./api";

export type QuestionType =
  | "single_choice"
  | "multiple_choice"
  | "text";

export interface QuestionOption {
  id?: number;
  text: string;
  is_correct: boolean;
  order: number;
}

export interface Question {
  id: number;
  teacher: number;
  teacher_username: string;
  title: string;
  question_type: QuestionType;
  points: number;
  explanation: string;
  options: QuestionOption[];
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface QuestionPayload {
  title: string;
  question_type: QuestionType;
  points: number;
  explanation: string;
  options: Omit<QuestionOption, "id">[];
}

interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const questionsService = {
  async getAll(params?: {
    search?: string;
    question_type?: QuestionType;
    is_active?: boolean;
    ordering?: string;
  }): Promise<Question[]> {
    const response = await api.get<
      Question[] | PaginatedResponse<Question>
    >("/questions/", { params });

    return Array.isArray(response.data)
      ? response.data
      : response.data.results;
  },

  async getById(id: number): Promise<Question> {
    const response = await api.get<Question>(`/questions/${id}/`);
    return response.data;
  },

  async create(data: QuestionPayload): Promise<Question> {
    const response = await api.post<Question>("/questions/", data);
    return response.data;
  },

  async update(
    id: number,
    data: Partial<QuestionPayload>,
  ): Promise<Question> {
    const response = await api.patch<Question>(
      `/questions/${id}/`,
      data,
    );

    return response.data;
  },

  async archive(id: number): Promise<void> {
    await api.post(`/questions/${id}/archive/`);
  },

  async restore(id: number): Promise<void> {
    await api.post(`/questions/${id}/restore/`);
  },
};

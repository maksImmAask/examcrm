
import api from "./api";

export interface ExamQuestion {
  id?: string;
  question: number;
  question_title?: string;
  question_type?: "single_choice" | "multiple_choice" | "text";
  position: number;
  points: number;
}

export interface ExamGroup {
  id?: number;
  group: number;
  group_name?: string;
}

export interface Exam {
  id: string;
  owner: number;
  owner_username: string;
  name: string;
  instructions: string;
  opens_at: string | null;
  closes_at: string | null;
  duration_minutes: number | null;
  pass_percent: number | null;
  status: "draft" | "published" | "archived";
  published_at: string | null;
  archived_at: string | null;
  groups: ExamGroup[];
  questions: ExamQuestion[];
  total_questions: number;
  total_points: number;
  created_at: string;
  updated_at: string;
}

export interface ExamPayload {
  owner?: number;
  name: string;
  instructions: string;
  opens_at: string | null;
  closes_at: string | null;
  duration_minutes: number;
  pass_percent: number;
  groups: number[];
  questions: {
    question: number;
    position: number;
    points: number;
  }[];
}

export interface ExamPublication {
  id: string;
  exam: string;
  name: string;
  instructions: string;
  opens_at: string;
  closes_at: string;
  duration_minutes: number;
  pass_percent: number;
  published_at: string;
}

interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

function extractResults<T>(data: T[] | PaginatedResponse<T>): T[] {
  return Array.isArray(data) ? data : data.results;
}

export const examsService = {
  async getAll(): Promise<Exam[]> {
    const response = await api.get<Exam[] | PaginatedResponse<Exam>>("/exams/");
    return extractResults(response.data);
  },

  async getById(id: string): Promise<Exam> {
    const response = await api.get<Exam>(`/exams/${id}/`);
    return response.data;
  },

  async create(data: ExamPayload): Promise<Exam> {
    const response = await api.post<Exam>("/exams/", data);
    return response.data;
  },

  async update(id: string, data: Partial<ExamPayload>): Promise<Exam> {
    const response = await api.patch<Exam>(`/exams/${id}/`, data);
    return response.data;
  },

  async publish(id: string): Promise<{
    message: string;
    publication: ExamPublication;
  }> {
    const response = await api.post(`/exams/${id}/publish/`);
    return response.data;
  },

  async getPublications(): Promise<ExamPublication[]> {
    const response = await api.get<
      ExamPublication[] | PaginatedResponse<ExamPublication>
    >("/exam-publications/");

    return extractResults(response.data);
  },
};


import api from "./api";

export type StudentExamStatus =
  | "upcoming"
  | "available"
  | "in_progress"
  | "submitted"
  | "closed";

export interface StudentExamResult {
  id: number | string;
  total_points: number;
  earned_points: number;
  percentage: number;
  is_passed: boolean;
  released_at: string;
}

export interface StudentExam {
  id: string;
  exam_id: string;
  publication_id: string;
  name: string;
  instructions: string;
  opens_at: string;
  closes_at: string;
  duration_minutes: number;
  assigned_at: string;
  exam_status: StudentExamStatus;
  attempt_id: string | null;
  attempt_status: "in_progress" | "submitted" | "graded" | "published" | null;
  stage: "scheduled" | "open" | "closed";
  server_now: string;
  deadline_at: string | null;
  result: StudentExamResult | null;
}

export interface AttemptStartResponse {
  id: string;
  exam_id: string;
  exam_name: string;
  status: string;
  deadline_at: string;
  questions: unknown[];
}

export const studentExamsService = {
  async getAll(): Promise<StudentExam[]> {
    const response = await api.get<StudentExam[]>("/me/exams/");
    return response.data;
  },

  async start(examId: string): Promise<AttemptStartResponse> {
    const response = await api.post<AttemptStartResponse>(
      `/exams/${examId}/attempts/start/`,
    );

    return response.data;
  },
};

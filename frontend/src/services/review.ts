import api from "./api";
import type { AnswerValue, AttemptStatus, QuestionType } from "./attempts";

export interface ReviewGrade {
  id: number;
  status: "pending" | "completed";
  grading_type: "automatic" | "manual";
  is_correct: boolean | null;
  max_points: number;
  revision: number;
  graded_by: string | null;
  graded_at: string | null;
}

export interface ReviewQuestion {
  id: string;
  position: number;
  title: string;
  question_type: QuestionType;
  points: number;
  options: { id: string; text: string; order: number; is_correct: boolean }[];
  answer: AnswerValue;
  answer_revision: number;
  score: number;
  comment: string;
  explanation: string;
  grade: ReviewGrade | null;
}

export interface ReviewResult {
  id: string;
  status: "pending" | "ready" | "released";
  score: string;
  max_score: string;
  percentage: string;
  is_passed: boolean;
  released_at: string | null;
}

export interface AttemptReview {
  attempt_id: string;
  exam_id: string;
  exam_name: string;
  pass_percent: number;
  student: {
    id: number;
    username: string;
    first_name: string;
    last_name: string;
  };
  status: AttemptStatus;
  started_at: string;
  deadline_at: string;
  finished_at: string | null;
  finish_reason: string | null;
  event_version: number;
  result: ReviewResult | null;
  questions: ReviewQuestion[];
}

export interface GradeResponse {
  score: number;
  max_score: number;
  comment: string;
  revision: number;
  attempt_status: AttemptStatus;
  result_status: string;
  earned_points: string;
  total_points: string;
}

export interface PendingGrade {
  id: number;
  student_username: string;
  exam_name: string;
  question_title: string;
  question_points: number;
  answer_value: AnswerValue;
  attempt_id: string;
  created_at: string;
}

export type MonitorStatus = "not_started" | AttemptStatus;

export interface MonitorRow {
  assignment_id: string;
  attempt_id: string | null;
  student_id: number;
  username: string;
  first_name: string;
  last_name: string;
  status: MonitorStatus;
  is_online: boolean;
  started_at: string | null;
  deadline_at: string | null;
  finished_at: string | null;
  finish_reason: string | null;
  answered_questions: number;
  total_questions: number;
  progress_percent: number;
  event_version: number;
  assigned_at: string;
}

export interface MonitorSnapshot {
  exam: {
    id: string;
    name: string;
    status: string;
    total_questions: number;
    opens_at: string;
    closes_at: string;
    stage: "scheduled" | "open" | "closed";
    server_now: string;
  };
  statistics: Record<
    "total_students" | "not_started" | "in_progress" | "submitted" | "graded" | "published",
    number
  >;
  pagination: {
    count: number;
    page: number;
    page_size: number;
    total_pages: number;
  };
  students: MonitorRow[];
}

export interface MonitorQuery {
  page: number;
  page_size: number;
  search?: string;
  status?: string;
  presence?: string;
}

export const reviewService = {
  async getMonitor(examId: string, query: MonitorQuery): Promise<MonitorSnapshot> {
    const params = Object.fromEntries(
      Object.entries(query).filter(([, value]) => value !== undefined && value !== ""),
    );
    const response = await api.get<MonitorSnapshot>(`/exams/${examId}/monitor/`, {
      params,
    });
    return response.data;
  },

  async getReview(attemptId: string): Promise<AttemptReview> {
    const response = await api.get<AttemptReview>(`/attempts/${attemptId}/review/`);
    return response.data;
  },

  async grade(
    attemptId: string,
    questionId: string,
    score: number,
    comment: string,
    baseRevision: number,
  ): Promise<GradeResponse> {
    const response = await api.put<GradeResponse>(
      `/attempts/${attemptId}/grades/${questionId}/`,
      { score, comment, base_revision: baseRevision },
    );
    return response.data;
  },

  async publish(attemptId: string) {
    const response = await api.post(`/attempts/${attemptId}/result/publish/`);
    return response.data;
  },

  async getPending(): Promise<PendingGrade[]> {
    const response = await api.get<PendingGrade[]>("/grading/pending/");
    return response.data;
  },

  async archiveExam(examId: string) {
    const response = await api.post(`/exams/${examId}/archive/`);
    return response.data;
  },
};

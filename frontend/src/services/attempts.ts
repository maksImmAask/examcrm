import api from "./api";

export type AttemptStatus = "in_progress" | "submitted" | "graded" | "published";

export type QuestionType = "single_choice" | "multiple_choice" | "text";

export type AnswerValue = string | string[] | null;

export interface AttemptOption {
  id: string;
  text: string;
  order: number;
}

export interface AttemptQuestion {
  id: string;
  title: string;
  question_type: QuestionType;
  position: number;
  points: number;
  options: AttemptOption[];
  answer: AnswerValue;
  revision: number;
  saved_at: string | null;
}

export interface AttemptSnapshot {
  id: string;
  exam_id: string;
  exam_name: string;
  instructions: string;
  status: AttemptStatus;
  server_now: string;
  started_at: string;
  deadline_at: string;
  finished_at: string | null;
  finalized_at: string | null;
  finish_reason: "manual" | "timeout" | null;
  event_version: number;
  answered_count: number;
  total_questions: number;
  questions: AttemptQuestion[];
}

export interface SaveAnswerResponse {
  question_id: string;
  value: AnswerValue;
  revision: number;
  saved_at: string;
  answered_count: number;
  event_version: number;
}

export interface SubmitResponse {
  id: string;
  status: AttemptStatus;
  finished_at: string;
  finish_reason: "manual" | "timeout";
}

export interface ResultQuestion {
  id: string;
  position: number;
  title: string;
  question_type: QuestionType;
  points: number;
  options: (AttemptOption & { is_correct?: boolean })[];
  answer: AnswerValue;
  score: number;
  comment: string;
}

export interface StudentResult {
  attempt_id: string;
  exam_id: string;
  exam_name: string;
  status: AttemptStatus;
  finished_at: string;
  finish_reason: string;
  score: string;
  max_score: string;
  percentage: string;
  pass_percent: number;
  is_passed: boolean;
  released_at: string;
  questions: ResultQuestion[];
}

export const attemptsService = {
  async start(examId: string): Promise<AttemptSnapshot> {
    const response = await api.post<AttemptSnapshot>(
      `/exams/${examId}/attempts/start/`,
    );
    return response.data;
  },

  async get(attemptId: string): Promise<AttemptSnapshot> {
    const response = await api.get<AttemptSnapshot>(`/attempts/${attemptId}/`);
    return response.data;
  },

  async saveAnswer(
    attemptId: string,
    questionId: string,
    value: AnswerValue,
    baseRevision: number,
    idempotencyKey: string,
  ): Promise<SaveAnswerResponse> {
    const response = await api.put<SaveAnswerResponse>(
      `/attempts/${attemptId}/answers/${questionId}/`,
      { value, base_revision: baseRevision },
      { headers: { "Idempotency-Key": idempotencyKey } },
    );
    return response.data;
  },

  async submit(attemptId: string): Promise<SubmitResponse> {
    const response = await api.post<SubmitResponse>(
      `/attempts/${attemptId}/submit/`,
    );
    return response.data;
  },

  async getResult(attemptId: string): Promise<StudentResult> {
    const response = await api.get<StudentResult>(
      `/attempts/${attemptId}/result/`,
    );
    return response.data;
  },
};

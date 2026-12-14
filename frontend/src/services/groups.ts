
import api from "./api";

export interface StudyGroup {
  id: number;
  name: string;
  description: string;
  teacher: number;
  teacher_name: string;
  teachers: number[];
  teachers_names: string[];
  students: number[];
  students_count: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface StudyGroupPayload {
  name: string;
  description: string;
  teacher: number;
  teachers: number[];
  students: number[];
  is_active: boolean;
}

interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export const groupsService = {
  async getAll(search?: string): Promise<StudyGroup[]> {
    const response = await api.get<
      StudyGroup[] | PaginatedResponse<StudyGroup>
    >("/groups/", {
      params: {
        search: search || undefined,
        ordering: "-created_at",
      },
    });

    return Array.isArray(response.data)
      ? response.data
      : response.data.results;
  },

  async create(data: StudyGroupPayload): Promise<StudyGroup> {
    const response = await api.post<StudyGroup>("/groups/", data);
    return response.data;
  },

  async update(
    id: number,
    data: Partial<StudyGroupPayload>,
  ): Promise<StudyGroup> {
    const response = await api.patch<StudyGroup>(`/groups/${id}/`, data);
    return response.data;
  },

  async delete(id: number): Promise<void> {
    await api.delete(`/groups/${id}/`);
  },
};

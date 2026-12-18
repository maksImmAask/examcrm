import { useCallback, useEffect, useRef, useState } from "react";
import {
  attemptsService,
  type AnswerValue,
  type AttemptSnapshot,
} from "../services/attempts";
import { getApiError, isNetworkError } from "../services/errors";

export type SaveStatus = "saved" | "saving" | "pending" | "conflict" | "error";

interface Draft {
  value: AnswerValue;
  key: string;
  baseRevision?: number;
}

interface Entry {
  serverValue: AnswerValue;
  serverRevision: number;
  savedAt: string | null;
  draft?: Draft;
  inFlight?: Promise<void>;
  status: SaveStatus;
  conflict?: { revision: number; value: AnswerValue };
  error?: string;
}

export interface AnswerView {
  value: AnswerValue;
  status: SaveStatus;
  savedAt: string | null;
  conflict?: { revision: number; value: AnswerValue };
  error?: string;
  hasDraft: boolean;
}

const TEXT_DEBOUNCE_MS = 1000;
const RETRY_INTERVAL_MS = 5000;
const DRAFT_PREFIX = "exam-draft:";

export function draftStorageKey(userId: number, attemptId: string) {
  return `${DRAFT_PREFIX}${userId}:${attemptId}`;
}

export function clearAllDrafts() {
  Object.keys(sessionStorage)
    .filter((key) => key.startsWith(DRAFT_PREFIX))
    .forEach((key) => sessionStorage.removeItem(key));
}

function newKey() {
  return crypto.randomUUID();
}

function readDrafts(storageKey: string): Record<string, Draft> {
  try {
    return JSON.parse(sessionStorage.getItem(storageKey) || "{}");
  } catch {
    return {};
  }
}

interface Options {
  attemptId: string;
  userId: number;
  onClosed: () => void;
  onServerTime?: (serverTime: string) => void;
}

export function useAnswerSync({ attemptId, userId, onClosed, onServerTime }: Options) {
  const storageKey = draftStorageKey(userId, attemptId);
  const entries = useRef<Record<string, Entry>>({});
  const timers = useRef<Record<string, number>>({});
  const closed = useRef(false);
  const onClosedRef = useRef(onClosed);
  const onServerTimeRef = useRef(onServerTime);
  const flushRef = useRef<(questionId: string) => Promise<void>>(() => Promise.resolve());
  const [answeredCount, setAnsweredCount] = useState(0);
  const [unsavedCount, setUnsavedCount] = useState(0);
  const [, setTick] = useState(0);

  useEffect(() => {
    onClosedRef.current = onClosed;
    onServerTimeRef.current = onServerTime;
  }, [onClosed, onServerTime]);

  const rerender = useCallback(() => setTick((value) => value + 1), []);

  const persist = useCallback(() => {
    const drafts: Record<string, Draft> = {};

    Object.entries(entries.current).forEach(([questionId, entry]) => {
      if (entry.draft) {
        drafts[questionId] = entry.draft;
      }
    });

    const count = Object.keys(drafts).length;
    setUnsavedCount(count);

    if (count) {
      sessionStorage.setItem(storageKey, JSON.stringify(drafts));
    } else {
      sessionStorage.removeItem(storageKey);
    }
  }, [storageKey]);

  const flush = useCallback(
    (questionId: string): Promise<void> => {
      window.clearTimeout(timers.current[questionId]);

      const entry = entries.current[questionId];

      if (!entry || closed.current) {
        return Promise.resolve();
      }

      if (entry.inFlight) {
        return entry.inFlight;
      }

      if (!entry.draft || entry.status === "conflict") {
        return Promise.resolve();
      }

      if (!navigator.onLine) {
        entry.status = "pending";
        rerender();
        return Promise.resolve();
      }

      const sent = entry.draft;

      if (sent.baseRevision === undefined) {
        sent.baseRevision = entry.serverRevision;
        persist();
      }

      entry.status = "saving";
      rerender();

      const request = attemptsService
        .saveAnswer(attemptId, questionId, sent.value, sent.baseRevision, sent.key)
        .then((response) => {
          entry.serverValue = response.value;
          entry.serverRevision = response.revision;
          entry.savedAt = response.saved_at;
          entry.error = undefined;
          onServerTimeRef.current?.(response.saved_at);
          setAnsweredCount(response.answered_count);

          if (entry.draft === sent) {
            entry.draft = undefined;
            entry.status = "saved";
          } else {
            entry.status = "pending";
          }
        })
        .catch((error) => {
          if (isNetworkError(error)) {
            entry.status = "pending";
            return;
          }

          const apiError = getApiError(error);

          if (apiError.code === "answer_conflict") {
            const meta = apiError.meta as { current_revision: number; current_value: AnswerValue };
            entry.status = "conflict";
            entry.conflict = {
              revision: meta.current_revision,
              value: meta.current_value,
            };
            return;
          }

          if (apiError.code === "deadline_passed" || apiError.code === "attempt_closed") {
            closed.current = true;
            entry.status = "pending";
            onClosedRef.current();
            return;
          }

          if (apiError.code === "idempotency_conflict" && entry.draft === sent) {
            sent.key = newKey();
            entry.status = "pending";
            return;
          }

          if (apiError.status === 400) {
            entry.status = "error";
            entry.error = apiError.detail || "Ответ отклонён сервером.";
            if (entry.draft === sent) {
              entry.draft = undefined;
            }
            return;
          }

          entry.status = "pending";
        })
        .finally(() => {
          entry.inFlight = undefined;
          persist();
          rerender();

          if (entry.draft && entry.status === "pending" && navigator.onLine && !closed.current) {
            void flushRef.current(questionId);
          }
        });

      entry.inFlight = request;
      return request;
    },
    [attemptId, persist, rerender],
  );

  useEffect(() => {
    flushRef.current = flush;
  }, [flush]);

  const flushAll = useCallback(async () => {
    for (let round = 0; round < 3; round += 1) {
      await Promise.all(Object.keys(entries.current).map((id) => flush(id)));

      const busy = Object.values(entries.current).some((entry) => entry.inFlight);

      if (!busy) {
        return;
      }
    }
  }, [flush]);

  const load = useCallback(
    (snapshot: AttemptSnapshot) => {
      const stored = readDrafts(storageKey);
      closed.current = snapshot.status !== "in_progress";

      snapshot.questions.forEach((question) => {
        const entry = entries.current[question.id];

        if (entry?.inFlight) {
          return;
        }

        const draft = entry?.draft ?? stored[question.id];

        entries.current[question.id] = {
          serverValue: question.answer,
          serverRevision: question.revision,
          savedAt: question.saved_at,
          draft,
          status: draft ? "pending" : "saved",
        };
      });

      setAnsweredCount(snapshot.answered_count);
      persist();
      rerender();

      if (!closed.current) {
        Object.keys(entries.current).forEach((id) => void flush(id));
      }
    },
    [flush, persist, rerender, storageKey],
  );

  const change = useCallback(
    (questionId: string, value: AnswerValue, immediate: boolean) => {
      const entry = entries.current[questionId];

      if (!entry || closed.current) {
        return;
      }

      entry.draft = { value, key: newKey() };
      entry.error = undefined;

      if (entry.status !== "conflict") {
        entry.status = entry.inFlight ? "saving" : "pending";
      }

      persist();
      rerender();

      window.clearTimeout(timers.current[questionId]);

      if (immediate) {
        void flush(questionId);
      } else {
        timers.current[questionId] = window.setTimeout(
          () => void flush(questionId),
          TEXT_DEBOUNCE_MS,
        );
      }
    },
    [flush, persist, rerender],
  );

  const resolveConflict = useCallback(
    (questionId: string, choice: "server" | "mine") => {
      const entry = entries.current[questionId];

      if (!entry?.conflict) {
        return;
      }

      const { revision, value } = entry.conflict;
      entry.conflict = undefined;
      entry.serverRevision = revision;
      entry.serverValue = value;

      if (choice === "server" || !entry.draft) {
        entry.draft = undefined;
        entry.status = "saved";
      } else {
        entry.draft = { value: entry.draft.value, key: newKey(), baseRevision: revision };
        entry.status = "pending";
      }

      persist();
      rerender();
      void flush(questionId);
    },
    [flush, persist, rerender],
  );

  const takeUnsaved = useCallback(() => {
    const unsaved = Object.entries(entries.current)
      .filter(([, entry]) => entry.draft)
      .map(([questionId]) => questionId);

    Object.values(entries.current).forEach((entry) => {
      entry.draft = undefined;
      entry.status = "saved";
    });
    sessionStorage.removeItem(storageKey);
    setUnsavedCount(0);
    rerender();

    return unsaved;
  }, [rerender, storageKey]);

  const view = useCallback((questionId: string): AnswerView => {
    const entry = entries.current[questionId];

    if (!entry) {
      return { value: null, status: "saved", savedAt: null, hasDraft: false };
    }

    return {
      value: entry.draft ? entry.draft.value : entry.serverValue,
      status: entry.status,
      savedAt: entry.savedAt,
      conflict: entry.conflict,
      error: entry.error,
      hasDraft: Boolean(entry.draft),
    };
  }, []);

  useEffect(() => {
    const retry = window.setInterval(() => {
      if (!navigator.onLine || closed.current) {
        return;
      }

      Object.entries(entries.current).forEach(([id, entry]) => {
        if (entry.draft && entry.status === "pending" && !entry.inFlight) {
          void flush(id);
        }
      });
    }, RETRY_INTERVAL_MS);

    const pendingTimers = timers.current;

    return () => {
      window.clearInterval(retry);
      Object.values(pendingTimers).forEach((timer) => window.clearTimeout(timer));
    };
  }, [flush]);

  return {
    load,
    change,
    flush,
    flushAll,
    resolveConflict,
    takeUnsaved,
    view,
    answeredCount,
    unsavedCount,
  };
}

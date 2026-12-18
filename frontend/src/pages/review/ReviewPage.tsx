import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Button,
  Card,
  Descriptions,
  Input,
  InputNumber,
  Result,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";

import { getApiError, getErrorMessage } from "../../services/errors";
import { reviewService, type AttemptReview, type ReviewQuestion } from "../../services/review";

const { Title, Text, Paragraph } = Typography;

const STATUS_LABEL: Record<string, string> = {
  in_progress: "В процессе",
  submitted: "Сдана, ждёт проверки",
  graded: "Проверена",
  published: "Результат опубликован",
};

interface GradeFormProps {
  attemptId: string;
  question: ReviewQuestion;
  locked: boolean;
  onSaved: () => void;
}

function GradeForm({ attemptId, question, locked, onSaved }: GradeFormProps) {
  const grade = question.grade!;
  const [score, setScore] = useState<number | null>(grade.status === "completed" ? question.score : null);
  const [comment, setComment] = useState(question.comment);
  const [revision, setRevision] = useState(grade.revision);
  const [saving, setSaving] = useState(false);
  const [conflict, setConflict] = useState<{ score: number; comment: string; current_revision: number } | null>(null);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (score === null) {
      setError("Укажите балл.");
      return;
    }

    setSaving(true);
    setError(null);

    try {
      const response = await reviewService.grade(attemptId, question.id, score, comment, revision);
      setRevision(response.revision);
      setConflict(null);
      message.success("Оценка сохранена");
      onSaved();
    } catch (reason) {
      const apiError = getApiError(reason);

      if (apiError.code === "grade_conflict") {
        setConflict(apiError.meta as { score: number; comment: string; current_revision: number });
      } else {
        setError(apiError.detail || "Не удалось сохранить оценку.");
      }
    } finally {
      setSaving(false);
    }
  };

  const acceptServer = () => {
    if (!conflict) {
      return;
    }
    setScore(conflict.score);
    setComment(conflict.comment);
    setRevision(conflict.current_revision);
    setConflict(null);
  };

  const keepMine = () => {
    if (!conflict) {
      return;
    }
    setRevision(conflict.current_revision);
    setConflict(null);
  };

  const scoreId = `score-${question.id}`;
  const commentId = `comment-${question.id}`;

  return (
    <Space direction="vertical" style={{ width: "100%" }}>
      {conflict && (
        <Alert
          type="error"
          showIcon
          message="Оценку изменил другой проверяющий"
          description={
            <Space direction="vertical">
              <Text>
                На сервере: {conflict.score} балл., комментарий: {conflict.comment || "нет"}.
              </Text>
              <Space wrap>
                <Button onClick={acceptServer}>Взять версию сервера</Button>
                <Button type="primary" onClick={keepMine}>
                  Оставить мою и сохранить заново
                </Button>
              </Space>
            </Space>
          }
        />
      )}
      {error && <Alert type="error" showIcon message={error} />}
      <Space wrap align="end">
        <Space direction="vertical" size={2}>
          <label htmlFor={scoreId}>Балл (0–{question.points})</label>
          <InputNumber
            id={scoreId}
            min={0}
            max={question.points}
            precision={0}
            value={score}
            disabled={locked}
            onChange={(value) => setScore(value)}
          />
        </Space>
        <Button type="primary" loading={saving} disabled={locked || saving || Boolean(conflict)} onClick={() => void save()}>
          Сохранить оценку
        </Button>
        <Text type="secondary">Ревизия: {revision}</Text>
      </Space>
      <label htmlFor={commentId}>Комментарий</label>
      <Input.TextArea
        id={commentId}
        value={comment}
        maxLength={2000}
        showCount
        disabled={locked}
        autoSize={{ minRows: 2, maxRows: 6 }}
        onChange={(event) => setComment(event.target.value)}
      />
    </Space>
  );
}

function answerText(question: ReviewQuestion) {
  const value = question.answer;
  if (value === null || (Array.isArray(value) && !value.length)) {
    return "Нет ответа";
  }
  if (question.question_type === "text") {
    return String(value);
  }
  const ids = Array.isArray(value) ? value : [value];
  return question.options
    .filter((option) => ids.includes(option.id))
    .map((option) => option.text)
    .join(", ");
}

function ReviewPage() {
  const { attemptId = "" } = useParams();
  const navigate = useNavigate();
  const [review, setReview] = useState<AttemptReview | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [publishing, setPublishing] = useState(false);

  const load = useCallback(async () => {
    try {
      setReview(await reviewService.getReview(attemptId));
      setLoadError(null);
    } catch (reason) {
      setLoadError(getErrorMessage(reason, "Не удалось загрузить работу."));
    }
  }, [attemptId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  const publish = async () => {
    setPublishing(true);
    try {
      await reviewService.publish(attemptId);
      message.success("Результат опубликован");
      await load();
    } catch (reason) {
      message.error(getErrorMessage(reason, "Не удалось опубликовать результат."));
    } finally {
      setPublishing(false);
    }
  };

  if (loadError) {
    return <Result status="error" title="Работа недоступна" subTitle={loadError} />;
  }

  if (!review) {
    return <Spin size="large" tip="Загрузка работы…" fullscreen />;
  }

  const locked = review.status === "published";
  const student = review.student;
  const studentName = [student.last_name, student.first_name].filter(Boolean).join(" ") || student.username;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Space direction="vertical" style={{ width: "100%" }}>
          <Button type="link" style={{ padding: 0 }} onClick={() => navigate(`/exams/${review.exam_id}/monitor`)}>
            ← К монитору экзамена
          </Button>
          <Title level={3} style={{ margin: 0 }}>
            {review.exam_name}: {studentName}
          </Title>
          <Descriptions column={{ xs: 1, md: 3 }} size="small" bordered>
            <Descriptions.Item label="Статус">{STATUS_LABEL[review.status]}</Descriptions.Item>
            <Descriptions.Item label="Завершение">
              {review.finish_reason === "timeout" ? "по времени" : "вручную"}
            </Descriptions.Item>
            <Descriptions.Item label="Баллы">
              {review.result ? `${Number(review.result.score)} из ${Number(review.result.max_score)} (${review.result.percentage}%)` : "—"}
            </Descriptions.Item>
          </Descriptions>
          <Button
            type="primary"
            disabled={review.status !== "graded" || publishing}
            loading={publishing}
            onClick={() => void publish()}
          >
            {locked ? "Результат опубликован" : "Опубликовать результат"}
          </Button>
          {review.status === "submitted" && (
            <Text type="secondary">Опубликовать можно после оценки всех текстовых ответов.</Text>
          )}
        </Space>
      </Card>

      {review.questions.map((question) => (
        <Card
          key={question.id}
          title={`Вопрос ${question.position} · ${question.points} балл.`}
          extra={
            question.grade ? (
              <Tag color={question.grade.status === "pending" ? "warning" : "success"}>
                {question.grade.status === "pending"
                  ? "Ждёт оценки"
                  : `${question.score} из ${question.points} · ${question.grade.grading_type === "manual" ? "вручную" : "автоматически"}`}
              </Tag>
            ) : (
              <Tag>Нет ответа · 0</Tag>
            )
          }
        >
          <Space direction="vertical" style={{ width: "100%" }}>
            <Paragraph style={{ whiteSpace: "pre-wrap", margin: 0 }}>{question.title}</Paragraph>
            {question.question_type !== "text" && (
              <Text type="secondary">
                Правильно: {question.options.filter((option) => option.is_correct).map((option) => option.text).join(", ")}
              </Text>
            )}
            <Card size="small" type="inner" title="Ответ студента">
              <Paragraph style={{ whiteSpace: "pre-wrap", margin: 0 }}>{answerText(question)}</Paragraph>
            </Card>
            {question.question_type === "text" && question.grade?.grading_type === "manual" && (
              <GradeForm
                key={`${question.id}-${question.grade.revision}`}
                attemptId={attemptId}
                question={question}
                locked={locked}
                onSaved={() => void load()}
              />
            )}
          </Space>
        </Card>
      ))}
    </Space>
  );
}

export default ReviewPage;

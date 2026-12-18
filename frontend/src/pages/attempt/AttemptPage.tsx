import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Alert,
  Button,
  Card,
  Checkbox,
  Col,
  Input,
  Modal,
  Radio,
  Result,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
} from "antd";
import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  CheckCircleOutlined,
  ClockCircleOutlined,
  CloudSyncOutlined,
  DisconnectOutlined,
} from "@ant-design/icons";

import { useAnswerSync, type AnswerView, type SaveStatus } from "../../hooks/useAnswerSync";
import {
  attemptsService,
  type AnswerValue,
  type AttemptQuestion,
  type AttemptSnapshot,
} from "../../services/attempts";
import { getErrorMessage, isNetworkError } from "../../services/errors";
import { openSocket, type ConnectionState } from "../../services/socket";
import { useAuthStore } from "../../stores/authStore";

const { Title, Text, Paragraph } = Typography;

const STATUS_TEXT: Record<SaveStatus, string> = {
  saved: "Сохранено",
  saving: "Сохранение…",
  pending: "Ожидает отправки",
  conflict: "Конфликт версий",
  error: "Ошибка",
};

const STATUS_COLOR: Record<SaveStatus, string> = {
  saved: "success",
  saving: "processing",
  pending: "warning",
  conflict: "error",
  error: "error",
};

function isAnswered(value: AnswerValue) {
  if (value === null) {
    return false;
  }
  if (Array.isArray(value)) {
    return value.length > 0;
  }
  return value.trim().length > 0;
}

function formatRemaining(ms: number) {
  const total = Math.max(0, Math.floor(ms / 1000));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  const pad = (value: number) => String(value).padStart(2, "0");
  return hours ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${pad(minutes)}:${pad(seconds)}`;
}

function describeValue(question: AttemptQuestion, value: AnswerValue) {
  if (!isAnswered(value)) {
    return "пустой ответ";
  }
  if (question.question_type === "text") {
    return `«${String(value).slice(0, 80)}»`;
  }
  const ids = Array.isArray(value) ? value : [value as string];
  return question.options
    .filter((option) => ids.includes(option.id))
    .map((option) => option.text)
    .join(", ");
}

interface QuestionEditorProps {
  question: AttemptQuestion;
  answer: AnswerView;
  disabled: boolean;
  onChange: (value: AnswerValue, immediate: boolean) => void;
}

function QuestionEditor({ question, answer, disabled, onChange }: QuestionEditorProps) {
  const labelId = `question-${question.id}-title`;

  if (question.question_type === "single_choice") {
    return (
      <Space direction="vertical">
        <Radio.Group
          aria-labelledby={labelId}
          value={answer.value ?? undefined}
          disabled={disabled}
          onChange={(event) => onChange(event.target.value, true)}
        >
          <Space direction="vertical">
            {question.options.map((option) => (
              <Radio key={option.id} value={option.id}>
                {option.text}
              </Radio>
            ))}
          </Space>
        </Radio.Group>
        <Button
          size="small"
          disabled={disabled || !isAnswered(answer.value)}
          onClick={() => onChange(null, true)}
        >
          Очистить ответ
        </Button>
      </Space>
    );
  }

  if (question.question_type === "multiple_choice") {
    return (
      <Checkbox.Group
        aria-labelledby={labelId}
        value={Array.isArray(answer.value) ? answer.value : []}
        disabled={disabled}
        onChange={(values) => onChange(values.length ? (values as string[]) : null, true)}
      >
        <Space direction="vertical">
          {question.options.map((option) => (
            <Checkbox key={option.id} value={option.id}>
              {option.text}
            </Checkbox>
          ))}
        </Space>
      </Checkbox.Group>
    );
  }

  return (
    <Input.TextArea
      aria-labelledby={labelId}
      value={typeof answer.value === "string" ? answer.value : ""}
      disabled={disabled}
      maxLength={5000}
      showCount
      autoSize={{ minRows: 6, maxRows: 16 }}
      placeholder="Введите ответ"
      onChange={(event) => onChange(event.target.value || null, false)}
    />
  );
}

function AttemptPage() {
  const { attemptId = "" } = useParams();
  const navigate = useNavigate();
  const user = useAuthStore((state) => state.user);

  const [snapshot, setSnapshot] = useState<AttemptSnapshot | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [current, setCurrent] = useState(0);
  const [offset, setOffset] = useState(0);
  const [now, setNow] = useState(() => Date.now());
  const [online, setOnline] = useState(() => navigator.onLine);
  const [socketState, setSocketState] = useState<ConnectionState>("connecting");
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [lostChanges, setLostChanges] = useState<string[]>([]);
  const reloading = useRef(false);

  const finished = snapshot !== null && snapshot.status !== "in_progress";

  const sync = useAnswerSync({
    attemptId,
    userId: user?.id ?? 0,
    onClosed: () => void reload(),
    onServerTime: (serverTime) => setOffset(Date.parse(serverTime) - Date.now()),
  });

  const { load, takeUnsaved } = sync;

  const applySnapshot = useCallback(
    (data: AttemptSnapshot) => {
      setOffset(Date.parse(data.server_now) - Date.now());
      setSnapshot(data);

      load(data);

      if (data.status !== "in_progress") {
        const unsaved = takeUnsaved();
        if (unsaved.length) {
          setLostChanges(unsaved);
        }
      }
    },
    [load, takeUnsaved],
  );

  const reload = useCallback(async () => {
    if (reloading.current) {
      return;
    }
    reloading.current = true;

    try {
      const data = await attemptsService.get(attemptId);
      applySnapshot(data);
      setLoadError(null);
    } catch (error) {
      if (!isNetworkError(error)) {
        setLoadError(getErrorMessage(error, "Не удалось загрузить попытку."));
      }
    } finally {
      reloading.current = false;
    }
  }, [applySnapshot, attemptId]);

  useEffect(() => {
    const timer = window.setTimeout(() => void reload(), 0);
    return () => window.clearTimeout(timer);
  }, [reload]);

  useEffect(() => {
    const tick = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(tick);
  }, []);

  useEffect(() => {
    const goOnline = () => {
      setOnline(true);
      void reload();
    };
    const goOffline = () => setOnline(false);

    window.addEventListener("online", goOnline);
    window.addEventListener("offline", goOffline);

    return () => {
      window.removeEventListener("online", goOnline);
      window.removeEventListener("offline", goOffline);
    };
  }, [reload]);

  useEffect(() => {
    if (!attemptId) {
      return undefined;
    }

    let firstReady = true;

    return openSocket({
      path: `/ws/v1/attempts/${attemptId}/`,
      onState: setSocketState,
      onReady: () => {
        if (!firstReady) {
          void reload();
        }
        firstReady = false;
      },
      onEvent: (event) => {
        if (event.type === "pong" && typeof event.server_time === "string") {
          setOffset(Date.parse(event.server_time) - Date.now());
        }
        if (event.type === "attempt.submitted" || event.type === "result.published") {
          void reload();
        }
      },
    });
  }, [attemptId, reload]);

  const deadline = snapshot ? Date.parse(snapshot.deadline_at) : 0;
  const remaining = deadline - (now + offset);
  const expired = snapshot !== null && remaining <= 0;

  useEffect(() => {
    if (snapshot?.status === "in_progress" && expired) {
      void reload();
    }
  }, [expired, reload, snapshot?.status]);

  const questions = useMemo(() => snapshot?.questions ?? [], [snapshot]);
  const question = questions[current];

  const goTo = (index: number) => {
    if (question) {
      void sync.flush(question.id);
    }
    setCurrent(index);
  };

  const unanswered = questions.filter((item) => !isAnswered(sync.view(item.id).value)).length;

  const openSubmit = async () => {
    setSubmitting(true);
    await sync.flushAll();
    setSubmitting(false);
    setConfirmOpen(true);
  };

  const submit = async () => {
    setSubmitting(true);

    try {
      await attemptsService.submit(attemptId);
      setConfirmOpen(false);
      await reload();
    } catch (error) {
      Modal.error({
        title: "Не удалось завершить попытку",
        content: getErrorMessage(error, "Проверьте соединение и попробуйте снова."),
      });
    } finally {
      setSubmitting(false);
    }
  };

  if (loadError) {
    return (
      <Result
        status="error"
        title="Попытка недоступна"
        subTitle={loadError}
        extra={<Button onClick={() => navigate("/my-exams")}>К моим экзаменам</Button>}
      />
    );
  }

  if (!snapshot) {
    return <Spin size="large" tip="Загрузка попытки…" fullscreen />;
  }

  if (finished) {
    const lost = questions.filter((item) => lostChanges.includes(item.id));

    return (
      <Card style={{ maxWidth: 760, margin: "0 auto" }}>
        <Result
          status="success"
          title="Попытка завершена"
          subTitle={
            snapshot.finish_reason === "timeout"
              ? "Время вышло, сервер завершил попытку автоматически."
              : "Вы завершили попытку."
          }
          extra={
            <Space wrap>
              <Button onClick={() => navigate("/my-exams")}>К моим экзаменам</Button>
              {snapshot.status === "published" && (
                <Button type="primary" onClick={() => navigate(`/attempts/${attemptId}/result`)}>
                  Посмотреть результат
                </Button>
              )}
            </Space>
          }
        >
          <Space direction="vertical" style={{ width: "100%" }}>
            <Text>
              Сохранено ответов: {snapshot.answered_count} из {snapshot.total_questions}.
            </Text>
            {snapshot.status !== "published" && (
              <Text type="secondary">Результат появится после проверки и публикации.</Text>
            )}
            {lost.length > 0 && (
              <Alert
                type="warning"
                showIcon
                message="Эти изменения не успели сохраниться и не попали в работу"
                description={
                  <ul style={{ margin: 0 }}>
                    {lost.map((item) => (
                      <li key={item.id}>Вопрос {item.position}</li>
                    ))}
                  </ul>
                }
              />
            )}
          </Space>
        </Result>
      </Card>
    );
  }

  const answer = question ? sync.view(question.id) : null;
  const locked = expired;
  const lowTime = remaining < 5 * 60 * 1000;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Card>
        <Row justify="space-between" align="middle" gutter={[16, 16]}>
          <Col>
            <Title level={3} style={{ margin: 0 }}>
              {snapshot.exam_name}
            </Title>
            <Text type="secondary">
              Отвечено и сохранено: {sync.answeredCount} из {snapshot.total_questions}
            </Text>
          </Col>
          <Col>
            <Space size={16} wrap>
              {!online && (
                <Tag icon={<DisconnectOutlined />} color="error">
                  Нет сети — ответы ждут отправки
                </Tag>
              )}
              {online && socketState !== "open" && (
                <Tag icon={<CloudSyncOutlined />} color="warning">
                  Переподключение…
                </Tag>
              )}
              <Text
                strong
                role="timer"
                aria-live="off"
                style={{ fontSize: 24, color: lowTime ? "#DC2626" : undefined }}
              >
                <ClockCircleOutlined /> {formatRemaining(remaining)}
              </Text>
            </Space>
          </Col>
        </Row>
        {snapshot.instructions && (
          <Paragraph type="secondary" style={{ marginTop: 12, marginBottom: 0 }}>
            {snapshot.instructions}
          </Paragraph>
        )}
      </Card>

      <Row gutter={16}>
        <Col xs={24} md={7}>
          <Card title="Вопросы">
            <nav aria-label="Навигация по вопросам">
              <Space direction="vertical" style={{ width: "100%" }}>
                {questions.map((item, index) => {
                  const view = sync.view(item.id);
                  const answered = isAnswered(view.value);
                  return (
                    <Button
                      key={item.id}
                      block
                      type={index === current ? "primary" : "default"}
                      aria-current={index === current ? "step" : undefined}
                      onClick={() => goTo(index)}
                      style={{ justifyContent: "space-between", display: "flex" }}
                    >
                      <span>Вопрос {item.position}</span>
                      <span>
                        {answered ? "отвечен" : "без ответа"}
                        {view.status !== "saved" ? ` · ${STATUS_TEXT[view.status]}` : ""}
                      </span>
                    </Button>
                  );
                })}
              </Space>
            </nav>
            <Button
              type="primary"
              danger
              block
              style={{ marginTop: 16 }}
              loading={submitting}
              disabled={submitting || locked}
              onClick={() => void openSubmit()}
            >
              Завершить
            </Button>
          </Card>
        </Col>

        <Col xs={24} md={17}>
          {question && answer && (
            <Card
              title={
                <span id={`question-${question.id}-title`}>
                  Вопрос {question.position} · {question.points} балл.
                </span>
              }
              extra={
                <Tag color={STATUS_COLOR[answer.status]} aria-live="polite">
                  {answer.status === "saved" && answer.savedAt ? (
                    <>
                      <CheckCircleOutlined /> {STATUS_TEXT.saved}
                    </>
                  ) : (
                    STATUS_TEXT[answer.status]
                  )}
                </Tag>
              }
            >
              <Paragraph style={{ whiteSpace: "pre-wrap", fontSize: 16 }}>
                {question.title}
              </Paragraph>
              <Text type="secondary" style={{ display: "block", marginBottom: 12 }}>
                {question.question_type === "single_choice" && "Выберите один вариант."}
                {question.question_type === "multiple_choice" && "Выберите все подходящие варианты."}
                {question.question_type === "text" && "Ответ сохраняется через секунду после паузы."}
              </Text>

              {answer.conflict && (
                <Alert
                  type="error"
                  showIcon
                  style={{ marginBottom: 16 }}
                  message="Ответ изменён в другой вкладке"
                  description={
                    <Space direction="vertical">
                      <Text>
                        На сервере: {describeValue(question, answer.conflict.value)}.
                      </Text>
                      <Text>У вас: {describeValue(question, answer.value)}.</Text>
                      <Space wrap>
                        <Button onClick={() => sync.resolveConflict(question.id, "server")}>
                          Взять версию сервера
                        </Button>
                        <Button type="primary" onClick={() => sync.resolveConflict(question.id, "mine")}>
                          Отправить мой ответ
                        </Button>
                      </Space>
                    </Space>
                  }
                />
              )}

              {answer.error && (
                <Alert type="error" showIcon style={{ marginBottom: 16 }} message={answer.error} />
              )}

              <QuestionEditor
                question={question}
                answer={answer}
                disabled={locked}
                onChange={(value, immediate) => sync.change(question.id, value, immediate)}
              />

              <Row justify="space-between" style={{ marginTop: 24 }}>
                <Button
                  icon={<ArrowLeftOutlined />}
                  disabled={current === 0}
                  onClick={() => goTo(current - 1)}
                >
                  Назад
                </Button>
                <Button
                  icon={<ArrowRightOutlined />}
                  iconPosition="end"
                  disabled={current === questions.length - 1}
                  onClick={() => goTo(current + 1)}
                >
                  Далее
                </Button>
              </Row>
            </Card>
          )}
        </Col>
      </Row>

      <Modal
        open={confirmOpen}
        title="Завершить попытку?"
        okText={sync.unsavedCount ? "Завершить с серверной версией" : "Завершить"}
        cancelText="Вернуться к ответам"
        okButtonProps={{ danger: true, loading: submitting, disabled: submitting }}
        onOk={() => void submit()}
        onCancel={() => setConfirmOpen(false)}
      >
        <Space direction="vertical">
          <Text>Вопросов без ответа: {unanswered}.</Text>
          {sync.unsavedCount > 0 ? (
            <Alert
              type="warning"
              showIcon
              message={`Не сохранено изменений: ${sync.unsavedCount}`}
              description="Они не попадут в работу. Вернитесь к ответам, чтобы дождаться сохранения, или завершите с тем, что уже есть на сервере."
            />
          ) : (
            <Text type="secondary">Все изменения сохранены. После завершения ответы менять нельзя.</Text>
          )}
        </Space>
      </Modal>
    </Space>
  );
}

export default AttemptPage;

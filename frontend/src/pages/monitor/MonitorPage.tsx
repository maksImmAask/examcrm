import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
  Button,
  Card,
  Col,
  Input,
  Progress,
  Result,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
} from "antd";
import type { TableColumnsType } from "antd";
import dayjs from "dayjs";

import { getErrorMessage } from "../../services/errors";
import {
  reviewService,
  type MonitorQuery,
  type MonitorRow,
  type MonitorSnapshot,
  type MonitorStatus,
} from "../../services/review";
import { openSocket, type ConnectionState, type SocketEvent } from "../../services/socket";

const { Title, Text } = Typography;

const REFRESH_INTERVAL_MS = 30000;
const EVENT_REFRESH_THROTTLE_MS = 2000;

const STATUS: Record<MonitorStatus, { label: string; color: string }> = {
  not_started: { label: "Не приступил", color: "default" },
  in_progress: { label: "В процессе", color: "processing" },
  submitted: { label: "Сдана", color: "warning" },
  graded: { label: "Проверена", color: "cyan" },
  published: { label: "Опубликована", color: "success" },
};

const STAGE_LABEL = {
  scheduled: "Запланирован",
  open: "Идёт",
  closed: "Окно закрыто",
};

const STATUS_CHANGING_EVENTS = new Set([
  "attempt.started",
  "attempt.submitted",
  "attempt.graded",
  "result.published",
]);

function MonitorPage() {
  const { examId = "" } = useParams();
  const navigate = useNavigate();

  const [query, setQuery] = useState<MonitorQuery>({ page: 1, page_size: 20 });
  const [search, setSearch] = useState("");
  const [snapshot, setSnapshot] = useState<MonitorSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [socketState, setSocketState] = useState<ConnectionState>("connecting");

  const versions = useRef<Record<string, number>>({});
  const seenEvents = useRef<Set<string>>(new Set());
  const buffer = useRef<SocketEvent[] | null>(null);
  const refreshTimer = useRef<number | undefined>(undefined);
  const queryRef = useRef(query);

  const applyEvent = useCallback((event: SocketEvent): boolean => {
    if (event.event_id) {
      if (seenEvents.current.has(event.event_id)) {
        return false;
      }
      seenEvents.current.add(event.event_id);
    }

    const data = (event.data ?? {}) as Record<string, unknown>;
    let needsRefresh = false;

    if (event.type === "presence.changed") {
      const studentId = Number(data.student_id);
      setSnapshot((current) =>
        current && {
          ...current,
          students: current.students.map((row) =>
            row.student_id === studentId ? { ...row, is_online: data.presence === "online" } : row,
          ),
        },
      );
      return Boolean(queryRef.current.presence);
    }

    const attemptId = event.attempt_id;
    const version = event.version;

    if (!attemptId || typeof version !== "number") {
      return false;
    }

    const known = versions.current[attemptId];

    if (known !== undefined && version <= known) {
      return false;
    }

    if (known !== undefined && version > known + 1) {
      needsRefresh = true;
    }

    versions.current[attemptId] = version;

    setSnapshot((current) => {
      if (!current) {
        return current;
      }

      return {
        ...current,
        students: current.students.map((row) => {
          const matches =
            row.attempt_id === attemptId ||
            (event.type === "attempt.started" && String(row.student_id) === String(data.student_id));

          if (!matches) {
            return row;
          }

          const next: MonitorRow = { ...row, attempt_id: attemptId, event_version: version };

          if (event.type === "attempt.progress") {
            const answered = Number(data.answered_count);
            const total = Number(data.total_questions) || row.total_questions;
            next.answered_questions = answered;
            next.total_questions = total;
            next.progress_percent = total ? Math.round((answered * 100) / total) : 0;
          }

          if (event.type === "attempt.started") {
            next.status = "in_progress";
            next.deadline_at = (data.deadline_at as string) ?? row.deadline_at;
          }

          if (typeof data.status === "string" && event.type !== "attempt.progress") {
            next.status = data.status as MonitorStatus;
          }

          if (event.type === "attempt.submitted") {
            next.finished_at = (data.finished_at as string) ?? row.finished_at;
            next.finish_reason = (data.finish_reason as string) ?? row.finish_reason;
          }

          return next;
        }),
      };
    });

    if (STATUS_CHANGING_EVENTS.has(event.type)) {
      needsRefresh = true;
    }

    return needsRefresh;
  }, []);

  const load = useCallback(async () => {
    buffer.current = buffer.current ?? [];
    setLoading(true);

    try {
      const data = await reviewService.getMonitor(examId, queryRef.current);
      const nextVersions: Record<string, number> = {};
      data.students.forEach((row) => {
        if (row.attempt_id) {
          nextVersions[row.attempt_id] = row.event_version;
        }
      });
      versions.current = nextVersions;
      setSnapshot(data);
      setLoadError(null);

      const pending = buffer.current ?? [];
      buffer.current = null;
      pending.forEach((event) => applyEvent(event));
    } catch (error) {
      buffer.current = null;
      setLoadError(getErrorMessage(error, "Не удалось загрузить монитор."));
    } finally {
      setLoading(false);
    }
  }, [applyEvent, examId]);

  const scheduleRefresh = useCallback(() => {
    if (refreshTimer.current !== undefined) {
      return;
    }
    refreshTimer.current = window.setTimeout(() => {
      refreshTimer.current = undefined;
      void load();
    }, EVENT_REFRESH_THROTTLE_MS);
  }, [load]);

  useEffect(() => {
    queryRef.current = query;
    const timer = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(timer);
  }, [load, query]);

  useEffect(() => {
    const interval = window.setInterval(() => void load(), REFRESH_INTERVAL_MS);
    return () => {
      window.clearInterval(interval);
      window.clearTimeout(refreshTimer.current);
    };
  }, [load]);

  useEffect(() => {
    return openSocket({
      path: `/ws/v1/exams/${examId}/monitor/`,
      onState: (state) => {
        setSocketState(state);
        if (state === "connecting") {
          buffer.current = [];
        }
      },
      onReady: () => void load(),
      onEvent: (event) => {
        if (event.type === "connection.ready" || event.type === "pong") {
          return;
        }
        if (buffer.current) {
          buffer.current.push(event);
          return;
        }
        if (applyEvent(event)) {
          scheduleRefresh();
        }
      },
    });
  }, [applyEvent, examId, load, scheduleRefresh]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setQuery((current) => (current.search === search ? current : { ...current, search, page: 1 }));
    }, 400);
    return () => window.clearTimeout(timer);
  }, [search]);

  const columns: TableColumnsType<MonitorRow> = useMemo(
    () => [
      {
        title: "Студент",
        key: "student",
        render: (_, row) => (
          <Space direction="vertical" size={0}>
            <Text strong>{[row.last_name, row.first_name].filter(Boolean).join(" ") || row.username}</Text>
            <Text type="secondary">{row.username}</Text>
          </Space>
        ),
      },
      {
        title: "Статус",
        dataIndex: "status",
        render: (status: MonitorStatus, row) => (
          <Space direction="vertical" size={0}>
            <Tag color={STATUS[status].color}>{STATUS[status].label}</Tag>
            {row.finish_reason === "timeout" && <Text type="secondary">по времени</Text>}
          </Space>
        ),
      },
      {
        title: "Прогресс",
        key: "progress",
        render: (_, row) => (
          <Space direction="vertical" size={0} style={{ minWidth: 140 }}>
            <Text>
              {row.answered_questions} из {row.total_questions}
            </Text>
            <Progress percent={row.progress_percent} size="small" showInfo={false} aria-hidden />
          </Space>
        ),
      },
      {
        title: "Дедлайн",
        dataIndex: "deadline_at",
        render: (value: string | null) => (value ? dayjs(value).format("HH:mm:ss") : "—"),
      },
      {
        title: "Присутствие",
        dataIndex: "is_online",
        render: (online: boolean) => (
          <Tag color={online ? "success" : "default"}>{online ? "онлайн" : "офлайн"}</Tag>
        ),
      },
      {
        title: "Действия",
        key: "actions",
        render: (_, row) =>
          row.attempt_id && row.status !== "in_progress" ? (
            <Button size="small" onClick={() => navigate(`/attempts/${row.attempt_id}/review`)}>
              Проверка
            </Button>
          ) : null,
      },
    ],
    [navigate],
  );

  if (loadError && !snapshot) {
    return <Result status="error" title="Монитор недоступен" subTitle={loadError} />;
  }

  const stats = snapshot?.statistics;

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Row justify="space-between" align="middle">
        <Col>
          <Title level={2} style={{ margin: 0 }}>
            {snapshot?.exam.name ?? "Монитор"}
          </Title>
          {snapshot && (
            <Text type="secondary">
              {STAGE_LABEL[snapshot.exam.stage]} · {dayjs(snapshot.exam.opens_at).format("DD.MM HH:mm")}–
              {dayjs(snapshot.exam.closes_at).format("HH:mm")}
            </Text>
          )}
        </Col>
        <Col>
          <Space>
            <Tag color={socketState === "open" ? "success" : "warning"}>
              {socketState === "open" ? "Онлайн-обновления включены" : "Переподключение…"}
            </Tag>
            <Button onClick={() => void load()} loading={loading}>
              Обновить
            </Button>
          </Space>
        </Col>
      </Row>

      {stats && (
        <Row gutter={[16, 16]}>
          {(
            [
              ["Всего", stats.total_students],
              ["Не приступили", stats.not_started],
              ["В процессе", stats.in_progress],
              ["Сдали", stats.submitted],
              ["Проверено", stats.graded],
              ["Опубликовано", stats.published],
            ] as const
          ).map(([label, value]) => (
            <Col key={label} xs={12} md={4}>
              <Card size="small">
                <Statistic title={label} value={value} />
              </Card>
            </Col>
          ))}
        </Row>
      )}

      <Card>
        <Space wrap style={{ marginBottom: 16 }}>
          <Input.Search
            aria-label="Поиск по имени"
            placeholder="Поиск по имени или логину"
            allowClear
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            style={{ width: 260 }}
          />
          <Select
            aria-label="Фильтр по статусу"
            style={{ width: 200 }}
            allowClear
            placeholder="Все статусы"
            value={query.status}
            onChange={(status) => setQuery((current) => ({ ...current, status, page: 1 }))}
            options={Object.entries(STATUS).map(([value, item]) => ({ value, label: item.label }))}
          />
          <Select
            aria-label="Фильтр по присутствию"
            style={{ width: 180 }}
            allowClear
            placeholder="Любое присутствие"
            value={query.presence}
            onChange={(presence) => setQuery((current) => ({ ...current, presence, page: 1 }))}
            options={[
              { value: "online", label: "Онлайн" },
              { value: "offline", label: "Офлайн" },
            ]}
          />
        </Space>

        <Table
          rowKey="assignment_id"
          columns={columns}
          dataSource={snapshot?.students ?? []}
          loading={loading && !snapshot}
          locale={{ emptyText: "Нет участников по выбранным условиям" }}
          pagination={{
            current: snapshot?.pagination.page ?? query.page,
            pageSize: query.page_size,
            total: snapshot?.pagination.count ?? 0,
            showSizeChanger: true,
            pageSizeOptions: [10, 20, 50, 100],
            onChange: (page, pageSize) => setQuery((current) => ({ ...current, page, page_size: pageSize })),
          }}
        />
      </Card>
    </Space>
  );
}

export default MonitorPage;

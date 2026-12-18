
import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Row,
  Space,
  Spin,
  Tag,
  Typography,
  message,
} from "antd";
import {
  BookOutlined,
  ClockCircleOutlined,
  PlayCircleOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import {
  studentExamsService,
  type StudentExam,
  type StudentExamStatus,
} from "../../services/studentExams";
import { attemptsService } from "../../services/attempts";
import { getErrorMessage } from "../../services/errors";

const { Title, Text, Paragraph } = Typography;

const statusConfig: Record<
  StudentExamStatus,
  { label: string; color: string }
> = {
  upcoming: { label: "Ожидается", color: "blue" },
  available: { label: "Доступен", color: "success" },
  in_progress: { label: "В процессе", color: "processing" },
  submitted: { label: "Завершён", color: "default" },
  closed: { label: "Закрыт", color: "error" },
};

function formatDate(value: string) {
  return new Date(value).toLocaleString("ru-RU", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

function StudentExamsPage() {
  const navigate = useNavigate();
  const [exams, setExams] = useState<StudentExam[]>([]);
  const [loading, setLoading] = useState(true);
  const [startingId, setStartingId] = useState<string | null>(null);

  const loadExams = useCallback(async () => {
    setLoading(true);

    try {
      const data = await studentExamsService.getAll();
      setExams(data);
    } catch {
      message.error("Не удалось загрузить назначенные экзамены");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadExams(), 0);
    return () => window.clearTimeout(timer);
  }, [loadExams]);

  const handleStart = async (exam: StudentExam) => {
    if (exam.attempt_id) {
      navigate(`/attempts/${exam.attempt_id}`);
      return;
    }

    setStartingId(exam.exam_id);

    try {
      const attempt = await attemptsService.start(exam.exam_id);
      navigate(`/attempts/${attempt.id}`);
    } catch (error) {
      message.error(getErrorMessage(error, "Не удалось начать экзамен"));
      await loadExams();
    } finally {
      setStartingId(null);
    }
  };

  const getAction = (exam: StudentExam) => {
    if (exam.exam_status === "available") {
      return (
        <Button
          type="primary"
          icon={<PlayCircleOutlined />}
          loading={startingId === exam.exam_id}
          onClick={() => handleStart(exam)}
        >
          Начать экзамен
        </Button>
      );
    }

    if (exam.exam_status === "in_progress") {
      return (
        <Button
          type="primary"
          icon={<PlayCircleOutlined />}
          loading={startingId === exam.exam_id}
          onClick={() => handleStart(exam)}
        >
          Продолжить
        </Button>
      );
    }

    if (exam.exam_status === "submitted") {
      if (exam.attempt_status === "published") {
        return (
          <Button onClick={() => navigate(`/attempts/${exam.attempt_id}/result`)}>
            Результат
          </Button>
        );
      }

      return <Tag color="default">Сдано, ждёт проверки</Tag>;
    }

    if (exam.exam_status === "upcoming") {
      return <Button disabled>Ещё не начался</Button>;
    }

    return <Button disabled>Время истекло</Button>;
  };

  return (
    <div>
      <Row
        justify="space-between"
        align="middle"
        style={{ marginBottom: 24 }}
      >
        <Col>
          <Title level={2} style={{ margin: 0 }}>
            Мои экзамены
          </Title>
          <Text type="secondary">
            Здесь находятся экзамены, назначенные преподавателями
          </Text>
        </Col>

        <Col>
          <Button
            icon={<ReloadOutlined />}
            onClick={loadExams}
            loading={loading}
          >
            Обновить
          </Button>
        </Col>
      </Row>

      {loading ? (
        <div style={{ padding: 60, textAlign: "center" }}>
          <Spin size="large" />
        </div>
      ) : exams.length === 0 ? (
        <Card>
          <Empty description="Вам пока не назначили экзамены" />
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {exams.map((exam) => {
            const status = statusConfig[exam.exam_status];

            return (
              <Col xs={24} md={12} xl={8} key={exam.id}>
                <Card
                  style={{ height: "100%" }}
                  actions={[
                    <div key="action" style={{ padding: "0 12px" }}>
                      {getAction(exam)}
                    </div>,
                  ]}
                >
                  <Space
                    direction="vertical"
                    size={12}
                    style={{ width: "100%" }}
                  >
                    <Row justify="space-between" align="middle">
                      <BookOutlined
                        style={{ fontSize: 24, color: "#1677ff" }}
                      />
                      <Tag color={status.color}>{status.label}</Tag>
                    </Row>

                    <Title level={4} style={{ margin: 0 }}>
                      {exam.name}
                    </Title>

                    <Paragraph
                      type="secondary"
                      ellipsis={{ rows: 3 }}
                      style={{ minHeight: 60, marginBottom: 0 }}
                    >
                      {exam.instructions || "Инструкции не указаны"}
                    </Paragraph>

                    <Space direction="vertical" size={6}>
                      <Text>
                        <ClockCircleOutlined /> Продолжительность:{" "}
                        {exam.duration_minutes} мин.
                      </Text>

                      <Text type="secondary">
                        Начало: {formatDate(exam.opens_at)}
                      </Text>

                      <Text type="secondary">
                        Окончание: {formatDate(exam.closes_at)}
                      </Text>

                      {exam.deadline_at &&
                        exam.exam_status === "in_progress" && (
                          <Alert
                            type="info"
                            showIcon
                            message={`Срок попытки: ${formatDate(exam.deadline_at)}`}
                          />
                        )}
                    </Space>

                    {exam.result && (
                      <Alert
                        type={exam.result.is_passed ? "success" : "warning"}
                        message={`Результат: ${exam.result.percentage}%`}
                        description={
                          `${exam.result.earned_points} из ${exam.result.total_points} баллов`
                        }
                      />
                    )}
                  </Space>
                </Card>
              </Col>
            );
          })}
        </Row>
      )}

    </div>
  );
}

export default StudentExamsPage;

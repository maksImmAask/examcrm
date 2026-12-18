import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Card, Empty, List, Space, Spin, Tag, Typography } from "antd";

import { getErrorMessage } from "../../services/errors";
import { reviewService, type PendingGrade } from "../../services/review";
import { studentExamsService, type StudentExam } from "../../services/studentExams";
import { useAuthStore } from "../../stores/authStore";

const { Title, Text, Paragraph } = Typography;

function StudentResults() {
  const navigate = useNavigate();
  const [exams, setExams] = useState<StudentExam[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    studentExamsService
      .getAll()
      .then(setExams)
      .catch((reason) => setError(getErrorMessage(reason, "Не удалось загрузить результаты.")));
  }, []);

  if (error) {
    return <Alert type="error" showIcon message={error} />;
  }

  if (!exams) {
    return <Spin tip="Загрузка…" />;
  }

  const finished = exams.filter((exam) => exam.attempt_id && exam.attempt_status !== "in_progress");

  if (!finished.length) {
    return <Empty description="Пока нет сданных экзаменов" />;
  }

  return (
    <List
      dataSource={finished}
      renderItem={(exam) => (
        <List.Item
          actions={[
            exam.attempt_status === "published" ? (
              <Button key="open" type="primary" onClick={() => navigate(`/attempts/${exam.attempt_id}/result`)}>
                Открыть результат
              </Button>
            ) : (
              <Tag key="wait">Ожидает публикации</Tag>
            ),
          ]}
        >
          <List.Item.Meta
            title={exam.name}
            description={
              exam.result
                ? `${exam.result.earned_points} из ${exam.result.total_points} · ${exam.result.percentage}% · ${exam.result.is_passed ? "сдал" : "не сдал"}`
                : "Работа сдана, баллы появятся после проверки"
            }
          />
        </List.Item>
      )}
    />
  );
}

function PendingGrades() {
  const navigate = useNavigate();
  const [items, setItems] = useState<PendingGrade[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    reviewService
      .getPending()
      .then(setItems)
      .catch((reason) => setError(getErrorMessage(reason, "Не удалось загрузить очередь проверки.")));
  }, []);

  if (error) {
    return <Alert type="error" showIcon message={error} />;
  }

  if (!items) {
    return <Spin tip="Загрузка…" />;
  }

  if (!items.length) {
    return <Empty description="Нет ответов, ожидающих проверки" />;
  }

  return (
    <List
      dataSource={items}
      renderItem={(item) => (
        <List.Item
          actions={[
            <Button key="review" type="primary" onClick={() => navigate(`/attempts/${item.attempt_id}/review`)}>
              Проверить
            </Button>,
          ]}
        >
          <List.Item.Meta
            title={`${item.exam_name} · ${item.student_username}`}
            description={
              <Space direction="vertical" size={0}>
                <Text>{item.question_title}</Text>
                <Paragraph type="secondary" ellipsis={{ rows: 2 }} style={{ margin: 0 }}>
                  {String(item.answer_value ?? "")}
                </Paragraph>
              </Space>
            }
          />
        </List.Item>
      )}
    />
  );
}

function ResultsPage() {
  const role = useAuthStore((state) => state.user?.role);

  return (
    <Space direction="vertical" size={16} style={{ width: "100%" }}>
      <Title level={2} style={{ margin: 0 }}>
        {role === "student" ? "Мои результаты" : "Проверка ответов"}
      </Title>
      <Card>{role === "student" ? <StudentResults /> : <PendingGrades />}</Card>
    </Space>
  );
}

export default ResultsPage;

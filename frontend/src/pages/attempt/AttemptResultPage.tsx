import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Button, Card, Descriptions, List, Result, Space, Spin, Tag, Typography } from "antd";

import { attemptsService, type AnswerValue, type ResultQuestion, type StudentResult } from "../../services/attempts";
import { getApiError } from "../../services/errors";

const { Title, Text, Paragraph } = Typography;

function answerText(question: ResultQuestion, value: AnswerValue) {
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

function AttemptResultPage() {
  const { attemptId = "" } = useParams();
  const navigate = useNavigate();
  const [result, setResult] = useState<StudentResult | null>(null);
  const [error, setError] = useState<{ code?: string; detail?: string } | null>(null);

  useEffect(() => {
    let active = true;

    attemptsService
      .getResult(attemptId)
      .then((data) => active && setResult(data))
      .catch((reason) => active && setError(getApiError(reason)));

    return () => {
      active = false;
    };
  }, [attemptId]);

  const back = <Button onClick={() => navigate("/my-exams")}>К моим экзаменам</Button>;

  if (error) {
    return (
      <Result
        status={error.code === "result_not_published" ? "info" : "error"}
        title={error.code === "result_not_published" ? "Результат ещё не опубликован" : "Результат недоступен"}
        subTitle={
          error.code === "result_not_published"
            ? "Работа сдана. Баллы появятся после проверки преподавателем."
            : error.detail
        }
        extra={back}
      />
    );
  }

  if (!result) {
    return <Spin size="large" tip="Загрузка результата…" fullscreen />;
  }

  return (
    <Space direction="vertical" size={16} style={{ width: "100%", maxWidth: 900, margin: "0 auto" }}>
      <Card>
        <Title level={3}>{result.exam_name}</Title>
        <Descriptions column={{ xs: 1, sm: 2 }} bordered size="small">
          <Descriptions.Item label="Баллы">
            {Number(result.score)} из {Number(result.max_score)}
          </Descriptions.Item>
          <Descriptions.Item label="Процент">{result.percentage}%</Descriptions.Item>
          <Descriptions.Item label="Проходной порог">{result.pass_percent}%</Descriptions.Item>
          <Descriptions.Item label="Итог">
            <Tag color={result.is_passed ? "success" : "error"}>
              {result.is_passed ? "Сдал" : "Не сдал"}
            </Tag>
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card title="Разбивка по вопросам">
        <List
          dataSource={result.questions}
          renderItem={(question) => (
            <List.Item>
              <Space direction="vertical" style={{ width: "100%" }}>
                <Text strong>
                  Вопрос {question.position}: {question.score} из {question.points}
                </Text>
                <Paragraph style={{ whiteSpace: "pre-wrap", margin: 0 }}>{question.title}</Paragraph>
                <Text>
                  <Text type="secondary">Ваш ответ: </Text>
                  <span style={{ whiteSpace: "pre-wrap" }}>{answerText(question, question.answer)}</span>
                </Text>
                {question.comment && (
                  <Text>
                    <Text type="secondary">Комментарий преподавателя: </Text>
                    {question.comment}
                  </Text>
                )}
              </Space>
            </List.Item>
          )}
        />
      </Card>

      {back}
    </Space>
  );
}

export default AttemptResultPage;

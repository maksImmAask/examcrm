
import { Card, Empty, Typography } from "antd";
import { useLocation } from "react-router-dom";

const { Title, Text } = Typography;

const pageTitles: Record<string, string> = {
  exams: "Экзамены",
  questions: "Банк вопросов",
  groups: "Группы",
  users: "Пользователи",
  results: "Результаты",
  settings: "Настройки",
};

function SectionPage() {
  const location = useLocation();
  const section = location.pathname.split("/")[1];
  const title = pageTitles[section] ?? "Раздел";

  return (
    <div>
      <Title level={2}>{title}</Title>

      <Card>
        <Empty
          description={
            <Text type="secondary">
              Раздел подготовлен. Функциональность добавим следующим этапом.
            </Text>
          }
        />
      </Card>
    </div>
  );
}

export default SectionPage;

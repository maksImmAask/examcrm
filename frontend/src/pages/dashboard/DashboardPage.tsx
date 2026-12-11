
import {
  BookOutlined,
  FileTextOutlined,
  TeamOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { Card, Col, Row, Space, Typography } from "antd";

const { Title, Text } = Typography;

const statistics = [
  {
    title: "Экзамены",
    description: "Управление экзаменами",
    icon: <BookOutlined />,
  },
  {
    title: "Вопросы",
    description: "Банк вопросов",
    icon: <FileTextOutlined />,
  },
  {
    title: "Группы",
    description: "Учебные группы",
    icon: <TeamOutlined />,
  },
  {
    title: "Пользователи",
    description: "Участники системы",
    icon: <UserOutlined />,
  },
];

function DashboardPage() {
  return (
    <Space direction="vertical" size={24} style={{ width: "100%" }}>
      <div>
        <Title level={2} style={{ margin: 0 }}>
          Панель управления
        </Title>
        <Text type="secondary">
          Добро пожаловать в систему Online Exam
        </Text>
      </div>

      <Row gutter={[16, 16]}>
        {statistics.map((item) => (
          <Col xs={24} sm={12} xl={6} key={item.title}>
            <Card>
              <Space size={16}>
                <div
                  style={{
                    width: 48,
                    height: 48,
                    borderRadius: 12,
                    background: "#EFF6FF",
                    color: "#2563EB",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "center",
                    fontSize: 22,
                  }}
                >
                  {item.icon}
                </div>

                <div>
                  <Text strong>{item.title}</Text>
                  <br />
                  <Text type="secondary">{item.description}</Text>
                </div>
              </Space>
            </Card>
          </Col>
        ))}
      </Row>

      <Card title="Рабочая область">
        <Text type="secondary">
          Здесь будут отображаться данные и статистика из backend.
        </Text>
      </Card>
    </Space>
  );
}

export default DashboardPage;


import { useState } from "react";
import { getApiError } from "../../services/errors";
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  Space,
  Typography,
} from "antd";
import {
  BookOutlined,
  LockOutlined,
  UserOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";

import { authService } from "../../services/auth";
import { useAuthStore } from "../../stores/authStore";

const { Title, Text } = Typography;

interface LoginFormValues {
  username: string;
  password: string;
}

function LoginPage() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const navigate = useNavigate();
  const setTokens = useAuthStore((state) => state.setTokens);
  const setUser = useAuthStore((state) => state.setUser);

  const handleLogin = async (values: LoginFormValues) => {
    setLoading(true);
    setError(null);

    try {
      const tokens = await authService.login(values);
      setTokens(tokens);

      const user = await authService.getMe();
      setUser(user);

      navigate("/dashboard", { replace: true });
    } catch (err) {
      useAuthStore.getState().logout();

      const apiError = getApiError(err);

      if (apiError.status === 401) {
        setError("Неверный логин или пароль.");
      } else if (apiError.status === 429) {
        setError(apiError.detail || "Слишком много попыток входа. Подождите минуту.");
      } else if (apiError.status) {
        setError(apiError.detail || "Не удалось выполнить вход.");
      } else {
        setError("Не удалось подключиться к серверу.");
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
        background: "#F5F7FA",
      }}
    >
      <Card
        style={{
          width: "100%",
          maxWidth: 420,
          borderRadius: 16,
          boxShadow: "0 8px 32px rgba(15, 23, 42, 0.06)",
        }}
        styles={{ body: { padding: 32 } }}
      >
        <Space
          direction="vertical"
          size={8}
          style={{ width: "100%", marginBottom: 28, textAlign: "center" }}
        >
          <BookOutlined style={{ fontSize: 38, color: "#2563EB" }} />

          <Title level={2} style={{ margin: 0 }}>
            Online Exam
          </Title>

          <Text type="secondary">
            Войдите в свою учётную запись
          </Text>
        </Space>

        {error && (
          <Alert
            message={error}
            type="error"
            showIcon
            style={{ marginBottom: 20 }}
          />
        )}

        <Form<LoginFormValues>
          layout="vertical"
          size="large"
          onFinish={handleLogin}
          requiredMark={false}
        >
          <Form.Item
            label="Имя пользователя"
            name="username"
            rules={[
              {
                required: true,
                message: "Введите имя пользователя",
              },
            ]}
          >
            <Input
              prefix={<UserOutlined />}
              placeholder="Username"
              autoComplete="username"
            />
          </Form.Item>

          <Form.Item
            label="Пароль"
            name="password"
            rules={[
              {
                required: true,
                message: "Введите пароль",
              },
            ]}
          >
            <Input.Password
              prefix={<LockOutlined />}
              placeholder="Пароль"
              autoComplete="current-password"
            />
          </Form.Item>

          <Form.Item style={{ marginBottom: 0 }}>
            <Button
              type="primary"
              htmlType="submit"
              block
              loading={loading}
            >
              Войти
            </Button>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}

export default LoginPage;

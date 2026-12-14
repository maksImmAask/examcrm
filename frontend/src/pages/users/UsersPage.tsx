
import { useEffect, useState } from "react";
import {
  Button,
  Card,
  Form,
  Input,
  Modal,
  Popconfirm,
  Select,
  Space,
  Switch,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { TableColumnsType } from "antd";
import { DeleteOutlined } from "@ant-design/icons";
import {
  PlusOutlined,
  ReloadOutlined,
  EditOutlined,
  LockOutlined,
  UnlockOutlined,
} from "@ant-design/icons";

import type { User, UserRole } from "../../types/auth";
import { usersService } from "../../services/users";
import type { UserPayload } from "../../services/users";

const roleLabels: Record<UserRole, string> = {
  admin: "Администратор",
  teacher: "Преподаватель",
  student: "Студент",
};

function UsersPage() {
  const [users, setUsers] = useState<User[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingUser, setEditingUser] = useState<User | null>(null);

  const [search, setSearch] = useState("");
  const [role, setRole] = useState<string>();
  const [status, setStatus] = useState<string>();

  const [form] = Form.useForm<UserPayload>();
  const deleteUser = async (user: User) => {
    try {
        await usersService.delete(user.id);
        message.success("Пользователь удалён");
        await loadUsers();
    } catch (error: any) {
        const detail = error.response?.data?.detail;
        message.error(detail || "Не удалось удалить пользователя");
    }
    };

  const loadUsers = async () => {
    setLoading(true);

    try {
      const data = await usersService.getAll({
        search,
        role,
        is_active: status,
      });

      setUsers(data);
    } catch {
      message.error("Не удалось загрузить пользователей.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadUsers();
  }, [search, role, status]);

  const openCreateModal = () => {
    setEditingUser(null);
    form.resetFields();
    form.setFieldsValue({
      username: "",
      first_name: "",
      last_name: "",
      email: "",
      role: "student",
      is_active: true,
      password: "",
    });
    setModalOpen(true);
  };

  const openEditModal = (user: User) => {
    setEditingUser(user);
    form.resetFields();
    form.setFieldsValue({
      username: user.username,
      first_name: user.first_name,
      last_name: user.last_name,
      email: user.email,
      role: user.role,
      is_active: user.is_active,
      password: "",
    });
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setEditingUser(null);
    form.resetFields();
  };

  const handleSubmit = async (values: UserPayload) => {
    setSaving(true);

    try {
      const payload = { ...values };

      if (!payload.password) {
        delete payload.password;
      }

      if (editingUser) {
        await usersService.update(editingUser.id, payload);
        message.success("Пользователь успешно обновлён.");
      } else {
        await usersService.create(payload);
        message.success("Пользователь успешно создан.");
      }

      closeModal();
      await loadUsers();
    } catch (error: any) {
      const data = error.response?.data;

      if (data && typeof data === "object") {
        const firstError = Object.values(data).flat().find(Boolean);
        message.error(
          typeof firstError === "string"
            ? firstError
            : "Проверьте введённые данные.",
        );
      } else {
        message.error("Не удалось сохранить пользователя.");
      }
    } finally {
      setSaving(false);
    }
  };

  const toggleUserStatus = async (user: User) => {
    try {
      await usersService.update(user.id, {
        is_active: !user.is_active,
      });

      message.success(
        user.is_active
          ? "Пользователь заблокирован."
          : "Пользователь разблокирован.",
      );

      await loadUsers();
    } catch {
      message.error("Не удалось изменить статус пользователя.");
    }
  };

  const columns: TableColumnsType<User> = [
    {
      title: "Пользователь",
      key: "user",
      render: (_, user) => (
        <div>
          <Typography.Text strong>
            {[user.first_name, user.last_name].filter(Boolean).join(" ") ||
              user.username}
          </Typography.Text>
          <br />
          <Typography.Text type="secondary">
            @{user.username}
          </Typography.Text>
        </div>
      ),
    },
    {
      title: "Email",
      dataIndex: "email",
      key: "email",
      render: (email: string) => email || "—",
    },
    {
      title: "Роль",
      dataIndex: "role",
      key: "role",
      render: (value: UserRole) => (
        <Tag color={value === "admin" ? "purple" : value === "teacher" ? "blue" : "green"}>
          {roleLabels[value]}
        </Tag>
      ),
    },
    {
      title: "Статус",
      dataIndex: "is_active",
      key: "is_active",
      render: (active: boolean) => (
        <Tag color={active ? "success" : "error"}>
          {active ? "Активен" : "Заблокирован"}
        </Tag>
      ),
    },
    {
      title: "Дата регистрации",
      dataIndex: "date_joined",
      key: "date_joined",
      render: (value: string) =>
        new Date(value).toLocaleDateString("ru-RU"),
    },
    {
      title: "Действия",
      key: "actions",
      width: 150,
      render: (_, user) => (
  <Space>
    <Button
      type="text"
      icon={<EditOutlined />}
      title="Редактировать"
      onClick={() => openEditModal(user)}
    />

    <Popconfirm
      title="Удалить пользователя?"
      description={`Аккаунт @${user.username} будет удалён без возможности восстановления.`}
      onConfirm={() => deleteUser(user)}
      okText="Удалить"
      cancelText="Отмена"
      okButtonProps={{ danger: true }}
    >
      <Button
        type="text"
        danger
        icon={<DeleteOutlined />}
        title="Удалить пользователя"
      />
    </Popconfirm>

    <Popconfirm
      title={
        user.is_active
          ? "Заблокировать пользователя?"
          : "Разблокировать пользователя?"
      }
      onConfirm={() => toggleUserStatus(user)}
      okText="Да"
      cancelText="Отмена"
    >
      <Button
        type="text"
        danger={user.is_active}
        icon={user.is_active ? <LockOutlined /> : <UnlockOutlined />}
      />
    </Popconfirm>
  </Space>
),
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: 16,
        }}
      >
        <div>
          <Typography.Title level={3} style={{ margin: 0 }}>
            Пользователи
          </Typography.Title>
          <Typography.Text type="secondary">
            Управление администраторами, преподавателями и студентами
          </Typography.Text>
        </div>

        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={openCreateModal}
        >
          Добавить пользователя
        </Button>
      </div>

      <Card>
        <Space
          wrap
          style={{ width: "100%", marginBottom: 20 }}
        >
          <Input.Search
            placeholder="Поиск по имени, логину или email"
            allowClear
            style={{ width: 300 }}
            onSearch={setSearch}
          />

          <Select
            placeholder="Все роли"
            allowClear
            style={{ width: 190 }}
            value={role}
            onChange={setRole}
            options={[
              { label: "Администратор", value: "admin" },
              { label: "Преподаватель", value: "teacher" },
              { label: "Студент", value: "student" },
            ]}
          />

          <Select
            placeholder="Все статусы"
            allowClear
            style={{ width: 170 }}
            value={status}
            onChange={setStatus}
            options={[
              { label: "Активные", value: "true" },
              { label: "Заблокированные", value: "false" },
            ]}
          />

          <Button
            icon={<ReloadOutlined />}
            onClick={loadUsers}
          >
            Обновить
          </Button>
        </Space>

        <Table<User>
          rowKey="id"
          columns={columns}
          dataSource={users}
          loading={loading}
          pagination={{
            pageSize: 10,
            showSizeChanger: true,
            pageSizeOptions: [10, 20, 50],
            showTotal: (total) => `Всего пользователей: ${total}`,
          }}
          scroll={{ x: 850 }}
          locale={{
            emptyText: "Пользователи не найдены",
          }}
        />
      </Card>

      <Modal
        title={editingUser ? "Редактирование пользователя" : "Новый пользователь"}
        open={modalOpen}
        onCancel={closeModal}
        onOk={() => form.submit()}
        confirmLoading={saving}
        okText={editingUser ? "Сохранить" : "Создать"}
        cancelText="Отмена"
        destroyOnClose
      >
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSubmit}
        >
          <Form.Item
            label="Логин"
            name="username"
            rules={[
              { required: true, message: "Введите логин" },
              { min: 3, message: "Минимум 3 символа" },
            ]}
          >
            <Input placeholder="Например, student01" />
          </Form.Item>

          <Form.Item
            label="Имя"
            name="first_name"
          >
            <Input placeholder="Имя пользователя" />
          </Form.Item>

          <Form.Item
            label="Фамилия"
            name="last_name"
          >
            <Input placeholder="Фамилия пользователя" />
          </Form.Item>

          <Form.Item
            label="Email"
            name="email"
            rules={[
              { type: "email", message: "Введите корректный email" },
            ]}
          >
            <Input placeholder="user@example.com" />
          </Form.Item>

          <Form.Item
            label="Роль"
            name="role"
            rules={[{ required: true, message: "Выберите роль" }]}
          >
            <Select
              options={[
                { label: "Студент", value: "student" },
                { label: "Преподаватель", value: "teacher" },
                { label: "Администратор", value: "admin" },
              ]}
            />
          </Form.Item>

            <Form.Item
            label={editingUser ? "Новый пароль (необязательно)" : "Пароль"}
            name="password"
            rules={[
                ...(!editingUser
                ? [{ required: true, message: "Введите пароль" }]
                : []),
                {
                validator: (_, value) =>
                    !value || value.length >= 8
                    ? Promise.resolve()
                    : Promise.reject(new Error("Минимум 8 символов")),
                },
            ]}
            >
            <Input.Password placeholder="Минимум 8 символов" />
            </Form.Item>

          <Form.Item
            label="Учётная запись активна"
            name="is_active"
            valuePropName="checked"
          >
            <Switch />
          </Form.Item>
        </Form>
      </Modal>
    </Space>
  );
}

export default UsersPage;

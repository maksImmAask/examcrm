
import { useCallback, useEffect, useState } from "react";
import { getErrorMessage } from "../../services/errors";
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

import {
  PlusOutlined,
  ReloadOutlined,
  EditOutlined,
  DeleteOutlined,
  TeamOutlined,
} from "@ant-design/icons";

import { useAuthStore } from "../../stores/authStore";
import { usersService } from "../../services/users";
import { groupsService } from "../../services/groups";
import type {
  StudyGroup,
  StudyGroupPayload,
} from "../../services/groups";
import type { User } from "../../types/auth";

function GroupsPage() {
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === "admin";

  const [groups, setGroups] = useState<StudyGroup[]>([]);
  const [teachers, setTeachers] = useState<User[]>([]);
  const [students, setStudents] = useState<User[]>([]);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingGroup, setEditingGroup] = useState<StudyGroup | null>(null);
  const [search, setSearch] = useState("");

  const [form] = Form.useForm<StudyGroupPayload>();
  const [formValues, setFormValues] = useState<Partial<StudyGroupPayload>>({});

  const loadGroups = useCallback(async () => {
    setLoading(true);

    try {
      const data = await groupsService.getAll(search);
      setGroups(data);
    } catch {
      message.error("Не удалось загрузить учебные группы.");
    } finally {
      setLoading(false);
    }
  }, [search]);

  const loadMembers = useCallback(async () => {
    if (!isAdmin) return;

    try {
      const [teacherData, studentData] = await Promise.all([
        usersService.getAll({
          role: "teacher",
          is_active: "true",
        }),
        usersService.getAll({
          role: "student",
          is_active: "true",
        }),
      ]);

      setTeachers(teacherData);
      setStudents(studentData);
    } catch {
      message.error("Не удалось загрузить список преподавателей и студентов.");
    }
  }, [isAdmin]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadGroups(), 0);
    return () => window.clearTimeout(timer);
  }, [loadGroups]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadMembers(), 0);
    return () => window.clearTimeout(timer);
  }, [loadMembers]);

  const openCreateModal = () => {
    setEditingGroup(null);
    form.resetFields();

    setFormValues({
      name: "",
      description: "",
      teacher: undefined as unknown as number,
      teachers: [],
      students: [],
      is_active: true,
    });

    setModalOpen(true);
  };

  const openEditModal = (group: StudyGroup) => {
    setEditingGroup(group);
    form.resetFields();

    setFormValues({
      name: group.name,
      description: group.description,
      teacher: group.teacher,
      teachers: group.teachers,
      students: group.students,
      is_active: group.is_active,
    });

    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setEditingGroup(null);
    form.resetFields();
  };

  const handleSubmit = async (values: StudyGroupPayload) => {
    setSaving(true);

    try {
      if (editingGroup) {
        await groupsService.update(editingGroup.id, values);
        message.success("Учебная группа обновлена.");
      } else {
        await groupsService.create(values);
        message.success("Учебная группа создана.");
      }

      closeModal();
      await loadGroups();
    } catch (error) {
      message.error(getErrorMessage(error, "Не удалось сохранить учебную группу."));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (group: StudyGroup) => {
    try {
      await groupsService.delete(group.id);
      message.success("Учебная группа удалена.");
      await loadGroups();
    } catch {
      message.error("Не удалось удалить учебную группу.");
    }
  };

  const getUserLabel = (item: User) => {
    const fullName = [item.first_name, item.last_name]
      .filter(Boolean)
      .join(" ");

    return fullName
      ? `${fullName} (@${item.username})`
      : item.username;
  };

  const columns: TableColumnsType<StudyGroup> = [
    {
      title: "Название группы",
      dataIndex: "name",
      key: "name",
      render: (name: string, group) => (
        <Space>
          <TeamOutlined style={{ color: "#2563EB", fontSize: 18 }} />
          <div>
            <Typography.Text strong>{name}</Typography.Text>
            <br />
            <Typography.Text type="secondary">
              {group.description || "Без описания"}
            </Typography.Text>
          </div>
        </Space>
      ),
    },
    {
      title: "Основной преподаватель",
      dataIndex: "teacher_name",
      key: "teacher_name",
    },
    {
      title: "Преподаватели",
      dataIndex: "teachers_names",
      key: "teachers_names",
      render: (names: string[]) =>
        names.length ? names.join(", ") : "—",
    },
    {
      title: "Студенты",
      dataIndex: "students_count",
      key: "students_count",
      align: "center",
      render: (count: number) => (
        <Tag color="blue">{count}</Tag>
      ),
    },
    {
      title: "Статус",
      dataIndex: "is_active",
      key: "is_active",
      render: (active: boolean) => (
        <Tag color={active ? "success" : "default"}>
          {active ? "Активна" : "Неактивна"}
        </Tag>
      ),
    },
    ...(isAdmin
      ? [
          {
            title: "Действия",
            key: "actions",
            width: 110,
            render: (_: unknown, group: StudyGroup) => (
              <Space>
                <Button
                  type="text"
                  icon={<EditOutlined />}
                  title="Редактировать"
                  onClick={() => openEditModal(group)}
                />

                <Popconfirm
                  title="Удалить учебную группу?"
                  description="Это действие нельзя отменить."
                  okText="Удалить"
                  cancelText="Отмена"
                  okButtonProps={{ danger: true }}
                  onConfirm={() => handleDelete(group)}
                >
                  <Button
                    type="text"
                    danger
                    icon={<DeleteOutlined />}
                    title="Удалить"
                  />
                </Popconfirm>
              </Space>
            ),
          } satisfies TableColumnsType<StudyGroup>[number],
        ]
      : []),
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
            Учебные группы
          </Typography.Title>
          <Typography.Text type="secondary">
            Управление группами, преподавателями и студентами
          </Typography.Text>
        </div>

        {isAdmin && (
          <Button
            type="primary"
            icon={<PlusOutlined />}
            onClick={openCreateModal}
          >
            Создать группу
          </Button>
        )}
      </div>

      <Card>
        <Space
          wrap
          style={{ width: "100%", marginBottom: 20 }}
        >
          <Input.Search
            placeholder="Поиск по названию или описанию"
            allowClear
            style={{ width: 320 }}
            onSearch={setSearch}
          />

          <Button
            icon={<ReloadOutlined />}
            onClick={loadGroups}
          >
            Обновить
          </Button>
        </Space>

        <Table<StudyGroup>
          rowKey="id"
          columns={columns}
          dataSource={groups}
          loading={loading}
          pagination={{
            pageSize: 10,
            showSizeChanger: true,
            pageSizeOptions: [10, 20, 50],
            showTotal: (total) => `Всего групп: ${total}`,
          }}
          scroll={{ x: 900 }}
          locale={{
            emptyText: "Учебные группы не найдены",
          }}
        />
      </Card>

      {isAdmin && (
        <Modal
          title={editingGroup ? "Редактирование группы" : "Новая группа"}
          open={modalOpen}
          onCancel={closeModal}
          onOk={() => form.submit()}
          confirmLoading={saving}
          okText={editingGroup ? "Сохранить" : "Создать"}
          cancelText="Отмена"
          width={650}
          destroyOnClose
        >
          <Form
            form={form}
            initialValues={formValues}
            layout="vertical"
            onFinish={handleSubmit}
          >
            <Form.Item
              label="Название группы"
              name="name"
              rules={[
                { required: true, message: "Введите название группы" },
                { max: 150, message: "Максимум 150 символов" },
              ]}
            >
              <Input placeholder="Например, Математика — группа 10А" />
            </Form.Item>

            <Form.Item
              label="Описание"
              name="description"
            >
              <Input.TextArea
                rows={3}
                placeholder="Описание учебной группы"
              />
            </Form.Item>

            <Form.Item
              label="Основной преподаватель"
              name="teacher"
              rules={[
                { required: true, message: "Выберите преподавателя" },
              ]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                placeholder="Выберите преподавателя"
                options={teachers.map((item) => ({
                  value: item.id,
                  label: getUserLabel(item),
                }))}
              />
            </Form.Item>

            <Form.Item
              label="Дополнительные преподаватели"
              name="teachers"
            >
              <Select
                mode="multiple"
                showSearch
                optionFilterProp="label"
                placeholder="Выберите преподавателей"
                options={teachers.map((item) => ({
                  value: item.id,
                  label: getUserLabel(item),
                }))}
              />
            </Form.Item>

            <Form.Item
              label="Студенты"
              name="students"
            >
              <Select
                mode="multiple"
                showSearch
                optionFilterProp="label"
                placeholder="Добавьте студентов в группу"
                options={students.map((item) => ({
                  value: item.id,
                  label: getUserLabel(item),
                }))}
              />
            </Form.Item>

            <Form.Item
              label="Группа активна"
              name="is_active"
              valuePropName="checked"
            >
              <Switch />
            </Form.Item>
          </Form>
        </Modal>
      )}
    </Space>
  );
}

export default GroupsPage;

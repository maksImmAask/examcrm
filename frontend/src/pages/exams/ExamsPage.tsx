
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  DatePicker,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Statistic,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { TableColumnsType } from "antd";
import {
  BookOutlined,
  ClockCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
  SendOutlined,
} from "@ant-design/icons";
import dayjs, { type Dayjs } from "dayjs";
import { useNavigate } from "react-router-dom";
import { useAuthStore } from "../../stores/authStore";
import { reviewService } from "../../services/review";
import { getErrorMessage } from "../../services/errors";
import { examsService } from "../../services/exams";
import type { Exam, ExamPayload } from "../../services/exams";
import { questionsService } from "../../services/questions";
import type { Question } from "../../services/questions";
import { groupsService } from "../../services/groups";
import type { StudyGroup } from "../../services/groups";
import { usersService } from "../../services/users";
import type { User } from "../../types/auth";

const { Title, Text } = Typography;
const { TextArea } = Input;

interface ExamFormValues {
  name: string;
  instructions?: string;
  opens_at: Dayjs;
  closes_at: Dayjs;
  duration_minutes: number;
  pass_percent: number;
  owner?: number;
  groups: number[];
  question_ids: number[];
}

interface SelectedQuestion {
  question: Question;
  points: number;
}

function getStatusTag(status: Exam["status"]) {
  const statuses = {
    draft: { color: "default", label: "Черновик" },
    published: { color: "success", label: "Опубликован" },
    archived: { color: "warning", label: "Архив" },
  };

  const item = statuses[status];
  return <Tag color={item.color}>{item.label}</Tag>;
}

function ExamsPage() {
  const user = useAuthStore((state) => state.user);
  const isAdmin = user?.role === "admin";

  const [form] = Form.useForm<ExamFormValues>();
  const [formValues, setFormValues] = useState<Partial<ExamFormValues>>({});

  const [exams, setExams] = useState<Exam[]>([]);
  const [questions, setQuestions] = useState<Question[]>([]);
  const [groups, setGroups] = useState<StudyGroup[]>([]);
  const [teachers, setTeachers] = useState<User[]>([]);

  const [selectedQuestions, setSelectedQuestions] = useState<
    SelectedQuestion[]
  >([]);

  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishingId, setPublishingId] = useState<string | null>(null);
  const [archivingId, setArchivingId] = useState<string | null>(null);
  const navigate = useNavigate();

  const [modalOpen, setModalOpen] = useState(false);
  const [editingExam, setEditingExam] = useState<Exam | null>(null);
  const [search, setSearch] = useState("");

  const loadData = useCallback(async () => {
    setLoading(true);

    try {
      const [examData, questionData, groupData] = await Promise.all([
        examsService.getAll(),
        questionsService.getAll({ is_active: true }),
        groupsService.getAll(),
      ]);

      setExams(examData);
      setQuestions(questionData);
      setGroups(groupData);

      if (isAdmin) {
        const teacherData = await usersService.getAll({
          role: "teacher",
          is_active: "true",
        });

        setTeachers(teacherData);
      }
    } catch {
      message.error("Не удалось загрузить данные экзаменов");
    } finally {
      setLoading(false);
    }
  }, [isAdmin]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  const filteredExams = useMemo(() => {
    const value = search.trim().toLowerCase();

    if (!value) return exams;

    return exams.filter((exam) =>
      exam.name.toLowerCase().includes(value),
    );
  }, [exams, search]);

  const statistics = useMemo(
    () => ({
      total: exams.length,
      drafts: exams.filter((exam) => exam.status === "draft").length,
      published: exams.filter((exam) => exam.status === "published").length,
      questions: exams.reduce(
        (total, exam) => total + exam.total_questions,
        0,
      ),
    }),
    [exams],
  );

  const openCreateModal = () => {
    setEditingExam(null);
    setSelectedQuestions([]);

    setFormValues({
      name: "",
      instructions: "",
      opens_at: undefined,
      closes_at: undefined,
      duration_minutes: 60,
      pass_percent: 50,
      owner: undefined,
      groups: [],
      question_ids: [],
    });

    setModalOpen(true);
  };

  const openEditModal = (exam: Exam) => {
    if (exam.status !== "draft") {
      message.warning("Можно редактировать только черновики");
      return;
    }

    setEditingExam(exam);

    setSelectedQuestions(
      exam.questions.map((item) => {
        const question = questions.find(
          (questionItem) => questionItem.id === item.question,
        );

        return {
          question: question ?? {
            id: item.question,
            title: item.question_title ?? "Вопрос",
            question_type: item.question_type ?? "text",
            points: item.points,
            teacher: exam.owner,
            teacher_username: exam.owner_username,
            explanation: "",
            options: [],
            is_active: true,
            created_at: "",
            updated_at: "",
          },
          points: item.points,
        };
      }),
    );

    setFormValues({
      name: exam.name,
      instructions: exam.instructions,
      opens_at: exam.opens_at ? dayjs(exam.opens_at) : undefined,
      closes_at: exam.closes_at ? dayjs(exam.closes_at) : undefined,
      duration_minutes: exam.duration_minutes ?? 60,
      pass_percent: exam.pass_percent ?? 50,
      owner: exam.owner,
      groups: exam.groups.map((item) => item.group),
      question_ids: exam.questions.map((item) => item.question),
    });

    setModalOpen(true);
  };

  const handleQuestionSelection = (ids: number[]) => {
    setSelectedQuestions((previous) => {
      return ids.map((id) => {
        const existing = previous.find(
          (item) => item.question.id === id,
        );

        if (existing) return existing;

        const question = questions.find((item) => item.id === id);

        return {
          question: question!,
          points: question?.points ?? 1,
        };
      }).filter((item) => Boolean(item.question));
    });
  };

  const changeQuestionPoints = (id: number, points: number | null) => {
    setSelectedQuestions((previous) =>
      previous.map((item) =>
        item.question.id === id
          ? { ...item, points: points ?? 1 }
          : item,
      ),
    );
  };

  const removeSelectedQuestion = (id: number) => {
    const updated = selectedQuestions.filter(
      (item) => item.question.id !== id,
    );

    setSelectedQuestions(updated);

    form.setFieldValue(
      "question_ids",
      updated.map((item) => item.question.id),
    );
  };

  const totalPoints = selectedQuestions.reduce(
    (total, item) => total + item.points,
    0,
  );

  const saveExam = async () => {
    try {
      const values = await form.validateFields();

      if (selectedQuestions.length === 0) {
        message.warning("Добавьте хотя бы один вопрос");
        return;
      }

      if (selectedQuestions.length > 100) {
        message.error("В экзамене может быть максимум 100 вопросов");
        return;
      }

      if (!values.opens_at || !values.closes_at) {
        message.error("Укажите даты начала и окончания");
        return;
      }

      if (!values.opens_at.isBefore(values.closes_at)) {
        message.error("Окончание должно быть позже начала");
        return;
      }

      if (isAdmin && !values.owner) {
        message.error("Выберите преподавателя");
        return;
      }

      const payload: ExamPayload = {
        name: values.name,
        instructions: values.instructions ?? "",
        opens_at: values.opens_at.toISOString(),
        closes_at: values.closes_at.toISOString(),
        duration_minutes: values.duration_minutes,
        pass_percent: values.pass_percent,
        groups: values.groups ?? [],
        questions: selectedQuestions.map((item, index) => ({
          question: item.question.id,
          position: index + 1,
          points: item.points,
        })),
      };

      if (isAdmin) {
        payload.owner = values.owner;
      }

      setSaving(true);

      if (editingExam) {
        await examsService.update(editingExam.id, payload);
        message.success("Экзамен обновлён");
      } else {
        await examsService.create(payload);
        message.success("Экзамен создан");
      }

      setModalOpen(false);
      setEditingExam(null);
      await loadData();
    } catch (error: unknown) {
      const response = error as {
        response?: {
          data?: Record<string, unknown>;
        };
      };

      if (response.response?.data) {
        const details = Object.entries(response.response.data)
          .map(([key, value]) => {
            const text = Array.isArray(value)
              ? value.join(", ")
              : typeof value === "string"
                ? value
                : JSON.stringify(value);

            return `${key}: ${text}`;
          })
          .join("; ");

        message.error(details || "Проверьте введённые данные");
      } else if (!(error instanceof Error)) {
        message.error("Не удалось сохранить экзамен");
      }
    } finally {
      setSaving(false);
    }
  };

  const archiveExam = async (id: string) => {
    setArchivingId(id);

    try {
      await reviewService.archiveExam(id);
      message.success("Экзамен перенесён в архив");
      await loadData();
    } catch (error) {
      message.error(getErrorMessage(error, "Не удалось архивировать экзамен"));
    } finally {
      setArchivingId(null);
    }
  };

  const publishExam = async (id: string) => {
    setPublishingId(id);

    try {
      const result = await examsService.publish(id);

      message.success(
        result.message || "Экзамен успешно опубликован",
      );

      await loadData();
    } catch (error: unknown) {
      const response = error as {
        response?: {
          data?: Record<string, unknown>;
        };
      };

      const details = response.response?.data;

      if (details) {
        const text = Object.entries(details)
          .map(([key, value]) => {
            const content = Array.isArray(value)
              ? value.join(", ")
              : typeof value === "string"
                ? value
                : JSON.stringify(value);

            return `${key}: ${content}`;
          })
          .join("; ");

        message.error(text || "Не удалось опубликовать экзамен");
      } else {
        message.error("Ошибка публикации экзамена");
      }
    } finally {
      setPublishingId(null);
    }
  };

  const questionColumns: TableColumnsType<SelectedQuestion> = [
    {
      title: "Вопрос",
      dataIndex: ["question", "title"],
      key: "title",
      render: (value: string) => (
        <Text ellipsis={{ tooltip: value }}>{value}</Text>
      ),
    },
    {
      title: "Тип",
      dataIndex: ["question", "question_type"],
      key: "type",
      width: 160,
      render: (value: string) => {
        const labels: Record<string, string> = {
          single_choice: "Один ответ",
          multiple_choice: "Несколько ответов",
          text: "Текстовый",
        };

        return labels[value] ?? value;
      },
    },
    {
      title: "Баллы",
      key: "points",
      width: 120,
      render: (_, item) => (
        <InputNumber
          min={1}
          max={100}
          value={item.points}
          style={{ width: 85 }}
          onChange={(value) =>
            changeQuestionPoints(item.question.id, value)
          }
        />
      ),
    },
    {
      title: "",
      key: "remove",
      width: 70,
      render: (_, item) => (
        <Button
          type="text"
          danger
          onClick={() => removeSelectedQuestion(item.question.id)}
        >
          Убрать
        </Button>
      ),
    },
  ];

  const columns: TableColumnsType<Exam> = [
    {
      title: "Название экзамена",
      dataIndex: "name",
      key: "name",
      render: (name: string, exam) => (
        <Space direction="vertical" size={2}>
          <Text strong>{name || "Без названия"}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            {exam.owner_username}
          </Text>
        </Space>
      ),
    },
    {
      title: "Вопросы",
      dataIndex: "total_questions",
      key: "questions",
      width: 100,
      render: (value: number) => value,
    },
    {
      title: "Баллы",
      dataIndex: "total_points",
      key: "points",
      width: 90,
    },
    {
      title: "Длительность",
      dataIndex: "duration_minutes",
      key: "duration",
      width: 130,
      render: (value: number | null) => value ? `${value} мин.` : "—",
    },
    {
      title: "Статус",
      dataIndex: "status",
      key: "status",
      width: 130,
      render: (status: Exam["status"]) => getStatusTag(status),
    },
    {
      title: "Дата создания",
      dataIndex: "created_at",
      key: "created_at",
      width: 150,
      render: (value: string) =>
        value ? dayjs(value).format("DD.MM.YYYY") : "—",
    },
    {
      title: "Действия",
      key: "actions",
      width: 210,
      render: (_, exam) => (
        <Space wrap>
          {exam.status === "draft" && (
            <>
              <Button
                size="small"
                onClick={() => openEditModal(exam)}
              >
                Изменить
              </Button>

              <Popconfirm
                title="Опубликовать экзамен?"
                description="После публикации редактировать его будет нельзя."
                okText="Опубликовать"
                cancelText="Отмена"
                onConfirm={() => publishExam(exam.id)}
              >
                <Button
                  size="small"
                  type="primary"
                  icon={<SendOutlined />}
                  loading={publishingId === exam.id}
                >
                  Публикация
                </Button>
              </Popconfirm>
            </>
          )}

          {exam.status !== "draft" && (
            <Button
              size="small"
              type="primary"
              onClick={() => navigate(`/exams/${exam.id}/monitor`)}
            >
              Монитор
            </Button>
          )}

          {exam.status === "published" && (
            <Popconfirm
              title="Архивировать экзамен?"
              description="Доступно после закрытия окна и публикации всех результатов."
              okText="Архивировать"
              cancelText="Отмена"
              onConfirm={() => archiveExam(exam.id)}
            >
              <Button size="small" loading={archivingId === exam.id}>
                В архив
              </Button>
            </Popconfirm>
          )}

          {exam.status === "archived" && (
            <Tag color="warning">Архив</Tag>
          )}
        </Space>
      ),
    },
  ];

  return (
    <Space direction="vertical" size={24} style={{ width: "100%" }}>
      <Row align="middle" justify="space-between">
        <Col>
          <Title level={2} style={{ margin: 0 }}>
            Экзамены
          </Title>
          <Text type="secondary">
            Создание, управление и публикация экзаменов
          </Text>
        </Col>

        <Col>
          <Space>
            <Button
              icon={<ReloadOutlined />}
              onClick={loadData}
              loading={loading}
            >
              Обновить
            </Button>

            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={openCreateModal}
            >
              Создать экзамен
            </Button>
          </Space>
        </Col>
      </Row>

      <Row gutter={[16, 16]}>
        <Col xs={24} sm={12} xl={6}>
          <Card>
            <Statistic
              title="Всего экзаменов"
              value={statistics.total}
              prefix={<BookOutlined />}
            />
          </Card>
        </Col>

        <Col xs={24} sm={12} xl={6}>
          <Card>
            <Statistic
              title="Черновики"
              value={statistics.drafts}
              valueStyle={{ color: "#64748B" }}
            />
          </Card>
        </Col>

        <Col xs={24} sm={12} xl={6}>
          <Card>
            <Statistic
              title="Опубликовано"
              value={statistics.published}
              valueStyle={{ color: "#16A34A" }}
            />
          </Card>
        </Col>

        <Col xs={24} sm={12} xl={6}>
          <Card>
            <Statistic
              title="Вопросов в экзаменах"
              value={statistics.questions}
              prefix={<ClockCircleOutlined />}
            />
          </Card>
        </Col>
      </Row>

      <Card>
        <Space direction="vertical" size={16} style={{ width: "100%" }}>
          <Input.Search
            placeholder="Поиск по названию экзамена"
            allowClear
            onChange={(event) => setSearch(event.target.value)}
            style={{ maxWidth: 400 }}
          />

          <Table
            rowKey="id"
            columns={columns}
            dataSource={filteredExams}
            loading={loading}
            scroll={{ x: 1100 }}
            locale={{
              emptyText: <Empty description="Экзамены не найдены" />,
            }}
          />
        </Space>
      </Card>

      <Modal
        title={editingExam ? "Редактирование экзамена" : "Создание экзамена"}
        open={modalOpen}
        onCancel={() => {
          setModalOpen(false);
          setEditingExam(null);
        }}
        onOk={saveExam}
        confirmLoading={saving}
        okText="Сохранить черновик"
        cancelText="Отмена"
        width={950}
        destroyOnHidden
      >
        <Form
          form={form}
          layout="vertical"
          preserve={false}
          initialValues={formValues}
        >
          <Title level={5}>Основная информация</Title>

          <Form.Item
            name="name"
            label="Название экзамена"
            rules={[
              { required: true, message: "Введите название экзамена" },
              { max: 200, message: "Максимум 200 символов" },
            ]}
          >
            <Input placeholder="Например: Итоговый экзамен по математике" />
          </Form.Item>

          {isAdmin && (
            <Form.Item
              name="owner"
              label="Преподаватель"
              rules={[
                { required: true, message: "Выберите преподавателя" },
              ]}
            >
              <Select
                showSearch
                optionFilterProp="label"
                placeholder="Выберите преподавателя"
                options={teachers.map((teacher) => ({
                  value: teacher.id,
                  label: `${teacher.first_name} ${teacher.last_name} (${teacher.username})`,
                }))}
              />
            </Form.Item>
          )}

          <Form.Item name="instructions" label="Инструкция">
            <TextArea
              rows={3}
              maxLength={5000}
              showCount
              placeholder="Инструкция для студентов"
            />
          </Form.Item>

          <Row gutter={16}>
            <Col xs={24} md={12}>
              <Form.Item
                name="opens_at"
                label="Начало экзамена"
                rules={[{ required: true, message: "Укажите начало" }]}
              >
                <DatePicker
                  showTime
                  format="DD.MM.YYYY HH:mm"
                  style={{ width: "100%" }}
                  placeholder="Выберите дату и время"
                />
              </Form.Item>
            </Col>

            <Col xs={24} md={12}>
              <Form.Item
                name="closes_at"
                label="Окончание экзамена"
                rules={[{ required: true, message: "Укажите окончание" }]}
              >
                <DatePicker
                  showTime
                  format="DD.MM.YYYY HH:mm"
                  style={{ width: "100%" }}
                  placeholder="Выберите дату и время"
                />
              </Form.Item>
            </Col>
          </Row>

          <Row gutter={16}>
            <Col xs={24} md={12}>
              <Form.Item
                name="duration_minutes"
                label="Длительность (минуты)"
                rules={[{ required: true, message: "Укажите длительность" }]}
              >
                <InputNumber
                  min={1}
                  max={180}
                  style={{ width: "100%" }}
                />
              </Form.Item>
            </Col>

            <Col xs={24} md={12}>
              <Form.Item
                name="pass_percent"
                label="Проходной процент"
                rules={[{ required: true, message: "Укажите процент" }]}
              >
                <InputNumber
                  min={0}
                  max={100}
                  style={{ width: "100%" }}
                  addonAfter="%"
                />
              </Form.Item>
            </Col>
          </Row>

          <Alert
            type="info"
            showIcon
            message="Экзамен пока будет сохранён как черновик. Публикация выполняется отдельно."
            style={{ marginBottom: 24 }}
          />

          <Title level={5}>Учебные группы</Title>

          <Form.Item
            name="groups"
            label="Группы, которым будет назначен экзамен"
            rules={[
              { required: true, type: "array", min: 1, message: "Выберите хотя бы одну группу" },
            ]}
          >
            <Select
              mode="multiple"
              showSearch
              optionFilterProp="label"
              placeholder="Выберите учебные группы"
              options={groups
                .filter((group) => group.is_active)
                .map((group) => ({
                  value: group.id,
                  label: group.name,
                }))}
            />
          </Form.Item>

          <Title level={5}>Вопросы экзамена</Title>

          <Form.Item
            name="question_ids"
            label="Выберите вопросы из банка"
            rules={[
              { required: true, type: "array", min: 1, message: "Выберите хотя бы один вопрос" },
            ]}
          >
            <Select
              mode="multiple"
              showSearch
              optionFilterProp="label"
              placeholder="Начните вводить текст вопроса"
              onChange={handleQuestionSelection}
              options={questions.map((question) => ({
                value: question.id,
                label: question.title,
              }))}
              maxTagCount="responsive"
            />
          </Form.Item>

          {selectedQuestions.length > 0 && (
            <>
              <Table
                rowKey={(item) => String(item.question.id)}
                columns={questionColumns}
                dataSource={selectedQuestions}
                pagination={false}
                size="small"
                scroll={{ x: 600 }}
              />

              <Row justify="end" style={{ marginTop: 16 }}>
                <Statistic
                  title="Общее количество баллов"
                  value={totalPoints}
                />
              </Row>
            </>
          )}
        </Form>
      </Modal>
    </Space>
  );
}

export default ExamsPage;


import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography,
  message,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  PlusOutlined,
  SearchOutlined,
  EditOutlined,
  DeleteOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import {
  questionsService,
  type Question,
  type QuestionOption,
  type QuestionPayload,
  type QuestionType,
} from "../../services/questions";
import { useAuthStore } from "../../stores/authStore";

const { Title, Text } = Typography;
const { TextArea } = Input;

interface QuestionFormValues {
  title: string;
  question_type: QuestionType;
  points: number;
  explanation?: string;
  options?: QuestionOption[];
}

function QuestionsPage() {
  const user = useAuthStore((state) => state.user);
  const isTeacher = user?.role === "teacher";

  const [form] = Form.useForm<QuestionFormValues>();
  const [formValues, setFormValues] = useState<Partial<QuestionFormValues>>({});
  const questionType = Form.useWatch("question_type", form);

  const [questions, setQuestions] = useState<Question[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [modalOpen, setModalOpen] = useState(false);
  const [editingQuestion, setEditingQuestion] = useState<Question | null>(null);
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<QuestionType | undefined>();
  const [statusFilter, setStatusFilter] = useState<
    "active" | "archived" | "all"
  >("active");

  const loadQuestions = useCallback(async () => {
    setLoading(true);

    try {
      const data = await questionsService.getAll({
        search: search.trim() || undefined,
        question_type: typeFilter,
        is_active:
          statusFilter === "all"
            ? undefined
            : statusFilter === "active",
        ordering: "-created_at",
      });

      setQuestions(data);
    } catch {
      message.error("Не удалось загрузить вопросы");
    } finally {
      setLoading(false);
    }
  }, [search, typeFilter, statusFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadQuestions(), 0);
    return () => window.clearTimeout(timer);
  }, [loadQuestions]);

  const openCreateModal = () => {
    setEditingQuestion(null);
    form.resetFields();
    setFormValues({
      question_type: "single_choice",
      points: 1,
      explanation: "",
      options: [
        { text: "", is_correct: true, order: 0 },
        { text: "", is_correct: false, order: 1 },
      ],
    });
    setModalOpen(true);
  };

  const openEditModal = (question: Question) => {
    setEditingQuestion(question);
    setFormValues({
      title: question.title,
      question_type: question.question_type,
      points: question.points,
      explanation: question.explanation,
      options: question.options.map((option) => ({
        ...option,
      })),
    });
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setEditingQuestion(null);
    form.resetFields();
  };

  const handleSubmit = async (values: QuestionFormValues) => {
    const options =
      values.question_type === "text"
        ? []
        : (values.options ?? []).map((option, index) => ({
            text: option.text.trim(),
            is_correct: option.is_correct,
            order: index,
          }));

    if (values.question_type !== "text") {
      if (options.length < 2 || options.some((option) => !option.text)) {
        message.error("Добавьте минимум два заполненных варианта ответа");
        return;
      }

      const correctCount = options.filter(
        (option) => option.is_correct,
      ).length;

      if (correctCount === 0) {
        message.error("Отметьте правильный ответ");
        return;
      }

      if (
        values.question_type === "single_choice" &&
        correctCount !== 1
      ) {
        message.error("Для одного правильного ответа выберите только один вариант");
        return;
      }
    }

    const payload: QuestionPayload = {
      title: values.title.trim(),
      question_type: values.question_type,
      points: values.points,
      explanation: values.explanation?.trim() ?? "",
      options,
    };

    setSaving(true);

    try {
      if (editingQuestion) {
        await questionsService.update(editingQuestion.id, payload);
        message.success("Вопрос обновлён");
      } else {
        await questionsService.create(payload);
        message.success("Вопрос создан");
      }

      closeModal();
      await loadQuestions();
    } catch {
      message.error("Не удалось сохранить вопрос. Проверьте введённые данные.");
    } finally {
      setSaving(false);
    }
  };

  const handleArchive = async (id: number) => {
    try {
      await questionsService.archive(id);
      message.success("Вопрос перемещён в архив");
      await loadQuestions();
    } catch {
      message.error("Не удалось архивировать вопрос");
    }
  };

  const handleRestore = async (id: number) => {
    try {
      await questionsService.restore(id);
      message.success("Вопрос восстановлен");
      await loadQuestions();
    } catch {
      message.error("Не удалось восстановить вопрос");
    }
  };

  const columns: ColumnsType<Question> = [
    {
      title: "Вопрос",
      dataIndex: "title",
      key: "title",
      render: (title: string, record) => (
        <Space direction="vertical" size={2}>
          <Text strong>{title}</Text>
          <Text type="secondary" style={{ fontSize: 12 }}>
            ID: {record.id}
          </Text>
        </Space>
      ),
    },
    {
      title: "Тип",
      dataIndex: "question_type",
      key: "question_type",
      width: 190,
      render: (type: QuestionType) => {
        const labels: Record<QuestionType, string> = {
          single_choice: "Один ответ",
          multiple_choice: "Несколько ответов",
          text: "Текстовый",
        };

        return <Tag color="blue">{labels[type]}</Tag>;
      },
    },
    {
      title: "Баллы",
      dataIndex: "points",
      key: "points",
      width: 90,
    },
    {
      title: "Варианты",
      key: "options",
      width: 110,
      render: (_, record) =>
        record.question_type === "text"
          ? "—"
          : record.options.length,
    },
    {
      title: "Статус",
      dataIndex: "is_active",
      key: "is_active",
      width: 110,
      render: (active: boolean) =>
        active ? (
          <Tag color="success">Активен</Tag>
        ) : (
          <Tag color="default">В архиве</Tag>
        ),
    },
    {
      title: "Дата создания",
      dataIndex: "created_at",
      key: "created_at",
      width: 150,
      render: (date: string) =>
        new Date(date).toLocaleDateString("ru-RU"),
    },
    {
      title: "Действия",
      key: "actions",
      width: 150,
      hidden: !isTeacher,
      render: (_, record) => (
        <Space>
          {record.is_active ? (
            <>
              <Button
                type="text"
                icon={<EditOutlined />}
                onClick={() => openEditModal(record)}
              />
              <Popconfirm
                title="Архивировать вопрос?"
                description="Вопрос перестанет использоваться в новых экзаменах."
                onConfirm={() => handleArchive(record.id)}
                okText="Архивировать"
                cancelText="Отмена"
              >
                <Button
                  type="text"
                  danger
                  icon={<DeleteOutlined />}
                />
              </Popconfirm>
            </>
          ) : (
            <Popconfirm
              title="Восстановить вопрос?"
              onConfirm={() => handleRestore(record.id)}
              okText="Восстановить"
              cancelText="Отмена"
            >
              <Button
                type="text"
                icon={<ReloadOutlined />}
              />
            </Popconfirm>
          )}
        </Space>
      ),
    },
  ];

  return (
    <div>
      <Row
        justify="space-between"
        align="middle"
        style={{ marginBottom: 24 }}
      >
        <Col>
          <Title level={2} style={{ margin: 0 }}>
            Банк вопросов
          </Title>
          <Text type="secondary">
            Создание и управление вопросами для экзаменов
          </Text>
        </Col>

        {isTeacher && (
          <Col>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={openCreateModal}
            >
              Создать вопрос
            </Button>
          </Col>
        )}
      </Row>

      <Card style={{ marginBottom: 16 }}>
        <Row gutter={[12, 12]}>
          <Col xs={24} md={10}>
            <Input
              placeholder="Поиск вопросов..."
              prefix={<SearchOutlined />}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onPressEnter={loadQuestions}
              allowClear
            />
          </Col>

          <Col xs={24} md={6}>
            <Select
              style={{ width: "100%" }}
              placeholder="Тип вопроса"
              allowClear
              value={typeFilter}
              onChange={setTypeFilter}
              options={[
                { label: "Один ответ", value: "single_choice" },
                { label: "Несколько ответов", value: "multiple_choice" },
                { label: "Текстовый", value: "text" },
              ]}
            />
          </Col>

          <Col xs={24} md={5}>
            <Select
              style={{ width: "100%" }}
              value={statusFilter}
              onChange={setStatusFilter}
              options={[
                { label: "Активные", value: "active" },
                { label: "Архивные", value: "archived" },
                { label: "Все вопросы", value: "all" },
              ]}
            />
          </Col>

          <Col xs={24} md={3}>
            <Button
              block
              icon={<SearchOutlined />}
              onClick={loadQuestions}
            >
              Найти
            </Button>
          </Col>
        </Row>
      </Card>

      <Card>
        {loading ? (
          <div style={{ textAlign: "center", padding: 40 }}>
            <Spin size="large" />
          </div>
        ) : (
          <Table<Question>
            rowKey="id"
            columns={columns}
            dataSource={questions}
            scroll={{ x: 1000 }}
            locale={{
              emptyText: (
                <Empty description="Вопросы не найдены" />
              ),
            }}
            pagination={{
              pageSize: 10,
              showSizeChanger: true,
              pageSizeOptions: [10, 20, 50],
              showTotal: (total) => `Всего вопросов: ${total}`,
            }}
          />
        )}
      </Card>

      <Modal
        title={
          editingQuestion ? "Редактировать вопрос" : "Создать вопрос"
        }
        open={modalOpen}
        onCancel={closeModal}
        onOk={() => form.submit()}
        confirmLoading={saving}
        okText="Сохранить"
        cancelText="Отмена"
        width={720}
        destroyOnHidden
      >
        <Form
          form={form}
          initialValues={formValues}
          layout="vertical"
          onFinish={handleSubmit}
          preserve={false}
        >
          <Form.Item
            label="Текст вопроса"
            name="title"
            rules={[
              { required: true, message: "Введите текст вопроса" },
              { min: 3, message: "Минимум 3 символа" },
            ]}
          >
            <TextArea
              rows={3}
              placeholder="Введите вопрос..."
              maxLength={2000}
              showCount
            />
          </Form.Item>

          <Row gutter={16}>
            <Col span={16}>
              <Form.Item
                label="Тип вопроса"
                name="question_type"
                rules={[{ required: true }]}
              >
                <Select
                  options={[
                    { label: "Один правильный ответ", value: "single_choice" },
                    { label: "Несколько правильных ответов", value: "multiple_choice" },
                    { label: "Текстовый ответ", value: "text" },
                  ]}
                  onChange={(value: QuestionType) => {
                    if (value === "text") {
                      form.setFieldValue("options", []);
                    } else {
                      const current = form.getFieldValue("options") ?? [];
                      if (current.length < 2) {
                        form.setFieldValue("options", [
                          { text: "", is_correct: true, order: 0 },
                          { text: "", is_correct: false, order: 1 },
                        ]);
                      }
                    }
                  }}
                />
              </Form.Item>
            </Col>

            <Col span={8}>
              <Form.Item
                label="Баллы"
                name="points"
                rules={[{ required: true, message: "Укажите баллы" }]}
              >
                <InputNumber
                  min={0.1}
                  max={1000}
                  step={0.5}
                  style={{ width: "100%" }}
                />
              </Form.Item>
            </Col>
          </Row>

          {questionType !== "text" && (
            <Form.List name="options">
              {(fields, { add, remove }) => (
                <div>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      marginBottom: 12,
                    }}
                  >
                    <Text strong>Варианты ответа</Text>
                    <Button
                      type="dashed"
                      size="small"
                      icon={<PlusOutlined />}
                      onClick={() =>
                        add({
                          text: "",
                          is_correct: false,
                          order: fields.length,
                        })
                      }
                    >
                      Добавить вариант
                    </Button>
                  </div>

                  {fields.map((field, index) => (
                    <Row
                      key={field.key}
                      gutter={8}
                      align="middle"
                      style={{ marginBottom: 8 }}
                    >
                      <Col flex="auto">
                        <Form.Item
                          name={[field.name, "text"]}
                          rules={[
                            { required: true, message: "Введите вариант" },
                          ]}
                          style={{ marginBottom: 0 }}
                        >
                          <Input
                            placeholder={`Вариант ${index + 1}`}
                          />
                        </Form.Item>
                      </Col>

                      <Col>
                        <Form.Item
                          name={[field.name, "is_correct"]}
                          valuePropName="checked"
                          style={{ marginBottom: 0 }}
                        >
                          <Select
                            style={{ width: 125 }}
                            options={[
                              { label: "Правильный", value: true },
                              { label: "Неправильный", value: false },
                            ]}
                          />
                        </Form.Item>
                      </Col>

                      <Col>
                        <Button
                          danger
                          type="text"
                          icon={<DeleteOutlined />}
                          disabled={fields.length <= 2}
                          onClick={() => remove(field.name)}
                        />
                      </Col>
                    </Row>
                  ))}
                </div>
              )}
            </Form.List>
          )}

          <Form.Item
            label="Объяснение ответа"
            name="explanation"
            style={{ marginTop: 20 }}
          >
            <TextArea
              rows={3}
              placeholder="Объяснение правильного ответа (необязательно)"
              maxLength={2000}
              showCount
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}

export default QuestionsPage;


import {
  AppstoreOutlined,
  BookOutlined,
  FileTextOutlined,
  TeamOutlined,
  UserOutlined,
  BarChartOutlined,
  SettingOutlined,
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  BellOutlined,
  LogoutOutlined,
} from "@ant-design/icons";

import {
  Avatar,
  Badge,
  Button,
  Dropdown,
  Layout,
  Menu,
  Space,
  Typography,
} from "antd";

import type { MenuProps } from "antd";

import { useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

import { useAuthStore } from "../stores/authStore";
import type { UserRole } from "../types/auth";

const { Header, Sider, Content } = Layout;
const { Text } = Typography;

interface MenuItem {
  key: string;
  icon: React.ReactNode;
  label: string;
  roles: UserRole[];
}

const menuItems: MenuItem[] = [
  {
  key: "/my-exams",
  icon: <BookOutlined />,
  label: "Мои экзамены",
  roles: ["student"],
},
  {
    key: "/dashboard",
    icon: <AppstoreOutlined />,
    label: "Панель управления",
    roles: ["admin", "teacher", "student"],
  },
  {
  key: "/exams",
  icon: <BookOutlined />,
  label: "Экзамены",
  roles: ["admin", "teacher"],
  },
  {
    key: "/questions",
    icon: <FileTextOutlined />,
    label: "Банк вопросов",
    roles: ["admin", "teacher"],
  },
  {
    key: "/groups",
    icon: <TeamOutlined />,
    label: "Группы",
    roles: ["admin", "teacher"],
  },
  {
    key: "/users",
    icon: <UserOutlined />,
    label: "Пользователи",
    roles: ["admin", "teacher", "student"],
  },
  {
    key: "/results",
    icon: <BarChartOutlined />,
    label: "Результаты",
    roles: ["admin", "teacher", "student"],
  },
  {
    key: "/settings",
    icon: <SettingOutlined />,
    label: "Настройки",
    roles: ["admin", "teacher", "student"],
  },
];

function MainLayout() {
  const [collapsed, setCollapsed] = useState(false);

  const location = useLocation();
  const navigate = useNavigate();

  const logout = useAuthStore((state) => state.logout);
  const user = useAuthStore((state) => state.user);

  const visibleMenuItems = menuItems
    .filter((item) => user && item.roles.includes(user.role))
    .map(({ key, icon, label }) => ({
      key,
      icon,
      label,
    }));

  const selectedKey =
    visibleMenuItems.find((item) =>
      location.pathname.startsWith(item.key),
    )?.key ?? "/dashboard";

  const profileItems: MenuProps["items"] = [
    {
      key: "profile",
      label: "Мой профиль",
      icon: <UserOutlined />,
    },
    {
      key: "logout",
      label: "Выйти",
      icon: <LogoutOutlined />,
      danger: true,
    },
  ];

  const handleProfileMenu: MenuProps["onClick"] = ({ key }) => {
    if (key === "logout") {
      logout();
      navigate("/login", { replace: true });
    }
  };

  const roleLabel =
    user?.role === "admin"
      ? "Администратор"
      : user?.role === "teacher"
        ? "Преподаватель"
        : user?.role === "student"
          ? "Студент"
          : "Пользователь";
  console.log("CURRENT USER:", user);
  console.log("CURRENT ROLE:", user?.role);
  console.log("VISIBLE MENU:", visibleMenuItems);
  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        trigger={null}
        collapsible
        collapsed={collapsed}
        width={250}
        theme="light"
        style={{
          borderRight: "1px solid #E2E8F0",
          position: "sticky",
          top: 0,
          height: "100vh",
          overflow: "auto",
        }}
      >
        <div
          style={{
            height: 64,
            display: "flex",
            alignItems: "center",
            justifyContent: collapsed ? "center" : "flex-start",
            padding: collapsed ? 0 : "0 22px",
            gap: 12,
            borderBottom: "1px solid #E2E8F0",
          }}
        >
          <BookOutlined
            style={{ fontSize: 25, color: "#2563EB" }}
          />

          {!collapsed && (
            <Text strong style={{ fontSize: 18 }}>
              Online Exam
            </Text>
          )}
        </div>

        <Menu
          mode="inline"
          selectedKeys={[selectedKey]}
          items={visibleMenuItems}
          onClick={({ key }) => navigate(key)}
          forceSubMenuRender
          style={{
            border: "none",
            padding: "14px 10px",
          }}
        />
      </Sider>

      <Layout>
        <Header
          style={{
            height: 64,
            padding: "0 24px",
            background: "#FFFFFF",
            borderBottom: "1px solid #E2E8F0",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <Button
            type="text"
            icon={
              collapsed ? (
                <MenuUnfoldOutlined />
              ) : (
                <MenuFoldOutlined />
              )
            }
            onClick={() => setCollapsed(!collapsed)}
            style={{ fontSize: 18 }}
          />

          <Space size={20}>
            <Badge dot>
              <Button
                type="text"
                icon={<BellOutlined />}
                style={{ fontSize: 18 }}
              />
            </Badge>

            <Dropdown
              menu={{
                items: profileItems,
                onClick: handleProfileMenu,
              }}
              placement="bottomRight"
            >
              <Space style={{ cursor: "pointer" }}>
                <Avatar icon={<UserOutlined />} />

                <div style={{ lineHeight: 1.3 }}>
                  <Text strong style={{ display: "block" }}>
                    {user?.first_name || user?.username || "Пользователь"}
                  </Text>

                  <Text type="secondary" style={{ fontSize: 12 }}>
                    {roleLabel}
                  </Text>
                </div>
              </Space>
            </Dropdown>
          </Space>
        </Header>

        <Content
          style={{
            padding: 24,
            minHeight: "calc(100vh - 64px)",
          }}
        >
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}

export default MainLayout;

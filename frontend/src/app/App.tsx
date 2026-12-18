import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { Spin } from "antd";

import MainLayout from "../layouts/MainLayout";
import LoginPage from "../pages/auth/LoginPage";
import ProtectedRoute from "../components/auth/ProtectedRoute";
import RoleRoute from "../components/auth/RoleRoute";

const DashboardPage = lazy(() => import("../pages/dashboard/DashboardPage"));
const ExamsPage = lazy(() => import("../pages/exams/ExamsPage"));
const UsersPage = lazy(() => import("../pages/users/UsersPage"));
const GroupsPage = lazy(() => import("../pages/groups/GroupsPage"));
const QuestionsPage = lazy(() => import("../pages/questions/QuestionsPage"));
const StudentExamsPage = lazy(() => import("../pages/student/StudentExamsPage"));
const AttemptPage = lazy(() => import("../pages/attempt/AttemptPage"));
const AttemptResultPage = lazy(() => import("../pages/attempt/AttemptResultPage"));
const MonitorPage = lazy(() => import("../pages/monitor/MonitorPage"));
const ReviewPage = lazy(() => import("../pages/review/ReviewPage"));
const ResultsPage = lazy(() => import("../pages/results/ResultsPage"));

const pageFallback = (
  <div style={{ padding: 60, textAlign: "center" }}>
    <Spin size="large" />
  </div>
);

function App() {
  return (
    <Suspense fallback={pageFallback}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route element={<ProtectedRoute />}>
          <Route element={<MainLayout />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/results" element={<ResultsPage />} />

            <Route element={<RoleRoute allowedRoles={["student"]} />}>
              <Route path="/my-exams" element={<StudentExamsPage />} />
              <Route path="/attempts/:attemptId" element={<AttemptPage />} />
              <Route path="/attempts/:attemptId/result" element={<AttemptResultPage />} />
            </Route>

            <Route element={<RoleRoute allowedRoles={["admin", "teacher"]} />}>
              <Route path="/exams" element={<ExamsPage />} />
              <Route path="/questions" element={<QuestionsPage />} />
              <Route path="/groups" element={<GroupsPage />} />
              <Route path="/exams/:examId/monitor" element={<MonitorPage />} />
              <Route path="/attempts/:attemptId/review" element={<ReviewPage />} />
            </Route>

            <Route element={<RoleRoute allowedRoles={["admin"]} />}>
              <Route path="/users" element={<UsersPage />} />
            </Route>
          </Route>
        </Route>

        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>
    </Suspense>
  );
}

export default App;


import { Navigate, Route, Routes } from "react-router-dom";
import ExamsPage from "../pages/exams/ExamsPage";
import MainLayout from "../layouts/MainLayout";
import DashboardPage from "../pages/dashboard/DashboardPage";
import SectionPage from "../pages/SectionPage";
import LoginPage from "../pages/auth/LoginPage";
import UsersPage from "../pages/users/UsersPage";
import ProtectedRoute from "../components/auth/ProtectedRoute";
import RoleRoute from "../components/auth/RoleRoute";
import GroupsPage from "../pages/groups/GroupsPage";
import QuestionsPage from "../pages/questions/QuestionsPage";
import StudentExamsPage from "../pages/student/StudentExamsPage";
function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<MainLayout />}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route element={<RoleRoute allowedRoles={["student"]} />}>
            <Route path="/my-exams" element={<StudentExamsPage />} />
          </Route>

          <Route element={<RoleRoute allowedRoles={["admin", "teacher"]} />}>
            <Route path="/exams" element={<ExamsPage />} />
            <Route path="/questions" element={<QuestionsPage />} />
            <Route path="/groups" element={<GroupsPage />} />
          </Route>

<Route path="/users" element={<UsersPage />} />

          <Route
            element={
              <RoleRoute allowedRoles={["admin", "teacher", "student"]} />
            }
          >
            <Route path="/results" element={<SectionPage />} />
            <Route path="/settings" element={<SectionPage />} />
          </Route>
        </Route>
      </Route>

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default App;

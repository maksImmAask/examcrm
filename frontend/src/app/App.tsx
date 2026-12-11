
import { Navigate, Route, Routes } from "react-router-dom";

import MainLayout from "../layouts/MainLayout";
import DashboardPage from "../pages/dashboard/DashboardPage";
import SectionPage from "../pages/SectionPage";
import LoginPage from "../pages/auth/LoginPage";

import ProtectedRoute from "../components/auth/ProtectedRoute";
import RoleRoute from "../components/auth/RoleRoute";

function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route element={<ProtectedRoute />}>
        <Route element={<MainLayout />}>
          <Route path="/dashboard" element={<DashboardPage />} />

          <Route element={<RoleRoute allowedRoles={["admin", "teacher", "student"]} />}>
            <Route path="/exams" element={<SectionPage />} />
            <Route path="/results" element={<SectionPage />} />
            <Route path="/settings" element={<SectionPage />} />
          </Route>

          <Route element={<RoleRoute allowedRoles={["admin", "teacher"]} />}>
            <Route path="/questions" element={<SectionPage />} />
            <Route path="/groups" element={<SectionPage />} />
          </Route>

          <Route element={<RoleRoute allowedRoles={["admin"]} />}>
            <Route path="/users" element={<SectionPage />} />
          </Route>
        </Route>
      </Route>

      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

export default App;

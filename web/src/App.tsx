import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell, MorePage } from "./components/AppShell";
import { Spinner } from "./components/ui";
import { useAuth } from "./lib/auth";
import AlertsPage from "./pages/Alerts";
import LivePage from "./pages/Live";
import LoginPage from "./pages/Login";
import MemberNewPage from "./pages/MemberNew";
import MemberProfilePage from "./pages/MemberProfile";
import MembersPage from "./pages/Members";
import PaymentsPage from "./pages/Payments";
import ProgramsPage from "./pages/Programs";
import RemindersPage from "./pages/Reminders";
import SettingsPage from "./pages/Settings";
import PayPage from "./pages/public/Pay";
import PlanPage from "./pages/public/Plan";
import ReportPage from "./pages/public/Report";

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { loading, staff } = useAuth();
  const loc = useLocation();
  if (loading) return <Spinner label="Opening GymGate" />;
  if (!staff) return <Navigate to="/login" replace state={{ from: loc.pathname }} />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      {/* Member pages opened from WhatsApp links: no login */}
      <Route path="/pay/:token" element={<PayPage />} />
      <Route path="/plan/:token" element={<PlanPage />} />
      <Route path="/report/:token" element={<ReportPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route
        element={
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        }
      >
        <Route index element={<LivePage />} />
        <Route path="members" element={<MembersPage />} />
        <Route path="members/new" element={<MemberNewPage />} />
        <Route path="members/:id" element={<MemberProfilePage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="payments" element={<PaymentsPage />} />
        <Route path="programs" element={<ProgramsPage />} />
        <Route path="reminders" element={<RemindersPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="more" element={<MorePage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

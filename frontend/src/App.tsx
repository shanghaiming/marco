import { useEffect } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth, bootstrapAuth } from "./lib/auth";
import { getToken } from "./lib/api";
import Layout from "./components/Layout";
import LoginPage from "./pages/LoginPage";
import DashboardPage from "./pages/DashboardPage";
import DashboardDetailPage from "./pages/DashboardDetailPage";
import DashboardsPage from "./pages/DashboardsPage";
import MarketsDashboardPage from "./pages/MarketsDashboardPage";
import ThinkTankPage from "./pages/ThinkTankPage";
import IndicatorsPage from "./pages/IndicatorsPage";
import IndicatorDetailPage from "./pages/IndicatorDetailPage";
import AlertsPage from "./pages/AlertsPage";
import CorrelationPage from "./pages/CorrelationPage";
import ReportsPage from "./pages/ReportsPage";
import SourcesPage from "./pages/SourcesPage";

function Protected({ children }: { children: React.ReactNode }) {
  const token = getToken();
  if (!token) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

export default function App() {
  const username = useAuth((s) => s.username);
  useEffect(() => {
    if (getToken() && !username) {
      bootstrapAuth();
    }
  }, [username]);

  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/"
        element={
          <Protected>
            <Layout />
          </Protected>
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="thinktank" element={<ThinkTankPage />} />
        <Route path="markets" element={<MarketsDashboardPage />} />
        <Route path="indicators" element={<IndicatorsPage />} />
        <Route path="indicators/:code" element={<IndicatorDetailPage />} />
        <Route path="sources" element={<SourcesPage />} />
        <Route path="dashboards" element={<DashboardsPage />} />
        <Route path="dashboards/:id" element={<DashboardDetailPage />} />
        <Route path="correlation" element={<CorrelationPage />} />
        <Route path="alerts" element={<AlertsPage />} />
        <Route path="reports" element={<ReportsPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

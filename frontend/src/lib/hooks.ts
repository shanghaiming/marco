import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type {
  AlertEventOut,
  IndicatorCard,
  IndicatorFacets,
  InsightsPayload,
  AlertOperator,
  AlertRuleOut,
  CorrelationResponse,
  DashboardChartType,
  DashboardOut,
  DashboardPanelOut,
  DashboardSummary,
  DataSourceOut,
  IndicatorDetail,
  IndicatorSeries,
  IndicatorSummary,
  IngestionLogOut,
  ReportPreview,
  ReportSendResult,
  ReportStatus,
} from "./types";

export interface IndicatorListResult {
  items: IndicatorSummary[];
  total: number;
}

export function useIndicators(
  params: {
    category?: string;
    country?: string;
    source_id?: number;
    q?: string;
    limit?: number;
    offset?: number;
  },
  options?: { enabled?: boolean }
) {
  return useQuery<IndicatorListResult>({
    queryKey: ["indicators", params],
    enabled: options?.enabled ?? true,
    queryFn: async () => {
      const resp = await api.get<IndicatorSummary[]>("/indicators", { params });
      const total = Number(resp.headers["x-total-count"] ?? resp.data.length);
      return { items: resp.data, total };
    },
  });
}

export function useIndicatorDetail(code: string | undefined) {
  return useQuery<IndicatorDetail>({
    queryKey: ["indicator", code],
    enabled: !!code,
    queryFn: async () => {
      const { data } = await api.get<IndicatorDetail>(`/indicators/${code}`);
      return data;
    },
  });
}

export function useIndicatorSeries(
  code: string | undefined,
  opts: { start?: string; end?: string; limit?: number }
) {
  return useQuery<IndicatorSeries>({
    queryKey: ["indicator-series", code, opts],
    enabled: !!code,
    queryFn: async () => {
      const { data } = await api.get<IndicatorSeries>(`/indicators/${code}/series`, {
        params: opts,
      });
      return data;
    },
  });
}

export function useSources() {
  return useQuery<DataSourceOut[]>({
    queryKey: ["sources"],
    queryFn: async () => {
      const { data } = await api.get<DataSourceOut[]>("/sources");
      return data;
    },
  });
}

export function useSourceLogs(code: string | undefined, limit = 50) {
  return useQuery<IngestionLogOut[]>({
    queryKey: ["source-logs", code, limit],
    enabled: !!code,
    queryFn: async () => {
      const { data } = await api.get<IngestionLogOut[]>(`/sources/${code}/logs`, {
        params: { limit },
      });
      return data;
    },
  });
}

// ---------------------------------------------------------------------------
// Custom dashboards
// ---------------------------------------------------------------------------

export function useDashboards() {
  return useQuery<DashboardSummary[]>({
    queryKey: ["dashboards"],
    queryFn: async () => {
      const { data } = await api.get<DashboardSummary[]>("/dashboards");
      return data;
    },
  });
}

export function useDashboard(id: number | undefined) {
  return useQuery<DashboardOut>({
    queryKey: ["dashboard", id],
    enabled: id !== undefined,
    queryFn: async () => {
      const { data } = await api.get<DashboardOut>(`/dashboards/${id}`);
      return data;
    },
  });
}

export function useCreateDashboard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: { name: string; description?: string | null }) => {
      const { data } = await api.post<DashboardOut>("/dashboards", body);
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dashboards"] });
    },
  });
}

export function useUpdateDashboard(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name?: string;
      description?: string | null;
    }) => {
      const { data } = await api.put<DashboardOut>(`/dashboards/${id}`, body);
      return data;
    },
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ["dashboards"] });
      qc.invalidateQueries({ queryKey: ["dashboard", d.id] });
    },
  });
}

export function useDeleteDashboard() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/dashboards/${id}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dashboards"] });
    },
  });
}

export interface PanelCreateBody {
  indicator_code: string;
  title?: string | null;
  chart_type?: DashboardChartType;
  position?: number;
  config?: Record<string, unknown> | null;
}

export function useAddPanel(dashboardId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: PanelCreateBody) => {
      const { data } = await api.post<DashboardPanelOut>(
        `/dashboards/${dashboardId}/panels`,
        body
      );
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dashboard", dashboardId] });
      qc.invalidateQueries({ queryKey: ["dashboards"] });
    },
  });
}

export function useUpdatePanel(dashboardId: number, panelId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      title?: string | null;
      chart_type?: DashboardChartType;
      position?: number;
      config?: Record<string, unknown> | null;
    }) => {
      const { data } = await api.put<DashboardPanelOut>(
        `/dashboards/${dashboardId}/panels/${panelId}`,
        body
      );
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dashboard", dashboardId] });
    },
  });
}

export function useDeletePanel(dashboardId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (panelId: number) => {
      await api.delete(`/dashboards/${dashboardId}/panels/${panelId}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dashboard", dashboardId] });
      qc.invalidateQueries({ queryKey: ["dashboards"] });
    },
  });
}

// ---------------------------------------------------------------------------
// Correlation analytics
// ---------------------------------------------------------------------------

export interface CorrelationParams {
  a: string;
  b: string;
  start?: string;
  end?: string;
  rolling?: number;
  limit?: number;
}

export function useCorrelation(params: CorrelationParams | null) {
  return useQuery<CorrelationResponse>({
    queryKey: ["correlation", params],
    enabled:
      params !== null &&
      !!params.a &&
      !!params.b &&
      params.a !== params.b,
    queryFn: async () => {
      const { data } = await api.get<CorrelationResponse>(
        "/analytics/correlation",
        { params }
      );
      return data;
    },
  });
}

// ---------------------------------------------------------------------------
// Alert rules & events
// ---------------------------------------------------------------------------

export function useAlertRules() {
  return useQuery<AlertRuleOut[]>({
    queryKey: ["alert-rules"],
    queryFn: async () => {
      const { data } = await api.get<AlertRuleOut[]>("/alerts/rules");
      return data;
    },
  });
}

export function useAlertEvents(limit = 100) {
  return useQuery<AlertEventOut[]>({
    queryKey: ["alert-events", limit],
    queryFn: async () => {
      const { data } = await api.get<AlertEventOut[]>("/alerts/events", {
        params: { limit },
      });
      return data;
    },
  });
}

export function useCreateAlertRule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name: string;
      indicator_code: string;
      operator: AlertOperator;
      threshold: number;
      enabled?: boolean;
      description?: string | null;
    }) => {
      const { data } = await api.post<AlertRuleOut>("/alerts/rules", body);
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alert-rules"] });
    },
  });
}

export function useUpdateAlertRule(id: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (body: {
      name?: string;
      operator?: AlertOperator;
      threshold?: number;
      enabled?: boolean;
      description?: string | null;
    }) => {
      const { data } = await api.put<AlertRuleOut>(`/alerts/rules/${id}`, body);
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alert-rules"] });
    },
  });
}

export function useDeleteAlertRule() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (id: number) => {
      await api.delete(`/alerts/rules/${id}`);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alert-rules"] });
    },
  });
}

export function useAckAlertEvent() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (eventId: number) => {
      const { data } = await api.post<AlertEventOut>(
        `/alerts/events/${eventId}/ack`
      );
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alert-events"] });
    },
  });
}

export function useScanAlerts() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const { data } = await api.post<{ events_fired: number }>("/alerts/scan");
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alert-events"] });
      qc.invalidateQueries({ queryKey: ["alert-rules"] });
    },
  });
}

// ---------------------------------------------------------------------------
// Email reports
// ---------------------------------------------------------------------------

export function useReportStatus() {
  return useQuery<ReportStatus>({
    queryKey: ["report-status"],
    queryFn: async () => {
      const { data } = await api.get<ReportStatus>("/reports/status");
      return data;
    },
  });
}

export function usePreviewReport(kind: "daily" | "weekly" | null) {
  return useQuery<ReportPreview>({
    queryKey: ["report-preview", kind],
    enabled: kind !== null,
    queryFn: async () => {
      const { data } = await api.get<ReportPreview>("/reports/preview", {
        params: { kind },
      });
      return data;
    },
  });
}

export function useSendReport() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (kind: "daily" | "weekly") => {
      const { data } = await api.post<ReportSendResult>("/reports/send", null, {
        params: { kind },
      });
      return data;
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["report-status"] });
    },
  });
}

// ---------------------------------------------------------------------------
// Think-tank insights & indicator cards
// ---------------------------------------------------------------------------

export function useInsights() {
  return useQuery<InsightsPayload>({
    queryKey: ["insights"],
    queryFn: async () => {
      const { data } = await api.get<InsightsPayload>("/insights");
      return data;
    },
  });
}

export function useIndicatorCards(
  params: {
    category?: string;
    country?: string;
    source_id?: number;
    q?: string;
    limit?: number;
    offset?: number;
  },
  options?: { enabled?: boolean }
) {
  return useQuery<{ items: IndicatorCard[]; total: number }>({
    queryKey: ["indicator-cards", params],
    enabled: options?.enabled ?? true,
    queryFn: async () => {
      const resp = await api.get<IndicatorCard[]>("/indicators/cards", { params });
      const total = Number(resp.headers["x-total-count"] ?? resp.data.length);
      return { items: resp.data, total };
    },
  });
}

export function useIndicatorFacets() {
  return useQuery<IndicatorFacets>({
    queryKey: ["indicator-facets"],
    staleTime: 5 * 60 * 1000,
    queryFn: async () => {
      const { data } = await api.get<IndicatorFacets>("/indicators/facets");
      return data;
    },
  });
}

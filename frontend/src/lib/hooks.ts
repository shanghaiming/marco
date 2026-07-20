import { useQuery } from "@tanstack/react-query";
import { api } from "./api";
import type {
  DataSourceOut,
  IndicatorDetail,
  IndicatorSeries,
  IndicatorSummary,
  IngestionLogOut,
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

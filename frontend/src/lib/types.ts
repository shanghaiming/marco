export interface TokenResponse {
  access_token: string;
  refresh_token?: string | null;
  token_type: string;
  expires_in: number;
  username: string;
}

export interface Whoami {
  username: string;
  is_admin: boolean;
}

export interface IndicatorSummary {
  id: number;
  code: string;
  name: string;
  source_id: number;
  frequency: string;
  unit: string | null;
  category: string | null;
  country: string | null;
  description: string | null;
  first_observed: string | null;
  last_observed: string | null;
}

export interface IndicatorDetail extends IndicatorSummary {
  tags: Record<string, unknown> | null;
  created_at: string | null;
  updated_at: string | null;
  observation_start: string | null;
  observation_end: string | null;
  last_synced_at: string | null;
}

export interface ObservationPoint {
  timestamp: string;
  value: string | null;
}

export interface IndicatorSeries {
  indicator: IndicatorSummary;
  observations: ObservationPoint[];
}

export interface DataSourceOut {
  id: number;
  code: string;
  name: string;
  connector: string;
  base_url: string | null;
  enabled: boolean;
  created_at: string | null;
  updated_at: string | null;
  last_success_at: string | null;
  last_failure_at: string | null;
  failure_count: number;
  last_error_message: string | null;
  last_records_fetched: number;
}

export interface IngestionLogOut {
  id: number;
  source_id: number;
  series_id: number | null;
  started_at: string;
  finished_at: string | null;
  status: string;
  records_fetched: number;
  error_message: string | null;
}

export interface SyncTriggerResponse {
  source: string;
  status: string;
  records: number | null;
  error: string | null;
  failures: number | null;
  task_id?: string | null;
}

export type DashboardChartType = "line" | "area" | "bar" | "stat";

export interface DashboardPanelOut {
  id: number;
  dashboard_id: number;
  indicator_code: string;
  title: string | null;
  chart_type: DashboardChartType;
  position: number;
  config: Record<string, unknown> | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface DashboardOut {
  id: number;
  name: string;
  description: string | null;
  panels: DashboardPanelOut[];
  created_at: string | null;
  updated_at: string | null;
}

export interface DashboardSummary {
  id: number;
  name: string;
  description: string | null;
  panel_count: number;
  created_at: string | null;
  updated_at: string | null;
}

export interface CorrelationPoint {
  timestamp: string;
  x: number | null;
  y: number | null;
}

export interface CorrelationResponse {
  indicator_a: string;
  indicator_b: string;
  n: number;
  pearson_r: number | null;
  window_start: string | null;
  window_end: string | null;
  rolling_window: number | null;
  rolling: CorrelationPoint[];
  scatter: CorrelationPoint[];
}

export type AlertOperator =
  | "gt"
  | "lt"
  | "gte"
  | "lte"
  | "crosses_above"
  | "crosses_below";

export interface AlertRuleOut {
  id: number;
  name: string;
  indicator_code: string;
  operator: AlertOperator;
  threshold: number;
  enabled: boolean;
  description: string | null;
  last_fired_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface AlertEventOut {
  id: number;
  rule_id: number;
  fired_at: string;
  observation_ts: string;
  value: number;
  message: string;
  acknowledged: boolean;
  rule_name: string | null;
  indicator_code: string | null;
}

export interface ReportStatus {
  enabled: boolean;
  smtp_host: string;
  smtp_port: number;
  smtp_from: string;
  recipients: string[];
  base_url: string;
}

export interface ReportPreview {
  window_label: string;
  generated_at: string;
  alerts_fired: number;
  alerts_unacked: number;
  movers_count: number;
  html: string;
}

export interface ReportSendResult {
  ok: boolean;
  kind: string;
  recipients: string[];
  alerts_fired: number;
  alerts_unacked: number;
  movers: number;
}

// ---------------------------------------------------------------------------
// Think-tank insights
// ---------------------------------------------------------------------------

export interface Mover {
  code: string;
  label: string;
  latest: number;
  chg_1d: number | null;
  chg_5d: number | null;
  chg_20d: number | null;
  pct_5d: number | null;
  sigma_5d: number | null;
  spark: number[];
}

export interface ThermometerRow {
  code: string;
  label: string;
  group: string;
  latest: number;
  unit: string;
  percentile: number | null;
  lo: number | null;
  hi: number | null;
  stale_days: number | null;
  spark: number[];
  trend: number | null;
}

export interface Signal {
  id: string;
  severity: "critical" | "warn" | "info";
  title: string;
  detail: string;
  refs: string[];
}

export interface ChartSeries {
  code: string;
  label: string;
  values: (number | null)[];
}

export interface ChartSpec {
  id: string;
  title: string;
  unit: string;
  ref_line: number | null;
  note: string | null;
  dates: string[];
  series: ChartSeries[];
}

export interface CorrMatrix {
  codes: string[];
  labels: string[];
  window: string;
  matrix: (number | null)[][];
}

export interface ScorecardRule {
  id: string;
  label: string;
  current: string;
  detail: string;
  triggered: boolean;
  severity: "critical" | "warn" | "info";
}

export interface Scorecard {
  red: number;
  total: number;
  level: string;
  headline: string;
  rules: ScorecardRule[];
}

export interface RatioRow {
  id: string;
  label: string;
  latest: number | null;
  unit: string;
  percentile_5y: number | null;
  note: string | null;
}

export interface RegimeFeature {
  id: string;
  label: string;
  value: string;
  detail: string;
}

export interface RegimeStat {
  regime: string;
  days: number;
  fwd20_mean_pct: number | null;
  fwd20_hit: number | null;
  fwd60_mean_pct: number | null;
  fwd60_vol_pct: number | null;
  fwd120_maxdd_pct: number | null;
}

export interface RegimeMonth {
  month: string;
  regime: string;
}

export interface RegimeState {
  label: string;
  score: number | null;
  as_of: string | null;
  since: string | null;
  description: string;
  features: RegimeFeature[];
  backtest: RegimeStat[];
  history: RegimeMonth[];
  n_total: number;
}

export interface HMMStateRow {
  state: number;
  label: string;
  days: number;
  share: number;
  vol20: number;
  fwd20_mean: number | null;
  fwd20_hit: number | null;
  duration: number;
}

export interface HMMOut {
  n_obs: number;
  sample_start: string | null;
  sample_end: string | null;
  current_label: string | null;
  probs: number[];
  states: HMMStateRow[];
  transition: number[][];
  rule_agreement: number | null;
  note: string;
}

export interface PCAOut {
  absorption: number;
  absorption_avg: number | null;
  absorption_max: number | null;
  n_assets: number;
  note: string;
}

export interface ImportanceRow {
  feature: string;
  label: string;
  weight: number;
}

export interface ProbPoint {
  month: string;
  p: number;
  rec: number;
}

export interface RecessionOut {
  n_obs: number;
  start: string | null;
  end: string | null;
  n_recessions: number;
  auc_logit: number;
  auc_gbm: number;
  brier: number;
  current_prob: number;
  prob_history: ProbPoint[];
  importances: ImportanceRow[];
  sahm: number | null;
  note: string;
}

export interface MLBlock {
  hmm: HMMOut | null;
  pca: PCAOut | null;
  recession: RecessionOut | null;
}

export interface InsightsPayload {
  as_of: string;
  narrative: string[];
  movers_up: Mover[];
  movers_down: Mover[];
  thermometer: ThermometerRow[];
  signals: Signal[];
  charts: ChartSpec[];
  correlation: CorrMatrix | null;
  scorecard: Scorecard | null;
  ratios: RatioRow[];
  regime: RegimeState | null;
  ml: MLBlock | null;
  data_notes: string[];
}

export interface IndicatorCard {
  code: string;
  name: string;
  category: string | null;
  country: string | null;
  frequency: string;
  unit: string | null;
  last_observed: string | null;
  latest_value: number | null;
  chg_1d: number | null;
  chg_20d: number | null;
  spark: number[];
}

export interface FacetValue {
  value: string;
  count: number;
}

export interface IndicatorFacets {
  countries: FacetValue[];
  categories: FacetValue[];
}

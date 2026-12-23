export type Pair = {
  id: string; name: string; state: string; district: string; crop: string; day: string;
  modal: number; msp: number; ratio: number; arrivals: number | null;
  grade: string; weighted_modal: boolean;
};
export type Totals = {
  pairs: number; matched_pairs: number; arrivals_qtl: number | null; below_arrivals_qtl: number | null;
  share: number | null; shortfall_crore: number | null;
};
export type Warning = {
  id: string; name: string; state: string; district: string; crop: string; horizon: number;
  target: string; msp: number; p: number; below_now: boolean; gap_now: number;
  training_rows: number;
};
export type Calibration = {lower: number; upper: number; count: number; p: number; observed: number};
export type GeneralMetric = {
  horizon: number; model: string; label: string; n: number; positive: number; auroc: number | null;
  pr_auc: number | null; brier: number | null; gap_mae: number | null; calibration: Calibration[];
};
export type Budget = {fraction: number; alerts: number; caught: number; recall: number; precision: number};
export type CrossingMetric = {
  horizon: number; model: string; label: string; observed: number; crossings: number; candidates: number;
  auroc: number | null; pr_auc: number | null; brier: number | null; budgets: Budget[];
};
export type HistoryWeek = {week: string; share: number | null; quotes: number; median_ratio: number | null;
  shortfall_crore: number | null; arrivals_qtl: number | null};
export type HistoryPanel = {state: string; district: string; crop: string; mandis: number; quote_days: number;
  below_days: number; weeks: HistoryWeek[]};
export type Coverage = {state: string; district: string; commodity: string; markets: number; market_days: number;
  arrival_matched_days: number};

export type MapDistrict = Totals & {i: number; state: string; names: string[]; mandis: number};
export type Outlines = {width: number; height: number; source: string; districts: {name: string; d: string}[]};

export type SiteData = {
  map?: {source: string; districts: MapDistrict[]; unmatched: string[]};
  /** The size of the map sheet, known before its outlines arrive. */
  outlines?: Pick<Outlines, 'width' | 'height'>;
  generated_at: string;
  live: {
    as_of: string; latest_report_day: string; report_age_days: number; window_days: [string, string];
    national_daily: {day: string; share: number; shortfall_crore: number; arrivals_qtl: number;
      arrival_match_rate: number; quality_flag_rate: number; rows: number}[];
    headline: Totals; mandis: number; states: number;
    crops: (Totals & {crop: string})[]; states_table: (Totals & {state: string})[];
    crop_states: (Totals & {crop: string; state: string})[];
    pairs: Pair[];
    quality: {pairs: number; flagged_pairs: number; repeated_price_rows: number; flat_arrival_rows: number;
      reporting_gap_rows: number; unreported_grade_rows: number; arrival_matched_rows: number; retained_rows: number};
    warnings: Warning[];
    warning_models: {horizon: number; model: string; label: string; count: number}[];
    warning_skill: {horizon: number; issued: number; pending: number; unobserved: number; n: number}[];
    receipt: {issued_on: string; issued_at: string; sha256: string; training_start: string; predictions: number} | null;
    sources: {source: string; latest_report_day: string | null; status: string; last_success_at: string}[];
    snapshot: string; measurement_limits: string[];
  };
  history: {start: string; end: string; quote_days: number; panels: HistoryPanel[]} | null;
  model: {
    general?: GeneralMetric[];
    crossings?: CrossingMetric[];
    coverage?: Coverage[];
    lag_days?: number;
    window?: [string, string];
    context_counts?: Record<string, number>;
  };
};

/** Leaves out fields the page never reads. */
const without = <Row extends object>(row: Row, ...names: string[]) =>
  Object.fromEntries(Object.entries(row).filter(([name]) => !names.includes(name))) as Row;

/** What the page reads from site.json, which also holds fields for other uses. The outlines load later, so only their size is kept. */
export function forPage(site: SiteData, outlines: Outlines | null): SiteData {
  const {live, model} = site;
  return {
    generated_at: site.generated_at,
    map: site.map,
    outlines: outlines ? {width: outlines.width, height: outlines.height} : undefined,
    live: {
      ...without(live, 'crop_state_daily'),
      pairs: live.pairs.map((pair) => without(pair, 'gap', 'variant')),
      warnings: live.warnings.map((warning) => without(warning, 'gap', 'model', 'last_report')),
    },
    history: site.history,
    model: {general: model.general, crossings: model.crossings, coverage: model.coverage, lag_days: model.lag_days,
      window: model.window, context_counts: model.context_counts},
  };
}

export async function loadOutlines(): Promise<Outlines> {
  const response = await fetch(`${import.meta.env.BASE_URL}data/districts.json`);
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

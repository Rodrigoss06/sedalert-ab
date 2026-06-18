/* SedAlert-AB — domain types (aligned with DB schema + API contracts) */

export type AlertLevel = "VERDE" | "AMARILLO" | "ROJO";
export type RiskClass = 1 | 2 | 3 | 4; // 1=Bajo 2=Medio 3=Alto 4=Crítico
export type Horizon = "inmediato" | "ventana_seca" | "cuenca";
export type CostLevel = "bajo" | "medio" | "alto";

export interface SensorReading {
  reading_id: string;
  device_id: string;
  sensor_type: "turbidity" | "water_level" | "rainfall" | "flow";
  measured_value: number;
  unit: string;
  alert_level: AlertLevel;
  threshold_value: number;
  recorded_at: string;
}

export interface Alert {
  alert_id: string;
  device_id: string;
  sensor_type: string;
  alert_level: AlertLevel;
  measured_value: number;
  threshold_value: number;
  unit: string;
  zone?: string;
  recommended_action?: string;
  acknowledged: boolean;
  acknowledged_at?: string;
  created_at: string;
}

export interface ForecastPoint {
  date: string;
  p10: number;
  p50: number;
  p90: number;
  horizon_days: number;
}

export interface ForecastResponse {
  subbasin_id: number;
  generated_at: string;
  model_version: string;
  forecasts: ForecastPoint[];
  veas_m3_day: number;
  t_arr_hours: number;
  threshold_daily: number;
}

export interface Solution {
  solution_id: string;
  code: string;
  name: string;
  category: string;
  subcategory: string;
  description: string;
  effectiveness_score: number;
  feasibility_score: number;
  cost_level: CostLevel;
  cost_usd_km2: number;
  implementation_months: number;
  permanence_years: number;
  applicable_zone_classes: RiskClass[];
  applicable_causes: string[];
  cobenefits: string[];
  source_ref: string;
  is_active: boolean;
}

export interface ScoredAlternative {
  solution: Solution;
  score: number;
  score_breakdown: {
    effectiveness: number;
    feasibility: number;
    cost: number;
  };
  horizon: Horizon;
  notes?: string;
}

export interface DecisionSheet {
  sheet_id: string;
  subbasin_id: number;
  zone_name: string;
  zone_class: RiskClass;
  generated_at: string;
  model_a_version: string;
  model_b_version: string;
  catalog_version: string;
  /* Capa 1 – Diagnóstico */
  rusle_tha_year: number;
  swat_m3_day: number;
  ndvi: number;
  slope_deg: number;
  dominant_cause: string;
  model_b_explanation: Record<string, number>;
  /* Capa 2 – Alternativas */
  alternatives: ScoredAlternative[];
  /* Capa 3 – Recomendación */
  contextual_recommendation: string;
  synergy_combos: string[];
  required_validations: string[];
}

export interface Intervention {
  intervention_id: string;
  subbasin_id: number;
  solution_id: string;
  solution_name?: string;
  sheet_id?: string;
  planned_start: string;
  actual_start?: string;
  status: "planned" | "in_progress" | "completed";
  notes?: string;
  baseline_sed_tha?: number;
  post_sed_tha?: number;
  effectiveness_measured_at?: string;
  effectiveness_pct?: number;
}

export interface HealthStatus {
  status: string;
  db: string;
  readings_last_hour: number;
  timestamp: string;
}

export interface KpiNivel1 {
  ise_score: number;
  ise_class: RiskClass;
  veas_m3_day: number;
  t_arr_hours: number;
  reservoir_pct: number;
  turbidity_ntu: number;
  flow_m3s: number;
  rainfall_24h_mm: number;
}

export interface KpiNivel2 {
  cost_avoided_usd: number;
  spending_efficiency_ratio: number;
  sroi_projected: number;
  volume_preservation_pct: number;
  hpne_hours: number;
  life_extension_years: number;
  ipis_pct: number;
  population_benefited: number;
  hectares_prioritized: number;
}

export interface ZoneDetail {
  subbasin_id: number;
  name: string;
  zone_class: RiskClass;
  rusle_tha_year: number;
  swat_m3_day: number;
  ndvi: number;
  slope_deg: number;
  lat: number;
  lng: number;
}

export const RISK_LABELS: Record<RiskClass, string> = {
  1: "Bajo",
  2: "Medio",
  3: "Alto",
  4: "Crítico",
};

export const ALERT_ICONS: Record<AlertLevel, string> = {
  VERDE: "🟢",
  AMARILLO: "🟡",
  ROJO: "🔴",
};

export const HORIZON_LABELS: Record<Horizon, string> = {
  inmediato: "Inmediato",
  ventana_seca: "Ventana Seca",
  cuenca: "Cuenca",
};

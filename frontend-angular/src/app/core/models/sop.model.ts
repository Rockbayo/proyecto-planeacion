export type IbcsStatus = 'optimal' | 'warning' | 'critical' | 'sealed' | 'neutral';
export type IbcsTier = 'ok' | 'warn' | 'danger' | 'neutral' | 'inv';
export type GoalLineKind = 'base' | 'min' | 'cap' | 'stretch' | 'inv';
export type ThemeMode = 'light' | 'dark';
export type AgroPalette = 'salvia' | 'oliva' | 'botanica' | 'cluster-agro';

export interface GoalLineItem {
  id: string;
  label: string;
  value: number;
  unit: string;
  kind: GoalLineKind;
  scope: string;
}

export interface InvPolicy {
  beds_physical: number;
  beds_commercial: number;
  beds_inv: number;
  included_in_supply_forecast: boolean;
  excluded_from_commercial_cap: boolean;
}

export interface PlanMeta {
  schema_version: string;
  module: string;
  sede_id: string;
  semana_corte: string;
  horizonte_semanas: number;
  generated_at: string;
  taxonomy_keys: string[];
}

export interface PlanHeader {
  meta: PlanMeta;
  inv_policy: InvPolicy;
  goal_lines: GoalLineItem[];
  vocabulary: {
    semantic_role: string[];
    ibcs_tier: string[];
  };
}

export interface ThemePreferences {
  theme_mode: ThemeMode;
  palette: AgroPalette;
  brand_accent_locked: boolean;
  vocabulary?: {
    semantic_role: string[];
    ibcs_tier: string[];
  };
}

export interface SerieSemanalItem {
  semana: string;
  semana_num: string;
  tramo_1_campo: number;
  tramo_2_pedidos: number;
  tramo_3_plan: number;
  oferta_daisy?: number;
  oferta_cushion?: number;
  oferta_novelty?: number;
  plan_daisy?: number;
  plan_cushion?: number;
  plan_novelty?: number;
  oferta_total: number;
  plan_maestro: number;
  presupuesto?: number;
  holiday?: string;
  mes?: string;
  brecha: number;
  cobertura_pct: number;
  color_ibcs?: string;
  semantic_role?: string;
  ibcs_tier?: IbcsTier;
}

export interface MixFlorItem {
  tipo_flor: string;
  tallos: number;
  plan_tallos?: number;
  participacion_pct: number;
  cumplimiento_pct?: number;
}

export interface Cobertura4wItem {
  tipo_flor: string;
  oferta_tallos?: number;
  plan_tallos?: number;
  cobertura_pct: number;
  brecha_tallos: number;
}

export interface OcupacionFisica {
  camas_fisicas_ocupadas: number;
  camas_comerciales_ocupadas?: number;
  camas_inv_ocupadas?: number;
  total_lotes: number;
  camas_compartidas: number;
  capacidad_camas: number;
  ocupacion_pct: number;
}

export interface ClimaActual {
  tiene_datos: boolean;
  sede_id: string;
  municipio_ciudad: string;
  semana_iso: string;
  gdd_semanal: number;
  gdd_acum_hoy?: number;
  gdd_dias_transcurridos?: number;
  gdd_dias_total?: number;
  radiacion_prom_mj: number;
  lluvia_semanal_mm: number;
  humedad_prom_pct: number;
  amplitud_termica: number;
  dli_exterior_mol?: number;
  dli_invernadero_mol?: number;
  relacion_fototermica?: number;
  riesgo_calibre?: string;
  riesgo_calibre_label?: string;
  dif_prom_c?: number;
  dif_umbral_c?: number;
  alerta_dif?: boolean;
  alerta_dif_label?: string;
  temp_actual_c?: number;
  temp_max_c?: number;
  temp_min_c?: number;
}

export interface M01DashboardResponse {
  sede_id: string;
  horizonte: number;
  filtros?: {
    anio: string;
    temporada: string;
    anios_disponibles: string[];
    temporadas_disponibles: string[];
  };
  estadisticas?: {
    promedio_semanal: number;
    semana_pico: string;
    semana_minima: string;
    semanas_en_meta: string;
  };
  kpis: {
    oferta_total: number;
    plan_maestro_total: number;
    brecha_neta: number;
    cobertura_pct: number;
    tiene_presupuesto?: boolean;
    presupuesto_total?: number;
    oferta_en_presupuesto?: number;
    plan_en_presupuesto?: number;
    cumplimiento_presupuesto_pct?: number;
    brecha_vs_presupuesto?: number;
    cumplimiento_plan_vs_presup_pct?: number;
    brecha_plan_vs_presupuesto?: number;
    productividad_m2_real?: number;
    productividad_m2_presup?: number;
    meta_tallos_m2_anual?: number;
    ocupacion_min_optima_pct?: number;
    ocupacion_max_optima_pct?: number;
    umbral_cumplimiento_pct?: number;
    status_presupuesto?: IbcsStatus;
    status_plan?: IbcsStatus;
    status_ocupacion?: IbcsStatus;
    productividad_resumen?: {
      anio: string;
      es_ytd: boolean;
      semanas: number;
      acumulado_m2: number;
      meta_anio_m2: number;
      brecha_m2: number;
      avance_pct: number;
      ritmo_sem_m2: number;
      status: IbcsStatus;
      serie_acum: number[];
    };
    aprovechamiento_resumen?: {
      tiene_datos: boolean;
      mes_codigo: string;
      mes_label: string;
      mensual_pct: number;
      movil_12m_pct: number;
      anio_corrido_pct: number;
      anio_pasado_mes_pct: number | null;
      anio_pasado_mes_label: string | null;
      delta_yoy_pp: number | null;
      ciclos_mes: number;
      ciclos_12m: number;
      status: IbcsStatus;
      serie_12m: number[];
    };
    ocupacion_camas: OcupacionFisica;
    enraizamiento_3w: {
      esquejes: number;
      camas: number;
      semanas: string[];
    };
  };
  clima: ClimaActual;
  serie_semanal: SerieSemanalItem[];
  resumen_mensual?: { mes: string; oferta_total: number; plan_maestro: number; presupuesto: number }[];
  resumen_holidays?: {
    holiday: string;
    semanas: number;
    oferta_tallos: number;
    plan_tallos: number;
    presupuesto_tallos: number;
    brecha_presup: number;
    cumplimiento_presup_pct: number;
  }[];
  mix_flores: MixFlorItem[];
  cobertura_4w: Cobertura4wItem[];
  goal_lines?: GoalLineItem[];
  meta?: PlanMeta;
  plan_header?: PlanHeader;
  per4_actual?: {
    semana_objetivo: string;
    semana_corte: string | null;
    tallos: number | null;
    ultimo_corte?: string | null;
    ultimo_objetivo?: string | null;
    ultimo_tallos?: number | null;
  };
}

export interface M02PrecisionResponse {
  calibracion: {
    por_flor: Record<string, { alpha: number; 'ponderacion_%': number; num_ciclos: number; 'wape_%': number; 'bias_%': number }>;
    global: { alpha: number; 'ponderacion_%': number; num_ciclos: number; 'wape_%': number; 'bias_%': number };
    origen: string;
  };
  recepcion_diaria: Record<string, any>;
  clima: ClimaActual;
  pulso_termico: any;
  pulso_estado?: string;
  status_wape?: IbcsStatus;
  flores_disponibles?: string[];
  foco_resumen?: { prioritarias: number; estables: number };
  wape_tabla?: {
    flor: string;
    alpha: number;
    ponderacion: number;
    ciclos: number;
    wape: number;
    bias: number;
    status: IbcsStatus;
    estado_label: string;
  }[];
  comparativo_yoy?: any;
  meta_wape_pct: number;
}

export interface M03BalanceResponse {
  horizonte: number;
  semanas: string[];
  semanas_disponibles?: string[];
  kpis: {
    oferta_cosecha: number;
    plan_maestro: number;
    diferencia_neta: number;
    cobertura_pct: number;
  };
  gobernanza: Record<string, any>;
  temporadas: Record<string, { plan: number; oferta?: number }>;
  serie_semanal: SerieSemanalItem[];
  matriz_riesgo: Record<string, any>;
  matriz_variedades?: any[];
  goal_lines?: GoalLineItem[];
  inv_policy?: InvPolicy;
  meta?: PlanMeta;
  plan_header?: PlanHeader;
}

export interface IngestaFuenteEstado {
  fuente: string;
  clave: string;
  archivo: string;
  fecha_carga: string;
  ultimo_dato: string;
  registros: number;
  ruta_ui: string;
}

export interface EstadoIngestasResponse {
  fuentes: IngestaFuenteEstado[];
}

export interface ExcelPreviewResponse {
  archivo: string;
  tamano_kb: number;
  hojas: string[];
  filas: number;
  columnas: string[];
  muestra?: Record<string, any>[];
}

export interface CapacidadOcupacionResponse {
  semana_actual?: string;
  ocupacion_fisica: OcupacionFisica & { status_ocupacion?: IbcsStatus };
  resumen_maestro: {
    total_activas: number;
    bajas_programadas: number;
    post_transicion: number;
    semana_corte_num?: number;
    por_bloque: any[];
  };
  area_resumen?: {
    area_total_m2: number;
    area_ocupada_m2: number;
    area_libre_m2: number;
    area_uso_pct: number;
    camas_libres_hoy: number;
  };
  rotacion?: {
    ciclos_anuales: number;
    meta_tallos_m2: number;
    duracion_media_sem?: number;
  };
  censo_totales?: {
    naves: number;
    capacidad: number;
    ocupadas: number;
    libres: number;
    ocupacion_pct: number;
    lotes: number;
    compartidas: number;
    area_m2: number;
  };
  censo_bloques: any[];
  ocupacion_52w: any[];
  catalogo_camas: any[];
  total_catalogo: number;
  goal_lines?: GoalLineItem[];
  inv_policy?: InvPolicy;
  meta?: PlanMeta;
  plan_header?: PlanHeader;
}

export interface IngestaFuenteEstado {
  fuente: string;
  clave: string;
  archivo: string;
  fecha_carga: string;
  ultimo_dato: string;
  registros: number;
  ruta_ui: string;
}

export interface EstadoIngestasResponse {
  fuentes: IngestaFuenteEstado[];
}

export interface ExcelPreviewResponse {
  archivo: string;
  tamano_kb: number;
  hojas: string[];
  filas: number;
  columnas: string[];
  muestra?: Record<string, any>[];
}

import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, tap } from 'rxjs';
import { ApiCacheService } from './api-cache.service';
import { AuthService } from './auth.service';
import {
  AgroPalette,
  CapacidadOcupacionResponse,
  EstadoIngestasResponse,
  ExcelPreviewResponse,
  M01DashboardResponse,
  M02PrecisionResponse,
  M03BalanceResponse,
  ThemeMode,
} from '../models/sop.model';

@Injectable({ providedIn: 'root' })
export class SopApiService {
  private readonly http = inject(HttpClient);
  private readonly cache = inject(ApiCacheService);
  private readonly auth = inject(AuthService);
  private readonly baseUrl = '/api';

  private cachedGet<T>(url: string): Observable<T> {
    return this.cache.getOrSet(url, () => this.http.get<T>(url));
  }

  private static readonly THEME_KEY = 'terraplan_theme';
  private static readonly PALETTE_KEY = 'tp-palette';
  static readonly SEDE_KEY = 'tp_sede_id';

  // Estado global de presentación (Signals)
  readonly sedeId = signal<string>(SopApiService.readInitialSede());
  readonly sedesDisponibles = signal<Array<{ codigo: string; nombre: string; tipo_cultivo: string; municipio_ciudad?: string }>>([]);
  readonly tipoCultivoActivo = computed(() => {
    const cod = this.sedeId();
    const found = this.sedesDisponibles().find(s => s.codigo === cod);
    return found?.tipo_cultivo || 'ciclo_corto';
  });
  readonly darkMode = signal<boolean>(SopApiService.readInitialDark());
  readonly palette = signal<AgroPalette>(SopApiService.readInitialPalette());
  readonly brandAccentLocked = signal<boolean>(true);
  readonly v2Vocabulary = signal<{ semantic_role: string[]; ibcs_tier: string[] } | null>(null);
  readonly brand = signal<any>(null);
  readonly isWhiteLabelCluster = computed(() => Boolean(this.brand()?.white_label_active));

  private static readInitialSede(): string {
    try {
      const saved = (localStorage.getItem(SopApiService.SEDE_KEY) || '').trim().toUpperCase();
      return saved || 'CH';
    } catch {
      return 'CH';
    }
  }

  cargarSedes(): void {
    this.http.get<any>(`${this.baseUrl}/sedes`).subscribe({
      next: (r) => {
        const list = Array.isArray(r?.sedes) ? r.sedes : [];
        this.sedesDisponibles.set(list);
        if (list.length && !list.some((s: any) => s.codigo === this.sedeId())) {
          this.setSedeId(list[0].codigo, false);
        }
      },
      error: () => {},
    });
  }

  getClusterResumen(refresh = false): Observable<any> {
    if (refresh) {
      return this.http.get<any>(`${this.baseUrl}/cluster/resumen?refresh=true`);
    }
    return this.cachedGet<any>(`${this.baseUrl}/cluster/resumen`);
  }

  setSedeId(cod: string, invalidate = true): void {
    const norm = (cod || 'CH').trim().toUpperCase() || 'CH';
    try { localStorage.setItem(SopApiService.SEDE_KEY, norm); } catch { /* ignore */ }
    this.sedeId.set(norm);
    if (invalidate) {
      this.cache.invalidateAll();
    }
  }

  private static normalizeThemeMode(val: unknown): ThemeMode {
    const s = String(val ?? '').trim().toLowerCase();
    return s === 'dark' ? 'dark' : 'light';
  }

  private static normalizePalette(val: unknown): AgroPalette {
    const s = String(val ?? '').trim().toLowerCase();
    return s === 'oliva' || s === 'botanica' || s === 'cluster-agro' ? s : 'salvia';
  }

  private static readInitialDark(): boolean {
    try {
      return SopApiService.normalizeThemeMode(localStorage.getItem(SopApiService.THEME_KEY)) === 'dark';
    } catch {
      return false;
    }
  }

  private static readInitialPalette(): AgroPalette {
    try {
      return SopApiService.normalizePalette(localStorage.getItem(SopApiService.PALETTE_KEY));
    } catch { /* ignore */ }
    return 'salvia';
  }

  constructor() {
    document.documentElement.setAttribute('data-theme', this.darkMode() ? 'dark' : 'light');
    document.documentElement.setAttribute('data-palette', this.palette());
  }

  private syncThemeFromBackend(prefs: any): void {
    if (!prefs || typeof prefs !== 'object') return;
    if ('brand_accent_locked' in prefs) {
      this.brandAccentLocked.set(prefs.brand_accent_locked !== false);
    }
    if (prefs.vocabulary && typeof prefs.vocabulary === 'object') {
      this.v2Vocabulary.set(prefs.vocabulary);
    }
    const hasLocalTheme = (() => { try { return Boolean(localStorage.getItem(SopApiService.THEME_KEY)); } catch { return false; } })();
    const hasLocalPal = (() => { try { return Boolean(localStorage.getItem(SopApiService.PALETTE_KEY)); } catch { return false; } })();
    if (!hasLocalTheme && prefs.theme_mode) {
      const mode = SopApiService.normalizeThemeMode(prefs.theme_mode);
      this.darkMode.set(mode === 'dark');
      document.documentElement.setAttribute('data-theme', mode);
    }
    if ((!hasLocalPal || prefs.white_label_active) && prefs.palette) {
      const pal = SopApiService.normalizePalette(prefs.palette);
      this.palette.set(pal);
      document.documentElement.setAttribute('data-palette', pal);
    }
  }

  private persistThemeToBackend(themeMode: ThemeMode, palette: AgroPalette): void {
    if (!this.auth.token()) return;
    this.http.post<any>(`${this.baseUrl}/parametrizacion/tema`, {
      theme_mode: themeMode,
      palette,
    }).subscribe({ error: () => {} });
  }

  setPalette(p: AgroPalette): void {
    const pal = SopApiService.normalizePalette(p);
    this.palette.set(pal);
    document.documentElement.setAttribute('data-palette', pal);
    try {
      localStorage.setItem(SopApiService.PALETTE_KEY, pal);
    } catch { /* ignore */ }
    this.persistThemeToBackend(this.darkMode() ? 'dark' : 'light', pal);
  }

  setBrandProfile(profile: 'terraplan' | 'regional_planning', onDone?: () => void): void {
    const nextPalette: AgroPalette = profile === 'regional_planning' ? 'cluster-agro' : 'salvia';
    this.palette.set(nextPalette);
    document.documentElement.setAttribute('data-palette', nextPalette);
    try {
      localStorage.setItem(SopApiService.PALETTE_KEY, nextPalette);
    } catch { /* ignore */ }
    if (!this.auth.token()) return;
    this.http.post<any>(`${this.baseUrl}/parametrizacion/tema`, {
      theme_mode: this.darkMode() ? 'dark' : 'light',
      palette: nextPalette,
      brand_profile: profile,
    }).subscribe({
      next: () => {
        this.cache.invalidateAll();
        this.loadBrand();
        if (onDone) onDone();
      },
      error: () => {},
    });
  }

  loadBrand(): void {
    this.cachedGet<any>(`${this.baseUrl}/brand`).subscribe({
      next: b => {
        this.brand.set(b);
        this.syncThemeFromBackend(b);
        if (b) {
          const company = b.nombre_comercial || b.razon_social || 'Regional Planning';
          const appTitle = b.app_title || 'Agro-S&OP Intelligence';
          if (b.white_label_active) {
            document.title = appTitle === company ? `${appTitle} — S&OP` : `${company} · ${appTitle}`;
            const mono = String(b.monogram || 'RP').slice(0, 3).toUpperCase();
            const fav = document.getElementById('app-favicon') as HTMLLinkElement | null;
            if (fav) {
              const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#1f6f8b"/><text x="32" y="42" text-anchor="middle" font-family="Inter,Arial,sans-serif" font-weight="800" font-size="26" fill="#ffffff">${mono}</text></svg>`;
              fav.href = `data:image/svg+xml,${encodeURIComponent(svg)}`;
            }
          } else {
            document.title = `${company} · ${appTitle}`;
          }
        }
      },
      error: () => {},
    });
  }

  toggleTheme(): void {
    const next = !this.darkMode();
    const mode: ThemeMode = next ? 'dark' : 'light';
    this.darkMode.set(next);
    document.documentElement.setAttribute('data-theme', mode);
    try {
      localStorage.setItem(SopApiService.THEME_KEY, mode);
    } catch {}
    this.persistThemeToBackend(mode, this.palette());
  }

  getM01Dashboard(horizonte = 52, anio?: string, temporada?: string, especiePadre?: string): Observable<M01DashboardResponse> {
    const params = new URLSearchParams({
      horizonte: String(horizonte),
      sede_id: this.sedeId(),
    });
    if (anio) params.set('anio', anio);
    if (temporada) params.set('temporada', temporada);
    if (especiePadre) params.set('especie_padre', especiePadre);
    return this.cachedGet<M01DashboardResponse>(
      `${this.baseUrl}/m01/dashboard?${params.toString()}`
    );
  }

  getM02Precision(flor?: string): Observable<M02PrecisionResponse> {
    const fl = flor ? `&flor=${encodeURIComponent(flor)}` : '';
    return this.cachedGet<M02PrecisionResponse>(
      `${this.baseUrl}/m02/precision?sede_id=${this.sedeId()}${fl}`
    );
  }

  uploadRecepcionDiaria(file: File): Observable<{ ok: boolean; archivo: string; resumen: any; conciliacion_per4?: any[]; calibracion_auto?: any }> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<{ ok: boolean; archivo: string; resumen: any; conciliacion_per4?: any[]; calibracion_auto?: any }>(
      `${this.baseUrl}/m02/recepcion/upload`,
      form
    );
  }

  getEstadoIngestas(): Observable<EstadoIngestasResponse> {
    return this.http.get<EstadoIngestasResponse>(`${this.baseUrl}/ingestas/estado`);
  }

  previewExcelUpload(file: File): Observable<ExcelPreviewResponse> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<ExcelPreviewResponse>(`${this.baseUrl}/ingestas/preview`, form);
  }

  uploadCamasPiloto(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/m02/piloto/upload`, form);
  }

  getM02PlanoPiloto(opts: { incluirVigilancia?: boolean; incluirEstables?: boolean; seedOffset?: number; bloque?: string } = {}): Observable<any> {
    const p = new URLSearchParams();
    p.set('incluir_vigilancia', String(opts.incluirVigilancia ?? true));
    p.set('incluir_estables', String(opts.incluirEstables ?? false));
    p.set('seed_offset', String(opts.seedOffset ?? 0));
    if (opts.bloque) p.set('bloque', opts.bloque);
    return this.http.get<any>(`${this.baseUrl}/m02/plano-piloto?${p.toString()}`);
  }

  exportM02PlanoPiloto(opts: { incluirVigilancia?: boolean; incluirEstables?: boolean; seedOffset?: number; bloque?: string } = {}): Observable<Blob> {
    const p = new URLSearchParams();
    p.set('incluir_vigilancia', String(opts.incluirVigilancia ?? true));
    p.set('incluir_estables', String(opts.incluirEstables ?? false));
    p.set('seed_offset', String(opts.seedOffset ?? 0));
    if (opts.bloque) p.set('bloque', opts.bloque);
    return this.http.get(`${this.baseUrl}/m02/plano-piloto/export?${p.toString()}`, { responseType: 'blob' });
  }

  publicarPlanoPilotoMovil(items?: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/m02/plano-piloto/publicar`, items ? { items } : {});
  }

  getM03Balance(horizonte = 52, semInicio?: string, semFin?: string): Observable<M03BalanceResponse> {
    const params = new URLSearchParams({ horizonte: String(horizonte) });
    if (semInicio) params.set('sem_inicio', semInicio);
    if (semFin) params.set('sem_fin', semFin);
    return this.cachedGet<M03BalanceResponse>(`${this.baseUrl}/m03/balance?${params.toString()}`);
  }

  getM03Brechas(opts: { horizonte: number; semInicio?: string; semFin?: string; semana?: string; flor?: string; color?: string; granularidad: string }): Observable<any> {
    const params = new URLSearchParams({ horizonte: String(opts.horizonte), granularidad: opts.granularidad });
    if (opts.semInicio) params.set('sem_inicio', opts.semInicio);
    if (opts.semFin) params.set('sem_fin', opts.semFin);
    if (opts.semana) params.set('semana', opts.semana);
    if (opts.flor) params.set('flor', opts.flor);
    if (opts.color) params.set('color', opts.color);
    return this.cachedGet<any>(`${this.baseUrl}/m03/brechas?${params.toString()}`);
  }

  procesarPlantillasM03(files: File[]): Observable<{ ok: boolean; files: { filename: string; content_b64: string }[] }> {
    const form = new FormData();
    for (const f of files) form.append('files', f);
    return this.http.post<{ ok: boolean; files: { filename: string; content_b64: string }[] }>(
      `${this.baseUrl}/m03/plantillas/procesar?formato=json`,
      form
    );
  }

  getCapacidadOcupacion(bloque?: string): Observable<CapacidadOcupacionResponse> {
    const qs = bloque ? `?bloque=${encodeURIComponent(bloque)}` : '';
    return this.cachedGet<CapacidadOcupacionResponse>(
      `${this.baseUrl}/capacidad/ocupacion${qs}`
    );
  }

  actualizarEstadoCama(cama_id: string, activa: boolean, semana_baja = ''): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/capacidad/cama/estado`, { cama_id, activa, semana_baja });
  }

  marcarNaveBaja(bloque: string, nave: string, semana_baja = 'S202648'): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/capacidad/nave/baja`, { bloque, nave, semana_baja });
  }

  uploadSiembraActual(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/capacidad/siembra/upload`, form);
  }

  getCedulasInventario(bloque?: string, variedad?: string, q?: string, fechaDesde?: string, fechaHasta?: string, recienteDefault = false): Observable<any> {
    const params = new URLSearchParams();
    if (bloque) params.set('bloque', bloque);
    if (variedad) params.set('variedad', variedad);
    if (q) params.set('q', q);
    if (fechaDesde) params.set('fecha_desde', fechaDesde);
    if (fechaHasta) params.set('fecha_hasta', fechaHasta);
    if (recienteDefault) params.set('reciente_default', 'true');
    const qs = params.toString() ? `?${params.toString()}` : '';
    return this.cachedGet<any>(`${this.baseUrl}/capacidad/cedulas${qs}`);
  }

  descargarCedulasPdf(bloque?: string, variedad?: string, q?: string, fechaDesde?: string, fechaHasta?: string): Observable<Blob> {
    return this.http.post(
      `${this.baseUrl}/capacidad/cedulas/pdf`,
      { bloque, variedad, q, fecha_desde: fechaDesde, fecha_hasta: fechaHasta },
      { responseType: 'blob' },
    );
  }

  descargarCedulasExcel(bloque?: string, variedad?: string, q?: string, fechaDesde?: string, fechaHasta?: string): Observable<Blob> {
    return this.http.post(
      `${this.baseUrl}/capacidad/cedulas/excel`,
      { bloque, variedad, q, fecha_desde: fechaDesde, fecha_hasta: fechaHasta },
      { responseType: 'blob' },
    );
  }

  getBloque07(): Observable<{ camas: any[]; variedades: any[]; ocupadas: number; total_camas: number }> {
    return this.http.get<{ camas: any[]; variedades: any[]; ocupadas: number; total_camas: number }>(
      `${this.baseUrl}/capacidad/bloque07`
    );
  }

  registrarBloque07(payload: { cama?: number; es_parcial?: boolean; variedad_id: number; fecha_siembra: string; plantas_sembradas: number; area_m2: number }): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/capacidad/bloque07/registrar`, payload);
  }

  finalizarBloque07(siembra_id: number): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/capacidad/bloque07/finalizar`, { siembra_id });
  }

  getEnraizamiento(): Observable<any> {
    return this.cachedGet<any>(`${this.baseUrl}/enraizamiento`);
  }

  getEnraizamientoPlano(semana?: string, opts?: Record<string, string | number | boolean>): Observable<any> {
    const params = new URLSearchParams();
    if (semana) params.set('semana', semana);
    if (opts) {
      for (const [k, v] of Object.entries(opts)) {
        if (v !== undefined && v !== null && v !== '') params.set(k, String(v));
      }
    }
    const qs = params.toString() ? `?${params.toString()}` : '';
    const url = `${this.baseUrl}/enraizamiento/plano${qs}`;
    if (opts?.['recargar_inv'] || opts?.['recargar_ejec']) {
      return this.http.get<any>(url);
    }
    return this.cachedGet<any>(url);
  }

  getEnraizamientoHistorico(tipoRegistro: string): Observable<any> {
    return this.cachedGet<any>(`${this.baseUrl}/enraizamiento/historico?tipo_registro=${encodeURIComponent(tipoRegistro)}`);
  }

  getProyeccionManoObra(semanaBase?: string, horizonte = 52, meses?: string): Observable<any> {
    const params = new URLSearchParams();
    if (semanaBase) params.set('semana_base', semanaBase);
    params.set('horizonte', String(Math.min(52, Math.max(1, horizonte))));
    if (meses) params.set('meses', meses);
    return this.http.get<any>(`${this.baseUrl}/enraizamiento/proyeccion-mano-obra?${params.toString()}`);
  }

  descargarProyeccionManoObraPdf(semanaBase: string, meses: string[]): Observable<Blob> {
    return this.http.post(`${this.baseUrl}/enraizamiento/proyeccion-mano-obra/pdf`, {
      semana_base: semanaBase,
      meses,
    }, { responseType: 'blob' });
  }

  corregirHistoricoEnraizamiento(tipoRegistro: string, semana: string, rows: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/historico/corregir`, {
      tipo_registro: tipoRegistro,
      semana,
      rows,
    });
  }

  guardarInventarioEnraizamiento(semana: string, rows: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/inventario/guardar`, { semana, rows });
  }

  guardarEjecucionEnraizamiento(semana: string, rows: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/ejecucion/guardar`, { semana, rows });
  }

  aprobarEjecucionEnraizamiento(semana: string, rows: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/ejecucion/aprobar`, { semana, rows });
  }

  fijarPlanoEnraizamiento(semana: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/plano/fijar`, { semana });
  }

  reabrirPlanoEnraizamiento(semana: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/plano/reabrir`, { semana });
  }

  reabrirSemanaAprobadaEnraizamiento(semana: string, motivo: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/enraizamiento/semana/reabrir-aprobada`, { semana, motivo });
  }

  getEnraizamientoTrasplante(semana?: string): Observable<any> {
    const qs = semana ? `?semana=${encodeURIComponent(semana)}` : '';
    return this.cachedGet<any>(`${this.baseUrl}/enraizamiento/trasplante${qs}`);
  }

  descargarPlanoEnraizamientoPdf(semana: string): Observable<Blob> {
    return this.http.post(`${this.baseUrl}/enraizamiento/plano/pdf`, { semana }, { responseType: 'blob' });
  }

  descargarPlanoSiembraPdf(semana: string): Observable<Blob> {
    return this.http.post(`${this.baseUrl}/enraizamiento/siembra/pdf`, { semana }, { responseType: 'blob' });
  }

  calibrarMl(iteraciones = 400): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/m02/calibrar`, { iteraciones });
  }

  getPedidoMva(corteBase = ''): Observable<any> {
    const qs = corteBase ? `?corte_base=${encodeURIComponent(corteBase)}` : '';
    return this.cachedGet<any>(`${this.baseUrl}/pedido-mva${qs}`);
  }

  calcularPedidoMensual(corteBase: string, semInicioFirme?: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/pedido-mva/mensual`, {
      corte_base: corteBase,
      sem_inicio_firme: semInicioFirme || undefined,
    });
  }

  calcularPedidoExtemporaneo(corteBase: string, filtroFlor = 'Todas'): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/pedido-mva/extemporaneo`, {
      corte_base: corteBase,
      filtro_flor: filtroFlor,
    });
  }

  calcularCancelaciones(corteBase: string, filtroFlor = 'Todas', preavisoSemanas = 4): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/pedido-mva/cancelacion`, {
      corte_base: corteBase,
      filtro_flor: filtroFlor,
      preaviso_semanas: preavisoSemanas,
    });
  }

  getPedidoErpPreview(tipo: 'extemporaneo' | 'cancelacion', corteBase = ''): Observable<any> {
    const params = new URLSearchParams({ tipo });
    if (corteBase) params.set('corte_base', corteBase);
    return this.http.get<any>(`${this.baseUrl}/pedido-mva/erp-preview?${params.toString()}`);
  }

  exportarPedidoExcel(tipo: 'mensual' | 'extemporaneo' | 'cancelacion' | 'conciliacion', corteBase = '', semInicioFirme?: string): Observable<Blob> {
    const params = new URLSearchParams({ tipo });
    if (corteBase) params.set('corte_base', corteBase);
    if (semInicioFirme) params.set('sem_inicio_firme', semInicioFirme);
    return this.http.get(`${this.baseUrl}/pedido-mva/export?${params.toString()}`, { responseType: 'blob' });
  }

  getCorteDiario(semana?: string, modo = 'biologico', festivos?: string): Observable<any> {
    const params = new URLSearchParams();
    if (semana) params.set('semana', semana);
    if (modo) params.set('modo', modo);
    if (festivos !== undefined) params.set('festivos', festivos);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return this.cachedGet<any>(`${this.baseUrl}/corte-diario${qs}`);
  }

  guardarTemporadasCorte(temporadas: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/corte-diario/temporadas`, { temporadas });
  }

  restaurarTemporadasCorte(): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/corte-diario/temporadas/restaurar`, {});
  }

  getCurvas(flor?: string, q?: string, semDesde?: string, semHasta?: string): Observable<any> {
    const params = new URLSearchParams();
    if (flor) params.set('flor', flor);
    if (q) params.set('q', q);
    if (semDesde) params.set('sem_desde', semDesde);
    if (semHasta) params.set('sem_hasta', semHasta);
    const qs = params.toString() ? `?${params.toString()}` : '';
    return this.cachedGet<any>(`${this.baseUrl}/curvas${qs}`);
  }

  guardarCorteLuzCurvas(cambios: Array<{ nombre: string; corte_luz: number }>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/curvas/corte-luz`, { cambios });
  }

  getActas(): Observable<any> {
    return this.cachedGet<any>(`${this.baseUrl}/actas`);
  }

  uploadActasPlan(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/actas/plan/upload`, form);
  }

  exportarContrapropuestaExcel(): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/actas/plan/contrapropuesta/export`, { responseType: 'blob' });
  }

  guardarActasContrapropuesta(aplicarMetaProductividad = false, pctExtra = 0.10): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/actas/plan/guardar`, {
      aplicar_meta_productividad: aplicarMetaProductividad,
      pct_extra: pctExtra,
    });
  }

  descartarContrapropuesta(): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/actas/plan/contrapropuesta`);
  }

  uploadPlanAprobadoFinal(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/actas/plan/aprobado/upload`, form);
  }

  guardarMvaDistribucion(rows: any[]): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/actas/mva/guardar`, { rows });
  }

  crearVariedadActas(nombre: string, flor: string, color: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/actas/variedad/crear`, { nombre, flor, color });
  }

  crearTemporadaActas(nueva: string, base: string): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/actas/temporada/crear`, { nueva, base });
  }

  getGeoUbicaciones(): Observable<any> {
    return this.cachedGet<any>(`${this.baseUrl}/geo/ubicaciones`);
  }

  getParametrizacion(sede?: string): Observable<any> {
    const qs = sede ? `?sede=${encodeURIComponent(sede)}` : '';
    return this.cachedGet<any>(`${this.baseUrl}/parametrizacion${qs}`).pipe(
      tap((res) => this.syncThemeFromBackend(res?.theme_preferences || res?.brand)),
    );
  }

  guardarIdentidadParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/identidad`, payload);
  }

  uploadLogoParam(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/logo`, form);
  }

  guardarCultivoParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/cultivo`, payload);
  }

  eliminarCultivoParam(cultivoId: number): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/parametrizacion/cultivo/${cultivoId}`);
  }

  getEventosCapacidadParam(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/parametrizacion/eventos-capacidad`);
  }

  guardarEventoCapacidadParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/eventos-capacidad`, payload);
  }

  eliminarEventoCapacidadParam(eventoId: number): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/parametrizacion/eventos-capacidad/${eventoId}`);
  }

  crearSedeParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/sedes`, payload);
  }

  guardarInfraestructuraParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/infraestructura`, payload);
  }

  guardarManoObraParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/mano-obra`, payload);
  }

  guardarGobernanzaParam(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/gobernanza`, payload);
  }

  descargarBackupParam(): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/parametrizacion/backup`, { responseType: 'blob' });
  }

  getUsuariosRbac(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/usuarios`);
  }

  guardarRolRbac(payload: { nombre: string; descripcion: string; modulos: string[]; es_nuevo: boolean }): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/usuarios/rol`, payload);
  }

  eliminarRolRbac(nombre: string): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/usuarios/rol/${encodeURIComponent(nombre)}`);
  }

  crearUsuarioParametrizacion(payload: { username: string; nombre_completo: string; email: string; rol: string; sede_codigo?: string; password: string }): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/usuarios`, payload);
  }

  actualizarUsuarioParametrizacion(userId: number, payload: { rol?: string; sede_codigo?: string; activo?: boolean; password?: string }): Observable<any> {
    return this.http.patch<any>(`${this.baseUrl}/parametrizacion/usuarios/${userId}`, payload);
  }

  uploadVariedades(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/variedades/upload`, form);
  }

  actualizarVariedadEspejo(variedadId: number, variedadEspejo: string | null): Observable<any> {
    return this.http.patch<any>(`${this.baseUrl}/parametrizacion/variedades/${variedadId}/espejo`, {
      variedad_espejo: variedadEspejo || null,
    });
  }

  uploadSiembrasHistoricas(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/siembras-historicas/upload`, form).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  uploadPedidoMaster(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/pedido/upload`, form).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  uploadPresupuesto(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/presupuesto/upload`, form).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  downloadDbBackup(): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/parametrizacion/backup/download`, {
      responseType: 'blob',
    });
  }

  restoreDbBackup(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/backup/restore`, form).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  downloadPlantillaOficial(tipo: 'bloques_camas' | 'variedades' | 'siembra_actual' | 'presupuesto'): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/plantillas/${tipo}/download`, {
      responseType: 'blob',
    });
  }

  uploadEstructuraBloques(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/estructura/upload`, form).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  getOnboardingSalud(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/onboarding/salud`);
  }

  getWhatIfOpciones(): Observable<any> {
    return this.cachedGet<any>(`${this.baseUrl}/m03/what-if/opciones`);
  }

  getWhatIfSiembrasActivas(bloque?: string, semanaSiembra?: string): Observable<any> {
    const p = new URLSearchParams();
    if (bloque) p.set('bloque', bloque);
    if (semanaSiembra) p.set('semana_siembra', semanaSiembra);
    const q = p.toString();
    return this.http.get<any>(`${this.baseUrl}/m03/what-if/siembras-activas${q ? '?' + q : ''}`);
  }

  simularWhatIf(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/m03/what-if/simular`, payload);
  }

  getPerAuditoria(limite = 24): Observable<any> {
    return this.cachedGet<any>(`${this.baseUrl}/m03/per-auditoria?limite=${limite}`);
  }

  getCampoManoObra(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/campo/mano-obra`);
  }

  guardarCampoManoObra(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/mano-obra`, payload);
  }

  eliminarCampoManoObra(id: number): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/campo/mano-obra/${id}`);
  }

  getCampoMipe(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/campo/mipe`);
  }

  crearOrdenMipe(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/mipe`, payload);
  }

  actualizarEstadoMipe(id: number, estado: 'PROGRAMADA' | 'APLICADA' | 'CANCELADA'): Observable<any> {
    return this.http.patch<any>(`${this.baseUrl}/campo/mipe/${id}/estado`, { estado });
  }

  getCampoCapturaMovil(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/campo/captura-movil`);
  }

  registrarCapturaMovil(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/captura-movil`, payload);
  }

  getPilotoCiclos(estado = 'Activo', q = '', origen = ''): Observable<any> {
    const p = new URLSearchParams();
    p.set('estado', estado);
    if (q) p.set('q', q);
    if (origen) p.set('origen', origen);
    return this.http.get<any>(`${this.baseUrl}/campo/piloto/ciclos?${p.toString()}`);
  }

  crearPilotoCiclo(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/piloto/ciclos`, payload);
  }

  editarPilotoCiclo(cicloId: number, payload: Record<string, any>): Observable<any> {
    return this.http.patch<any>(`${this.baseUrl}/campo/piloto/ciclos/${cicloId}`, payload);
  }

  finalizarPilotoCiclo(cicloId: number): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/piloto/ciclos/${cicloId}/finalizar`, {});
  }

  eliminarPilotoCiclo(cicloId: number): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/campo/piloto/ciclos/${cicloId}`);
  }

  registrarPilotoCorte(cicloId: number, payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/piloto/ciclos/${cicloId}/cortes`, payload);
  }

  registrarPilotoPerdida(cicloId: number, payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/piloto/ciclos/${cicloId}/perdidas`, payload);
  }

  eliminarPilotoPerdida(cicloId: number, causal: string): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/campo/piloto/ciclos/${cicloId}/perdidas?causal=${encodeURIComponent(causal)}`);
  }

  exportPerAuditoriaExcel(limite = 24): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/m03/per-auditoria/export?limite=${limite}`, {
      responseType: 'blob',
    });
  }

  exportCampoSuiteExcel(modulo: 'movil' | 'mo' | 'mipe'): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/campo/export?modulo=${modulo}`, {
      responseType: 'blob',
    });
  }

  getPlanoVivo(bloque = '', q = '', soloActivas = true): Observable<any> {
    const params = new URLSearchParams();
    if (bloque) params.set('bloque', bloque);
    if (q) params.set('q', q);
    params.set('solo_activas', String(soloActivas));
    return this.http.get<any>(`${this.baseUrl}/campo/plano-vivo?${params.toString()}`);
  }

  crearSiembraPlanoVivo(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/plano-vivo`, payload).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  editarSiembraPlanoVivo(siembraId: number, payload: Record<string, any>): Observable<any> {
    return this.http.patch<any>(`${this.baseUrl}/campo/plano-vivo/${siembraId}`, payload).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  cerrarSiembraPlanoVivo(siembraId: number): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/plano-vivo/${siembraId}/cerrar`, {}).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  getPoscosechaOperativa(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/campo/poscosecha`);
  }

  registrarPoscosechaDiaria(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/poscosecha`, payload);
  }

  exportPoscosechaExcel(): Observable<Blob> {
    return this.http.get(`${this.baseUrl}/campo/poscosecha/export`, {
      responseType: 'blob',
    });
  }

  getMipeCatalogo(q = '', tipo = ''): Observable<any> {
    const p = new URLSearchParams();
    if (q) p.set('q', q);
    if (tipo) p.set('tipo', tipo);
    return this.http.get<any>(`${this.baseUrl}/campo/mipe/catalogo?${p.toString()}`);
  }

  guardarMipeProducto(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/mipe/catalogo`, payload);
  }

  eliminarMipeProducto(id: number): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/campo/mipe/catalogo/${id}`);
  }

  importarMipeCatalogo(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/campo/mipe/catalogo/importar`, form);
  }

  getMipeRotacion(blanco = '', semanaCultivo?: number): Observable<any> {
    const p = new URLSearchParams();
    if (blanco) p.set('blanco', blanco);
    if (semanaCultivo != null) p.set('semana_cultivo', String(semanaCultivo));
    return this.http.get<any>(`${this.baseUrl}/campo/mipe/rotacion?${p.toString()}`);
  }

  importarMipeRotacion(file: File): Observable<any> {
    const form = new FormData();
    form.append('file', file);
    return this.http.post<any>(`${this.baseUrl}/campo/mipe/rotacion/importar`, form);
  }

  sugerirMipeLru(bloque: string, edadSem?: number, blanco = '', fracCheck = ''): Observable<any> {
    const p = new URLSearchParams({ bloque });
    if (edadSem != null) p.set('edad_sem', String(edadSem));
    if (blanco) p.set('blanco', blanco);
    if (fracCheck) p.set('frac_check', fracCheck);
    return this.http.get<any>(`${this.baseUrl}/campo/mipe/sugerir?${p.toString()}`);
  }

  getMipeMonitoreo(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/campo/mipe/monitoreo`);
  }

  registrarMipeMonitoreo(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/mipe/monitoreo`, payload);
  }

  getMipeTanques(): Observable<any> {
    return this.http.get<any>(`${this.baseUrl}/campo/mipe/tanques`);
  }

  crearMipeMezcla(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/campo/mipe/mezcla`, payload);
  }

  getMipeAlmacen(semana = ''): Observable<any> {
    const q = semana ? `?semana=${encodeURIComponent(semana)}` : '';
    return this.http.get<any>(`${this.baseUrl}/campo/mipe/almacen${q}`);
  }

  exportMipeAlmacenExcel(semana = ''): Observable<Blob> {
    const q = semana ? `?semana=${encodeURIComponent(semana)}` : '';
    return this.http.get(`${this.baseUrl}/campo/mipe/almacen/export${q}`, {
      responseType: 'blob',
    });
  }

  getTemporadasFlor(especiePadre = ''): Observable<any> {
    const q = especiePadre ? `?especie_padre=${encodeURIComponent(especiePadre)}` : '';
    return this.http.get<any>(`${this.baseUrl}/parametrizacion/temporadas${q}`);
  }

  guardarTemporadaFlor(payload: Record<string, any>): Observable<any> {
    return this.http.post<any>(`${this.baseUrl}/parametrizacion/temporadas`, payload).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  eliminarTemporadaFlor(id: number): Observable<any> {
    return this.http.delete<any>(`${this.baseUrl}/parametrizacion/temporadas/${id}`).pipe(
      tap(() => this.cache.invalidateAll()),
    );
  }

  exportarExcelTabla(
    filename: string,
    sheetName: string,
    headers: string[],
    rows: unknown[][],
  ): Observable<Blob> {
    return this.http.post(
      `${this.baseUrl}/exportar-excel`,
      { filename, sheet_name: sheetName, headers, rows },
      { responseType: 'blob' },
    );
  }
}

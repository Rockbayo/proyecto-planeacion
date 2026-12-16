import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, of, switchMap, tap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { M01DashboardResponse } from '../../core/models/sop.model';
import { crispTooltip, fmtDec1, fmtInt, fmtPct, fmtSem, fmtSignedInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';

@Component({
  selector: 'app-dashboard-sop',
  standalone: true,
  imports: [
    FormsModule,
    NgxEchartsDirective,
    KpiCardComponent,
  ],
  template: `
    @if (data(); as d) {
      <!-- 4 Tarjetas KPI Gerenciales (Presupuesto + Plan + Productividad + Ocupación) -->
      <div class="apex-kpi-grid">
        @if (d.kpis.tiene_presupuesto) {
          <app-kpi-card
            label="Oferta vs Presupuesto"
            [value]="fmtPct(kpisFiltrados().cumplPresup)"
            [delta]="fmtSignedInt(kpisFiltrados().brechaPresup) + ' tallos'"
            [subtitle]="'Meta: ' + fmtInt(kpisFiltrados().presupTotal)"
            icon="✿"
            accent="#f59e0b"
            [status]="kpisFiltrados().cumplPresup >= 95 ? 'optimal' : 'warning'" />
          <app-kpi-card
            label="Plan Comercial vs Presupuesto"
            [value]="fmtPct(kpisFiltrados().cumplPlanPresup)"
            [delta]="fmtSignedInt(kpisFiltrados().brechaPlanPresup) + ' tallos'"
            [subtitle]="'Plan: ' + fmtInt(kpisFiltrados().planPresup)"
            icon="⇄"
            accent="#14b8a6"
            [status]="kpisFiltrados().brechaPlanPresup >= 0 ? 'optimal' : 'warning'" />
          <app-kpi-card
            label="Productividad Semanal"
            [value]="fmtDec1(kpisFiltrados().prodReal) + ' tll/m²'"
            [delta]="'Meta: ' + fmtDec1(kpisFiltrados().prodPresup) + ' tll/m²'"
            subtitle="promedio por m² productivo"
            icon="◈"
            accent="#10b981"
            [status]="kpisFiltrados().prodReal >= kpisFiltrados().prodPresup ? 'optimal' : 'warning'" />
        } @else {
          <app-kpi-card
            label="Oferta vs Demanda Plan"
            [value]="fmtInt(d.kpis.oferta_total)"
            [delta]="fmtInt(d.kpis.plan_maestro_total)"
            subtitle="tallos plan maestro"
            icon="✿"
            accent="#10b981"
            status="optimal" />
          <app-kpi-card
            label="Cumplimiento Plan S&amp;OP"
            [value]="fmtPct(d.kpis.cobertura_pct)"
            [delta]="fmtSignedInt(d.kpis.brecha_neta) + ' tallos'"
            subtitle="brecha neta"
            icon="⇄"
            accent="#14b8a6"
            [status]="d.kpis.brecha_neta >= 0 ? 'optimal' : 'critical'" />
          <app-kpi-card
            label="Esquejes en Enraizamiento"
            [value]="fmtInt(d.kpis.enraizamiento_3w.esquejes)"
            [delta]="fmtDec1(d.kpis.enraizamiento_3w.camas) + ' camas'"
            subtitle="últimas 3 sem · sin sembrar"
            icon="◉"
            accent="#f59e0b"
            status="warning" />
        }
        <app-kpi-card
          label="Ocupación en Suelo"
          [value]="fmtPct(d.kpis.ocupacion_camas.ocupacion_pct)"
          [delta]="fmtDec1(d.kpis.ocupacion_camas.camas_fisicas_ocupadas) + ' camas'"
          [subtitle]="'de ' + fmtInt(d.kpis.ocupacion_camas.capacidad_camas)"
          icon="▦"
          accent="#3b82f6"
          status="optimal" />
      </div>

      <!-- Cinta Agroclimática Completa -->
      <div class="apex-card clima-strip">
        <div class="cl-item">
          <span class="cl-lbl">Estación</span>
          <strong>{{ d.clima.municipio_ciudad || 'Sede Principal' }} ({{ d.clima.semana_iso }})</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">GDD Semanal</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.gdd_semanal) }} °C·d</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Radiación</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.radiacion_prom_mj) }} MJ/m²</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Lluvia / Humedad</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.lluvia_semanal_mm) }} mm · {{ fmtInt(d.clima.humedad_prom_pct) }}%</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Temp. Máx / Mín</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.temp_max_c ?? 22.8) }} °C / {{ fmtDec1(d.clima.temp_min_c ?? 7.8) }} °C</strong>
        </div>
        @if (d.per4_actual; as p4) {
          <div class="cl-item cl-per4" [title]="p4.ultimo_objetivo ? 'Último PER4 congelado: para ' + p4.ultimo_objetivo + ' se proyectaron ' + fmtInt(p4.ultimo_tallos) + ' tallos (corte ' + p4.ultimo_corte + ')' : ''">
            <span class="cl-lbl">PER4 Sem. Actual ({{ p4.semana_objetivo }})</span>
            <strong class="tabular-nums">
              @if (p4.tallos !== null && p4.tallos !== undefined) {
                {{ fmtInt(p4.tallos) }} tallos <small style="color: var(--apex-muted-fg); font-weight: 400;">(fijado en {{ p4.semana_corte }})</small>
              } @else {
                <span style="color: var(--apex-muted-fg); font-weight: 500;">Sin foto de hace 4 sem.</span>
              }
            </strong>
          </div>
        }
      </div>

        <!-- Grid asimétrico -->
        <div class="sop-split-grid">
          <!-- Columna Izquierda: Proyección S&OP Consolidada + Variance Pins + Footer -->
          <div class="apex-card consolidated-card">
            <div class="card-head-row">
              <div>
                <h3>Desempeño Ejecutivo vs. Presupuesto y Temporadas</h3>
                <p>Oferta proyectada frente a Plan Comercial y Presupuesto ({{ vista() === 'semanal' ? serieFiltrada().length + ' semanas' : 'Mensual Ene–Dic' }})</p>
              </div>
              <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
                @if (aniosDisponibles().length > 1) {
                  <select class="apex-select" [ngModel]="anioFiltro()" (ngModelChange)="onAnioChange($event)" title="Filtrar por año">
                    <option value="">Todos los años</option>
                    @for (y of aniosDisponibles(); track y) { <option [value]="y">{{ y }}</option> }
                  </select>
                }
                @if (temporadasDisponibles().length > 0) {
                  <select class="apex-select" [ngModel]="tempFiltro()" (ngModelChange)="tempFiltro.set($event)" title="Filtrar por temporada">
                    <option value="">Todas las temporadas</option>
                    @for (t of temporadasDisponibles(); track t) { <option [value]="t">{{ t }}</option> }
                  </select>
                }
                @if (d.kpis.tiene_presupuesto) {
                  <div class="apex-segmented">
                    <button type="button" [class.active]="vista() === 'semanal'" (click)="vista.set('semanal')">Semanal</button>
                    <button type="button" [class.active]="vista() === 'mensual'" (click)="vista.set('mensual')">Mensual</button>
                  </div>
                }
                <div class="apex-segmented">
                  <button type="button" [class.active]="horizonte() === 14" (click)="cargar(14)">PER13 + Actual</button>
                  <button type="button" [class.active]="horizonte() >= 52" (click)="cargar(52)">52 Sem</button>
                </div>
              </div>
            </div>

            <div echarts [options]="tramosChart()" [initOpts]="chartInitOpts" [autoResize]="true" class="main-chart"></div>

            <div class="overview-footer">
              <div class="ov-stat">
                <span class="ov-lbl">PROMEDIO SEMANAL</span>
                <strong class="tabular-nums">{{ fmtInt(promedioSemanal()) }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANA PICO</span>
                <strong class="tabular-nums">{{ semanaPico() }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANA MÍNIMA</span>
                <strong class="tabular-nums">{{ semanaMinima() }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANAS ≥95% COB.</span>
                <strong class="tabular-nums pos">{{ semanasEnMeta() }}</strong>
              </div>
            </div>
          </div>

          <!-- Columna Derecha: Donut (Mix por Tipo) + Progress Goals (Corto Plazo W+1..W+4) -->
          <div class="side-stack">
            <div class="apex-card side-card">
              <div class="side-head">
                <h3>Balance y Mix por Tipo</h3>
                <p>Participación sobre oferta proyectada</p>
              </div>
              <div class="donut-wrap">
                <div echarts [options]="donutChart()" [initOpts]="chartInitOpts" [autoResize]="true" class="donut-chart"></div>
                <div class="donut-legend">
                  @for (m of mixFiltrado(); track m.tipo_flor) {
                    <div class="leg-row">
                      <div class="leg-top">
                        <span class="leg-left">
                          <i class="leg-dot" [style.background]="colorFlor(m.tipo_flor)"></i>
                          {{ m.tipo_flor }}
                        </span>
                      </div>
                      <div class="leg-sub tabular-nums">
                        <span>{{ (m.tallos / 1e6).toFixed(2) }}M</span>
                        <span class="leg-sep">·</span>
                        <span [class.pos]="(m.cumplimiento_pct || 0) >= 95" [class.neg]="(m.cumplimiento_pct || 0) < 95">
                          {{ fmtInt(m.cumplimiento_pct || 0) }}% plan
                        </span>
                      </div>
                    </div>
                  }
                </div>
              </div>
            </div>

            @if (d.kpis.tiene_presupuesto && (d.resumen_holidays?.length || 0) > 0) {
              <div class="apex-card side-card">
                <div class="side-head">
                  <h3>Cumplimiento por Temporada (Holiday)</h3>
                  <p>Oferta S&amp;OP vs Presupuesto oficial (Unids Semana)</p>
                </div>
                <div class="goals-list">
                  @for (h of holidaysFiltrados(); track h.holiday) {
                    <div class="goal-item">
                      <div class="goal-top">
                        <strong>{{ h.holiday }} <small style="color:var(--apex-muted-fg); font-weight:400;">({{ h.semanas }} sem.)</small></strong>
                        <span class="tabular-nums" [class.neg]="h.brecha_presup < 0" [class.pos]="h.brecha_presup >= 0">
                          {{ fmtPct(h.cumplimiento_presup_pct) }} · {{ fmtSignedInt(h.brecha_presup) }}
                        </span>
                      </div>
                      <div class="dual-bars">
                        <div class="bar-row">
                          <span class="bar-lbl">Oferta</span>
                          <div class="goal-track">
                            <div class="goal-fill" [style.width.%]="barPct(h.oferta_tallos, maxHoliday())" [style.background]="colorHoliday(h.holiday)"></div>
                          </div>
                          <span class="bar-val tabular-nums">{{ fmtInt(h.oferta_tallos) }}</span>
                        </div>
                        <div class="bar-row">
                          <span class="bar-lbl">Presup.</span>
                          <div class="goal-track">
                            <div class="goal-fill demand-fill" [style.width.%]="barPct(h.presupuesto_tallos, maxHoliday())"></div>
                          </div>
                          <span class="bar-val tabular-nums">{{ fmtInt(h.presupuesto_tallos) }}</span>
                        </div>
                      </div>
                    </div>
                  }
                </div>
              </div>
            } @else {
              <div class="apex-card side-card">
                <div class="side-head">
                  <h3>Cobertura Corto Plazo (W+1 a W+4)</h3>
                  <p>Oferta vs Demanda por tipo de flor (4 semanas)</p>
                </div>
                <div class="goals-list">
                  @for (r of d.cobertura_4w; track r.tipo_flor) {
                    <div class="goal-item">
                      <div class="goal-top">
                        <strong>{{ r.tipo_flor }}</strong>
                        <span class="tabular-nums" [class.neg]="r.brecha_tallos < 0" [class.pos]="r.brecha_tallos >= 0">
                          {{ fmtPct(r.cobertura_pct) }} · {{ fmtSignedInt(r.brecha_tallos) }}
                        </span>
                      </div>
                      <div class="dual-bars">
                        <div class="bar-row">
                          <span class="bar-lbl">Oferta</span>
                          <div class="goal-track">
                            <div class="goal-fill" [style.width.%]="barPct(r.oferta_tallos || 0, max4w())" [style.background]="colorFlor(r.tipo_flor)"></div>
                          </div>
                          <span class="bar-val tabular-nums">{{ fmtInt(r.oferta_tallos || 0) }}</span>
                        </div>
                        <div class="bar-row">
                          <span class="bar-lbl">Demanda</span>
                          <div class="goal-track">
                            <div class="goal-fill demand-fill" [style.width.%]="barPct(r.plan_tallos || 0, max4w())"></div>
                          </div>
                          <span class="bar-val tabular-nums">{{ fmtInt(r.plan_tallos || 0) }}</span>
                        </div>
                      </div>
                    </div>
                  }
                </div>
              </div>
            }
          </div>
        </div>
    } @else {
      <div class="apex-card loading-box">Cargando Dashboard Ejecutivo S&amp;OP...</div>
    }
  `,
  styles: [`
    :host {
      display: flex;
      flex-direction: column;
      flex: 1 1 0;
      min-height: 0;
      height: calc(100dvh - 64px);
      max-height: calc(100dvh - 64px);
      overflow: hidden;
    }
    .clima-strip {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 6px 14px;
      flex-wrap: wrap;
      margin-bottom: 8px;
    }
    .cl-item {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
      .cl-lbl { font-size: 10.5px; color: var(--apex-muted-fg); text-transform: uppercase; font-weight: 600; }
    }

    .sop-split-grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 400px;
      gap: 12px;
      align-items: stretch;
      flex: 1;
      min-height: 0;
      overflow: hidden;
      @media (max-width: 1200px) {
        grid-template-columns: 1fr;
      }
    }

    .consolidated-card {
      padding: 12px 16px 10px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-height: 0;
      overflow: hidden;
    }
    .card-head-row {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      h3 { margin: 0; font-size: 14.5px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); }
    }
    .main-chart { width: 100%; flex: 1; min-height: 205px; }

    .overview-footer {
      margin-top: auto;
      padding-top: 8px;
      border-top: 1px solid var(--apex-border);
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
    }
    .ov-stat {
      display: flex;
      flex-direction: column;
      gap: 1px;
      .ov-lbl { font-size: 10px; font-weight: 600; color: var(--apex-muted-fg); letter-spacing: 0.04em; }
      strong { font-size: 15px; font-weight: 700; }
      .pos { color: var(--ibcs-optimal); }
    }

    .side-stack {
      display: flex;
      flex-direction: column;
      gap: 10px;
      min-height: 0;
      overflow: hidden;
    }
    .side-card {
      padding: 10px 14px;
      flex: 1;
      min-height: 0;
      overflow: hidden;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      gap: 8px;
    }
    .side-head {
      h3 { margin: 0; font-size: 14px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); }
    }

    .donut-wrap {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 6px;
    }
    .donut-chart { width: 100%; flex: 1; min-height: 145px; }
    .donut-legend {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      padding-top: 6px;
      border-top: 1px solid var(--apex-border);
    }
    .leg-row {
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      gap: 2px;
      font-size: 12px;
    }
    .leg-top {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }
    .leg-sub {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      font-size: 10.5px;
      color: var(--apex-muted-fg);
      white-space: nowrap;
    }
    .leg-sep { opacity: 0.5; }
    .leg-left { display: inline-flex; align-items: center; gap: 8px; color: var(--apex-fg); font-weight: 500; }
    .leg-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex-shrink: 0; }

    .goals-list { flex: 1; min-height: 0; overflow-y: auto; padding-right: 4px; display: flex; flex-direction: column; justify-content: flex-start; gap: 7px; }
    .goal-item { display: flex; flex-direction: column; gap: 5px; }
    .goal-top { display: flex; justify-content: space-between; font-size: 12.5px; }
    .dual-bars { display: flex; flex-direction: column; gap: 4px; }
    .bar-row {
      display: grid;
      grid-template-columns: 54px 1fr 56px;
      align-items: center;
      gap: 8px;
    }
    .bar-lbl { font-size: 11px; color: var(--apex-muted-fg); }
    .bar-val { font-size: 11px; text-align: right; color: var(--apex-fg); }
    .goal-track {
      height: 8px;
      border-radius: 999px;
      background: var(--apex-muted);
      overflow: hidden;
    }
    .goal-fill { height: 100%; border-radius: 999px; }
    .demand-fill { background: var(--apex-muted-fg); opacity: 0.7; }
    .neg { color: var(--ibcs-critical); font-weight: 600; }
    .pos { color: var(--ibcs-optimal); font-weight: 600; }

    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
  `]
})
export class DashboardSopComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly load$ = new Subject<number>();
  private readonly cache = new Map<number, M01DashboardResponse>();

  readonly horizonte = signal(52);
  readonly vista = signal<'semanal' | 'mensual'>('semanal');
  readonly anioFiltro = signal('');
  readonly tempFiltro = signal('');
  readonly chartInitOpts = { renderer: 'svg' as const };
  readonly data = signal<M01DashboardResponse | null>(null);

  constructor() {
    this.load$
      .pipe(
        switchMap((h) => {
          const cached = this.cache.get(h);
          if (cached) return of(cached);
          return this.api.getM01Dashboard(h).pipe(tap((res) => this.cache.set(h, res)));
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => this.data.set(res));
  }

  colorFlor(flor: string): string {
    const f = flor.toLowerCase();
    if (f.includes('daisy')) return '#f59e0b';
    if (f.includes('cushion')) return this.api.darkMode() ? '#60a5fa' : '#1c2541';
    if (f.includes('novelty')) return '#f97316';
    return '#64748b';
  }

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtSignedInt = fmtSignedInt;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly max4w = computed(() => {
    const d = this.data();
    if (!d || !d.cobertura_4w.length) return 1;
    return Math.max(...d.cobertura_4w.map(r => Math.max(r.oferta_tallos || 0, r.plan_tallos || 0)), 1);
  });

  readonly maxHoliday = computed(() => {
    const hols = this.data()?.resumen_holidays || [];
    if (!hols.length) return 1;
    return Math.max(...hols.map(h => Math.max(h.oferta_tallos || 0, h.presupuesto_tallos || 0)), 1);
  });

  colorHoliday(h: string): string {
    const k = h.toLowerCase();
    if (k.includes('valent')) return '#f43f5e';
    if (k.includes('madr')) return '#ec4899';
    if (k.includes('sum')) return '#06b6d4';
    if (k.includes('fall')) return '#d97706';
    if (k.includes('navid')) return '#10b981';
    return '#3b82f6';
  }

  barPct(val: number, maxVal: number): number {
    return Math.min(100, Math.max(2, (val * 100) / (maxVal || 1)));
  }

  readonly holidaysFiltrados = computed(() => {
    const d = this.data();
    if (!d) return [];
    const af = this.anioFiltro();
    const tf = this.tempFiltro();
    if (!af) {
      const hols = d.resumen_holidays || [];
      return tf ? hols.filter(h => h.holiday === tf) : hols;
    }
    const order = ['San Valentín', 'Madres', 'Summer', 'Fall', 'Navidad', 'Regular'];
    const acc = new Map<string, { holiday: string; semanas: number; oferta_tallos: number; plan_tallos: number; presupuesto_tallos: number }>();
    for (const r of this.serieFiltrada()) {
      if ((r.presupuesto || 0) <= 0) continue;
      const h = r.holiday || 'Regular';
      if (!acc.has(h)) acc.set(h, { holiday: h, semanas: 0, oferta_tallos: 0, plan_tallos: 0, presupuesto_tallos: 0 });
      const cur = acc.get(h)!;
      cur.semanas += 1;
      cur.oferta_tallos += r.oferta_total || 0;
      cur.plan_tallos += r.plan_maestro || 0;
      cur.presupuesto_tallos += r.presupuesto || 0;
    }
    return Array.from(acc.values())
      .sort((a, b) => (order.indexOf(a.holiday) === -1 ? 99 : order.indexOf(a.holiday)) - (order.indexOf(b.holiday) === -1 ? 99 : order.indexOf(b.holiday)))
      .map(x => ({
        ...x,
        brecha_presup: Math.round(x.oferta_tallos - x.presupuesto_tallos),
        cumplimiento_presup_pct: x.presupuesto_tallos > 0 ? Math.round((x.oferta_tallos * 1000) / x.presupuesto_tallos) / 10 : 0,
      }));
  });

  readonly mixFiltrado = computed(() => {
    const d = this.data();
    if (!d) return [];
    const af = this.anioFiltro();
    const tf = this.tempFiltro();
    if (!af && !tf) return d.mix_flores || [];
    const rows = this.serieFiltrada();
    const defs = [
      { tipo_flor: 'Daisy', ofKey: 'oferta_daisy', plKey: 'plan_daisy' },
      { tipo_flor: 'Cushion', ofKey: 'oferta_cushion', plKey: 'plan_cushion' },
      { tipo_flor: 'Novelty', ofKey: 'oferta_novelty', plKey: 'plan_novelty' },
    ];
    const items = defs.map(df => {
      const tallos = rows.reduce((s, r: any) => s + Number(r[df.ofKey] || 0), 0);
      const plan_tallos = rows.reduce((s, r: any) => s + Number(r[df.plKey] || 0), 0);
      return { tipo_flor: df.tipo_flor, tallos, plan_tallos };
    });
    const tot = items.reduce((s, x) => s + x.tallos, 0) || 1;
    return items
      .map(x => ({
        ...x,
        participacion_pct: Math.round((x.tallos * 1000) / tot) / 10,
        cumplimiento_pct: x.plan_tallos > 0 ? Math.round((x.tallos * 100) / x.plan_tallos) : 100,
      }))
      .sort((a, b) => b.tallos - a.tallos);
  });

  readonly mensualFiltrado = computed(() => {
    const d = this.data();
    if (!d) return [];
    const af = this.anioFiltro();
    const tf = this.tempFiltro();
    if (!af && !tf) return d.resumen_mensual || [];
    const mesesOrd = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];
    const acc = new Map<string, { mes: string; oferta_total: number; plan_maestro: number; presupuesto: number }>();
    for (const r of this.serieFiltrada()) {
      const m = r.mes || '';
      if (!m) continue;
      if (!acc.has(m)) acc.set(m, { mes: m, oferta_total: 0, plan_maestro: 0, presupuesto: 0 });
      const cur = acc.get(m)!;
      cur.oferta_total += r.oferta_total || 0;
      cur.plan_maestro += r.plan_maestro || 0;
      cur.presupuesto += r.presupuesto || 0;
    }
    return mesesOrd.filter(m => acc.has(m)).map(m => acc.get(m)!);
  });

  readonly aniosDisponibles = computed(() => {
    const rows = this.data()?.serie_semanal || [];
    return Array.from(new Set(rows.map(r => String(r.semana_num || '').slice(0, 4)).filter(y => y.length === 4))).sort();
  });

  readonly temporadasDisponibles = computed(() => {
    const hols = this.data()?.resumen_holidays || [];
    if (hols.length) return hols.map(h => h.holiday);
    const rows = this.data()?.serie_semanal || [];
    return Array.from(new Set(rows.map(r => String(r.holiday || '')).filter(Boolean)));
  });

  readonly serieFiltrada = computed(() => {
    const rows = this.data()?.serie_semanal || [];
    const af = this.anioFiltro();
    const tf = this.tempFiltro();
    return rows.filter(r =>
      (!af || String(r.semana_num || '').startsWith(af)) &&
      (!tf || (r.holiday || 'Regular') === tf)
    );
  });

  readonly kpisFiltrados = computed(() => {
    const d = this.data();
    const af = this.anioFiltro();
    const tf = this.tempFiltro();
    if (!d) {
      return { cumplPresup: 0, brechaPresup: 0, presupTotal: 0, cumplPlanPresup: 0, brechaPlanPresup: 0, planPresup: 0, prodReal: 0, prodPresup: 0 };
    }
    if (!af && !tf) {
      return {
        cumplPresup: d.kpis.cumplimiento_presupuesto_pct || 0,
        brechaPresup: d.kpis.brecha_vs_presupuesto || 0,
        presupTotal: d.kpis.presupuesto_total || 0,
        cumplPlanPresup: d.kpis.cumplimiento_plan_vs_presup_pct || 0,
        brechaPlanPresup: d.kpis.brecha_plan_vs_presupuesto || 0,
        planPresup: d.kpis.plan_en_presupuesto || 0,
        prodReal: d.kpis.productividad_m2_real || 0,
        prodPresup: d.kpis.productividad_m2_presup || 0,
      };
    }
    const rows = this.serieFiltrada().filter(x => (x.presupuesto || 0) > 0);
    const presupTotal = rows.reduce((s, x) => s + (x.presupuesto || 0), 0);
    const ofertaTotal = rows.reduce((s, x) => s + (x.oferta_total || 0), 0);
    const planPresup = rows.reduce((s, x) => s + (x.plan_maestro || 0), 0);
    const prodReal = rows.length
      ? rows.reduce((s, x: any) => s + ((x.oferta_total || 0) / Math.max(1, Number(x.area_productiva_m2 || 61878))), 0) / rows.length
      : 0;
    const prodPresup = rows.length
      ? rows.reduce((s, x: any) => s + Number(x.unids_m2p || 0), 0) / rows.length
      : 0;
    return {
      cumplPresup: presupTotal > 0 ? Math.round((ofertaTotal * 1000) / presupTotal) / 10 : 0,
      brechaPresup: Math.round(ofertaTotal - presupTotal),
      presupTotal: Math.round(presupTotal),
      cumplPlanPresup: presupTotal > 0 ? Math.round((planPresup * 1000) / presupTotal) / 10 : 0,
      brechaPlanPresup: Math.round(planPresup - presupTotal),
      planPresup: Math.round(planPresup),
      prodReal: Math.round(prodReal * 100) / 100,
      prodPresup: Math.round(prodPresup * 100) / 100,
    };
  });

  readonly promedioSemanal = computed(() => {
    const rows = this.serieFiltrada();
    if (!rows.length) return 0;
    return rows.reduce((s, r) => s + (r.oferta_total || 0), 0) / rows.length;
  });

  readonly semanaPico = computed(() => {
    const rows = this.serieFiltrada();
    if (!rows.length) return '-';
    const p = rows.reduce((a, b) => (b.oferta_total > a.oferta_total ? b : a));
    return `${p.semana} (${Math.round(p.oferta_total / 1000)}k)`;
  });

  readonly semanaMinima = computed(() => {
    const rows = this.serieFiltrada();
    if (!rows.length) return '-';
    const m = rows.reduce((a, b) => (b.oferta_total < a.oferta_total ? b : a));
    return `${m.semana} (${Math.round(m.oferta_total / 1000)}k)`;
  });

  readonly semanasEnMeta = computed(() => {
    const rows = this.serieFiltrada();
    if (!rows.length) return '0 / 0';
    const ok = rows.filter(x => x.cobertura_pct >= 95).length;
    return `${ok} / ${rows.length}`;
  });

  readonly tramosChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    if (!d) return {};
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';

    if (this.vista() === 'mensual' && this.mensualFiltrado().length > 0) {
      const m = this.mensualFiltrado();
      const maxM = Math.max(...m.map(x => Math.max(x.oferta_total, x.plan_maestro, x.presupuesto)), 1);
      const yMaxM = Math.ceil((maxM * 1.12) / 100000) * 100000;
      return {
        tooltip: crispTooltip(dark, 'axis'),
        legend: { top: 0, left: 0, data: ['Oferta S&OP', 'Plan Maestro', 'Presupuesto'], textStyle: { color: axisClr, fontSize: 11 } },
        grid: { left: 58, right: 16, top: 38, bottom: 28 },
        xAxis: { type: 'category', data: m.map(x => x.mes), axisLabel: { color: axisClr, fontSize: 11 }, axisLine: { lineStyle: { color: gridClr } } },
        yAxis: { type: 'value', max: yMaxM, axisLabel: { color: axisClr, fontSize: 10 }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
        series: [
          { name: 'Oferta S&OP', type: 'bar', itemStyle: { color: '#3b82f6', borderRadius: [3, 3, 0, 0] }, data: m.map(x => x.oferta_total) },
          { name: 'Plan Maestro', type: 'line', smooth: true, symbol: 'circle', symbolSize: 5, lineStyle: { color: dark ? '#f8fafc' : '#0f172a', width: 2, type: 'dashed' }, itemStyle: { color: dark ? '#f8fafc' : '#0f172a' }, data: m.map(x => x.plan_maestro) },
          { name: 'Presupuesto', type: 'line', smooth: true, symbol: 'diamond', symbolSize: 6, lineStyle: { color: '#f59e0b', width: 2.5 }, itemStyle: { color: '#f59e0b' }, data: m.map(x => x.presupuesto) },
        ],
      };
    }

    const s = this.serieFiltrada();
    const yrIdx = s.findIndex((x, i) => i > 0 && x.semana_num.slice(0, 4) !== s[i - 1].semana_num.slice(0, 4));
    const yrMark = yrIdx > 0 ? [{
      xAxis: yrIdx,
      label: { formatter: s[yrIdx].semana_num.slice(0, 4), color: axisClr, fontSize: 10.5, fontWeight: 700, position: 'insideEndTop' as const },
      lineStyle: { color: axisClr, type: 'dashed' as const, width: 1.5 },
    }] : [];

    // Franjas de temporadas configuradas (excluye Regular / Everyday)
    const holidayAreas: any[] = [];
    let hStart = -1;
    let hCurr = '';
    for (let i = 0; i <= s.length; i++) {
      const hName = i < s.length ? String(s[i].holiday || 'Regular') : 'Regular';
      const isHol = Boolean(hName) && hName.toLowerCase() !== 'regular' && hName.toLowerCase() !== 'everyday';
      if (isHol && hName === hCurr) continue;
      if (hStart >= 0 && hCurr) {
        const clr = this.colorHoliday(hCurr);
        holidayAreas.push([
          {
            name: hCurr,
            xAxis: hStart,
            itemStyle: { color: `${clr}22`, borderColor: `${clr}55`, borderWidth: 1 },
            label: { show: true, position: 'insideTop', color: clr, fontSize: 10, fontWeight: 700, distance: 4 },
          },
          { xAxis: i - 1 },
        ]);
      }
      if (isHol) {
        hStart = i;
        hCurr = hName;
      } else {
        hStart = -1;
        hCurr = '';
      }
    }

    const peakIndices = new Set<number>();
    const sortedByVal = s.map((x, i) => ({ v: x.oferta_total, i })).sort((a, b) => b.v - a.v);
    for (const item of sortedByVal) {
      if (Array.from(peakIndices).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIndices.add(item.i);
        if (peakIndices.size === 3) break;
      }
    }
    const minIdx = s.reduce((best, x, i) => (x.oferta_total < s[best].oferta_total ? i : best), 0);
    const maxVal = Math.max(...s.map(x => Math.max(x.oferta_total || 0, x.plan_maestro || 0, x.presupuesto || 0)), 1);
    const yMax = Math.ceil((maxVal * 1.18) / 50000) * 50000;
    const hasPres = Boolean(d.kpis.tiene_presupuesto);
    const legendData = ['Oferta Proyectada', 'Plan Comercial'];
    if (hasPres) legendData.push('Presupuesto');
    return {
      tooltip: {
        ...crispTooltip(dark, 'axis'),
        formatter: (params: any) => {
          const items = (Array.isArray(params) ? params : [params]).filter((p: any) => p.seriesName !== '_labels');
          if (!items.length) return '';
          const idx = items[0].dataIndex;
          const hol = s[idx]?.holiday && s[idx].holiday !== 'Everyday' ? ` · <b>${s[idx].holiday}</b>` : '';
          const lines = [`<div style="font-weight:700;margin-bottom:4px;">${items[0].axisValue}${hol}</div>`];
          for (const it of items) {
            lines.push(`<div>${it.marker} ${it.seriesName}: <b>${fmtInt(Number(it.value || 0))}</b></div>`);
          }
          return lines.join('');
        },
      },
      legend: { top: 0, left: 0, data: legendData, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 52, right: 14, top: 40, bottom: 26 },
      xAxis: {
        type: 'category',
        data: s.map(x => fmtSem(x.semana_num)),
        axisLabel: { color: axisClr, fontSize: s.length > 20 ? 8.5 : 10, interval: 0, rotate: s.length > 20 ? 45 : 0 },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: { type: 'value', max: yMax, axisLabel: { color: axisClr, fontSize: 10 }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'Oferta Proyectada',
          type: 'bar',
          itemStyle: { color: '#3b82f6', borderRadius: [3, 3, 0, 0] },
          data: s.map(x => x.oferta_total),
          markLine: { symbol: 'none', silent: true, data: yrMark },
          markArea: { silent: true, data: holidayAreas },
        },
        {
          name: 'Plan Comercial',
          type: 'line',
          smooth: true,
          symbol: 'none',
          lineStyle: { color: dark ? '#f8fafc' : '#0f172a', width: 2, type: 'dashed' },
          itemStyle: { color: dark ? '#f8fafc' : '#0f172a' },
          data: s.map(x => x.plan_maestro),
        },
        ...(hasPres ? [{
          name: 'Presupuesto',
          type: 'line' as const,
          smooth: true,
          symbol: 'none',
          lineStyle: { color: '#f59e0b', width: 2.4 },
          itemStyle: { color: '#f59e0b' },
          data: s.map(x => x.presupuesto || 0),
        }] : []),
        {
          name: '_labels',
          type: 'line',
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIndices.has(p.dataIndex) || p.dataIndex === minIdx ? 5 : 0),
          itemStyle: { color: dark ? '#e2e8f0' : '#0f172a' },
          lineStyle: { width: 0, opacity: 0 },
          silent: true,
          z: 10,
          label: {
            show: true,
            position: 'top',
            distance: 6,
            fontSize: 10,
            fontWeight: 600,
            color: dark ? '#e2e8f0' : '#0f172a',
            formatter: (p: any) => {
              const v = Number(p.value || 0);
              if (peakIndices.has(p.dataIndex)) return `${Math.round(v / 1000)}k`;
              if (p.dataIndex === minIdx) return `Mín ${Math.round(v / 1000)}k`;
              return '';
            },
          },
          data: s.map(x => x.oferta_total),
        },
      ],
    };
  });

  readonly donutChart = computed<EChartsOption>(() => {
    const d = this.data();
    const mix = this.mixFiltrado();
    const dark = this.api.darkMode();
    if (!d || !mix.length) return {};
    const totTallos = mix.reduce((s, m) => s + (m.tallos || 0), 0);
    const totalM = (totTallos / 1e6).toFixed(2) + 'M';
    const fg = dark ? '#f8fafc' : '#0f172a';
    const subClr = dark ? '#8b94a3' : '#64748b';
    return {
      tooltip: {
        ...crispTooltip(dark, 'item'),
        formatter: (p: any) => `${p.name}: <b>${fmtInt(Number(p.value || 0))}</b> (${Number(p.percent || 0).toFixed(1).replace('.', ',')}%)`,
      },
      series: [
        {
          type: 'pie',
          radius: ['0%', '42%'],
          center: ['50%', '50%'],
          silent: true,
          itemStyle: { color: 'transparent' },
          label: {
            show: true,
            position: 'center',
            formatter: `{val|${totalM}}\n{sub|Tallos}`,
            rich: {
              val: { fontSize: 15, fontWeight: 700, color: fg, lineHeight: 19 },
              sub: { fontSize: 10, color: subClr },
            },
          },
          data: [{ value: 1 }],
        },
        {
          type: 'pie',
          radius: ['44%', '66%'],
          center: ['50%', '50%'],
          padAngle: 2,
          avoidLabelOverlap: true,
          label: {
            show: true,
            position: 'outside',
            fontSize: 11,
            fontWeight: 700,
            color: fg,
            formatter: (p: any) => `${Number(p.percent || 0).toFixed(1).replace('.', ',')}%`,
          },
          labelLine: { show: true, length: 8, length2: 8 },
          data: mix.map((m) => ({
            name: m.tipo_flor,
            value: m.tallos,
            itemStyle: { color: this.colorFlor(m.tipo_flor) },
          })),
        },
      ],
    };
  });

  ngOnInit(): void {
    this.cargar(52);
  }

  onAnioChange(y: string): void {
    this.anioFiltro.set(y);
    if (y && this.horizonte() < 55) {
      this.cargar(55);
    } else if (!y && this.horizonte() === 55) {
      this.cargar(52);
    }
  }

  cargar(h: number): void {
    this.horizonte.set(h);
    this.load$.next(h);
  }
}

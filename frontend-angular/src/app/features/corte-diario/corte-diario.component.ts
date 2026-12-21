import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { chartTheme, crispTooltip, fmtDec1, fmtInt, fmtPct, fmtSem } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';

@Component({
  selector: 'app-corte-diario',
  standalone: true,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent],
  template: `
    @if (data(); as d) {
      <div class="apex-kpi-grid">
        <app-kpi-card
          label="Volumen Semanal"
          [value]="fmtInt(d.kpis.tot_vol_sem) + ' tallos'"
          [delta]="'Semana ' + d.semana_target"
          [subtitle]="fmtInt(d.kpis.num_vars_act || 0) + ' variedades con cosecha activa'"
          icon="✿"
          accent="#10b981"
          status="optimal" />
        <app-kpi-card
          label="Ritmo Promedio Diario"
          [value]="'~' + fmtInt(d.kpis.ritmo_prom || 0) + ' /día'"
          [delta]="fmtInt(d.kpis.dias_con_actividad || 0) + ' días de corte'"
          subtitle="Exigencia media para personal de campo"
          icon="▦"
          accent="#3b82f6"
          status="optimal" />
        <app-kpi-card
          label="Día Pico de Cosecha"
          [value]="(d.kpis.dia_pico || 'Lunes') + ' (' + fmtInt(d.kpis.vol_pico || 0) + ')'"
          [delta]="fmtDec1(d.kpis.pct_pico || 0) + '% semanal'"
          subtitle="Máxima concentración de labor"
          icon="◈"
          accent="#f59e0b"
          status="warning" />
        <app-kpi-card
          label="Capacidad y Jornada"
          [value]="fmtDec1(d.kpis.total_horas || 0) + ' horas'"
          [delta]="d.kpis.lbl_jornada || 'Jornada Estándar'"
          [subtitle]="'Req. estimado: ~' + fmtDec1(d.kpis.operarios_req || 0) + ' operarios'"
          icon="⇄"
          accent="#a855f7"
          status="optimal" />
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'matrices'" (click)="tab.set('matrices')">Matrices de Distribución Diaria</button>
          <button type="button" [class.active]="tab() === 'temporadas'" (click)="tab.set('temporadas')">Producción por Temporadas &amp; Config</button>
        </div>
        <div class="tab-tools">
          <select class="apex-select" [ngModel]="semanaSel()" (ngModelChange)="cambiarSemana($event)">
            @for (s of d.semanas; track s) {
              <option [value]="s">{{ fmtSem(s) }}</option>
            }
          </select>
          <app-status-badge
            [label]="'Semana ' + fmtSem(d.semana_target) + ' · ' + d.kpis.lbl_jornada"
            status="optimal"
            [dot]="true" />
        </div>
      </div>

      @if (tab() === 'matrices') {
        <div class="corte-flex">
          <div class="apex-card pct-card">
            <div class="cat-head">
              <div>
                <h3 class="card-title">Distribución Porcentual del Corte Diario</h3>
                <p class="card-sub">
                  Perfil biológico empírico aprendido de poscosecha (SQLite)
                  @if (d.festivos_detalle?.length) {
                    <span class="fest-ctrl">
                      · Festivos (marcar si NO hay corte):
                      @for (f of d.festivos_detalle; track f.dia) {
                        <label class="fest-pill">
                          <input type="checkbox" [checked]="esFestivoSinCorte(f.dia)" (change)="toggleFestivo(f.dia, $event)" />
                          <span>{{ f.dia }} ({{ f.nombre }})</span>
                        </label>
                      }
                    </span>
                  }
                </p>
              </div>
              <div class="head-tools">
                <button type="button" class="apex-btn" (click)="exportCsv()">Exportar CSV</button>
              </div>
            </div>

            <div class="apex-table-wrap">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th>
                    @for (dia of d.dias_nombres; track dia) { <th class="num">{{ dia }}</th> }
                    <th class="num">Total</th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of d.distribucion_pct; track row['Flor']) {
                    <tr>
                      <td><strong>{{ row['Flor'] }}</strong></td>
                      @for (dia of d.dias_nombres; track dia) { <td class="num" [class.apex-zero]="!(row[dia])">{{ fmtInt(row[dia]) }}%</td> }
                      <td class="num"><strong>{{ fmtInt(row['Total']) }}%</strong></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>

          <div class="apex-card mat-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Matriz de Tallos Diarios por Variedad ({{ fmtSem(d.semana_target) }})</h3>
                <p class="card-sub" style="margin-bottom: 0;">{{ matrizFiltrada().length }} de {{ d.matriz_diaria.length }} variedades · Asignación entera exacta al 100% del volumen semanal</p>
              </div>
              <div class="head-tools">
                <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / color..." [ngModel]="matQuery()" (ngModelChange)="matQuery.set($event)" />
                <select class="apex-select" [ngModel]="matFlor()" (ngModelChange)="matFlor.set($event)">
                  <option value="">Todas las flores</option>
                  @for (fl of floresMatriz(); track fl) { <option [value]="fl">{{ fl }}</option> }
                </select>
              </div>
            </div>

            <div class="apex-table-wrap mat-scroll">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Vol. Semanal</th>
                    @for (dia of d.dias_nombres; track dia) { <th class="num">{{ dia }}</th> }
                    <th class="num">Total Tallos</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of matrizFiltrada(); track $index) {
                    <tr>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ r['Color'] }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      <td class="num" [class.apex-zero]="!(r['Vol. Semanal'])">{{ fmtInt(r['Vol. Semanal']) }}</td>
                      @for (dia of d.dias_nombres; track dia) { <td class="num" [class.apex-zero]="!(r[dia])">{{ fmtInt(r[dia]) }}</td> }
                      <td class="num" [class.apex-zero]="!(r['Total Tallos'])"><strong>{{ fmtInt(r['Total Tallos']) }}</strong></td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="tot-row">
                    <td colspan="3"><strong>TOTAL ({{ matrizFiltrada().length }} var.)</strong></td>
                    <td class="num"><strong>{{ fmtInt(matrizTotales()['Vol. Semanal'] || 0) }}</strong></td>
                    @for (dia of d.dias_nombres; track dia) {
                      <td class="num"><strong>{{ fmtInt(matrizTotales()[dia] || 0) }}</strong></td>
                    }
                    <td class="num"><strong>{{ fmtInt(matrizTotales()['Total Tallos'] || 0) }}</strong></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else {
        <div class="temp-flex">
          <app-ibcs-chart-wrapper
            title="Distribución de Producción por Temporadas (Plan vs Oferta Biológica)"
            subtitle="Consolidación sobre el horizonte oficial de 52 semanas"
            [options]="temporadasChart()"
            [height]="225" />

          <div class="temp-bottom-grid">
            <div class="apex-card temp-card">
              <h3 class="card-title">Matriz de Balance y Cobertura Estacional</h3>
              <div class="apex-table-wrap temp-scroll">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Temporada</th><th>Semanas</th><th class="num">Plan Prod.</th><th class="num">Oferta Bio.</th><th class="num">Diferencia</th><th class="num">Cobertura</th></tr>
                  </thead>
                  <tbody>
                    @for (b of d.balance_temporadas; track b['Temporada']) {
                      <tr>
                        <td><strong>{{ b['Temporada'] }}</strong></td>
                        <td class="sem-range-cell">{{ b['Semanas'] }}</td>
                        <td class="num">{{ fmtInt(b['Plan de Producción']) }}</td>
                        <td class="num">{{ fmtInt(b['Oferta Biológica']) }}</td>
                        <td class="num diff-cell" [style.color]="b['Diferencia'] >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                          {{ fmtInt(b['Diferencia']) }}
                        </td>
                        <td class="num"><strong>{{ fmtPct(b['Cobertura %']) }}</strong></td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="tot-row">
                      <td colspan="2"><strong>Total ({{ d.balance_temporadas.length }} temp.)</strong></td>
                      <td class="num"><strong>{{ fmtInt(temporadasTotales().plan) }}</strong></td>
                      <td class="num"><strong>{{ fmtInt(temporadasTotales().oferta) }}</strong></td>
                      <td class="num" [style.color]="temporadasTotales().diff >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                        <strong>{{ fmtInt(temporadasTotales().diff) }}</strong>
                      </td>
                      <td class="num"><strong>{{ fmtPct(temporadasTotales().cobertura) }}</strong></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>

            <div class="apex-card temp-card">
              <div class="cat-head" style="margin-bottom: 6px;">
                <h3 class="card-title">Configuración de Temporadas</h3>
                <div class="head-tools">
                  @if (msg()) { <app-status-badge [label]="msg()" status="optimal" [dot]="true" /> }
                  <label class="apex-toggle" title="Habilitar / bloquear edición de temporadas">
                    <input type="checkbox" [checked]="tempEditMode()" (change)="tempEditMode.set($any($event.target).checked)" />
                    <span class="apex-toggle-track"></span>
                    <span class="apex-toggle-lbl">Edición</span>
                  </label>
                  @if (tempEditMode()) {
                    <button type="button" class="apex-btn" (click)="restaurarTemporadas()">Restaurar</button>
                    <button type="button" class="apex-btn primary" (click)="guardarTemporadas()">Guardar</button>
                  }
                </div>
              </div>
              <div class="apex-table-wrap temp-scroll">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Temporada</th><th>Inicio</th><th>Fin</th><th class="dom-col">Dom.</th></tr>
                  </thead>
                  <tbody>
                    @for (t of temporadasEdit(); track $index) {
                      <tr>
                        @if (tempEditMode()) {
                          <td><input type="text" class="apex-cell-input" [(ngModel)]="t['Temporada']" style="width: 130px; font-weight: 600;" /></td>
                          <td><input type="number" class="apex-cell-input" [(ngModel)]="t['Semana Inicio']" style="width: 82px;" /></td>
                          <td><input type="number" class="apex-cell-input" [(ngModel)]="t['Semana Fin']" style="width: 82px;" /></td>
                          <td class="dom-col"><input type="checkbox" [(ngModel)]="t['Domingo Activo']" /></td>
                        } @else {
                          <td><strong>{{ t['Temporada'] }}</strong></td>
                          <td class="num">{{ t['Semana Inicio'] }}</td>
                          <td class="num">{{ t['Semana Fin'] }}</td>
                          <td class="dom-col">{{ t['Domingo Activo'] ? 'Sí' : 'No' }}</td>
                        }
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p style="margin:0 0 10px;">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando matrices de Corte Diario...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .subtabs-wrap {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      border-bottom: 1px solid var(--apex-border); margin-bottom: 10px; flex-wrap: wrap;
    }
    .subtabs-bar {
      display: flex; gap: 20px; flex-wrap: wrap;
      button {
        background: transparent; border: 0; border-bottom: 2px solid transparent; padding: 4px 2px 8px;
        font-size: 13px; font-weight: 600; color: var(--apex-muted-fg); cursor: pointer;
        &.active { color: var(--apex-fg); border-bottom-color: var(--apex-primary); }
      }
    }
    .tab-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding-bottom: 4px; }
    .corte-flex, .temp-flex {
      display: flex; flex-direction: column; gap: 10px;
      flex: 1; min-height: 0;
    }
    .pct-card { padding: 10px 14px; }
    .mat-card { padding: 10px 14px; flex: 1; min-height: 0; display: flex; flex-direction: column; }
    .mat-scroll {
      flex: 1; min-height: 0; overflow: auto;
      border: 1px solid var(--border-subtle); border-radius: 8px;
      scrollbar-gutter: stable;
      thead th { position: sticky; top: 0; background: var(--bg-subtle); z-index: 2; }
    }
    .temp-bottom-grid { display: grid; grid-template-columns: 1.35fr 1fr; gap: 12px; flex: 1; min-height: 0; }
    .temp-card { padding: 10px 14px; display: flex; flex-direction: column; min-height: 0; }
    .temp-scroll {
      flex: 1; min-height: 0; overflow: auto;
      border: 1px solid var(--border-subtle); border-radius: 8px;
      scrollbar-gutter: stable;
      thead th { position: sticky; top: 0; background: var(--bg-subtle); z-index: 2; }
    }
    .compact-tbl { font-variant-numeric: tabular-nums lining-nums; }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; }
    .compact-tbl .apex-zero { opacity: 0.58; color: var(--text-secondary); }
    .sem-range-cell { color: var(--text-primary); font-weight: 500; }
    .diff-cell { font-weight: 600; }
    .dom-col { text-align: center !important; padding-right: 16px !important; min-width: 56px; color: var(--text-primary); font-weight: 500; }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .card-sub { margin: 2px 0 8px; font-size: 11.5px; color: var(--apex-muted-fg); }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .head-tools { display: flex; align-items: center; gap: 8px; }
    .apex-select, .apex-input {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 6px; padding: 5px 8px; font-size: 12px;
    }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .fest-ctrl { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-left: 4px; }
    .fest-pill {
      display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px;
      background: rgba(245, 158, 11, 0.14); border: 1px solid rgba(245, 158, 11, 0.4);
      color: var(--apex-fg); font-size: 11.5px; cursor: pointer;
    }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
  `]
})
export class CorteDiarioComponent implements OnInit {
  private readonly api = inject(SopApiService);
  readonly data = signal<any>(null);
  readonly tab = signal<'matrices' | 'temporadas'>('matrices');
  readonly semanaSel = signal('');
  readonly festivosSel = signal<string[] | null>(null);
  readonly temporadasEdit = signal<any[]>([]);
  readonly msg = signal('');
  readonly matQuery = signal('');
  readonly matFlor = signal('');
  readonly tempEditMode = signal(false);

  readonly floresMatriz = computed(() => {
    const rows = this.data()?.matriz_diaria || [];
    return Array.from(new Set(rows.map((r: any) => r['Flor']).filter(Boolean))) as string[];
  });

  readonly matrizFiltrada = computed(() => {
    const rows = this.data()?.matriz_diaria || [];
    const q = this.matQuery().trim().toLowerCase();
    const fl = this.matFlor();
    return rows.filter((r: any) =>
      (!fl || r['Flor'] === fl) &&
      (!q ||
        String(r['Variedad'] || '').toLowerCase().includes(q) ||
        String(r['Flor'] || '').toLowerCase().includes(q) ||
        String(r['Color'] || '').toLowerCase().includes(q))
    );
  });

  readonly matrizTotales = computed(() => {
    const dias: string[] = this.data()?.dias_nombres || [];
    const acc: Record<string, number> = { 'Vol. Semanal': 0, 'Total Tallos': 0 };
    for (const d of dias) acc[d] = 0;
    for (const r of this.matrizFiltrada()) {
      acc['Vol. Semanal'] += Number(r['Vol. Semanal'] || 0);
      acc['Total Tallos'] += Number(r['Total Tallos'] || 0);
      for (const d of dias) acc[d] += Number(r[d] || 0);
    }
    return acc;
  });

  readonly temporadasTotales = computed(() => this.data()?.totales_temporadas ?? { plan: 0, oferta: 0, diff: 0, cobertura: 0 });
  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtDec1 = fmtDec1;
  readonly fmtPct = fmtPct;

  readonly temporadasChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    const rows = d?.balance_temporadas || [];
    if (!rows.length) return {};
    const { axisClr, gridClr } = chartTheme(dark);
    const fmtCompact = (v: number) => {
      if (v === 0) return '0';
      return Math.abs(v) >= 1_000_000
        ? `${(v / 1_000_000).toFixed(1).replace('.', ',')}M`
        : `${Math.round(v / 1000)}k`;
    };
    const barLabel = {
      show: true,
      position: 'top' as const,
      distance: 6,
      offset: [0, -4],
      color: dark ? '#e2e8f0' : '#0f172a',
      fontSize: 9.5,
      fontWeight: 700,
      backgroundColor: dark ? 'rgba(18, 19, 22, 0.92)' : 'rgba(255, 255, 255, 0.92)',
      borderColor: dark ? '#3f3f46' : '#cbd5e1',
      borderWidth: 1,
      borderRadius: 4,
      padding: [2, 5],
      formatter: (p: any) => fmtCompact(Number(p.value || 0)),
    };
    return {
      tooltip: crispTooltip(this.api.darkMode(), 'axis'),
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 54, right: 20, top: 38, bottom: 24 },
      xAxis: { type: 'category', data: rows.map((r: any) => r['Temporada']), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', axisLabel: { color: axisClr, formatter: (v: number) => fmtCompact(v) }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        { name: 'Plan de Producción', type: 'bar', barGap: '16%', itemStyle: { color: dark ? '#475569' : '#1c2541', borderRadius: [4, 4, 0, 0] }, label: barLabel, data: rows.map((r: any) => Math.round(Number(r['Plan de Producción'] ?? 0))) },
        { name: 'Oferta Biológica', type: 'bar', itemStyle: { color: '#10b981', borderRadius: [4, 4, 0, 0] }, label: barLabel, data: rows.map((r: any) => Math.round(Number(r['Oferta Biológica'] ?? 0))) },
      ],
    };
  });

  readonly errorMsg = signal<string | null>(null);
  private readonly load$ = new Subject<{ sem?: string; festivos?: string }>();

  constructor() {
    this.load$
      .pipe(
        switchMap(({ sem, festivos }) => {
          this.errorMsg.set(null);
          return this.api.getCorteDiario(sem, 'biologico', festivos).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Corte Diario. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        if (res?.semana_target && !this.semanaSel()) {
          this.semanaSel.set(res.semana_target);
        }
        if (this.festivosSel() === null && Array.isArray(res?.dias_festivos)) {
          this.festivosSel.set([...res.dias_festivos]);
        }
        this.temporadasEdit.set((res?.temporadas || []).map((t: any) => ({ ...t })));
      });
  }

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    const fParam = this.festivosSel() !== null ? this.festivosSel()!.join(',') : undefined;
    this.load$.next({ sem: this.semanaSel() || undefined, festivos: fParam });
  }

  cambiarSemana(sem: string): void {
    this.semanaSel.set(sem);
    this.festivosSel.set(null);
    this.cargar();
  }

  esFestivoSinCorte(dia: string): boolean {
    const sel = this.festivosSel();
    return sel ? sel.includes(dia) : (this.data()?.dias_festivos || []).includes(dia);
  }

  toggleFestivo(dia: string, ev: Event): void {
    const checked = (ev.target as HTMLInputElement).checked;
    const curr = new Set<string>(this.festivosSel() ?? ((this.data()?.dias_festivos as string[]) || []));
    if (checked) {
      curr.add(dia);
    } else {
      curr.delete(dia);
    }
    this.festivosSel.set(Array.from(curr));
    this.cargar();
  }

  guardarTemporadas(): void {
    this.msg.set('Guardando...');
    this.api.guardarTemporadasCorte(this.temporadasEdit()).subscribe({
      next: () => {
        this.msg.set('Temporadas guardadas');
        this.cargar();
      },
      error: () => this.msg.set('Error al guardar'),
    });
  }

  restaurarTemporadas(): void {
    this.msg.set('Restaurando...');
    this.api.restaurarTemporadasCorte().subscribe({
      next: () => {
        this.msg.set('Restauradas');
        this.cargar();
      },
      error: () => this.msg.set('Error al restaurar'),
    });
  }

  exportCsv(): void {
    const d = this.data();
    const rows = this.matrizFiltrada();
    if (!d || !rows.length) return;
    const dias = d.dias_nombres || [];
    const cols = ['Flor', 'Color', 'Variedad', 'Vol. Semanal', ...dias, 'Total Tallos'];
    const esc = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const hdr = cols.join(',') + '\n';
    const body = rows.map((r: any) => cols.map(c => esc(r[c])).join(',')).join('\n');
    const blob = new Blob(['\ufeff' + hdr + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Corte_Diario_S${d.semana_target}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }
}

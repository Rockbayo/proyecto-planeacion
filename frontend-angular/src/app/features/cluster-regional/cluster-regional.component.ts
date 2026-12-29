import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, of } from 'rxjs';
import { NgxEchartsDirective } from 'ngx-echarts';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ClickOutsideDirective } from '../../shared/directives/click-outside.directive';
import { chartTheme, crispTooltip, fmtInt, fmtPct } from '../../core/utils/formatters';

@Component({
  selector: 'app-cluster-regional',
  standalone: true,
  imports: [CommonModule, FormsModule, NgxEchartsDirective, KpiCardComponent, SproutLoaderComponent, ClickOutsideDirective],
  template: `
    <div class="cr-root">
      @if (loading()) {
        <div class="apex-card cr-state"><app-sprout-loader size="md" label="Cargando consolidado regional del clúster..." /></div>
      } @else if (errorMsg()) {
        <div class="apex-card cr-state">
          <p class="u-err-msg">{{ errorMsg() }}</p>
          <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
        </div>
      } @else {
        @if (resumen(); as cr) {
        <section class="cr-kpis" aria-label="KPIs Regionales del Clúster">
          <app-kpi-card
            label="Fincas / Sedes"
            [value]="fmtInt(cr.totales?.sedes || 0)"
            [subtitle]="(cr.totales?.fincas || 0) + ((cr.totales?.fincas || 0) === 1 ? ' grupo · ' : ' grupos · ') + (cr.totales?.productos || 0) + ((cr.totales?.productos || 0) === 1 ? ' flor padre' : ' flores padre')"
            accent="var(--tp-info, #3b82f6)"
          />
          <app-kpi-card
            label="Ocupación Regional"
            [value]="fmtPct(cr.totales?.ocupacion_pct || 0)"
            [subtitle]="fmtInt(cr.totales?.camas_ocupadas || 0) + ' / ' + fmtInt(cr.totales?.capacidad_camas || cr.totales?.camas_cap || 0) + ' camas'"
            accent="var(--tp-brand-primary, #10b981)"
          />
          <app-kpi-card
            label="Cumpl. Presupuesto & Plan"
            [value]="fmtOptPct(cr.totales?.cumplimiento_presupuesto_pct)"
            [subtitle]="'Plan Prod.: ' + fmtOptPct(cr.totales?.plan_cumplimiento_pct)"
            [accent]="bandAccent(cr.totales?.cumplimiento_presupuesto_pct ?? cr.totales?.plan_cumplimiento_pct)"
          />
          <app-kpi-card
            label="PER 4 / PER 1"
            [value]="fmtOptPct(cr.totales?.per4_cumplimiento_pct)"
            [subtitle]="'PER 1: ' + fmtOptPct(cr.totales?.per1_cumplimiento_pct) + ' · Banda 95–110%: ' + (cr.totales?.sedes_en_banda_per || 0) + '/' + (cr.totales?.sedes_con_per || 0)"
            [accent]="bandAccent(cr.totales?.per4_cumplimiento_pct)"
          />
          <app-kpi-card
            label="Productividad & Aprov."
            [value]="fmtOptPct(cr.totales?.productividad_pct)"
            [subtitle]="'Aprov: ' + fmtOptPct(cr.totales?.aprovechamiento_pct) + ' · WAPE: ' + fmtOptPct(cr.totales?.wape_promedio_pct)"
            accent="var(--text-muted, #64748b)"
          />
        </section>

        <section class="apex-card cr-chart-card">
          <div class="cr-head">
            <div>
              <h3>Comparativa Regional de Cumplimientos (%)</h3>
              <p class="cr-sub">Filtra un criterio para comparar fincas lado a lado o visualiza todos agrupados por criterio</p>
            </div>
            <div class="cr-head-actions">
              <div class="filter-popover-wrap" (appClickOutside)="filtrosAbiertos.set(false)">
                <button
                  type="button"
                  class="apex-btn filter-trigger"
                  [class.active]="filtrosAbiertos() || criterio() !== 'todos'"
                  (click)="filtrosAbiertos.set(!filtrosAbiertos())">
                  <span>Filtros</span>
                  @if (criterio() !== 'todos') {
                    <span class="filter-count">1</span>
                  }
                  <span class="filter-caret">▾</span>
                </button>
                @if (criterio() !== 'todos') {
                  <button type="button" class="apex-btn filter-clear-pill" (click)="criterio.set('todos')" aria-label="Limpiar filtros" title="Limpiar filtros">
                    <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                  </button>
                }
                @if (filtrosAbiertos()) {
                  <div class="filter-popover apex-card" role="dialog" aria-label="Filtros de comparativa">
                    <div class="fp-grid">
                      <label class="fp-field">
                        <span>Criterio de comparación</span>
                        <select class="apex-select" [ngModel]="criterio()" (ngModelChange)="criterio.set($event)">
                          @for (opt of criterioOpciones; track opt.id) {
                            <option [value]="opt.id">{{ opt.label }}</option>
                          }
                        </select>
                      </label>
                    </div>
                    <div class="fp-actions">
                      <button type="button" class="apex-btn" [disabled]="criterio() === 'todos'" (click)="criterio.set('todos')">Limpiar filtros</button>
                      <button type="button" class="apex-btn primary" (click)="filtrosAbiertos.set(false)">Listo</button>
                    </div>
                  </div>
                }
              </div>
              <button type="button" class="apex-btn" (click)="cargar(true)">Actualizar</button>
            </div>
          </div>
          <div echarts [options]="chartOpts()" [initOpts]="chartInitOpts" class="cr-chart"></div>
        </section>

        <section class="apex-card cr-table-card">
          <div class="cr-head">
            <div>
              <h3>Detalle Comparable del Clúster</h3>
              <p class="cr-sub">Haz clic en cualquier finca para abrir su Resumen Ejecutivo individual.</p>
            </div>
            <div class="apex-segmented" role="tablist" aria-label="Modo de comparativa regional">
              <button type="button" [class.active]="modo() === 'sede'" (click)="modo.set('sede')">Por Sede</button>
              <button type="button" [class.active]="modo() === 'producto'" (click)="modo.set('producto')">Por Flor Padre</button>
            </div>
          </div>

          @if (modo() === 'sede') {
            <div class="cr-scroll">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Finca / Sede</th>
                    <th>Cultivos (Flor Padre)</th>
                    <th class="num">Camas</th>
                    <th class="num">Ocup. %</th>
                    <th class="num">Área m²</th>
                    <th class="num">Presup. %</th>
                    <th class="num">Plan %</th>
                    <th class="num">PER 4 %</th>
                    <th class="num">PER 1 %</th>
                    <th class="num">Prod. %</th>
                    <th class="num">Aprov. %</th>
                    <th class="num">WAPE %</th>
                  </tr>
                </thead>
                <tbody>
                  @for (s of cr.por_sede || []; track s.codigo) {
                    <tr class="cr-row-link" (click)="irAFinca(s.sede_id || s.codigo)" tabindex="0" (keydown.enter)="irAFinca(s.sede_id || s.codigo)">
                      <td><strong>{{ s.codigo }}</strong> · {{ s.nombre }} <span class="cr-grupo">{{ s.finca_grupo }}</span></td>
                      <td>{{ (s.cultivos || []).join(', ') || '—' }}</td>
                      <td class="num">{{ fmtInt(s.camas_ocupadas) }} / {{ fmtInt(s.capacidad_camas ?? s.camas_cap) }}</td>
                      <td class="num"><strong>{{ fmtPct(s.ocupacion_pct) }}</strong></td>
                      <td class="num">{{ fmtInt(s.area_m2) }}</td>
                      <td class="num">{{ fmtOptPct(s.cumplimiento_presupuesto_pct) }}</td>
                      <td class="num" [class.in-band]="isInBand(s.plan_cumplimiento_pct)">{{ fmtOptPct(s.plan_cumplimiento_pct) }}</td>
                      <td class="num" [class.in-band]="isInBand(s.per4_cumplimiento_pct)">{{ fmtOptPct(s.per4_cumplimiento_pct) }}</td>
                      <td class="num" [class.in-band]="isInBand(s.per1_cumplimiento_pct)">{{ fmtOptPct(s.per1_cumplimiento_pct) }}</td>
                      <td class="num">{{ fmtOptPct(s.productividad_pct) }}</td>
                      <td class="num">{{ fmtOptPct(s.aprovechamiento_pct) }}</td>
                      <td class="num">{{ fmtOptPct(s.wape_pct ?? s.wape_global_pct) }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="cr-scroll cr-prod-wrap">
              @if ((cr.por_producto || []).length === 0) {
                <p class="u-empty-cell">Sin flores padre configuradas en las sedes activas.</p>
              } @else {
                @for (p of cr.por_producto || []; track p.producto) {
                  <div class="cr-prod-block">
                    <div class="cr-prod-head">
                      <div>
                        <strong>{{ p.especie_padre || p.producto }}</strong>
                        <span class="cr-badge">{{ p.sedes_count }} {{ p.sedes_count === 1 ? 'sede' : 'sedes' }}</span>
                      </div>
                      <span class="tabular-nums cr-sub">
                        {{ fmtInt(p.total_lotes) }} lotes · {{ fmtInt(p.total_plantas) }} pl
                        @if (p.per4_promedio_pct !== null && p.per4_promedio_pct !== undefined) {
                          · PER4 prom. {{ fmtPct(p.per4_promedio_pct) }}
                        }
                        @if (p.wape_promedio_pct !== null && p.wape_promedio_pct !== undefined) {
                          · WAPE prom. {{ fmtPct(p.wape_promedio_pct) }}
                        }
                      </span>
                    </div>
                    <table class="apex-table compact-tbl">
                      <thead>
                        <tr>
                          <th>Sede</th>
                          <th>Ciclo</th>
                          <th class="num">Camas Ocup.</th>
                          <th class="num">Ocup. %</th>
                          <th class="num">Plan %</th>
                          <th class="num">PER 4 %</th>
                          <th class="num">PER 1 %</th>
                          <th class="num">Prod. %</th>
                          <th class="num">Aprov. %</th>
                          <th class="num">WAPE %</th>
                        </tr>
                      </thead>
                      <tbody>
                        @for (ps of p.sedes || []; track ps.codigo) {
                          <tr class="cr-row-link" (click)="irAFinca(ps.codigo)" tabindex="0" (keydown.enter)="irAFinca(ps.codigo)">
                            <td><strong>{{ ps.codigo }}</strong> · {{ ps.nombre }}</td>
                            <td>{{ ps.tipo_ciclo }}</td>
                            <td class="num">{{ fmtInt(ps.camas_ocupadas || 0) }}</td>
                            <td class="num">{{ fmtPct(ps.ocupacion_pct || 0) }}</td>
                            <td class="num" [class.in-band]="isInBand(ps.plan_cumplimiento_pct)">{{ fmtOptPct(ps.plan_cumplimiento_pct) }}</td>
                            <td class="num">{{ fmtOptPct(ps.per4_cumplimiento_pct) }}</td>
                            <td class="num">{{ fmtOptPct(ps.per1_cumplimiento_pct) }}</td>
                            <td class="num">{{ fmtOptPct(ps.productividad_pct) }}</td>
                            <td class="num">{{ fmtOptPct(ps.aprovechamiento_pct) }}</td>
                            <td class="num">{{ fmtOptPct(ps.wape_pct) }}</td>
                          </tr>
                        }
                      </tbody>
                    </table>
                  </div>
                }
              }
            </div>
          }
        </section>
        }
      }
    </div>
  `,
  styles: [`
    :host { display: block; height: 100%; min-height: 0; }
    .cr-root { display: flex; flex-direction: column; gap: 10px; height: 100%; min-height: 0; overflow: hidden; }
    .cr-kpis { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; flex-shrink: 0; }
    .cr-chart-card { flex-shrink: 0; display: flex; flex-direction: column; gap: 6px; padding: 10px 14px; }
    .cr-chart { width: 100%; height: 205px; }
    .cr-table-card { flex: 1; min-height: 0; display: flex; flex-direction: column; gap: 8px; padding: 10px 14px; }
    .cr-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-shrink: 0; flex-wrap: wrap; }
    .cr-head-actions { display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .cr-head h3 { margin: 0; font-size: 13px; font-weight: 700; color: var(--text-main); }
    .cr-sub { margin: 2px 0 0; font-size: 11px; color: var(--text-muted); }
    .cr-scroll { flex: 1; min-height: 0; overflow: auto; }
    .cr-row-link { cursor: pointer; transition: background-color 0.12s ease; }
    .cr-row-link:hover { background: var(--bg-hover); }
    .cr-grupo { margin-left: 6px; font-size: 10px; color: var(--text-muted); font-weight: 500; }
    .cr-prod-wrap { display: flex; flex-direction: column; gap: 10px; }
    .cr-prod-block { border: 1px solid var(--border-subtle); border-radius: 8px; padding: 8px 10px; background: var(--bg-surface); }
    .cr-prod-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; font-size: 12px; }
    .cr-badge { margin-left: 6px; padding: 2px 7px; border-radius: 999px; font-size: 10px; background: var(--bg-card); border: 1px solid var(--border-subtle); color: var(--text-muted); }
    .in-band { color: var(--tp-brand-primary); font-weight: 700; }
    .cr-state { padding: 24px; text-align: center; }
    @media (max-width: 1100px) { .cr-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
  `],
})
export class ClusterRegionalComponent {
  private readonly api = inject(SopApiService);
  private readonly router = inject(Router);
  private readonly destroyRef = inject(DestroyRef);

  readonly loading = signal(true);
  readonly errorMsg = signal<string | null>(null);
  readonly resumen = signal<any>(null);
  readonly modo = signal<'sede' | 'producto'>('sede');
  readonly filtrosAbiertos = signal(false);
  readonly criterio = signal<'todos' | 'presupuesto' | 'plan' | 'per4' | 'per1' | 'prod' | 'aprov' | 'ocupacion'>('todos');
  readonly criterioOpciones: { id: 'todos' | 'presupuesto' | 'plan' | 'per4' | 'per1' | 'prod' | 'aprov' | 'ocupacion'; label: string; field?: string; band?: [number, number] }[] = [
    { id: 'todos', label: 'Todos' },
    { id: 'presupuesto', label: 'Presupuesto', field: 'cumplimiento_presupuesto_pct', band: [95, 110] },
    { id: 'plan', label: 'Plan de Producción', field: 'plan_cumplimiento_pct', band: [95, 110] },
    { id: 'per4', label: 'PER 4', field: 'per4_cumplimiento_pct', band: [95, 110] },
    { id: 'per1', label: 'PER 1', field: 'per1_cumplimiento_pct', band: [95, 110] },
    { id: 'prod', label: 'Productividad', field: 'productividad_pct', band: [95, 115] },
    { id: 'aprov', label: 'Aprovechamiento', field: 'aprovechamiento_pct', band: [85, 100] },
    { id: 'ocupacion', label: 'Ocupación', field: 'ocupacion_pct', band: [85, 95] },
  ];
  readonly chartInitOpts = { renderer: 'svg' as const };

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;

  readonly chartOpts = computed<EChartsOption>(() => {
    const cr = this.resumen();
    const sedes: any[] = cr?.por_sede || [];
    this.api.palette();
    const th = chartTheme(this.api.darkMode());
    const crit = this.criterio();

    if (crit === 'todos') {
      const criterios = [
        { label: 'Presupuesto %', field: 'cumplimiento_presupuesto_pct' },
        { label: 'Plan %', field: 'plan_cumplimiento_pct' },
        { label: 'PER 4 %', field: 'per4_cumplimiento_pct' },
        { label: 'PER 1 %', field: 'per1_cumplimiento_pct' },
        { label: 'Productividad %', field: 'productividad_pct' },
        { label: 'Aprovechamiento %', field: 'aprovechamiento_pct' },
        { label: 'Ocupación %', field: 'ocupacion_pct' },
      ];
      const palette = [th.primary, th.dataBlue, th.warn, '#8b5cf6', '#ec4899', '#14b8a6'];
      const sedesConDatos = sedes.filter((s) =>
        criterios.some((c) => s[c.field] !== null && s[c.field] !== undefined),
      );
      return {
        tooltip: {
          ...crispTooltip(this.api.darkMode(), 'axis'),
          confine: true,
          axisPointer: { type: 'shadow' },
          formatter: (params: any) => {
            const list = (Array.isArray(params) ? params : [params]).filter(
              (p: any) => p.value !== null && p.value !== undefined && p.value !== '-',
            );
            if (!list.length) return '';
            const title = `<div style="font-weight:700;margin-bottom:4px">${list[0].axisValue}</div>`;
            const rows = list
              .map((p: any) => `<div style="display:flex;justify-content:space-between;gap:14px"><span>${p.marker}${p.seriesName}</span><strong>${fmtPct(p.value)}</strong></div>`)
              .join('');
            return title + rows;
          },
        },
        legend: { top: 0, textStyle: { color: th.axisClr, fontSize: 11 } },
        grid: { left: 42, right: 16, top: 30, bottom: 24 },
        xAxis: { type: 'category', data: criterios.map((c) => c.label), axisLabel: { color: th.axisClr, fontSize: 11 } },
        yAxis: { type: 'value', name: '%', axisLabel: { color: th.axisClr, fontSize: 10 }, splitLine: { lineStyle: { color: th.gridClr } } },
        series: sedesConDatos.map((s, idx) => ({
          name: `${s.codigo} · ${s.nombre}`,
          type: 'bar',
          barMaxWidth: 34,
          itemStyle: { color: palette[idx % palette.length], borderRadius: [4, 4, 0, 0] },
          label: {
            show: true,
            position: 'top',
            fontSize: 10,
            color: th.axisClr,
            formatter: (p: any) => (p.value !== null && p.value !== undefined ? fmtPct(p.value) : ''),
          },
          data: criterios.map((c) => s[c.field] ?? null),
        })),
      };
    }

    const opt = this.criterioOpciones.find((o) => o.id === crit)!;
    const field = opt.field!;
    const [bMin, bMax] = opt.band || [95, 110];
    const labels = sedes.map((s) => `${s.codigo} · ${s.nombre}`);
    return {
      tooltip: {
        ...crispTooltip(this.api.darkMode(), 'axis'),
        confine: true,
        axisPointer: { type: 'shadow' },
        formatter: (params: any) => {
          const p = Array.isArray(params) ? params[0] : params;
          if (!p || p.value === null || p.value === undefined) return '';
          return `<div><strong>${p.axisValue}</strong><br/>${opt.label}: <strong>${fmtPct(p.value)}</strong></div>`;
        },
      },
      grid: { left: 42, right: 16, top: 24, bottom: 24 },
      xAxis: { type: 'category', data: labels, axisLabel: { color: th.axisClr, fontSize: 11 } },
      yAxis: { type: 'value', name: '%', axisLabel: { color: th.axisClr, fontSize: 10 }, splitLine: { lineStyle: { color: th.gridClr } } },
      series: [
        {
          name: opt.label,
          type: 'bar',
          barMaxWidth: 48,
          label: {
            show: true,
            position: 'top',
            fontSize: 11,
            fontWeight: 600,
            color: th.axisClr,
            formatter: (p: any) => (p.value !== null && p.value !== undefined ? fmtPct(p.value) : ''),
          },
          markArea: {
            silent: true,
            itemStyle: { color: 'rgba(16, 185, 129, 0.08)' },
            data: [[{ yAxis: bMin }, { yAxis: bMax }]],
          },
          data: sedes.map((s) => {
            const v = s[field];
            if (v === null || v === undefined) return null;
            const color = v >= bMin && v <= bMax ? th.primary : (v >= bMin - 10 ? th.warn : th.terracota);
            return { value: v, itemStyle: { color, borderRadius: [4, 4, 0, 0] } };
          }),
        },
      ],
    };
  });

  constructor() {
    this.cargar();
  }

  cargar(refresh = false): void {
    this.loading.set(true);
    this.errorMsg.set(null);
    this.api.getClusterResumen(refresh).pipe(
      catchError(() => {
        this.errorMsg.set('No se pudo cargar el consolidado regional del clúster.');
        return of(null);
      }),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe((res) => {
      this.loading.set(false);
      if (res) this.resumen.set(res);
    });
  }

  fmtOptPct(v: number | null | undefined): string {
    return v === null || v === undefined ? '—' : fmtPct(v);
  }

  isInBand(v: number | null | undefined): boolean {
    return v !== null && v !== undefined && v >= 95 && v <= 110;
  }

  bandAccent(v: number | null | undefined): string {
    if (v === null || v === undefined) return 'var(--text-muted, #64748b)';
    return v >= 95 && v <= 110 ? 'var(--tp-brand-primary, #10b981)' : 'var(--tp-warning, #f59e0b)';
  }

  irAFinca(codigo: string): void {
    if (!codigo) return;
    this.api.setSedeId(codigo);
    this.router.navigate(['/dashboard-sop']);
  }
}

import { Component, computed, inject, signal } from '@angular/core';
import { CommonModule } from '@angular/common';
import { Router } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { catchError, of } from 'rxjs';
import { NgxEchartsDirective } from 'ngx-echarts';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { chartTheme, fmtInt, fmtPct } from '../../core/utils/formatters';

@Component({
  selector: 'app-cluster-regional',
  standalone: true,
  imports: [CommonModule, NgxEchartsDirective, KpiCardComponent],
  template: `
    <div class="cr-root">
      @if (loading()) {
        <div class="apex-card cr-state"><p>Cargando consolidado regional del clúster...</p></div>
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
            [subtitle]="(cr.totales?.fincas || 0) + ' grupos · ' + (cr.totales?.productos || 0) + ' flores padre'"
            accent="var(--tp-info, #3b82f6)"
          />
          <app-kpi-card
            label="Ocupación Regional"
            [value]="fmtPct(cr.totales?.ocupacion_pct || 0)"
            [subtitle]="fmtInt(cr.totales?.camas_ocupadas || 0) + ' / ' + fmtInt(cr.totales?.capacidad_camas || cr.totales?.camas_cap || 0) + ' camas'"
            accent="var(--tp-brand-primary, #10b981)"
          />
          <app-kpi-card
            label="Cumpl. Presupuesto"
            [value]="fmtOptPct(cr.totales?.cumplimiento_presupuesto_pct)"
            subtitle="Promedio fincas con datos"
            [accent]="bandAccent(cr.totales?.cumplimiento_presupuesto_pct)"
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
              <h3>Comparativa Regional de Cumplimientos (%) por Finca</h3>
              <p class="cr-sub">Presupuesto, PER 4, PER 1, Productividad y Aprovechamiento (referencia banda PER 95–110%)</p>
            </div>
            <button type="button" class="apex-btn" (click)="cargar()">Actualizar</button>
          </div>
          <div echarts [options]="chartOpts()" [initOpts]="chartInitOpts" class="cr-chart"></div>
        </section>

        <section class="apex-card cr-table-card">
          <div class="cr-head">
            <div>
              <h3>Detalle Comparable del Clúster</h3>
              <p class="cr-sub">Haz clic en cualquier finca para abrir su Resumen Ejecutivo individual.</p>
            </div>
            <div class="cr-seg" role="tablist" aria-label="Modo de comparativa regional">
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
    .cr-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-shrink: 0; }
    .cr-head h3 { margin: 0; font-size: 13px; font-weight: 700; color: var(--text-main); }
    .cr-sub { margin: 2px 0 0; font-size: 11px; color: var(--text-muted); }
    .cr-seg { display: inline-flex; border: 1px solid var(--border-subtle); border-radius: 6px; overflow: hidden; background: var(--bg-surface); }
    .cr-seg button { border: 0; background: transparent; padding: 5px 11px; font-size: 11px; font-weight: 600; color: var(--text-muted); cursor: pointer; }
    .cr-seg button.active { background: var(--tp-brand-primary); color: var(--text-inverse); }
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

  readonly loading = signal(true);
  readonly errorMsg = signal<string | null>(null);
  readonly resumen = signal<any>(null);
  readonly modo = signal<'sede' | 'producto'>('sede');
  readonly chartInitOpts = { renderer: 'svg' as const };

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;

  readonly chartOpts = computed<EChartsOption>(() => {
    const cr = this.resumen();
    const sedes: any[] = cr?.por_sede || [];
    this.api.palette();
    const th = chartTheme(this.api.darkMode());
    const labels = sedes.map((s) => `${s.codigo} · ${s.nombre}`);
    return {
      tooltip: { trigger: 'axis' },
      legend: { top: 0, textStyle: { color: th.axisClr, fontSize: 11 } },
      grid: { left: 42, right: 16, top: 28, bottom: 24 },
      xAxis: { type: 'category', data: labels, axisLabel: { color: th.axisClr, fontSize: 11 } },
      yAxis: { type: 'value', name: '%', axisLabel: { color: th.axisClr, fontSize: 10 }, splitLine: { lineStyle: { color: th.gridClr } } },
      series: [
        { name: 'Presupuesto %', type: 'bar', data: sedes.map((s) => s.cumplimiento_presupuesto_pct), itemStyle: { color: th.dataBlue } },
        {
          name: 'PER 4 %',
          type: 'bar',
          data: sedes.map((s) => s.per4_cumplimiento_pct),
          itemStyle: { color: th.primary },
          markArea: { silent: true, itemStyle: { color: 'rgba(16, 185, 129, 0.08)' }, data: [[{ yAxis: 95 }, { yAxis: 110 }]] },
        },
        { name: 'PER 1 %', type: 'bar', data: sedes.map((s) => s.per1_cumplimiento_pct), itemStyle: { color: th.mixPalette[0] } },
        { name: 'Productividad %', type: 'bar', data: sedes.map((s) => s.productividad_pct), itemStyle: { color: th.mixPalette[1] } },
        { name: 'Aprovechamiento %', type: 'bar', data: sedes.map((s) => s.aprovechamiento_pct), itemStyle: { color: th.mixPalette[2] } },
      ],
    };
  });

  constructor() {
    this.cargar();
  }

  cargar(): void {
    this.loading.set(true);
    this.errorMsg.set(null);
    this.api.getClusterResumen().pipe(
      catchError(() => {
        this.errorMsg.set('No se pudo cargar el consolidado regional del clúster.');
        return of(null);
      }),
      takeUntilDestroyed(),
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

import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subject, catchError, debounceTime, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-simulador-whatif',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent, IbcsChartWrapperComponent],
  template: `
    <div class="sim-page">
      <div class="apex-card sim-toolbar">
        <div class="sim-tabs">
          <button type="button" class="apex-btn" [class.primary]="tab() === 'whatif'" (click)="tab.set('whatif')">
            Simulador What-If
          </button>
          <button type="button" class="apex-btn" [class.primary]="tab() === 'per'" (click)="abrirPer()">
            Auditoría PER 4 / PER 1 · Banda 95–110%
          </button>
        </div>
        <div class="sim-links">
          <a routerLink="/balance-sop" class="apex-btn">Balance S&amp;OP</a>
          <a routerLink="/actas" class="apex-btn">Negociación P–C–A</a>
        </div>
      </div>

      @if (tab() === 'whatif') {
        <div class="sim-layout">
          <!-- Panel de Variables -->
          <aside class="apex-card sim-controls">
            <div class="ctrl-head">
              <h3>Variables de Escenario</h3>
              <button type="button" class="apex-btn" (click)="resetEscenario()">Restablecer</button>
            </div>

            <label class="ctrl-fld">
              <div class="ctrl-lbl">
                <span>Anomalía Térmica (°C)</span>
                <strong class="tabular-nums">{{ deltaTemp > 0 ? '+' : '' }}{{ deltaTemp }} °C</strong>
              </div>
              <input type="range" min="-5" max="5" step="0.5" [(ngModel)]="deltaTemp" (ngModelChange)="simular()" />
              <small>Calor adelanta cosecha; frío retrasa curvas GDD.</small>
            </label>

            <label class="ctrl-fld">
              <div class="ctrl-lbl">
                <span>Ajuste de Camas (%)</span>
                <strong class="tabular-nums">{{ ajusteCamas > 0 ? '+' : '' }}{{ ajusteCamas }}%</strong>
              </div>
              <input type="range" min="-50" max="50" step="5" [(ngModel)]="ajusteCamas" (ngModelChange)="simular()" />
              <small>{{ api.tipoCultivoActivo() === 'perenne' ? 'Impacta capacidad de Pedidos / Plan (y 25% en Campo).' : 'Impacta capacidad de Tramo 2 y Tramo 3 (y 25% en Tramo 1).' }}</small>
            </label>

            <div class="mix-box">
              <span class="mix-title">Cambio de Mezcla por Flor (%)</span>
              <label class="ctrl-fld compact">
                <div class="ctrl-lbl"><span>Daisy</span><strong class="tabular-nums">{{ mixDaisy > 0 ? '+' : '' }}{{ mixDaisy }}%</strong></div>
                <input type="range" min="-40" max="40" step="5" [(ngModel)]="mixDaisy" (ngModelChange)="simular()" />
              </label>
              <label class="ctrl-fld compact">
                <div class="ctrl-lbl"><span>Cushion</span><strong class="tabular-nums">{{ mixCushion > 0 ? '+' : '' }}{{ mixCushion }}%</strong></div>
                <input type="range" min="-40" max="40" step="5" [(ngModel)]="mixCushion" (ngModelChange)="simular()" />
              </label>
              <label class="ctrl-fld compact">
                <div class="ctrl-lbl"><span>Novelty</span><strong class="tabular-nums">{{ mixNovelty > 0 ? '+' : '' }}{{ mixNovelty }}%</strong></div>
                <input type="range" min="-40" max="40" step="5" [(ngModel)]="mixNovelty" (ngModelChange)="simular()" />
              </label>
            </div>

            <label class="ctrl-fld">
              <div class="ctrl-lbl"><span>Horizonte</span><strong>{{ horizonte }} sem</strong></div>
              <select [(ngModel)]="horizonte" (ngModelChange)="simular()">
                <option [ngValue]="13">13 semanas (Corto Plazo)</option>
                <option [ngValue]="24">24 semanas (Mediano Plazo)</option>
                <option [ngValue]="36">36 semanas</option>
                <option [ngValue]="52">52 semanas (Anual)</option>
              </select>
            </label>
          </aside>

          <!-- Resultados Comparativos -->
          <div class="sim-results">
            @if (loadingSim() && !simData()) {
              <div class="apex-card sim-loader"><app-sprout-loader size="md" label="Simulando escenario S&OP..." /></div>
            } @else {
              @if (simData(); as d) {
              <div class="apex-kpi-grid">
                <app-kpi-card
                  label="Oferta Simulada"
                  [value]="fmtInt(d.kpis.oferta_total_simulada)"
                  [delta]="(d.kpis.delta_tallos >= 0 ? '+' : '') + fmtInt(d.kpis.delta_tallos) + ' (' + d.kpis.delta_pct + '%)'"
                  [status]="d.kpis.delta_tallos >= 0 ? 'optimal' : 'warning'" />
                <app-kpi-card
                  label="Cobertura Global vs. Plan"
                  [value]="fmtDec1(d.kpis.cobertura_simulada_pct) + '%'"
                  [delta]="'Base: ' + fmtDec1(d.kpis.cobertura_base_pct) + '%'"
                  [status]="d.kpis.cobertura_simulada_pct >= 95 && d.kpis.cobertura_simulada_pct <= 110 ? 'optimal' : 'warning'" />
                <app-kpi-card
                  label="Semanas en Banda 95–110%"
                  [value]="d.kpis.semanas_en_banda_simulada + ' / ' + d.kpis.semanas_totales"
                  [delta]="'Base: ' + d.kpis.semanas_en_banda_base + ' sem.'"
                  [status]="d.kpis.semanas_en_banda_simulada >= d.kpis.semanas_en_banda_base ? 'optimal' : 'warning'" />
                <app-kpi-card
                  label="Brecha Neta Simulada"
                  [value]="(d.kpis.brecha_simulada >= 0 ? '+' : '') + fmtInt(d.kpis.brecha_simulada)"
                  [delta]="'Base: ' + fmtInt(d.kpis.brecha_base)"
                  [status]="d.kpis.brecha_simulada >= 0 ? 'optimal' : 'critical'" />
              </div>

              <app-ibcs-chart-wrapper
                title="Comparativo What-If: Oferta Base vs. Simulada vs. Plan Maestro"
                subtitle="Clonación en memoria sin alterar la proyección oficial"
                [options]="chartOptions()"
                fluidHeight="clamp(200px, 26vh, 280px)" />

              <div class="apex-card sim-tbl-card">
                <div class="tbl-head">
                  <strong>Detalle Semanal &amp; Banda 95–110%</strong>
                  <span class="hint-txt">Desplazamiento térmico aplicado: {{ d.parametros.shift_semanas }} semana(s)</span>
                </div>
                <div class="apex-table-wrap sim-tbl-wrap">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr>
                        <th>Semana</th>
                        <th>Tramo</th>
                        <th class="num">Oferta Base</th>
                        <th class="num">Oferta Sim.</th>
                        <th class="num">Plan Maestro</th>
                        <th class="num">Brecha Sim.</th>
                        <th class="num">Cob. Sim.</th>
                        <th>Diagnóstico</th>
                      </tr>
                    </thead>
                    <tbody>
                      @for (r of d.serie || []; track r.semana_num) {
                        <tr>
                          <td><strong>{{ r.semana }}</strong></td>
                          <td>{{ r.tramo }}</td>
                          <td class="num tabular-nums">{{ fmtInt(r.oferta_base) }}</td>
                          <td class="num tabular-nums"><strong>{{ fmtInt(r.oferta_simulada) }}</strong></td>
                          <td class="num tabular-nums">{{ fmtInt(r.plan_maestro) }}</td>
                          <td class="num tabular-nums">{{ r.brecha_simulada >= 0 ? '+' : '' }}{{ fmtInt(r.brecha_simulada) }}</td>
                          <td class="num tabular-nums">{{ fmtDec1(r.cobertura_simulada_pct) }}%</td>
                          <td><app-status-badge [label]="r.diagnostico" [status]="r.status" /></td>
                        </tr>
                      } @empty {
                        <tr><td colspan="8" class="u-empty-cell">Sin semanas proyectadas para simular.</td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              </div>
              }
            }
          </div>
        </div>
      } @else {
        <!-- TAB 2: Auditoría PER 4 / PER 1 & Banda 95-110% -->
        @if (loadingPer()) {
          <div class="apex-card sim-loader"><app-sprout-loader size="md" label="Consultando snapshots PER 4 / PER 1..." /></div>
        } @else {
          @if (perData(); as p) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Semanas con Snapshot" [value]="fmtInt(p.kpis.semanas_snapshot)" delta="PER 4 / PER 1" status="neutral" />
            <app-kpi-card label="Semanas con Real" [value]="fmtInt(p.kpis.semanas_con_real)" delta="Conciliadas" status="optimal" />
            <app-kpi-card
              label="En Banda 95–110%"
              [value]="p.kpis.en_banda_95_110 + ' (' + fmtDec1(p.kpis.pct_en_banda) + '%)'"
              delta="Meta precisión S&OP"
              [status]="p.kpis.pct_en_banda >= 70 ? 'optimal' : 'warning'" />
            <app-kpi-card label="Snapshots Sellados" [value]="fmtInt(p.kpis.snapshots_sellados)" delta="SELLADO_SABADO" status="sealed" />
          </div>

          <div class="apex-card sim-tbl-card">
            <div class="tbl-head">
              <strong>Auditoría Semanal PER 4 (W+4) vs. PER 1 vs. Recepción Real</strong>
              <div class="sim-links">
                <button type="button" class="apex-btn" (click)="exportarPerExcel()">Exportar .xlsx</button>
                <a routerLink="/actas" class="apex-btn">Ir a Negociación P–C–A</a>
              </div>
            </div>
            <div class="apex-table-wrap sim-tbl-wrap">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Sem. Objetivo</th>
                    <th>Corte PER 4</th>
                    <th class="num">Tallos PER 4</th>
                    <th>Corte PER 1</th>
                    <th class="num">Tallos PER 1</th>
                    <th class="num">Real Cosechado</th>
                    <th class="num">% Cumpl. PER 4</th>
                    <th>Banda 95–110%</th>
                    <th>Cierre</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of p.registros || []; track r.semana_objetivo) {
                    <tr>
                      <td><strong>{{ r.semana_objetivo }}</strong></td>
                      <td>{{ r.corte_per4 }}</td>
                      <td class="num tabular-nums">{{ fmtInt(r.tallos_per4) }}</td>
                      <td>{{ r.corte_per1 }}</td>
                      <td class="num tabular-nums">{{ fmtInt(r.tallos_per1) }}</td>
                      <td class="num tabular-nums">{{ r.tallos_reales > 0 ? fmtInt(r.tallos_reales) : '-' }}</td>
                      <td class="num tabular-nums">{{ r.cumplimiento_per4_pct !== null ? fmtDec1(r.cumplimiento_per4_pct) + '%' : '-' }}</td>
                      <td><app-status-badge [label]="r.diagnostico" [status]="r.status" /></td>
                      <td>
                        <app-status-badge
                          [label]="r.estado_cierre === 'SELLADO_SABADO' ? 'Sellado' : 'Provisional'"
                          [status]="r.estado_cierre === 'SELLADO_SABADO' ? 'sealed' : 'neutral'" />
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="9" class="u-empty-cell">No hay snapshots PER 4 registrados todavía en esta finca.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
          }
        }
      }
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; }
    .sim-page { display: flex; flex-direction: column; gap: 10px; flex: 1 1 0%; min-height: 0; }
    .sim-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; flex-shrink: 0; }
    .sim-tabs, .sim-links { display: flex; gap: 6px; flex-wrap: wrap; }
    .sim-layout { display: grid; grid-template-columns: 290px minmax(0, 1fr); gap: 12px; align-items: stretch; flex: 1 1 0%; min-height: 0; }
    .sim-controls { display: flex; flex-direction: column; gap: 12px; overflow-y: auto; max-height: 100%; }
    .ctrl-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; h3 { margin: 0; font-size: 14px; font-weight: 700; } }
    .ctrl-fld {
      display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--text-secondary);
      small { font-size: 11px; color: var(--text-muted); line-height: 1.3; }
      input[type="range"] { width: 100%; accent-color: var(--tp-brand-primary); cursor: pointer; }
      select {
        height: 32px; padding: 0 8px; border-radius: 7px; border: 1px solid var(--border-strong);
        background: var(--bg-subtle); color: var(--text-primary); font-size: 12px;
      }
    }
    .ctrl-lbl { display: flex; justify-content: space-between; gap: 8px; font-weight: 600; strong { color: var(--tp-brand-primary); } }
    .mix-box {
      display: flex; flex-direction: column; gap: 8px; padding: 10px; border-radius: 9px;
      background: var(--bg-subtle); border: 1px solid var(--border-subtle);
    }
    .mix-title { font-size: 11.5px; font-weight: 700; color: var(--text-primary); }
    .sim-results { display: flex; flex-direction: column; gap: 10px; min-width: 0; min-height: 0; height: 100%; }
    .sim-loader { display: flex; justify-content: center; padding: 36px; }
    .sim-tbl-card { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 190px; }
    .tbl-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; flex-shrink: 0; }
    .hint-txt { font-size: 11.5px; color: var(--text-muted); }
    .sim-tbl-wrap { flex: 1 1 0%; min-height: 0; overflow: auto; }
    @media (max-width: 980px) { :host, .sim-page, .sim-layout, .sim-results { height: auto; min-height: auto; } .sim-layout { grid-template-columns: 1fr; } .sim-tbl-wrap { max-height: 420px; } }
  `],
})
export class SimuladorWhatIfComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly simTrigger$ = new Subject<void>();

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly tab = signal<'whatif' | 'per'>('whatif');
  readonly loadingSim = signal(false);
  readonly loadingPer = signal(false);
  readonly simData = signal<any>(null);
  readonly perData = signal<any>(null);

  horizonte = 24;
  deltaTemp = 0;
  ajusteCamas = 0;
  mixDaisy = 0;
  mixCushion = 0;
  mixNovelty = 0;

  readonly chartOptions = computed<EChartsOption>(() => {
    const d = this.simData();
    const serie = d?.serie || [];
    const cats = serie.map((r: any) => r.semana);
    const base = serie.map((r: any) => r.oferta_base);
    const sim = serie.map((r: any) => r.oferta_simulada);
    const plan = serie.map((r: any) => r.plan_maestro);
    return {
      tooltip: { trigger: 'axis' },
      legend: { data: ['Oferta Simulada', 'Oferta Base', 'Plan Maestro'], bottom: 0 },
      grid: { left: 56, right: 20, top: 24, bottom: 40 },
      xAxis: { type: 'category', data: cats },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => fmtInt(v) } },
      series: [
        { name: 'Oferta Simulada', type: 'bar', data: sim, itemStyle: { color: 'var(--tp-series-primary)' } },
        { name: 'Oferta Base', type: 'line', data: base, lineStyle: { type: 'dashed', width: 2 }, itemStyle: { color: 'var(--tp-series-secondary)' } },
        { name: 'Plan Maestro', type: 'line', data: plan, lineStyle: { width: 2.2 }, itemStyle: { color: 'var(--tp-state-warn)' } },
      ],
    };
  });

  ngOnInit(): void {
    this.simTrigger$.pipe(
      debounceTime(160),
      switchMap(() =>
        this.api.simularWhatIf({
          horizonte: this.horizonte,
          delta_temp_c: this.deltaTemp,
          ajuste_camas_pct: this.ajusteCamas,
          mix_flor_deltas: {
            daisy: this.mixDaisy,
            cushion: this.mixCushion,
            novelty: this.mixNovelty,
          },
        }).pipe(
          catchError((err) => {
            this.loadingSim.set(false);
            this.toast.error(err?.error?.detail || 'Error ejecutando simulación What-If');
            return of(null);
          }),
        ),
      ),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe((r) => {
      if (r) {
        this.simData.set(r);
        this.loadingSim.set(false);
      }
    });
    this.simular();
  }

  resetEscenario(): void {
    this.deltaTemp = 0;
    this.ajusteCamas = 0;
    this.mixDaisy = 0;
    this.mixCushion = 0;
    this.mixNovelty = 0;
    this.simular();
  }

  simular(): void {
    this.loadingSim.set(true);
    this.simTrigger$.next();
  }

  abrirPer(): void {
    this.tab.set('per');
    if (this.perData()) return;
    this.loadingPer.set(true);
    this.api.getPerAuditoria(24).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.perData.set(r);
        this.loadingPer.set(false);
      },
      error: (err) => {
        this.loadingPer.set(false);
        this.toast.error(err?.error?.detail || 'Error consultando auditoría PER 4 / PER 1');
      },
    });
  }

  exportarPerExcel(): void {
    this.api.exportPerAuditoriaExcel(24).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, 'Auditoria_PER4_PER1.xlsx'),
      error: () => this.toast.error('No se pudo exportar Auditoría PER 4 / PER 1'),
    });
  }
}

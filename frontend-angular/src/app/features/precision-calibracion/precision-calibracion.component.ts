import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { M02PrecisionResponse } from '../../core/models/sop.model';
import { GOAL_LINE_STYLES, chartTheme, crispLabelPill, crispTooltip, downloadBlob, fmtDec1, fmtInt, fmtPct, fmtSem } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';

@Component({
  selector: 'app-precision-calibracion',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [NgxEchartsDirective, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, SproutLoaderComponent],
  template: `

    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
        </div>
      }
      <div class="apex-kpi-grid">
        <app-kpi-card
          label="Ritmo por Clima"
          [value]="fmtDec1(d.pulso_termico?.delta_dias_promedio ?? 0) + ' días'"
          [delta]="d.pulso_estado || 'En Tiempo'"
          [subtitle]="'GDD: ' + fmtDec1(d.clima.gdd_acum_hoy ?? d.clima.gdd_semanal) + ((d.clima.gdd_dias_transcurridos ?? 7) < (d.clima.gdd_dias_total ?? 7) ? ' (' + d.clima.gdd_dias_transcurridos + '/' + (d.clima.gdd_dias_total ?? 7) + 'd · Proy. ' + fmtDec1(d.clima.gdd_semanal) + ')' : '') + ' · ' + fmtDec1(d.clima['lluvia_semanal_mm'] || 0) + ' mm lluvia'"
          icon="sun"
          accent="var(--tp-series-cap)"
          status="optimal" />
        <app-kpi-card
          label="Lotes Adelantados"
          [value]="fmtPct(d.pulso_termico?.pct_adelantados ?? 0)"
          [delta]="fmtInt(d.pulso_termico?.adelantados ?? 0) + ' lotes'"
          subtitle="Abren más de 1,5 días antes"
          icon="trend"
          accent="var(--tp-brand-primary)"
          status="optimal" />
        <app-kpi-card
          label="Lotes en Tiempo"
          [value]="fmtPct(d.pulso_termico?.pct_normales ?? 0)"
          [delta]="fmtInt(d.pulso_termico?.normales ?? 0) + ' lotes'"
          [subtitle]="'Atrasados: ' + fmtPct(d.pulso_termico?.pct_atrasados ?? 0) + ' (' + fmtInt(d.pulso_termico?.atrasados ?? 0) + ' lotes)'"
          icon="check"
          accent="var(--tp-series-secondary)"
          status="optimal" />
        <app-kpi-card
          label="Precisión Modelo Oficial"
          [value]="fmtPct(d.calibracion.global['wape_%'] || 0)"
          [delta]="'Bias ' + fmtDec1(d.calibracion.global['bias_%'] || 0) + '%'"
          [subtitle]="'α=' + d.calibracion.global.alpha + ' · ' + fmtInt(d.recepcion_diaria['total_registros'] || d.recepcion_diaria['registros'] || 0) + ' recep.'"
          icon="target"
          accent="var(--tp-state-warn)"
          [status]="d.status_wape || 'optimal'" />
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'calibracion'" (click)="tab.set('calibracion')">Calibración ML y Telemetría</button>
          <button type="button" [class.active]="tab() === 'foco'" (click)="abrirFoco()">Foco de Camas Piloto (WAPE)</button>
        </div>
        <div class="tab-tools">
          <label class="apex-btn" style="cursor:pointer;" [style.borderColor]="pilotoCargado() ? 'var(--ibcs-optimal)' : ''" title="Cargar Excel de Camas Piloto (.xlsx / .xls)">
            {{ pilotoCargado() ? '✓ Camas Piloto' : '↑ Camas Piloto' }}
            <input type="file" accept=".xls,.xlsx" (change)="onFileInput($event, 'piloto')" hidden />
          </label>
          <label class="apex-btn" style="cursor:pointer;" [style.borderColor]="recepcionCargada() ? 'var(--ibcs-optimal)' : ''" title="Cargar Excel de Recepción Diaria (.xls / .xlsx · auto-concilia PER4)">
            {{ recepcionCargada() ? '✓ Recepción Diaria' : '↑ Recepción Diaria' }}
            <input type="file" accept=".xls,.xlsx" (change)="onFileInput($event, 'recepcion')" hidden />
          </label>
          <button
            type="button"
            class="apex-btn primary"
            [disabled]="calLoading() || !puedeCalibrar()"
            [title]="puedeCalibrar() ? 'Ejecutar calibración ML' : 'Carga primero Camas Piloto y Recepción Diaria para habilitar'"
            (click)="calibrar()">
            {{ calLoading() ? 'Calibrando...' : 'Calibrar ML (2.000 iter.)' }}
          </button>
        </div>
      </div>

      @if (uploadMsg()) {
        <div class="strip-toast">
          <app-status-badge [label]="uploadMsg()" status="optimal" [dot]="true" />
        </div>
      }

      @if (tab() === 'calibracion') {
      <div class="cal-tab-wrap">
      <div class="m02-mid-grid">
        <div class="apex-card">
          <h3 class="card-title">Parámetros Fenológicos y Pesos Vigentes (SQLite)</h3>
          <p class="card-sub">Configuración activa en gobernanza y ponderación exponencial (α)</p>
          <div class="apex-table-wrap">
            <table class="apex-table params-tbl">
              <thead>
                <tr>
                  <th>Tipo / Ámbito</th>
                  <th class="num">Peso Reciente (α)</th>
                  <th class="num">Ciclos</th>
                  <th class="num">WAPE %</th>
                  <th class="num">Bias %</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                @for (row of wapeRows(); track row.flor) {
                  <tr>
                    <td><strong>{{ row.flor }}</strong></td>
                    <td class="num tabular-nums">{{ fmtPct(row.ponderacion) }} <span class="alpha-chip">(α={{ row.alpha }})</span></td>
                    <td class="num tabular-nums">{{ fmtInt(row.ciclos) }}</td>
                    <td class="num tabular-nums"><strong>{{ fmtPct(row.wape) }}</strong></td>
                    <td class="num tabular-nums">{{ fmtDec1(row.bias) }}%</td>
                    <td>
                      <app-status-badge
                        [label]="row.estado_label"
                        [status]="row.status" />
                    </td>
                  </tr>
                } @empty {
                  <tr>
                    <td colspan="6" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                      Sin parámetros WAPE disponibles para el filtro actual.
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>

        <app-ibcs-chart-wrapper
          class="stretch-card"
          [title]="'WAPE Vigente vs Meta S&OP (' + fmtDec1(d.meta_wape_pct) + '%)'"
          [subtitle]="'Comparativa contra el umbral parametrizado (' + fmtDec1(d.meta_wape_pct) + '%)'"
          [options]="wapeChart()"
          [height]="195" />
      </div>

      @if (yoyData(); as yoy) {
        <div class="apex-card yoy-card" style="margin-top: 12px;">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Comparativo Histórico entre Años ({{ yoy.anio_prev }} vs {{ yoy.anio_curr }})</h3>
              <p class="card-sub" style="margin-bottom: 0;">
                {{ yoy.anio_prev }}: <strong>{{ fmtInt(yoy.vol_prev) }}</strong> · {{ yoy.anio_curr }}: <strong>{{ fmtInt(yoy.vol_curr) }}</strong> tallos (ISO 1..{{ yoy.semanas.length }})
              </p>
            </div>
            <div class="yoy-tools">
              <app-status-badge
                [label]="(yoy.delta_pct >= 0 ? '+' : '') + fmtDec1(yoy.delta_pct) + '% YoY'"
                [status]="yoy.delta_pct >= 0 ? 'optimal' : 'warning'"
                [dot]="true" />
              <div class="apex-segmented">
                <button type="button" [class.active]="florYoy() === ''" (click)="filtrarYoy('')">Todas</button>
                @for (fl of d.flores_disponibles || []; track fl) {
                  <button type="button" [class.active]="florYoy() === fl" (click)="filtrarYoy(fl)">{{ fl }}</button>
                }
              </div>
            </div>
          </div>
          <div echarts [options]="yoyChart()" [initOpts]="{ renderer: 'svg' }" [autoResize]="true" class="yoy-echarts"></div>
        </div>
      }
      </div>
      } @else {
        <div class="foco-grid">
        <div class="apex-card foco-card">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Plano de Camas Piloto (Bloques &ge; 90% Sembrados)</h3>
              <p class="card-sub" style="margin-bottom: 0;">
                @if (planoPiloto(); as pl) {
                  <span>{{ fmtSem(pl.semana_iso) }} · Ocupación finca {{ fmtPct(pl.ocupacion_finca_pct) }} (&times;2 Top 5 WAPE, &times;1 resto) · <strong>{{ pl.total_camas }} camas</strong> en {{ pl.bloques }} bloque(s) [{{ (pl.bloques_aptos || []).join(', ') }}]</span>
                } @else {
                  <span>Selecciona aleatoriamente camas piloto en bloques &ge; 90% sembrados</span>
                }
              </p>
            </div>
            <div class="yoy-tools" style="flex-wrap: wrap;">
              <select class="apex-select" [value]="planoBloque()" (change)="setPlanoBloque($event)">
                <option value="">Todos los bloques (&ge;90%)</option>
                @for (b of (planoPiloto()?.bloques_aptos || []); track b) {
                  <option [value]="b">Bloque {{ b }}</option>
                }
              </select>
              <label class="plano-chk">
                <input type="checkbox" [checked]="planoVig()" (change)="togglePlanoVig($event)" />
                <span>Incluir Vigilancia</span>
              </label>
              <label class="plano-chk">
                <input type="checkbox" [checked]="planoEst()" (change)="togglePlanoEst($event)" />
                <span>Incluir Estables</span>
              </label>
              <button type="button" class="apex-btn" (click)="resortearPlano()">Re-sortear</button>
              <button type="button" class="apex-btn primary" [disabled]="!planoPiloto()?.items?.length" (click)="planoPreview.set(true)">Previsualizar</button>
            </div>
          </div>
          @if (planoPiloto()?.items?.length) {
            <div class="apex-table-wrap foco-scroll">
              <table class="apex-table foco-tbl">
                <thead>
                  <tr>
                    <th>Bloque</th>
                    <th>Nave</th>
                    <th>Lado</th>
                    <th>Cama</th>
                    <th>Variedad</th>
                    <th>Flor</th>
                    <th>F. Siembra</th>
                    <th>Corte Est.</th>
                    <th class="num">Plantas</th>
                    <th class="num">WAPE %</th>
                    <th class="num">Cand.</th>
                    <th class="prio-col">Prioridad</th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of planoPiloto()!.items; track row.bloque + '-' + row.cama + '-' + row.variedad) {
                    <tr>
                      <td><strong>{{ row.bloque }}</strong></td>
                      <td>{{ row.nave }}</td>
                      <td>{{ row.lado }}</td>
                      <td><strong>{{ row.cama }}</strong></td>
                      <td><strong>{{ row.variedad }}</strong></td>
                      <td>{{ row.flor }}</td>
                      <td>{{ row.fecha_siembra }}</td>
                      <td>{{ row.fecha_corte_est }}</td>
                      <td class="num tabular-nums">{{ fmtInt(row.plantas) }}</td>
                      <td class="num tabular-nums">{{ row.wape_pct !== null && row.wape_pct !== undefined ? fmtPct(row.wape_pct) : 'N/A' }}</td>
                      <td class="num tabular-nums">{{ row.camas_disponibles }}</td>
                      <td class="prio-col">
                        <app-status-badge
                          [label]="row.nivel"
                          [status]="row.nivel === 'PRIORITARIA' ? 'warning' : (row.nivel === 'ESTABLE' ? 'optimal' : 'neutral')" />
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else if (planoErr()) {
            <div class="retry-banner" role="alert">
              <span>{{ planoErr() }}</span>
              <button type="button" class="apex-btn" (click)="cargarPlano()">Reintentar</button>
            </div>
          } @else {
            <div class="loading-box">No hay siembras recientes que cumplan los filtros seleccionados.</div>
          }
        </div>

        <div class="apex-card foco-card">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Foco de Camas Piloto por Variedad (WAPE últimas 12 sem.)</h3>
              <p class="card-sub" style="margin-bottom: 0;">
                Prioriza la captura en variedades de alta dispersión y libera mano de obra en variedades estables
              </p>
            </div>
            <div class="yoy-tools">
              <app-status-badge [label]="focoResumen().prioritarias + ' prioritarias'" status="warning" [dot]="true" />
              <app-status-badge [label]="focoResumen().estables + ' estables omitibles'" status="optimal" [dot]="true" />
            </div>
          </div>
          @if (focoPiloto().length > 0) {
            <div class="apex-table-wrap foco-scroll">
              <table class="apex-table foco-tbl">
                <thead>
                  <tr>
                    <th>Variedad</th>
                    <th>Flor</th>
                    <th class="num">Sem.</th>
                    <th class="num">WAPE %</th>
                    <th class="num">Últ. Desvío</th>
                    <th>Acción Piloto</th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of focoPiloto(); track row.variedad) {
                    <tr>
                      <td><strong>{{ row.variedad }}</strong></td>
                      <td>{{ row.flor }}</td>
                      <td class="num tabular-nums">{{ row.semanas }}</td>
                      <td class="num tabular-nums"><strong>{{ fmtPct(row.wape_pct) }}</strong></td>
                      <td class="num tabular-nums">{{ (row.ultima_desv_pct >= 0 ? '+' : '') + fmtDec1(row.ultima_desv_pct) }}%</td>
                      <td [title]="row.accion">
                        <app-status-badge
                          [label]="shortPilotoAccion(row.accion, row.nivel)"
                          [status]="row.nivel === 'PRIORITARIA' ? 'warning' : (row.nivel === 'ESTABLE' ? 'optimal' : 'neutral')" />
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="loading-box">Sin datos suficientes de PER4 vs Recepción Diaria para calcular foco por variedad.</div>
          }
        </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p style="margin:0 0 10px;">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">
        <app-sprout-loader size="md" label="Cargando telemetría de precisión y calibración..." />
      </div>
    }

    @if (planoPreview() && planoPiloto(); as pl) {
      <div class="plano-modal-backdrop" (click)="planoPreview.set(false)">
        <div class="plano-modal" (click)="$event.stopPropagation()">
          <div class="plano-modal-head">
            <div>
              <h3>Previsualización — Plano de Camas Piloto ({{ fmtSem(pl.semana_iso) }})</h3>
              <p>
                {{ pl.bloque_filtro ? ('Bloque ' + pl.bloque_filtro) : ('Bloques ' + (pl.bloques_aptos || []).join(', ')) }}
                · <strong>{{ pl.total_camas }} camas</strong>
                · Ocupación finca {{ fmtPct(pl.ocupacion_finca_pct) }} (&times;2 Top 5 WAPE, &times;1 resto)
              </p>
            </div>
            <div class="yoy-tools">
              <button type="button" class="apex-btn" (click)="imprimirPlano()">Imprimir</button>
              <button type="button" class="apex-btn primary" (click)="descargarPlano()">Descargar Excel</button>
              <button type="button" class="apex-btn" (click)="planoPreview.set(false)">Cerrar</button>
            </div>
          </div>
          <div class="plano-modal-body">
            <table class="apex-table">
              <thead>
                <tr>
                  <th>Bloque</th>
                  <th>Nave</th>
                  <th>Lado</th>
                  <th>Cama</th>
                  <th>Variedad</th>
                  <th>Flor</th>
                  <th>F. Siembra</th>
                  <th>Corte Est.</th>
                  <th class="num">Plantas</th>
                  <th class="num">WAPE %</th>
                  <th>Nivel Foco</th>
                </tr>
              </thead>
              <tbody>
                @for (row of pl.items; track row.bloque + '-' + row.cama + '-' + row.variedad) {
                  <tr>
                    <td><strong>{{ row.bloque }}</strong></td>
                    <td>{{ row.nave }}</td>
                    <td>{{ row.lado }}</td>
                    <td><strong>{{ row.cama }}</strong></td>
                    <td><strong>{{ row.variedad }}</strong></td>
                    <td>{{ row.flor }}</td>
                    <td>{{ row.fecha_siembra }}</td>
                    <td>{{ row.fecha_corte_est }}</td>
                    <td class="num">{{ fmtInt(row.plantas) }}</td>
                    <td class="num">{{ row.wape_pct !== null && row.wape_pct !== undefined ? fmtPct(row.wape_pct) : 'N/A' }}</td>
                    <td>{{ row.nivel }}</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      </div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .cal-tab-wrap { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .foco-grid {
      display: grid;
      grid-template-columns: 1.45fr 1fr;
      gap: 12px;
      flex: 1;
      min-height: 0;
      @media (max-width: 1150px) { grid-template-columns: 1fr; grid-template-rows: 1fr 1fr; }
    }
    .foco-card {
      display: flex;
      flex-direction: column;
      min-height: clamp(260px, 42dvh, 540px);
    }
    @media (max-width: 960px) {
      :host, .cal-tab-wrap { height: auto; overflow: visible; }
      .foco-grid { overflow: visible; }
      .foco-card { min-height: 340px; max-height: 68vh; }
      .yoy-echarts { min-height: 220px; }
    }
    .subtabs-wrap {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      border-bottom: 1px solid var(--apex-border); margin: 8px 0 10px; flex-wrap: wrap;
    }
    .subtabs-bar {
      display: flex; gap: 18px; flex-wrap: wrap;
      button {
        background: transparent; border: 0; border-bottom: 2px solid transparent; padding: 4px 2px 8px;
        font-size: 13px; font-weight: 600; color: var(--apex-muted-fg); cursor: pointer;
        &.active { color: var(--apex-fg); border-bottom-color: var(--apex-primary); }
      }
    }
    .tab-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; padding-bottom: 4px; }
    .m02-mid-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      align-items: stretch;
      @media (max-width: 1100px) { grid-template-columns: 1fr; }
    }
    .card-title { margin: 0; font-size: 14.5px; font-weight: 600; }
    .card-sub { margin: 2px 0 10px; font-size: 12px; color: var(--apex-muted-fg); }
    .strip-toast { display: flex; justify-content: flex-end; margin: 0 0 8px; }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .yoy-card {
      margin-top: 10px;
      padding: 10px 14px 8px;
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .yoy-echarts { flex: 1; min-height: 140px; width: 100%; }
    .yoy-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 4px; }
    .yoy-tools {
      display: flex; align-items: center; gap: 8px;
      .apex-segmented button.active {
        background: var(--apex-primary);
        color: #ffffff;
        border-color: var(--apex-primary);
        font-weight: 700;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.14);
      }
    }
    .params-tbl th, .params-tbl td { padding: 9px 12px; white-space: nowrap; }
    .alpha-chip { color: var(--text-muted); font-size: 11.5px; margin-left: 2px; }
    .foco-scroll {
      flex: 1;
      min-height: 0;
      overflow: auto;
      margin-top: 8px;
      border: 1px solid var(--border-subtle);
      border-radius: 8px;
      scrollbar-gutter: stable;
      thead th { position: sticky; top: 0; z-index: 1; background: var(--bg-subtle); }
    }
    .foco-tbl th, .foco-tbl td {
      padding: 7px 8px;
      font-size: 12px;
      white-space: nowrap;
    }
    .prio-col { min-width: 102px; white-space: nowrap; }
    .plano-chk {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      height: var(--apex-ctrl-h);
      padding: 0 10px;
      border-radius: 8px;
      background: var(--bg-subtle);
      border: 1px solid var(--border-subtle);
      font-size: 12px;
      font-weight: 500;
      color: var(--text-primary);
      cursor: pointer;
      white-space: nowrap;
      input { accent-color: var(--apex-primary); margin: 0; cursor: pointer; }
    }
    .apex-select {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 7px; padding: 5px 8px; font-size: 12px;
    }
    .plano-modal-backdrop {
      position: fixed; inset: 0; background: var(--modal-backdrop); z-index: 1200;
      display: flex; align-items: center; justify-content: center; padding: 20px;
    }
    .plano-modal {
      background: var(--apex-card); border: 1px solid var(--apex-border); border-radius: 12px;
      width: min(1050px, 96vw); max-height: 86vh; display: flex; flex-direction: column; overflow: hidden;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
    }
    .plano-modal-head {
      display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
      padding: 14px 18px; border-bottom: 1px solid var(--apex-border);
      h3 { margin: 0; font-size: 15px; font-weight: 700; }
      p { margin: 3px 0 0; font-size: 12px; color: var(--apex-muted-fg); }
    }
    .plano-modal-body {
      flex: 1; min-height: 0; overflow-y: auto; padding: 12px 18px 18px;
      thead th { position: sticky; top: 0; z-index: 1; background: var(--apex-card); }
    }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
  `]
})
export class PrecisionCalibracionComponent implements OnInit {
  private readonly api = inject(SopApiService);
  readonly data = signal<M02PrecisionResponse | null>(null);
  readonly errorMsg = signal<string | null>(null);
  readonly planoErr = signal<string | null>(null);
  readonly uploadMsg = signal('');
  readonly calLoading = signal(false);
  readonly florYoy = signal('');
  readonly tab = signal<'calibracion' | 'foco'>('calibracion');
  readonly planoPiloto = signal<any>(null);
  readonly planoVig = signal(true);
  readonly planoEst = signal(false);
  readonly planoSeed = signal(0);
  readonly planoBloque = signal('');
  readonly planoPreview = signal(false);
  readonly pilotoCargado = signal(false);
  readonly recepcionCargada = signal(false);
  readonly puedeCalibrar = computed(() => this.pilotoCargado() && this.recepcionCargada());

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly yoyData = computed<any>(() => {
    const d: any = this.data();
    const y = d?.comparativo_yoy;
    return y?.semanas?.length ? y : null;
  });

  readonly focoPiloto = computed<any[]>(() => {
    const d: any = this.data();
    return d?.foco_piloto_variedades || [];
  });

  readonly focoResumen = computed(() => (this.data() as any)?.foco_resumen ?? { prioritarias: 0, estables: 0 });

  readonly yoyChart = computed<EChartsOption>(() => {
    const y = this.yoyData();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!y) return {};
    const { axisClr, gridClr, tpCap, tpSecondary, tpWarn, yAxisFormatCompact } = chartTheme(dark);
    const curr: number[] = (y.serie_curr || []).map((v: any) => Number(v || 0));
    const prev: number[] = (y.serie_prev || []).map((v: any) => Number(v || 0));
    const peakIdx = new Set<number>();
    const sorted = curr.map((v, i) => ({ v, i })).sort((a, b) => b.v - a.v);
    for (const item of sorted) {
      if (Array.from(peakIdx).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIdx.add(item.i);
        if (peakIdx.size === 2) break;
      }
    }
    const maxVal = Math.max(...curr, ...prev, 1);
    const yMax = Math.ceil((maxVal * 1.24) / 100000) * 100000;
    return {
      animationDuration: 260,
      animationDurationUpdate: 160,
      tooltip: {
        ...crispTooltip(dark, 'axis'),
        formatter: (params: any) => {
          const items = (Array.isArray(params) ? params : [params]).filter((p: any) => p.seriesName !== '_yoy_labels');
          if (!items.length) return '';
          const lines = [`<div style="font-weight:700;margin-bottom:4px;">${items[0].axisValue}</div>`];
          for (const it of items) {
            lines.push(`<div>${it.marker} ${it.seriesName}: <b>${fmtInt(Number(it.value || 0))}</b></div>`);
          }
          return lines.join('');
        },
      },
      legend: { top: 0, data: [`Año ${y.anio_prev}`, `Año ${y.anio_curr}`], textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 52, right: 24, top: 38, bottom: 26 },
      xAxis: { type: 'category', boundaryGap: true, data: y.semanas, axisLabel: { color: axisClr, fontSize: 10, interval: 2 } },
      yAxis: { type: 'value', max: yMax, axisLabel: { color: axisClr, fontSize: 10, formatter: yAxisFormatCompact }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        { name: `Año ${y.anio_prev}`, type: 'line', smooth: 0.25, symbol: 'none', lineStyle: { color: tpCap, width: 2, type: 'dashed' }, data: y.serie_prev },
        {
          name: `Año ${y.anio_curr}`,
          type: 'line',
          smooth: 0.25,
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIdx.has(p.dataIndex) ? 5 : 0),
          lineStyle: { color: tpSecondary, width: 2.5 },
          label: { show: false },
          data: y.serie_curr,
        },
        {
          name: '_yoy_labels',
          type: 'line',
          symbol: 'none',
          lineStyle: { width: 0, opacity: 0 },
          silent: true,
          tooltip: { show: false },
          z: 10,
          data: curr.map((v, i) => {
            if (!peakIdx.has(i)) return v;
            const anchor = Math.max(v, prev[i] || 0);
            return {
              value: anchor,
              label: {
                show: true,
                position: 'top',
                distance: 8,
                offset: [0, -4],
                fontSize: 10,
                fontWeight: 700,
                ...crispLabelPill(dark, tpWarn),
                formatter: `${Math.round(v / 1000)}k`,
              },
            };
          }),
        },
      ],
    };
  });

  readonly wapeRows = computed(() => this.data()?.wape_tabla || []);

  readonly wapeChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    const rows = this.wapeRows();
    if (!d || !rows.length) return {};
    const { axisClr, gridClr, tpPrimary, tpCap, tpWarn, tpDanger } = chartTheme(dark);
    const meta = Number(d.meta_wape_pct || 20);
    const yMax = Math.max(30, Math.ceil((Math.max(...rows.map(r => r.wape || 0), meta) * 1.18) / 5) * 5);
    return {
      animationDuration: 260,
      animationDurationUpdate: 160,
      tooltip: {
        ...crispTooltip(dark, 'axis'),
        formatter: (params: any) => {
          const it = Array.isArray(params) ? params[0] : params;
          if (!it) return '';
          const v = Number(it.value || 0);
          const diff = v - meta;
          const badge = v <= meta
            ? `<span style="color:${tpPrimary};font-weight:700;">En Meta (${fmtDec1(diff)} pp)</span>`
            : `<span style="color:${tpWarn};font-weight:700;">Sobre Meta (+${fmtDec1(diff)} pp)</span>`;
          return `<div style="font-weight:700;margin-bottom:4px;">${it.name}</div>`
            + `<div>${it.marker} WAPE: <b>${fmtDec1(v)}%</b></div>`
            + `<div style="font-size:11px;margin-top:2px;">Meta S&amp;OP: ${fmtDec1(meta)}% · ${badge}</div>`;
        },
      },
      grid: { left: 46, right: 94, top: 26, bottom: 24 },
      xAxis: { type: 'category', data: rows.map(r => r.flor), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', max: yMax, axisLabel: { color: axisClr, formatter: '{value}%' }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'WAPE %',
          type: 'bar',
          barWidth: 42,
          label: {
            show: true,
            position: 'top',
            distance: 6,
            formatter: (p: any) => `${fmtDec1(Number(p.value || 0))}%`,
            fontWeight: 700,
            ...crispLabelPill(dark),
            padding: [2, 5],
          },
          data: rows.map(r => {
            const v = Number((r.wape ?? 0).toFixed(1));
            const over = v > meta;
            const maxWape = Math.max(...rows.map(x => Number(x.wape ?? 0)));
            const isCritical = over && v >= maxWape && maxWape > 0;
            const barColor = isCritical ? tpDanger : (over ? tpCap : tpPrimary);
            return {
              value: v,
              itemStyle: {
                color: barColor,
                borderColor: isCritical ? tpDanger : 'transparent',
                borderWidth: isCritical ? 1.5 : 0,
                borderRadius: [4, 4, 0, 0],
              },
            };
          }),
          markLine: {
            symbol: 'none',
            silent: true,
            animation: false,
            label: {
              position: 'end',
              distance: 10,
              formatter: `Meta ${fmtDec1(d.meta_wape_pct)}%`,
              fontWeight: 700,
              ...crispLabelPill(dark, tpCap),
              padding: [3, 7],
            },
            lineStyle: GOAL_LINE_STYLES.cap(tpCap),
            data: [{ yAxis: d.meta_wape_pct }],
          },
        },
      ],
    };
  });

  private readonly load$ = new Subject<string>();
  private readonly loadPlano$ = new Subject<void>();

  constructor() {
    this.load$
      .pipe(
        switchMap((flor) => {
          this.errorMsg.set(null);
          return this.api.getM02Precision(flor || undefined).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Calibración & Precisión. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res: any) => {
        if (res) this.data.set(res);
      });

    this.loadPlano$
      .pipe(
        switchMap(() => {
          this.planoErr.set(null);
          return this.api.getM02PlanoPiloto({
            incluirVigilancia: this.planoVig(),
            incluirEstables: this.planoEst(),
            seedOffset: this.planoSeed(),
            bloque: this.planoBloque() || undefined,
          }).pipe(
            catchError(() => {
              this.planoErr.set('No se pudo cargar el Plano de Camas Piloto. Verifica la conexión.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (res) this.planoPiloto.set(res);
      });
  }

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    this.load$.next(this.florYoy());
  }

  filtrarYoy(flor: string): void {
    this.florYoy.set(flor);
    this.cargar();
  }

  abrirFoco(): void {
    this.tab.set('foco');
    if (!this.planoPiloto()) {
      this.cargarPlano();
    }
  }

  cargarPlano(): void {
    this.loadPlano$.next();
  }

  setPlanoBloque(ev: Event): void {
    this.planoBloque.set((ev.target as HTMLSelectElement).value);
    this.cargarPlano();
  }

  imprimirPlano(): void {
    window.print();
  }

  togglePlanoVig(ev: Event): void {
    this.planoVig.set((ev.target as HTMLInputElement).checked);
    this.cargarPlano();
  }

  togglePlanoEst(ev: Event): void {
    this.planoEst.set((ev.target as HTMLInputElement).checked);
    this.cargarPlano();
  }

  resortearPlano(): void {
    this.planoSeed.update(v => v + 1);
    this.cargarPlano();
  }

  shortPilotoAccion(accion?: string, nivel?: string): string {
    const n = (nivel || '').toUpperCase();
    if (n === 'PRIORITARIA') return 'Alta dispersión';
    if (n === 'ESTABLE') return 'Estable · Omitible';
    if (n === 'VIGILANCIA') return 'Vigilancia';
    const raw = (accion || '').trim();
    return raw.length > 22 ? raw.slice(0, 20) + '…' : raw || 'Monitoreo';
  }

  descargarPlano(): void {
    const b = this.planoBloque();
    this.api.exportM02PlanoPiloto({
      incluirVigilancia: this.planoVig(),
      incluirEstables: this.planoEst(),
      seedOffset: this.planoSeed(),
      bloque: b || undefined,
    }).subscribe(blob => {
      downloadBlob(blob, `Plano_Camas_Piloto_${this.planoPiloto()?.semana_iso || 'S'}${b ? '_B' + b : ''}.xlsx`);
    });
  }

  private formatCalAutoMsg(base: string, cal: any): string {
    if (cal?.ejecutada) {
      return `${base} · Calibración ML automática ejecutada (${fmtInt(cal.iteraciones || 2000)} iter.)`;
    }
    if (cal?.pendiente === 'recepcion') {
      return `${base} · Falta Recepción Diaria para calibrar automáticamente`;
    }
    if (cal?.pendiente === 'piloto') {
      return `${base} · Falta Camas Piloto para calibrar automáticamente`;
    }
    return base;
  }

  onFileInput(ev: Event, kind: 'piloto' | 'recepcion'): void {
    const inp = ev.target as HTMLInputElement;
    const file = inp.files?.[0];
    if (!file) return;
    if (kind === 'piloto') this.onUploadPiloto(file);
    else this.onUpload(file);
    inp.value = '';
  }

  onUploadPiloto(file: File): void {
    this.uploadMsg.set('Integrando Camas Piloto ' + file.name + '...');
    this.api.uploadCamasPiloto(file).subscribe({
      next: res => {
        this.pilotoCargado.set(true);
        const base = res.mensaje || `Camas Piloto integradas: ${res.archivo}`;
        this.uploadMsg.set(this.formatCalAutoMsg(base, res.calibracion_auto));
        this.cargar();
      },
      error: (err) => this.uploadMsg.set(err?.error?.detail || 'Error al procesar Camas Piloto'),
    });
  }

  onUpload(file: File): void {
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadRecepcionDiaria(file).subscribe({
      next: res => {
        this.recepcionCargada.set(true);
        const concOk = Array.isArray(res.conciliacion_per4) && res.conciliacion_per4.some((c: any) => c?.status === 'success');
        const base = concOk ? `Ingesta completada: ${res.archivo} · PER4 conciliado` : `Ingesta completada: ${res.archivo}`;
        this.uploadMsg.set(this.formatCalAutoMsg(base, res.calibracion_auto));
        this.cargar();
      },
      error: (err) => this.uploadMsg.set(err?.error?.detail || 'Error al procesar archivo Excel'),
    });
  }

  calibrar(): void {
    this.calLoading.set(true);
    this.uploadMsg.set('Ejecutando calibración ML (2.000 iteraciones Walk-Forward)...');
    this.api.calibrarMl(2000).subscribe({
      next: () => {
        this.calLoading.set(false);
        this.uploadMsg.set('Calibración ML guardada en SQLite');
        this.cargar();
      },
      error: (err) => {
        this.calLoading.set(false);
        this.uploadMsg.set(err?.error?.detail || 'Error en calibración ML');
      },
    });
  }
}

import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { M02PrecisionResponse, IbcsStatus } from '../../core/models/sop.model';
import { GOAL_LINE_STYLES, chartTheme, crispLabelPill, crispTooltip, downloadBlob, fmtDec1, fmtInt, fmtPct, fmtSem } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ExcelUploadBtnComponent } from '../../shared/excel-upload-btn/excel-upload-btn.component';
import { ToastService } from '../../shared/toast/toast.service';
import { MoreMenuComponent } from '../../shared/more-menu/more-menu.component';

@Component({
  selector: 'app-precision-calibracion',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [NgxEchartsDirective, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, SproutLoaderComponent, ExcelUploadBtnComponent, MoreMenuComponent],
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
          label="Ritmo por Clima (días)"
          [value]="fmtDec1(d.pulso_termico?.delta_dias_promedio ?? 0)"
          [delta]="d.pulso_estado || 'En Tiempo'"
          [subtitle]="'GDD ' + fmtDec1(d.clima.gdd_acum_hoy ?? d.clima.gdd_semanal) + ' · ' + fmtDec1(d.clima['lluvia_semanal_mm'] || 0) + ' mm'"
          icon="sun"
          accent="var(--tp-series-cap)"
          status="optimal" />
        <app-kpi-card
          label="Lotes Adelantados"
          [value]="fmtPct(d.pulso_termico?.pct_adelantados ?? 0)"
          [delta]="fmtInt(d.pulso_termico?.adelantados ?? 0) + ' lotes'"
          icon="trend"
          accent="var(--tp-brand-primary)"
          status="optimal" />
        <app-kpi-card
          label="Lotes en Tiempo"
          [value]="fmtPct(d.pulso_termico?.pct_normales ?? 0)"
          [delta]="fmtInt(d.pulso_termico?.normales ?? 0) + ' lotes'"
          [subtitle]="'Atrasados: ' + fmtPct(d.pulso_termico?.pct_atrasados ?? 0)"
          icon="check"
          accent="var(--tp-series-secondary)"
          status="optimal" />
        <app-kpi-card
          label="Error real del pronóstico (WAPE)"
          [value]="precisionGlobalTxt()"
          [delta]="precSuficiente() ? ('Ajuste cal. ' + fmtPct(d.calibracion.global['wape_%'] || 0)) : 'Sin datos suficientes'"
          [subtitle]="precisionPeriodoTxt()"
          icon="target"
          accent="var(--tp-state-warn)"
          [status]="precisionStatus()" />
      </div>

      <div class="subtabs-wrap u-mt-8">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'calibracion'" (click)="tab.set('calibracion')">Calibración ML y Telemetría</button>
          <button type="button" [class.active]="tab() === 'foco'" (click)="abrirFoco()">Foco de Camas Piloto (WAPE)</button>
          <button type="button" [class.active]="tab() === 'per'" (click)="abrirPer()">Auditoría PER 4 / PER 1 · Banda 95–110%</button>
        </div>
        <div class="tab-tools">
          <app-excel-upload-btn
            [label]="pilotoCargado() ? '✓ Camas Piloto' : '↑ Camas Piloto'"
            busyLabel="Integrando..."
            tooltip="Cargar Excel de Camas Piloto (.xlsx / .xls)"
            confirmTitle="Confirmar carga de Camas Piloto"
            confirmSuffix="¿Integrar camas piloto?"
            [busy]="uploadingPiloto()"
            (fileConfirmed)="onUploadPiloto($event)" />
          <app-excel-upload-btn
            [label]="recepcionCargada() ? '✓ Recepción Diaria' : '↑ Recepción Diaria'"
            busyLabel="Procesando..."
            tooltip="Cargar Excel de Recepción Diaria (.xls / .xlsx · auto-concilia PER4)"
            confirmTitle="Confirmar carga de Recepción Diaria"
            confirmSuffix="¿Procesar e integrar los datos?"
            [busy]="uploadingRecep()"
            (fileConfirmed)="onUpload($event)" />
          <button
            type="button"
            class="apex-btn primary"
            [disabled]="calLoading() || !puedeCalibrar()"
            [title]="puedeCalibrar() ? 'Recalibrar modelo de proyección' : 'Carga primero Camas Piloto y Recepción Diaria para habilitar'"
            (click)="calibrar()">
            {{ calLoading() ? 'Recalibrando...' : 'Recalibrar Modelo' }}
          </button>
        </div>
      </div>

      @if ((calLoading() || uploadingPiloto() || uploadingRecep()) && uploadMsg()) {
        <div class="strip-toast">
          <app-status-badge [label]="uploadMsg()" status="optimal" [dot]="true" />
        </div>
      }

      @if (tab() === 'calibracion') {
      <div class="cal-tab-wrap">
      <div class="apex-card" style="margin-bottom:12px;">
        <h3 class="card-title">Error real del pronóstico (WAPE)</h3>
        <p class="card-sub">{{ precisionPeriodoTxt() }}</p>
        <p class="card-sub">WAPE = Σ|real−estimado| / Σ(real) de las últimas 12 semanas ISO cerradas. No es el error de ajuste de la calibración.</p>
        @if (!precSuficiente()) {
          <app-status-badge label="Sin datos suficientes (se requieren 4 o más semanas)" status="warning" />
        } @else {
          <div class="apex-table-wrap">
            <table class="apex-table">
              <thead>
                <tr>
                  <th>Flor</th>
                  <th class="num">Error real (WAPE %)</th>
                  <th class="num">Semanas</th>
                  <th class="num">Variedades</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                @for (row of precisionRows(); track row.flor) {
                  <tr>
                    <td><strong>{{ row.flor }}</strong></td>
                    <td class="num tabular-nums"><strong>{{ row.wape !== null && row.wape !== undefined ? fmtPct(row.wape) : 'Sin datos' }}</strong></td>
                    <td class="num tabular-nums">{{ fmtInt(row.semanas_usadas) }}</td>
                    <td class="num tabular-nums">{{ fmtInt(row.n_variedades) }}</td>
                    <td><app-status-badge [label]="row.estado_label" [status]="row.status === 'insufficient' ? 'warning' : row.status" /></td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        }
        @if (precisionSinRecepTxt()) { <p class="card-sub" style="margin-top:6px;">{{ precisionSinRecepTxt() }}</p> }
      </div>
      <div class="m02-mid-grid">
        <div class="apex-card">
          <h3 class="card-title">Parámetros Fenológicos y Pesos Vigentes</h3>
          <p class="card-sub">Configuración activa en gobernanza y ponderación exponencial (α). La columna muestra el <strong>ajuste de calibración</strong> (error sobre los datos usados para elegir los parámetros), no el error real del pronóstico.</p>
          <div class="apex-table-wrap">
            <table class="apex-table params-tbl">
              <thead>
                <tr>
                  <th>Tipo / Ámbito</th>
                  <th class="num">Peso Reciente (<span style="text-transform:none">α</span>)</th>
                  <th class="num">Ciclos</th>
                  <th class="num">Ajuste cal. %</th>
                  <th class="num">Bias %</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                @for (row of wapeRowsUi(); track row.flor) {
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
                    <td colspan="6" class="u-empty-cell">
                      Sin parámetros WAPE disponibles para el filtro actual.
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
          <div class="agro-telemetry-bar">
            <div class="agro-chip">
              <span class="agro-lbl">DLI Inv.</span>
              <strong>{{ fmtDec1(d.clima.dli_invernadero_mol || 0) }} mol/m²/d</strong>
              <app-status-badge
                [label]="d.clima.riesgo_calibre_label || 'Sin datos DLI'"
                [status]="d.clima.riesgo_calibre === 'alto' ? 'critical' : (d.clima.riesgo_calibre === 'moderado' ? 'warning' : 'optimal')" />
            </div>
            <div class="agro-chip">
              <span class="agro-lbl">DIF (3–4 sem)</span>
              <strong>{{ fmtDec1(d.clima.dif_prom_c || 0) }} °C</strong>
              <app-status-badge
                [label]="d.clima.alerta_dif_label || 'Sin datos DIF'"
                [status]="d.clima.alerta_dif ? 'warning' : 'optimal'" />
            </div>
            <div class="agro-chip">
              <span class="agro-lbl">Heat Delay</span>
              <strong>{{ fmtInt(d.pulso_termico?.heat_delay_lotes || 0) }} lotes</strong>
              <app-status-badge
                [label]="(d.pulso_termico?.heat_delay_lotes || 0) > 0 ? 'Alerta Inducción SD' : 'Sin Retraso'"
                [status]="(d.pulso_termico?.heat_delay_lotes || 0) > 0 ? 'warning' : 'optimal'" />
            </div>
          </div>
        </div>

        <app-ibcs-chart-wrapper
          class="stretch-card"
          [title]="'Ajuste de calibración vs Meta S&OP (' + fmtDec1(d.meta_wape_pct) + '%)'"
          [subtitle]="'Error de ajuste por flor contra el umbral parametrizado (' + fmtDec1(d.meta_wape_pct) + '%). El error real del pronóstico se muestra arriba.'"
          [options]="wapeChart()"
          [height]="195" />
      </div>

      @if (yoyData(); as yoy) {
        <div class="apex-card yoy-card" style="margin-top: 12px;">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Comparativo Histórico entre Años ({{ yoy.anio_prev }} vs {{ yoy.anio_curr }})</h3>
              <p class="card-sub u-mb-0">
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
      } @else if (tab() === 'foco') {
        <div class="foco-grid">
        <div class="apex-card foco-card">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Foco de Camas Piloto por Variedad (WAPE últimas 12 sem.)</h3>
              <p class="card-sub u-mb-0">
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

        <div class="apex-card foco-card">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Plano de Camas Piloto (Neyman + Dispersión)</h3>
              <p class="card-sub u-mb-0">
                @if (planoPiloto(); as pl) {
                  <strong>{{ pl.total_camas }}</strong> / {{ pl.max_camas_activas || 30 }} camas · máx {{ pl.max_camas_bloque || 8 }}/bloque · {{ pl.bloques || 0 }} bloques
                  @if (pl.cumplimiento?.asignadas > 0) {
                    · Capturadas: <strong>{{ pl.cumplimiento.capturadas }}/{{ pl.cumplimiento.asignadas }}</strong> ({{ fmtPct(pl.cumplimiento.cumplimiento_pct) }})
                    · Desb: {{ pl.cumplimiento.con_desbotone }} · Ini: {{ pl.cumplimiento.con_inicio }} · Cortes: {{ pl.cumplimiento.con_cortes }}
                    @if (pl.cumplimiento.con_novedades > 0) {
                      · <app-status-badge [label]="'Con novedad: ' + pl.cumplimiento.con_novedades" status="warning" />
                    }
                  }
                } @else {
                  Selección estadística oficial lista para publicar a /movil
                }
              </p>
            </div>
            <div class="yoy-tools">
              <button type="button" class="apex-btn" [disabled]="!planoPiloto()" (click)="planoPreview.set(true)">Previsualizar</button>
              <button type="button" class="apex-btn" [disabled]="planoLoading()" (click)="resortearPlano()">Re-sortear</button>
              <button type="button" class="apex-btn primary" [disabled]="publicandoMovil() || !(planoPiloto()?.items?.length)" (click)="publicarPlanoAMovil()">
                {{ publicandoMovil() ? 'Publicando...' : 'Publicar a /movil' }}
              </button>
            </div>
          </div>
          @if (planoLoading()) {
            <div class="loading-box">Calculando plano estadístico de camas piloto...</div>
          } @else if (planoPiloto()?.items?.length) {
            <div class="apex-table-wrap foco-scroll">
              <table class="apex-table foco-tbl">
                <thead>
                  <tr>
                    <th>Bloque</th>
                    <th>Ubicación</th>
                    <th>Variedad</th>
                    <th>Siembra</th>
                    <th>Corte Est.</th>
                    <th class="num">WAPE %</th>
                    <th>Nivel</th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of planoPiloto().items; track row.bloque + '-' + row.cama + '-' + row.lado + '-' + row.variedad) {
                    <tr>
                      <td><strong>{{ row.bloque }}</strong></td>
                      <td>N{{ row.nave }}·{{ row.lado }}{{ row.cama }}</td>
                      <td><strong>{{ row.variedad }}</strong></td>
                      <td class="tabular-nums">{{ row.fecha_siembra }}</td>
                      <td class="tabular-nums">{{ row.fecha_corte_est }}</td>
                      <td class="num tabular-nums">{{ row.wape_pct !== null && row.wape_pct !== undefined ? fmtPct(row.wape_pct) : 'N/A' }}</td>
                      <td>
                        <app-status-badge
                          [label]="row.nivel"
                          [status]="row.nivel === 'PRIORITARIA' ? 'warning' : (row.nivel === 'ESTABLE' ? 'optimal' : 'neutral')" />
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          } @else {
            <div class="loading-box">Sin camas aptas disponibles para el plano piloto en esta sede.</div>
          }
        </div>
        </div>
      } @else {
        @if (loadingPer()) {
          <div class="apex-card loading-box"><app-sprout-loader size="md" label="Consultando snapshots PER 4 / PER 1..." /></div>
        } @else {
          @if (perData(); as p) {
          <div class="apex-kpi-grid u-mt-8">
            <app-kpi-card label="Semanas con Snapshot" [value]="fmtInt(p.kpis.semanas_snapshot)" delta="PER 4 / PER 1" status="neutral" />
            <app-kpi-card label="Semanas con Real" [value]="fmtInt(p.kpis.semanas_con_real)" delta="Conciliadas" status="optimal" />
            <app-kpi-card
              label="En Banda 95–110%"
              [value]="p.kpis.en_banda_95_110 + ' (' + fmtDec1(p.kpis.pct_en_banda) + '%)'"
              delta="Meta precisión S&OP"
              [status]="p.kpis.pct_en_banda >= 70 ? 'optimal' : 'warning'" />
            <app-kpi-card label="Snapshots Sellados" [value]="fmtInt(p.kpis.snapshots_sellados)" delta="SELLADO_SABADO" status="sealed" />
          </div>

          <div class="apex-card u-mt-8 per-card">
            <div class="card-head">
              <strong>Auditoría Semanal PER 4 (W+4) vs. PER 1 vs. Recepción Real</strong>
              <app-more-menu (exported)="exportarPerExcel()" />
            </div>
            <div class="apex-table-wrap per-tbl-wrap">
              <table class="apex-table">
                <thead>
                  <tr>
                    <th>Sem. Objetivo</th>
                    <th>Corte PER 4</th>
                    <th class="num">Tallos PER 4</th>
                    <th>Corte PER 1</th>
                    <th class="num">Tallos PER 1</th>
                    <th class="num">Real Cosechado</th>
                    <th class="num">% Cumpl. PER 4</th>
                    <th class="num">% Cumpl. PER 1</th>
                    <th class="num">Δ PER1 vs PER4</th>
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
                      <td class="num tabular-nums">{{ r.cumplimiento_per1_pct !== null ? fmtDec1(r.cumplimiento_per1_pct) + '%' : '-' }}</td>
                      <td class="num tabular-nums">{{ r.variacion_per_pp !== null && r.variacion_per_pp !== undefined ? (r.variacion_per_pp >= 0 ? '+' : '') + fmtDec1(r.variacion_per_pp) + ' pp' : '-' }}</td>
                      <td><app-status-badge [label]="r.diagnostico" [status]="r.status" /></td>
                      <td>
                        <app-status-badge
                          [label]="r.estado_cierre === 'SELLADO_SABADO' ? 'Sellado' : 'Provisional'"
                          [status]="r.estado_cierre === 'SELLADO_SABADO' ? 'sealed' : 'neutral'" />
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="11" class="u-empty-cell">No hay snapshots PER 4 registrados todavía en esta finca.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
          }
        }
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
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
                · <strong>{{ pl.total_camas }} camas</strong> (máx {{ pl.max_camas_activas || 30 }} · {{ pl.max_camas_bloque || 8 }}/bloque)
                · Ocupación finca {{ fmtPct(pl.ocupacion_finca_pct) }}
              </p>
            </div>
            <div class="yoy-tools">
              <button type="button" class="apex-btn primary" [disabled]="publicandoMovil()" (click)="publicarPlanoAMovil()">
                {{ publicandoMovil() ? 'Publicando...' : 'Publicar a /movil' }}
              </button>
              <button type="button" class="apex-btn" (click)="imprimirPlano()">Imprimir</button>
              <button type="button" class="apex-btn" (click)="descargarPlano()">Descargar Excel</button>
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
    /* SOP-CAL-03 fix: la pestaña Calibración tiene scroll propio para que, con la tarjeta
       "Error real", el gráfico de ajuste, la telemetría y el comparativo YoY sigan siendo
       alcanzables a 1440x900 y 1366x768 (antes el contenido se cortaba sin scroll). */
    .cal-tab-wrap { display: flex; flex-direction: column; flex: 1; min-height: 0; overflow-y: auto; padding-right: 2px; }
    .agro-telemetry-bar {
      display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; padding-top: 8px;
      border-top: 1px solid var(--border-subtle);
    }
    .agro-chip {
      display: inline-flex; align-items: center; gap: 6px; padding: 4px 8px; border-radius: 7px;
      background: var(--bg-subtle); border: 1px solid var(--border-subtle); font-size: 11px;
    }
    .agro-lbl { color: var(--text-muted); font-weight: 600; }
    .foco-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      flex: 1 1 0%;
      min-height: 0;
      @media (max-width: 1100px) { grid-template-columns: 1fr; }
    }
    .per-card {
      flex: 1 1 0%;
      min-height: 0;
      display: flex;
      flex-direction: column;
    }
    .per-tbl-wrap {
      flex: 1 1 0%;
      min-height: 0;
      overflow: auto;
    }
    .foco-card {
      display: flex;
      flex-direction: column;
      flex: 1 1 0%;
      min-height: 0;
      overflow: hidden;
    }
    .foco-scroll {
      flex: 1 1 0%;
      min-height: 0;
      overflow: auto;
    }
    @media (max-width: 960px) {
      :host, .cal-tab-wrap { height: auto; overflow: visible; }
      .foco-grid { overflow: visible; }
      .foco-card { min-height: 340px; max-height: 68vh; }
      .yoy-echarts { min-height: 220px; }
    }
    .m02-mid-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      align-items: stretch;
      @media (max-width: 1100px) { grid-template-columns: 1fr; }
    }
    .strip-toast { display: flex; justify-content: flex-end; margin: 0 0 8px; }
    .yoy-card {
      margin-top: 10px;
      padding: 10px 14px 8px;
      flex: 0 0 auto;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .yoy-echarts { height: 260px; min-height: 260px; width: 100%; }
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
  `]
})
export class PrecisionCalibracionComponent implements OnInit {
  private readonly api = inject(SopApiService);
  readonly data = signal<M02PrecisionResponse | null>(null);
  readonly errorMsg = signal<string | null>(null);
  readonly planoErr = signal<string | null>(null);
  readonly uploadMsg = signal('');
  readonly calLoading = signal(false);
  readonly publicandoMovil = signal(false);
  readonly florYoy = signal('');
  readonly tab = signal<'calibracion' | 'foco' | 'per'>('calibracion');
  readonly loadingPer = signal(false);
  readonly perData = signal<any>(null);
  readonly planoPiloto = signal<any>(null);
  readonly planoLoading = signal(false);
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
        { name: `Año ${y.anio_prev}`, type: 'line', smooth: 0.25, symbol: 'none', lineStyle: { color: tpCap, width: 2, type: 'dashed' }, itemStyle: { color: tpCap }, data: y.serie_prev },
        {
          name: `Año ${y.anio_curr}`,
          type: 'line',
          smooth: 0.25,
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIdx.has(p.dataIndex) ? 5 : 0),
          lineStyle: { color: tpSecondary, width: 2.5 },
          itemStyle: { color: tpSecondary },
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
  // UX-AUDIT-01 (8): el badge debe diferenciar el texto cuando cambia el color de la barra.
  // La barra "Ajuste de calibración" pinta en rojo (crítico) el mayor valor sobre meta; aquí se
  // replica el mismo criterio para que la etiqueta no diga "Ajuste alto" en una fila roja.
  readonly wapeRowsUi = computed(() => {
    const rows = this.wapeRows();
    const meta = Number(this.data()?.meta_wape_pct || 20);
    const maxWape = rows.length ? Math.max(...rows.map((r: any) => Number(r.wape ?? 0))) : 0;
    return rows.map((r: any) => {
      const v = Number(r.wape ?? 0);
      const over = v > meta;
      const critico = over && maxWape > 0 && v >= maxWape;
      return {
        ...r,
        status: critico ? 'critical' : (over ? 'warning' : 'optimal'),
        estado_label: critico ? 'Ajuste muy alto' : (over ? 'Ajuste alto' : 'Ajuste bajo'),
      };
    });
  });

  // SOP-CAL-03 (C/D/E): precisión REAL fuera de muestra (datalake), separada del error de ajuste.
  readonly precisionReal = computed<any>(() => (this.data() as any)?.precision_real || null);
  readonly precisionRows = computed<any[]>(() => (this.data() as any)?.precision_tabla || []);
  readonly precSuficiente = computed(() => !!this.precisionReal()?.suficiente);
  readonly precisionGlobalTxt = computed(() => {
    const pr = this.precisionReal();
    if (!pr || !pr.suficiente) return 'Sin datos suficientes';
    const w = pr.global?.['wape_%'];
    return (w === null || w === undefined) ? 'Sin datos suficientes' : this.fmtPct(w);
  });
  // SOP-CAL-03 (ajuste 6): 'insufficient' no es un IbcsStatus válido para la tarjeta KPI; se
  // mapea a 'neutral' (sin flecha ni color de éxito/alerta).
  readonly precisionStatus = computed<IbcsStatus>(() => {
    const s = (this.data() as any)?.status_precision;
    if (s === 'insufficient') return 'neutral';
    if (s === 'optimal' || s === 'warning' || s === 'critical' || s === 'neutral') return s;
    return this.precSuficiente() ? 'optimal' : 'neutral';
  });
  readonly precisionPeriodoTxt = computed(() => {
    const pr = this.precisionReal();
    if (!pr) return '';
    const p = pr.periodo || {};
    const nsem = pr.n_semanas_usadas || 0;
    const nvar = pr.n_variedades || 0;
    const ult = pr.ultima_actualizacion_parametros || '—';
    return `S${p.desde || '—'}–S${p.hasta || '—'} · ${nsem} sem · ${nvar} var · Últ. actualización params: ${ult}`;
  });
  readonly precisionSinRecepTxt = computed(() => {
    const sin = this.precisionReal()?.semanas_sin_recepcion || [];
    return sin.length ? ('Semanas sin recepción excluidas: ' + sin.map((s: string) => 'S' + s).join(', ')) : '';
  });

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
          this.planoLoading.set(true);
          return this.api.getM02PlanoPiloto({
            incluirVigilancia: this.planoVig(),
            incluirEstables: this.planoEst(),
            seedOffset: this.planoSeed(),
            bloque: this.planoBloque() || undefined,
          }).pipe(
            catchError(() => {
              this.planoLoading.set(false);
              this.planoErr.set('No se pudo cargar el Plano de Camas Piloto. Verifica la conexión.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.planoLoading.set(false);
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

  abrirPer(): void {
    this.tab.set('per');
    if (this.perData()) return;
    this.loadingPer.set(true);
    this.api.getPerAuditoria(24).subscribe({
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
    this.api.exportPerAuditoriaExcel(24).subscribe({
      next: (blob) => downloadBlob(blob, 'Auditoria_PER4_PER1.xlsx'),
      error: () => this.toast.error('No se pudo exportar Auditoría PER 4 / PER 1'),
    });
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

  private readonly toast = inject(ToastService);
  readonly uploadingPiloto = signal(false);
  readonly uploadingRecep = signal(false);

  onUploadPiloto(file: File): void {
    this.uploadingPiloto.set(true);
    this.uploadMsg.set('Integrando Camas Piloto ' + file.name + '...');
    this.api.uploadCamasPiloto(file).subscribe({
      next: res => {
        this.uploadingPiloto.set(false);
        this.pilotoCargado.set(true);
        const base = res.mensaje || `Camas Piloto integradas: ${res.archivo}`;
        const msg = this.formatCalAutoMsg(base, res.calibracion_auto);
        this.uploadMsg.set(msg);
        this.toast.success(msg);
        this.cargar();
      },
      error: (err) => {
        this.uploadingPiloto.set(false);
        const msg = err?.error?.detail || 'Error al procesar Camas Piloto';
        this.uploadMsg.set(msg);
        this.toast.error(msg);
      },
    });
  }

  onUpload(file: File): void {
    this.uploadingRecep.set(true);
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadRecepcionDiaria(file).subscribe({
      next: res => {
        this.uploadingRecep.set(false);
        this.recepcionCargada.set(true);
        const concOk = Array.isArray(res.conciliacion_per4) && res.conciliacion_per4.some((c: any) => c?.status === 'success');
        const base = concOk ? `Ingesta completada: ${res.archivo} · PER4 conciliado` : `Ingesta completada: ${res.archivo}`;
        const msg = this.formatCalAutoMsg(base, res.calibracion_auto);
        this.uploadMsg.set(msg);
        this.toast.success(msg);
        this.cargar();
      },
      error: (err) => {
        this.uploadingRecep.set(false);
        const msg = err?.error?.detail || 'Error al procesar archivo Excel';
        this.uploadMsg.set(msg);
        this.toast.error(msg);
      },
    });
  }

  publicarPlanoAMovil(): void {
    const items = this.planoPiloto()?.items || [];
    if (!items.length || this.publicandoMovil()) return;
    this.publicandoMovil.set(true);
    this.api.publicarPlanoPilotoMovil(items).subscribe({
      next: (r) => {
        this.publicandoMovil.set(false);
        this.toast.success(`Publicado a /movil: ${r?.creados ?? 0} nuevas, ${r?.omitidos ?? 0} ya activas`);
      },
      error: (err) => {
        this.publicandoMovil.set(false);
        this.toast.error(err?.error?.detail || 'No se pudo publicar el plano a /movil');
      },
    });
  }

  calibrar(): void {
    this.calLoading.set(true);
    this.uploadMsg.set('Ejecutando calibración ML (2.000 iteraciones Walk-Forward)...');
    this.api.calibrarMl(2000).subscribe({
      next: () => {
        this.calLoading.set(false);
        const msg = 'Calibración ML guardada';
        this.uploadMsg.set(msg);
        this.toast.success(msg);
        this.cargar();
      },
      error: (err) => {
        this.calLoading.set(false);
        const msg = err?.error?.detail || 'Error en calibración ML';
        this.uploadMsg.set(msg);
        this.toast.error(msg);
      },
    });
  }
}

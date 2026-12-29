import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { GOAL_LINE_STYLES, chartTheme, crispLabelPill, crispTooltip, downloadBlob, fmtInt, fmtPct, fmtSem, fmtSignedInt, goalLineStyleForKind, normalizeColorLabel, resolveIbcsColor, withAlpha } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { TransposedBalanceTableComponent } from '../../shared/transposed-balance-table/transposed-balance-table.component';
import { ToastService } from '../../shared/toast/toast.service';
import { ClickOutsideDirective } from '../../shared/directives/click-outside.directive';
import { MoreMenuComponent } from '../../shared/more-menu/more-menu.component';

@Component({
  selector: 'app-balance-sop',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    NgxEchartsDirective,
    KpiCardComponent,
    StatusBadgeComponent,
    IbcsChartWrapperComponent,
    TransposedBalanceTableComponent,
    ClickOutsideDirective,
    MoreMenuComponent,
  ],
  template: `
    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="setHorizonte(horizonteActual(), modo())">Reintentar</button>
        </div>
      }
      <div class="apex-kpi-grid">
        <app-kpi-card label="Oferta de Cosecha" [value]="fmtInt(d.kpis.oferta_cosecha)" [subtitle]="d.horizonte + ' semanas'" icon="sprout" accent="var(--tp-brand-primary)" status="optimal" />
        <app-kpi-card label="Plan de Producción" [value]="fmtInt(d.kpis.plan_maestro)" subtitle="Meta oficial acordada" icon="target" accent="var(--tp-series-secondary)" status="optimal" />
        <app-kpi-card label="Diferencia Neta" [value]="fmtSignedInt(d.kpis.diferencia_neta)" [delta]="fmtPct(d.kpis.cobertura_pct)" subtitle="cobertura" icon="balance" accent="var(--tp-series-cap)" [status]="d.kpis.diferencia_neta >= 0 ? 'optimal' : 'critical'" />
        <app-kpi-card [label]="'PER4 · ' + (d.gobernanza['semana_objetivo'] ? fmtSem(d.gobernanza['semana_objetivo']) : 'W+4')" [value]="fmtInt(d.gobernanza['tallos_per4'] || d.gobernanza['total_tallos'] || 0)" [delta]="(d.gobernanza['es_sellado'] || d.gobernanza['sellado']) ? 'Congelado · Auto WF' : 'Por congelar al generar WF'" [subtitle]="'corte ' + (d.gobernanza['semana_corte'] ? fmtSem(d.gobernanza['semana_corte']) : 'actual')" icon="shield" accent="var(--tp-state-warn)" [status]="(d.gobernanza['es_sellado'] || d.gobernanza['sellado']) ? 'sealed' : 'warning'" />
      </div>
      @if (d.capacidad_finita?.tiene_brecha && (d.capacidad_finita?.semanas_sugeridas_reabsorcion || []).length) {
        <div class="sop-alert-bar bal-cap-alert" [title]="'Capacidad Finita: ' + d.capacidad_finita.camas_faltantes + ' camas (' + fmtInt(d.capacidad_finita.tallos_sin_capacidad) + ' tallos) bloqueadas por picos en suelo.'">
          Capacidad Finita: <strong>{{ d.capacidad_finita.camas_faltantes }} camas</strong> ({{ fmtInt(d.capacidad_finita.tallos_sin_capacidad) }} tallos) bloqueadas por picos en suelo. Semanas futuras con holgura para reabsorber pedidos:
          @for (sg of d.capacidad_finita.semanas_sugeridas_reabsorcion; track sg.semana; let last = $last) {
            <strong>{{ fmtSem(sg.semana) }}</strong> ({{ sg.camas_libres }} camas){{ last ? '' : ', ' }}
          }
        </div>
      }

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'balance'" (click)="tab.set('balance')">{{ api.tipoCultivoActivo() === 'perenne' ? 'Balance 2 Tramos' : 'Balance 3 Tramos' }}</button>
          <button type="button" [class.active]="tab() === 'matriz'" (click)="tab.set('matriz')">Matriz Variedades</button>
          <button type="button" [class.active]="tab() === 'brechas'" (click)="abrirBrechas()">Brechas (SKU)</button>
          <button type="button" [class.active]="tab() === 'plantillas'" (click)="tab.set('plantillas')">Plantillas PER13/52</button>
        </div>
        <div class="header-actions filter-toolbar">
          @if (tab() === 'balance') {
            <div class="apex-segmented" role="tablist" aria-label="Sub-vista de balance">
              <button type="button" [class.active]="balanceVista() === 'grafica'" (click)="balanceVista.set('grafica')">Gráfica</button>
              <button type="button" [class.active]="balanceVista() === 'tabla'" (click)="balanceVista.set('tabla')">Tabla 52 sem.</button>
              <button type="button" [class.active]="balanceVista() === 'mixta'" (click)="balanceVista.set('mixta')">Mixta</button>
            </div>
          }
          <div class="filter-popover-wrap" (appClickOutside)="filtrosAbiertos.set(false)">
            <button
              type="button"
              class="apex-btn filter-trigger"
              [class.active]="filtrosAbiertos() || modo() !== '52'"
              (click)="filtrosAbiertos.set(!filtrosAbiertos())">
              <span>Filtros</span>
              @if (modo() !== '52') {
                <span class="filter-count">1</span>
              }
              <span class="filter-caret">▾</span>
            </button>
            @if (modo() !== '52') {
              <button type="button" class="apex-btn filter-clear-pill" (click)="limpiarFiltros()" aria-label="Limpiar filtros" title="Limpiar filtros">
                <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
              </button>
            }
            @if (filtrosAbiertos()) {
              <div class="filter-popover apex-card" role="dialog" aria-label="Filtros de horizonte y rango">
                <div class="fp-grid">
                  <div class="fp-field">
                    <span>Horizonte</span>
                    <div class="apex-segmented">
                      <button type="button" [class.active]="modo() === '14'" (click)="setHorizonte(14, '14')">14 sem.</button>
                      <button type="button" [class.active]="modo() === '52'" (click)="setHorizonte(52, '52')">52 sem.</button>
                      <button type="button" [class.active]="modo() === 'custom'" (click)="setHorizonte(26, 'custom')">Rango</button>
                    </div>
                  </div>
                  @if (modo() === 'custom' && (d.semanas_disponibles || []).length) {
                    <div class="fp-range-row">
                      <label class="fp-field">
                        <span>Desde sem.</span>
                        <select class="apex-select" [ngModel]="semDesde()" (ngModelChange)="cambiarRango($event, semHasta())">
                          @for (s of d.semanas_disponibles || []; track s) { <option [value]="s">{{ fmtSem(s) }}</option> }
                        </select>
                      </label>
                      <label class="fp-field">
                        <span>Hasta sem.</span>
                        <select class="apex-select" [ngModel]="semHasta()" (ngModelChange)="cambiarRango(semDesde(), $event)">
                          @for (s of d.semanas_disponibles || []; track s) { <option [value]="s">{{ fmtSem(s) }}</option> }
                        </select>
                      </label>
                    </div>
                  }
                </div>
                <div class="fp-actions">
                  <button type="button" class="apex-btn" [disabled]="modo() === '52'" (click)="limpiarFiltros()">Limpiar filtros</button>
                  <button type="button" class="apex-btn primary" (click)="filtrosAbiertos.set(false)">Listo</button>
                </div>
              </div>
            }
          </div>
          <app-more-menu (exported)="exportCsv()" />
        </div>
      </div>

      @if (tab() === 'balance') {
        <div class="bal-flex">
          @if (balanceVista() === 'grafica' || balanceVista() === 'mixta') {
            <app-ibcs-chart-wrapper
              class="bal-top-chart stretch-card"
              [class.bal-protagonista]="balanceVista() === 'grafica'"
              [title]="api.tipoCultivoActivo() === 'perenne' ? 'Proyección Biológica 2 Tramos (Siembras + Pedidos) vs Plan de Producción' : 'Proyección Biológica 3 Tramos vs Plan de Producción'"
              [options]="tramosAreaChart()"
              [height]="290" />
          }

          @if (balanceVista() === 'grafica') {
            <div class="apex-card ibcs-strip-card">
              <div class="ibcs-head">
                <div>
                  <h3>Brecha Semanal IBCS (Cobertura y Riesgo Comercial)</h3>
                </div>
                <div class="legend">
                  <span class="leg-item"><i class="sw" style="background:var(--tp-state-danger)"></i> &lt;90% Déficit</span>
                  <span class="leg-item"><i class="sw" style="background:var(--tp-state-warn)"></i> 90–94% Ajustado</span>
                  <span class="leg-item"><i class="sw" style="background:var(--tp-brand-primary)"></i> 95–110% En Meta</span>
                  <span class="leg-item"><i class="sw" style="background:var(--tp-series-secondary)"></i> &gt;110% Superávit</span>
                </div>
              </div>
              <div echarts [options]="ibcsBrechaChart()" [initOpts]="{ renderer: 'svg' }" [autoResize]="true" class="ibcs-chart"></div>
            </div>
          }

          @if (balanceVista() === 'tabla' || balanceVista() === 'mixta') {
            <div [class.bal-table-full]="balanceVista() === 'tabla'" [class.section-gap]="balanceVista() === 'mixta'">
              <app-transposed-balance-table [series]="d.serie_semanal" />
            </div>
          }
        </div>
      } @else if (tab() === 'matriz') {
        <div class="bal-flex">
          <div class="apex-card full-card">
            <div class="cat-head u-mb-6">
              <div>
                <h3 class="card-title">Matriz Cruzada Semanal por Tipo de Flor y Variedad ({{ matrizFiltrada().length }} variedades)</h3>
                <p class="card-sub u-mb-0">Oferta biológica proyectada (tallos) por semana operativa</p>
              </div>
              <div class="head-tools filter-toolbar">
                <div class="filter-popover-wrap" (appClickOutside)="matrizFiltrosOpen.set(false)">
                  <button
                    type="button"
                    class="apex-btn filter-trigger"
                    [class.active]="matrizFiltrosOpen() || matrizFiltrosCount() > 0"
                    (click)="matrizFiltrosOpen.set(!matrizFiltrosOpen())">
                    <span>Filtros</span>
                    @if (matrizFiltrosCount() > 0) {
                      <span class="filter-count">{{ matrizFiltrosCount() }}</span>
                    }
                    <span class="filter-caret">▾</span>
                  </button>
                  @if (matrizFiltrosCount() > 0) {
                    <button type="button" class="apex-btn filter-clear-pill" (click)="limpiarMatrizFiltros()" aria-label="Limpiar filtros" title="Limpiar filtros">
                      <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                    </button>
                  }
                  @if (matrizFiltrosOpen()) {
                    <div class="filter-popover apex-card" role="dialog" aria-label="Filtros de matriz de variedades">
                      <div class="fp-grid">
                        <label class="fp-field">
                          <span>Buscar variedad o color</span>
                          <input
                            type="text"
                            class="apex-select"
                            placeholder="Ej. Alma, White..."
                            [ngModel]="queryMat()"
                            (ngModelChange)="queryMat.set($event)" />
                        </label>
                        <label class="fp-field">
                          <span>Flor</span>
                          <select class="apex-select" [ngModel]="filtroFlorMat()" (ngModelChange)="filtroFlorMat.set($event)">
                            <option value="">Todas las flores</option>
                            @for (fl of floresMatriz(); track fl) { <option [value]="fl">{{ fl }}</option> }
                          </select>
                        </label>
                        <label class="rng-lbl u-pointer">
                          <input type="checkbox" [ngModel]="mostrarInactivas()" (ngModelChange)="mostrarInactivas.set($event)" />
                          Mostrar variedades en 0 ({{ inactivasCount() }})
                        </label>
                      </div>
                      <div class="fp-actions">
                        <button type="button" class="apex-btn" [disabled]="matrizFiltrosCount() === 0" (click)="limpiarMatrizFiltros()">Limpiar filtros</button>
                        <button type="button" class="apex-btn primary" (click)="matrizFiltrosOpen.set(false)">Listo</button>
                      </div>
                    </div>
                  }
                </div>
                <app-more-menu (exported)="exportMatrizCsv()" />
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th><th>Color</th><th>Variedad</th>
                    @for (s of semColsRaw(); track s) {
                      <th class="num" [class.ref-col-head]="isActualWeek('S' + s)" [title]="isActualWeek('S' + s) ? 'Semana actual (Referencia PER1)' : ''">{{ fmtSem(s) }}</th>
                    }
                    <th class="num">Total</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of matrizFiltrada(); track r['Flor'] + '|' + r['Color'] + '|' + r['Variedad']) {
                    <tr>
                      <td>{{ r['Flor'] }}</td>
                      <td>{{ r['Color'] }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      @for (s of semColsRaw(); track s) { <td class="num" [class.ref-col]="isActualWeek('S' + s)">{{ fmtInt(r[s]) }}</td> }
                      <td class="num"><strong>{{ fmtInt(r['Total']) }}</strong></td>
                    </tr>
                  } @empty {
                    <tr>
                      <td [attr.colspan]="semColsRaw().length + 4" class="u-empty-cell">
                        Sin variedades que coincidan con los filtros actuales.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="u-tot-row">
                    <td colspan="3"><strong>Total ({{ matrizFiltrada().length }} var.)</strong></td>
                    @for (s of semColsRaw(); track s) { <td class="num" [class.ref-col]="isActualWeek('S' + s)">{{ fmtInt(matrizTotales()[s] || 0) }}</td> }
                    <td class="num"><strong>{{ fmtInt(matrizTotales()['Total'] || 0) }}</strong></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'brechas') {
        <div class="bal-flex">
          <div class="apex-card full-card">
            <div class="cat-head u-mb-6">
              <div>
                <h3 class="card-title">Diagnóstico de Brechas S&amp;OP ({{ brechasData()?.kpis?.total || 0 }} registros)</h3>
                <p class="card-sub u-mb-0">
                  Déficit: <strong>{{ fmtInt(brechasData()?.kpis?.deficit) }}</strong> · Ajustado: <strong>{{ fmtInt(brechasData()?.kpis?.ajustado) }}</strong> · En Meta: <strong>{{ fmtInt(brechasData()?.kpis?.en_meta) }}</strong> · Superávit: <strong>{{ fmtInt(brechasData()?.kpis?.superavit) }}</strong>
                </p>
              </div>
              <div class="head-tools filter-toolbar">
                <div class="filter-popover-wrap" (appClickOutside)="brechasFiltrosOpen.set(false)">
                  <button
                    type="button"
                    class="apex-btn filter-trigger"
                    [class.active]="brechasFiltrosOpen() || brechasFiltrosCount() > 0"
                    (click)="brechasFiltrosOpen.set(!brechasFiltrosOpen())">
                    <span>Filtros</span>
                    @if (brechasFiltrosCount() > 0) {
                      <span class="filter-count">{{ brechasFiltrosCount() }}</span>
                    }
                    <span class="filter-caret">▾</span>
                  </button>
                  @if (brechasFiltrosCount() > 0) {
                    <button type="button" class="apex-btn filter-clear-pill" (click)="limpiarBrechasFiltros()" aria-label="Limpiar filtros" title="Limpiar filtros">
                      <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                    </button>
                  }
                  @if (brechasFiltrosOpen()) {
                    <div class="filter-popover apex-card" role="dialog" aria-label="Filtros de brechas SKU">
                      <div class="fp-grid">
                        <label class="fp-field">
                          <span>Semana</span>
                          <select class="apex-select" [(ngModel)]="gapSem" (ngModelChange)="cargarBrechas()">
                            <option value="Consolidado">Consolidado Horizonte</option>
                            @for (s of d.semanas || []; track s) { <option [value]="s">{{ s }}</option> }
                          </select>
                        </label>
                        <label class="fp-field">
                          <span>Flor</span>
                          <select class="apex-select" [(ngModel)]="gapFlor" (ngModelChange)="cargarBrechas()">
                            <option value="Todas">Todas las flores</option>
                            @for (fl of brechasData()?.flores || []; track fl) { <option [value]="fl">{{ fl }}</option> }
                          </select>
                        </label>
                        <label class="fp-field">
                          <span>Color</span>
                          <select class="apex-select" [(ngModel)]="gapColor" (ngModelChange)="cargarBrechas()">
                            <option value="Todos">Todos los colores</option>
                            @for (c of coloresBrechas(); track c) { <option [value]="c">{{ c }}</option> }
                          </select>
                        </label>
                        <div class="fp-field">
                          <span>Granularidad</span>
                          <div class="apex-segmented">
                            <button type="button" [class.active]="gapGran() === 'flor'" (click)="setGranularidad('flor')">Por Flor</button>
                            <button type="button" [class.active]="gapGran() === 'flor_color'" (click)="setGranularidad('flor_color')">Flor + Color</button>
                            <button type="button" [class.active]="gapGran() === 'sku'" (click)="setGranularidad('sku')">Por SKU</button>
                          </div>
                        </div>
                      </div>
                      <div class="fp-actions">
                        <button type="button" class="apex-btn" [disabled]="brechasFiltrosCount() === 0" (click)="limpiarBrechasFiltros()">Limpiar filtros</button>
                        <button type="button" class="apex-btn primary" (click)="brechasFiltrosOpen.set(false)">Listo</button>
                      </div>
                    </div>
                  }
                </div>
              </div>
            </div>
            @if (brechasErr()) {
              <div class="retry-banner" role="alert">
                <span>{{ brechasErr() }}</span>
                <button type="button" class="apex-btn" (click)="cargarBrechas()">Reintentar</button>
              </div>
            }
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th>
                    @if (gapGran() !== 'flor') { <th>Color</th> }
                    @if (gapGran() === 'sku') { <th>Variedad</th> }
                    <th class="num">Oferta Biológica</th><th class="num">Plan de Producción</th><th class="num">Diferencia</th><th class="num">Cobertura</th><th>Diagnóstico S&amp;OP</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of brechasData()?.rows || []; track r['Flor'] + '|' + (r['Color'] || '') + '|' + (r['Variedad'] || '')) {
                    <tr>
                      <td><strong>{{ r['Flor'] }}</strong></td>
                      @if (gapGran() !== 'flor') { <td>{{ r['Color'] }}</td> }
                      @if (gapGran() === 'sku') { <td><strong>{{ r['Variedad'] }}</strong></td> }
                      <td class="num">{{ fmtInt(r['Oferta']) }}</td>
                      <td class="num">{{ fmtInt(r['Plan']) }}</td>
                      <td class="num" [style.color]="r['Diferencia'] >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'"><strong>{{ fmtSignedInt(r['Diferencia']) }}</strong></td>
                      <td class="num">{{ (r['Plan'] || 0) <= 0 ? '—' : fmtInt(r['Cobertura_Pct']) + '%' }}</td>
                      <td>
                        <app-status-badge
                          [label]="(r['Plan'] || 0) <= 0 && (r['Oferta'] || 0) > 0 ? 'Sin plan' : r['Diagnostico']"
                          [status]="(r['Plan'] || 0) <= 0 && (r['Oferta'] || 0) > 0 ? 'neutral' : (r['status'] || 'warning')" />
                      </td>
                    </tr>
                  } @empty {
                    <tr>
                      <td [attr.colspan]="gapGran() === 'sku' ? 8 : (gapGran() === 'flor_color' ? 7 : 6)" class="u-empty-cell">
                        Sin registros de brechas para los filtros seleccionados.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="u-tot-row">
                    <td><strong>Total</strong></td>
                    @if (gapGran() !== 'flor') { <td>-</td> }
                    @if (gapGran() === 'sku') { <td>-</td> }
                    <td class="num">{{ fmtInt(brechasTotales().oferta) }}</td>
                    <td class="num">{{ fmtInt(brechasTotales().plan) }}</td>
                    <td class="num" [style.color]="brechasTotales().diferencia >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                      <strong>{{ fmtSignedInt(brechasTotales().diferencia) }}</strong>
                    </td>
                    <td class="num">{{ fmtPct(brechasTotales().cobertura_pct) }}</td>
                    <td>
                      <app-status-badge
                        [label]="brechasTotales().diagnostico"
                        [status]="brechasTotales().status" />
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else {
        <div class="bal-flex">
          <div class="apex-card full-card">
            <div class="cat-head u-mb-12">
              <div>
                <h3 class="card-title">Plantillas Oficiales Webflowers (PER13 / PER52)</h3>
                <p class="card-sub u-mb-0">Sube plantillas Excel vacías para llenarlas con la proyección conservando el formato</p>
              </div>
              <div class="apex-segmented">
                <button type="button" [class.active]="tipoPlantilla() === 'PER13'" (click)="tipoPlantilla.set('PER13')">Webflowers (13 Sem - PER13)</button>
                <button type="button" [class.active]="tipoPlantilla() === 'PER52'" (click)="tipoPlantilla.set('PER52')">Anual (52 Sem - PER52)</button>
              </div>
            </div>
            <div class="tpl-grid">
              <div class="tpl-drop">
                <div class="tpl-icon" aria-hidden="true">
                  <svg viewBox="0 0 24 24" width="30" height="30" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="M8 13h8M8 17h5"/></svg>
                </div>
                <strong class="tpl-title">Plantilla {{ tipoPlantilla() === 'PER13' ? '13 Semanas (PER13)' : '52 Semanas (PER52)' }}</strong>
                <p class="card-sub u-m-0">
                  {{ selectedFiles().length ? selectedFiles().length + ' archivo(s) listo(s)' : 'Selecciona uno o varios archivos .xlsx / .xls vacíos' }}
                </p>
                @if (selectedFiles().length) {
                  <div class="tpl-files">
                    @for (f of selectedFiles(); track f.name) {
                      <span class="tpl-file-chip">{{ f.name }}</span>
                    }
                  </div>
                }
                <div class="head-tools">
                  <label class="apex-btn u-pointer">
                    Seleccionar archivo(s)
                    <input #tplFileInput type="file" multiple accept=".xlsx,.xls" (change)="onTemplatesSelected($event)" class="u-hidden" />
                  </label>
                  <button type="button" class="apex-btn apex-btn-primary" [disabled]="!selectedFiles().length || tplLoading()" (click)="procesarPlantillas(tplFileInput)">
                    {{ tplLoading() ? 'Procesando...' : 'Procesar y Descargar ' + tipoPlantilla() }}
                  </button>
                </div>
                @if (tplMsg()) { <app-status-badge [label]="tplMsg()" status="optimal" [dot]="true" /> }
              </div>

              <div class="tpl-summary">
                <h4>Resumen de Inyección y Gobernanza</h4>
                <div class="tpl-meta-list">
                  <div class="tpl-meta-row">
                    <span>Estado de corte</span>
                    <strong>{{ (d.gobernanza['es_sellado'] || d.gobernanza['sellado']) ? 'Sellado oficial' : 'Por congelar al procesar' }}</strong>
                  </div>
                  <div class="tpl-meta-row">
                    <span>Horizonte cargado</span>
                    <strong class="tabular-nums">{{ d.horizonte }} semanas</strong>
                  </div>
                  <div class="tpl-meta-row">
                    <span>Variedades con oferta</span>
                    <strong class="tabular-nums">{{ matrizFiltrada().length }} var.</strong>
                  </div>
                  <div class="tpl-meta-row">
                    <span>Oferta total proyectada</span>
                    <strong class="tabular-nums">{{ fmtInt(d.kpis.oferta_cosecha) }} tallos</strong>
                  </div>
                </div>
                <ol class="tpl-steps">
                  <li>Carga tus plantillas Excel oficiales vacías.</li>
                  <li>El motor inyecta la proyección vigente respetando fórmulas, hojas y estilos.</li>
                  <li>Descarga el archivo listo (o paquete .zip si subes varios).</li>
                </ol>
              </div>
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="setHorizonte(horizonteActual(), modo())">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Balance Oferta vs Plan de Producción...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .bal-cap-alert { margin-bottom: 4px; padding: 5px 10px; font-size: 11.5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; flex-shrink: 0; }
    .bal-top-chart { flex: 1.75 1 0; height: auto; min-height: 220px; }
    .bal-top-chart.bal-protagonista { flex: 2 1 0; min-height: 290px; }
    .bal-table-full { flex: 1 1 0; min-height: 0; overflow: auto; }
    .ibcs-strip-card { margin-top: 0; padding: 8px 14px; flex: 1 1 0; display: flex; flex-direction: column; min-height: 150px; }
    .ibcs-head {
      display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 4px; flex-wrap: wrap;
      h3 { margin: 0; font-size: 13.5px; font-weight: 600; }
    }
    .legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; color: var(--apex-muted-fg); }
    .leg-item { display: inline-flex; align-items: center; gap: 5px; }
    .sw { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }
    .ibcs-chart { width: 100%; flex: 1; min-height: 105px; }
    .section-gap { flex-shrink: 0; }
    .bal-flex { display: flex; flex-direction: column; gap: 8px; flex: 1; min-height: 0; }
    .full-card { min-height: clamp(260px, 42dvh, 520px); }
    @media (max-width: 960px) {
      :host, .bal-flex, .full-card { height: auto; overflow: visible; }
      .scroll-body { max-height: 62vh; }
    }
    .rng-lbl { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--apex-muted-fg); }
    .tpl-grid { flex: 1; min-height: 0; display: grid; grid-template-columns: 1.35fr 1fr; gap: 14px; align-items: start; }
    .tpl-drop {
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 10px; min-height: 260px;
      border: 1.5px dashed var(--apex-border); border-radius: 10px; padding: 24px; background: var(--bg-subtle); text-align: center;
    }
    .tpl-icon { width: 52px; height: 52px; border-radius: 12px; display: grid; place-items: center; background: color-mix(in srgb, var(--tp-brand-primary) 12%, transparent); color: var(--tp-brand-primary); }
    .tpl-title { font-size: 14px; font-weight: 700; color: var(--text-primary); }
    .tpl-files { display: flex; flex-wrap: wrap; justify-content: center; gap: 6px; max-width: 100%; }
    .tpl-file-chip { font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 999px; background: var(--bg-surface); border: 1px solid var(--border-subtle); }
    .tpl-summary {
      display: flex; flex-direction: column; justify-content: flex-start; gap: 14px; padding: 18px; min-height: 260px;
      border: 1px solid var(--border-subtle); border-radius: 10px; background: var(--bg-subtle);
      h4 { margin: 0; font-size: 13px; font-weight: 700; color: var(--text-primary); }
    }
    .tpl-meta-list { display: flex; flex-direction: column; gap: 8px; }
    .tpl-meta-row { display: flex; justify-content: space-between; align-items: center; font-size: 12px; padding-bottom: 6px; border-bottom: 1px solid var(--border-subtle); span { color: var(--text-muted); } }
    .tpl-steps { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; font-size: 11.5px; color: var(--text-muted); line-height: 1.4; }
    @media (max-width: 900px) { .tpl-grid { grid-template-columns: 1fr; } }
    .ref-col-head {
      background: color-mix(in srgb, var(--tp-brand-primary) 12%, transparent);
      color: var(--apex-primary);
      font-weight: 700;
      border-left: 2px solid var(--apex-primary);
      border-right: 2px solid var(--apex-primary);
    }
    .ref-col {
      background: color-mix(in srgb, var(--tp-brand-primary) 5%, transparent);
      border-left: 2px solid color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
      border-right: 2px solid color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
    }
  `]
})
export class BalanceSopComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly loadBalance$ = new Subject<{ horizonte: number; semInicio?: string; semFin?: string }>();
  private readonly loadBrechas$ = new Subject<void>();

  readonly modo = signal<'14' | '52' | 'custom'>('52');
  readonly filtrosAbiertos = signal(false);
  readonly matrizFiltrosOpen = signal(false);
  readonly brechasFiltrosOpen = signal(false);
  readonly tab = signal<'balance' | 'matriz' | 'brechas' | 'plantillas'>('balance');
  readonly balanceVista = signal<'grafica' | 'tabla' | 'mixta'>('grafica');

  matrizFiltrosCount(): number {
    return (this.queryMat().trim() ? 1 : 0) + (this.filtroFlorMat() ? 1 : 0) + (this.mostrarInactivas() ? 1 : 0);
  }

  brechasFiltrosCount(): number {
    return (this.gapSem !== 'Consolidado' ? 1 : 0)
      + (this.gapFlor !== 'Todas' ? 1 : 0)
      + (this.gapColor !== 'Todos' ? 1 : 0)
      + (this.gapGran() !== 'flor' ? 1 : 0);
  }

  limpiarFiltros(): void {
    this.filtrosAbiertos.set(false);
    this.setHorizonte(52, '52');
  }

  limpiarMatrizFiltros(): void {
    this.queryMat.set('');
    this.filtroFlorMat.set('');
    this.mostrarInactivas.set(false);
    this.matrizFiltrosOpen.set(false);
  }

  limpiarBrechasFiltros(): void {
    this.gapSem = 'Consolidado';
    this.gapFlor = 'Todas';
    this.gapColor = 'Todos';
    this.gapGran.set('flor');
    this.brechasFiltrosOpen.set(false);
    this.cargarBrechas();
  }
  readonly data = signal<any>(null);
  readonly errorMsg = signal<string | null>(null);
  readonly horizonteActual = signal(52);
  readonly semDesde = signal('');
  readonly semHasta = signal('');

  readonly filtroFlorMat = signal('');
  readonly queryMat = signal('');
  readonly mostrarInactivas = signal(false);
  readonly brechasData = signal<any>(null);
  readonly brechasErr = signal<string | null>(null);
  readonly coloresBrechas = computed<string[]>(() => {
    const raw: string[] = this.brechasData()?.colores || [];
    const seen = new Map<string, string>();
    for (const c of raw) {
      const norm = normalizeColorLabel(c);
      if (norm && !seen.has(norm.toLowerCase())) seen.set(norm.toLowerCase(), norm);
    }
    return Array.from(seen.values()).sort();
  });
  gapSem = 'Consolidado';
  gapFlor = 'Todas';
  gapColor = 'Todos';
  readonly gapGran = signal<'flor' | 'flor_color' | 'sku'>('flor');

  readonly tipoPlantilla = signal<'PER13' | 'PER52'>('PER13');
  readonly selectedFiles = signal<File[]>([]);
  readonly tplLoading = signal(false);
  readonly tplMsg = signal('');

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtSignedInt = fmtSignedInt;
  readonly fmtPct = fmtPct;

  readonly semColsRaw = computed(() => (this.data()?.semanas || []).map((s: string) => s.replace('S', '')));
  readonly floresMatriz = computed(() => {
    const rows = this.data()?.matriz_variedades || [];
    const activos = this.mostrarInactivas() ? rows : rows.filter((r: any) => Number(r['Total'] ?? 0) > 0);
    return Array.from(new Set(activos.map((r: any) => String(r['Flor'] || '')).filter(Boolean))).sort();
  });
  readonly inactivasCount = computed(() => {
    const rows = this.data()?.matriz_variedades || [];
    const fl = this.filtroFlorMat();
    const byFlor = fl ? rows.filter((r: any) => r['Flor'] === fl) : rows;
    return byFlor.filter((r: any) => Number(r['Total'] ?? 0) === 0).length;
  });
  readonly matrizFiltrada = computed(() => {
    const rows = this.data()?.matriz_variedades || [];
    const fl = this.filtroFlorMat();
    const q = this.queryMat().trim().toLowerCase();
    let res = fl ? rows.filter((r: any) => r['Flor'] === fl) : rows;
    if (q) {
      res = res.filter((r: any) =>
        String(r['Variedad'] || '').toLowerCase().includes(q) ||
        String(r['Color'] || '').toLowerCase().includes(q)
      );
    }
    return this.mostrarInactivas() ? res : res.filter((r: any) => Number(r['Total'] ?? 0) > 0);
  });
  readonly matrizTotales = computed<Record<string, number>>(() => {
    const rows = this.matrizFiltrada();
    const cols = this.semColsRaw();
    const totals: Record<string, number> = { Total: 0 };
    for (const s of cols) totals[s] = 0;
    for (const r of rows) {
      totals['Total'] += Number(r['Total'] ?? 0);
      for (const s of cols) totals[s] += Number(r[s] ?? 0);
    }
    return totals;
  });
  readonly brechasTotales = computed(() => this.brechasData()?.totales ?? {
    oferta: 0,
    plan: 0,
    diferencia: 0,
    cobertura_pct: 0,
    diagnostico: 'Sin datos',
    status: 'neutral' as const,
  });
  readonly selectedFileNames = computed(() => this.selectedFiles().map(f => f.name).join(', '));

  readonly tramosAreaChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const s = d.serie_semanal || [];
    const { axisClr, gridClr, pillBg, actual, tpPrimary, tpSecondary, tpCap, tpWarn, yAxisFormatCompact } = chartTheme(dark);

    const yrIdx = s.findIndex((x: any, i: number) => i > 0 && x.semana_num.slice(0, 4) !== s[i - 1].semana_num.slice(0, 4));
    const yrMark = yrIdx > 0 ? [{
      xAxis: yrIdx,
      label: {
        formatter: s[yrIdx].semana_num.slice(0, 4),
        color: axisClr,
        fontSize: 10,
        fontWeight: 700,
        position: 'end' as const,
        distance: 4,
        offset: [14, 14],
        backgroundColor: pillBg,
        padding: [1, 5],
        borderRadius: 4,
      },
      lineStyle: { color: axisClr, type: 'dashed' as const, width: 1.5 },
    }] : [];

    let t1End = -1;
    let t2End = -1;
    s.forEach((x: any, i: number) => {
      if (x.tramo_1_campo > 0) t1End = i;
      if (x.tramo_2_pedidos > 0) t2End = i;
    });
    const tramoAreas: any[] = [];
    if (t1End >= 0) {
      tramoAreas.push([
        {
          xAxis: 0,
          name: t1End >= 2 ? 'T1 · Campo' : 'T1',
          itemStyle: { color: withAlpha(tpPrimary, dark ? 0.14 : 0.10), borderColor: withAlpha(tpPrimary, 0.28), borderWidth: 1 },
          label: { show: t1End >= 1, position: 'insideBottomLeft', fontSize: 10, fontWeight: 600, color: tpPrimary, distance: 6 },
        },
        { xAxis: t1End },
      ]);
    }
    const esPerenne = this.api.tipoCultivoActivo() === 'perenne';
    if (!esPerenne && t2End > t1End && t2End >= 0) {
      const t2Start = Math.max(0, t1End);
      const t2Len = t2End - t2Start + 1;
      tramoAreas.push([
        {
          xAxis: t2Start,
          name: t2Len >= 3 ? 'T2 · Enraiz.' : 'T2',
          itemStyle: { color: withAlpha(tpWarn, dark ? 0.16 : 0.12), borderColor: withAlpha(tpWarn, 0.34), borderWidth: 1 },
          label: { show: t2Len >= 2, position: 'insideBottomLeft', fontSize: 10, fontWeight: 600, color: tpWarn, distance: 6 },
        },
        { xAxis: t2End },
      ]);
    }
    const t3Start = esPerenne ? Math.max(0, t1End) : Math.max(0, t1End, t2End);
    if (s.length - 1 > t3Start || (t1End < 0 && t2End < 0 && s.length > 0)) {
      const startIdx = (t1End < 0 && t2End < 0) ? 0 : t3Start;
      const t3Len = s.length - startIdx;
      const t3Name = esPerenne ? (t3Len >= 4 ? 'T2 · Pedidos / Plan' : 'T2') : (t3Len >= 4 ? 'T3 · Pedido MVA' : 'T3');
      tramoAreas.push([
        {
          xAxis: startIdx,
          name: t3Name,
          itemStyle: { color: withAlpha(tpSecondary, dark ? 0.10 : 0.07), borderColor: withAlpha(tpSecondary, 0.22), borderWidth: 1 },
          label: { show: t3Len >= 2, position: 'insideBottomLeft', fontSize: 10, fontWeight: 600, color: tpSecondary, distance: 6 },
        },
        { xAxis: s.length - 1 },
      ]);
    }

    const peakIndices = new Set<number>();
    const sortedByVal = s.map((x: any, i: number) => ({ v: Number(x.oferta_total || 0), i })).sort((a: any, b: any) => b.v - a.v);
    for (const item of sortedByVal) {
      if (Array.from(peakIndices).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIndices.add(item.i);
        if (peakIndices.size === 3) break;
      }
    }
    const minIdx = s.reduce((best: number, x: any, i: number) => (Number(x.oferta_total || 0) < Number(s[best]?.oferta_total || 0) ? i : best), 0);
    const maxVal = Math.max(...s.map((x: any) => Math.max(Number(x.oferta_total || 0), Number(x.plan_maestro || 0), Number(x.plan_original || 0))), 1);
    const yMax = Math.ceil((maxVal * 1.24) / 50000) * 50000;
    const useZoom = s.length > 26;

    return {
      animation: false,
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, left: 0, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 46, right: 24, top: 40, bottom: useZoom ? 38 : 24 },
      ...(useZoom ? {
        dataZoom: [
          { type: 'inside', startValue: 0, endValue: 25 },
          {
            type: 'slider',
            height: 14,
            bottom: 4,
            startValue: 0,
            endValue: 25,
            borderColor: 'transparent',
            fillerColor: withAlpha(tpPrimary, 0.18),
            handleSize: '85%',
            showDetail: false,
          },
        ],
      } : {}),
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: s.map((x: any) => fmtSem(x.semana_num)),
        axisLabel: { color: axisClr, fontSize: 10, interval: useZoom ? 1 : (s.length > 18 ? 1 : 0), rotate: 0 },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: {
        type: 'value',
        max: yMax,
        axisLabel: {
          color: axisClr,
          fontSize: 10,
          formatter: yAxisFormatCompact,
        },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        {
          name: 'Oferta Biológica (3 Tramos)',
          type: 'line',
          smooth: 0.32,
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIndices.has(p.dataIndex) || p.dataIndex === minIdx ? 6 : 0),
          itemStyle: { color: tpPrimary },
          lineStyle: { width: 2.5 },
          areaStyle: { opacity: 0.16, color: tpPrimary },
          ...(tramoAreas.length ? { markArea: { silent: true, data: tramoAreas } } : {}),
          label: { show: false },
          data: s.map((x: any, i: number) => {
            const v = Number(x.oferta_total || 0);
            const isPeak = peakIndices.has(i);
            const isMin = i === minIdx;
            if (!isPeak && !isMin) return v;
            return {
              value: v,
              label: {
                show: true,
                position: 'top',
                align: i >= s.length - 2 ? 'right' : (i <= 1 ? 'left' : 'center'),
                distance: 8,
                offset: [0, -6],
                fontSize: 9.5,
                fontWeight: 700,
                ...crispLabelPill(dark),
                formatter: isPeak ? `${Math.round(v / 1000)}k` : `Min ${Math.round(v / 1000)}k`,
              },
            };
          }),
        },
        {
          name: 'Plan Ajustado (Capacidad)',
          type: 'line',
          smooth: 0.25,
          symbol: 'none',
          itemStyle: { color: actual },
          lineStyle: GOAL_LINE_STYLES.cap(actual),
          data: s.map((x: any) => x.plan_maestro),
          markLine: { symbol: 'none', silent: true, animation: false, data: yrMark },
        },
        {
          name: 'Plan Original',
          type: 'line',
          smooth: 0.25,
          symbol: 'none',
          itemStyle: { color: tpCap },
          lineStyle: GOAL_LINE_STYLES.stretch(tpCap),
          data: s.map((x: any) => x.plan_original ?? x.plan_maestro),
        },
      ],
    };
  });

  readonly ibcsBrechaChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const s = d.serie_semanal || [];
    const theme = chartTheme(dark);
    const { axisClr, gridClr, yAxisFormatCompact } = theme;
    const glZero = (d.goal_lines || []).find((g: any) => g.id === 'brecha_cero');
    const ibcsColor = (x: any): string => resolveIbcsColor(x, theme);
    const gapLabelIdx = new Set<number>();
    const byAbsGap = s.map((x: any, i: number) => ({ v: Math.abs(Number(x.brecha || 0)), i })).sort((a: any, b: any) => b.v - a.v);
    for (const item of byAbsGap) {
      if (Array.from(gapLabelIdx).every(idx => Math.abs(idx - item.i) >= 4)) {
        gapLabelIdx.add(item.i);
        if (gapLabelIdx.size === 4) break;
      }
    }
    const maxPos = Math.max(...s.map((x: any) => Number(x.brecha || 0)), 0);
    const minNeg = Math.min(...s.map((x: any) => Number(x.brecha || 0)), 0);
    const yMax = Math.ceil((maxPos * 1.28) / 50000) * 50000 || 50000;
    const yMin = Math.floor((minNeg * 1.38) / 50000) * 50000 || -50000;
    return {
      animation: false,
      tooltip: crispTooltip(dark, 'axis'),
      grid: { left: 48, right: 28, top: 22, bottom: 28 },
      xAxis: {
        type: 'category',
        data: s.map((x: any) => fmtSem(x.semana_num)),
        axisLabel: { color: axisClr, fontSize: 10, interval: s.length > 36 ? 3 : (s.length > 18 ? 1 : 0), rotate: 0 },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: {
        type: 'value',
        min: yMin,
        max: yMax,
        splitNumber: 2,
        axisLabel: {
          color: axisClr,
          fontSize: 10,
          formatter: yAxisFormatCompact,
        },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        {
          name: 'Brecha (Tallos)',
          type: 'bar',
          barWidth: 3,
          data: s.map((x: any) => ({ value: x.brecha, itemStyle: { color: ibcsColor(x) } })),
          markLine: { symbol: 'none', silent: true, animation: false, label: { show: false }, lineStyle: { ...goalLineStyleForKind(glZero?.kind, axisClr), width: 1.2 }, data: [{ yAxis: glZero?.value ?? 0 }] },
        },
        {
          name: 'Pin',
          type: 'scatter',
          symbolSize: 8,
          tooltip: { show: false },
          label: { show: false },
          data: s.map((x: any, i: number) => {
            const v = Number(x.brecha || 0);
            const showLbl = gapLabelIdx.has(i);
            const k = Math.round(v / 1000);
            return {
              value: x.brecha,
              itemStyle: { color: ibcsColor(x) },
              ...(showLbl ? {
                label: {
                  show: true,
                  position: v >= 0 ? 'top' : 'bottom',
                  distance: 4,
                  offset: [0, v >= 0 ? -2 : 2],
                  fontSize: 9.5,
                  fontWeight: 700,
                  ...crispLabelPill(dark),
                  formatter: k >= 0 ? `+${k}k` : `${k}k`,
                },
              } : {}),
            };
          }),
        },
      ],
    };
  });

  constructor() {
    this.loadBalance$
      .pipe(
        switchMap(({ horizonte, semInicio, semFin }) => {
          this.errorMsg.set(null);
          return this.api.getM03Balance(horizonte, semInicio, semFin).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Balance Oferta vs Plan de Producción. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        const disp = res?.semanas_disponibles || [];
        if (disp.length && !this.semDesde()) {
          this.semDesde.set(disp[0]);
          this.semHasta.set(disp[Math.min(13, disp.length - 1)]);
        }
        if (this.tab() === 'brechas') this.cargarBrechas();
      });

    this.loadBrechas$
      .pipe(
        switchMap(() => {
          this.brechasErr.set(null);
          const d = this.data();
          return this.api.getM03Brechas({
            horizonte: d?.horizonte ?? 52,
            semInicio: this.modo() === 'custom' ? this.semDesde() : undefined,
            semFin: this.modo() === 'custom' ? this.semHasta() : undefined,
            semana: this.gapSem,
            flor: this.gapFlor,
            color: this.gapColor,
            granularidad: this.gapGran(),
          }).pipe(
            catchError(() => {
              this.brechasErr.set('No se pudo cargar el diagnóstico de brechas.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        let changed = false;
        if (this.gapFlor !== 'Todas' && !(res?.flores || []).includes(this.gapFlor)) {
          this.gapFlor = 'Todas';
          changed = true;
        }
        if (this.gapColor !== 'Todos' && !(res?.colores || []).includes(this.gapColor)) {
          this.gapColor = 'Todos';
          changed = true;
        }
        this.brechasData.set(res);
        if (changed) this.cargarBrechas();
      });
  }

  ngOnInit(): void {
    this.setHorizonte(52, '52');
  }

  setHorizonte(h: number, m: '14' | '52' | 'custom'): void {
    this.horizonteActual.set(h);
    this.modo.set(m);
    this.loadBalance$.next({ horizonte: h });
  }

  cambiarRango(desde: string, hasta: string): void {
    this.semDesde.set(desde);
    const h = hasta >= desde ? hasta : desde;
    this.semHasta.set(h);
    this.loadBalance$.next({ horizonte: 52, semInicio: desde, semFin: h });
  }

  abrirBrechas(): void {
    this.tab.set('brechas');
    this.cargarBrechas();
  }

  setGranularidad(g: 'flor' | 'flor_color' | 'sku'): void {
    this.gapGran.set(g);
    this.cargarBrechas();
  }

  cargarBrechas(): void {
    this.loadBrechas$.next();
  }

  onTemplatesSelected(ev: Event): void {
    const inp = ev.target as HTMLInputElement;
    this.selectedFiles.set(inp.files ? Array.from(inp.files) : []);
  }

  isActualWeek(sem: string): boolean {
    const target = String(this.data()?.gobernanza?.semana_corte || '').trim();
    if (!target) return false;
    const norm = String(sem || '').trim();
    return norm === target || `S${norm}` === target;
  }

  procesarPlantillas(fileInput?: HTMLInputElement): void {
    const files = this.selectedFiles();
    if (!files.length) return;
    this.tplLoading.set(true);
    this.tplMsg.set('');
    this.api.procesarPlantillasM03(files).subscribe({
      next: res => {
        this.tplLoading.set(false);
        const list = (res.files || []).map(f => {
          const bin = atob(f.content_b64);
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          return {
            filename: f.filename,
            blob: new Blob([bytes], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }),
          };
        });
        list.forEach((item, idx) => {
          setTimeout(() => {
            const url = URL.createObjectURL(item.blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = item.filename;
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
          }, idx * 500);
        });
        this.selectedFiles.set([]);
        if (fileInput) fileInput.value = '';
        this.setHorizonte(this.data()?.horizonte ?? 52, this.modo());
        const msgOk = `${list.length} plantilla(s) descargadas · PER4 congelado automáticamente`;
        this.tplMsg.set(msgOk);
        this.toast.success(msgOk);
      },
      error: () => {
        this.tplLoading.set(false);
        this.tplMsg.set('Error al procesar plantillas');
        this.toast.error('Error al procesar plantillas');
      },
    });
  }

  exportCsv(): void {
    const d = this.data();
    if (!d) return;
    const headers = ['Semana', 'Daisy', 'Cushion', 'Novelty', 'Oferta', 'Plan', 'Brecha', 'CoberturaPct'];
    const rows = (d.serie_semanal || []).map((s: any) => [
      s.semana, s.oferta_daisy || 0, s.oferta_cushion || 0, s.oferta_novelty || 0,
      s.oferta_total, s.plan_maestro, s.brecha, s.cobertura_pct,
    ]);
    const fname = `Balance_SOP_${d.horizonte}w.xlsx`;
    this.api.exportarExcelTabla(fname, 'Balance SOP', headers, rows).subscribe({
      next: (blob) => downloadBlob(blob, fname),
      error: () => this.toast.error('No se pudo exportar Balance S&OP a Excel.'),
    });
  }

  exportMatrizCsv(): void {
    const rows = this.matrizFiltrada();
    if (!rows.length) return;
    const cols = ['Flor', 'Color', 'Variedad', ...this.semColsRaw(), 'Total'];
    const body = rows.map((r: any) => cols.map(c => r[c] ?? ''));
    this.api.exportarExcelTabla('Matriz_Variedades_SOP.xlsx', 'Matriz Variedades', cols, body).subscribe({
      next: (blob) => downloadBlob(blob, 'Matriz_Variedades_SOP.xlsx'),
      error: () => this.toast.error('No se pudo exportar Matriz de Variedades a Excel.'),
    });
  }
}

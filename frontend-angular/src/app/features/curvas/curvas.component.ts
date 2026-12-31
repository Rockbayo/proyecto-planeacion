import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { chartTheme, colorPorFlor, copyTextToClipboard, crispTooltip, downloadBlob, fmtDec1, fmtInt, fmtPct, fmtSem, normalizeColorLabel } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { ToastService } from '../../shared/toast/toast.service';
import { MoreMenuComponent } from '../../shared/more-menu/more-menu.component';

@Component({
  selector: 'app-curvas',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, MoreMenuComponent],
  template: `

    @if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn primary" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      @if (data(); as d) {
        <div class="apex-kpi-grid">
          @if (tab() === 'analisis') {
            <app-kpi-card label="Ciclos Totales (lotes)" [value]="fmtInt(analisisKpis().ciclos)" [delta]="analisisKpis().scope" icon="layers" accent="var(--tp-series-cap)" status="optimal" />
            <app-kpi-card label="Plantas Sembradas" [value]="fmtInt(analisisKpis().plantas)" [subtitle]="'~' + fmtInt(analisisKpis().ciclos > 0 ? analisisKpis().plantas / analisisKpis().ciclos : 0) + ' / lote'" icon="sprout" accent="var(--tp-series-secondary)" status="optimal" />
            <app-kpi-card label="Tallos Cosechados" [value]="fmtInt(analisisKpis().tallos)" [subtitle]="'~' + fmtInt(analisisKpis().ciclos > 0 ? analisisKpis().tallos / analisisKpis().ciclos : 0) + ' / lote'" icon="trend" accent="var(--tp-brand-primary)" status="optimal" />
            <app-kpi-card label="Aprovechamiento &amp; Ciclo" [value]="fmtDec1(analisisKpis().aprov_pct) + '%'" [delta]="'Inicio ' + analisisKpis().dia_inicio + 'd · Pico ' + analisisKpis().dia_pico + 'd'" icon="percent" accent="var(--tp-brand-primary)" status="optimal" />
          } @else if (tab() === 'labores') {
            <app-kpi-card label="Semana Operativa" [value]="d.labores?.semana || '-'" icon="calendar" accent="var(--tp-series-cap)" status="optimal" />
            <app-kpi-card label="Camas Desbotone" [value]="fmtInt(d.labores?.desbotone?.length || 0)" icon="beds" accent="var(--tp-brand-primary)" status="optimal" />
            <app-kpi-card label="Camas Arranque" [value]="fmtInt(d.labores?.arranques?.length || 0)" icon="beds" accent="var(--tp-state-warn)" status="warning" />
            <app-kpi-card label="Plantas en Arranque" [value]="fmtInt(plantasArranque())" [subtitle]="'~' + fmtInt((d.labores?.arranques?.length || 0) > 0 ? plantasArranque() / d.labores.arranques.length : 0) + ' / cama'" icon="sprout" accent="var(--tp-brand-primary)" status="optimal" />
          } @else if (tab() === 'perdidas') {
            <app-kpi-card label="Pérdidas Totales (tallos)" [value]="fmtInt(d.perdidas?.total_perdidas)" [delta]="fmtDec1(d.perdidas?.pct_sobre_plantas) + '% sobre plantas'" icon="trend" accent="var(--tp-state-danger)" status="warning" />
            <app-kpi-card label="Causa Principal" [value]="d.perdidas?.causas?.[0]?.causa || '-'" [delta]="fmtInt(d.perdidas?.causas?.[0]?.tallos || 0) + ' tallos'" [subtitle]="fmtDec1(d.perdidas?.causas?.[0]?.pct_perdida || 0) + '% del total'" icon="target" accent="var(--tp-state-warn)" status="warning" />
            <app-kpi-card label="Lotes Auditados" [value]="fmtInt(d.analisis?.kpis?.ciclos)" icon="layers" accent="var(--tp-series-cap)" status="optimal" />
            <app-kpi-card label="Aprovechamiento Neto" [value]="fmtDec1(d.analisis?.kpis?.aprov_pct) + '%'" icon="percent" accent="var(--tp-brand-primary)" status="optimal" />
          } @else {
            <app-kpi-card label="Variedades Filtradas" [value]="fmtInt(catalogoFiltrado().length)" [delta]="'de ' + fmtInt(d.total_variedades)" [subtitle]="'Catálogo: ' + fmtInt(d.total_catalogo || 0)" icon="layers" accent="var(--tp-brand-primary)" status="optimal" />
            <app-kpi-card label="Ciclo Promedio (días)" [value]="fmtDec1(promedios().ciclo)" [subtitle]="'Corte luz: ' + fmtDec1(promedios().corte) + ' d'" icon="clock" accent="var(--tp-series-cap)" status="optimal" />
            <app-kpi-card label="Inicio / Pico Prom." [value]="fmtDec1(promedios().inicio) + 'd / ' + fmtDec1(promedios().pico) + 'd'" [subtitle]="'Desbotone: ' + fmtDec1(promedios().desb) + ' d'" icon="calendar" accent="var(--tp-series-secondary)" status="optimal" />
            <app-kpi-card label="Aprovechamiento Prom." [value]="fmtDec1(promedios().aprov) + '%'" icon="percent" accent="var(--tp-brand-primary)" status="optimal" />
          }
        </div>

        <div class="subtabs-wrap">
          <div class="subtabs-bar">
            <button type="button" [class.active]="tab() === 'analisis'" (click)="tab.set('analisis')">Análisis por Flor y Periodo</button>
            <button type="button" [class.active]="tab() === 'catalogo'" (click)="tab.set('catalogo')">Catálogo Analizado &amp; Curvas</button>
            <button type="button" [class.active]="tab() === 'labores'" (click)="tab.set('labores')">Labores en Cultivo</button>
            <button type="button" [class.active]="tab() === 'perdidas'" (click)="tab.set('perdidas')">Calidad &amp; Pérdidas (Piloto)</button>
          </div>
          <div class="tab-tools">
            <select class="apex-select" [ngModel]="florFiltro()" (ngModelChange)="setFlor($event)" title="Filtro global por tipo de flor">
              <option value="">Todas las flores</option>
              @for (fl of d.por_flor || []; track fl.flor) {
                <option [value]="fl.flor">{{ fl.flor }}</option>
              }
            </select>
          </div>
        </div>

        @if (tab() === 'analisis') {
          <div class="curvas-flex">
            <div class="apex-card toolbar-card">
              <div class="tools" style="justify-content: space-between; width: 100%;">
                <div class="tools">
                  <label class="fld-inline">
                    <span>Desde</span>
                    <select class="apex-select" [ngModel]="semDesde()" (ngModelChange)="semDesde.set($event); cargar()">
                      @for (s of d.analisis?.semanas_disponibles || []; track s) {
                        <option [value]="s">{{ fmtSem(s) }}</option>
                      }
                    </select>
                  </label>
                  <label class="fld-inline">
                    <span>Hasta</span>
                    <select class="apex-select" [ngModel]="semHasta()" (ngModelChange)="semHasta.set($event); cargar()">
                      @for (s of d.analisis?.semanas_disponibles || []; track s) {
                        <option [value]="s">{{ fmtSem(s) }}</option>
                      }
                    </select>
                  </label>
                  <button type="button" class="apex-btn" (click)="verUltimoMes()">Último Mes</button>
                  <button type="button" class="apex-btn" (click)="verTodoHistorico()">Todo</button>
                  @if (vistaAnalisis() === 'variedad') {
                    <select class="apex-select" [ngModel]="selected()?.nombre || ''" (ngModelChange)="seleccionarPorNombre($event)">
                      @for (v of catalogoFiltrado(); track v.id) {
                        <option [value]="v.nombre">{{ v.nombre }} ({{ v.flor }})</option>
                      }
                    </select>
                  }
                </div>
                <div class="apex-segmented">
                  <button type="button" [class.active]="vistaAnalisis() === 'flor'" (click)="vistaAnalisis.set('flor')">Por Tipo de Flor</button>
                  <button type="button" [class.active]="vistaAnalisis() === 'variedad'" (click)="vistaAnalisis.set('variedad')">Por Variedad</button>
                </div>
              </div>
            </div>

            <app-ibcs-chart-wrapper
              class="fill-chart"
              [title]="vistaAnalisis() === 'flor' ? 'Comportamiento Fenológico por Días de Vida (Curvas Calibradas)' : ('Curva Calibrada — ' + (selected()?.nombre || '') + ' (' + (selected()?.flor || '') + ')')"
              [subtitle]="vistaAnalisis() === 'flor' ? ('α vigente por flor · ' + fmtSem(d.analisis?.sem_desde) + ' → ' + fmtSem(d.analisis?.sem_hasta)) : ('Periodo ' + fmtSem(d.analisis?.sem_desde) + ' → ' + fmtSem(d.analisis?.sem_hasta) + ' · Ciclos: ' + (d.analisis?.resumen_variedad?.[selected()?.nombre || '']?.ciclos ?? 0) + ' · Inicio: día ' + (d.analisis?.resumen_variedad?.[selected()?.nombre || '']?.dia_inicio || selected()?.dia_inicio || 0) + ' · Pico: día ' + (d.analisis?.resumen_variedad?.[selected()?.nombre || '']?.dia_pico || selected()?.dia_pico || 0))"
              [options]="analisisChart()"
              [height]="0" />

            <div class="apex-grid-2">
              <div class="apex-card auto-card">
                <div class="cat-head u-mb-6">
                  <h3 class="card-title">Resumen por Tipo de Flor ({{ fmtSem(d.analisis?.sem_desde) }} → {{ fmtSem(d.analisis?.sem_hasta) }})</h3>
                </div>
                <div class="apex-table-wrap scroll-body">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr>
                        <th>Flor</th><th class="num">Ciclos</th><th class="num">Plantas</th>
                        <th class="num">Tallos</th><th style="min-width: 130px;">Aprovechamiento</th>
                        <th class="num">Inicio</th><th class="num">Pico</th>
                      </tr>
                    </thead>
                    <tbody>
                      @for (r of d.analisis?.resumen_flor || []; track r.flor) {
                        <tr
                          class="click-row"
                          tabindex="0"
                          [class.sel-row]="florFiltro() === r.flor"
                          (click)="toggleFlorAnalisis(r.flor)"
                          (keydown.enter)="toggleFlorAnalisis(r.flor)"
                          (keydown.space)="$event.preventDefault(); toggleFlorAnalisis(r.flor)">
                          <td><strong>{{ r.flor }}</strong></td>
                          <td class="num">{{ fmtInt(r.ciclos) }}</td>
                          <td class="num">{{ fmtInt(r.plantas) }}</td>
                          <td class="num">{{ fmtInt(r.tallos) }}</td>
                          <td>
                            <div class="aprov-bar-wrap">
                              <div class="aprov-track"><div class="aprov-fill" [style.width.%]="Math.min(100, r.aprov_pct)"></div></div>
                              <strong>{{ fmtDec1(r.aprov_pct) }}%</strong>
                            </div>
                          </td>
                          <td class="num">{{ fmtInt(r.dia_inicio) }} d</td>
                          <td class="num"><strong>{{ fmtInt(r.dia_pico) }} d</strong></td>
                        </tr>
                      }
                    </tbody>
                    <tfoot>
                      <tr class="tot-row click-row" (click)="setFlor('')">
                        <td><strong>TOTAL / PROM.</strong></td>
                        <td class="num"><strong>{{ fmtInt(d.analisis?.kpis?.ciclos) }}</strong></td>
                        <td class="num"><strong>{{ fmtInt(d.analisis?.kpis?.plantas) }}</strong></td>
                        <td class="num"><strong>{{ fmtInt(d.analisis?.kpis?.tallos) }}</strong></td>
                        <td>
                          <div class="aprov-bar-wrap">
                            <div class="aprov-track"><div class="aprov-fill" [style.width.%]="Math.min(100, d.analisis?.kpis?.aprov_pct || 0)"></div></div>
                            <strong>{{ fmtDec1(d.analisis?.kpis?.aprov_pct) }}%</strong>
                          </div>
                        </td>
                        <td class="num"><strong>{{ fmtInt(d.analisis?.kpis?.dia_inicio) }} d</strong></td>
                        <td class="num"><strong>{{ fmtInt(d.analisis?.kpis?.dia_pico) }} d</strong></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>

              <div class="apex-card auto-card">
                <div class="cat-head u-mb-6">
                  <div>
                    <h3 class="card-title">Parámetros S&amp;OP para Planeación (Últimas 52 sem.)</h3>
                    @if (d.analisis?.sop_planeacion_52w; as sp) {
                      <p class="card-sub">{{ fmtSem(sp.sem_desde) }} → {{ fmtSem(sp.sem_hasta) }} · {{ fmtInt(sp.lotes) }} lotes (ventana fija)</p>
                    }
                  </div>
                  <button type="button" class="apex-btn" (click)="copiarPlanParaExcel()" title="Copiar matriz CU / DA / NV para pegar en B2:D4 de la plantilla de Planeación">
                    {{ copiadoPlanMsg() || 'Copiar para Excel' }}
                  </button>
                </div>
                <div class="apex-table-wrap scroll-body">
                  @if (planSinoEsCrisantemo()) {
                    <table class="apex-table compact-tbl">
                      <thead>
                        <tr>
                          <th>Parámetro</th>
                          <th class="num">CU (Cushion)</th>
                          <th class="num">DA (Daisy)</th>
                          <th class="num">NV (Novelty)</th>
                        </tr>
                      </thead>
                      <tbody>
                        @if (planSinoDatos(); as ps) {
                          <tr>
                            <td><strong>Ciclo Exacto (sem)</strong></td>
                            <td class="num">{{ ps.cu ? fmtDec1(ps.cu.ciclo_exacto_sem) : '-' }}</td>
                            <td class="num">{{ ps.da ? fmtDec1(ps.da.ciclo_exacto_sem) : '-' }}</td>
                            <td class="num">{{ ps.nv ? fmtDec1(ps.nv.ciclo_exacto_sem) : '-' }}</td>
                          </tr>
                          <tr>
                            <td><strong>Ciclo Trabajado (sem)</strong></td>
                            <td class="num">{{ ps.cu ? fmtDec1(ps.cu.ciclo_trabajado_sem) : '-' }}</td>
                            <td class="num">{{ ps.da ? fmtDec1(ps.da.ciclo_trabajado_sem) : '-' }}</td>
                            <td class="num">{{ ps.nv ? fmtDec1(ps.nv.ciclo_trabajado_sem) : '-' }}</td>
                          </tr>
                          <tr class="tot-row">
                            <td><strong>Productividad (t/m²/ciclo)</strong></td>
                            <td class="num"><strong>{{ ps.cu ? fmtDec1(ps.cu.prod_real_tm2) : '-' }}</strong></td>
                            <td class="num"><strong>{{ ps.da ? fmtDec1(ps.da.prod_real_tm2) : '-' }}</strong></td>
                            <td class="num"><strong>{{ ps.nv ? fmtDec1(ps.nv.prod_real_tm2) : '-' }}</strong></td>
                          </tr>
                        }
                      </tbody>
                    </table>
                  } @else {
                    <table class="apex-table compact-tbl">
                      <thead>
                        <tr>
                          <th>Parámetro</th>
                          @for (r of planSinoRows(); track r.flor) {
                            <th class="num">{{ r.flor }}</th>
                          }
                        </tr>
                      </thead>
                      <tbody>
                        @if (planSinoRows().length === 0) {
                          <tr><td colspan="2" class="u-empty-cell">Sin curvas históricas en esta sede aún.</td></tr>
                        } @else {
                          <tr>
                            <td><strong>Ciclo Exacto (sem)</strong></td>
                            @for (r of planSinoRows(); track r.flor) {
                              <td class="num">{{ fmtDec1(r.ciclo_exacto_sem || 0) }}</td>
                            }
                          </tr>
                          <tr>
                            <td><strong>Ciclo Trabajado (sem)</strong></td>
                            @for (r of planSinoRows(); track r.flor) {
                              <td class="num">{{ fmtDec1(r.ciclo_trabajado_sem || 0) }}</td>
                            }
                          </tr>
                          <tr class="tot-row">
                            <td><strong>Productividad (t/m²/ciclo)</strong></td>
                            @for (r of planSinoRows(); track r.flor) {
                              <td class="num"><strong>{{ fmtDec1(r.prod_real_tm2 || 0) }}</strong></td>
                            }
                          </tr>
                        }
                      </tbody>
                    </table>
                  }
                </div>
              </div>
            </div>
          </div>
        } @else if (tab() === 'catalogo') {
          <div class="curvas-flex">
            <div class="apex-card full-card">
              <div class="cat-head">
                <h3 class="card-title">Variedades Analizadas ({{ fmtInt(catalogoFiltrado().length) }} de {{ fmtInt(soloEnPeriodo() && variedadesPeriodo().size ? variedadesPeriodo().size : d.total_variedades) }})</h3>
                <div class="tools">
                  <label class="apex-toggle" title="Mostrar solo variedades evaluadas en el periodo seleccionado">
                    <input type="checkbox" [checked]="soloEnPeriodo()" (change)="soloEnPeriodo.set($any($event.target).checked)" />
                    <span class="apex-toggle-track"></span>
                    <span class="apex-toggle-lbl">Solo período</span>
                  </label>
                  <input
                    type="text"
                    class="apex-filter-inp"
                    placeholder="Buscar variedad o color..."
                    aria-label="Buscar variedad o color"
                    [value]="query()"
                    (input)="onSearch($event)" />
                  <select class="apex-select" aria-label="Filtrar catálogo por color" [ngModel]="colorFiltro()" (ngModelChange)="colorFiltro.set($event)">
                    <option value="">Todos los colores</option>
                    @for (c of coloresDisponibles(); track c) { <option [value]="c">{{ c }}</option> }
                  </select>
                  <label class="apex-toggle" title="Habilitar / bloquear edición de corte luz">
                    <input type="checkbox" [checked]="catEditMode()" (change)="catEditMode.set($any($event.target).checked)" />
                    <span class="apex-toggle-track"></span>
                    <span class="apex-toggle-lbl">Edición</span>
                  </label>
                  <app-more-menu (exported)="exportCatalogoCsv()" />
                  @if (catEditMode()) {
                    <button type="button" class="apex-btn primary" [disabled]="savingCorte()" (click)="guardarCorteLuz()">
                      {{ savingCorte() ? 'Guardando...' : 'Guardar Corte Luz' }}
                    </button>
                  }
                </div>
              </div>

              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr>
                      <th>Variedad</th><th>Flor</th><th>Color</th><th class="num">Ciclos</th>
                      <th class="num">Inicio</th><th class="num">Pico</th><th class="num">Desb.</th>
                      <th class="num">Corte Luz</th><th class="num">Ciclo (d)</th><th class="num">Aprov. %</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (v of catalogoFiltrado(); track v.id) {
                      <tr class="click-row" [class.sel-row]="selected()?.id === v.id" (click)="selected.set(v)">
                        <td><strong>{{ v.nombre }}</strong></td>
                        <td class="apex-meta-cell">{{ v.flor }}</td>
                        <td class="apex-meta-cell">{{ v.color }}</td>
                        <td class="num apex-meta-cell">{{ fmtInt(v.ciclos_analizados) }}</td>
                        <td class="num" [class.apex-zero]="!v.dia_inicio">{{ fmtInt(v.dia_inicio) }}</td>
                        <td class="num" [class.apex-zero]="!v.dia_pico">{{ fmtInt(v.dia_pico) }}</td>
                        <td class="num" [class.apex-zero]="!v.dias_desb">{{ fmtInt(v.dias_desb) }}</td>
                        @if (catEditMode()) {
                          <td class="num" (click)="$event.stopPropagation()">
                            <input type="number" class="apex-cell-input num-inp" [class.apex-zero]="!v.corte_luz" [(ngModel)]="v.corte_luz" (ngModelChange)="markDirty(v.nombre, $event)" />
                          </td>
                        } @else {
                          <td class="num" [class.apex-zero]="!v.corte_luz">{{ fmtInt(v.corte_luz) }}</td>
                        }
                        <td class="num"><strong>{{ fmtInt(v.dias_ciclo) }}</strong></td>
                        <td class="num">{{ fmtDec1(v.aprov_pp_pct) }}%</td>
                      </tr>
                    } @empty {
                      <tr>
                        <td colspan="10" class="u-empty-cell">
                          Sin variedades que coincidan con el filtro actual.
                        </td>
                      </tr>
                    }
                  </tbody>
                  @if (catalogoFiltrado().length) {
                    <tfoot>
                      <tr class="tot-row">
                        <td colspan="4"><strong>Promedio ({{ fmtInt(catalogoFiltrado().length) }} var.)</strong></td>
                        <td class="num"><strong>{{ fmtDec1(promedios().inicio) }}</strong></td>
                        <td class="num"><strong>{{ fmtDec1(promedios().pico) }}</strong></td>
                        <td class="num"><strong>{{ fmtDec1(promedios().desb) }}</strong></td>
                        <td class="num"><strong>{{ fmtDec1(promedios().corte) }}</strong></td>
                        <td class="num"><strong>{{ fmtDec1(promedios().ciclo) }}</strong></td>
                        <td class="num"><strong>{{ fmtDec1(promedios().aprov) }}%</strong></td>
                      </tr>
                    </tfoot>
                  }
                </table>
              </div>
            </div>
          </div>
        } @else if (tab() === 'labores') {
          <div class="curvas-flex">
            <div class="apex-card full-card">
              <div class="cat-head">
                <div class="apex-segmented">
                  <button type="button" [class.active]="laborTab() === 'desbotone'" (click)="laborTab.set('desbotone')">Desbotone ({{ fmtInt(d.labores?.desbotone?.length || 0) }})</button>
                  <button type="button" [class.active]="laborTab() === 'arranques'" (click)="laborTab.set('arranques')">Arranques &amp; Liberación ({{ fmtInt(d.labores?.arranques?.length || 0) }})</button>
                </div>
                <div class="tools">
                  <input type="text" class="apex-filter-inp" placeholder="Buscar bloque / variedad..." [ngModel]="laborQuery()" (ngModelChange)="laborQuery.set($event)" />
                  <app-more-menu (exported)="exportLaboresCsv()" />
                </div>
              </div>

              <div class="apex-table-wrap scroll-body">
                @if (laborTab() === 'desbotone') {
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Bloque</th><th>Nave</th><th>Cama</th><th>Lado</th><th>Variedad</th><th>Fecha Siembra</th><th>Día Desb.</th><th>Fecha Proy.</th><th>Día</th></tr>
                    </thead>
                    <tbody>
                      @for (r of desbFiltrado(); track r.bloque + '|' + r.nave + '|' + r.cama + '|' + r.lado + '|' + r.variedad) {
                        <tr>
                          <td><strong>{{ r.bloque }}</strong></td>
                          <td class="apex-meta-cell">{{ r.nave }}</td>
                          <td>{{ r.cama }}</td>
                          <td class="apex-meta-cell">{{ r.lado }}</td>
                          <td><strong>{{ r.variedad }}</strong></td>
                          <td class="apex-meta-cell">{{ r.fecha_siembra }}</td>
                          <td>{{ r.dia_desb }}</td>
                          <td>{{ r.fecha_proy }}</td>
                          <td><app-status-badge [label]="r.dia_proy" status="optimal" /></td>
                        </tr>
                      } @empty {
                        <tr>
                          <td colspan="9" class="u-empty-cell">Sin labores de desbotone para los filtros actuales.</td>
                        </tr>
                      }
                    </tbody>
                  </table>
                } @else {
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Bloque</th><th>Nave</th><th>Cama</th><th>Lado</th><th>Variedad</th><th>Fecha Siembra</th><th>Erradicación</th><th class="num">Plantas</th><th>Estado</th></tr>
                    </thead>
                    <tbody>
                      @for (r of arrFiltrado(); track r.bloque + '|' + r.nave + '|' + r.cama + '|' + r.lado + '|' + r.variedad) {
                        <tr>
                          <td><strong>{{ r.bloque }}</strong></td>
                          <td class="apex-meta-cell">{{ r.nave }}</td>
                          <td>{{ r.cama }}</td>
                          <td class="apex-meta-cell">{{ r.lado }}</td>
                          <td><strong>{{ r.variedad }}</strong></td>
                          <td class="apex-meta-cell">{{ r.fecha_siembra }}</td>
                          <td>{{ r.fecha_errad }}</td>
                          <td class="num">{{ fmtInt(r.plantas) }}</td>
                          <td><app-status-badge [label]="r.libera_sem ? 'Libera Sem.' : 'En Cosecha'" [status]="r.libera_sem ? 'optimal' : 'warning'" /></td>
                        </tr>
                      } @empty {
                        <tr>
                          <td colspan="9" class="u-empty-cell">Sin labores de arranque para los filtros actuales.</td>
                        </tr>
                      }
                    </tbody>
                  </table>
                }
              </div>
            </div>
          </div>
        } @else {
          <div class="curvas-flex">
            <div class="grid-perdidas">
              <div class="apex-card full-card">
                <div class="cat-head" style="margin-bottom: 6px;">
                  <h3 class="card-title">Pareto y Causas de Pérdida ({{ fmtInt(d.perdidas?.total_perdidas) }} tallos)</h3>
                  <span class="apex-meta-cell" style="font-size: 11.5px;">{{ fmtDec1(d.perdidas?.pct_sobre_plantas) }}% sobre plantas</span>
                </div>
                @if ((d.perdidas?.causas || []).length) {
                  <div class="pareto-wrap">
                    <app-ibcs-chart-wrapper
                      title="Pareto de Causas de Pérdida"
                      subtitle="Tallos perdidos y % acumulado"
                      [options]="perdidasChart()"
                      [height]="200" />
                  </div>
                }
                <div class="apex-table-wrap scroll-body">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Causa</th><th class="num">Tallos</th><th style="min-width: 120px;">% Pérdida</th><th class="num">% Plantas</th></tr>
                    </thead>
                    <tbody>
                      @for (c of d.perdidas?.causas || []; track c.causa) {
                        <tr>
                          <td><strong>{{ c.causa }}</strong></td>
                          <td class="num">{{ fmtInt(c.tallos) }}</td>
                          <td>
                            <div class="aprov-bar-wrap">
                              <div class="aprov-track"><div class="aprov-fill warn" [style.width.%]="Math.min(100, c.pct_perdida)"></div></div>
                              <span>{{ fmtDec1(c.pct_perdida) }}%</span>
                            </div>
                          </td>
                          <td class="num apex-meta-cell">{{ fmtDec1(c.pct_plantas) }}%</td>
                        </tr>
                      }
                    </tbody>
                    <tfoot>
                      <tr class="tot-row">
                        <td><strong>Total Causas</strong></td>
                        <td class="num"><strong>{{ fmtInt(d.perdidas?.total_perdidas) }}</strong></td>
                        <td><strong>100,0%</strong></td>
                        <td class="num"><strong>{{ fmtDec1(d.perdidas?.pct_sobre_plantas) }}%</strong></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>

              <div class="apex-card full-card">
                <div class="cat-head" style="margin-bottom: 6px;">
                  <h3 class="card-title">Auditoría Reciente de Camas Piloto ({{ lotesFiltrados().length }})</h3>
                  <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / bloque..." [ngModel]="perdQuery()" (ngModelChange)="perdQuery.set($event)" />
                </div>
                <div class="apex-table-wrap scroll-body">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Fecha</th><th>Flor</th><th>Variedad</th><th>Bloque/Cama</th><th class="num">Plantas</th><th class="num">Tallos</th><th class="num">Pérd.</th><th class="num">Aprov.</th></tr>
                    </thead>
                    <tbody>
                      @for (l of lotesFiltrados(); track l.fecha_cosecha + '|' + l.bloque + '|' + l.cama + '|' + l.variedad + '|' + $index) {
                        <tr>
                          <td class="apex-meta-cell">{{ l.fecha_cosecha }}</td>
                          <td class="apex-meta-cell">{{ l.flor }}</td>
                          <td><strong>{{ l.variedad }}</strong></td>
                          <td class="apex-meta-cell">B{{ l.bloque }} · {{ l.cama }}</td>
                          <td class="num">{{ fmtInt(l.plantas) }}</td>
                          <td class="num">{{ fmtInt(l.tallos) }}</td>
                          <td class="num" [class.apex-zero]="!l.perdidas">{{ fmtInt(l.perdidas) }}</td>
                          <td class="num"><strong>{{ fmtDec1(l.aprov_pct) }}%</strong></td>
                        </tr>
                      } @empty {
                        <tr>
                          <td colspan="8" class="u-empty-cell">Sin lotes de auditoría piloto para los filtros actuales.</td>
                        </tr>
                      }
                    </tbody>
                    <tfoot>
                      <tr class="tot-row">
                        <td colspan="4"><strong>Total ({{ lotesFiltrados().length }} lotes)</strong></td>
                        <td class="num"><strong>{{ fmtInt(lotesTotales().plantas) }}</strong></td>
                        <td class="num"><strong>{{ fmtInt(lotesTotales().tallos) }}</strong></td>
                        <td class="num"><strong>{{ fmtInt(lotesTotales().perdidas) }}</strong></td>
                        <td class="num"><strong>{{ fmtDec1(lotesTotales().aprov) }}%</strong></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              </div>
            </div>
          </div>
        }
      } @else {
        <div class="apex-card loading-box">Cargando Curvas Fenológicas...</div>
      }
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .curvas-flex { display: flex; flex-direction: column; gap: clamp(6px, 0.9dvh, 12px); flex: 1 1 0%; min-height: 0; }
    .curvas-flex > .apex-grid-2 { flex: 1 1 0%; min-height: 0; align-items: stretch; }
    /* UX-AUDIT-01 (1): el gráfico fenológico ocupaba demasiada altura y dejaba las tablas
       "Resumen por Tipo de Flor" y "Parámetros S&OP" recortadas (solo 1 fila visible). Se reduce
       SOLO aquí (scope :host) para que se vean todas las filas; no afecta otras vistas. */
    :host ::ng-deep .fill-chart .chart-canvas { height: clamp(200px, 26vh, 300px) !important; min-height: 200px !important; }
    .auto-card { display: flex; flex-direction: column; min-height: 0; }
    .toolbar-card { padding: clamp(6px, 0.8dvh, 8px) 14px; flex-shrink: 0; }
    .gabela-lbl { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--apex-muted-fg); }
    .gabela-inp { width: 64px; height: 28px; padding: 0 6px; text-align: right; }
    .fld-inline {
      display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--apex-muted-fg);
    }
    .full-card {
      flex: 1 1 0%; min-height: 0; display: flex; flex-direction: column;
      @media (max-width: 960px) { height: auto; max-height: 70vh; }
    }
    .scroll-body {
      flex: 1; min-height: 0; overflow-y: auto;
      thead th { position: sticky; top: 0; background: var(--apex-card); z-index: 2; }
      tfoot tr.tot-row td { position: sticky; bottom: 0; background: var(--apex-muted); z-index: 2; border-top: 2px solid var(--apex-border); }
    }
    .compact-tbl { font-variant-numeric: tabular-nums lining-nums; }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; }
    .tools {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      .apex-toggle { margin-right: 6px; }
    }
    .toolbar-card .tools { gap: 14px; }
    .pareto-wrap {
      margin-bottom: 10px;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--border-subtle);
      flex-shrink: 0;
    }
    .click-row { cursor: pointer; }
    .num-inp { width: 64px; text-align: right; }
    .sel-row { background: color-mix(in srgb, var(--tp-series-secondary) 14%, transparent); }
    .aprov-bar-wrap { display: flex; align-items: center; gap: 8px; font-variant-numeric: tabular-nums lining-nums; }
    .aprov-track { flex: 1; height: 7px; border-radius: 999px; background: var(--apex-muted); overflow: hidden; }
    .aprov-fill { height: 100%; background: var(--ibcs-optimal); border-radius: 999px; }
    .aprov-fill.warn { background: var(--tp-state-warn); }
    .grid-perdidas {
      display: grid; grid-template-columns: 0.9fr 1.3fr; gap: 16px; min-width: 0; flex: 1; min-height: 0;
      @media (max-width: 1100px) { grid-template-columns: 1fr; }
    }
  `]
})
export class CurvasComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  readonly Math = Math;
  readonly data = signal<any>(null);
  readonly tab = signal<'analisis' | 'catalogo' | 'labores' | 'perdidas'>('analisis');
  readonly vistaAnalisis = signal<'flor' | 'variedad'>('flor');
  readonly laborTab = signal<'desbotone' | 'arranques'>('desbotone');
  readonly selected = signal<any>(null);
  readonly florFiltro = signal('');
  readonly colorFiltro = signal('');
  readonly soloEnPeriodo = signal(true);
  readonly query = signal('');
  readonly laborQuery = signal('');
  readonly perdQuery = signal('');
  readonly semDesde = signal('');
  readonly semHasta = signal('');
  readonly errorMsg = signal('');
  readonly catEditMode = signal(false);
  readonly savingCorte = signal(false);
  readonly saveMsg = signal('');
  readonly saveErr = signal(false);
  private readonly dirtyCorte = new Map<string, number>();

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtDec1 = fmtDec1;
  readonly fmtPct = fmtPct;

  readonly plantasArranque = computed(() =>
    (this.data()?.labores?.arranques || []).reduce((s: number, r: any) => s + Number(r.plantas || 0), 0)
  );

  readonly analisisKpis = computed(() => {
    const d = this.data();
    const k = d?.analisis?.kpis || { ciclos: 0, plantas: 0, tallos: 0, aprov_pct: 0, dia_inicio: 0, dia_pico: 0 };
    if (this.vistaAnalisis() === 'variedad') {
      const sel = this.selected();
      if (sel) {
        const rv = d?.analisis?.resumen_variedad?.[sel.nombre];
        if (rv) {
          return { ...rv, scope: sel.nombre, nota: 'Rendimiento en periodo seleccionado' };
        }
        return {
          ciclos: 0,
          plantas: 0,
          tallos: 0,
          aprov_pct: Number(sel.aprov_pp_pct || 0),
          dia_inicio: Number(sel.dia_inicio || 0),
          dia_pico: Number(sel.dia_pico || 0),
          scope: sel.nombre,
          nota: 'Sin cosecha en periodo · Curva calibrada',
        };
      }
    }
    const fa = this.florFiltro();
    if (fa) {
      const rf = (d?.analisis?.resumen_flor || []).find((r: any) => r.flor === fa);
      if (rf) {
        return { ...rf, scope: fa, nota: 'Filtro por tipo de flor' };
      }
    }
    return {
      ciclos: Number(k.ciclos || 0),
      plantas: Number(k.plantas || 0),
      tallos: Number(k.tallos || 0),
      aprov_pct: Number(k.aprov_pct || 0),
      dia_inicio: Number(k.dia_inicio || 0),
      dia_pico: Number(k.dia_pico || 0),
      scope: `${fmtSem(d?.analisis?.sem_desde)} → ${fmtSem(d?.analisis?.sem_hasta)}`,
      nota: 'Rendimiento agronómico ponderado',
    };
  });

  readonly lotesFiltrados = computed(() => {
    const rows = this.data()?.perdidas?.lotes || [];
    const fl = this.florFiltro();
    const q = this.perdQuery().trim().toLowerCase();
    return rows.filter((l: any) =>
      (!fl || l.flor === fl) &&
      (!q ||
        String(l.variedad || '').toLowerCase().includes(q) ||
        String(l.flor || '').toLowerCase().includes(q) ||
        String(l.bloque || '').toLowerCase().includes(q))
    );
  });

  readonly lotesTotales = computed(() => {
    let plantas = 0, tallos = 0, perdidas = 0;
    for (const l of this.lotesFiltrados()) {
      plantas += Number(l.plantas || 0);
      tallos += Number(l.tallos || 0);
      perdidas += Number(l.perdidas || 0);
    }
    return { plantas, tallos, perdidas, aprov: plantas > 0 ? (tallos / plantas) * 100 : 0 };
  });

  toggleFlorAnalisis(fl: string): void {
    this.setFlor(this.florFiltro() === fl ? '' : fl);
  }

  readonly variedadesPeriodo = computed<Set<string>>(() => {
    const rv = this.data()?.analisis?.resumen_variedad || {};
    return new Set(Object.keys(rv));
  });

  readonly coloresDisponibles = computed(() => {
    let rows = this.data()?.catalogo || [];
    const pSet = this.variedadesPeriodo();
    if (this.soloEnPeriodo() && pSet.size > 0) {
      rows = rows.filter((v: any) => pSet.has(String(v.nombre || '')));
    }
    const fl = this.florFiltro();
    const byFlor = fl ? rows.filter((v: any) => v.flor === fl) : rows;
    const seen = new Map<string, string>();
    for (const v of byFlor) {
      const norm = normalizeColorLabel(v.color);
      if (norm && !seen.has(norm.toLowerCase())) seen.set(norm.toLowerCase(), norm);
    }
    return Array.from(seen.values()).sort();
  });

  readonly catalogoFiltrado = computed(() => {
    let rows = this.data()?.catalogo || [];
    const pSet = this.variedadesPeriodo();
    if (this.soloEnPeriodo() && pSet.size > 0) {
      rows = rows.filter((v: any) => pSet.has(String(v.nombre || '')));
    }
    const fl = this.florFiltro();
    const c = this.colorFiltro();
    const cNorm = c ? normalizeColorLabel(c).toLowerCase() : '';
    const q = this.query().trim().toLowerCase();
    return rows.filter((v: any) =>
      (!fl || v.flor === fl) &&
      (!cNorm || normalizeColorLabel(v.color).toLowerCase() === cNorm) &&
      (!q || String(v.nombre || '').toLowerCase().includes(q) || String(v.color || '').toLowerCase().includes(q))
    );
  });

  readonly promedios = computed(() => {
    const rows = this.catalogoFiltrado();
    const n = rows.length || 1;
    let inicio = 0, pico = 0, desb = 0, corte = 0, ciclo = 0, aprov = 0;
    for (const v of rows) {
      inicio += Number(v.dia_inicio || 0);
      pico += Number(v.dia_pico || 0);
      desb += Number(v.dias_desb || 0);
      corte += Number(v.corte_luz || 0);
      ciclo += Number(v.dias_ciclo || 0);
      aprov += Number(v.aprov_pp_pct || 0);
    }
    return { inicio: inicio / n, pico: pico / n, desb: desb / n, corte: corte / n, ciclo: ciclo / n, aprov: aprov / n };
  });

  readonly desbFiltrado = computed(() => {
    const rows = this.data()?.labores?.desbotone || [];
    const fl = this.florFiltro();
    const q = this.laborQuery().trim().toLowerCase();
    return rows.filter((r: any) =>
      (!fl || !r.flor || r.flor === fl) &&
      (!q || String(r.variedad || '').toLowerCase().includes(q) || String(r.bloque || '').toLowerCase().includes(q))
    );
  });

  readonly arrFiltrado = computed(() => {
    const rows = this.data()?.labores?.arranques || [];
    const fl = this.florFiltro();
    const q = this.laborQuery().trim().toLowerCase();
    return rows.filter((r: any) =>
      (!fl || !r.flor || r.flor === fl) &&
      (!q || String(r.variedad || '').toLowerCase().includes(q) || String(r.bloque || '').toLowerCase().includes(q))
    );
  });

  readonly analisisChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    const { axisClr, gridClr, negative } = chartTheme(dark);

    if (this.vistaAnalisis() === 'variedad') {
      const sel = this.selected();
      if (!sel?.curva) return {};
      const rv = d?.analisis?.resumen_variedad?.[sel.nombre];
      const curvaData: number[] = rv?.curva?.length ? rv.curva : sel.curva;
      const d0 = Number(rv?.dia_inicio || sel.dia_inicio || 0);
      return {
        tooltip: crispTooltip(dark, 'axis'),
        grid: { left: 48, right: 16, top: 24, bottom: 24 },
        xAxis: { type: 'category', data: Array.from({ length: curvaData.length }, (_, i) => `Día ${d0 + i}`), axisLabel: { color: axisClr } },
        yAxis: { type: 'value', axisLabel: { color: axisClr, formatter: '{value}%' }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
        series: [{ name: sel.nombre, type: 'line', smooth: 0.25, symbolSize: 6, itemStyle: { color: negative }, lineStyle: { width: 2.5 }, label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => Number(p.value || 0) > 0 ? `${p.value}%` : '' }, data: curvaData }],
      };
    }

    const dias: number[] = d?.analisis?.dias_eje || [];
    const cf: Record<string, number[]> = d?.analisis?.curvas_flor || {};
    if (!dias.length) return {};
    // UX-AUDIT-01 (4): color por flor desde el mapa compartido (Daisy verde, Novelty naranja).
    return {
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 48, right: 16, top: 28, bottom: 46 },
      xAxis: { type: 'category', data: dias.map(dv => `${dv}`), name: 'Días de Vida (desde siembra)', nameLocation: 'middle', nameGap: 30, nameTextStyle: { color: axisClr, fontSize: 10.5 }, axisLabel: { color: axisClr } },
      yAxis: { type: 'value', axisLabel: { color: axisClr, formatter: '{value}%' }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: Object.keys(cf)
        .filter(fl => !this.florFiltro() || fl === this.florFiltro())
        .map(fl => ({
          name: fl,
          type: 'line',
          smooth: false,
          connectNulls: false,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { width: 2, color: colorPorFlor(fl, dark) },
          itemStyle: { color: colorPorFlor(fl, dark) },
          data: cf[fl],
        })),
    };
  });

  readonly perdidasChart = computed<EChartsOption>(() => {
    const causas: any[] = this.data()?.perdidas?.causas || [];
    const dark = this.api.darkMode();
    this.api.palette();
    if (!causas.length) return {};
    const { axisClr, gridClr, warn, negative, yAxisFormatCompact } = chartTheme(dark);
    const acumData = causas.map((c) => Number(c.acum_pct || 0));
    const maxLost = Math.max(...causas.map((c) => Number(c.tallos || 0)), 1);
    const yMaxLost = Math.ceil((maxLost * 1.2) / 2000) * 2000;
    return {
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, textStyle: { color: axisClr, fontSize: 10.5 } },
      grid: { left: 48, right: 42, top: 30, bottom: 44 },
      xAxis: {
        type: 'category',
        data: causas.map((c) => String(c.causa || '')),
        axisLabel: { color: axisClr, fontSize: 10, rotate: causas.length > 5 ? 20 : 0 },
      },
      yAxis: [
        {
          type: 'value',
          min: 0,
          max: yMaxLost,
          axisLabel: { color: axisClr, fontSize: 10, formatter: yAxisFormatCompact },
          splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
        },
        {
          type: 'value',
          min: 0,
          max: 100,
          axisLabel: { color: axisClr, fontSize: 10, formatter: '{value}%' },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: 'Tallos perdidos',
          type: 'bar',
          barMaxWidth: 28,
          itemStyle: { color: warn, borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => `${Number(p.value || 0) >= 1000 ? (Number(p.value) / 1000).toFixed(1) + 'k' : p.value}` },
          data: causas.map((c) => Number(c.tallos || 0)),
        },
        {
          name: '% Acumulado',
          type: 'line',
          yAxisIndex: 1,
          smooth: 0.2,
          symbol: 'circle',
          symbolSize: 5,
          itemStyle: { color: negative },
          lineStyle: { width: 2, color: negative },
          data: acumData,
        },
      ],
    };
  });

  private readonly load$ = new Subject<{ desde: string; hasta: string }>();

  constructor() {
    this.load$
      .pipe(
        switchMap(({ desde, hasta }) =>
          this.api.getCurvas(undefined, undefined, desde || undefined, hasta || undefined).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Curvas Fenológicas. Verifica que el backend FastAPI esté activo.');
              return of(null);
            }),
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        if (!this.semDesde() && res?.analisis?.sem_desde) this.semDesde.set(res.analisis.sem_desde);
        if (!this.semHasta() && res?.analisis?.sem_hasta) this.semHasta.set(res.analisis.sem_hasta);
        if (res.catalogo?.length && (!this.selected() || !res.catalogo.some((v: any) => v.id === this.selected()?.id))) {
          this.selected.set(res.catalogo[0]);
        }
      });
  }

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    this.errorMsg.set('');
    this.load$.next({ desde: this.semDesde(), hasta: this.semHasta() });
  }

  verUltimoMes(): void {
    this.semDesde.set('');
    this.semHasta.set('');
    this.cargar();
  }

  verTodoHistorico(): void {
    const sems: string[] = this.data()?.analisis?.semanas_disponibles || [];
    if (!sems.length) return;
    this.semDesde.set(sems[0]);
    this.semHasta.set(sems[sems.length - 1]);
    this.cargar();
  }

  seleccionarPorNombre(nombre: string): void {
    const found = (this.data()?.catalogo || []).find((v: any) => v.nombre === nombre);
    if (found) this.selected.set(found);
  }

  setFlor(f: string): void {
    this.florFiltro.set(f);
    this.colorFiltro.set('');
  }

  onSearch(ev: Event): void {
    this.query.set((ev.target as HTMLInputElement).value);
  }

  markDirty(nombre: string, val: any): void {
    this.dirtyCorte.set(nombre, Number(val) || 0);
  }

  guardarCorteLuz(): void {
    const cambios = Array.from(this.dirtyCorte.entries()).map(([nombre, corte_luz]) => ({ nombre, corte_luz }));
    if (!cambios.length) {
      this.catEditMode.set(false);
      return;
    }
    this.saveErr.set(false);
    this.savingCorte.set(true);
    this.api.guardarCorteLuzCurvas(cambios).subscribe({
      next: res => {
        this.savingCorte.set(false);
        this.dirtyCorte.clear();
        this.catEditMode.set(false);
        this.saveErr.set(false);
        const msgOk = `Corte luz actualizado (${res?.actualizados || cambios.length})`;
        this.saveMsg.set(msgOk);
        this.toast.success(msgOk);
        setTimeout(() => this.saveMsg.set(''), 3000);
        this.cargar();
      },
      error: () => {
        this.savingCorte.set(false);
        this.saveErr.set(true);
        this.saveMsg.set('Error al guardar');
        this.toast.error('Error al guardar corte luz');
        setTimeout(() => this.saveMsg.set(''), 4000);
      },
    });
  }

  readonly copiadoPlanMsg = signal('');

  readonly planSinoRows = computed<any[]>(() => this.data()?.analisis?.sop_planeacion_52w?.resumen_flor || []);

  readonly planSinoEsCrisantemo = computed(() => {
    const rows = this.planSinoRows();
    if (rows.length === 0) return this.api.sedeId() === 'CH';
    return rows.every((r: any) => ['cushion', 'daisy', 'novelty'].includes(String(r.flor || '').toLowerCase()));
  });

  readonly planSinoDatos = computed(() => {
    const rows: any[] = this.data()?.analisis?.sop_planeacion_52w?.resumen_flor || [];
    const pick = (name: string) => {
      const r = rows.find((x: any) => String(x.flor || '').toLowerCase() === name);
      if (!r) return null;
      return {
        ciclo_exacto_sem: Number(r.ciclo_exacto_sem || 0),
        ciclo_trabajado_sem: Number(r.ciclo_trabajado_sem || 0),
        prod_real_tm2: Number(r.prod_real_tm2 || 0),
      };
    };
    return { cu: pick('cushion'), da: pick('daisy'), nv: pick('novelty') };
  });

  copiarPlanParaExcel(): void {
    const rows: any[] = this.data()?.analisis?.sop_planeacion_52w?.resumen_flor || [];
    const ps = this.planSinoDatos();
    const fmt = (n: number | undefined) => (n !== undefined ? n.toFixed(1) : '');
    const esCrisantemo = rows.length === 0 || rows.every((r: any) => ['cushion', 'daisy', 'novelty'].includes(String(r.flor || '').toLowerCase()));
    let tsv: string;
    if (esCrisantemo) {
      tsv = [
        ['', 'CU', 'DA', 'NV'].join('\t'),
        ['CICLO EXACTO', fmt(ps.cu?.ciclo_exacto_sem), fmt(ps.da?.ciclo_exacto_sem), fmt(ps.nv?.ciclo_exacto_sem)].join('\t'),
        ['CICLO TRABAJADO', fmt(ps.cu?.ciclo_trabajado_sem), fmt(ps.da?.ciclo_trabajado_sem), fmt(ps.nv?.ciclo_trabajado_sem)].join('\t'),
        ['PRODUCTIVIDAD (m²-Invernadero/ciclo)', fmt(ps.cu?.prod_real_tm2), fmt(ps.da?.prod_real_tm2), fmt(ps.nv?.prod_real_tm2)].join('\t'),
      ].join('\n');
    } else {
      tsv = [
        ['', ...rows.map((r: any) => String(r.flor || '').toUpperCase())].join('\t'),
        ['CICLO EXACTO', ...rows.map((r: any) => fmt(Number(r.ciclo_exacto_sem || 0)))].join('\t'),
        ['CICLO TRABAJADO', ...rows.map((r: any) => fmt(Number(r.ciclo_trabajado_sem || 0)))].join('\t'),
        ['PRODUCTIVIDAD (m²-Invernadero/ciclo)', ...rows.map((r: any) => fmt(Number(r.prod_real_tm2 || 0)))].join('\t'),
      ].join('\n');
    }
    copyTextToClipboard(tsv).then((ok) => {
      this.copiadoPlanMsg.set(ok ? 'Copiado' : 'No disponible');
      setTimeout(() => this.copiadoPlanMsg.set(''), 2500);
    });
  }

  exportCatalogoCsv(): void {
    const rows = this.catalogoFiltrado();
    if (!rows.length) return;
    const headers = ['Nombre', 'Flor', 'Color', 'Ciclos', 'Dia_Inicio', 'Dia_Pico', 'Dias_Desb', 'Corte_Luz', 'Dias_Ciclo', 'Aprov_Pct'];
    const body = rows.map((v: any) => [
      v.nombre, v.flor, v.color, v.ciclos_analizados, v.dia_inicio,
      v.dia_pico, v.dias_desb, v.corte_luz, v.dias_ciclo, v.aprov_pp_pct,
    ]);
    this.api.exportarExcelTabla('Variedades_Analizadas_Calibracion.xlsx', 'Variedades', headers, body).subscribe({
      next: (blob) => downloadBlob(blob, 'Variedades_Analizadas_Calibracion.xlsx'),
      error: () => this.toast.error('No se pudo exportar variedades a Excel.'),
    });
  }

  exportLaboresCsv(): void {
    const rows = this.laborTab() === 'desbotone' ? this.desbFiltrado() : this.arrFiltrado();
    if (!rows.length) return;
    const cols = Object.keys(rows[0]);
    const body = rows.map((r: any) => cols.map(c => r[c] ?? ''));
    const fname = `Labores_${this.laborTab()}.xlsx`;
    this.api.exportarExcelTabla(fname, 'Labores', cols, body).subscribe({
      next: (blob) => downloadBlob(blob, fname),
      error: () => this.toast.error('No se pudo exportar labores a Excel.'),
    });
  }
}

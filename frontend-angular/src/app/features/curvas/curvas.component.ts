import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap, tap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { crispTooltip, fmtDec1, fmtInt, fmtPct, fmtSem } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';

@Component({
  selector: 'app-curvas',
  standalone: true,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent],
  template: `

    @if (errorMsg()) {
      <div class="apex-card loading-box">
        <p style="margin: 0 0 12px;">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn primary" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      @if (data(); as d) {
        <div class="apex-kpi-grid">
          @if (tab() === 'analisis') {
            <app-kpi-card label="Ciclos Totales" [value]="fmtInt(analisisKpis().ciclos) + ' lotes'" [delta]="analisisKpis().scope" subtitle="Lotes cosechados evaluados" icon="▦" accent="#64748b" status="optimal" />
            <app-kpi-card label="Plantas Sembradas" [value]="fmtInt(analisisKpis().plantas)" [delta]="analisisKpis().scope" subtitle="Total plantas en suelo" icon="✿" accent="#3b82f6" status="optimal" />
            <app-kpi-card label="Tallos Cosechados" [value]="fmtInt(analisisKpis().tallos)" [delta]="analisisKpis().scope" subtitle="Producción comercial efectiva" icon="◈" accent="#10b981" status="optimal" />
            <app-kpi-card label="Aprovechamiento &amp; Ciclo" [value]="fmtDec1(analisisKpis().aprov_pct) + '%'" [delta]="'Inicio ' + analisisKpis().dia_inicio + 'd · Pico ' + analisisKpis().dia_pico + 'd'" [subtitle]="analisisKpis().nota" icon="⇄" accent="#10b981" status="optimal" />
          } @else if (tab() === 'labores') {
            <app-kpi-card label="Semana Operativa" [value]="d.labores?.semana || '-'" delta="Campo Activo" subtitle="Programación semanal de labores" icon="▦" accent="#3b82f6" status="optimal" />
            <app-kpi-card label="Camas Desbotone" [value]="fmtInt(d.labores?.desbotone?.length || 0)" delta="Programadas" subtitle="Sábana de desbotone semanal" icon="✿" accent="#10b981" status="optimal" />
            <app-kpi-card label="Camas Arranque" [value]="fmtInt(d.labores?.arranques?.length || 0)" delta="Erradicación" subtitle="Camas en cierre de ciclo" icon="⇄" accent="#f59e0b" status="warning" />
            <app-kpi-card label="Plantas en Arranque" [value]="fmtInt(plantasArranque())" delta="Población" subtitle="Plantas a erradicar esta semana" icon="◈" accent="#10b981" status="optimal" />
          } @else if (tab() === 'perdidas') {
            <app-kpi-card label="Pérdidas Totales" [value]="fmtInt(d.perdidas?.total_perdidas) + ' tll'" [delta]="fmtDec1(d.perdidas?.pct_sobre_plantas) + '% sobre plantas'" subtitle="Descartes registrados en piloto" icon="◈" accent="#ef4444" status="warning" />
            <app-kpi-card label="Causa Principal" [value]="d.perdidas?.causas?.[0]?.causa || '-'" [delta]="fmtInt(d.perdidas?.causas?.[0]?.tallos || 0) + ' tll'" [subtitle]="fmtDec1(d.perdidas?.causas?.[0]?.pct_perdida || 0) + '% de las pérdidas'" icon="✿" accent="#f59e0b" status="warning" />
            <app-kpi-card label="Lotes Auditados" [value]="fmtInt(d.analisis?.kpis?.ciclos)" delta="Camas Piloto" subtitle="Registros con trazabilidad" icon="▦" accent="#3b82f6" status="optimal" />
            <app-kpi-card label="Aprovechamiento Neto" [value]="fmtDec1(d.analisis?.kpis?.aprov_pct) + '%'" delta="Tallos / Planta" subtitle="Rendimiento comercial neto" icon="⇄" accent="#10b981" status="optimal" />
          } @else {
            <app-kpi-card label="Variedades Filtradas" [value]="fmtInt(catalogoFiltrado().length)" [delta]="'de ' + fmtInt(d.total_variedades) + ' analizadas'" [subtitle]="'Catálogo maestro: ' + fmtInt(d.total_catalogo || 510)" icon="✿" accent="#10b981" status="optimal" />
            <app-kpi-card label="Ciclo Promedio" [value]="fmtDec1(promedios().ciclo) + ' d'" delta="Días de vida" [subtitle]="'Corte luz prom: ' + fmtDec1(promedios().corte) + ' d'" icon="▦" accent="#3b82f6" status="optimal" />
            <app-kpi-card label="Inicio / Pico Prom." [value]="fmtDec1(promedios().inicio) + 'd / ' + fmtDec1(promedios().pico) + 'd'" delta="Ventana floral" [subtitle]="'Desbotone prom: ' + fmtDec1(promedios().desb) + ' d'" icon="◈" accent="#a855f7" status="optimal" />
            <app-kpi-card label="Aprovechamiento Prom." [value]="fmtDec1(promedios().aprov) + '%'" delta="Calibrado SQLite" subtitle="Promedio del subconjunto activo" icon="⇄" accent="#10b981" status="optimal" />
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

            <div class="apex-card auto-card">
              <div class="cat-head" style="margin-bottom: 6px;">
                <h3 class="card-title">Resumen Consolidado por Tipo de Flor ({{ fmtSem(d.analisis?.sem_desde) }} → {{ fmtSem(d.analisis?.sem_hasta) }})</h3>
              </div>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr>
                      <th>Flor</th><th class="num">Ciclos Evaluados</th><th class="num">Total Plantas</th>
                      <th class="num">Total Tallos</th><th style="min-width: 170px;">Aprovechamiento</th>
                      <th class="num">Día Inicio (Prom.)</th><th class="num">Día Pico (Prom.)</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (r of d.analisis?.resumen_flor || []; track r.flor) {
                      <tr class="click-row" [class.sel-row]="florFiltro() === r.flor" (click)="toggleFlorAnalisis(r.flor)">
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
                      <td><strong>TOTAL / PROMEDIO</strong></td>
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
                    [value]="query()"
                    (input)="onSearch($event)" />
                  <select class="apex-select" [ngModel]="colorFiltro()" (ngModelChange)="colorFiltro.set($event)">
                    <option value="">Todos los colores</option>
                    @for (c of coloresDisponibles(); track c) { <option [value]="c">{{ c }}</option> }
                  </select>
                  @if (saveMsg()) { <app-status-badge [label]="saveMsg()" status="optimal" [dot]="true" /> }
                  <label class="apex-toggle" title="Habilitar / bloquear edición de corte luz">
                    <input type="checkbox" [checked]="catEditMode()" (change)="catEditMode.set($any($event.target).checked)" />
                    <span class="apex-toggle-track"></span>
                    <span class="apex-toggle-lbl">Edición</span>
                  </label>
                  @if (catEditMode()) {
                    <button type="button" class="apex-btn primary" [disabled]="savingCorte()" (click)="guardarCorteLuz()">
                      {{ savingCorte() ? 'Guardando...' : 'Guardar Corte Luz' }}
                    </button>
                  }
                  <button type="button" class="apex-btn" (click)="exportCatalogoCsv()">Exportar CSV</button>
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
                        <td colspan="10" style="text-align: center; padding: 28px; color: var(--apex-muted-fg);">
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
                  <button type="button" class="apex-btn" (click)="exportLaboresCsv()">Exportar CSV</button>
                </div>
              </div>

              <div class="apex-table-wrap scroll-body">
                @if (laborTab() === 'desbotone') {
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Bloque</th><th>Nave</th><th>Cama</th><th>Lado</th><th>Variedad</th><th>Fecha Siembra</th><th>Día Desb.</th><th>Fecha Proy.</th><th>Día</th></tr>
                    </thead>
                    <tbody>
                      @for (r of desbFiltrado(); track $index) {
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
                      }
                    </tbody>
                  </table>
                } @else {
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Bloque</th><th>Nave</th><th>Cama</th><th>Lado</th><th>Variedad</th><th>Fecha Siembra</th><th>Erradicación</th><th class="num">Plantas</th><th>Estado</th></tr>
                    </thead>
                    <tbody>
                      @for (r of arrFiltrado(); track $index) {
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
                  <div style="margin-bottom: 8px; flex-shrink: 0;">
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
                      @for (l of lotesFiltrados(); track $index) {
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
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; height: 100%; overflow: hidden; }
    .head-actions { display: flex; align-items: center; gap: 10px; }
    .subtabs-wrap {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      border-bottom: 1px solid var(--apex-border); margin-bottom: 10px; flex-wrap: wrap;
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
    .curvas-flex { display: flex; flex-direction: column; gap: clamp(6px, 0.9dvh, 12px); flex: 1; min-height: 0; overflow: hidden; }
    .toolbar-card { padding: clamp(6px, 0.8dvh, 8px) 14px; flex-shrink: 0; }
    .fld-inline {
      display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--apex-muted-fg);
    }
    .full-card {
      padding: clamp(8px, 1dvh, 10px) 14px; display: flex; flex-direction: column;
      flex: 1; min-height: 0; overflow: hidden;
      @media (max-width: 960px) { height: auto; max-height: 70vh; }
    }
    .auto-card { padding: 10px 14px; overflow: hidden; }
    .scroll-body {
      flex: 1; min-height: 0; overflow-y: auto;
      thead th { position: sticky; top: 0; background: var(--apex-card); z-index: 2; }
      tfoot tr.tot-row td { position: sticky; bottom: 0; background: var(--apex-muted); z-index: 2; border-top: 2px solid var(--apex-border); }
    }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 8px; }
    .tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .apex-select {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 6px; padding: 5px 8px; font-size: 12px;
    }
    .click-row { cursor: pointer; }
    .num-inp { width: 64px; text-align: right; }
    .sel-row { background: rgba(59, 130, 246, 0.14); }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .aprov-bar-wrap { display: flex; align-items: center; gap: 8px; }
    .aprov-track { flex: 1; height: 7px; border-radius: 999px; background: var(--apex-muted); overflow: hidden; }
    .aprov-fill { height: 100%; background: var(--ibcs-optimal); border-radius: 999px; }
    .aprov-fill.warn { background: #f59e0b; }
    .grid-perdidas {
      display: grid; grid-template-columns: 0.9fr 1.3fr; gap: 12px; min-width: 0;
      @media (max-width: 1100px) { grid-template-columns: 1fr; }
    }
  `]
})
export class CurvasComponent implements OnInit {
  private readonly api = inject(SopApiService);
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
  readonly florAnalisis = signal('');
  readonly semDesde = signal('');
  readonly semHasta = signal('');
  readonly errorMsg = signal('');
  readonly catEditMode = signal(false);
  readonly savingCorte = signal(false);
  readonly saveMsg = signal('');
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
    return Array.from(new Set(byFlor.map((v: any) => v.color).filter(Boolean))).sort() as string[];
  });

  readonly catalogoFiltrado = computed(() => {
    let rows = this.data()?.catalogo || [];
    const pSet = this.variedadesPeriodo();
    if (this.soloEnPeriodo() && pSet.size > 0) {
      rows = rows.filter((v: any) => pSet.has(String(v.nombre || '')));
    }
    const fl = this.florFiltro();
    const c = this.colorFiltro();
    const q = this.query().trim().toLowerCase();
    return rows.filter((v: any) =>
      (!fl || v.flor === fl) &&
      (!c || v.color === c) &&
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
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';

    if (this.vistaAnalisis() === 'variedad') {
      const sel = this.selected();
      if (!sel?.curva) return {};
      const rv = d?.analisis?.resumen_variedad?.[sel.nombre];
      const curvaData: number[] = rv?.curva?.length ? rv.curva : sel.curva;
      const d0 = Number(rv?.dia_inicio || sel.dia_inicio || 73);
      return {
        tooltip: crispTooltip(this.api.darkMode(), 'axis'),
        grid: { left: 48, right: 16, top: 24, bottom: 24 },
        xAxis: { type: 'category', data: Array.from({ length: curvaData.length }, (_, i) => `Día ${d0 + i}`), axisLabel: { color: axisClr } },
        yAxis: { type: 'value', axisLabel: { color: axisClr, formatter: '{value}%' }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
        series: [{ name: sel.nombre, type: 'line', smooth: 0.25, symbolSize: 6, itemStyle: { color: '#ea580c' }, lineStyle: { width: 2.5 }, label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => Number(p.value || 0) > 0 ? `${p.value}%` : '' }, data: curvaData }],
      };
    }

    const dias: number[] = d?.analisis?.dias_eje || [];
    const cf: Record<string, number[]> = d?.analisis?.curvas_flor || {};
    if (!dias.length) return {};
    const palette: Record<string, string> = { Cushion: dark ? '#3b82f6' : '#1e3a8a', Daisy: '#d97706', Novelty: '#10b981' };
    return {
      tooltip: crispTooltip(this.api.darkMode(), 'axis'),
      legend: { top: 0, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 48, right: 16, top: 28, bottom: 34 },
      xAxis: { type: 'category', data: dias.map(dv => `${dv}`), name: 'Días de Vida (desde siembra)', nameLocation: 'middle', nameGap: 20, nameTextStyle: { color: axisClr, fontSize: 10.5 }, axisLabel: { color: axisClr } },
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
          lineStyle: { width: 2, color: palette[fl] || '#8b5cf6' },
          itemStyle: { color: palette[fl] || '#8b5cf6' },
          data: cf[fl],
        })),
    };
  });

  readonly perdidasChart = computed<EChartsOption>(() => {
    const causas: any[] = this.data()?.perdidas?.causas || [];
    const dark = this.api.darkMode();
    if (!causas.length) return {};
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    let acum = 0;
    const acumData = causas.map((c) => {
      acum = Math.min(100, acum + Number(c.pct_perdida || 0));
      return Number(acum.toFixed(1));
    });
    return {
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, textStyle: { color: axisClr, fontSize: 10.5 } },
      grid: { left: 48, right: 42, top: 26, bottom: 44 },
      xAxis: {
        type: 'category',
        data: causas.map((c) => String(c.causa || '')),
        axisLabel: { color: axisClr, fontSize: 10, rotate: causas.length > 5 ? 20 : 0 },
      },
      yAxis: [
        {
          type: 'value',
          axisLabel: { color: axisClr, fontSize: 10, formatter: (v: number) => v >= 1000 ? `${Math.round(v / 1000)}k` : `${v}` },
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
          itemStyle: { color: '#d97706', borderRadius: [4, 4, 0, 0] },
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
          itemStyle: { color: '#ea580c' },
          lineStyle: { width: 2, color: '#ea580c' },
          data: acumData,
        },
      ],
    };
  });

  private readonly load$ = new Subject<{ desde: string; hasta: string }>();
  private readonly cache = new Map<string, any>();

  constructor() {
    this.load$
      .pipe(
        switchMap(({ desde, hasta }) => {
          const key = `${desde}|${hasta}`;
          const cached = this.cache.get(key);
          if (cached) return of(cached);
          return this.api.getCurvas(undefined, undefined, desde || undefined, hasta || undefined).pipe(
            tap((res) => {
              this.cache.set(key, res);
              if (!desde && !hasta && res?.analisis?.sem_desde && res?.analisis?.sem_hasta) {
                this.cache.set(`${res.analisis.sem_desde}|${res.analisis.sem_hasta}`, res);
              }
            }),
            catchError(() => {
              this.errorMsg.set('No se pudo cargar el módulo de curvas. Verifica que el backend FastAPI esté activo.');
              return of(null);
            }),
          );
        }),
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
    this.savingCorte.set(true);
    this.api.guardarCorteLuzCurvas(cambios).subscribe({
      next: res => {
        this.savingCorte.set(false);
        this.dirtyCorte.clear();
        this.catEditMode.set(false);
        this.saveMsg.set(`Corte luz actualizado (${res?.actualizados || cambios.length})`);
        setTimeout(() => this.saveMsg.set(''), 3000);
        this.cache.clear();
        this.cargar();
      },
      error: () => {
        this.savingCorte.set(false);
        this.saveMsg.set('Error al guardar');
      },
    });
  }

  exportCatalogoCsv(): void {
    const rows = this.catalogoFiltrado();
    if (!rows.length) return;
    const hdr = 'Nombre,Flor,Color,Ciclos,Dia_Inicio,Dia_Pico,Dias_Desb,Corte_Luz,Dias_Ciclo,Aprov_Pct\n';
    const body = rows.map((v: any) => `${v.nombre},${v.flor},${v.color},${v.ciclos_analizados},${v.dia_inicio},${v.dia_pico},${v.dias_desb},${v.corte_luz},${v.dias_ciclo},${v.aprov_pp_pct}`).join('\n');
    this.downloadCsv(hdr + body, 'variedades_analizadas_calibracion.csv');
  }

  exportLaboresCsv(): void {
    const rows = this.laborTab() === 'desbotone' ? this.desbFiltrado() : this.arrFiltrado();
    if (!rows.length) return;
    const cols = Object.keys(rows[0]);
    const csv = [cols.join(','), ...rows.map((r: any) => cols.map(c => `"${String(r[c] ?? '')}"`).join(','))].join('\n');
    this.downloadCsv(csv, `labores_${this.laborTab()}.csv`);
  }

  private downloadCsv(content: string, filename: string): void {
    const blob = new Blob(['\ufeff' + content], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }
}

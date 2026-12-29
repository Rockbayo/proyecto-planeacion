import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { NgxEchartsDirective } from 'ngx-echarts';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { chartTheme, crispTooltip, downloadBlob, fmtInt, fmtPct, fmtSem, fmtSignedInt, goalLineStyleForKind, isNum } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { ExcelUploadBtnComponent } from '../../shared/excel-upload-btn/excel-upload-btn.component';
import { ToastService } from '../../shared/toast/toast.service';
import { ClickOutsideDirective } from '../../shared/directives/click-outside.directive';
import { MoreMenuComponent } from '../../shared/more-menu/more-menu.component';

@Component({
  selector: 'app-actas',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, NgxEchartsDirective, KpiCardComponent, StatusBadgeComponent, ExcelUploadBtnComponent, ClickOutsideDirective, MoreMenuComponent],
  template: `
    @if (data(); as d) {
      @if (tab() === 'plan') {
        @if (kpisPlanActivos(); as kp) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Semanas en Plan" [value]="fmtInt(kp.num_semanas)" [delta]="grafHorizonte() === 'actual' ? 'Desde ' + fmtSem(d.sem_actual_num) + '+' : 'Histórico'" [subtitle]="fmtSem(kp.semana_min) + ' a ' + fmtSem(kp.semana_max)" icon="calendar" accent="var(--tp-series-cap)" status="optimal" />
            <app-kpi-card label="Plan de Producción (Pedidos)" [value]="fmtInt(kp.total_pedidos)" [subtitle]="'Prom/sem: ' + fmtInt(kp.num_semanas > 0 ? kp.total_pedidos / kp.num_semanas : 0) + ' tallos'" icon="target" accent="var(--tp-series-secondary)" status="optimal" />
            <app-kpi-card label="Capacidad Aprobada" [value]="fmtInt(kp.total_capacidad)" [subtitle]="'San Valentín: ' + fmtInt(kp.sv_capacidad) + ' tallos'" icon="shield" accent="var(--tp-brand-primary)" status="optimal" />
            <app-kpi-card label="Variación vs Pedido" [value]="fmtSignedInt(kp.variacion)" [delta]="fmtPct(kp.cumplimiento_pct) + ' alineación'" icon="balance" [accent]="kp.variacion >= 0 ? 'var(--tp-brand-primary)' : 'var(--tp-state-danger)'" [status]="kp.variacion >= 0 ? 'optimal' : 'critical'" />
          </div>
        }
      } @else {
        <div class="apex-kpi-grid">
          <app-kpi-card label="Temporada Activa" [value]="tempSel()" [delta]="fmtInt(d.mva.kpis.temporadas_count) + ' temporadas'" icon="calendar" accent="var(--tp-series-cap)" status="optimal" />
          <app-kpi-card label="Variedades en Temporada" [value]="fmtInt(mvaTempRows().length)" [delta]="mvaResumenFlores().length + ' flores'" icon="layers" accent="var(--tp-brand-primary)" status="optimal" />
          <app-kpi-card label="Integridad de Mezclas" [value]="mvaDesbalancesCount() === 0 ? '100% Equilibrado' : fmtInt(mvaDesbalancesCount()) + ' desbalances'" [delta]="mvaDesbalancesCount() === 0 ? 'OK' : 'Revisar'" icon="check" [accent]="mvaDesbalancesCount() === 0 ? 'var(--tp-brand-primary)' : 'var(--tp-state-warn)'" [status]="mvaDesbalancesCount() === 0 ? 'optimal' : 'warning'" />
          <app-kpi-card label="Grupos Flor · Color" [value]="fmtInt(mvaResumenColores().length)" [subtitle]="mvaResumenFlores().length + ' flores'" icon="sprout" accent="var(--tp-series-secondary)" status="optimal" />
        </div>
      }

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'plan'" (click)="tab.set('plan')">Plan Maestro y Contrapropuesta</button>
          <button type="button" [class.active]="tab() === 'mva'" (click)="tab.set('mva')">Distribución MVA</button>
        </div>
        @if (tab() === 'plan') {
          <div class="tab-tools">
            @if (contraData()) {
              <button type="button" class="apex-btn primary" (click)="contraModal.set(true)">
                Ver Contrapropuesta (En Revisión)
              </button>
              <button type="button" class="apex-btn" [disabled]="busy()" (click)="descartarContrapropuesta()">
                Descartar Borrador
              </button>
            }
            <app-excel-upload-btn
              label="↑ Cargar Plan Semanal"
              busyLabel="Procesando..."
              tooltip="Cargar Nuevo Plan Semanal (.xlsx / .xls)"
              confirmTitle="Confirmar carga de Plan Semanal"
              confirmSuffix="¿Generar contrapropuesta?"
              confirmText="Procesar plan"
              [busy]="busy()"
              (fileConfirmed)="onUploadPlan($event)" />
            <app-excel-upload-btn
              label="↑ Cargar Plan Aprobado Final"
              busyLabel="Cargando..."
              tooltip="Cargar Plan Aprobado Final devuelto por Planeación (.xlsx / .xls)"
              confirmTitle="Confirmar Plan Aprobado Final"
              confirmSuffix="¿Cargar directo al Plan Aprobado sin recalcular contrapropuesta?"
              confirmText="Cargar Plan Aprobado"
              [busy]="busy()"
              (fileConfirmed)="onUploadPlanAprobadoFinal($event)" />
          </div>
        }
      </div>

      @if (tab() === 'plan') {
        <div class="act-flex">
          <div class="plan-top-grid">
            <div class="apex-card chart-box">
              <div class="cat-head u-mb-6">
                <h3 class="card-title">Plan de Producción (Pedidos) vs Capacidad Aprobada</h3>
                <div class="apex-segmented mva-temp-seg">
                  <button type="button" [class.active]="grafHorizonte() === 'actual'" (click)="grafHorizonte.set('actual')">Desde {{ fmtSem(d.sem_actual_num) }}+</button>
                  <button type="button" [class.active]="grafHorizonte() === 'todo'" (click)="grafHorizonte.set('todo')">Histórico Completo</button>
                </div>
              </div>
              <div echarts [options]="chartOpt()" [initOpts]="{ renderer: 'svg' }" [autoResize]="true" class="chart-fill"></div>
            </div>

            <div class="apex-card full-card">
              <div class="cat-head u-mb-6">
                <div>
                  <h3 class="card-title">Plan Aprobado Vigente ({{ planFiltrado().length }} líneas)</h3>
                  @if (semanasSobre115().length > 0) {
                    <p class="u-m-0 warn-115-txt">⚠ {{ semanasSobre115().length }} semana(s) superan el tope 115% ({{ semanasSobre115().slice(0, 4).join(', ') }})</p>
                  }
                </div>
                <div class="head-tools filter-toolbar">
                  <div class="filter-popover-wrap" (appClickOutside)="planFiltrosOpen.set(false)">
                    <button
                      type="button"
                      class="apex-btn filter-trigger"
                      [class.active]="planFiltrosOpen() || planFiltrosCount() > 0"
                      (click)="planFiltrosOpen.set(!planFiltrosOpen())">
                      <span>Filtros</span>
                      @if (planFiltrosCount() > 0) {
                        <span class="filter-count">{{ planFiltrosCount() }}</span>
                      }
                      <span class="filter-caret">▾</span>
                    </button>
                    @if (planFiltrosCount() > 0) {
                      <button type="button" class="apex-btn filter-clear-pill" (click)="limpiarPlanFiltros()" aria-label="Limpiar filtros" title="Limpiar filtros">
                        <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                      </button>
                    }
                    @if (planFiltrosOpen()) {
                      <div class="filter-popover apex-card" role="dialog" aria-label="Filtros de Plan Aprobado">
                        <div class="fp-grid">
                          <label class="fp-field">
                            <span>Buscar variedad o color</span>
                            <input type="text" class="apex-select" placeholder="Ej. Alma, White..." [ngModel]="planQuery()" (ngModelChange)="planQuery.set($event)" />
                          </label>
                          <label class="fp-field">
                            <span>Semana</span>
                            <select class="apex-select" [ngModel]="fltSem()" (ngModelChange)="fltSem.set($event)">
                              <option value="">{{ grafHorizonte() === 'actual' ? 'Desde ' + fmtSem(d.sem_actual_num) + '+' : 'Todas las semanas' }}</option>
                              @for (s of semanasVisibles(); track s) { <option [value]="s">{{ fmtSem(s) }}</option> }
                            </select>
                          </label>
                          <label class="fp-field">
                            <span>Flor</span>
                            <select class="apex-select" [ngModel]="fltFlor()" (ngModelChange)="fltFlor.set($event)">
                              <option value="">Todas las flores</option>
                              @for (fl of d.flores || []; track fl) { <option [value]="fl">{{ fl }}</option> }
                            </select>
                          </label>
                        </div>
                        <div class="fp-actions">
                          <button type="button" class="apex-btn" [disabled]="planFiltrosCount() === 0" (click)="limpiarPlanFiltros()">Limpiar filtros</button>
                          <button type="button" class="apex-btn primary" (click)="planFiltrosOpen.set(false)">Listo</button>
                        </div>
                      </div>
                    }
                  </div>
                  <app-more-menu [disabled]="!planFiltrado().length" (exported)="exportCsv(planFiltrado(), 'Plan_Aprobado_Vigente')" />
                </div>
              </div>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Semana</th><th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Pedidos</th><th class="num">Aprobado</th><th class="num">Dif.</th></tr>
                  </thead>
                  <tbody>
                    @for (r of planFiltrado(); track r['Semana'] + '|' + r['Flor'] + '|' + r['Color'] + '|' + r['Variedad']) {
                      <tr>
                        <td><strong>{{ fmtSem(r['Semana']) }}</strong></td>
                        <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                        <td class="apex-meta-cell">{{ r['Color'] }}</td>
                        <td><strong>{{ r['Variedad'] }}</strong></td>
                        <td class="num" [class.apex-zero]="!(r['Tallos Pedidos (Plan)'])">{{ fmtInt(r['Tallos Pedidos (Plan)']) }}</td>
                        <td class="num" [class.apex-zero]="!(r['Tallos a Producir (Capacidad)'])">
                          <strong>{{ fmtInt(r['Tallos a Producir (Capacidad)']) }}</strong>
                          @if ((r['Tallos Pedidos (Plan)'] || 0) > 0 && (r['Tallos a Producir (Capacidad)'] || 0) > (r['Tallos Pedidos (Plan)'] || 0) * 1.15) {
                            <span class="pill-115" title="Excede tope S&OP 115%">>115%</span>
                          }
                        </td>
                        <td class="num" [class.apex-zero]="!((r['Tallos a Producir (Capacidad)'] || 0) - (r['Tallos Pedidos (Plan)'] || 0))" [style.color]="((r['Tallos a Producir (Capacidad)'] || 0) - (r['Tallos Pedidos (Plan)'] || 0)) >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                          {{ fmtSignedInt((r['Tallos a Producir (Capacidad)'] || 0) - (r['Tallos Pedidos (Plan)'] || 0)) }}
                        </td>
                      </tr>
                    } @empty {
                      <tr>
                        <td colspan="7" class="u-empty-cell">Sin líneas del Plan Maestro para los filtros actuales.</td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="tot-row">
                      <td colspan="4"><strong>Total ({{ planFiltrado().length }} líneas)</strong></td>
                      <td class="num"><strong>{{ fmtInt(kpisPlanActivos().total_pedidos) }}</strong></td>
                      <td class="num"><strong>{{ fmtInt(kpisPlanActivos().total_capacidad) }}</strong></td>
                      <td class="num" [style.color]="kpisPlanActivos().variacion >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                        <strong>{{ fmtSignedInt(kpisPlanActivos().variacion) }}</strong>
                      </td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
          </div>
        </div>
      } @else {
        <div class="act-flex">
          <div class="apex-card u-card-compact">
            <div class="cat-head">
              <div class="head-tools">
                <div class="apex-segmented mva-temp-seg">
                  @for (t of d.mva.temporadas || []; track t) {
                    <button type="button" [class.active]="tempSel() === t" (click)="tempSel.set(t)">{{ t }}</button>
                  }
                </div>
                <label class="apex-toggle" title="Habilitar / bloquear edición de matriz MVA">
                  <input type="checkbox" [checked]="modoEdicion()" (change)="modoEdicion.set($any($event.target).checked)" />
                  <span class="apex-toggle-track"></span>
                  <span class="apex-toggle-lbl">Edición</span>
                </label>
                @if (modoEdicion()) {
                  <button type="button" class="apex-btn primary" [disabled]="busy()" (click)="guardarMva()">Guardar Matriz MVA</button>
                }
              </div>
              @if (modoEdicion()) {
                <div class="head-tools">
                  <button type="button" class="apex-btn" (click)="showAddMva.set(!showAddMva())">+ Agregar Variedad a MVA</button>
                  <button type="button" class="apex-btn" (click)="showNewVar.set(!showNewVar())">+ Nueva Variedad</button>
                  <button type="button" class="apex-btn" (click)="showNewTemp.set(!showNewTemp())">+ Nueva Temporada</button>
                </div>
              }
            </div>
            @if (modoEdicion() && showAddMva()) {
              <div class="cfg-strip">
                <select class="apex-select" [ngModel]="addMvaVar" (ngModelChange)="onSelectAddMvaVar($event)">
                  <option value="">Seleccionar variedad del catálogo...</option>
                  @for (v of d.mva.catalogo_variedades || []; track v['nombre']) {
                    <option [value]="v['nombre']">{{ v['nombre'] }} ({{ v['flor'] }} · {{ v['color'] }})</option>
                  }
                </select>
                <input type="text" class="txt-inp" [(ngModel)]="addMvaFlor" placeholder="Flor" />
                <input type="text" class="txt-inp" [(ngModel)]="addMvaColor" placeholder="Color" />
                <input type="number" step="0.1" class="num-inp" [(ngModel)]="addMvaPct" placeholder="%" />
                <button type="button" class="apex-btn primary" (click)="agregarFilaMva()">Añadir a {{ tempSel() }}</button>
              </div>
            }
            @if (modoEdicion() && showNewVar()) {
              <div class="cfg-strip">
                <input type="text" class="txt-inp" [(ngModel)]="nvNombre" placeholder="Nombre Variedad" />
                <input type="text" class="txt-inp" [(ngModel)]="nvFlor" placeholder="Flor (Cushion/Daisy)" />
                <input type="text" class="txt-inp" [(ngModel)]="nvColor" placeholder="Color" />
                <button type="button" class="apex-btn primary" (click)="crearVariedad()">Guardar Variedad</button>
              </div>
            }
            @if (modoEdicion() && showNewTemp()) {
              <div class="cfg-strip">
                <input type="text" class="txt-inp" [(ngModel)]="ntNombre" placeholder="Nueva Temporada (ej. MADRES)" />
                <select class="apex-select" [(ngModel)]="ntBase">
                  @for (t of d.mva.temporadas || []; track t) { <option [value]="t">Copiar desde {{ t }}</option> }
                </select>
                <button type="button" class="apex-btn primary" (click)="crearTemporada()">Crear Temporada MVA</button>
              </div>
            }
          </div>

          <div class="mva-grid">
            <div class="apex-card full-card">
              <div class="cat-head u-mb-6">
                <div>
                  <h3 class="card-title">Mezcla Varietal MVA — {{ tempSel() }} ({{ mvaRowsFiltradas().length }} variedades)</h3>
                  @if (mvaGrupoSel(); as mg) {
                    <p class="card-sub u-m-0">
                      Filtrado: <strong>{{ mg.flor }} · {{ mg.color }}</strong>
                      <button type="button" class="mini-clear" (click)="mvaGrupoSel.set(null)">× Quitar</button>
                    </p>
                  }
                </div>
                <div class="head-tools">
                  <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / color..." [ngModel]="mvaQuery()" (ngModelChange)="mvaQuery.set($event)" />
                  @if (mvaQuery() || mvaGrupoSel()) {
                    <button type="button" class="apex-btn filter-clear-pill" (click)="mvaQuery.set(''); mvaGrupoSel.set(null)" aria-label="Limpiar filtros" title="Limpiar filtros">
                      <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                    </button>
                  }
                  <app-more-menu [disabled]="!mvaRowsFiltradas().length" (exported)="exportCsv(mvaRowsFiltradas(), 'Matriz_MVA_' + tempSel())" />
                </div>
              </div>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Participación %</th></tr>
                  </thead>
                  <tbody>
                    @for (r of mvaRowsFiltradas(); track r['temporada'] + '|' + r['flor'] + '|' + r['color'] + '|' + r['variedad']) {
                      <tr>
                        <td class="apex-meta-cell">{{ r['flor'] }}</td>
                        <td class="apex-meta-cell">{{ r['color'] }}</td>
                        <td><strong>{{ r['variedad'] }}</strong></td>
                        <td class="num">
                          @if (modoEdicion()) {
                            <input type="number" step="0.1" class="apex-cell-input num-inp mva-pct-inp" [(ngModel)]="r['participacion_pct']" (ngModelChange)="mvaTick.set(mvaTick() + 1)" (keydown.enter)="focusNextInput($event)" />
                          } @else {
                            {{ r['participacion_pct'] }}%
                          }
                        </td>
                      </tr>
                    } @empty {
                      <tr>
                        <td colspan="4" class="u-empty-cell">Sin registros MVA para la selección actual.</td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="tot-row">
                      <td colspan="3"><strong>Total ({{ mvaRowsFiltradas().length }} var.)</strong></td>
                      <td class="num"><strong>{{ mvaGrupoSel() ? mvaSumaFiltrada().toFixed(1) + '%' : '100% / grupo' }}</strong></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>

            <div class="apex-card full-card">
              <div class="cat-head u-mb-6">
                <div>
                  <h3 class="card-title">Validador de Mezclas — {{ tempSel() }}</h3>
                  <p class="card-sub u-m-0">
                    @for (f of mvaResumenFlores(); track f.flor; let last = $last) {
                      <span><strong>{{ f.flor }}:</strong> {{ f.count }} var.{{ last ? '' : ' · ' }}</span>
                    }
                  </p>
                </div>
              </div>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Flor</th><th>Color</th><th class="num">Var.</th><th class="num">Suma %</th><th>Estado</th></tr>
                  </thead>
                  <tbody>
                    @for (g of mvaResumenColores(); track g.key) {
                      <tr class="click-row" [class.sel-row]="mvaGrupoSel()?.flor === g.flor && mvaGrupoSel()?.color === g.color" (click)="toggleMvaGrupo(g.flor, g.color)">
                        <td class="apex-meta-cell">{{ g.flor }}</td>
                        <td><strong>{{ g.color }}</strong></td>
                        <td class="num">{{ g.vars }}</td>
                        <td class="num"><strong>{{ g.suma.toFixed(1) }}%</strong></td>
                        <td>
                          <app-status-badge
                            [label]="g.ok ? 'OK 100%' : (g.suma < 100 ? 'Falta ' + (100 - g.suma).toFixed(1) + '%' : 'Sobra ' + (g.suma - 100).toFixed(1) + '%')"
                            [status]="g.ok ? 'optimal' : 'critical'" />
                        </td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="tot-row click-row" (click)="mvaGrupoSel.set(null)">
                      <td colspan="2"><strong>Total ({{ mvaResumenColores().length }} grupos)</strong></td>
                      <td class="num"><strong>{{ mvaTempRows().length }}</strong></td>
                      <td class="num"></td>
                      <td><strong [class.ok-tot]="mvaDesbalancesCount() === 0">{{ mvaDesbalancesCount() === 0 ? 'Todos OK' : mvaDesbalancesCount() + ' por ajustar' }}</strong></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            </div>
          </div>
        </div>
      }

      @if (contraModal() && contraData(); as cd) {
        <div class="modal-backdrop" (click)="contraModal.set(false)">
          <div class="modal-box" (click)="$event.stopPropagation()">
            <div class="modal-head">
              <div>
                <h3 class="card-title">Contrapropuesta Generada — {{ cd.archivo }}</h3>
                <p class="card-sub u-m-0">
                  {{ fmtInt(cd.registros_produccion) }} registros · Solicitado: {{ fmtInt(cd.tallos_solicitados) }} · Contrapropuesta: {{ fmtInt(cd.tallos_contrapropuesta) }} tallos
                </p>
                <label class="meta-chk">
                  <input type="checkbox" [(ngModel)]="aplicarMetaProd" />
                  <span>Aplicar <strong>+10% Productividad Finca</strong> (Meta 265 tallos/m² · tope 1.128 camas) al guardar Plan Aprobado para pedidos MVA</span>
                </label>
              </div>
              <div class="head-tools modal-head-actions">
                <button type="button" class="apex-btn" [disabled]="busy()" (click)="descargarContrapropuestaExcel()">
                  Descargar Contrapropuesta (.xlsx)
                </button>
                <button type="button" class="apex-btn primary" [disabled]="busy()" (click)="guardarContrapropuesta()">
                  {{ busy() ? 'Guardando...' : 'Guardar Plan Aprobado' }}
                </button>
                <button type="button" class="apex-btn" (click)="contraModal.set(false)">Cerrar</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body u-scroll-padded">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>@for (c of cd.columnas || []; track c) { <th>{{ c }}</th> }</tr>
                </thead>
                <tbody>
                  @for (row of cd.contrapropuesta || []; track $index) {
                    <tr>
                      @for (c of cd.columnas || []; track c) {
                        <td [class.num]="isNum(row[c])" [class.apex-zero]="row[c] === 0 || row[c] === '0'">
                          {{ isNum(row[c]) ? fmtInt(row[c]) : row[c] }}
                        </td>
                      }
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Plan Maestro &amp; MVA...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .act-flex { display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0; }
    .plan-top-grid { display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0; }
    .mva-grid { display: grid; grid-template-columns: 1.45fr 1fr; gap: 10px; flex: 1; min-height: 0; }
    .chart-box { padding: 10px 14px; display: flex; flex-direction: column; flex-shrink: 0; }
    .chart-fill { height: 175px; width: 100%; }
    .scroll-body {
      border: 1px solid var(--border-subtle); border-radius: 8px;
      scrollbar-gutter: stable;
    }
    .mva-temp-seg button.active {
      background: color-mix(in srgb, var(--tp-brand-primary) 14%, transparent);
      color: var(--tp-brand-primary);
      border-color: color-mix(in srgb, var(--tp-brand-primary) 48%, transparent);
      font-weight: 700;
      box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
    }
    .ok-tot { color: var(--tp-brand-primary); font-weight: 700; }
    .click-row { cursor: pointer; }
    .sel-row { background: color-mix(in srgb, var(--tp-series-secondary) 14%, transparent); }
    .mini-clear {
      margin-left: 8px; border: 1px solid var(--apex-border); background: var(--apex-muted);
      color: var(--apex-fg); border-radius: 4px; padding: 1px 6px; font-size: 11px; cursor: pointer;
    }
    .cfg-strip {
      display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 8px; padding-top: 8px;
      border-top: 1px solid var(--apex-border);
    }
    .apex-select, .txt-inp, .num-inp {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 6px; padding: 5px 8px; font-size: 12px;
    }
    .num-inp {
      width: 78px; text-align: right; -moz-appearance: textfield; appearance: textfield;
      &::-webkit-outer-spin-button, &::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
    }
    .txt-inp { width: 145px; }
    .modal-backdrop {
      position: fixed; inset: 0; background: var(--modal-backdrop); z-index: 1000;
      display: flex; align-items: center; justify-content: center; padding: 20px;
    }
    .modal-box {
      width: min(1160px, 94vw); height: 84vh; background: var(--apex-card); border: 1px solid var(--apex-border);
      border-radius: 12px; display: flex; flex-direction: column; overflow: hidden;
    }
    .modal-head {
      padding: 12px 16px; border-bottom: 1px solid var(--apex-border);
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
    }
    .modal-head-actions {
      display: flex; align-items: center; gap: 8px; flex-wrap: nowrap; flex-shrink: 0;
      button { white-space: nowrap; }
    }
    .meta-chk {
      display: inline-flex; align-items: center; gap: 6px; margin-top: 6px;
      font-size: 11.5px; color: var(--apex-muted-fg); cursor: pointer;
    }
    .warn-115-txt { font-size: 11px; font-weight: 600; color: var(--ibcs-critical); }
    .pill-115 { margin-left: 5px; padding: 1px 5px; border-radius: 999px; font-size: 9.5px; font-weight: 700; background: color-mix(in srgb, var(--ibcs-critical) 14%, transparent); color: var(--ibcs-critical); }
  `]
})
export class ActasComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  readonly data = signal<any>(null);
  readonly tab = signal<'plan' | 'mva'>('plan');
  readonly grafHorizonte = signal<'actual' | 'todo'>('actual');
  readonly planFiltrosOpen = signal(false);
  readonly fltSem = signal('');
  readonly fltFlor = signal('');
  readonly tempSel = signal('EVERYDAY');
  readonly modoEdicion = signal(false);
  readonly showAddMva = signal(false);
  readonly showNewVar = signal(false);
  readonly showNewTemp = signal(false);
  readonly busy = signal(false);
  readonly msg = signal('');
  readonly msgErr = signal(false);

  readonly mvaEdit = signal<any[]>([]);
  readonly mvaTick = signal(0);
  readonly planQuery = signal('');
  readonly mvaQuery = signal('');
  readonly mvaGrupoSel = signal<{ flor: string; color: string } | null>(null);
  readonly contraData = signal<any>(null);
  readonly contraModal = signal(false);

  addMvaVar = '';
  addMvaFlor = '';
  addMvaColor = '';
  addMvaPct = 0;
  aplicarMetaProd = true;
  nvNombre = '';
  nvFlor = '';
  nvColor = '';
  ntNombre = '';
  ntBase = 'EVERYDAY';

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtPct = fmtPct;
  readonly fmtSignedInt = fmtSignedInt;

  readonly semanasVisibles = computed(() => {
    const d = this.data();
    const sems: string[] = d?.semanas || [];
    if (this.grafHorizonte() === 'actual' && d?.sem_actual_num) {
      const fut = sems.filter(s => s >= d.sem_actual_num);
      return fut.length ? fut : sems;
    }
    return sems;
  });

  readonly planFiltrado = computed(() => {
    const d = this.data();
    const rows = d?.muestra_plan || [];
    const s = this.fltSem();
    const fl = this.fltFlor();
    const q = this.planQuery().trim().toLowerCase();
    const soloActual = !s && this.grafHorizonte() === 'actual' && d?.sem_actual_num;
    return rows.filter((r: any) =>
      (s ? String(r['Semana']) === s : (!soloActual || String(r['Semana']) >= d.sem_actual_num))
      && (!fl || r['Flor'] === fl)
      && (!q || String(r['Variedad'] || '').toLowerCase().includes(q) || String(r['Color'] || '').toLowerCase().includes(q))
    );
  });

  readonly kpisPlanActivos = computed(() => {
    const d = this.data();
    const rows = this.planFiltrado();
    const sems = Array.from(new Set(rows.map((r: any) => String(r['Semana'] || '')).filter(Boolean))).sort();
    let totPed = 0;
    let totCap = 0;
    let svCap = 0;
    const svSems = new Set<string>((d?.sv_semanas || []).map((s: any) => String(s)));
    for (const r of rows) {
      const p = Number(r['Tallos Pedidos (Plan)'] || 0);
      const c = Number(r['Tallos a Producir (Capacidad)'] || 0);
      totPed += p;
      totCap += c;
      if (svSems.has(String(r['Semana'] || ''))) svCap += c;
    }
    const variacion = totCap - totPed;
    const cumpl = totPed > 0 ? (totCap / totPed) * 100 : 100;
    return {
      num_semanas: sems.length,
      semana_min: sems[0] || d?.kpis?.semana_min || '-',
      semana_max: sems[sems.length - 1] || d?.kpis?.semana_max || '-',
      total_pedidos: Math.round(totPed),
      total_capacidad: Math.round(totCap),
      variacion: Math.round(variacion),
      cumplimiento_pct: cumpl,
      sv_capacidad: Math.round(svCap),
    };
  });

  readonly mvaTempRows = computed(() => {
    const t = this.tempSel();
    return this.mvaEdit()
      .filter((r: any) => r['temporada'] === t)
      .sort((a: any, b: any) =>
        String(a['flor'] || '').localeCompare(String(b['flor'] || ''))
        || String(a['color'] || '').localeCompare(String(b['color'] || ''))
        || String(a['variedad'] || '').localeCompare(String(b['variedad'] || ''))
      );
  });

  readonly mvaRowsFiltradas = computed(() => {
    const rows = this.mvaTempRows();
    const grp = this.mvaGrupoSel();
    const q = this.mvaQuery().trim().toLowerCase();
    return rows.filter((r: any) =>
      (!grp || (r['flor'] === grp.flor && r['color'] === grp.color))
      && (!q || String(r['variedad'] || '').toLowerCase().includes(q) || String(r['color'] || '').toLowerCase().includes(q))
    );
  });

  readonly mvaSumaFiltrada = computed(() => {
    this.mvaTick();
    return this.mvaRowsFiltradas().reduce((s: number, r: any) => s + Number(r['participacion_pct'] || 0), 0);
  });

  toggleMvaGrupo(flor: string, color: string): void {
    const cur = this.mvaGrupoSel();
    if (cur && cur.flor === flor && cur.color === color) {
      this.mvaGrupoSel.set(null);
    } else {
      this.mvaGrupoSel.set({ flor, color });
    }
  }

  readonly isNum = isNum;

  readonly semanasSobre115 = computed<string[]>(() => {
    const d = this.data();
    const rows: any[] = d?.grafica || [];
    return rows
      .filter((x) => Number(x.pedidos || 0) > 0 && Number(x.capacidad || 0) > Number(x.pedidos || 0) * 1.15)
      .map((x) => fmtSem(x.semana));
  });

  planFiltrosCount(): number {
    return (this.planQuery().trim() ? 1 : 0) + (this.fltSem() ? 1 : 0) + (this.fltFlor() ? 1 : 0);
  }

  limpiarPlanFiltros(): void {
    this.planQuery.set('');
    this.fltSem.set('');
    this.fltFlor.set('');
    this.planFiltrosOpen.set(false);
  }

  readonly mvaResumenColores = computed(() => {
    this.mvaTick();
    const map = new Map<string, { key: string; flor: string; color: string; vars: number; suma: number; ok: boolean }>();
    for (const r of this.mvaTempRows()) {
      const fl = String(r['flor'] || '').trim();
      const cl = String(r['color'] || '').trim();
      const pct = Number(r['participacion_pct'] || 0);
      const key = `${fl.toUpperCase()}|${cl.toUpperCase()}`;
      const cur = map.get(key) || { key, flor: fl, color: cl, vars: 0, suma: 0, ok: false };
      if (pct > 0) cur.vars += 1;
      cur.suma = Math.round((cur.suma + pct) * 100) / 100;
      cur.ok = Math.abs(cur.suma - 100) <= 0.1;
      map.set(key, cur);
    }
    return Array.from(map.values()).sort((a, b) =>
      Number(a.ok) - Number(b.ok) || a.flor.localeCompare(b.flor) || a.color.localeCompare(b.color)
    );
  });

  readonly mvaDesbalancesCount = computed(() =>
    this.mvaResumenColores().filter(g => !g.ok).length
  );

  readonly mvaResumenFlores = computed(() => {
    this.mvaTick();
    const map = new Map<string, number>();
    for (const r of this.mvaTempRows()) {
      if (Number(r['participacion_pct'] || 0) <= 0) continue;
      const fl = String(r['flor'] || '').trim();
      map.set(fl, (map.get(fl) || 0) + 1);
    }
    return Array.from(map.entries())
      .map(([flor, count]) => ({ flor, count }))
      .sort((a, b) => a.flor.localeCompare(b.flor));
  });

  readonly chartOpt = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    let rows = d.grafica || [];
    const semCorteRaw = String(d.meta?.semana_corte || d.sem_actual_num || '').replace(/^[sS]/, '');
    const semCorteNum = Number(semCorteRaw || 0);
    if (this.grafHorizonte() === 'actual' && semCorteNum > 0) {
      const filt = rows.filter((x: any) => x.semana >= semCorteNum);
      if (filt.length) rows = filt;
    }
    const { axisClr, gridClr, tpSecondary, tpCap, tpWarn, yAxisFormatCompact } = chartTheme(dark);
    const glMeta = (d.goal_lines || []).find((g: any) => g.id === 'cumplimiento_mva_meta');
    const over115 = rows
      .map((x: any, idx: number) => ({ idx, x, pct: x.pedidos > 0 ? Math.round((x.capacidad * 1000) / x.pedidos) / 10 : 0 }))
      .filter((o: any) => o.pct > 115);
    return {
      tooltip: {
        ...crispTooltip(dark, 'axis'),
        formatter: (params: any) => {
          const list = Array.isArray(params) ? params : [params];
          if (!list.length) return '';
          const idx = list[0].dataIndex;
          const row = rows[idx];
          const pct = row && row.pedidos > 0 ? (row.capacidad * 100 / row.pedidos) : 0;
          const warnLine = pct > 115 ? `<div style="color:#dc2626;font-weight:700;margin-top:4px">⚠ Excede tope 115% (${pct.toFixed(1)}%)</div>` : '';
          return `<div><strong>${list[0].axisValue}</strong>` +
            list.map((p: any) => `<div>${p.marker}${p.seriesName}: <strong>${fmtInt(p.value)}</strong></div>`).join('') +
            warnLine + '</div>';
        },
      },
      legend: { top: 0, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 48, right: 16, top: 28, bottom: 26 },
      xAxis: {
        type: 'category',
        data: rows.map((x: any) => fmtSem(x.semana)),
        axisLabel: { color: axisClr, fontSize: 10, interval: rows.length > 36 ? 3 : (rows.length > 18 ? 1 : 0), rotate: 0 },
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: axisClr, fontSize: 10, formatter: yAxisFormatCompact },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        { name: 'Plan de Producción (Pedidos)', type: 'line', smooth: 0.25, symbol: 'none', lineStyle: { color: tpSecondary, width: 2, type: 'dashed' }, data: rows.map((x: any) => x.pedidos) },
        {
          name: 'Capacidad Aprobada',
          type: 'line',
          smooth: 0.25,
          symbol: 'none',
          lineStyle: goalLineStyleForKind(glMeta?.kind || 'base', tpCap),
          areaStyle: { opacity: 0.08, color: tpCap },
          data: rows.map((x: any) => x.capacidad),
          ...(over115.length ? {
            markPoint: {
              symbol: 'circle',
              symbolSize: 8,
              itemStyle: { color: tpWarn },
              label: { show: true, position: 'top', formatter: (p: any) => p.data?.tag || '>115%', fontSize: 9.5, fontWeight: 700, color: tpWarn },
              data: over115.map((o: any) => ({ coord: [o.idx, o.x.capacidad], tag: `${o.pct.toFixed(0)}%` })),
            },
          } : {}),
        },
      ],
    };
  });

  readonly errorMsg = signal<string | null>(null);
  private readonly load$ = new Subject<void>();

  constructor() {
    this.load$
      .pipe(
        switchMap(() => {
          this.errorMsg.set(null);
          return this.api.getActas().pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Plan Maestro & MVA. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        if (res?.contrapropuesta_pendiente) {
          this.contraData.set(res.contrapropuesta_pendiente);
        }
        const temps = res?.mva?.temporadas || [];
        if (temps.length && !temps.includes(this.tempSel())) this.tempSel.set(temps[0]);
        this.ntBase = this.tempSel();
        this.mvaEdit.set((res?.mva?.distribucion || []).map((r: any) => ({ ...r })));
      });
  }

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    this.load$.next();
  }

  onUploadPlan(file: File): void {
    if (this.busy()) return;
    this.busy.set(true);
    this.setStatus('Procesando ' + file.name + '...');
    this.api.uploadActasPlan(file).subscribe({
      next: res => {
        this.busy.set(false);
        this.contraData.set(res);
        this.contraModal.set(true);
        this.setStatus('Contrapropuesta generada');
        this.toast.success('Contrapropuesta generada para ' + file.name);
      },
      error: (err) => {
        this.busy.set(false);
        const msg = err?.error?.detail || 'Error procesando archivo';
        this.setStatus(msg, true);
        this.toast.error(msg);
      },
    });
  }

  onUploadPlanAprobadoFinal(file: File): void {
    if (this.busy()) return;
    this.busy.set(true);
    this.setStatus('Cargando Plan Aprobado Final ' + file.name + '...');
    this.api.uploadPlanAprobadoFinal(file).subscribe({
      next: (res) => {
        this.busy.set(false);
        this.contraData.set(null);
        this.contraModal.set(false);
        this.setStatus(`Plan Aprobado Final cargado (${fmtInt(res?.registros_cargados || 0)} líneas)`);
        this.cargar();
      },
      error: (err) => {
        this.busy.set(false);
        const msg = err?.error?.detail || 'Error cargando Plan Aprobado Final';
        this.setStatus(msg, true);
        this.toast.error(msg);
      },
    });
  }

  descartarContrapropuesta(): void {
    if (this.busy()) return;
    this.busy.set(true);
    this.api.descartarContrapropuesta().subscribe({
      next: () => {
        this.busy.set(false);
        this.contraData.set(null);
        this.contraModal.set(false);
        this.setStatus('Borrador de contrapropuesta descartado');
      },
      error: (err) => {
        this.busy.set(false);
        this.setStatus(err?.error?.detail || 'Error descartando borrador', true);
      },
    });
  }

  focusNextInput(ev: Event): void {
    ev.preventDefault();
    const target = ev.target as HTMLInputElement;
    const inputs = Array.from(document.querySelectorAll<HTMLInputElement>('input.mva-pct-inp'));
    const idx = inputs.indexOf(target);
    if (idx >= 0 && idx + 1 < inputs.length) {
      inputs[idx + 1].focus();
      inputs[idx + 1].select();
    }
  }

  private setStatus(text: string, isError = false): void {
    this.msgErr.set(isError);
    this.msg.set(text);
    if (text && !text.startsWith('Procesando ')) {
      if (isError) this.toast.error(text);
      else this.toast.success(text);
    }
  }



  descargarContrapropuestaExcel(): void {
    this.api.exportarContrapropuestaExcel().subscribe({
      next: (blob) => {
        downloadBlob(blob, `Contrapropuesta_Plan_${new Date().toISOString().slice(0, 10)}.xlsx`);
      },
      error: (err) => this.setStatus(err?.error?.detail || 'Error exportando contrapropuesta', true),
    });
  }

  guardarContrapropuesta(): void {
    this.busy.set(true);
    this.api.guardarActasContrapropuesta(this.aplicarMetaProd, 0.10).subscribe({
      next: (res) => {
        this.busy.set(false);
        this.contraModal.set(false);
        this.contraData.set(null);
        const rm = res?.resumen_meta;
        if (rm?.aplicado) {
          this.setStatus(`Plan guardado con Meta (${fmtInt(rm.tallos_final)} tallos · ${rm.tallos_m2} t/m² · pico ${rm.pico_camas} camas)`);
        } else {
          this.setStatus('Contrapropuesta guardada como Plan Aprobado');
        }
        this.cargar();
      },
      error: (err) => { this.busy.set(false); this.setStatus(err?.error?.detail || 'Error guardando contrapropuesta', true); },
    });
  }

  guardarMva(): void {
    const rows = this.mvaTempRows();
    const sumas = new Map<string, { label: string; tot: number }>();
    let hasInvalid = false;
    for (const r of rows) {
      const fl = String(r['flor'] || '').trim();
      const cl = String(r['color'] || '').trim();
      const k = `${fl.toUpperCase()}|${cl.toUpperCase()}`;
      const cur = sumas.get(k) || { label: `${fl} · ${cl}`, tot: 0 };
      const rawPct = r['participacion_pct'];
      const numPct = rawPct === '' || rawPct === null || rawPct === undefined ? NaN : Number(rawPct);
      if (!Number.isFinite(numPct) || numPct < 0) {
        hasInvalid = true;
      }
      cur.tot += Number.isFinite(numPct) ? numPct : NaN;
      sumas.set(k, cur);
    }
    if (hasInvalid) {
      this.setStatus('No se puede guardar: hay porcentajes vacíos o inválidos (NaN).', true);
      return;
    }
    const desb = Array.from(sumas.values())
      .filter((v) => !Number.isFinite(v.tot) || Math.abs(v.tot - 100) > 0.1)
      .map((v) => `${v.label}: ${Number.isFinite(v.tot) ? v.tot.toFixed(1) + '%' : 'NaN'}`);
    if (desb.length) {
      this.setStatus(`No se puede guardar: cada Flor/Color debe sumar 100% (${desb.slice(0, 3).join(', ')})`, true);
      return;
    }
    this.busy.set(true);
    this.api.guardarMvaDistribucion(rows).subscribe({
      next: () => { this.busy.set(false); this.setStatus('Matriz MVA guardada'); this.cargar(); },
      error: (err) => { this.busy.set(false); this.setStatus(err?.error?.detail || 'Error guardando MVA', true); },
    });
  }

  onSelectAddMvaVar(nombre: string): void {
    this.addMvaVar = nombre;
    const cat = this.data()?.mva?.catalogo_variedades || [];
    const found = cat.find((v: any) => v.nombre === nombre);
    if (found) {
      this.addMvaFlor = found.flor || '';
      this.addMvaColor = found.color || '';
    }
  }

  agregarFilaMva(): void {
    if (!this.addMvaVar || !this.addMvaFlor || !this.addMvaColor) return;
    const temp = this.tempSel();
    const list = [...this.mvaEdit()];
    // Si ya existe en esta temporada un color con el mismo nombre (ej. Dark Bronze vs Dark bronze), usar su etiqueta canónica
    const sameColorRow = list.find(
      (r: any) => r.temporada === temp
        && String(r.flor || '').trim().toLowerCase() === this.addMvaFlor.trim().toLowerCase()
        && String(r.color || '').trim().toLowerCase() === this.addMvaColor.trim().toLowerCase()
    );
    const colorCanon = sameColorRow ? String(sameColorRow.color).trim() : this.addMvaColor.trim();
    const florCanon = sameColorRow ? String(sameColorRow.flor).trim() : this.addMvaFlor.trim();
    const idx = list.findIndex(
      (r: any) => r.temporada === temp && r.variedad?.toLowerCase() === this.addMvaVar.toLowerCase() && r.color?.toLowerCase() === colorCanon.toLowerCase()
    );
    if (idx >= 0) {
      list[idx] = { ...list[idx], participacion_pct: Number(this.addMvaPct || 0) };
    } else {
      list.unshift({
        id: null,
        temporada: temp,
        flor: florCanon,
        color: colorCanon,
        variedad: this.addMvaVar.trim(),
        participacion_pct: Number(this.addMvaPct || 0),
      });
    }
    this.mvaEdit.set(list);
    this.addMvaVar = ''; this.addMvaFlor = ''; this.addMvaColor = ''; this.addMvaPct = 0;
    this.showAddMva.set(false);
    this.setStatus(`Variedad agregada a ${temp} (recuerda presionar Guardar Matriz MVA)`);
  }

  crearVariedad(): void {
    if (!this.nvNombre || !this.nvFlor || !this.nvColor || this.busy()) return;
    this.busy.set(true);
    this.api.crearVariedadActas(this.nvNombre, this.nvFlor, this.nvColor).subscribe({
      next: () => {
        this.busy.set(false);
        this.setStatus(`Variedad '${this.nvNombre}' creada`);
        this.nvNombre = ''; this.nvFlor = ''; this.nvColor = '';
        this.showNewVar.set(false);
        this.cargar();
      },
      error: (err) => { this.busy.set(false); this.setStatus(err?.error?.detail || 'Error al crear variedad', true); },
    });
  }

  crearTemporada(): void {
    if (!this.ntNombre || this.busy()) return;
    this.busy.set(true);
    this.api.crearTemporadaActas(this.ntNombre, this.ntBase).subscribe({
      next: () => {
        this.busy.set(false);
        this.setStatus(`Temporada '${this.ntNombre.toUpperCase()}' creada`);
        this.ntNombre = '';
        this.showNewTemp.set(false);
        this.cargar();
      },
      error: (err) => { this.busy.set(false); this.setStatus(err?.error?.detail || 'Error al crear temporada', true); },
    });
  }

  exportCsv(rows: any[], baseName: string): void {
    if (!rows || !rows.length) return;
    const cols = Object.keys(rows[0]);
    const body = rows.map(r => cols.map(c => r[c] ?? ''));
    const fname = `${baseName}.xlsx`;
    this.api.exportarExcelTabla(fname, 'Datos', cols, body).subscribe({
      next: (blob) => downloadBlob(blob, fname),
      error: () => this.setStatus('No se pudo exportar a Excel', true),
    });
  }
}

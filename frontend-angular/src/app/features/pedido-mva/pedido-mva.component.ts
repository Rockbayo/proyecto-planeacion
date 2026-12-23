import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { chartTheme, crispLabelPill, crispTooltip, downloadBlob, fmtInt, fmtSem, isNum, normalizeColorLabel } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';

@Component({
  selector: 'app-pedido-mva',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent],
  template: `
    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="cargarTodo()">Reintentar</button>
        </div>
      }
      @if (tabErr()) {
        <div class="retry-banner" role="alert">
          <span>{{ tabErr() }}</span>
          <button type="button" class="apex-btn" (click)="tabErr.set(null)">Cerrar</button>
        </div>
      }
      <div class="apex-kpi-grid">
        <app-kpi-card label="Ventana Congelada (S&OP)" [value]="fmtSem(d.kpis.ventana_congelada)" delta="+24 sem · Zona Firme" [subtitle]="'Horizonte regular: ' + fmtSem(d.kpis.ventana_congelada) + ' en adelante'" icon="calendar" accent="var(--tp-series-cap)" status="optimal" />
        <app-kpi-card label="Ritmo Material Vegetal (esq/sem)" [value]="fmtInt(d.kpis.ritmo_esq_sem)" delta="Semanal S&OP" [subtitle]="'Base anual: ' + fmtInt(d.kpis.ritmo_esq_sem * 52) + ' esq/año'" icon="sprout" accent="var(--tp-brand-primary)" status="optimal" />
        <app-kpi-card label="Ritmo Siembra (camas/sem)" [value]="fmtInt(d.kpis.ritmo_camas_sem)" delta="En Suelo" [subtitle]="'Capacidad: ' + fmtInt(d.kpis.camas_instaladas) + ' camas'" icon="beds" accent="var(--tp-series-secondary)" status="optimal" />
        <app-kpi-card label="Estándar Fitosanitario (esq/cama)" [value]="fmtInt(d.kpis.estandar_cama)" delta="46 band. 112" subtitle="Cubre mermas fito, descarte y faltantes" icon="shield" accent="var(--tp-brand-primary)" status="optimal" />
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'mensual'" (click)="selectTab('mensual')">Pedido Mensual (+24 Semanas)</button>
          <button type="button" [class.active]="tab() === 'extemporaneo'" (click)="selectTab('extemporaneo')">Extemporáneos Reactivos (&lt; 24w)</button>
          <button type="button" [class.active]="tab() === 'cancelacion'" (click)="selectTab('cancelacion')">Cancelaciones S&amp;OP (&gt; 105%)</button>
          <button type="button" [class.active]="tab() === 'conciliacion'" (click)="selectTab('conciliacion')">Conciliación Neta</button>
        </div>
        <div class="tab-tools">
          @if (d.inv_policy; as inv) {
            <span class="tabular-nums" style="font-size:11px; color:var(--apex-muted-fg);" title="Camas dedicadas a investigación incluidas en oferta y excluidas de techo comercial">
              Fís.: <strong>{{ fmtInt(inv.beds_physical) }}</strong> · Com.: <strong>{{ fmtInt(inv.beds_commercial) }}</strong> · INV: <strong>{{ fmtInt(inv.beds_inv) }}</strong>
            </span>
          }
          <select class="apex-select" [ngModel]="corteBase()" (ngModelChange)="cambiarCorte($event)">
            @for (c of d.cortes_disponibles || []; track c) {
              <option [value]="c.split(' ')[0]">{{ c }}</option>
            }
          </select>
          <app-status-badge [label]="'Ventana ' + fmtSem(d.meta?.semana_corte || d.kpis.ventana_congelada)" status="sealed" [dot]="true" />
        </div>
      </div>

      @if (tab() === 'mensual') {
        <div class="mva-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Pedido Mensual (Horizonte Firme &ge; {{ fmtSem(mensualData()?.kpis?.sem_inicio || d.kpis.ventana_congelada) }})</h3>
                <p class="card-sub" style="margin-bottom: 0;">
                  Total: <strong>{{ fmtInt(mensualData()?.kpis?.total_esquejes) }} esq.</strong> ({{ fmtInt(mensualData()?.kpis?.total_camas) }} camas · {{ fmtInt(mensualFiltrado().length) }} variedades · {{ fmtInt(mensualData()?.kpis?.semanas) }} semanas)
                </p>
              </div>
              <div class="head-tools">
                <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / flor..." [ngModel]="mensualQuery()" (ngModelChange)="mensualQuery.set($event)" />
                <select class="apex-select" [(ngModel)]="semInicioFirme" (ngModelChange)="recalcularMensual()" title="Semana de inicio del horizonte firme">
                  @for (sw of semanasInicioOpciones(); track sw) {
                    <option [value]="sw">Desde {{ sw }}</option>
                  }
                </select>
                <button type="button" class="apex-btn primary" [disabled]="!(mensualData()?.pivot || []).length" (click)="descargarExcel('mensual')">Descargar Excel ERP</button>
              </div>
            </div>
            @if (loadingMensual() && !(mensualData()?.pivot || []).length) {
              <div class="empty-prompt">Calculando Pedido Mensual (+24w)...</div>
            } @else {
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th><th>Color</th><th>Variedad</th>
                    @for (sc of mensualData()?.semanas_cols || []; track sc) { <th class="num">{{ sc }}</th> }
                    <th class="num">Total</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of mensualFiltrado(); track r['Flor'] + '|' + r['Color'] + '|' + r['Variedad']) {
                    <tr>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ normalizeColor(r['Color']) }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      @for (sc of mensualData()?.semanas_cols || []; track sc) {
                        <td class="num" [class.apex-zero]="!r[sc]">{{ r[sc] ? fmtInt(r[sc]) : '-' }}</td>
                      }
                      <td class="num"><strong>{{ fmtInt(r['Total']) }}</strong></td>
                    </tr>
                  } @empty {
                    <tr>
                      <td [attr.colspan]="(mensualData()?.semanas_cols?.length || 0) + 4" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                        Sin variedades que coincidan con los filtros actuales.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="tot-row">
                    <td colspan="3"><strong>Total ({{ mensualFiltrado().length }} var.)</strong></td>
                    @for (sc of mensualData()?.semanas_cols || []; track sc) {
                      <td class="num"><strong>{{ fmtInt(mensualTotalesPorSem()[sc] || 0) }}</strong></td>
                    }
                    <td class="num"><strong>{{ fmtInt(mensualTotalesPorSem()['__total__'] || 0) }}</strong></td>
                  </tr>
                </tfoot>
              </table>
            </div>
            }
          </div>
        </div>
      } @else if (tab() === 'extemporaneo') {
        <div class="mva-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Extemporáneos Reactivos (&lt; 24w · Estándar {{ fmtInt(d.kpis.estandar_cama) }})</h3>
                <p class="card-sub" style="margin-bottom: 0;">
                  {{ fmtInt(extData()?.kpis?.total_esquejes) }} esquejes · {{ fmtInt(extData()?.kpis?.total_camas) }} camas (Directas: {{ fmtInt(extData()?.kpis?.camas_directas) }} · Sustitución: {{ fmtInt(extData()?.kpis?.camas_sustitucion) }})
                </p>
              </div>
              <div class="head-tools">
                <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / semana..." [ngModel]="extQuery()" (ngModelChange)="extQuery.set($event)" />
                <select class="apex-select" [(ngModel)]="filtroFlorExt" (ngModelChange)="calcularExtemporaneo()">
                  <option value="Todas">Todas las flores</option>
                  @for (fl of d.flores_disponibles || []; track fl) { <option [value]="fl">{{ fl }}</option> }
                </select>
                <button type="button" class="apex-btn soft-primary" [disabled]="!extFiltrado().length" (click)="abrirErpPreview('extemporaneo')">Previsualizar y Confirmar ERP</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Sem. Pedido</th><th>Flor</th><th>Color</th><th>Variedad</th>
                    <th class="num">Camas</th><th class="num">Esquejes</th><th class="num">Déficit Tll</th>
                    <th>Gobernanza</th><th>Fast-Track Hombro</th><th>Motivo</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of extFiltrado(); track r['Semana_Pedido'] + '|' + r['Flor'] + '|' + r['Variedad'] + '|' + $index) {
                    <tr>
                      <td><strong>{{ r['Semana_Pedido'] }}</strong></td>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ normalizeColor(r['Color']) }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      <td class="num">{{ fmtInt(r['Camas_5200']) }}</td>
                      <td class="num"><strong>{{ fmtInt(r['Esquejes']) }}</strong></td>
                      <td class="num">{{ fmtInt(r['Deficit_Tallos']) }}</td>
                      <td><app-status-badge [label]="r['Requiere_Sustitucion'] ? 'Sustitución' : 'Directa'" [status]="r['Requiere_Sustitucion'] ? 'warning' : 'optimal'" /></td>
                      <td class="apex-meta-cell">{{ r['FastTrack_Hombro'] }}</td>
                      <td class="apex-meta-cell">{{ r['Motivo'] }}</td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="10" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                        {{ loadingExt() ? 'Calculando pedidos extemporáneos...' : 'Sin pedidos extemporáneos para los filtros seleccionados.' }}
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="tot-row">
                    <td colspan="4"><strong>Total ({{ extFiltrado().length }} lotes)</strong></td>
                    <td class="num"><strong>{{ fmtInt(extTotales().camas) }}</strong></td>
                    <td class="num"><strong>{{ fmtInt(extTotales().esquejes) }}</strong></td>
                    <td class="num"><strong>{{ fmtInt(extTotales().deficit) }}</strong></td>
                    <td colspan="3"></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'cancelacion') {
        <div class="mva-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Cancelaciones S&amp;OP (&gt; 105% Buffer)</h3>
                <p class="card-sub" style="margin-bottom: 0;">
                  {{ fmtInt(cancData()?.kpis?.total_esquejes) }} esquejes a cancelar · {{ fmtInt(cancData()?.kpis?.total_camas) }} camas · Inminentes: {{ fmtInt(cancData()?.kpis?.inminentes) }} · Negociables: {{ fmtInt(cancData()?.kpis?.negociables) }}
                </p>
              </div>
              <div class="head-tools">
                <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / semana..." [ngModel]="cancQuery()" (ngModelChange)="cancQuery.set($event)" />
                <select class="apex-select" [(ngModel)]="filtroFlorCanc" (ngModelChange)="calcularCancelaciones()">
                  <option value="Todas">Todas las flores</option>
                  @for (fl of d.flores_disponibles || []; track fl) { <option [value]="fl">{{ fl }}</option> }
                </select>
                <select class="apex-select" [(ngModel)]="preavisoSemanas" (ngModelChange)="calcularCancelaciones()">
                  <option [ngValue]="1">Preaviso 1 sem</option>
                  <option [ngValue]="2">Preaviso 2 sem</option>
                  <option [ngValue]="3">Preaviso 3 sem</option>
                  <option [ngValue]="4">Preaviso 4 sem</option>
                </select>
                <button type="button" class="apex-btn soft-primary" [disabled]="!cancFiltrado().length" (click)="abrirErpPreview('cancelacion')">Previsualizar y Confirmar ERP</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Sem. Canc.</th><th>Flor</th><th>Color</th><th>Variedad</th>
                    <th class="num">Confirmados</th><th class="num">Camas Canc.</th><th class="num">Esq. Canc.</th>
                    <th>Severidad</th><th>Acción Operativa</th><th>Motivo Gobernanza</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of cancFiltrado(); track r['Semana_Cancelacion'] + '|' + r['Flor'] + '|' + r['Variedad'] + '|' + $index) {
                    <tr>
                      <td><strong>{{ r['Semana_Cancelacion'] }}</strong></td>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ normalizeColor(r['Color']) }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      <td class="num">{{ fmtInt(r['Esquejes_Confirmados']) }}</td>
                      <td class="num">{{ fmtInt(r['Camas_a_Cancelar']) }}</td>
                      <td class="num" style="color: var(--ibcs-critical)"><strong>-{{ fmtInt(r['Esquejes_a_Cancelar']) }}</strong></td>
                      <td><app-status-badge [label]="r['Severidad_SOP']" [status]="r['Severidad_SOP'] === 'Inminente' ? 'critical' : 'warning'" /></td>
                      <td class="apex-meta-cell">{{ r['Accion_Operativa'] }}</td>
                      <td class="apex-meta-cell">{{ r['Motivo_Gobernanza'] }}</td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="10" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                        {{ loadingCanc() ? 'Calculando cancelaciones S&OP...' : 'Sin cancelaciones para los filtros seleccionados.' }}
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="tot-row">
                    <td colspan="4"><strong>Total ({{ cancFiltrado().length }} lotes)</strong></td>
                    <td class="num"><strong>{{ fmtInt(cancTotales().confirmados) }}</strong></td>
                    <td class="num"><strong>{{ fmtInt(cancTotales().camas) }}</strong></td>
                    <td class="num" style="color: var(--ibcs-critical)"><strong>-{{ fmtInt(cancTotales().esquejes) }}</strong></td>
                    <td colspan="3"></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else {
        <div class="mva-flex">
          <app-ibcs-chart-wrapper
            title="Balance Neto S&OP (Ventana Congelada)"
            [subtitle]="'Extemporáneos: +' + fmtInt(concData()?.kpis?.ext_esq) + ' esq. (' + fmtInt(concData()?.kpis?.ext_cam) + ' camas) · Cancelaciones: -' + fmtInt(concData()?.kpis?.canc_esq) + ' esq. (' + fmtInt(concData()?.kpis?.canc_cam) + ' camas) · Neto: ' + fmtInt(concData()?.kpis?.net_esq) + ' esq.'"
            [options]="waterfallOpt()"
            [height]="175" />

          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;">
                <h3 class="card-title">Registro de Modificaciones en Ventana Congelada ({{ concFiltered().length }})</h3>
                <app-status-badge
                  [label]="(concData()?.kpis?.conflictos || 0) === 0 ? 'Blindaje Verificado: 0 conflictos' : 'Discrepancia: ' + concData()?.kpis?.conflictos + ' conflictos'"
                  [status]="(concData()?.kpis?.conflictos || 0) === 0 ? 'optimal' : 'critical'"
                  [dot]="true" />
              </div>
              <div class="head-tools">
                <input type="text" class="apex-filter-inp" [ngModel]="concQuery()" (ngModelChange)="concQuery.set($event)" placeholder="Filtrar variedad o semana..." />
                <select class="apex-select" [ngModel]="concTipo()" (ngModelChange)="concTipo.set($event)">
                  <option value="Todos">Todos</option>
                  <option value="Extemporáneo">Extemporáneo</option>
                  <option value="Cancelación">Cancelación</option>
                </select>
                <button type="button" class="apex-btn" (click)="descargarExcel('conciliacion')">Exportar Excel ERP</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Semana ISO</th><th>Flor</th><th>Color</th><th>Variedad</th><th>Movimiento S&amp;OP</th>
                    <th class="num">Esquejes</th><th class="num">Camas</th><th>Justificación S&amp;OP</th><th>Estado</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of concFiltered(); track r['Semana'] + '|' + r['Tipo'] + '|' + r['Variedad'] + '|' + $index) {
                    <tr>
                      <td><strong>{{ r['Semana'] }}</strong></td>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ normalizeColor(r['Color']) }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      <td><app-status-badge [label]="r['Tipo']" [status]="r['Tipo'] === 'Extemporáneo' ? 'optimal' : 'critical'" /></td>
                      <td class="num" [style.color]="r['Esquejes'] >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'"><strong>{{ fmtInt(r['Esquejes']) }}</strong></td>
                      <td class="num">{{ fmtInt(r['Camas']) }}</td>
                      <td class="apex-meta-cell">{{ r['Regla'] }}</td>
                      <td class="estado-cell">{{ r['Estado'] }}</td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="9" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                        Sin movimientos en conciliación neta para los filtros actuales.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="tot-row">
                    <td colspan="5"><strong>Balance Neto ({{ concFiltered().length }} mov.)</strong></td>
                    <td class="num" [style.color]="concTotales().esquejes >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'"><strong>{{ fmtInt(concTotales().esquejes) }}</strong></td>
                    <td class="num"><strong>{{ fmtInt(concTotales().camas) }}</strong></td>
                    <td colspan="2"></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      }

      @if (erpModalOpen()) {
        <div class="erp-modal-backdrop" (click)="erpModalOpen.set(false)">
          <div class="erp-modal" (click)="$event.stopPropagation()">
            <div class="erp-modal-head">
              <div>
                <h3 class="card-title">Previsualización Matriz Estándar ERP ({{ erpTipo() === 'extemporaneo' ? 'Extemporáneos' : 'Cancelaciones' }})</h3>
                <p class="card-sub" style="margin: 0;">Matriz continua de 24 semanas congeladas lista para descarga ERP</p>
              </div>
              <div class="head-tools">
                <button type="button" class="apex-btn primary" (click)="descargarExcel(erpTipo())">Confirmar y Descargar Excel</button>
                <button type="button" class="apex-btn" (click)="erpModalOpen.set(false)">Cerrar</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body" style="padding: 10px 14px;">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    @for (c of erpPreview()?.columns || []; track c) { <th>{{ c }}</th> }
                  </tr>
                </thead>
                <tbody>
                  @for (row of erpPreview()?.rows || []; track $index) {
                    <tr>
                      @for (c of erpPreview()?.columns || []; track c) {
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
        <p style="margin:0 0 10px;">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargarTodo()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Abastecimiento MVA...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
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
    .tab-tools {
      display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding-bottom: 4px;
      app-status-badge { margin-left: 4px; }
    }
    .estado-cell { color: var(--text-primary); font-size: 12px; font-weight: 600; }
    .mva-flex { display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0; }
    .full-card { padding: 10px 14px; flex: 1; min-height: 0; display: flex; flex-direction: column; }
    .scroll-body {
      flex: 1; min-height: 0; overflow: auto;
      border: 1px solid var(--border-subtle); border-radius: 8px;
      scrollbar-gutter: stable;
      thead th { position: sticky; top: 0; background: var(--bg-subtle); z-index: 2; }
      tfoot tr.tot-row td {
        position: sticky; bottom: 0; background: var(--bg-subtle); z-index: 2;
        border-top: 2px solid var(--apex-input);
        box-shadow: 0 -2px 6px rgba(15, 23, 42, 0.05);
        font-weight: 700;
      }
    }
    .compact-tbl { font-variant-numeric: tabular-nums lining-nums; }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; white-space: nowrap; }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .card-sub { margin: 2px 0 8px; font-size: 11.5px; color: var(--apex-muted-fg); }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .head-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .apex-select {
      height: var(--apex-ctrl-h);
      background: var(--bg-surface); border: 1px solid var(--apex-input); color: var(--text-primary);
      border-radius: 8px; padding: 0 8px; font-size: 12px;
    }
    .apex-btn.soft-primary {
      background: color-mix(in srgb, var(--tp-brand-primary) 12%, transparent);
      color: var(--tp-brand-primary);
      border-color: color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
      font-weight: 700;
      &:hover:not(:disabled) {
        background: color-mix(in srgb, var(--tp-brand-primary) 20%, transparent);
        border-color: var(--apex-primary);
      }
    }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
    .empty-prompt { flex: 1; display: flex; align-items: center; justify-content: center; color: var(--apex-muted-fg); font-size: 13px; border: 1px dashed var(--apex-border); border-radius: 8px; padding: 24px; }
    .erp-modal-backdrop {
      position: fixed; inset: 0; background: var(--modal-backdrop); z-index: 1000;
      display: flex; align-items: center; justify-content: center; padding: 20px;
    }
    .erp-modal {
      width: min(1220px, 95vw); height: 85vh; background: var(--apex-card); border: 1px solid var(--apex-border);
      border-radius: 12px; display: flex; flex-direction: column; overflow: hidden;
    }
    .erp-modal-head {
      padding: 12px 16px; border-bottom: 1px solid var(--apex-border);
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
    }
  `]
})
export class PedidoMvaComponent implements OnInit {
  private readonly api = inject(SopApiService);
  readonly data = signal<any>(null);
  readonly tab = signal<'mensual' | 'extemporaneo' | 'cancelacion' | 'conciliacion'>('mensual');
  readonly corteBase = signal('');
  readonly loadingMensual = signal(false);
  readonly loadingExt = signal(false);
  readonly loadingCanc = signal(false);
  readonly tabErr = signal<string | null>(null);

  readonly mensualData = signal<any>(null);
  readonly extData = signal<any>(null);
  readonly cancData = signal<any>(null);
  readonly concData = signal<any>(null);

  semInicioFirme = '';
  filtroFlorExt = 'Todas';
  filtroFlorCanc = 'Todas';
  preavisoSemanas = 4;

  readonly mensualQuery = signal('');
  readonly extQuery = signal('');
  readonly cancQuery = signal('');
  readonly concQuery = signal('');
  readonly concTipo = signal('Todos');

  readonly erpModalOpen = signal(false);
  readonly erpTipo = signal<'extemporaneo' | 'cancelacion'>('extemporaneo');
  readonly erpPreview = signal<any>(null);

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;

  readonly semanasInicioOpciones = computed(() => {
    const def = this.data()?.kpis?.ventana_congelada || '';
    const cols: string[] = this.mensualData()?.semanas_cols || [];
    const set = new Set<string>(def ? [def, ...cols] : cols);
    return Array.from(set);
  });

  readonly mensualFiltrado = computed(() => {
    const rows = this.mensualData()?.pivot || [];
    const q = this.mensualQuery().trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r: any) =>
      String(r['Variedad'] || '').toLowerCase().includes(q) ||
      String(r['Flor'] || '').toLowerCase().includes(q) ||
      String(r['Color'] || '').toLowerCase().includes(q)
    );
  });

  readonly mensualTotalesPorSem = computed(() => {
    const cols: string[] = this.mensualData()?.semanas_cols || [];
    const acc: Record<string, number> = { __total__: 0 };
    for (const sc of cols) acc[sc] = 0;
    for (const r of this.mensualFiltrado()) {
      for (const sc of cols) acc[sc] += Number(r[sc] || 0);
      acc['__total__'] += Number(r['Total'] || 0);
    }
    return acc;
  });

  readonly extFiltrado = computed(() => {
    const rows = this.extData()?.rows || [];
    const q = this.extQuery().trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r: any) =>
      String(r['Variedad'] || '').toLowerCase().includes(q) ||
      String(r['Semana_Pedido'] || '').toLowerCase().includes(q) ||
      String(r['Flor'] || '').toLowerCase().includes(q)
    );
  });

  readonly extTotales = computed(() => this.extFiltrado().reduce(
    (acc: any, r: any) => {
      acc.camas += Number(r['Camas_5200'] || 0);
      acc.esquejes += Number(r['Esquejes'] || 0);
      acc.deficit += Number(r['Deficit_Tallos'] || 0);
      return acc;
    },
    { camas: 0, esquejes: 0, deficit: 0 }
  ));

  readonly cancFiltrado = computed(() => {
    const rows = this.cancData()?.rows || [];
    const q = this.cancQuery().trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r: any) =>
      String(r['Variedad'] || '').toLowerCase().includes(q) ||
      String(r['Semana_Cancelacion'] || '').toLowerCase().includes(q) ||
      String(r['Flor'] || '').toLowerCase().includes(q)
    );
  });

  readonly cancTotales = computed(() => this.cancFiltrado().reduce(
    (acc: any, r: any) => {
      acc.confirmados += Number(r['Esquejes_Confirmados'] || 0);
      acc.camas += Number(r['Camas_a_Cancelar'] || 0);
      acc.esquejes += Number(r['Esquejes_a_Cancelar'] || 0);
      return acc;
    },
    { confirmados: 0, camas: 0, esquejes: 0 }
  ));

  readonly concTotales = computed(() => this.concFiltered().reduce(
    (acc: any, r: any) => {
      acc.esquejes += Number(r['Esquejes'] || 0);
      acc.camas += Number(r['Camas'] || 0);
      return acc;
    },
    { esquejes: 0, camas: 0 }
  ));

  readonly isNum = isNum;
  readonly normalizeColor = normalizeColorLabel;

  readonly concFiltered = computed(() => {
    const rows = this.concData()?.registros || [];
    const q = this.concQuery().trim().toLowerCase();
    const t = this.concTipo();
    return rows.filter((r: any) =>
      (t === 'Todos' || r['Tipo'] === t) &&
      (!q || String(r['Variedad'] || '').toLowerCase().includes(q) || String(r['Semana'] || '').toLowerCase().includes(q))
    );
  });

  readonly waterfallOpt = computed<EChartsOption>(() => {
    const k = this.concData()?.kpis;
    const dark = this.api.darkMode();
    this.api.palette();
    if (!k) return {};
    const { axisClr, gridClr, tpPrimary, tpDanger, tpSecondary, yAxisFormatCompact } = chartTheme(dark);
    const ext = Number(k.ext_esq || 0);
    const canc = -Number(k.canc_esq || 0);
    const net = Number(k.net_esq || 0);
    const maxPos = Math.max(ext, net, 0);
    const minNeg = Math.min(canc, net, 0);
    const yMax = Math.ceil((maxPos * 1.32) / 50000) * 50000 || 50000;
    const yMin = Math.floor((minNeg * 1.38) / 50000) * 50000 || -50000;
    const cancBase = canc < 0 ? Math.min(ext, Math.max(0, ext + canc)) : ext;
    const makeBar = (val: number, color: string) => ({
      value: val,
      itemStyle: { color, borderRadius: val >= 0 ? [4, 4, 0, 0] : [0, 0, 4, 4] },
      label: {
        show: true,
        position: val >= 0 ? ('top' as const) : ('bottom' as const),
        distance: 4,
        offset: [0, val >= 0 ? -2 : 2],
        fontSize: 10,
        fontWeight: 700,
        ...crispLabelPill(dark),
        formatter: () => fmtInt(val),
      },
    });
    return {
      tooltip: crispTooltip(dark, 'axis'),
      grid: { left: 52, right: 20, top: 34, bottom: 36 },
      xAxis: { type: 'category', data: ['Extemporáneos', 'Cancelaciones', 'Balance Neto'], axisLabel: { color: axisClr, fontSize: 11 } },
      yAxis: {
        type: 'value',
        min: yMin,
        max: yMax,
        axisLabel: { color: axisClr, fontSize: 10, formatter: yAxisFormatCompact },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        {
          name: '_base',
          type: 'bar',
          stack: 'wf',
          barWidth: 56,
          silent: true,
          tooltip: { show: false },
          itemStyle: { color: 'transparent', borderColor: 'transparent' },
          emphasis: { disabled: true },
          data: [0, cancBase, 0],
        },
        {
          name: 'Movimiento',
          type: 'bar',
          stack: 'wf',
          barWidth: 56,
          data: [
            makeBar(ext, tpPrimary),
            makeBar(canc, tpDanger),
            makeBar(net, tpSecondary),
          ],
        },
      ],
    };
  });

  readonly errorMsg = signal<string | null>(null);
  private readonly loadTodo$ = new Subject<string>();
  private readonly loadMensual$ = new Subject<void>();
  private readonly loadExt$ = new Subject<void>();
  private readonly loadCanc$ = new Subject<void>();

  constructor() {
    this.loadTodo$
      .pipe(
        switchMap((corte) => {
          this.errorMsg.set(null);
          return this.api.getPedidoMva(corte).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Abastecimiento MVA. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        if (!this.corteBase() && res?.kpis?.sem_siguiente) {
          this.corteBase.set(res.kpis.sem_siguiente);
        }
        this.mensualData.set(res?.mensual ?? null);
        this.extData.set(null);
        this.cancData.set(null);
        this.concData.set(res.conciliacion);
        this.semInicioFirme = res?.kpis?.ventana_congelada || '';
        if (!res?.mensual) {
          this.recalcularMensual();
        }
      });

    this.loadMensual$
      .pipe(
        switchMap(() => {
          this.tabErr.set(null);
          this.loadingMensual.set(true);
          return this.api.calcularPedidoMensual(this.corteBase(), this.semInicioFirme).pipe(
            catchError(() => {
              this.tabErr.set('No se pudo calcular el Pedido Mensual.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.loadingMensual.set(false);
        if (res) this.mensualData.set(res);
      });

    this.loadExt$
      .pipe(
        switchMap(() => {
          this.tabErr.set(null);
          this.loadingExt.set(true);
          return this.api.calcularPedidoExtemporaneo(this.corteBase(), this.filtroFlorExt).pipe(
            catchError(() => {
              this.tabErr.set('No se pudieron calcular los Pedidos Extemporáneos.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.loadingExt.set(false);
        if (res) {
          this.extData.set({ rows: res.rows, kpis: res.kpis });
          if (res.conciliacion) this.concData.set(res.conciliacion);
        }
      });

    this.loadCanc$
      .pipe(
        switchMap(() => {
          this.tabErr.set(null);
          this.loadingCanc.set(true);
          return this.api.calcularCancelaciones(this.corteBase(), this.filtroFlorCanc, this.preavisoSemanas).pipe(
            catchError(() => {
              this.tabErr.set('No se pudieron calcular las Cancelaciones S&OP.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        this.loadingCanc.set(false);
        if (res) {
          this.cancData.set({ rows: res.rows, kpis: res.kpis });
          if (res.conciliacion) this.concData.set(res.conciliacion);
        }
      });
  }

  ngOnInit(): void {
    this.cargarTodo();
  }

  cambiarCorte(c: string): void {
    this.corteBase.set(c);
    this.cargarTodo();
  }

  selectTab(t: 'mensual' | 'extemporaneo' | 'cancelacion' | 'conciliacion'): void {
    this.tab.set(t);
    if (t === 'extemporaneo' && !this.extData()) {
      this.calcularExtemporaneo();
    } else if (t === 'cancelacion' && !this.cancData()) {
      this.calcularCancelaciones();
    }
  }

  cargarTodo(): void {
    this.loadTodo$.next(this.corteBase());
  }

  recalcularMensual(): void {
    this.loadMensual$.next();
  }

  calcularExtemporaneo(): void {
    this.loadExt$.next();
  }

  calcularCancelaciones(): void {
    this.loadCanc$.next();
  }

  abrirErpPreview(tipo: 'extemporaneo' | 'cancelacion'): void {
    this.tabErr.set(null);
    this.erpTipo.set(tipo);
    this.api.getPedidoErpPreview(tipo, this.corteBase()).subscribe({
      next: (res) => {
        this.erpPreview.set(res);
        this.erpModalOpen.set(true);
      },
      error: (err) => this.tabErr.set(err?.error?.detail || 'No se pudo cargar la previsualización ERP.'),
    });
  }

  descargarExcel(tipo: 'mensual' | 'extemporaneo' | 'cancelacion' | 'conciliacion'): void {
    this.tabErr.set(null);
    this.api.exportarPedidoExcel(tipo, this.corteBase(), this.semInicioFirme).subscribe({
      next: (blob) => downloadBlob(blob, `Pedido_MVA_${tipo}_${this.corteBase()}.xlsx`),
      error: (err) => this.tabErr.set(err?.error?.detail || 'No se pudo descargar el archivo Excel ERP.'),
    });
  }
}

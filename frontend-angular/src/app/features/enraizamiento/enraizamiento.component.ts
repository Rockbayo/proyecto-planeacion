import { Component, ElementRef, OnInit, ViewChild, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { FormsModule } from '@angular/forms';
import { Subject, of, switchMap, tap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { fmtDec1, fmtInt, fmtPct } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';

@Component({
  selector: 'app-enraizamiento',
  standalone: true,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent],
  template: `
    @if (data(); as d) {
      <div class="apex-kpi-grid">
        @if (tab() === 'inventario' && planoData()?.['kpis_tab1']) {
          <app-kpi-card label="Programado (Plano)" [value]="fmtInt(planoData()!['kpis_tab1']['programado_plano']) + ' esq.'" [delta]="fmtInt(planoData()!['kpis_tab1']['total_bandejas']) + ' band.'" [subtitle]="fmtInt(planoData()!['kpis_tab1']['total_camas']) + ' camas estándar (5.200)'" icon="▦" accent="#64748b" status="optimal" />
          <app-kpi-card label="Cuarto Frío" [value]="fmtInt(planoData()!['kpis_tab1']['cuarto_frio']) + ' esq.'" delta="Stock Previo" subtitle="Existencias en frío" icon="❄" accent="#3b82f6" status="optimal" />
          <app-kpi-card label="Recepción Lunes" [value]="fmtInt(planoData()!['kpis_tab1']['recepcion_lunes']) + ' esq.'" delta="Despacho MVA" subtitle="Material recibido de propagación" icon="⇄" accent="#0ea5e9" status="optimal" />
          <app-kpi-card label="Saldo Disponible" [value]="(planoData()!['kpis_tab1']['saldo_disponible'] >= 0 ? '+ ' : '') + fmtInt(planoData()!['kpis_tab1']['saldo_disponible']) + ' esq.'" [delta]="planoData()!['kpis_tab1']['saldo_disponible'] === 0 ? 'En Balance' : (planoData()!['kpis_tab1']['saldo_disponible'] > 0 ? 'Superávit' : 'Faltante')" [subtitle]="'Cobertura: ' + fmtInt(planoData()!['kpis_tab1']['cobertura_pct']) + '% del plano'" icon="◈" [accent]="planoData()!['kpis_tab1']['saldo_disponible'] >= 0 ? '#10b981' : '#ef4444'" [status]="planoData()!['kpis_tab1']['saldo_disponible'] >= 0 ? 'optimal' : 'critical'" />
        } @else if (tab() === 'plano' && planoData()?.['kpis_tab2']) {
          <app-kpi-card label="Programa Semanal" [value]="fmtInt(planoData()!['kpis_tab2']['programa_semanal']) + ' esq.'" delta="Plano Oficial" [subtitle]="fmtInt(planoData()!['kpis_tab2']['num_lotes']) + ' lotes de variedad'" icon="▦" accent="#64748b" status="optimal" />
          <app-kpi-card label="Bandejas (112)" [value]="fmtInt(planoData()!['kpis_tab2']['total_bandejas']) + ' band.'" delta="112 alv/band" subtitle="Bandejas requeridas" icon="▤" accent="#3b82f6" status="optimal" />
          <app-kpi-card label="Camas Campo" [value]="fmtInt(planoData()!['kpis_tab2']['total_camas']) + ' camas'" delta="Std 5.200" subtitle="Superficie en W+3" icon="✿" accent="#10b981" status="optimal" />
          <app-kpi-card label="Capacidad y Cuadrilla" [value]="fmtInt(planoData()!['kpis_tab2']['operarios_fijos']) + ' operarios'" [delta]="fmtInt(planoData()!['kpis_tab2']['horas_requeridas']) + 'h req'" [subtitle]="'Jornada: ' + fmtInt(planoData()!['kpis_tab2']['horas_disponibles']) + 'h disp'" icon="◈" accent="#f59e0b" [status]="planoData()!['kpis_tab2']['horas_requeridas'] > planoData()!['kpis_tab2']['horas_disponibles'] ? 'warning' : 'optimal'" />
        } @else if (tab() === 'ejecutado' && planoData()?.['kpis_tab3']) {
          <app-kpi-card label="Meta Plano" [value]="fmtInt(planoData()!['kpis_tab3']['meta_plano']) + ' esq.'" [delta]="fmtInt(planoData()!['kpis_tab3']['bandejas_prog']) + ' band.'" subtitle="Programación teórica del plano" icon="▦" accent="#3b82f6" status="optimal" />
          <app-kpi-card label="Clavado" [value]="fmtInt(planoData()!['kpis_tab3']['clavado_real']) + ' esq.'" [delta]="fmtInt(planoData()!['kpis_tab3']['bandejas_real']) + ' band.'" [subtitle]="fmtInt(planoData()!['kpis_tab3']['camas_real']) + ' camas equivalentes'" icon="✿" [accent]="planoData()!['kpis_tab3']['clavado_real'] > 0 ? '#10b981' : '#ef4444'" [status]="planoData()!['kpis_tab3']['clavado_real'] > 0 ? 'optimal' : 'critical'" />
          <app-kpi-card label="Diferencia" [value]="(planoData()!['kpis_tab3']['diferencia'] >= 0 ? '+ ' : '') + fmtInt(planoData()!['kpis_tab3']['diferencia']) + ' esq.'" [delta]="planoData()!['kpis_tab3']['diferencia'] === 0 ? 'En Balance' : (planoData()!['kpis_tab3']['diferencia'] > 0 ? 'Superávit' : 'Déficit')" subtitle="Saldo frente a programación" icon="⇄" [accent]="planoData()!['kpis_tab3']['diferencia'] >= 0 ? '#10b981' : '#ef4444'" [status]="planoData()!['kpis_tab3']['diferencia'] >= 0 ? 'optimal' : 'critical'" />
          <app-kpi-card label="Cumplimiento" [value]="fmtInt(planoData()!['kpis_tab3']['cumplimiento_pct']) + '%'" [delta]="planoData()!['kpis_tab3']['cumplimiento_pct'] >= 99 ? 'Óptimo' : (planoData()!['kpis_tab3']['cumplimiento_pct'] >= 90 ? 'En Tolerancia' : 'Bajo Meta')" subtitle="Efectividad real de clavado" icon="◈" [accent]="planoData()!['kpis_tab3']['cumplimiento_pct'] >= 99 ? '#10b981' : '#f59e0b'" [status]="planoData()!['kpis_tab3']['cumplimiento_pct'] >= 99 ? 'optimal' : 'warning'" />
        } @else if (tab() === 'trasplante' && trasplanteData()?.['kpis_siembra'] && !trasplanteData()?.['error_siembra']) {
          <app-kpi-card label="Camas a Trasplantar" [value]="fmtInt(trasplanteData()['kpis_siembra']['total_camas']) + ' camas'" [delta]="'W+3 (' + trasplanteData()['semana_siembra'] + ')'" subtitle="Superficie efectiva de siembra" icon="✿" accent="#3b82f6" status="optimal" />
          <app-kpi-card label="Plántulas Listas" [value]="fmtInt(trasplanteData()['kpis_siembra']['total_plantas']) + ' plánt.'" [delta]="fmtInt(trasplanteData()['kpis_siembra']['total_bandejas']) + ' band.'" subtitle="112 plántulas / bandeja" icon="▤" accent="#10b981" status="optimal" />
          <app-kpi-card label="Bloques Destino" [value]="trasplanteData()['kpis_siembra']['bloques_asignados'] || '-'" delta="Campo Definitivo" subtitle="Naves y camas asignadas" icon="▦" accent="#64748b" status="optimal" />
          <app-kpi-card label="Cosecha Proyectada" [value]="trasplanteData()['semana_cosecha_label'] || '-'" [delta]="trasplanteData()['temporada_siembra'] || 'Regular'" subtitle="Pico estimado de producción" icon="◈" accent="#10b981" status="optimal" />
        } @else {
          <app-kpi-card label="Esquejes (Últimas 3 Sem)" [value]="fmtInt(d.kpis.esquejes_3w)" [delta]="fmtInt(d.kpis.camas_3w) + ' camas'" subtitle="en banco sin sembrar" icon="✿" accent="#10b981" status="optimal" />
          <app-kpi-card label="Cumplimiento Global" [value]="fmtInt(d.kpis.cumplimiento_global_pct) + '%'" subtitle="real vs programado" icon="⇄" accent="#3b82f6" status="optimal" />
          <app-kpi-card label="Programado Semana" [value]="fmtInt(totalEsquejesPlano())" [delta]="fmtInt(totalBandejasPlano()) + ' bandejas'" [subtitle]="'S' + semSel()" icon="▦" accent="#f59e0b" status="warning" />
          <app-kpi-card label="Lotes Registrados" [value]="fmtInt(d.kpis.total_registros)" subtitle="ejecución SQLite" icon="◈" accent="#a855f7" status="optimal" />
        }
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'inventario'" (click)="tab.set('inventario')">Recepción e Inventario</button>
          <button type="button" [class.active]="tab() === 'plano'" (click)="tab.set('plano')">Plano Operativo Semanal</button>
          <button type="button" [class.active]="tab() === 'ejecutado'" (click)="tab.set('ejecutado')">Ejecutado Real</button>
          <button type="button" [class.active]="tab() === 'trasplante'" (click)="abrirTrasplante()">Trasplante a Campo (W+3)</button>
          <button type="button" [class.active]="tab() === 'historico'" (click)="abrirHistorico()">Histórico y Trazabilidad</button>
        </div>
        @if (planoData(); as pd) {
          <div class="tab-tools">
            <select class="apex-select" [ngModel]="semSel()" (ngModelChange)="cambiarSemana($event)">
              @for (s of pd.semanas_disponibles || []; track s['Semana_Enraizamiento']) {
                <option [value]="s['Semana_Enraizamiento']">{{ s['Semana_Enraizamiento_Label'] }}</option>
              }
            </select>
            <app-status-badge [label]="'Siembra ' + pd.semana_siembra + ' · Cosecha ' + pd.semana_cosecha" status="sealed" [dot]="true" />
          </div>
        }
      </div>

      @if (tab() === 'inventario') {
        <div class="enr-card-flex">
          <div class="apex-card full-card">
            <div class="cat-head">
              <div>
                <h3 class="card-title">Control de Recepción y Cuarto Frío (S{{ semSel() }})</h3>
                <p class="card-sub">Existencias en frío, material recibido y bajas sanitarias</p>
              </div>
              <div class="head-tools">
                @if (msg()) { <app-status-badge [label]="msg()" status="optimal" [dot]="true" /> }
                <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / flor..." [ngModel]="invQuery()" (ngModelChange)="invQuery.set($event)" />
                <button type="button" class="apex-btn" [class.primary]="invEditMode()" (click)="invEditMode.set(!invEditMode())">
                  {{ invEditMode() ? 'Bloquear Edición' : 'Habilitar Edición' }}
                </button>
                @if (invEditMode()) {
                  <button type="button" class="apex-btn" [disabled]="saving()" (click)="cargarPlano(semSel(), true, false)">Recargar del Plano</button>
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarInventario()">
                    {{ saving() ? 'Guardando...' : 'Guardar Recepción' }}
                  </button>
                }
                <button type="button" class="apex-btn" (click)="exportCsv(invEdit(), 'Inventario_Recepcion_' + semSel())">Exportar CSV</button>
              </div>
            </div>
            @if (compensacionActiva() > 0) {
              <div class="sop-alert-bar">Compensación Automática Activa: se ajustaron {{ fmtInt(compensacionActiva()) }} esquejes en módulos de camas completas (5.200) respetando Flor y Color.</div>
            }
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Prog. Plano</th>
                    <th class="num">Stock Frío</th><th class="num">Recibido</th><th class="num">Bajas</th>
                    <th class="num">Total Disp.</th><th class="num">Diferencia</th><th class="num">Compens.</th><th class="num">Reprog. +1W</th><th>Estado</th><th>Observaciones</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of invFiltrado(); track $index) {
                    <tr>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ r['Color'] || '-' }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      <td class="num">{{ fmtInt(r['Esquejes_Requeridos']) }}</td>
                      @if (invEditMode()) {
                        <td class="num"><input type="number" class="apex-cell-input num-inp" [class.apex-zero]="!(+r['Stock_Cuarto_Frio'])" [(ngModel)]="r['Stock_Cuarto_Frio']" /></td>
                        <td class="num"><input type="number" class="apex-cell-input num-inp" [class.apex-zero]="!(+r['Esquejes_Recepcion'])" [(ngModel)]="r['Esquejes_Recepcion']" /></td>
                        <td class="num"><input type="number" class="apex-cell-input num-inp" [class.apex-zero]="!(+r['Bajas_Descartes'])" [(ngModel)]="r['Bajas_Descartes']" /></td>
                      } @else {
                        <td class="num" [class.apex-zero]="!(+r['Stock_Cuarto_Frio'])">{{ fmtInt(r['Stock_Cuarto_Frio']) }}</td>
                        <td class="num" [class.apex-zero]="!(+r['Esquejes_Recepcion'])">{{ fmtInt(r['Esquejes_Recepcion']) }}</td>
                        <td class="num" [class.apex-zero]="!(+r['Bajas_Descartes'])">{{ fmtInt(r['Bajas_Descartes']) }}</td>
                      }
                      <td class="num">{{ fmtInt((+r['Stock_Cuarto_Frio'] || 0) + (+r['Esquejes_Recepcion'] || 0) - (+r['Bajas_Descartes'] || 0)) }}</td>
                      <td class="num" [class.apex-zero]="!(r['Diferencia_Saldo'])" [style.color]="(r['Diferencia_Saldo'] || 0) > 0 ? 'var(--ibcs-optimal)' : ((r['Diferencia_Saldo'] || 0) < 0 ? 'var(--ibcs-critical)' : '')">
                        {{ fmtInt(r['Diferencia_Saldo']) }}
                      </td>
                      <td class="num" [class.apex-zero]="!(r['Compensacion_Volumen'])">{{ fmtInt(r['Compensacion_Volumen']) }}</td>
                      <td class="num" [class.apex-zero]="!(r['Reprogramado_Siguiente_Semana'])">{{ fmtInt(r['Reprogramado_Siguiente_Semana']) }}</td>
                      <td><app-status-badge [title]="r['Estado_Disponibilidad'] || ''" [label]="shortEstado(r['Estado_Disponibilidad'])" [status]="(r['Diferencia_Saldo'] || 0) >= 0 && !(r['Reprogramado_Siguiente_Semana'] > 0) ? 'optimal' : 'warning'" /></td>
                      @if (invEditMode()) {
                        <td><input type="text" class="apex-cell-input txt-inp" placeholder="Nota..." [(ngModel)]="r['Observaciones']" /></td>
                      } @else {
                        <td class="apex-meta-cell" [class.apex-zero]="!r['Observaciones']">{{ r['Observaciones'] || '-' }}</td>
                      }
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                    <td colspan="3"><strong>Total ({{ invEdit().length }} var.)</strong></td>
                    <td class="num">{{ fmtInt(invTotales().req) }}</td>
                    <td class="num">{{ fmtInt(invTotales().cf) }}</td>
                    <td class="num">{{ fmtInt(invTotales().rec) }}</td>
                    <td class="num">{{ fmtInt(invTotales().bajas) }}</td>
                    <td class="num">{{ fmtInt(invTotales().disp) }}</td>
                    <td class="num">{{ fmtInt(invTotales().dif) }}</td>
                    <td class="num">{{ fmtInt(invTotales().comp) }}</td>
                    <td class="num">{{ fmtInt(invTotales().reprog) }}</td>
                    <td colspan="2"></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'plano') {
        <div class="enr-card-flex">
          <div class="apex-card" style="padding: 10px 14px;">
            <div class="cat-head">
              <div>
                <h3 class="card-title">Resumen Diario de Mano de Obra y Bandejas (S{{ semSel() }})</h3>
                <p class="card-sub" style="margin-bottom: 4px;">Nivelación autónoma S&amp;OP por jornada diaria</p>
              </div>
              <div class="head-tools">
                <button type="button" class="apex-btn" (click)="showCuadrilla.set(!showCuadrilla())">{{ showCuadrilla() ? 'Ocultar Cuadrilla &amp; S&amp;OP' : 'Configurar Cuadrilla &amp; S&amp;OP' }}</button>
                <button type="button" class="apex-btn" (click)="exportCsv(planoDetalladoFiltrado(), 'Plano_Enraizamiento_' + semSel())">Exportar Excel/CSV</button>
                <button type="button" class="apex-btn primary" [disabled]="pdfLoading()" (click)="abrirVistaPreviaPdf('enraizamiento')">
                  {{ pdfLoading() ? 'Generando PDF...' : 'Vista Previa / PDF' }}
                </button>
              </div>
            </div>
            @if (showCuadrilla()) {
              <div class="cfg-strip">
                <label>Op. Fijos <input type="number" class="num-inp sm" [(ngModel)]="opFijos" min="1" /></label>
                <label>Refuerzo <input type="number" class="num-inp sm" [(ngModel)]="opRefuerzo" min="0" /></label>
                <label>Aprendiz. <input type="number" class="num-inp sm" [(ngModel)]="opAprendizaje" min="0" /></label>
                <label>Rend. Fijo <input type="number" class="num-inp sm" [(ngModel)]="rendFijo" min="100" /></label>
                <label>Modo
                  <select class="apex-select" [(ngModel)]="modoPlan">
                    <option value="Normal (Según Plan Semanal)">Normal (Según Plan)</option>
                    <option value="Adelantar Producción">Adelantar Producción</option>
                    <option value="Descongestionar Pico">Descongestionar Pico</option>
                  </select>
                </label>
                <label>Base
                  <select class="apex-select" [(ngModel)]="baseCapacidad">
                    <option value="bloque">Bloque</option>
                    <option value="finca">Finca</option>
                  </select>
                </label>
                <button type="button" class="apex-btn primary" (click)="cargarPlano(semSel())">Recalcular Plano</button>
              </div>
            }
            @if ((planoData()?.kpis_plano?.lotes_adelantados_sop || 0) > 0 || (planoData()?.kpis_plano?.lotes_pospuestos_sop || 0) > 0 || (planoData()?.kpis_plano?.lotes_freno_inminente || 0) > 0) {
              <div class="sop-alert-bar">
                Motor Autónomo S&amp;OP: {{ fmtInt(planoData()?.kpis_plano?.lotes_adelantados_sop) }} lotes adelantados ({{ fmtInt(planoData()?.kpis_plano?.tallos_rescatados_deficit) }} tallos rescatados) · {{ fmtInt(planoData()?.kpis_plano?.lotes_pospuestos_sop) }} pospuestos ({{ fmtInt(planoData()?.kpis_plano?.tallos_descongestionados) }} descongestionados) · {{ fmtInt(planoData()?.kpis_plano?.lotes_freno_inminente) }} freno inminente.
              </div>
            }
            <div class="apex-table-wrap">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr><th>Día</th><th class="num">Esquejes</th><th class="num">Bandejas (112)</th><th class="num">% Sem</th><th class="num">Op. Req.</th><th class="num">Op. Asig.</th><th>Estado</th></tr>
                </thead>
                <tbody>
                  @for (r of planoData()?.resumen_diario || []; track $index) {
                    <tr>
                      <td><strong>{{ r['Día'] }}</strong></td>
                      <td class="num">{{ fmtInt(r['Esquejes']) }}</td>
                      <td class="num">{{ fmtInt(r['Bandejas (112)']) }}</td>
                      <td class="num">{{ fmtInt(r['% Semana']) }}%</td>
                      <td class="num">{{ fmtInt(r['Operarios Requeridos']) }}</td>
                      <td class="num">{{ fmtInt(r['Operarios Asignados']) }}</td>
                      <td><app-status-badge [label]="r['Estado'] || 'OK'" [status]="(r['Balance Operarios'] || 0) >= 0 ? 'optimal' : 'warning'" /></td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>

          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <h3 class="card-title">Plano Detallado por Variedad y Bloque ({{ planoDetalladoFiltrado().length }} lotes)</h3>
              <div class="head-tools">
                <select class="apex-select" [ngModel]="filtroFlorP2()" (ngModelChange)="filtroFlorP2.set($event)">
                  <option value="">Todas las flores</option>
                  @for (fl of floresPlano(); track fl) { <option [value]="fl">{{ fl }}</option> }
                </select>
                <select class="apex-select" [ngModel]="filtroDiaP2()" (ngModelChange)="filtroDiaP2.set($event)">
                  <option value="">Todos los días</option>
                  @for (d of diasPlano(); track d) { <option [value]="d">{{ d }}</option> }
                </select>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr><th>Flor</th><th>Color</th><th>Variedad</th><th>Bloque</th><th>Día</th><th class="num">Esquejes</th><th class="num">Bandejas</th><th class="num">Camas</th><th class="num">Tallos Esp.</th><th>Decisión S&amp;OP</th><th>Verificación</th></tr>
                </thead>
                <tbody>
                  @for (p of planoDetalladoFiltrado(); track $index) {
                    <tr>
                      <td>{{ p['Flor'] }}</td>
                      <td>{{ p['Color'] }}</td>
                      <td><strong>{{ p['Variedad'] }}</strong></td>
                      <td>{{ p['Bloque_Destino'] }}</td>
                      <td>{{ p['Dia_Programado'] || p['Dia_Tentativo'] }}</td>
                      <td class="num">{{ fmtInt(p['Esquejes']) }}</td>
                      <td class="num">{{ fmtInt(p['Bandejas_112']) }}</td>
                      <td class="num">{{ fmtInt(p['Camas_Campo']) }}</td>
                      <td class="num">{{ fmtInt(p['Tallos_Esperados']) }}</td>
                      <td>{{ p['Decision_SOP'] || p['Accion_SOP'] || 'Estándar' }}</td>
                      <td>{{ p['Verificacion_S_OP'] || p['Estado_Verificacion'] || '-' }}</td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                    <td colspan="5"><strong>Total ({{ planoDetalladoFiltrado().length }} lotes)</strong></td>
                    <td class="num">{{ fmtInt(planoTotales().esq) }}</td>
                    <td class="num">{{ fmtInt(planoTotales().band) }}</td>
                    <td class="num">{{ fmtDec1(planoTotales().camas) }}</td>
                    <td class="num">{{ fmtInt(planoTotales().tallos) }}</td>
                    <td colspan="2"></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'ejecutado') {
        <div class="enr-card-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Planilla de Ejecución Real (S{{ semSel() }})</h3>
                <p class="card-sub" style="margin-bottom: 0;">Registro manual de esquejes clavados en propagación</p>
              </div>
              <div class="head-tools">
                @if (msg()) { <app-status-badge [label]="msg()" status="optimal" [dot]="true" /> }
                <button type="button" class="apex-btn" [class.primary]="ejecEditMode()" (click)="ejecEditMode.set(!ejecEditMode())">
                  {{ ejecEditMode() ? 'Bloquear Edición' : 'Habilitar Edición' }}
                </button>
                @if (ejecEditMode()) {
                  <button type="button" class="apex-btn" (click)="showAddExtra.set(!showAddExtra())">+ Variedad Extra</button>
                  <button type="button" class="apex-btn" [disabled]="saving()" (click)="cargarPlano(semSel(), false, true)">Recargar Plano</button>
                  <button type="button" class="apex-btn" [disabled]="saving()" (click)="guardarEjecucion()">Guardar Ejecución</button>
                }
                <button type="button" class="apex-btn" (click)="exportCsv(ejecEdit(), 'Ejecucion_Real_' + semSel())">Exportar CSV</button>
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="aprobarEjecucion()">Aprobar y Descontar</button>
              </div>
            </div>
            @if (ejecEditMode() && showAddExtra()) {
              <div class="cfg-strip">
                <label>Variedad
                  <select class="apex-select" [(ngModel)]="extraVar">
                    @for (v of planoData()?.catalogo_variedades || []; track v['Variedad']) {
                      <option [value]="v['Variedad']">{{ v['Variedad'] }} ({{ v['Flor'] }})</option>
                    }
                  </select>
                </label>
                <label>Día
                  <select class="apex-select" [(ngModel)]="extraDia">
                    @for (d of ['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado']; track d) { <option [value]="d">{{ d }}</option> }
                  </select>
                </label>
                <label>Esquejes <input type="number" class="num-inp" [(ngModel)]="extraEsquejes" min="1" /></label>
                <button type="button" class="apex-btn primary" (click)="agregarVariedadExtra()">Agregar a la Planilla</button>
              </div>
            }
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Día</th><th>Flor</th><th>Variedad</th><th>Bloque</th>
                    <th class="num">Band. Prog.</th><th class="num">Esq. Prog.</th>
                    <th class="num">Band. Reales</th><th class="num">Esq. Reales</th><th>Estado</th>
                  </tr>
                </thead>
                <tbody>
                  @for (e of ejecEdit(); track $index) {
                    <tr>
                      <td class="apex-meta-cell">{{ e['Dia_Clavado'] || '-' }}</td>
                      <td class="apex-meta-cell">{{ e['Flor'] }}</td>
                      <td><strong>{{ e['Variedad'] }}</strong></td>
                      <td class="apex-meta-cell">{{ e['Bloque_Destino'] || '-' }}</td>
                      <td class="num" [class.apex-zero]="!(e['Bandejas_Programadas'])">{{ fmtInt(e['Bandejas_Programadas']) }}</td>
                      <td class="num" [class.apex-zero]="!(e['Esquejes_Programados'])">{{ fmtInt(e['Esquejes_Programados']) }}</td>
                      <td class="num" [class.apex-zero]="!(e['Bandejas_Reales'])">{{ fmtInt(e['Bandejas_Reales']) }}</td>
                      @if (ejecEditMode()) {
                        <td class="num"><input type="number" class="apex-cell-input num-inp" [class.apex-zero]="!(+e['Esquejes_Reales'])" [(ngModel)]="e['Esquejes_Reales']" (ngModelChange)="onEsquejesRealChange(e, $event)" /></td>
                      } @else {
                        <td class="num" [class.apex-zero]="!(+e['Esquejes_Reales'])">{{ fmtInt(e['Esquejes_Reales']) }}</td>
                      }
                      <td><app-status-badge [label]="e['Estado'] || 'Pendiente'" [status]="e['Estado'] === 'Aprobado' ? 'optimal' : 'warning'" /></td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                    <td colspan="4"><strong>Total ({{ ejecEdit().length }} lotes)</strong></td>
                    <td class="num">{{ fmtInt(ejecTotales().bandProg) }}</td>
                    <td class="num">{{ fmtInt(ejecTotales().esqProg) }}</td>
                    <td class="num">{{ fmtInt(ejecTotales().bandReal) }}</td>
                    <td class="num">{{ fmtInt(ejecTotales().esqReal) }}</td>
                    <td></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'trasplante') {
        <div class="enr-card-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Plano Operativo de Siembra &amp; Liberación de Camas (W+3 · S{{ trasplanteData()?.semana_siembra || '' }})</h3>
                <p class="card-sub" style="margin-bottom: 0;">Balance de camas liberadas vs trasplante programado desde enraizamiento</p>
              </div>
              <div class="head-tools">
                @if (!trasplanteData()?.['error_siembra']) {
                  <select class="apex-select" [ngModel]="filtroFlorS()" (ngModelChange)="filtroFlorS.set($event)">
                    <option value="">Todas las flores</option>
                    @for (fl of floresSiembra(); track fl) { <option [value]="fl">{{ fl }}</option> }
                  </select>
                  <select class="apex-select" [ngModel]="filtroDiaS()" (ngModelChange)="filtroDiaS.set($event)">
                    <option value="">Todos los días</option>
                    @for (d of diasSiembra(); track d) { <option [value]="d">{{ d }}</option> }
                  </select>
                  <button type="button" class="apex-btn" (click)="exportCsv(siembraFiltrada(), 'Plano_Siembra_' + (trasplanteData()?.semana_siembra || ''))">Exportar Excel/CSV</button>
                }
                <button type="button" class="apex-btn primary" [disabled]="pdfLoading()" (click)="abrirVistaPreviaPdf('siembra')">
                  {{ pdfLoading() ? 'Generando PDF...' : 'Vista Previa / Plano Siembra PDF' }}
                </button>
              </div>
            </div>
            @if (trasplanteData()?.['error_siembra']) {
              <div class="sop-alert-bar" style="margin-bottom: 8px;">
                Entrega y Plano de Siembra a Campo — Semana {{ trasplanteData()?.semana_siembra }} (W+3): Confirma y guarda las bandejas clavadas en la pestaña 3. Ejecutado Real para habilitar la hoja de ruta de trasplante y descarga PDF/Excel.
              </div>
            }
            <div class="apex-table-wrap scroll-body">
              @if (!trasplanteData()?.['error_siembra'] && siembraFiltrada().length > 0) {
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Día</th><th>Bloque</th><th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Bandejas</th><th class="num">Plántulas</th><th class="num">Camas</th><th>Enraiz.</th><th>Cosecha</th></tr>
                  </thead>
                  <tbody>
                    @for (s of siembraFiltrada(); track $index) {
                      <tr>
                        <td>{{ s['Dia_Programado'] || s['Dia_Tentativo'] || '-' }}</td>
                        <td><strong>{{ s['Bloque_Destino'] || '-' }}</strong></td>
                        <td>{{ s['Flor'] }}</td>
                        <td>{{ s['Color'] || '-' }}</td>
                        <td><strong>{{ s['Variedad'] }}</strong></td>
                        <td class="num">{{ fmtInt(s['Bandejas_112']) }}</td>
                        <td class="num">{{ fmtInt(s['Plantas_Sembradas'] || s['Esquejes']) }}</td>
                        <td class="num">{{ fmtInt(s['Camas_Campo']) }}</td>
                        <td>S{{ (s['Semana_Enraizamiento'] || '').slice(-4) }}</td>
                        <td>S{{ (s['Semana_Cosecha'] || '').slice(-4) }}</td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                      <td colspan="5"><strong>Total ({{ siembraFiltrada().length }} lotes)</strong></td>
                      <td class="num">{{ fmtInt(siembraTotales().band) }}</td>
                      <td class="num">{{ fmtInt(siembraTotales().plantas) }}</td>
                      <td class="num">{{ fmtDec1(siembraTotales().camas) }}</td>
                      <td colspan="2"></td>
                    </tr>
                  </tfoot>
                </table>
              } @else {
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr>
                      <th>Semana Siembra</th><th class="num">Camas Liberadas (7d)</th><th class="num">Camas Liberadas (3d)</th>
                      <th class="num">Ganancia 3d</th><th class="num">Camas Requeridas</th><th class="num">Balance Disponibilidad</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (t of trasplanteData()?.liberacion_camas || []; track $index) {
                      <tr>
                        <td><strong>{{ t['Semana_Siembra_Label'] || t['Semana_Siembra'] }}</strong></td>
                        <td class="num">{{ fmtInt(t['Camas_Liberadas_7d']) }}</td>
                        <td class="num">{{ fmtInt(t['Camas_Liberadas_3d']) }}</td>
                        <td class="num">{{ fmtInt(t['Ganancia_Camas_Anticipadas']) }}</td>
                        <td class="num">{{ fmtInt(t['Camas_Requeridas_Semana']) }}</td>
                        <td class="num" [style.color]="(t['Balance_Disponibilidad_3d'] || 0) >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                          <strong>{{ fmtInt(t['Balance_Disponibilidad_3d']) }}</strong>
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              }
            </div>
          </div>
        </div>
      } @else {
        <div class="enr-card-flex">
          <app-ibcs-chart-wrapper title="Ejecución Semanal de Enraizamiento (Programado vs Real)" subtitle="Últimas 12 semanas registradas" [options]="chartOpt()" [height]="195" />

          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <h3 class="card-title">Histórico de Lotes ({{ histFiltered().length }} registros)</h3>
              <div class="head-tools">
                <select class="apex-select" [ngModel]="histTipo()" (ngModelChange)="cambiarTipoHist($event)">
                  <option value="Cierres Semanales Consolidados (Aprobados)">Cierres Consolidados</option>
                  <option value="Ejecución Real de Clavado (Día a Día)">Ejecución Real (Día a Día)</option>
                  <option value="Control de Inventario y Recepciones Cuarto Frío">Inventario Cuarto Frío</option>
                </select>
                <select class="apex-select" [ngModel]="histSem()" (ngModelChange)="histSem.set($event)">
                  <option value="">Todas las semanas</option>
                  @for (s of histData()?.semanas || []; track s) { <option [value]="s">S{{ s }}</option> }
                </select>
                <select class="apex-select" [ngModel]="histVar()" (ngModelChange)="histVar.set($event)">
                  <option value="">Todas las variedades</option>
                  @for (v of histData()?.variedades || []; track v) { <option [value]="v">{{ v }}</option> }
                </select>
                <button type="button" class="apex-btn" (click)="exportCsv(histFiltered(), 'Historico_Enraizamiento')">Exportar Excel/CSV</button>
                <button type="button" class="apex-btn" [class.primary]="histEditMode()" (click)="histEditMode.set(!histEditMode())">
                  {{ histEditMode() ? 'Cancelar Corrección' : 'Modo Corrección' }}
                </button>
                @if (histEditMode() && histSem()) {
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarCorreccionHist()">Guardar Corrección</button>
                }
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    @for (col of histCols(); track col) { <th>{{ col }}</th> }
                  </tr>
                </thead>
                <tbody>
                  @for (r of histFiltered(); track $index) {
                    <tr>
                      @for (col of histCols(); track col) {
                        <td>
                          @if (histEditMode() && histSem() && (col === 'Bandejas_Reales' || col === 'Stock_Cuarto_Frio' || col === 'Esquejes_Recepcion' || col === 'Bajas_Descartes')) {
                            <input type="number" class="apex-cell-input num-inp sm" [(ngModel)]="r[col]" />
                          } @else {
                            {{ r[col] }}
                          }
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
      @if (pdfModalOpen()) {
        <div class="pdf-modal-backdrop" (click)="cerrarPdfVisor()">
          <div class="pdf-modal" (click)="$event.stopPropagation()">
            <div class="pdf-modal-head">
              <div>
                <h3 class="card-title">Vista Previa del Documento PDF</h3>
                <p class="card-sub" style="margin: 0;">{{ pdfTitle() }} — Visualiza antes de imprimir o descargar</p>
              </div>
              <div class="head-tools">
                <button type="button" class="apex-btn" (click)="imprimirPdfVisor()">Imprimir</button>
                <button type="button" class="apex-btn primary" (click)="confirmarDescargaPdf()">Confirmar y Descargar PDF</button>
                <button type="button" class="apex-btn" (click)="cerrarPdfVisor()">Cerrar</button>
              </div>
            </div>
            @if (pdfSafeUrl(); as safeUrl) {
              <iframe #pdfFrame class="pdf-frame" [src]="safeUrl" title="Vista Previa PDF"></iframe>
            }
          </div>
        </div>
      }
    } @else {
      <div class="apex-card loading-box">Cargando Enraizamiento &amp; Propagación...</div>
    }
  `,
  styles: [`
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
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .enr-card-flex {
      display: flex; flex-direction: column; gap: 10px;
      flex: 1; min-height: 0;
    }
    .full-card { padding: 10px 14px; flex: 1; min-height: 0; display: flex; flex-direction: column; }
    .scroll-body {
      flex: 1; min-height: 0; overflow-y: auto;
      thead th { position: sticky; top: 0; background: var(--apex-card); z-index: 2; }
    }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .card-sub { margin: 2px 0 8px; font-size: 11.5px; color: var(--apex-muted-fg); }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .head-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .apex-select {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 6px; padding: 4px 8px; font-size: 12px;
    }
    .num-inp { width: 82px; text-align: right; }
    .num-inp.sm { width: 64px; }
    .txt-inp { width: 140px; font-size: 11.5px; }
    .cfg-strip {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      padding: 8px 10px; margin: 6px 0; border-radius: 8px;
      background: rgba(15, 23, 42, 0.45); border: 1px solid var(--apex-border); font-size: 11.5px;
      label { display: flex; align-items: center; gap: 6px; color: var(--apex-muted-fg); }
    }
    .sop-alert-bar {
      padding: 6px 10px; margin-bottom: 6px; border-radius: 6px; font-size: 12px;
      background: rgba(59, 130, 246, 0.14); border: 1px solid rgba(59, 130, 246, 0.35); color: #bfdbfe;
    }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
    .pdf-modal-backdrop {
      position: fixed; inset: 0; background: rgba(2, 6, 23, 0.78); z-index: 1000;
      display: flex; align-items: center; justify-content: center; padding: 20px;
    }
    .pdf-modal {
      width: min(1160px, 94vw); height: 88vh; background: var(--apex-card); border: 1px solid var(--apex-border);
      border-radius: 12px; display: flex; flex-direction: column; overflow: hidden; box-shadow: 0 24px 64px rgba(0, 0, 0, 0.5);
    }
    .pdf-modal-head {
      padding: 12px 16px; border-bottom: 1px solid var(--apex-border);
      display: flex; justify-content: space-between; align-items: center; gap: 12px;
    }
    .pdf-frame { flex: 1; width: 100%; border: 0; background: #1e293b; }
  `]
})
export class EnraizamientoComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly sanitizer = inject(DomSanitizer);
  @ViewChild('pdfFrame') pdfFrameRef?: ElementRef<HTMLIFrameElement>;
  readonly data = signal<any>(null);
  readonly tab = signal<'inventario' | 'plano' | 'ejecutado' | 'trasplante' | 'historico'>('inventario');
  readonly planoData = signal<any>(null);
  readonly trasplanteData = signal<any>(null);
  readonly semSel = signal('');
  readonly invEdit = signal<any[]>([]);
  readonly ejecEdit = signal<any[]>([]);
  readonly msg = signal('');
  readonly saving = signal(false);
  readonly invEditMode = signal(false);
  readonly ejecEditMode = signal(false);
  readonly invQuery = signal('');

  readonly invFiltrado = computed(() => {
    const q = this.invQuery().trim().toLowerCase();
    return this.invEdit().filter((r: any) => {
      if (!q) return true;
      return (
        String(r['Variedad'] || '').toLowerCase().includes(q) ||
        String(r['Flor'] || '').toLowerCase().includes(q) ||
        String(r['Color'] || '').toLowerCase().includes(q)
      );
    });
  });

  shortEstado(estado: string): string {
    const e = String(estado || '').trim();
    if (!e) return 'Pendiente';
    if (e.startsWith('Remanente')) return 'Remanente';
    if (e.startsWith('Reprog')) return 'Reprogramar';
    if (e.startsWith('Excedente')) return 'Excedente';
    if (e.startsWith('En Tolerancia')) return 'En tolerancia';
    return e.length > 18 ? e.slice(0, 16) + '…' : e;
  }
  readonly pdfLoading = signal(false);
  readonly pdfModalOpen = signal(false);
  readonly pdfTitle = signal('');
  readonly pdfSafeUrl = signal<SafeResourceUrl | null>(null);
  private pdfBlobUrl = '';
  private pdfFilename = 'Plano.pdf';

  readonly showCuadrilla = signal(false);
  opFijos = 4;
  opRefuerzo = 0;
  opAprendizaje = 0;
  rendFijo = 2500;
  modoPlan = 'Normal (Según Plan Semanal)';
  baseCapacidad = 'bloque';
  readonly filtroFlorP2 = signal('');
  readonly filtroDiaP2 = signal('');

  readonly showAddExtra = signal(false);
  extraVar = '';
  extraDia = 'Lunes';
  extraEsquejes = 5200;

  readonly filtroFlorS = signal('');
  readonly filtroDiaS = signal('');

  readonly histData = signal<any>(null);
  readonly histTipo = signal('Cierres Semanales Consolidados (Aprobados)');
  readonly histSem = signal('');
  readonly histVar = signal('');
  readonly histEditMode = signal(false);

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly compensacionActiva = computed(() => {
    const rows = this.invEdit();
    return Math.floor(rows.reduce((s: number, r: any) => s + Math.abs(Number(r['Compensacion_Volumen'] || 0)), 0) / 2);
  });

  readonly floresPlano = computed(() => {
    const rows = this.planoData()?.plano_detallado || [];
    return Array.from(new Set(rows.map((r: any) => String(r['Flor'] || '')).filter(Boolean))).sort();
  });

  readonly diasPlano = computed(() => {
    const rows = this.planoData()?.plano_detallado || [];
    return Array.from(new Set(rows.map((r: any) => String(r['Dia_Programado'] || r['Dia_Tentativo'] || '')).filter(Boolean)));
  });

  readonly planoDetalladoFiltrado = computed(() => {
    const rows = this.planoData()?.plano_detallado || [];
    const fl = this.filtroFlorP2();
    const d = this.filtroDiaP2();
    return rows.filter((r: any) => (!fl || r['Flor'] === fl) && (!d || (r['Dia_Programado'] || r['Dia_Tentativo']) === d));
  });

  readonly floresSiembra = computed(() => {
    const rows = this.trasplanteData()?.plano_siembra || [];
    return Array.from(new Set(rows.map((r: any) => String(r['Flor'] || '')).filter(Boolean))).sort();
  });

  readonly diasSiembra = computed(() => {
    const rows = this.trasplanteData()?.plano_siembra || [];
    return Array.from(new Set(rows.map((r: any) => String(r['Dia_Programado'] || r['Dia_Tentativo'] || '')).filter(Boolean)));
  });

  readonly siembraFiltrada = computed(() => {
    const rows = this.trasplanteData()?.plano_siembra || [];
    const fl = this.filtroFlorS();
    const d = this.filtroDiaS();
    return rows.filter((r: any) => (!fl || r['Flor'] === fl) && (!d || (r['Dia_Programado'] || r['Dia_Tentativo']) === d));
  });

  readonly histFiltered = computed(() => {
    const rows = this.histData()?.rows || [];
    const s = this.histSem();
    const v = this.histVar();
    return rows
      .filter((r: any) => (!s || String(r['Semana_Enraizamiento']) === s) && (!v || r['Variedad'] === v))
      .slice()
      .sort((a: any, b: any) => String(b['Semana_Enraizamiento'] || '').localeCompare(String(a['Semana_Enraizamiento'] || '')));
  });

  readonly histCols = computed(() => {
    const rows = this.histFiltered();
    if (!rows.length) return ['Semana_Enraizamiento', 'Flor', 'Variedad', 'Esquejes_Reales'];
    return Object.keys(rows[0]);
  });

  readonly totalEsquejesPlano = computed(() => {
    const rows = this.planoData()?.plano_detallado || [];
    return rows.reduce((s: number, r: any) => s + Number(r['Esquejes'] || 0), 0);
  });

  readonly totalBandejasPlano = computed(() => {
    const rows = this.planoData()?.plano_detallado || [];
    return rows.reduce((s: number, r: any) => s + Number(r['Bandejas_112'] || 0), 0);
  });

  readonly invTotales = computed(() => {
    const rows = this.invEdit();
    return {
      req: rows.reduce((s, r) => s + Number(r['Esquejes_Requeridos'] || 0), 0),
      cf: rows.reduce((s, r) => s + Number(r['Stock_Cuarto_Frio'] || 0), 0),
      rec: rows.reduce((s, r) => s + Number(r['Esquejes_Recepcion'] || 0), 0),
      bajas: rows.reduce((s, r) => s + Number(r['Bajas_Descartes'] || 0), 0),
      disp: rows.reduce((s, r) => s + ((+r['Stock_Cuarto_Frio'] || 0) + (+r['Esquejes_Recepcion'] || 0) - (+r['Bajas_Descartes'] || 0)), 0),
      dif: rows.reduce((s, r) => s + Number(r['Diferencia_Saldo'] || 0), 0),
      comp: rows.reduce((s, r) => s + Number(r['Compensacion_Volumen'] || 0), 0),
      reprog: rows.reduce((s, r) => s + Number(r['Reprogramado_Siguiente_Semana'] || 0), 0),
    };
  });

  readonly planoTotales = computed(() => {
    const rows = this.planoDetalladoFiltrado();
    return {
      esq: rows.reduce((s: number, r: any) => s + Number(r['Esquejes'] || 0), 0),
      band: rows.reduce((s: number, r: any) => s + Number(r['Bandejas_112'] || 0), 0),
      camas: rows.reduce((s: number, r: any) => s + Number(r['Camas_Campo'] || 0), 0),
      tallos: rows.reduce((s: number, r: any) => s + Number(r['Tallos_Esperados'] || 0), 0),
    };
  });

  readonly ejecTotales = computed(() => {
    const rows = this.ejecEdit();
    return {
      bandProg: rows.reduce((s, r) => s + Number(r['Bandejas_Programadas'] || 0), 0),
      esqProg: rows.reduce((s, r) => s + Number(r['Esquejes_Programados'] || 0), 0),
      bandReal: rows.reduce((s, r) => s + Number(r['Bandejas_Reales'] || 0), 0),
      esqReal: rows.reduce((s, r) => s + Number(r['Esquejes_Reales'] || 0), 0),
    };
  });

  readonly siembraTotales = computed(() => {
    const rows = this.siembraFiltrada();
    return {
      band: rows.reduce((s: number, r: any) => s + Number(r['Bandejas_112'] || 0), 0),
      plantas: rows.reduce((s: number, r: any) => s + Number(r['Plantas_Sembradas'] || r['Esquejes'] || 0), 0),
      camas: rows.reduce((s: number, r: any) => s + Number(r['Camas_Campo'] || 0), 0),
    };
  });

  readonly chartOpt = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    if (!d) return {};
    const rows = d.por_semana || [];
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    return {
      tooltip: { show: false },
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 54, right: 16, top: 30, bottom: 24 },
      xAxis: { type: 'category', data: rows.map((x: any) => x.semana), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', axisLabel: { color: axisClr, formatter: (v: number) => `${Math.round(v / 1000)}k` }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        { name: 'Programado', type: 'bar', itemStyle: { color: dark ? '#475569' : '#1c2541', borderRadius: [3, 3, 0, 0] }, label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => `${Math.round(Number(p.value || 0) / 1000)}k` }, data: rows.map((x: any) => Math.round(Number(x.programados ?? 0))) },
        { name: 'Real', type: 'bar', itemStyle: { color: '#f97316', borderRadius: [3, 3, 0, 0] }, label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => `${Math.round(Number(p.value || 0) / 1000)}k` }, data: rows.map((x: any) => Math.round(Number(x.reales ?? 0))) },
      ],
    };
  });

  private readonly loadPlano$ = new Subject<{ sem?: string; recargarInv: boolean; recargarEjec: boolean }>();
  private readonly loadTrasplante$ = new Subject<string | undefined>();
  private readonly loadHist$ = new Subject<string>();
  private readonly planoCache = new Map<string, any>();

  constructor() {
    this.loadPlano$
      .pipe(
        switchMap(({ sem, recargarInv, recargarEjec }) => {
          const cacheKey = sem || '__default__';
          if (!recargarInv && !recargarEjec) {
            const cached = this.planoCache.get(cacheKey);
            if (cached) return of({ res: cached, recargarInv, recargarEjec });
          }
          const opts: Record<string, string | number | boolean> = {
            op_fijos: this.opFijos,
            op_refuerzo: this.opRefuerzo,
            op_aprendizaje: this.opAprendizaje,
            rend_fijo: this.rendFijo,
            modo_plan: this.modoPlan,
            base_capacidad: this.baseCapacidad,
          };
          if (recargarInv) opts['recargar_inv'] = true;
          if (recargarEjec) opts['recargar_ejec'] = true;
          return this.api.getEnraizamientoPlano(sem || undefined, opts).pipe(
            tap((res) => {
              if (!recargarInv && !recargarEjec && res?.semana) {
                this.planoCache.set(String(res.semana), res);
                if (!sem) this.planoCache.set('__default__', res);
              }
            }),
            switchMap((res) => of({ res, recargarInv, recargarEjec })),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe(({ res, recargarInv, recargarEjec }) => {
        this.planoData.set(res);
        if (res?.semana) this.semSel.set(res.semana);
        if (res?.config_cuadrilla) {
          this.opFijos = res.config_cuadrilla.operarios_fijos ?? this.opFijos;
          this.rendFijo = res.config_cuadrilla.rendimiento_fijo ?? this.rendFijo;
        }
        if (!this.extraVar && (res?.catalogo_variedades || []).length) {
          this.extraVar = res.catalogo_variedades[0]['Variedad'] || '';
        }
        if (!recargarEjec) {
          this.invEdit.set((res?.inventario || []).map((r: any) => ({
            ...r,
            Observaciones: r['Observaciones'] === 'Ingreso lote estándar' ? '' : (r['Observaciones'] || ''),
          })));
        }
        if (!recargarInv) {
          this.ejecEdit.set((res?.ejecucion || []).map((r: any) => ({ ...r })));
        }
        if (recargarInv) this.msg.set('Inventario restaurado desde plano teórico');
        if (recargarEjec) this.msg.set('Planilla restaurada desde plano semanal');
      });

    this.loadTrasplante$
      .pipe(
        switchMap((sem) => this.api.getEnraizamientoTrasplante(sem)),
        takeUntilDestroyed(),
      )
      .subscribe((res) => this.trasplanteData.set(res));

    this.loadHist$
      .pipe(
        switchMap((tipo) => this.api.getEnraizamientoHistorico(tipo)),
        takeUntilDestroyed(),
      )
      .subscribe((res) => this.histData.set(res));
  }

  ngOnInit(): void {
    this.api.getEnraizamiento().subscribe(res => this.data.set(res));
    this.cargarPlano();
  }

  cambiarSemana(sem: string): void {
    this.semSel.set(sem);
    this.cargarPlano(sem);
    if (this.tab() === 'trasplante') {
      this.loadTrasplante$.next(sem);
    }
  }

  cargarPlano(sem?: string, recargarInv = false, recargarEjec = false): void {
    this.loadPlano$.next({ sem, recargarInv, recargarEjec });
  }

  cargarHistorico(): void {
    this.loadHist$.next(this.histTipo());
  }

  abrirHistorico(): void {
    this.tab.set('historico');
    if (!this.histData()) {
      this.cargarHistorico();
    }
  }

  cambiarTipoHist(tipo: string): void {
    this.histTipo.set(tipo);
    this.histSem.set('');
    this.histVar.set('');
    this.cargarHistorico();
  }

  guardarCorreccionHist(): void {
    if (!this.histSem()) return;
    this.saving.set(true);
    this.api.corregirHistoricoEnraizamiento(this.histTipo(), this.histSem(), this.histFiltered()).subscribe({
      next: () => {
        this.saving.set(false);
        this.histEditMode.set(false);
        this.msg.set(`Corrección histórica guardada (S${this.histSem()})`);
        this.cargarHistorico();
      },
      error: () => { this.saving.set(false); this.msg.set('Error al guardar corrección'); },
    });
  }

  onEsquejesRealChange(row: any, val: any): void {
    const esq = Math.max(0, Math.round(Number(val) || 0));
    row['Esquejes_Reales'] = esq;
    row['Bandejas_Reales'] = Math.round(esq / 112);
  }

  agregarVariedadExtra(): void {
    if (!this.extraVar) return;
    const cat = (this.planoData()?.catalogo_variedades || []).find((v: any) => v['Variedad'] === this.extraVar) || {};
    const esq = Math.max(1, Math.round(Number(this.extraEsquejes || 1)));
    const ban = Math.round(esq / 112);
    this.ejecEdit.set([
      ...this.ejecEdit(),
      {
        Semana_Enraizamiento: this.semSel(),
        Dia_Clavado: this.extraDia,
        Flor: cat['Flor'] || 'Standard',
        Color: cat['Color'] || 'Mix',
        Variedad: this.extraVar,
        Bloque_Destino: 'Bloque 01',
        Bandejas_Programadas: 0,
        Esquejes_Programados: 0,
        Bandejas_Reales: ban,
        Esquejes_Reales: esq,
        Estado: 'Extra',
        Observaciones: 'Variedad extemporánea no programada',
      },
    ]);
    this.showAddExtra.set(false);
    this.msg.set(`Variedad extra agregada: ${this.extraVar}`);
  }

  exportCsv(rows: any[], baseName: string): void {
    if (!rows || !rows.length) return;
    const cols = Object.keys(rows[0]);
    const esc = (v: any) => `"${String(v ?? '').replace(/"/g, '""')}"`;
    const csv = [cols.join(','), ...rows.map(r => cols.map(c => esc(r[c])).join(','))].join('\n');
    const blob = new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${baseName}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  abrirTrasplante(): void {
    this.tab.set('trasplante');
    this.loadTrasplante$.next(this.semSel() || undefined);
  }

  guardarInventario(): void {
    this.saving.set(true);
    this.api.guardarInventarioEnraizamiento(this.semSel(), this.invEdit()).subscribe({
      next: () => {
        this.saving.set(false);
        this.msg.set('Inventario guardado en SQLite');
        this.planoCache.clear();
        this.cargarPlano(this.semSel());
      },
      error: () => { this.saving.set(false); this.msg.set('Error al guardar inventario'); },
    });
  }

  guardarEjecucion(): void {
    this.saving.set(true);
    this.api.guardarEjecucionEnraizamiento(this.semSel(), this.ejecEdit()).subscribe({
      next: () => {
        this.saving.set(false);
        this.msg.set('Ejecución guardada en SQLite');
        this.planoCache.clear();
        this.cargarPlano(this.semSel());
        this.api.getEnraizamiento().subscribe(res => this.data.set(res));
      },
      error: () => { this.saving.set(false); this.msg.set('Error al guardar ejecución'); },
    });
  }

  aprobarEjecucion(): void {
    this.saving.set(true);
    this.api.aprobarEjecucionEnraizamiento(this.semSel(), this.ejecEdit()).subscribe({
      next: () => {
        this.saving.set(false);
        this.msg.set('Semana aprobada e inventario descontado');
        this.planoCache.clear();
        this.cargarPlano(this.semSel());
        this.api.getEnraizamiento().subscribe(res => this.data.set(res));
      },
      error: () => { this.saving.set(false); this.msg.set('Error al aprobar ejecución'); },
    });
  }

  abrirVistaPreviaPdf(tipo: 'enraizamiento' | 'siembra'): void {
    this.pdfLoading.set(true);
    const semSiembra = this.trasplanteData()?.semana_siembra || this.semSel();
    const req$ = tipo === 'enraizamiento'
      ? this.api.descargarPlanoEnraizamientoPdf(this.semSel())
      : this.api.descargarPlanoSiembraPdf(semSiembra);
    this.pdfTitle.set(
      tipo === 'enraizamiento'
        ? `Plano Oficial de Enraizamiento — S${this.semSel()}`
        : `Plano Operativo de Siembra (W+3) — S${this.trasplanteData()?.semana_siembra || this.semSel()}`
    );
    this.pdfFilename = tipo === 'enraizamiento'
      ? `Plano_Enraizamiento_${this.semSel()}.pdf`
      : `Plano_Siembra_${this.trasplanteData()?.semana_siembra || this.semSel()}.pdf`;
    req$.subscribe({
      next: blob => {
        this.pdfLoading.set(false);
        if (this.pdfBlobUrl) URL.revokeObjectURL(this.pdfBlobUrl);
        this.pdfBlobUrl = URL.createObjectURL(blob);
        this.pdfSafeUrl.set(this.sanitizer.bypassSecurityTrustResourceUrl(this.pdfBlobUrl));
        this.pdfModalOpen.set(true);
      },
      error: () => {
        this.pdfLoading.set(false);
        this.msg.set('Error al generar vista previa PDF');
      },
    });
  }

  imprimirPdfVisor(): void {
    const win = this.pdfFrameRef?.nativeElement?.contentWindow;
    if (win) {
      win.focus();
      win.print();
    }
  }

  confirmarDescargaPdf(): void {
    if (!this.pdfBlobUrl) return;
    const a = document.createElement('a');
    a.href = this.pdfBlobUrl;
    a.download = this.pdfFilename;
    a.click();
  }

  cerrarPdfVisor(): void {
    this.pdfModalOpen.set(false);
    this.pdfSafeUrl.set(null);
    if (this.pdfBlobUrl) {
      URL.revokeObjectURL(this.pdfBlobUrl);
      this.pdfBlobUrl = '';
    }
  }
}

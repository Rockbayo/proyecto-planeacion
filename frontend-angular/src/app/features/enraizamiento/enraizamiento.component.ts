import { ChangeDetectionStrategy, Component, ElementRef, OnInit, ViewChild, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { DomSanitizer, SafeResourceUrl } from '@angular/platform-browser';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { AuthService } from '../../core/services/auth.service';
import { ConfirmModalService } from '../../shared/confirm-modal/confirm-modal.service';
import { ToastService } from '../../shared/toast/toast.service';
import { chartTheme, crispTooltip, fmtDec1, fmtInt, fmtPct, fmtSem, goalLineStyleForKind } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { PdfPreviewModalComponent } from '../../shared/pdf-preview-modal/pdf-preview-modal.component';

@Component({
  selector: 'app-enraizamiento',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, PdfPreviewModalComponent],
  template: `
    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="cargarPlano(semSel())">Reintentar</button>
        </div>
      }
      @if (subErr()) {
        <div class="retry-banner" role="alert">
          <span>{{ subErr() }}</span>
          <button type="button" class="apex-btn" (click)="subErr.set(null)">Cerrar</button>
        </div>
      }
      <div class="apex-kpi-grid">
        @if (tab() === 'inventario' && planoData()?.['kpis_tab1']) {
          <app-kpi-card label="Programado Plano (esq.)" [value]="fmtInt(planoData()!['kpis_tab1']['programado_plano'])" [delta]="fmtInt(planoData()!['kpis_tab1']['total_bandejas']) + ' band.'" [subtitle]="fmtInt(camasEstandarTab1()) + ' camas (' + fmtInt(planoData()!['constantes']?.['esquejes_por_cama'] || 5200) + ')'" icon="calendar" accent="var(--tp-series-cap)" status="optimal" />
          <app-kpi-card label="Cuarto Frío (esq.)" [value]="fmtInt(planoData()!['kpis_tab1']['cuarto_frio'])" [subtitle]="fmtInt((planoData()!['kpis_tab1']['cuarto_frio'] || 0) / (planoData()!['constantes']?.['esquejes_por_bandeja'] || 112)) + ' band.'" icon="snowflake" accent="var(--tp-series-secondary)" status="optimal" />
          <app-kpi-card label="Recepción Lunes (esq.)" [value]="fmtInt(planoData()!['kpis_tab1']['recepcion_lunes'])" [subtitle]="fmtInt((planoData()!['kpis_tab1']['recepcion_lunes'] || 0) / (planoData()!['constantes']?.['esquejes_por_bandeja'] || 112)) + ' band.'" icon="truck" accent="var(--tp-series-cap)" status="optimal" />
          @if (planoData()!['kpis_tab1']['inventario_cargado']) {
            <app-kpi-card label="Saldo Disponible (esq.)" [value]="(planoData()!['kpis_tab1']['saldo_disponible'] >= 0 ? '+ ' : '') + fmtInt(planoData()!['kpis_tab1']['saldo_disponible'])" [delta]="planoData()!['kpis_tab1']['saldo_base_rotulo'] || planoData()!['kpis_tab1']['saldo_label'] || ''" [subtitle]="'Cobertura: ' + fmtInt(planoData()!['kpis_tab1']['cobertura_pct']) + '% · Pedido ref. ' + fmtInt(planoData()!['kpis_tab1']['pedido_referencia'])" icon="balance" [accent]="planoData()!['kpis_tab1']['saldo_status'] === 'optimal' ? 'var(--tp-brand-primary)' : 'var(--tp-state-danger)'" [status]="planoData()!['kpis_tab1']['saldo_status'] || 'optimal'" />
          } @else {
            <app-kpi-card label="Saldo Disponible (esq.)" value="Inventario sin cargar" subtitle="El material aún no llega; carga el inventario de la semana." icon="balance" accent="var(--tp-series-cap)" status="optimal" />
          }
        } @else if (tab() === 'plano' && planoData()?.['kpis_tab3']) {
          <app-kpi-card label="Meta Plano (esq.)" [value]="fmtInt(planoData()!['kpis_tab3']['meta_plano'])" [delta]="fmtInt(planoData()!['kpis_tab3']['bandejas_prog']) + ' band.'" icon="target" accent="var(--tp-series-cap)" status="optimal" />
          <app-kpi-card label="Clavado Real (esq.)" [value]="fmtInt(planoData()!['kpis_tab3']['clavado_real'])" [delta]="fmtInt(planoData()!['kpis_tab3']['bandejas_real']) + ' band.'" [subtitle]="fmtInt(planoData()!['kpis_tab3']['camas_real']) + ' camas eq.'" icon="sprout" [accent]="planoData()!['kpis_tab3']['clavado_real'] > 0 ? 'var(--tp-brand-primary)' : 'var(--tp-state-danger)'" [status]="planoData()!['kpis_tab3']['clavado_real'] > 0 ? 'optimal' : 'critical'" />
          <app-kpi-card label="Diferencia (esq.)" [value]="(planoData()!['kpis_tab3']['diferencia'] >= 0 ? '+ ' : '') + fmtInt(planoData()!['kpis_tab3']['diferencia'])" [delta]="planoData()!['kpis_tab3']['diferencia_label'] || ''" icon="balance" [accent]="planoData()!['kpis_tab3']['diferencia_status'] === 'optimal' ? 'var(--tp-brand-primary)' : 'var(--tp-state-danger)'" [status]="planoData()!['kpis_tab3']['diferencia_status'] || 'optimal'" />
          <app-kpi-card label="Cumplimiento" [value]="fmtInt(planoData()!['kpis_tab3']['cumplimiento_pct']) + '%'" [delta]="planoData()!['kpis_tab3']['cumplimiento_label'] || ''" icon="check" [accent]="planoData()!['kpis_tab3']['cumplimiento_status'] === 'optimal' ? 'var(--tp-brand-primary)' : 'var(--tp-state-warn)'" [status]="planoData()!['kpis_tab3']['cumplimiento_status'] || 'warning'" />
        } @else if (tab() === 'trasplante' && trasplanteData()?.['kpis_siembra'] && !trasplanteData()?.['error_siembra']) {
          <app-kpi-card label="Camas a Trasplantar" [value]="fmtInt(trasplanteData()['kpis_siembra']['total_camas'])" [delta]="'W+3 (' + trasplanteData()['semana_siembra'] + ')'" icon="beds" accent="var(--tp-series-cap)" status="optimal" />
          <app-kpi-card label="Plántulas Listas" [value]="fmtInt(trasplanteData()['kpis_siembra']['total_plantas'])" [delta]="fmtInt(trasplanteData()['kpis_siembra']['total_bandejas']) + ' band.'" [subtitle]="fmtInt(planoData()?.['constantes']?.['esquejes_por_bandeja'] || 112) + ' / band.'" icon="sprout" accent="var(--tp-brand-primary)" status="optimal" />
          <app-kpi-card label="Bloques Destino" [value]="trasplanteData()['kpis_siembra']['bloques_asignados'] || '-'" icon="area" accent="var(--tp-series-secondary)" status="optimal" />
          <app-kpi-card label="Cosecha Proyectada" [value]="trasplanteData()['semana_cosecha_label'] || '-'" [delta]="trasplanteData()['temporada_siembra'] || 'Regular'" icon="trend" accent="var(--tp-brand-primary)" status="optimal" />
        } @else {
          <app-kpi-card label="Esquejes (Últimas 3 Sem)" [value]="fmtInt(d.kpis.esquejes_3w)" [delta]="fmtInt(d.kpis.camas_3w) + ' camas'" icon="sprout" accent="var(--tp-brand-primary)" status="optimal" />
          <app-kpi-card label="Cumplimiento Global" [value]="fmtInt(d.kpis.cumplimiento_global_pct) + '%'" icon="check" accent="var(--tp-series-secondary)" status="optimal" />
          <app-kpi-card label="Programado Semana" [value]="fmtInt(totalEsquejesPlano())" [delta]="fmtInt(totalBandejasPlano()) + ' bandejas'" [subtitle]="semSel() ? ('S' + semSel()) : 'Cargando...'" icon="calendar" accent="var(--tp-state-warn)" status="warning" />
          <app-kpi-card label="Lotes Registrados" [value]="fmtInt(d.kpis.total_registros)" icon="layers" accent="var(--tp-series-cap)" status="optimal" />
        }
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'inventario'" (click)="tab.set('inventario')">Recepción e Inventario</button>
          <button type="button" [class.active]="tab() === 'plano'" (click)="tab.set('plano')">Plano Operativo &amp; Ejecución</button>
          <button type="button" [class.active]="tab() === 'trasplante'" (click)="abrirTrasplante()">Trasplante a Campo (W+3)</button>
          <button type="button" [class.active]="tab() === 'historico'" (click)="abrirHistorico()">Histórico y Trazabilidad</button>
        </div>
        @if (planoData(); as pd) {
          <div class="tab-tools">
            <select class="apex-select" [ngModel]="semSel()" (ngModelChange)="cambiarSemana($event)">
              @for (s of semanasVisibles(); track s['Semana_Enraizamiento']) {
                <option [value]="s['Semana_Enraizamiento']">{{ s['Semana_Enraizamiento_Label'] }}</option>
              }
            </select>
            @if ((pd.semanas_disponibles || []).length > 17) {
              <label
                style="display: inline-flex; align-items: center; gap: 5px; font-size: 11.5px; color: var(--apex-muted-fg); cursor: pointer; user-select: none; padding: 0 4px;"
                [title]="'Mostrar todas las ' + (pd.semanas_disponibles || []).length + ' semanas'">
                <input type="checkbox" [ngModel]="verTodasSemanas()" (ngModelChange)="verTodasSemanas.set($event)" />
                <span>Histórico ({{ (pd.semanas_disponibles || []).length }})</span>
              </label>
            }
            <button type="button" class="apex-btn" (click)="abrirProyeccionManoObra()">Proyección M.O.</button>
          </div>
        }
      </div>

      @if (tab() === 'inventario') {
        <div class="enr-card-flex">
          <div class="apex-card full-card">
            <div class="cat-head">
              <div>
                <h3 class="card-title">Control de Recepción y Cuarto Frío ({{ fmtSem(semSel()) }})</h3>
                <p class="card-sub">Existencias en frío, material recibido y bajas sanitarias</p>
              </div>
              <div class="head-tools">
                @if (msg()) { <app-status-badge [label]="msg()" status="optimal" [dot]="true" /> }
                <input type="text" class="apex-filter-inp" placeholder="Buscar variedad / flor..." [ngModel]="invQuery()" (ngModelChange)="invQuery.set($event)" />
                <label class="apex-toggle" [class.disabled]="bloqueoInventarioAnterior()" title="Habilitar / bloquear edición de inventario">
                  <input type="checkbox" [checked]="invEditMode()" [disabled]="bloqueoInventarioAnterior()" (change)="invEditMode.set($any($event.target).checked)" />
                  <span class="apex-toggle-track"></span>
                  <span class="apex-toggle-lbl">Edición</span>
                </label>
                @if (invEditMode() && !bloqueoInventarioAnterior()) {
                  <button type="button" class="apex-btn" (click)="showAddInvExtra.set(!showAddInvExtra())" title="Agregar variedad adicional al inventario">+ Variedad</button>
                  <div class="tool-group">
                    <button type="button" class="apex-btn" [disabled]="saving()" (click)="copiarRecepcionDelPlano()" title="Llena la columna Recibido igual a Prog. Plano">Recibido = Plan</button>
                    <button type="button" class="apex-btn" [disabled]="saving()" (click)="cargarPlano(semSel(), true, false)" title="Descarta cambios y reinicia la tabla desde S&amp;OP">Reiniciar Tabla</button>
                  </div>
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarInventario()">
                    {{ saving() ? 'Guardando...' : 'Guardar Recepción' }}
                  </button>
                }
              </div>
            </div>
            @if (invEditMode() && !bloqueoInventarioAnterior() && showAddInvExtra()) {
              <div class="cfg-strip">
                <label>Variedad
                  <select class="apex-select" [(ngModel)]="invExtraVar">
                    @for (v of planoData()?.catalogo_variedades || []; track v['Variedad']) {
                      <option [value]="v['Variedad']">{{ v['Variedad'] }} ({{ v['Flor'] }})</option>
                    }
                  </select>
                </label>
                <label>Stock Frío <input type="number" class="num-inp" [(ngModel)]="invExtraFrio" min="0" /></label>
                <label>Recibido <input type="number" class="num-inp" [(ngModel)]="invExtraRec" min="0" /></label>
                <button type="button" class="apex-btn primary" (click)="agregarVariedadInventario()">Agregar al Inventario</button>
              </div>
            }
            @if (bloqueoInventarioAnterior()) {
              <div class="sop-alert-bar err">
                Bloqueo secuencial: debes registrar y aprobar la ejecución de la semana <strong>{{ fmtSem(semanaAnteriorPendiente()) }}</strong> antes de cargar o actualizar el inventario de <strong>{{ fmtSem(semSel()) }}</strong>.
              </div>
            }
            @if (compensacionActiva() > 0) {
              <div class="sop-alert-bar">Compensación Automática Activa: se ajustaron {{ fmtInt(compensacionActiva()) }} esquejes en módulos de camas completas (5.200) respetando Flor y Color.</div>
            }
            @if (!planoData()?.['kpis_tab1']?.['semana_aprobada'] && ((planoData()?.['kpis_tab1']?.['saldo_disponible'] || 0) > 0 || (planoData()?.['kpis_tab1']?.['pedido_sin_plan'] || 0) > 0)) {
              <div class="sop-alert-bar">
                {{ programaVsPlanTexto() }}
                @if ((planoData()?.['kpis_tab1']?.['saldo_disponible'] || 0) > 0) { Hay más material que el plan de esta semana. }
                @if ((planoData()?.['kpis_tab1']?.['pedido_sin_plan'] || 0) > 0) {
                  <span>Pedido sin plan de producción: <strong>{{ fmtInt(planoData()!['kpis_tab1']['pedido_sin_plan']) }} esq.</strong> — {{ pedidoSinPlanTexto() }}</span>
                }
              </div>
            }
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Prog. Plano</th>
                    <th class="num">Stock Frío</th><th class="num">Recibido</th><th class="num">Bajas</th>
                    <th class="num">Total Disp.</th><th class="num">Diferencia</th><th class="num">Compens.</th><th class="num">Reprog. +1W</th><th class="num">Retener Frío +1W</th><th class="num">Descarte Sug.</th><th>Estado</th><th>Observaciones</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of invFiltrado(); track r['Flor'] + '|' + (r['Color'] || '') + '|' + r['Variedad']) {
                    <tr>
                      <td class="apex-meta-cell">{{ r['Flor'] }}</td>
                      <td class="apex-meta-cell">{{ r['Color'] || '-' }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      <td class="num" [title]="r['Motivo_Plano'] || ''">
                        {{ fmtInt(r['Esquejes_Requeridos']) }}
                        @if (!(+r['Esquejes_Requeridos']) && r['Motivo_Plano']) {
                          <span class="prog-motivo" [title]="r['Motivo_Plano']">🛑</span>
                        }
                      </td>
                      @if (invEditMode() && !bloqueoInventarioAnterior()) {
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
                      <td class="num" [class.apex-zero]="!(r['Retener_Frio_1W'])" [style.color]="(r['Retener_Frio_1W'] || 0) > 0 ? 'var(--tp-series-secondary)' : ''">{{ fmtInt(r['Retener_Frio_1W']) }}</td>
                      <td class="num" [class.apex-zero]="!(r['Descarte_Sugerido_Frio'])" [style.color]="(r['Descarte_Sugerido_Frio'] || 0) > 0 ? 'var(--ibcs-critical)' : ''">{{ fmtInt(r['Descarte_Sugerido_Frio']) }}</td>
                      <td class="estado-cell"><app-status-badge [title]="r['Estado_Disponibilidad'] || ''" [label]="shortEstado(r['Estado_Disponibilidad'])" [status]="(r['Diferencia_Saldo'] || 0) >= 0 && !(r['Reprogramado_Siguiente_Semana'] > 0) ? 'optimal' : 'warning'" /></td>
                      @if (invEditMode() && !bloqueoInventarioAnterior()) {
                        <td><input type="text" class="apex-cell-input txt-inp" placeholder="Nota..." [(ngModel)]="r['Observaciones']" /></td>
                      } @else {
                        <td class="apex-meta-cell obs-cell" [class.apex-zero]="!r['Observaciones']" [title]="r['Observaciones'] || ''">{{ r['Observaciones'] || '-' }}</td>
                      }
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="15" class="u-empty-cell">
                        Sin variedades que coincidan con el filtro actual.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="u-tot-row">
                    <td colspan="3"><strong>Total ({{ invFiltrado().length }} var.)</strong></td>
                    <td class="num">{{ fmtInt(invTotales().req) }}</td>
                    <td class="num">{{ fmtInt(invTotales().cf) }}</td>
                    <td class="num">{{ fmtInt(invTotales().rec) }}</td>
                    <td class="num">{{ fmtInt(invTotales().bajas) }}</td>
                    <td class="num">{{ fmtInt(invTotales().disp) }}</td>
                    <td class="num">{{ fmtInt(invTotales().dif) }}</td>
                    <td class="num">{{ fmtInt(invTotales().comp) }}</td>
                    <td class="num">{{ fmtInt(invTotales().reprog) }}</td>
                    <td class="num">{{ fmtInt(invTotales().retenerFrio) }}</td>
                    <td class="num">{{ fmtInt(invTotales().descarteSug) }}</td>
                    <td colspan="2"></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'plano') {
        <div class="enr-card-flex">
          @if (estadoSemana() === 'SIN_INVENTARIO') {
            <div class="apex-card loading-box" style="margin-top: 8px;">
              <h3 style="margin: 0 0 8px;">Inventario pendiente para la semana {{ fmtSem(semSel()) }}</h3>
              <p style="margin: 0 0 14px; color: var(--apex-muted-fg);">
                Debes guardar primero el inventario en <strong>Recepción e Inventario</strong> antes de generar el Plano Operativo y registrar ejecución.
              </p>
              <button type="button" class="apex-btn primary" (click)="tab.set('inventario')">Ir a Recepción e Inventario</button>
            </div>
          } @else {
            <div class="apex-card full-card">
              @if (bloqueoInventarioAnterior() && estadoSemana() === 'BORRADOR_PLANO') {
                <div class="warn-item warn" style="margin-bottom:8px;">
                  Bloqueo secuencial: debes aprobar la semana <strong>{{ fmtSem(semanaAnteriorPendiente()) }}</strong> y confirmar el inventario de <strong>{{ fmtSem(semSel()) }}</strong> antes de fijar el plano operativo.
                </div>
              }
              <div class="cat-head u-mb-6">
                <div class="u-flex-row">
                  <h3 class="card-title">Plano Operativo &amp; Ejecución ({{ fmtSem(semSel()) }})</h3>
                  <app-status-badge
                    [label]="estadoSemana() === 'APROBADO' ? 'Semana Aprobada' : (estadoSemana() === 'FIJADO' ? 'Plano Fijado 🔒' : 'Borrador')"
                    [status]="estadoSemana() === 'APROBADO' || estadoSemana() === 'FIJADO' ? 'optimal' : 'warning'"
                    [dot]="true" />
                  @if (msg()) { <app-status-badge [label]="msg()" status="optimal" [dot]="true" /> }
                </div>
                <div class="head-tools">
                  @if (estadoSemana() === 'BORRADOR_PLANO') {
                    <button type="button" class="apex-btn primary" [disabled]="saving() || bloqueoInventarioAnterior() || !planoData()?.inventario_guardado" (click)="fijarPlano()" [title]="bloqueoInventarioAnterior() ? 'Debes aprobar la semana anterior y registrar el inventario primero' : 'Fijar y congelar el plano antes de imprimir'">Fijar Plano</button>
                    <button type="button" class="apex-btn" [disabled]="true" title="Fija el Plano Operativo antes de emitir el PDF oficial">
                      PDF (Solo Plano Fijado)
                    </button>
                  } @else if (estadoSemana() === 'FIJADO') {
                    <label class="apex-toggle" title="Habilitar / bloquear edición de ejecución">
                      <input type="checkbox" [checked]="ejecEditMode()" (change)="ejecEditMode.set($any($event.target).checked)" />
                      <span class="apex-toggle-track"></span>
                      <span class="apex-toggle-lbl">Edición</span>
                    </label>
                    @if (ejecEditMode()) {
                      <button type="button" class="apex-btn" (click)="showAddExtra.set(!showAddExtra())" title="Agregar variedad extra a la planilla">+ Variedad</button>
                      <button type="button" class="apex-btn" [disabled]="saving()" (click)="guardarEjecucion()" title="Guarda avance parcial sin cerrar la semana">Guardar Borrador</button>
                      <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="aprobarEjecucion()" title="Cierra la semana y descuenta el inventario">Aprobar y Cerrar</button>
                    } @else {
                      <button type="button" class="apex-btn" [disabled]="pdfLoading()" (click)="abrirVistaPreviaPdf('enraizamiento')">PDF</button>
                      <button type="button" class="apex-btn" [disabled]="saving()" (click)="reabrirPlano()" title="Descongela el plano para recalcularlo">Reabrir</button>
                    }
                  } @else {
                    @if (estadoSemana() === 'APROBADO' && canReabrirAprobada()) {
                      <button type="button" class="apex-btn" [disabled]="saving()" (click)="reabrirSemanaAprobada()" title="Reapertura excepcional auditada para corregir o agregar variedades extemporáneas">Reabrir Aprobada</button>
                    }
                    <button type="button" class="apex-btn primary" [disabled]="pdfLoading()" (click)="abrirVistaPreviaPdf('enraizamiento')">
                      {{ pdfLoading() ? 'Generando PDF...' : 'Vista Previa / PDF' }}
                    </button>
                  }
                </div>
              </div>

              @if (estadoSemana() === 'BORRADOR_PLANO') {
                <div class="sop-alert-bar">
                  Modo Borrador: fija o imprime el Plano Operativo para congelar los valores programados y habilitar la captura de ejecución real.
                </div>
                @if (reporteBanco(); as rb) {
                  <div class="sop-alert-bar" [class.warn]="(rb.dias_sobre_tope_futuro?.length || 0) > 0 || (rb.esquejes_sin_fecha || 0) > 0">
                    <strong>Banco (horizonte):</strong>
                    tope {{ fmtInt(rb.tope_clavado_dia) }} esquejes/día ·
                    días sobre tope por decidir: {{ rb.dias_sobre_tope_futuro?.length || 0 }} ·
                    esquejes sin fecha viable: {{ fmtInt(rb.esquejes_sin_fecha) }}
                    @if ((rb.avisos_banco?.length || 0) > 0) { · avisos de capacidad: {{ rb.avisos_banco.length }} }
                    @if (rb.estado_solver === 'conserva') { · <em>cálculo no disponible: se conservan los días del plano</em> }
                    @if (rb.orden_bloques?.length) { <br/>Orden de llenado de camas (por desocupación): {{ rb.orden_bloques.join(' → ') }} }
                  </div>
                }
                <div class="apex-table-wrap scroll-body">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Flor</th><th>Color</th><th>Variedad</th><th>Bloque</th><th>Día</th><th class="sem-col">Siembra</th><th class="sem-col">Cosecha</th><th class="sem-col">F. Clavado</th><th class="num">Frío</th><th class="num">Banco</th><th class="num">Esquejes</th><th class="num">Bandejas</th><th class="num">Camas</th><th class="num">Tallos Esp.</th><th>Decisión S&amp;OP</th><th>Verificación</th></tr>
                    </thead>
                    <tbody>
                      @for (p of planoDetallado(); track $index) {
                        <tr>
                          <td>{{ p['Flor'] }}</td>
                          <td>{{ p['Color'] }}</td>
                          <td><strong>{{ p['Variedad'] }}</strong></td>
                          <td [title]="(p['Motivo_Bloque'] || '') + (p['Naves_Sugeridas'] ? '  ·  naves: ' + p['Naves_Sugeridas'] : '')">{{ p['Bloque_Destino'] }}</td>
                          <td>{{ p['Dia_Clavado'] || p['Dia_Programado'] || p['Dia_Tentativo'] }}</td>
                          <td class="sem-col">{{ p['Semana_Siembra'] ? 'S' + fmtSem(p['Semana_Siembra']) : '-' }}</td>
                          <td class="sem-col">{{ p['Semana_Cosecha'] ? 'S' + fmtSem(p['Semana_Cosecha']) : '-' }}</td>
                          <td class="sem-col" [title]="p['Motivo_Fecha'] || ''">{{ p['Fecha_Clavado'] || '—' }}</td>
                          <td class="num">{{ p['Dias_Frio'] != null ? p['Dias_Frio'] : '—' }}</td>
                          <td class="num">{{ p['Dias_Banco'] != null ? p['Dias_Banco'] : '—' }}</td>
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
                      <tr class="u-tot-row">
                        <td colspan="10"><strong>Total ({{ planoDetallado().length }} partidas · {{ contarVariedades(planoDetallado()) }} variedades)</strong></td>
                        <td class="num">{{ fmtInt(planoTotales().esq) }}</td>
                        <td class="num">{{ fmtInt(planoTotales().band) }}</td>
                        <td class="num">{{ fmtInt(planoTotales().camas) }}</td>
                        <td class="num">{{ fmtInt(planoTotales().tallos) }}</td>
                        <td colspan="2"></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              } @else {
                @if (ejecEditMode() && showAddExtra() && estadoSemana() === 'FIJADO') {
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
                        <th>Día</th><th class="sem-col">F. Clavado</th><th class="sem-col">F. Siembra</th><th>Flor</th><th>Variedad</th><th>Bloque</th><th class="sem-col">Siembra</th>
                        <th class="num">Band. Prog.</th><th class="num">Esq. Prog.</th>
                        <th class="num">Band. Reales</th><th class="num">Esq. Reales</th><th>Estado</th>
                      </tr>
                    </thead>
                    <tbody>
                      @for (e of ejecEdit(); track $index) {
                        <tr>
                          <td class="apex-meta-cell">{{ e['Dia_Clavado'] || '-' }}</td>
                          <td class="sem-col" [title]="e['Motivo_Fecha'] || ''">{{ e['Fecha_Clavado'] || '—' }}</td>
                          <td class="sem-col">{{ e['Fecha_Siembra'] || '—' }}</td>
                          <td class="apex-meta-cell">{{ e['Flor'] }}</td>
                          <td><strong>{{ e['Variedad'] }}</strong></td>
                          @if (ejecEditMode() && estadoSemana() === 'FIJADO') {
                            <td>
                              <select class="apex-select" [(ngModel)]="e['Bloque_Destino']" style="min-width: 105px;">
                                @for (blk of bloquesDisponibles; track blk) {
                                  <option [value]="blk">{{ blk }}</option>
                                }
                              </select>
                            </td>
                          } @else {
                            <td class="apex-meta-cell">{{ e['Bloque_Destino'] || '-' }}</td>
                          }
                          <td class="sem-col">{{ (e['Semana_Siembra'] || e['Semana_Siembra_Proyectada']) ? 'S' + fmtSem(e['Semana_Siembra'] || e['Semana_Siembra_Proyectada']) : '-' }}</td>
                          <td class="num" [class.apex-zero]="!(e['Bandejas_Programadas'])">{{ fmtInt(e['Bandejas_Programadas']) }}</td>
                          <td class="num" [class.apex-zero]="!(e['Esquejes_Programados'])">{{ fmtInt(e['Esquejes_Programados']) }}</td>
                          <td class="num" [class.apex-zero]="!(e['Bandejas_Reales'])">{{ fmtInt(e['Bandejas_Reales']) }}</td>
                          @if (ejecEditMode() && estadoSemana() === 'FIJADO') {
                            <td class="num"><input type="number" class="apex-cell-input num-inp" [class.apex-zero]="!(+e['Esquejes_Reales'])" [(ngModel)]="e['Esquejes_Reales']" (ngModelChange)="onEsquejesRealChange(e, $event)" /></td>
                          } @else {
                            <td class="num" [class.apex-zero]="!(+e['Esquejes_Reales'])">{{ fmtInt(e['Esquejes_Reales']) }}</td>
                          }
                          <td><app-status-badge [label]="e['Estado'] || 'Pendiente'" [status]="e['Estado'] === 'Aprobado' ? 'optimal' : 'warning'" /></td>
                        </tr>
                      }
                    </tbody>
                    <tfoot>
                      <tr class="u-tot-row">
                        <td colspan="7"><strong>Total ({{ ejecEdit().length }} partidas · {{ contarVariedades(ejecEdit()) }} variedades)</strong></td>
                        <td class="num">{{ fmtInt(ejecTotales().bandProg) }}</td>
                        <td class="num">{{ fmtInt(ejecTotales().esqProg) }}</td>
                        <td class="num">{{ fmtInt(ejecTotales().bandReal) }}</td>
                        <td class="num">{{ fmtInt(ejecTotales().esqReal) }}</td>
                        <td></td>
                      </tr>
                    </tfoot>
                  </table>
                </div>
              }
            </div>
          }
        </div>
      } @else if (tab() === 'trasplante') {
        <div class="enr-card-flex">
          <div class="apex-card full-card">
            <div class="cat-head u-mb-6">
              <div>
                @if (!trasplanteData()?.['error_siembra'] && siembraRows().length > 0) {
                  <h3 class="card-title">Plano Operativo de Siembra a Campo (W+3{{ (trasplanteData()?.semana_siembra || semSel()) ? ' · ' + fmtSem(trasplanteData()?.semana_siembra || semSel()) : '' }})</h3>
                  <p class="card-sub u-mb-0">Trasplante programado desde bandejas en enraizamiento</p>
                } @else {
                  <h3 class="card-title">Disponibilidad y Liberación de Camas (W+3{{ (trasplanteData()?.semana_siembra || semSel()) ? ' · ' + fmtSem(trasplanteData()?.semana_siembra || semSel()) : '' }})</h3>
                  <p class="card-sub u-mb-0">Balance de camas liberadas vs trasplante programado desde enraizamiento</p>
                }
              </div>
              <div class="head-tools">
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
              @if (!trasplanteData()?.['error_siembra'] && siembraRows().length > 0) {
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Día</th><th>Bloque</th><th>Flor</th><th>Color</th><th>Variedad</th><th class="num">Bandejas</th><th class="num">Plántulas</th><th class="num">Camas (5.2k)</th><th class="num">Camas Físicas</th><th class="sem-col">Enraiz.</th><th class="sem-col">Cosecha</th></tr>
                  </thead>
                  <tbody>
                    @for (s of siembraRows(); track $index) {
                      <tr>
                        <td>{{ s['Dia_Programado'] || s['Dia_Tentativo'] || '-' }}</td>
                        <td><strong>{{ s['Bloque_Destino'] || '-' }}</strong></td>
                        <td>{{ s['Flor'] }}</td>
                        <td>{{ s['Color'] || '-' }}</td>
                        <td><strong>{{ s['Variedad'] }}</strong></td>
                        <td class="num">{{ fmtInt(s['Bandejas_112']) }}</td>
                        <td class="num">{{ fmtInt(s['Plantas_Sembradas'] || s['Esquejes']) }}</td>
                        <td class="num">{{ fmtInt(s['Camas_Campo']) }}</td>
                        <td class="num" [title]="'Capacidad bloque: ' + fmtInt(s['Esquejes_Cama_Bloque'] || 5200) + ' esq/cama'">{{ fmtInt(s['Camas_Fisicas'] || s['Camas_Campo']) }}</td>
                        <td class="sem-col">{{ fmtSem(s['Semana_Enraizamiento']) }}</td>
                        <td class="sem-col">{{ fmtSem(s['Semana_Cosecha']) }}</td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="u-tot-row">
                      <td colspan="5"><strong>Total ({{ siembraRows().length }} lotes)</strong></td>
                      <td class="num">{{ fmtInt(siembraTotales().band) }}</td>
                      <td class="num">{{ fmtInt(siembraTotales().plantas) }}</td>
                      <td class="num">{{ fmtInt(siembraTotales().camas) }}</td>
                      <td class="num">{{ fmtInt(siembraTotales().camasFisicas) }}</td>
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
                    } @empty {
                      <tr>
                        <td colspan="6" class="u-empty-cell">
                          Sin registros de liberación de camas para esta semana.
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
          <app-ibcs-chart-wrapper title="Ejecución Semanal de Enraizamiento (Programado vs Real)" subtitle="Últimas 12 semanas registradas" [options]="chartOpt()" [height]="175" />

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
                  @for (s of histData()?.semanas || []; track s) { <option [value]="s">{{ fmtSem(s) }}</option> }
                </select>
                <select class="apex-select" [ngModel]="histVar()" (ngModelChange)="histVar.set($event)">
                  <option value="">Todas las variedades</option>
                  @for (v of histData()?.variedades || []; track v) { <option [value]="v">{{ v }}</option> }
                </select>
                <label class="apex-toggle" title="Habilitar / deshabilitar modo corrección">
                  <input type="checkbox" [checked]="histEditMode()" (change)="histEditMode.set($any($event.target).checked)" />
                  <span class="apex-toggle-track"></span>
                  <span class="apex-toggle-lbl">Corrección</span>
                </label>
                @if (histEditMode() && histSem()) {
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarCorreccionHist()">Guardar Corrección</button>
                }
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    @for (col of histCols(); track col) { <th [class.num]="isHistNumCol(col)">{{ formatHistCol(col) }}</th> }
                  </tr>
                </thead>
                <tbody>
                  @for (r of histFiltered(); track $index) {
                    <tr>
                      @for (col of histCols(); track col) {
                        <td [class.num]="isHistNumCol(col)">
                          @if (histEditMode() && histSem() && (col === 'Bandejas_Reales' || col === 'Stock_Cuarto_Frio' || col === 'Esquejes_Recepcion' || col === 'Bajas_Descartes')) {
                            <input type="number" class="apex-cell-input num-inp sm" [(ngModel)]="r[col]" />
                          } @else {
                            {{ formatHistCell(col, r[col]) }}
                          }
                        </td>
                      }
                    </tr>
                  } @empty {
                    <tr>
                      <td [attr.colspan]="histCols().length || 1" class="u-empty-cell">
                        Sin registros históricos para los filtros seleccionados.
                      </td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      }
      @if (moModalOpen()) {
        <div class="pdf-modal-backdrop" (click)="moModalOpen.set(false)">
          <div class="pdf-modal" style="height: auto; max-height: 82vh;" (click)="$event.stopPropagation()">
            <div class="pdf-modal-head">
              <div>
                <h3 class="card-title">Proyección Semanal de Mano de Obra</h3>
                <p class="card-sub u-m-0">Totales semanales teóricos S&amp;OP desde {{ fmtSem(semSel()) }} — selecciona uno o varios meses</p>
              </div>
              <div class="head-tools">
                <button type="button" class="apex-btn" [disabled]="!moRowsFiltradas().length" (click)="imprimirProyeccionMo()">Imprimir</button>
                <button type="button" class="apex-btn" (click)="moModalOpen.set(false)">Cerrar</button>
              </div>
            </div>
            @if (moMeses().length > 0) {
              <div class="mo-months-bar">
                <span class="mo-months-lbl">Meses:</span>
                @for (mes of moMeses(); track mes.key) {
                  <button type="button" class="mo-chip" [class.active]="moMesesSel().includes(mes.key)" (click)="toggleMoMes(mes.key)">
                    {{ mes.label }}
                  </button>
                }
                <button type="button" class="apex-btn primary" [disabled]="moLoading() || moMesesSel().length === 0" (click)="calcularProyeccionMo()" style="margin-left: auto;">
                  {{ moLoading() ? 'Calculando...' : 'Calcular (' + moMesesSel().length + ')' }}
                </button>
              </div>
            }
            <div style="padding: 14px; overflow: auto;">
              @if (moLoading()) {
                <div class="loading-box">Calculando proyección de mano de obra para los meses seleccionados...</div>
              } @else if (moRowsFiltradas().length > 0) {
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr>
                      <th>Mes</th><th>Semana</th><th>Temporada</th><th class="num">Esquejes</th><th class="num">Bandejas</th>
                      <th class="num">Camas</th><th class="num">Horas Req.</th><th class="num">Horas Disp.</th>
                      <th class="num">Ops. Req.</th><th class="num">Cuadrilla Fija</th><th class="num">Brecha</th><th>Estado</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (m of moRowsFiltradas(); track m['semana']) {
                      <tr>
                        <td class="apex-meta-cell">{{ m['mes_label'] || '-' }}</td>
                        <td><strong>{{ fmtSem(m['semana']) }}</strong></td>
                        <td>{{ m['temporada'] }}</td>
                        <td class="num">{{ fmtInt(m['total_esquejes']) }}</td>
                        <td class="num">{{ fmtInt(m['total_bandejas']) }}</td>
                        <td class="num">{{ fmtInt(m['total_camas']) }}</td>
                        <td class="num">{{ fmtDec1(m['horas_requeridas']) }}</td>
                        <td class="num">{{ fmtDec1(m['horas_disponibles']) }}</td>
                        <td class="num">{{ fmtDec1(m['operarios_requeridos']) }}</td>
                        <td class="num">{{ fmtInt(m['operarios_fijos']) }}</td>
                        <td class="num" [style.color]="+m['brecha_operarios'] >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                          {{ +m['brecha_operarios'] > 0 ? '+' : '' }}{{ fmtDec1(m['brecha_operarios']) }}
                        </td>
                        <td>
                          <app-status-badge
                            [label]="m['estado']"
                            [status]="m['estado'] === 'Capacidad Cubierta' ? 'optimal' : (m['estado'] === 'Requiere Refuerzo' ? 'critical' : 'warning')" />
                        </td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="u-tot-row">
                      <td colspan="3"><strong>Total ({{ moRowsFiltradas().length }} sem.)</strong></td>
                      <td class="num">{{ fmtInt(moTotales().esq) }}</td>
                      <td class="num">{{ fmtInt(moTotales().band) }}</td>
                      <td class="num">{{ fmtInt(moTotales().camas) }}</td>
                      <td class="num">{{ fmtDec1(moTotales().horasReq) }}</td>
                      <td class="num">{{ fmtDec1(moTotales().horasDisp) }}</td>
                      <td class="num">{{ fmtDec1(moTotales().opsProm) }} prom.</td>
                      <td class="num">-</td>
                      <td class="num" [style.color]="moTotales().brechaProm >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                        {{ moTotales().brechaProm > 0 ? '+' : '' }}{{ fmtDec1(moTotales().brechaProm) }} prom.
                      </td>
                      <td></td>
                    </tr>
                  </tfoot>
                </table>
              } @else if (moMesesSel().length === 0) {
                <div class="loading-box">Selecciona uno o varios meses arriba y pulsa <strong>Calcular</strong> para consultar la proyección sin sobrecargar el servidor.</div>
              } @else {
                <div class="loading-box">Pulsa <strong>Calcular ({{ moMesesSel().length }})</strong> para generar la proyección de los meses seleccionados.</div>
              }
            </div>
          </div>
        </div>
      }
      <app-pdf-preview-modal
        [open]="pdfModalOpen()"
        title="Vista Previa del Documento PDF"
        [subtitle]="pdfTitle() + ' — Visualiza antes de imprimir o descargar'"
        (printed)="imprimirPdfVisor()"
        (downloaded)="confirmarDescargaPdf()"
        (closed)="cerrarPdfVisor()">
        @if (pdfSafeUrl(); as safeUrl) {
          <iframe #pdfFrame class="pdf-frame" [src]="safeUrl" title="Vista Previa PDF"></iframe>
        }
      </app-pdf-preview-modal>
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="ngOnInit()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Enraizamiento...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .enr-card-flex {
      display: flex; flex-direction: column; gap: 10px;
      flex: 1; min-height: 0;
    }
    app-ibcs-chart-wrapper { flex-shrink: 0; }
    .full-card { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; }
    @media (max-width: 960px) {
      :host { height: auto; max-height: none; overflow: visible; }
      .enr-card-flex { overflow: visible; }
      .full-card { min-height: 340px; max-height: 68vh; }
    }
    .scroll-body {
      flex: 1 1 0%; min-height: 0; overflow: auto;
      border: 1px solid var(--border-subtle); border-radius: 8px;
      scrollbar-gutter: stable;
    }
    .compact-tbl th, .compact-tbl td { padding: 5px 6px; font-size: 11.5px; }
    .compact-tbl td.num, .compact-tbl th.num { font-variant-numeric: tabular-nums; }
    .compact-tbl th.sem-col, .compact-tbl td.sem-col { padding-left: 12px; }
    /* UX-AUDIT-01 (3): encabezados numericos largos a dos lineas para que la tabla quepa a 1440. */
    .compact-tbl thead th.num { white-space: normal; max-width: 70px; line-height: 1.2; vertical-align: bottom; }
    .estado-cell { max-width: 155px; overflow: hidden; text-overflow: ellipsis; }
    .prog-motivo { margin-left: 4px; font-size: 10px; cursor: help; opacity: 0.85; }
    /* UX-AUDIT-01 (5): OBSERVACIONES acotada con ellipsis; el texto completo se lee por tooltip. */
    .obs-cell { max-width: 140px; min-width: 110px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .head-tools .apex-toggle { margin-right: 2px; }
    .tool-group {
      display: inline-flex; align-items: center; border: 1px solid var(--border-subtle);
      border-radius: 8px; overflow: hidden; background: var(--bg-subtle);
      .apex-btn { border: 0; border-radius: 0; background: transparent; padding: 0 9px; font-size: 11.5px; }
      .apex-btn + .apex-btn { border-left: 1px solid var(--border-subtle); }
    }
    .apex-select {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 6px; padding: 4px 8px; font-size: 12px;
    }
    .num-inp { width: 68px; text-align: right; font-variant-numeric: tabular-nums; }
    .num-inp.sm { width: 58px; font-variant-numeric: tabular-nums; }
    .txt-inp { width: 112px; font-size: 11.5px; }
    .cfg-strip {
      display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
      padding: 8px 10px; margin: 6px 0; border-radius: 8px;
      background: var(--bg-subtle); border: 1px solid var(--apex-border); font-size: 11.5px;
      label { display: flex; align-items: center; gap: 6px; color: var(--apex-muted-fg); }
    }
    .sop-alert-bar {
      padding: 8px 12px; margin-bottom: 8px; border-radius: 8px; font-size: 12px; font-weight: 500;
      background: color-mix(in srgb, var(--tp-series-secondary) 12%, transparent);
      border: 1px solid color-mix(in srgb, var(--tp-series-secondary) 35%, transparent);
      color: var(--text-primary);
      &.err { background: var(--danger-bg); border-color: var(--danger-border); color: var(--danger-fg); }
      &.warn { background: var(--warning-bg, #fff7ed); border-color: var(--warning-border, #fdba74); color: var(--warning-fg, #9a3412); }
    }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .pdf-modal-backdrop {
      position: fixed; inset: 0; background: var(--modal-backdrop); z-index: 1000;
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
    .mo-months-bar {
      display: flex; align-items: center; gap: 6px; flex-wrap: wrap;
      padding: 10px 16px; border-bottom: 1px solid var(--border-subtle); background: var(--bg-subtle);
    }
    .mo-months-lbl { font-size: 11px; font-weight: 700; color: var(--text-muted); text-transform: uppercase; margin-right: 4px; }
    .mo-chip {
      padding: 4px 10px; border-radius: 999px; font-size: 11.5px; font-weight: 600; cursor: pointer;
      background: var(--bg-surface); border: 1px solid var(--border-subtle); color: var(--text-secondary);
      transition: background-color 0.15s ease, border-color 0.15s ease, color 0.15s ease;
      &:hover { border-color: var(--apex-primary); color: var(--text-primary); }
      &.active { background: var(--apex-primary); border-color: var(--apex-primary); color: #ffffff; }
    }
    @media print {
      @page { size: letter landscape; margin: 10mm; }
    }
  `]
})
export class EnraizamientoComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly auth = inject(AuthService);
  private readonly modal = inject(ConfirmModalService);
  private readonly toastSvc = inject(ToastService);
  readonly canReabrirAprobada = computed(() =>
    ['super admin', 'superadmin', 'super administrador', 'admin', 'administrador', 'planeador'].includes(
      (this.auth.user()?.rol || '').toLowerCase().trim()
    )
  );
  private readonly sanitizer = inject(DomSanitizer);
  @ViewChild('pdfFrame') pdfFrameRef?: ElementRef<HTMLIFrameElement>;
  readonly data = signal<any>(null);
  readonly tab = signal<'inventario' | 'plano' | 'trasplante' | 'historico'>('inventario');
  readonly planoData = signal<any>(null);
  readonly estadoSemana = computed<string>(() => this.planoData()?.estado_semana || 'SIN_INVENTARIO');
  readonly bloqueoInventarioAnterior = computed<boolean>(() => Boolean(this.planoData()?.bloqueo_inventario_anterior));
  readonly semanaAnteriorPendiente = computed<string>(() => String(this.planoData()?.semana_anterior_pendiente || ''));
  readonly moModalOpen = signal(false);
  readonly moLoading = signal(false);
  readonly moRows = signal<any[]>([]);
  readonly moMeses = signal<{ key: string; label: string }[]>([]);
  readonly moMesesSel = signal<string[]>([]);
  readonly moRowsFiltradas = computed(() => {
    const sel = this.moMesesSel();
    const rows = this.moRows();
    if (!sel.length) return rows;
    return rows.filter((r) => sel.includes(String(r['mes_key'] || '')));
  });
  readonly moTotales = computed(() => {
    const rows = this.moRowsFiltradas();
    const n = rows.length || 1;
    const opsSum = rows.reduce((s, r) => s + Number(r['operarios_requeridos'] || 0), 0);
    const brSum = rows.reduce((s, r) => s + Number(r['brecha_operarios'] || 0), 0);
    return {
      esq: rows.reduce((s, r) => s + Number(r['total_esquejes'] || 0), 0),
      band: rows.reduce((s, r) => s + Number(r['total_bandejas'] || 0), 0),
      camas: rows.reduce((s, r) => s + Number(r['total_camas'] || 0), 0),
      horasReq: rows.reduce((s, r) => s + Number(r['horas_requeridas'] || 0), 0),
      horasDisp: rows.reduce((s, r) => s + Number(r['horas_disponibles'] || 0), 0),
      opsProm: opsSum / n,
      brechaProm: brSum / n,
    };
  });
  readonly trasplanteData = signal<any>(null);
  readonly semSel = signal('');
  readonly verTodasSemanas = signal(false);
  private defaultSemAnchor = '';
  readonly semanasVisibles = computed<any[]>(() => {
    const list: any[] = this.planoData()?.semanas_disponibles || [];
    if (this.verTodasSemanas() || list.length <= 17) return list;
    const anchor = this.defaultSemAnchor || this.semSel();
    let idx = list.findIndex((s) => String(s['Semana_Enraizamiento']) === anchor);
    if (idx < 0) idx = Math.max(0, list.length - 12);
    const start = Math.max(0, idx - 4);
    const end = Math.min(list.length, idx + 13);
    const slice = list.slice(start, end);
    const cur = this.semSel();
    if (cur && !slice.some((s) => String(s['Semana_Enraizamiento']) === cur)) {
      const curItem = list.find((s) => String(s['Semana_Enraizamiento']) === cur);
      if (curItem) return [curItem, ...slice];
    }
    return slice;
  });
  readonly invEdit = signal<any[]>([]);
  readonly ejecEdit = signal<any[]>([]);
  readonly msg = signal('');
  private msgTimer: ReturnType<typeof setTimeout> | null = null;

  private setMsg(text: string, autoClearMs = 5000): void {
    if (this.msgTimer) {
      clearTimeout(this.msgTimer);
      this.msgTimer = null;
    }
    this.msg.set(text);
    if (text) {
      if (text.toLowerCase().includes('error')) this.toastSvc.error(text);
      else this.toastSvc.success(text);
    }
    if (text && autoClearMs > 0) {
      this.msgTimer = setTimeout(() => {
        if (this.msg() === text) this.msg.set('');
        this.msgTimer = null;
      }, autoClearMs);
    }
  }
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
    const low = e.toLowerCase();
    if (low.includes('descart')) return 'Descarte';
    if (low.includes('retener') || low.includes('frío') || low.includes('frio')) return 'Retener Frío';
    if (low.startsWith('reprog') || low.includes('reprog')) return 'Reprogramar';
    if (low.startsWith('remanente')) return 'Remanente';
    if (low.startsWith('excedente')) return 'Excedente';
    if (low.startsWith('en tolerancia')) return 'En tolerancia';
    if (low.includes('cubierto') || low.includes('óptimo') || low.includes('optimo')) return 'Cubierto';
    return e.length > 22 ? e.slice(0, 20) + '…' : e;
  }

  formatHistCol(col: string): string {
    const labels: Record<string, string> = {
      Semana_Enraizamiento: 'Sem. Enraiz.',
      Semana_Siembra: 'Sem. Siembra',
      Cumplimiento_Pct: 'Cumpl. %',
      Diferencia_Ejecucion: 'Dif. Ejecución',
      DIFERENCIA_EJECUCION: 'Dif. Ejecución',
      Esquejes_Programados: 'Esq. Prog.',
      Esquejes_Reales: 'Esq. Reales',
      Esquejes_Requeridos: 'Esq. Req.',
      Esquejes_Recepcion: 'Recepción',
      Bandejas_Programadas: 'Band. Prog.',
      Bandejas_Reales: 'Band. Reales',
      Stock_Cuarto_Frio: 'Stock Frío',
      Bajas_Descartes: 'Bajas',
      Dia_Clavado: 'Día',
      Fecha_Registro: 'Fecha Reg.',
      Bloque_Destino: 'Bloque',
    };
    return labels[col] ?? col.replace(/_/g, ' ');
  }

  isHistNumCol(col: string): boolean {
    return /esqueje|bandeja|stock|bajas|cumplimiento|pct|saldo|total|camas|diferencia/i.test(col);
  }

  formatHistCell(col: string, val: unknown): string {
    if (val === null || val === undefined || val === '') return '-';
    if (/^semana_/i.test(col)) return this.fmtSem(String(val));
    if (this.isHistNumCol(col)) {
      const n = Number(val);
      if (!Number.isFinite(n)) return String(val);
      if (/cumplimiento|pct/i.test(col)) return `${n.toLocaleString('es-CO', { minimumFractionDigits: 1, maximumFractionDigits: 1 })}%`;
      return this.fmtInt(n);
    }
    return String(val);
  }
  readonly pdfLoading = signal(false);
  readonly pdfModalOpen = signal(false);
  readonly pdfTitle = signal('');
  readonly pdfSafeUrl = signal<SafeResourceUrl | null>(null);
  private pdfBlobUrl = '';
  private pdfFilename = 'Plano.pdf';

  opFijos = 4;
  opRefuerzo = 0;
  opAprendizaje = 0;
  rendFijo = 2500;
  modoPlan = 'Normal (Según Plan Semanal)';
  baseCapacidad = 'std_5200';
  readonly bloquesDisponibles = ['Bloque 01', 'Bloque 02', 'Bloque 03', 'Bloque 04', 'Bloque 05', 'Bloque 06'];

  readonly showAddExtra = signal(false);
  extraVar = '';
  extraDia = 'Lunes';
  extraEsquejes = 5200;

  readonly showAddInvExtra = signal(false);
  invExtraVar = '';
  invExtraFrio = 0;
  invExtraRec = 0;

  readonly histData = signal<any>(null);
  readonly histTipo = signal('Cierres Semanales Consolidados (Aprobados)');
  readonly histSem = signal('');
  readonly histVar = signal('');
  readonly histEditMode = signal(false);

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;

  // Partidas = filas del plano (una variedad puede partirse en varios sublotes por cosecha/siembra);
  // variedades = valores distintos de Variedad. Para rotular el total como "N partidas · M variedades".
  contarVariedades(rows: any[] | null | undefined): number {
    return new Set((rows || []).map((r: any) => String(r?.['Variedad'] ?? '').trim()).filter(Boolean)).size;
  }
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly compensacionActiva = computed(() => {
    const rows = this.invEdit();
    return Math.floor(rows.reduce((s: number, r: any) => s + Math.abs(Number(r['Compensacion_Volumen'] || 0)), 0) / 2);
  });

  readonly planoDetallado = computed(() => this.planoData()?.plano_detallado || []);
  // SOP-LOGIC-07b: resumen del nivelado de banco del horizonte (tope/día, días sobre tope por decidir,
  // esquejes sin fecha viable, avisos de capacidad, estado del cálculo). La API lo rotula; no se deduce aquí.
  readonly reporteBanco = computed<any>(() => this.planoData()?.reporte_banco_07b || null);

  readonly siembraRows = computed(() => this.trasplanteData()?.plano_siembra || []);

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

  readonly totalEsquejesPlano = computed(() => Number(this.planoData()?.['kpis_tab2']?.['programa_semanal'] || 0));
  readonly totalBandejasPlano = computed(() => Number(this.planoData()?.['kpis_tab2']?.['total_bandejas'] || 0));
  readonly camasEstandarTab1 = computed(() => {
    const k = this.planoData()?.['kpis_tab1'];
    const esq = Number(k?.['programado_plano'] || 0);
    const std = Number(this.planoData()?.['constantes']?.['esquejes_por_cama'] || 5200);
    return esq > 0 && std > 0 ? Math.round(esq / std) : Number(k?.['total_camas'] || 0);
  });

  // ENR-SALDO-01: relacion programa a clavar vs plan de la semana (menor/igual/mayor),
  // calculada; el motivo (techo/camas/material) solo si el programa es MENOR.
  readonly programaVsPlanTexto = computed(() => {
    const k = this.planoData()?.['kpis_tab1'];
    if (!k) return '';
    const prog = Number(k['programa_a_clavar'] || 0);
    const plan = Number(k['plan_semana'] || 0);
    if (plan <= 0) return '';
    if (prog > plan) return `El programa a clavar (${fmtInt(prog)} esq.) supera el plan de la semana (${fmtInt(plan)} esq.).`;
    if (prog < plan) return `El programa a clavar (${fmtInt(prog)} esq.) es menor que el plan de la semana (${fmtInt(plan)} esq.) por techo S&OP, camas o material.`;
    return `El programa a clavar cubre el plan de la semana (${fmtInt(plan)} esq.).`;
  });

  // ENR-SALDO-01: texto compacto de variedades con pedido pero sin plan de produccion esa semana.
  readonly pedidoSinPlanTexto = computed(() => {
    const det = (this.planoData()?.['kpis_tab1']?.['pedido_sin_plan_detalle'] || []) as Array<Record<string, unknown>>;
    if (!det.length) return '';
    return det.slice(0, 8)
      .map(d => `${d['variedad']} (${fmtInt(Number(d['esquejes'] || 0))})`)
      .join(' · ') + (det.length > 8 ? ' …' : '');
  });

  readonly invTotales = computed(() => {
    const rows = this.invFiltrado();
    return {
      req: rows.reduce((s, r) => s + Number(r['Esquejes_Requeridos'] || 0), 0),
      cf: rows.reduce((s, r) => s + Number(r['Stock_Cuarto_Frio'] || 0), 0),
      rec: rows.reduce((s, r) => s + Number(r['Esquejes_Recepcion'] || 0), 0),
      bajas: rows.reduce((s, r) => s + Number(r['Bajas_Descartes'] || 0), 0),
      disp: rows.reduce((s, r) => s + ((+r['Stock_Cuarto_Frio'] || 0) + (+r['Esquejes_Recepcion'] || 0) - (+r['Bajas_Descartes'] || 0)), 0),
      dif: rows.reduce((s, r) => s + Number(r['Diferencia_Saldo'] || 0), 0),
      comp: rows.reduce((s, r) => s + Number(r['Compensacion_Volumen'] || 0), 0),
      reprog: rows.reduce((s, r) => s + Number(r['Reprogramado_Siguiente_Semana'] || 0), 0),
      retenerFrio: rows.reduce((s, r) => s + Number(r['Retener_Frio_1W'] || 0), 0),
      descarteSug: rows.reduce((s, r) => s + Number(r['Descarte_Sugerido_Frio'] || 0), 0),
    };
  });

  readonly planoTotales = computed(() => {
    const pt = this.planoData()?.['plano_totales'];
    return {
      esq: Number(pt?.esq || 0),
      band: Number(pt?.band || 0),
      camas: Number(pt?.camas || 0),
      camasFisicas: Number(pt?.camas_fisicas || 0),
      tallos: Number(pt?.tallos || 0),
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
    const rows = this.siembraRows();
    return {
      band: rows.reduce((s: number, r: any) => s + Number(r['Bandejas_112'] || 0), 0),
      plantas: rows.reduce((s: number, r: any) => s + Number(r['Plantas_Sembradas'] || r['Esquejes'] || 0), 0),
      camas: rows.reduce((s: number, r: any) => s + Number(r['Camas_Campo'] || 0), 0),
      camasFisicas: rows.reduce((s: number, r: any) => s + Number(r['Camas_Fisicas'] || r['Camas_Campo'] || 0), 0),
    };
  });

  readonly chartOpt = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const rows = d.por_semana || [];
    const { axisClr, gridClr, plan, positive, tpCap, yAxisFormatCompact } = chartTheme(dark);
    const pd = this.planoData();
    const glCapCama = (pd?.goal_lines || d.goal_lines || []).find((g: any) => g.id === 'capacidad_cama_esquejes');
    return {
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 54, right: 16, top: 30, bottom: 24 },
      xAxis: { type: 'category', data: rows.map((x: any) => x.semana), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', axisLabel: { color: axisClr, formatter: yAxisFormatCompact }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'Programado', type: 'bar', itemStyle: { color: plan, borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => `${Math.round(Number(p.value || 0) / 1000)}k` },
          data: rows.map((x: any) => Math.round(Number(x.programados ?? 0))),
          ...(glCapCama ? {
            markLine: {
              symbol: 'none', silent: true, animation: false,
              label: { show: false },
              lineStyle: goalLineStyleForKind(glCapCama.kind, tpCap),
              data: [{ yAxis: glCapCama.value }],
            },
          } : {}),
        },
        { name: 'Real', type: 'bar', itemStyle: { color: positive, borderRadius: [4, 4, 0, 0] }, label: { show: true, position: 'top', color: axisClr, fontSize: 9.5, formatter: (p: any) => `${Math.round(Number(p.value || 0) / 1000)}k` }, data: rows.map((x: any) => Math.round(Number(x.reales ?? 0))) },
      ],
    };
  });

  readonly errorMsg = signal<string | null>(null);
  readonly subErr = signal<string | null>(null);
  private readonly loadPlano$ = new Subject<{ sem?: string; recargarInv: boolean; recargarEjec: boolean }>();
  private readonly loadTrasplante$ = new Subject<string | undefined>();
  private readonly loadHist$ = new Subject<string>();

  constructor() {
    this.loadPlano$
      .pipe(
        switchMap(({ sem, recargarInv, recargarEjec }) => {
          this.errorMsg.set(null);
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
            switchMap((res) => of({ res, recargarInv, recargarEjec })),
            catchError(() => {
              this.errorMsg.set('No se pudo cargar el plano de Enraizamiento. Verifica la conexión.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((payload) => {
        if (!payload) return;
        const { res, recargarInv, recargarEjec } = payload;
        this.planoData.set(res);
        if (res?.semana) {
          if (!this.defaultSemAnchor) this.defaultSemAnchor = String(res.semana);
          this.semSel.set(res.semana);
        }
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
        if (recargarInv) this.setMsg('Inventario restaurado desde plano teórico');
        if (recargarEjec) this.setMsg('Planilla restaurada desde plano semanal');
      });

    this.loadTrasplante$
      .pipe(
        switchMap((sem) => {
          this.subErr.set(null);
          return this.api.getEnraizamientoTrasplante(sem).pipe(
            catchError(() => {
              this.subErr.set('No se pudo cargar Trasplante a Campo (W+3). Verifica la conexión.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => { if (res) this.trasplanteData.set(res); });

    this.loadHist$
      .pipe(
        switchMap((tipo) => {
          this.subErr.set(null);
          return this.api.getEnraizamientoHistorico(tipo).pipe(
            catchError(() => {
              this.subErr.set('No se pudo cargar Histórico y Trazabilidad. Verifica la conexión.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => { if (res) this.histData.set(res); });
  }

  ngOnInit(): void {
    this.errorMsg.set(null);
    this.api.getEnraizamiento().pipe(
      catchError(() => {
        this.errorMsg.set('No se pudo cargar Enraizamiento. Verifica la conexión con el servidor.');
        return of(null);
      }),
    ).subscribe(res => { if (res) this.data.set(res); });
    this.cargarPlano();
  }

  cambiarSemana(sem: string): void {
    this.setMsg('');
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
        this.msg.set(`Corrección histórica guardada (${fmtSem(this.histSem())})`);
        this.cargarHistorico();
      },
      error: (err) => { this.saving.set(false); this.msg.set(err?.error?.detail || 'Error al guardar corrección'); },
    });
  }

  copiarRecepcionDelPlano(): void {
    const rows = this.invEdit().map((r: any) => ({
      ...r,
      Esquejes_Recepcion: Number(r['Esquejes_Requeridos'] || 0),
    }));
    this.invEdit.set(rows);
    this.setMsg('Recepción copiada del plano (sin guardar)');
  }

  onEsquejesRealChange(row: any, val: any): void {
    const esq = Math.max(0, Math.round(Number(val) || 0));
    const esqBandeja = Number(this.planoData()?.['constantes']?.['esquejes_por_bandeja'] || 112);
    row['Esquejes_Reales'] = esq;
    row['Bandejas_Reales'] = Math.round(esq / esqBandeja);
  }

  agregarVariedadExtra(): void {
    if (!this.extraVar) return;
    const cat = (this.planoData()?.catalogo_variedades || []).find((v: any) => v['Variedad'] === this.extraVar) || {};
    const esq = Math.max(1, Math.round(Number(this.extraEsquejes || 1)));
    const esqBandeja = Number(this.planoData()?.['constantes']?.['esquejes_por_bandeja'] || 112);
    const ban = Math.round(esq / esqBandeja);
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

  agregarVariedadInventario(): void {
    const varName = this.invExtraVar || (this.planoData()?.catalogo_variedades?.[0]?.['Variedad'] || '');
    if (!varName) return;
    const frio = Math.max(0, Math.round(Number(this.invExtraFrio || 0)));
    const rec = Math.max(0, Math.round(Number(this.invExtraRec || 0)));
    const list = this.invEdit().map((r: any) => ({ ...r }));
    const existing = list.find((r: any) => String(r['Variedad'] || '').toLowerCase() === varName.toLowerCase());
    if (existing) {
      existing['Stock_Cuarto_Frio'] = Number(existing['Stock_Cuarto_Frio'] || 0) + frio;
      existing['Esquejes_Recepcion'] = Number(existing['Esquejes_Recepcion'] || 0) + rec;
      this.invEdit.set(list);
      this.showAddInvExtra.set(false);
      this.setMsg(`Stock sumado a ${existing['Variedad']} (pulsa Guardar Recepción)`);
      return;
    }
    const cat = (this.planoData()?.catalogo_variedades || []).find((v: any) => v['Variedad'] === varName) || {};
    const disp = frio + rec;
    this.invEdit.set([
      ...list,
      {
        Flor: cat['Flor'] || 'Daisy',
        Color: cat['Color'] || 'Mix',
        Variedad: varName,
        Esquejes_Requeridos: 0,
        Stock_Cuarto_Frio: frio,
        Esquejes_Recepcion: rec,
        Bajas_Descartes: 0,
        Total_Disponible: disp,
        Diferencia_Saldo: disp,
        Compensacion_Volumen: 0,
        Reprogramado_Siguiente_Semana: 0,
        Retener_Frio_1W: 0,
        Descarte_Sugerido_Frio: 0,
        Estado_Disponibilidad: disp > 0 ? 'Excedente' : 'Pendiente',
        Observaciones: 'Variedad agregada manualmente a inventario',
      },
    ]);
    this.showAddInvExtra.set(false);
    this.invExtraFrio = 0;
    this.invExtraRec = 0;
    this.setMsg(`Variedad agregada al inventario: ${varName} (pulsa Guardar Recepción)`);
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
        this.invEditMode.set(false);
        this.showAddInvExtra.set(false);
        this.setMsg('Inventario guardado en SQLite');
        this.cargarPlano(this.semSel());
      },
      error: (err) => { this.saving.set(false); this.setMsg(err?.error?.detail || 'Error al guardar inventario'); },
    });
  }

  fijarPlano(): void {
    this.saving.set(true);
    this.api.fijarPlanoEnraizamiento(this.semSel()).subscribe({
      next: () => {
        this.saving.set(false);
        this.setMsg('Plano fijado y congelado');
        this.cargarPlano(this.semSel());
      },
      error: (err) => { this.saving.set(false); this.setMsg(err?.error?.detail || 'Error al fijar plano'); },
    });
  }

  reabrirPlano(): void {
    this.saving.set(true);
    this.api.reabrirPlanoEnraizamiento(this.semSel()).subscribe({
      next: () => {
        this.saving.set(false);
        this.ejecEditMode.set(false);
        this.setMsg('Plano reabierto en modo borrador');
        this.cargarPlano(this.semSel());
      },
      error: (err) => { this.saving.set(false); this.setMsg(err?.error?.detail || 'No se pudo reabrir'); },
    });
  }

  async reabrirSemanaAprobada(): Promise<void> {
    const motivo = await this.modal.prompt({
      title: `Reapertura excepcional (${fmtSem(this.semSel())})`,
      message: 'Ingresa el motivo detallado para reabrir esta semana aprobada (quedará registrado en la Bitácora de Auditoría):',
      placeholder: 'Ej. Operario omitió variedad extemporánea en clavado...',
      minLength: 8,
      confirmText: 'Reabrir Semana',
    });
    if (!motivo) return;
    this.saving.set(true);
    this.api.reabrirSemanaAprobadaEnraizamiento(this.semSel(), motivo).subscribe({
      next: () => {
        this.saving.set(false);
        this.ejecEditMode.set(true);
        this.setMsg('Semana reabierta (auditado). Ya puedes usar "+ Variedad" y volver a aprobar');
        this.cargarPlano(this.semSel());
        this.api.getEnraizamiento().subscribe(res => this.data.set(res));
      },
      error: (err) => { this.saving.set(false); this.setMsg(err?.error?.detail || 'No se pudo reabrir la semana aprobada'); },
    });
  }

  guardarEjecucion(): void {
    this.saving.set(true);
    this.api.guardarEjecucionEnraizamiento(this.semSel(), this.ejecEdit()).subscribe({
      next: () => {
        this.saving.set(false);
        this.ejecEditMode.set(false);
        this.setMsg('Ejecución guardada en SQLite');
        this.cargarPlano(this.semSel());
        this.api.getEnraizamiento().subscribe(res => this.data.set(res));
      },
      error: (err) => { this.saving.set(false); this.setMsg(err?.error?.detail || 'Error al guardar ejecución'); },
    });
  }

  async aprobarEjecucion(): Promise<void> {
    const ok = await this.modal.confirm({
      title: `Aprobar y cerrar ${fmtSem(this.semSel())}`,
      message: 'Esto descontará el inventario de cuarto frío y habilitará la semana siguiente. ¿Deseas continuar?',
      confirmText: 'Aprobar y Cerrar',
    });
    if (!ok) return;
    this.saving.set(true);
    this.api.aprobarEjecucionEnraizamiento(this.semSel(), this.ejecEdit()).subscribe({
      next: () => {
        this.saving.set(false);
        this.ejecEditMode.set(false);
        this.setMsg('Semana aprobada e inventario descontado');
        this.cargarPlano(this.semSel());
        this.api.getEnraizamiento().subscribe(res => this.data.set(res));
      },
      error: (err) => { this.saving.set(false); this.setMsg(err?.error?.detail || 'Error al aprobar ejecución'); },
    });
  }

  toggleMoMes(key: string): void {
    const cur = this.moMesesSel();
    this.moMesesSel.set(cur.includes(key) ? cur.filter((k) => k !== key) : [...cur, key]);
  }

  abrirProyeccionManoObra(): void {
    this.moModalOpen.set(true);
    this.moRows.set([]);
    this.moMesesSel.set([]);
    this.api.getProyeccionManoObra(this.semSel(), 52).subscribe({
      next: (res) => {
        this.moMeses.set(res?.meses_disponibles || []);
      },
      error: () => {
        this.setMsg('Error al cargar meses de proyección');
      },
    });
  }

  calcularProyeccionMo(): void {
    const sel = this.moMesesSel();
    if (!sel.length) return;
    this.moLoading.set(true);
    this.api.getProyeccionManoObra(this.semSel(), 52, sel.join(',')).subscribe({
      next: (res) => {
        this.moLoading.set(false);
        this.moRows.set(res?.rows || []);
      },
      error: () => {
        this.moLoading.set(false);
        this.moRows.set([]);
        this.setMsg('Error al calcular proyección de mano de obra');
      },
    });
  }

  imprimirProyeccionMo(): void {
    const rows = this.moRowsFiltradas();
    if (!rows.length) return;
    this.pdfLoading.set(true);
    this.pdfTitle.set(`Proyección Semanal de Mano de Obra — ${fmtSem(this.semSel())}`);
    this.pdfFilename = `Proyeccion_MO_${this.semSel()}.pdf`;
    this.api.descargarProyeccionManoObraPdf(this.semSel(), this.moMesesSel()).subscribe({
      next: (blob) => {
        this.pdfLoading.set(false);
        if (this.pdfBlobUrl) URL.revokeObjectURL(this.pdfBlobUrl);
        this.pdfBlobUrl = URL.createObjectURL(blob);
        this.pdfSafeUrl.set(this.sanitizer.bypassSecurityTrustResourceUrl(this.pdfBlobUrl));
        this.moModalOpen.set(false);
        this.pdfModalOpen.set(true);
      },
      error: () => {
        this.pdfLoading.set(false);
        this.setMsg('Error al generar PDF de Proyección M.O.');
      },
    });
  }

  abrirVistaPreviaPdf(tipo: 'enraizamiento' | 'siembra'): void {
    this.setMsg('');
    this.pdfLoading.set(true);
    const semSiembra = this.trasplanteData()?.semana_siembra || this.semSel();
    const req$ = tipo === 'enraizamiento'
      ? this.api.descargarPlanoEnraizamientoPdf(this.semSel())
      : this.api.descargarPlanoSiembraPdf(semSiembra);
    this.pdfTitle.set(
      tipo === 'enraizamiento'
        ? `Plano Oficial de Enraizamiento — ${fmtSem(this.semSel())}`
        : `Plano Operativo de Siembra (W+3) — ${fmtSem(this.trasplanteData()?.semana_siembra || this.semSel())}`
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
        this.moModalOpen.set(false);
        this.pdfModalOpen.set(true);
        if (tipo === 'enraizamiento') {
          this.cargarPlano(this.semSel());
        }
      },
      error: () => {
        this.pdfLoading.set(false);
        this.setMsg('Error al generar vista previa PDF');
      },
    });
  }

  imprimirPdfVisor(): void {
    if (this.pdfBlobUrl) {
      const tab = window.open(this.pdfBlobUrl, '_blank');
      if (tab) {
        setTimeout(() => this.cerrarPdfVisor(), 1500);
        return;
      }
    }
    const win = this.pdfFrameRef?.nativeElement?.contentWindow;
    if (win) {
      try {
        win.focus();
        win.print();
      } catch {
        this.confirmarDescargaPdf();
      }
    }
  }

  confirmarDescargaPdf(): void {
    if (!this.pdfBlobUrl) return;
    const a = document.createElement('a');
    a.href = this.pdfBlobUrl;
    a.download = this.pdfFilename;
    a.click();
    setTimeout(() => this.cerrarPdfVisor(), 150);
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

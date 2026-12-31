import { ChangeDetectionStrategy, Component, DestroyRef, Input, OnInit, computed, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { forkJoin } from 'rxjs';
import { SopApiService } from '../../core/services/sop-api.service';
import { AuthService } from '../../core/services/auth.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ToastService } from '../../shared/toast/toast.service';
import { ConfirmModalService } from '../../shared/confirm-modal/confirm-modal.service';

@Component({
  selector: 'app-mipe-pro-panel',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent],
  template: `
    <div class="mp-wrap">
      @if (loading()) {
        <div class="apex-card mp-loader"><app-sprout-loader size="md" label="Cargando MIPE Pro..." /></div>
      } @else if (sub() === 'tanques') {
        @if (mipeBase(); as mb) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Órdenes Totales" [value]="fmtInt(mb.kpis.total)" delta="MIPE Pro" status="neutral" />
            <app-kpi-card label="Programadas" [value]="fmtInt(mb.kpis.programadas)" delta="Pendientes" status="warning" />
            <app-kpi-card label="Aplicadas" [value]="fmtInt(mb.kpis.aplicadas)" delta="Ejecutadas" status="optimal" />
            <app-kpi-card label="% Cumplimiento" [value]="fmtDec1(mb.kpis.cumplimiento_pct) + '%'" delta="Meta ≥ 90%" [status]="mb.kpis.cumplimiento_pct >= 90 ? 'optimal' : 'warning'" />
          </div>
        }

        <div class="mp-split">
          <!-- Armador de Tanque Multi-Producto -->
          <div class="apex-card">
            <div class="sec-head">
              <h3>Programar Tanque / Mezcla</h3>
              <div class="act-btns">
                <button type="button" class="apex-btn btn-xs" title="Programación rápida de B-NINE por bloque" (click)="abrirBnine()">Programar B-NINE</button>
                <button type="button" class="apex-btn btn-xs" (click)="showConfigModal.set(true)">Config. Reportes</button>
                <button type="button" class="apex-btn btn-xs" title="Propone el producto aprobado menos usado en las últimas 3 semanas del bloque" (click)="pedirSugerenciaLru()">Sugerir producto</button>
              </div>
            </div>

            @if (lruData(); as lru) {
              @if (lru.alerta_frac) {
                <div class="retry-banner warn" role="alert">
                  <span>{{ lru.alerta_mensaje }}</span>
                </div>
              }
              @if (lru.sugerencias?.length) {
                <div class="lru-box">
                  <small>Productos sugeridos, bloque {{ lru.bloque }}:</small>
                  <div class="lru-chips">
                    @for (sg of lru.sugerencias.slice(0, 5); track sg.producto) {
                      <button type="button" class="apex-btn" (click)="aplicarSugerencia(sg)">
                        {{ sg.producto }} @if (sg.frac_irac) { ({{ sg.frac_irac }}) }
                      </button>
                    }
                  </div>
                </div>
              }
            }

            <div class="mp-grid-3">
              <label class="fld">
                <span>Fecha <small class="sem-tag">S{{ fechaInfo(tanqueForm.fecha_programada).yyww }} · {{ fechaInfo(tanqueForm.fecha_programada).dia }}</small></span>
                <input type="date" [(ngModel)]="tanqueForm.fecha_programada" (ngModelChange)="fechaOrdenDia = $event" />
              </label>
              <label class="fld"><span>Hora</span><input type="time" [(ngModel)]="tanqueForm.hora_programada" /></label>
              <label class="fld">
                <span>Bloque *</span>
                <select [(ngModel)]="tanqueForm.bloque" (ngModelChange)="onBloqueChange($event, 'tanque')">
                  @for (b of bloques(); track b) { <option [value]="b">{{ b }}</option> }
                </select>
              </label>
              <label class="fld"><span>Edad (sem)</span><input type="number" min="0" [(ngModel)]="tanqueForm.edad_cultivo_sem" /></label>
              <label class="fld"><span>Camas</span><input type="number" min="1" [(ngModel)]="tanqueForm.num_camas" /></label>
              <label class="fld"><span>L / Cama</span><input type="number" min="0.5" step="0.5" [(ngModel)]="tanqueForm.vol_por_cama_l" /></label>
              <label class="fld"><span>Equipo</span><input type="text" list="mp-equipos-list" [(ngModel)]="tanqueForm.equipo" /></label>
              <label class="fld"><span>Dirección</span><input type="text" list="mp-direcciones-list" [(ngModel)]="tanqueForm.direccion" /></label>
              <label class="fld"><span>Bombero</span><input type="text" list="mp-bomberos-list" placeholder="Operario" [(ngModel)]="tanqueForm.bombero" /></label>
            </div>

            <div class="vol-pill">
              <span>Volumen Agua Estimado: <strong class="tabular-nums">{{ fmtDec1((tanqueForm.num_camas * tanqueForm.vol_por_cama_l) + (tanqueForm.sobrante_l || 0)) }} L</strong></span>
              <div class="act-btns">
                <label class="sobr-lbl">Sobrante (L) <input type="number" min="0" step="5" [(ngModel)]="tanqueForm.sobrante_l" /></label>
                <button type="button" class="apex-btn" (click)="agregarLineaMezcla()">+ Producto</button>
              </div>
            </div>

            @if (fracAlertasForm().length) {
              <div class="retry-banner warn" role="alert">
                <span>{{ fracAlertasForm().join(' | ') }}</span>
              </div>
            }

            <div class="mix-lines">
              <div class="mix-hdr">
                <span>Producto comercial *</span>
                <span>Plaga / Blanco</span>
                <span>Dosis/L</span>
                <span>FRAC</span>
                <span>PR (h)</span>
                <span></span>
              </div>
              @for (ln of mezclaLineas(); track $index) {
                <div class="mix-row">
                  <input type="text" list="mp-cat-list" placeholder="Producto comercial *" [(ngModel)]="ln.producto_ingrediente" (ngModelChange)="onProductoSelect(ln, $event)" />
                  <input type="text" list="mp-blancos-list" placeholder="Plaga / Blanco" [(ngModel)]="ln.objetivo_plaga" />
                  <input type="number" min="0" step="0.1" placeholder="Dosis/L" [(ngModel)]="ln.dosis_litro" />
                  <input type="text" placeholder="FRAC" [(ngModel)]="ln.frac_irac" />
                  <input type="number" min="0" placeholder="PR(h)" [(ngModel)]="ln.periodo_reentrada_h" />
                  @if (mezclaLineas().length > 1) {
                    <button type="button" class="apex-btn" (click)="quitarLineaMezcla($index)">×</button>
                  }
                </div>
              }
              <datalist id="mp-cat-list">
                @for (p of catalogo(); track p.id) { <option [value]="p.producto_comercial"></option> }
              </datalist>
              <datalist id="mp-blancos-list">
                @for (b of blancosCatalogo(); track b) { <option [value]="b"></option> }
              </datalist>
              <datalist id="mp-equipos-list">
                @for (e of equiposCatalogo(); track e) { <option [value]="e"></option> }
              </datalist>
              <datalist id="mp-direcciones-list">
                @for (d of direccionesCatalogo(); track d) { <option [value]="d"></option> }
              </datalist>
              <datalist id="mp-bomberos-list">
                @for (op of bomberosCatalogo(); track op) { <option [value]="op"></option> }
              </datalist>
            </div>

            <div class="act-end">
              <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarMezcla()">
                {{ saving() ? 'Guardando...' : 'Programar Tanque / Mezcla' }}
              </button>
            </div>
          </div>

          <!-- Lista de Tanques & Orden de Campo -->
          <div class="apex-card">
            <div class="sec-head">
              <h3>Tanques Programados ({{ tanques().length }})</h3>
              <div class="act-btns">
                <input type="date" class="sm-inp" [(ngModel)]="fechaOrdenDia" title="Fecha para Orden del Día / Etiquetas" />
                <button type="button" class="apex-btn btn-xs" (click)="imprimirOrdenDia()">Orden del Día</button>
                <button type="button" class="apex-btn btn-xs" (click)="imprimirEtiquetasDia()">Etiquetas 100×50</button>
              </div>
            </div>
            <div class="apex-table-wrap mp-tbl-wrap mp-tbl-tanques">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr><th>Fecha/Hora</th><th>Bloque</th><th>Mezcla &amp; Dosis</th><th class="num">Agua</th><th>Re-entrada</th><th>Estado</th><th>Acciones</th></tr>
                </thead>
                <tbody>
                  @for (t of tanques(); track t.mezcla_id) {
                    <tr>
                      <td>
                        <strong>{{ t.fecha_programada }}</strong><br />
                        <small>{{ t.hora_programada }} · S{{ fechaInfo(t.fecha_programada).yyww }} {{ fechaInfo(t.fecha_programada).dia.slice(0, 3) }}</small>
                      </td>
                      <td><strong>{{ t.bloque }}</strong><br /><small>{{ t.num_camas }} cam.</small></td>
                      <td>
                        @for (p of t.productos; track p.id) {
                          <div class="prod-line">{{ p.producto }} ({{ p.dosis }} · {{ fmtDec1(p.cantidad_producto) }}) @if (p.frac_irac) { <span class="frac-pill">FRAC {{ p.frac_irac }}</span> }</div>
                        }
                      </td>
                      <td class="num tabular-nums">{{ fmtDec1(t.volumen_agua_l) }} L</td>
                      <td><strong>{{ t.reentrada_segura_hora }}</strong></td>
                      <td>
                        <app-status-badge
                          [label]="t.estado"
                          [status]="t.estado === 'APLICADA' ? 'optimal' : (t.estado === 'CANCELADA' ? 'neutral' : 'warning')" />
                      </td>
                      <td>
                        <div class="tbl-acts">
                          <button type="button" class="apex-btn btn-xs" (click)="copiarMezcla(t)" title="Copiar mezcla al formulario">Copiar</button>
                          <button type="button" class="apex-btn btn-xs" (click)="imprimirOrdenCampo(t)">Orden</button>
                          <button type="button" class="apex-btn btn-xs" (click)="imprimirEtiquetas100x50([t])" title="Etiqueta térmica 100×50 mm">Etiq.</button>
                          @if (t.estado === 'PROGRAMADA') {
                            <button type="button" class="apex-btn primary btn-xs" (click)="cambiarEstadoTanque(t.ids, 'APLICADA')">Aplicada</button>
                            <button type="button" class="apex-btn btn-xs" (click)="cambiarEstadoTanque(t.ids, 'CANCELADA')">Cancelar</button>
                          }
                        </div>
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="7" class="u-empty-cell">Sin tanques programados todavía.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      } @else if (sub() === 'almacen') {
        <div class="apex-card mp-fill-card">
          <div class="sec-head">
            <h3>Orden Consolidada de Almacén (Órdenes PROGRAMADAS)</h3>
            <div class="act-btns">
              <input type="text" class="sm-inp" placeholder="Semana YYYYWW (opcional)" [(ngModel)]="semanaAlmacen" (keyup.enter)="cargarAlmacen()" />
              <button type="button" class="apex-btn" (click)="cargarAlmacen()">Filtrar</button>
              <button type="button" class="apex-btn primary" [disabled]="!almacenItems().length" (click)="imprimirOrdenAlmacen()">Imprimir Orden</button>
            </div>
          </div>
          <div class="apex-table-wrap mp-tbl-wrap mp-tbl-tall">
            <table class="apex-table compact-tbl">
              <thead>
                <tr><th>Producto Comercial</th><th>I.A.</th><th>Tox</th><th>FRAC / IRAC</th><th>Blanco</th><th class="num">PR (h)</th><th class="num">Cantidad Total</th><th class="num">Órdenes</th><th>Bloques</th><th>Fechas</th></tr>
              </thead>
              <tbody>
                @for (a of almacenItems(); track a.producto) {
                  <tr>
                    <td><strong>{{ a.producto }}</strong></td>
                    <td>{{ a.ingrediente_activo || '-' }}</td>
                    <td>{{ a.categoria_toxicologica || '-' }}</td>
                    <td>{{ a.frac_irac || '-' }}</td>
                    <td>{{ a.objetivos || '-' }}</td>
                    <td class="num tabular-nums">{{ a.reentrada_h || 4 }}h</td>
                    <td class="num tabular-nums"><strong>{{ fmtDec1(a.cantidad_total) }}</strong></td>
                    <td class="num tabular-nums">{{ a.ordenes }}</td>
                    <td>{{ a.bloques }}</td>
                    <td>{{ a.fechas }}</td>
                  </tr>
                } @empty {
                  <tr><td colspan="10" class="u-empty-cell">Sin insumos pendientes en órdenes PROGRAMADA.</td></tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      } @else if (sub() === 'calendario') {
        <div class="apex-card mp-fill-card">
          <div class="sec-head">
            <h3>Calendario de Aspersión MIPE</h3>
            <div class="act-btns">
              <button type="button" class="apex-btn btn-xs" [class.primary]="calModo() === 'semana'" (click)="calModo.set('semana')">Semanal</button>
              <button type="button" class="apex-btn btn-xs" [class.primary]="calModo() === 'mes'" (click)="calModo.set('mes')">Mensual</button>
              <button type="button" class="apex-btn btn-xs" (click)="moverCalendario(-1)" title="Periodo anterior">◀</button>
              <button type="button" class="apex-btn btn-xs" (click)="irHoyCalendario()">Hoy</button>
              <button type="button" class="apex-btn btn-xs" (click)="moverCalendario(1)" title="Periodo siguiente">▶</button>
              <input type="date" class="sm-inp" [ngModel]="calFechaRef()" (ngModelChange)="calFechaRef.set($event)" />
              <button type="button" class="apex-btn primary btn-xs" (click)="imprimirCalendario()">Imprimir Calendario</button>
            </div>
          </div>
          @if (calModo() === 'mes') {
            <div class="cal-weekdays" aria-hidden="true">
              <span>Lun</span><span>Mar</span><span>Mié</span><span>Jue</span><span>Vie</span><span>Sáb</span><span>Dom</span>
            </div>
          }
          <div class="cal-grid" [class.cal-month]="calModo() === 'mes'">
            @for (d of calendarioDias(); track d.fecha) {
              @if (d.isPad) {
                <div class="cal-day cal-pad" aria-hidden="true"></div>
              } @else {
                <div class="cal-day" [class.has-items]="d.tanques.length > 0">
                  <div class="cal-day-hdr">
                    <strong>{{ d.diaCorto }} {{ d.fecha.slice(5) }}</strong>
                    <small>S{{ fechaInfo(d.fecha).yyww }}</small>
                  </div>
                  <div class="cal-items">
                    @for (t of d.tanques; track t.mezcla_id) {
                      <div class="cal-item" [class.done]="t.estado === 'APLICADA'">
                        <div class="cal-item-top">
                          <strong>B{{ t.bloque }} · {{ t.hora_programada }}</strong>
                          <span>{{ fmtDec1(t.volumen_agua_l) }}L</span>
                        </div>
                        <div class="cal-item-prods">{{ resProductos(t) }}</div>
                        <small>Re-ent: {{ t.reentrada_segura_hora }} · {{ t.estado }}</small>
                      </div>
                    } @empty {
                      <div class="cal-empty">Sin aplicaciones</div>
                    }
                  </div>
                </div>
              }
            }
          </div>
        </div>
      } @else if (sub() === 'monitoreo') {
        @if (monData(); as mn) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Muestreos" [value]="fmtInt(mn.kpis.registros)" delta="Monitoreo semanal" status="neutral" />
            <app-kpi-card label="Prom. % Trips" [value]="fmtDec1(mn.kpis.prom_trips_pct) + '%'" delta="Incidencia" [status]="mn.kpis.prom_trips_pct <= 5 ? 'optimal' : 'warning'" />
            <app-kpi-card label="Prom. % Roya Blanca" [value]="fmtDec1(mn.kpis.prom_rb_pct) + '%'" delta="RB" [status]="mn.kpis.prom_rb_pct <= 2 ? 'optimal' : 'critical'" />
            <app-kpi-card label="Prom. % Botrytis" [value]="fmtDec1(mn.kpis.prom_bot_pct) + '%'" delta="BOT" [status]="mn.kpis.prom_bot_pct <= 3 ? 'optimal' : 'warning'" />
          </div>
        }
        <div class="mp-split">
          <div class="apex-card">
            <div class="sec-head"><h3>Registrar Monitoreo Semanal</h3></div>
            <div class="mp-grid-3">
              <label class="fld"><span>Fecha</span><input type="date" [(ngModel)]="monForm.fecha" /></label>
              <label class="fld">
                <span>Bloque *</span>
                <select [(ngModel)]="monForm.bloque" (ngModelChange)="onBloqueChange($event, 'mon')">
                  @for (b of bloques(); track b) { <option [value]="b">{{ b }}</option> }
                </select>
              </label>
              <label class="fld"><span>Edad (sem)</span><input type="number" min="1" [(ngModel)]="monForm.semana_cultivo" /></label>
              <label class="fld"><span>Camas</span><input type="number" min="0" [(ngModel)]="monForm.num_camas" /></label>
              <label class="fld"><span>% Trips</span><input type="number" min="0" step="0.1" [(ngModel)]="monForm.pct_trips" /></label>
              <label class="fld"><span>% Roya Blanca</span><input type="number" min="0" step="0.1" [(ngModel)]="monForm.pct_rb" /></label>
              <label class="fld"><span>% Botrytis</span><input type="number" min="0" step="0.1" [(ngModel)]="monForm.pct_bot" /></label>
              <label class="fld"><span>Estadio</span><input type="text" placeholder="Adulto / Larva" [(ngModel)]="monForm.estadio_predominante" /></label>
              <label class="fld"><span>Observaciones</span><input type="text" [(ngModel)]="monForm.observaciones" /></label>
            </div>
            <div class="act-end">
              <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarMonitoreo()">Guardar Monitoreo</button>
            </div>
          </div>

          <div class="apex-card">
            <div class="sec-head"><h3>Histórico de Incidencia por Bloque</h3></div>
            <div class="apex-table-wrap mp-tbl-wrap mp-tbl-tanques">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr><th>Fecha</th><th>Bloque</th><th class="num">Edad</th><th class="num">% Trips</th><th class="num">% RB</th><th class="num">% BOT</th><th>Estadio</th></tr>
                </thead>
                <tbody>
                  @for (r of monData()?.items || []; track r.id) {
                    <tr>
                      <td>{{ r.fecha }}</td>
                      <td><strong>{{ r.bloque }}</strong></td>
                      <td class="num tabular-nums">S{{ r.semana_cultivo }}</td>
                      <td class="num tabular-nums">{{ fmtDec1(r.pct_trips) }}%</td>
                      <td class="num tabular-nums">{{ fmtDec1(r.pct_rb) }}%</td>
                      <td class="num tabular-nums">{{ fmtDec1(r.pct_bot) }}%</td>
                      <td>{{ r.estadio_predominante || '-' }}</td>
                    </tr>
                  } @empty {
                    <tr><td colspan="7" class="u-empty-cell">Sin monitoreos registrados todavía.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      } @else {
        <div class="mp-split">
          <div class="apex-card">
            <div class="sec-head">
              <h3>Catálogo Oficial ICA ({{ catalogo().length }})</h3>
              <div class="act-btns">
                <label class="apex-toggle" title="Desbloquear edición del catálogo ICA y rotación">
                  <input type="checkbox" [checked]="catEditMode()" (change)="catEditMode.set($any($event.target).checked)" />
                  <span class="apex-toggle-track"></span>
                  <span class="apex-toggle-lbl">Edición</span>
                </label>
                @if (catEditMode()) {
                  <label class="apex-btn file-btn">
                    Importar .xlsx/.json
                    <input type="file" accept=".xlsx,.xls,.json" hidden (change)="onImportCatalogo($event)" />
                  </label>
                }
              </div>
            </div>
            @if (catEditMode()) {
              <div class="mp-grid-3">
                <label class="fld"><span>Producto *</span><input type="text" [(ngModel)]="catForm.producto_comercial" /></label>
                <label class="fld"><span>Tipo</span><input type="text" [(ngModel)]="catForm.tipo_producto" /></label>
                <label class="fld"><span>Ingrediente Activo</span><input type="text" [(ngModel)]="catForm.ingrediente_activo" /></label>
                <label class="fld"><span>Dosis / L</span><input type="number" step="0.1" [(ngModel)]="catForm.dosis_litro" /></label>
                <label class="fld"><span>FRAC / IRAC</span><input type="text" [(ngModel)]="catForm.frac_irac" /></label>
                <label class="fld"><span>Re-entrada (h)</span><input type="number" [(ngModel)]="catForm.periodo_reentrada_horas" /></label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarProducto()">Guardar Producto</button>
              </div>
            }
            <div class="apex-table-wrap mp-tbl-wrap" [class.mp-tbl-tall]="!catEditMode()">
              <table class="apex-table compact-tbl">
                <thead><tr><th>Producto</th><th>Tipo</th><th>FRAC</th><th class="num">Dosis/L</th><th class="num">PR(h)</th>@if (catEditMode()) { <th></th> }</tr></thead>
                <tbody>
                  @for (p of catalogo(); track p.id) {
                    <tr>
                      <td><strong>{{ p.producto_comercial }}</strong></td>
                      <td>{{ p.tipo_producto }}</td>
                      <td>{{ p.frac_irac || '-' }}</td>
                      <td class="num tabular-nums">{{ p.dosis_litro }}</td>
                      <td class="num tabular-nums">{{ p.periodo_reentrada_horas }}h</td>
                      @if (catEditMode()) {
                        <td><button type="button" class="apex-btn btn-xs" (click)="eliminarProducto(p.id, p.producto_comercial)">×</button></td>
                      }
                    </tr>
                  } @empty {
                    <tr><td [attr.colspan]="catEditMode() ? 6 : 5" class="u-empty-cell">Catálogo vacío. Activa Edición para importar Dosis (.xlsx) o excelDB (.json).</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>

          <div class="apex-card">
            <div class="sec-head">
              <h3>Matriz de Rotación ({{ rotacion().length }})</h3>
              @if (catEditMode()) {
                <label class="apex-btn file-btn">
                  Importar Rotación .xlsx
                  <input type="file" accept=".xlsx,.xls" hidden (change)="onImportRotacion($event)" />
                </label>
              }
            </div>
            <div class="apex-table-wrap mp-tbl-wrap mp-tbl-tall">
              <table class="apex-table compact-tbl">
                <thead><tr><th>Edad</th><th>Blanco / Plaga</th><th>Estadio</th><th>Producto Sugerido</th><th>Alternativo</th><th>FRAC</th></tr></thead>
                <tbody>
                  @for (r of rotacion(); track r.id) {
                    <tr>
                      <td><strong>S{{ r.semana_cultivo }}</strong></td>
                      <td>{{ r.blanco_plaga }}</td>
                      <td>{{ r.estadio || '-' }}</td>
                      <td><strong>{{ r.producto_sugerido }}</strong></td>
                      <td>{{ r.producto_alternativo || '-' }}</td>
                      <td>{{ r.frac_irac || '-' }}</td>
                    </tr>
                  } @empty {
                    <tr><td colspan="6" class="u-empty-cell">Sin reglas de rotación. Importa hoja Rotación (.xlsx).</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      }

      @if (showConfigModal()) {
        <div class="mp-modal-back" (click)="showConfigModal.set(false)">
          <div class="mp-modal apex-card" (click)="$event.stopPropagation()">
            <div class="sec-head">
              <h3>Configuración de Reportes MIPE ({{ api.sedeId() }})</h3>
              <button type="button" class="apex-btn btn-xs" (click)="showConfigModal.set(false)">×</button>
            </div>
            <div class="mp-grid-2">
              <label class="fld"><span>Cultivo</span><input type="text" [(ngModel)]="reportCfg.cultivo" /></label>
              <label class="fld">
                <span>Escala de Impresión (%)</span>
                <select [(ngModel)]="reportCfg.escala_pct">
                  <option [ngValue]="100">100%</option>
                  <option [ngValue]="90">90%</option>
                  <option [ngValue]="85">85%</option>
                  <option [ngValue]="80">80%</option>
                </select>
              </label>
              <label class="fld"><span>Jefe MIPE</span><input type="text" placeholder="Nombre Jefe MIPE" [(ngModel)]="reportCfg.jefe_mipe" /></label>
              <label class="fld"><span>Supervisor</span><input type="text" placeholder="Nombre Supervisor" [(ngModel)]="reportCfg.supervisor" /></label>
            </div>
            <label class="fld" style="margin-top:8px;">
              <span>Asperjadores (separados por coma)</span>
              <input type="text" placeholder="Operario 1, Operario 2..." [(ngModel)]="reportCfg.asperjadores" />
            </label>
            <div class="act-end">
              <button type="button" class="apex-btn" (click)="showConfigModal.set(false)">Cancelar</button>
              <button type="button" class="apex-btn primary" (click)="guardarReportCfg()">Guardar Configuración</button>
            </div>
          </div>
        </div>
      }

      @if (showBnineModal()) {
        <div class="mp-modal-back" (click)="showBnineModal.set(false)">
          <div class="mp-modal apex-card" (click)="$event.stopPropagation()">
            <div class="sec-head">
              <h3>Programación Rápida B-NINE por Bloque</h3>
              <button type="button" class="apex-btn btn-xs" (click)="showBnineModal.set(false)">×</button>
            </div>
            <div class="mp-grid-3">
              <label class="fld"><span>Fecha</span><input type="date" [(ngModel)]="bnineForm.fecha_programada" /></label>
              <label class="fld"><span>Hora</span><input type="time" [(ngModel)]="bnineForm.hora_programada" /></label>
              <label class="fld"><span>Dosis B-NINE (g/L)</span><input type="number" min="0.1" step="0.1" [(ngModel)]="bnineForm.dosis_litro" /></label>
              <label class="fld"><span>L / Cama</span><input type="number" min="0.5" step="0.5" [(ngModel)]="bnineForm.vol_por_cama_l" /></label>
              <label class="fld"><span>Sobrante (L)</span><input type="number" min="0" step="5" [(ngModel)]="bnineForm.sobrante_l" /></label>
              <label class="fld"><span>Bombero</span><input type="text" list="mp-bomberos-list" [(ngModel)]="bnineForm.bombero" /></label>
            </div>
            <div class="bn-head">
              <small>Selecciona los bloques a programar:</small>
              <div class="act-btns">
                <button type="button" class="apex-btn btn-xs" (click)="seleccionarTodosBnine(true)">Todos</button>
                <button type="button" class="apex-btn btn-xs" (click)="seleccionarTodosBnine(false)">Ninguno</button>
              </div>
            </div>
            <div class="bn-grid">
              @for (b of bloques(); track b) {
                <label class="bn-chip" [class.on]="bnineSel()[b]">
                  <input type="checkbox" [checked]="!!bnineSel()[b]" (change)="toggleBnineBloque(b)" />
                  <span>B{{ b }} <small>({{ camasBloque(b) }} cam.)</small></span>
                </label>
              }
            </div>
            <div class="act-end">
              <button type="button" class="apex-btn" (click)="showBnineModal.set(false)">Cancelar</button>
              <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="programarBnine()">
                {{ saving() ? 'Programando...' : 'Programar B-NINE Seleccionados' }}
              </button>
            </div>
          </div>
        </div>
      }
    </div>
  `,
  styles: [`
    :host, .mp-wrap, .mp-split > .apex-card, .mp-fill-card, .mix-lines, .cal-items, .lru-box, .cal-day, .cal-item { display: flex; flex-direction: column; }
    :host, .mp-wrap, .mp-fill-card { flex: 1 1 0%; min-height: 0; }
    .mp-wrap { gap: 10px; }
    .mp-subtabs, .act-btns, .lru-chips, .prod-line { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
    .mp-loader { display: flex; justify-content: center; padding: 36px; }
    .mp-split { display: grid; grid-template-columns: minmax(340px, 0.92fr) minmax(0, 1.28fr); gap: 12px; align-items: stretch; flex: 1 1 0%; min-height: 0; > .apex-card { min-width: 0; min-height: 0; } }
    .sec-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 30px; margin-bottom: 8px; flex-wrap: wrap; flex-shrink: 0; h3 { margin: 0; font-size: 14px; font-weight: 700; } }
    .mp-grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; }
    .mp-grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .fld { display: flex; flex-direction: column; gap: 3px; font-size: 11px; font-weight: 600; color: var(--text-secondary); }
    .fld input, .fld select, .mix-row input, .sm-inp { height: 30px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px; box-sizing: border-box; }
    .fld input, .fld select, .mix-row input { width: 100%; min-width: 0; }
    .vol-pill { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin: 8px 0 6px; padding: 6px 10px; border-radius: 8px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); font-size: 12px; strong { color: var(--tp-brand-primary); } }
    .sobr-lbl { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-secondary); input { width: 56px; height: 26px; padding: 0 6px; border-radius: 5px; border: 1px solid var(--border-strong); background: var(--bg-card); color: var(--text-primary); font-size: 11.5px; text-align: right; } }
    .mix-lines, .cal-items, .lru-box, .cal-day { gap: 5px; }
    .mix-hdr, .mix-row { display: grid; grid-template-columns: 1.55fr 1fr 0.68fr 0.58fr 0.58fr auto; gap: 5px; align-items: center; }
    .mix-hdr { font-size: 10.5px; font-weight: 700; color: var(--text-muted); padding: 0 2px; }
    .lru-box { margin-bottom: 8px; padding: 8px; border-radius: 8px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); small { font-size: 11px; color: var(--text-secondary); font-weight: 600; } }
    .act-end { display: flex; justify-content: flex-end; gap: 8px; margin-top: 10px; flex-shrink: 0; }
    .mp-tbl-wrap, .cal-grid { flex: 1 1 0%; min-height: 0; overflow: auto; margin-top: 4px; }
    .prod-line { font-size: 11.5px; line-height: 1.4; gap: 5px; }
    .frac-pill { padding: 1px 6px; border-radius: 999px; font-size: 10px; font-weight: 700; background: var(--bg-subtle); border: 1px solid var(--border-subtle); color: var(--tp-brand-primary); }
    /* UX-AUDIT-01 (6): los botones de ACCIONES (hasta 5 en filas PROGRAMADA) pueden envolver
       para no quedar cortados a la derecha. */
    .tbl-acts { display: flex; align-items: center; gap: 4px; flex-wrap: wrap; row-gap: 4px; }
    .btn-xs { height: 26px !important; padding: 0 8px !important; font-size: 11px !important; }
    .file-btn { cursor: pointer; }
    .sem-tag { color: var(--tp-brand-primary); font-weight: 700; }
    .cal-weekdays, .cal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 8px; margin-top: 4px; }
    .cal-weekdays { font-size: 11px; font-weight: 700; color: var(--text-muted); text-align: center; flex-shrink: 0; }
    .cal-grid.cal-month { align-content: start; grid-auto-rows: 138px; .cal-day { height: 138px; min-height: 138px; overflow: hidden; } .cal-items { flex: 1; min-height: 0; overflow-y: auto; } }
    .cal-day { border: 1px solid var(--border-subtle); border-radius: 8px; background: var(--bg-subtle); padding: 6px; min-height: 120px; &.has-items { background: var(--bg-card); border-color: var(--border-strong); } &.cal-pad { background: transparent; border-style: dashed; opacity: 0.35; } }
    .cal-day-hdr, .cal-item-top, .bn-head { display: flex; justify-content: space-between; align-items: center; gap: 4px; }
    .cal-day-hdr { font-size: 11.5px; border-bottom: 1px solid var(--border-subtle); padding-bottom: 4px; small { color: var(--text-muted); } }
    .cal-item { padding: 5px 6px; border-radius: 6px; border-left: 3px solid #d97706; background: var(--bg-subtle); font-size: 11px; gap: 2px; &.done { border-left-color: #16a34a; } }
    .cal-item-prods { font-weight: 600; color: var(--text-primary); }
    .cal-empty { font-size: 11px; color: var(--text-muted); text-align: center; padding: 12px 4px; }
    .mp-modal-back { position: fixed; inset: 0; background: rgba(15, 23, 42, .45); display: flex; align-items: center; justify-content: center; z-index: 1200; padding: 16px; }
    .mp-modal { width: min(560px, 100%); max-height: 90dvh; overflow: auto; }
    .bn-head { margin: 10px 0 6px; }
    .bn-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; max-height: 200px; overflow: auto; }
    .bn-chip { display: flex; align-items: center; gap: 5px; padding: 6px 8px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); font-size: 12px; cursor: pointer; &.on { border-color: var(--tp-brand-primary); background: rgba(22, 101, 52, 0.1); font-weight: 600; } }
    @media (max-width: 1120px) { .mp-split { grid-template-columns: 1fr; } .cal-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } .mp-tbl-wrap, .cal-grid { max-height: 460px; } }
    @media (max-width: 720px) { .mp-grid-3, .mp-grid-2, .mix-row, .bn-grid, .cal-grid { grid-template-columns: 1fr; } .mix-hdr { display: none; } }
  `],
})
export class MipeProPanelComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly confirm = inject(ConfirmModalService);
  private readonly destroyRef = inject(DestroyRef);
  private lastSedeId = '';

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly sub = signal<'tanques' | 'almacen' | 'calendario' | 'monitoreo' | 'catalogo'>('tanques');

  @Input() set subTab(v: 'tanques' | 'almacen' | 'calendario' | 'monitoreo' | 'catalogo') {
    if (v && v !== this.sub()) this.irSub(v);
  }
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly catEditMode = signal(false);
  readonly showConfigModal = signal(false);
  readonly showBnineModal = signal(false);
  readonly calModo = signal<'semana' | 'mes'>('semana');

  readonly mipeBase = signal<any>(null);
  readonly bloques = signal<string[]>(['01']);
  readonly tanques = signal<any[]>([]);
  readonly catalogo = signal<any[]>([]);
  readonly rotacion = signal<any[]>([]);
  readonly lruData = signal<any>(null);
  readonly almacenItems = signal<any[]>([]);
  readonly monData = signal<any>(null);

  readonly blancosCatalogo = computed(() => {
    const s = new Set<string>([
      'TRIPS', 'ROYA BLANCA', 'BOTRYTIS / STEMPHYLIUM', 'ACAROS',
      'AFIDOS', 'MINADOR', 'COGOLLERO', 'BABOSAS', 'NEMATODOS', 'MILDEO POLVOSO',
    ]);
    for (const r of this.rotacion()) {
      const b = String(r?.blanco_plaga || '').trim();
      if (b) s.add(b);
    }
    for (const p of this.catalogo()) {
      const raw = String(p?.blancos_biologicos || '').trim();
      if (raw) s.add(raw);
    }
    return Array.from(s).sort((a, b) => a.localeCompare(b));
  });

  readonly equiposCatalogo = computed(() => {
    const s = new Set<string>(['LANZA 3 SALIDAS', 'AGUILÓN 6X2', 'DRENCH']);
    for (const t of this.tanques()) {
      const eq = String(t?.equipo || '').trim();
      if (eq) s.add(eq);
    }
    return Array.from(s);
  });

  readonly direccionesCatalogo = computed(() => {
    const s = new Set<string>(['LANZA EN DUCHA', 'TODA LA PLANTA', 'SUELO', 'TERCIO SUPERIOR', 'BOTÓN']);
    for (const t of this.tanques()) {
      const dir = String(t?.direccion || '').trim();
      if (dir) s.add(dir);
    }
    return Array.from(s);
  });

  readonly bomberosCatalogo = computed(() => {
    const s = new Set<string>();
    for (const t of this.tanques()) {
      const b = String(t?.bombero || '').trim();
      if (b) s.add(b);
    }
    return Array.from(s).sort((a, b) => a.localeCompare(b));
  });

  private readonly hoy = new Date().toISOString().slice(0, 10);
  readonly calFechaRef = signal(this.hoy);
  semanaAlmacen = '';
  fechaOrdenDia = this.hoy;

  reportCfg = { cultivo: 'Crisantemo', jefe_mipe: '', supervisor: '', asperjadores: '', escala_pct: 90 };
  readonly bnineSel = signal<Record<string, boolean>>({});
  bnineForm = {
    fecha_programada: this.hoy, hora_programada: '06:00', dosis_litro: 2.5,
    vol_por_cama_l: 5, sobrante_l: 20, bombero: '',
  };

  tanqueForm = {
    fecha_programada: this.hoy, hora_programada: '06:00', bloque: '01',
    edad_cultivo_sem: 4, num_camas: 10, vol_por_cama_l: 5, sobrante_l: 20,
    equipo: 'LANZA 3 SALIDAS', direccion: 'LANZA EN DUCHA', bombero: '',
  };

  readonly mezclaLineas = signal<Array<{
    producto_ingrediente: string; objetivo_plaga: string;
    dosis_litro: number; frac_irac: string; periodo_reentrada_h: number;
  }>>([{ producto_ingrediente: '', objetivo_plaga: 'Trips', dosis_litro: 1.0, frac_irac: '', periodo_reentrada_h: 4 }]);

  monForm = {
    fecha: this.hoy, bloque: '01', semana_cultivo: 4, num_camas: 10,
    pct_trips: 0, pct_rb: 0, pct_bot: 0, estadio_predominante: '', observaciones: '',
  };

  catForm = {
    producto_comercial: '', tipo_producto: 'INSECTICIDA', ingrediente_activo: '',
    dosis_litro: 1.0, frac_irac: '', periodo_reentrada_horas: 4,
  };

  constructor() {
    effect(() => {
      const s = this.api.sedeId();
      this.cargarReportCfg(s);
      if (!this.lastSedeId) { this.lastSedeId = s; return; }
      if (s !== this.lastSedeId) {
        this.lastSedeId = s;
        this.cargarTodoTanques();
      }
    });
  }

  ngOnInit(): void {
    this.cargarReportCfg(this.api.sedeId());
    this.cargarTodoTanques();
  }

  irSub(s: 'tanques' | 'almacen' | 'calendario' | 'monitoreo' | 'catalogo'): void {
    this.sub.set(s);
    if (s === 'almacen') this.cargarAlmacen();
    if (s === 'monitoreo') this.cargarMonitoreo();
    if (s === 'catalogo') { this.cargarCatalogo(); this.cargarRotacion(); }
  }

  cargarTodoTanques(): void {
    this.loading.set(true);
    this.api.getCampoMipe().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.mipeBase.set(r);
        if (r?.bloques?.length) {
          this.bloques.set(r.bloques);
          this.tanqueForm.bloque = r.bloques[0];
          this.monForm.bloque = r.bloques[0];
          this.onBloqueChange(r.bloques[0], 'tanque');
          this.onBloqueChange(r.bloques[0], 'mon');
        }
        this.loading.set(false);
      },
      error: () => this.loading.set(false),
    });
    this.api.getMipeTanques().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => this.tanques.set(r?.tanques || []),
      error: () => {},
    });
    this.cargarCatalogo();
    this.cargarRotacion();
  }

  cargarCatalogo(): void {
    this.api.getMipeCatalogo().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => this.catalogo.set(r?.items || []),
      error: () => {},
    });
  }

  cargarRotacion(): void {
    this.api.getMipeRotacion().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => this.rotacion.set(r?.items || []),
      error: () => {},
    });
  }

  cargarAlmacen(): void {
    this.api.getMipeAlmacen(this.semanaAlmacen).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => this.almacenItems.set(r?.items || []),
      error: () => {},
    });
  }

  cargarMonitoreo(): void {
    this.api.getMipeMonitoreo().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => this.monData.set(r),
      error: () => {},
    });
  }

  onBloqueChange(bloque: string, target: 'tanque' | 'mon'): void {
    const info = this.mipeBase()?.bloques_info?.[String(bloque || '').trim().toUpperCase()];
    if (!info) return;
    const camas = Number(info.camas_sembradas || info.camas_totales || 0);
    const edad = Number(info.edad_sem || 0);
    if (target === 'tanque') {
      if (camas > 0) this.tanqueForm.num_camas = camas;
      if (edad > 0) this.tanqueForm.edad_cultivo_sem = edad;
    } else {
      if (camas > 0) this.monForm.num_camas = camas;
      if (edad > 0) this.monForm.semana_cultivo = edad;
    }
  }

  copiarMezcla(t: any): void {
    const prods = (t?.productos || []) as any[];
    if (!prods.length) return;
    if (t.equipo) this.tanqueForm.equipo = t.equipo;
    if (t.direccion) this.tanqueForm.direccion = t.direccion;
    if (t.bombero) this.tanqueForm.bombero = t.bombero;
    this.mezclaLineas.set(
      prods.map((p) => {
        const found = this.catalogo().find(
          c => c.producto_comercial.toLowerCase() === String(p.producto || '').toLowerCase()
        );
        return {
          producto_ingrediente: p.producto || '',
          objetivo_plaga: p.objetivo_plaga || found?.blancos_biologicos || '',
          dosis_litro: Number(found?.dosis_litro ?? 1.0),
          frac_irac: p.frac_irac || found?.frac_irac || '',
          periodo_reentrada_h: Number(found?.periodo_reentrada_horas ?? 4),
        };
      })
    );
    this.toast.success(`Mezcla de Bloque ${t.bloque} copiada al formulario`);
  }

  pedirSugerenciaLru(): void {
    const blanco = this.mezclaLineas()[0]?.objetivo_plaga || '';
    this.api.sugerirMipeLru(this.tanqueForm.bloque, this.tanqueForm.edad_cultivo_sem, blanco)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (r) => this.lruData.set(r),
        error: () => this.toast.error('No se pudo calcular la sugerencia de producto'),
      });
  }

  aplicarSugerencia(sg: any): void {
    const list = [...this.mezclaLineas()];
    if (list.length) {
      const found = this.catalogo().find(
        p => p.producto_comercial.toLowerCase() === String(sg.producto || '').toLowerCase()
      );
      const blancoIca = String(found?.blancos_biologicos || '').trim();
      list[0] = {
        ...list[0],
        producto_ingrediente: sg.producto,
        objetivo_plaga: blancoIca || list[0].objetivo_plaga,
        frac_irac: sg.frac_irac || found?.frac_irac || list[0].frac_irac,
        dosis_litro: sg.dosis_litro || found?.dosis_litro || list[0].dosis_litro,
        periodo_reentrada_h: sg.periodo_reentrada_horas || found?.periodo_reentrada_horas || list[0].periodo_reentrada_h,
      };
      this.mezclaLineas.set(list);
    }
  }

  fechaInfo(iso: string): { yyww: string; yyyyww: string; dia: string; diaCorto: string } {
    const d = iso ? new Date(`${iso.slice(0, 10)}T12:00:00`) : new Date();
    const dias = ['Domingo', 'Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado'];
    if (Number.isNaN(d.getTime())) return { yyww: '--', yyyyww: '----', dia: '-', diaCorto: '-' };
    const dia = dias[d.getDay()];
    const tmp = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const dayNum = tmp.getUTCDay() || 7;
    tmp.setUTCDate(tmp.getUTCDate() + 4 - dayNum);
    const yearStart = new Date(Date.UTC(tmp.getUTCFullYear(), 0, 1));
    const weekNo = Math.ceil((((tmp.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
    const yr = tmp.getUTCFullYear();
    const ww = String(weekNo).padStart(2, '0');
    return { yyww: `${String(yr).slice(-2)}${ww}`, yyyyww: `${yr}${ww}`, dia, diaCorto: dia.slice(0, 3) };
  }

  private cargarReportCfg(sede: string): void {
    try {
      const raw = localStorage.getItem(`terraplan_mipe_report_cfg_${sede}`);
      if (raw) {
        const parsed = JSON.parse(raw);
        this.reportCfg = {
          cultivo: parsed.cultivo || 'Crisantemo',
          jefe_mipe: parsed.jefe_mipe || '',
          supervisor: parsed.supervisor || '',
          asperjadores: parsed.asperjadores || '',
          escala_pct: Number(parsed.escala_pct || 90),
        };
      }
    } catch {}
  }

  guardarReportCfg(): void {
    try {
      localStorage.setItem(`terraplan_mipe_report_cfg_${this.api.sedeId()}`, JSON.stringify(this.reportCfg));
    } catch {}
    this.showConfigModal.set(false);
    this.toast.success('Configuración de reportes guardada');
  }

  buscarProductoCatalogo(nombre: string): any | undefined {
    const k = String(nombre || '').trim().toUpperCase();
    if (!k) return undefined;
    const cat = this.catalogo();
    const exact = cat.find(c => String(c.producto_comercial || '').trim().toUpperCase() === k);
    if (exact) return exact;
    if (k.length < 4) return undefined;
    return cat.find(c => {
      const ck = String(c.producto_comercial || '').trim().toUpperCase();
      return ck.startsWith(k + ' ') || k.startsWith(ck + ' ');
    }) || cat.find(c => String(c.producto_comercial || '').trim().toUpperCase().includes(k));
  }

  readonly fracAlertasForm = computed(() => {
    const blq = String(this.tanqueForm.bloque || '').trim().toUpperCase();
    const refMs = new Date(`${this.tanqueForm.fecha_programada || this.hoy}T12:00:00`).getTime();
    const alerts: string[] = [];
    const recientes = this.tanques().filter(t => {
      if (t.estado === 'CANCELADA' || String(t.bloque || '').toUpperCase() !== blq) return false;
      const tMs = new Date(`${String(t.fecha_programada || '').slice(0, 10)}T12:00:00`).getTime();
      return !Number.isNaN(tMs) && Math.abs(refMs - tMs) <= 14 * 86400000;
    });
    for (const ln of this.mezclaLineas()) {
      const prod = String(ln.producto_ingrediente || '').trim();
      if (!prod) continue;
      const cat = this.buscarProductoCatalogo(prod);
      const frac = String(ln.frac_irac || cat?.frac_irac || '').trim().toUpperCase();
      const match = recientes.find(t => (t.productos || []).some((p: any) =>
        (frac && String(p.frac_irac || '').trim().toUpperCase() === frac) ||
        String(p.producto || '').trim().toUpperCase() === prod.toUpperCase()
      ));
      if (match) {
        alerts.push(`Alerta FRAC/Rotación en Bloque ${blq}: ${prod}${frac ? ` (FRAC ${frac})` : ''} ya registrado el ${match.fecha_programada}.`);
      }
    }
    return alerts;
  });

  onProductoSelect(ln: any, nombre: string): void {
    const found = this.buscarProductoCatalogo(nombre);
    if (found) {
      ln.dosis_litro = found.dosis_litro;
      ln.frac_irac = found.frac_irac;
      ln.periodo_reentrada_h = found.periodo_reentrada_horas;
      if (found.blancos_biologicos && (!ln.objetivo_plaga || ln.objetivo_plaga === 'Trips' || ln.objetivo_plaga === 'Preventivo')) {
        ln.objetivo_plaga = String(found.blancos_biologicos).trim();
      }
    }
    this.mezclaLineas.update(l => [...l]);
  }

  agregarLineaMezcla(): void {
    this.mezclaLineas.update(l => [...l, { producto_ingrediente: '', objetivo_plaga: 'Preventivo', dosis_litro: 1.0, frac_irac: '', periodo_reentrada_h: 4 }]);
  }

  quitarLineaMezcla(idx: number): void {
    this.mezclaLineas.update(l => l.filter((_, i) => i !== idx));
  }

  async guardarMezcla(): Promise<void> {
    const validas = this.mezclaLineas().filter(l => l.producto_ingrediente.trim()).map(l => {
      const cat = this.buscarProductoCatalogo(l.producto_ingrediente);
      return {
        ...l,
        frac_irac: l.frac_irac || cat?.frac_irac || '',
        periodo_reentrada_h: l.periodo_reentrada_h || cat?.periodo_reentrada_horas || 4,
      };
    });
    if (!validas.length) { this.toast.error('Agrega al menos un producto a la mezcla'); return; }
    const alertas = this.fracAlertasForm();
    if (alertas.length) {
      const ok = await this.confirm.confirm({
        title: 'Alerta de Rotación FRAC',
        message: `${alertas.join(' ')} ¿Deseas programar esta mezcla de todas formas?`,
        confirmText: 'Programar de todas formas',
        danger: false,
      });
      if (!ok) return;
    }
    this.saving.set(true);
    this.api.crearMipeMezcla({ ...this.tanqueForm, productos: validas }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.saving.set(false);
        this.toast.success(`Tanque ${r.mezcla_id} programado (${r.volumen_agua_l} L · Re-entrada ${r.reentrada_segura_hora})`);
        this.cargarTodoTanques();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error programando mezcla');
      },
    });
  }

  cambiarEstadoTanque(ids: number[], estado: 'APLICADA' | 'CANCELADA'): void {
    if (!ids?.length) return;
    ids.forEach((id, idx) => {
      this.api.actualizarEstadoMipe(id, estado).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
        next: () => { if (idx === ids.length - 1) { this.toast.success(`Tanque marcado como ${estado}`); this.cargarTodoTanques(); } },
        error: () => this.toast.error('Error actualizando estado'),
      });
    });
  }

  private nombreUsuario(): string {
    return (this.auth.user()?.nombre || this.auth.user()?.username || 'Usuario S&OP').trim();
  }

  imprimirOrdenCampo(t: any): void {
    this.abrirVentanaOrdenCampo([t], `Orden de Campo MIPE · ${t.mezcla_id}`);
  }

  imprimirOrdenDia(): void {
    const f = this.fechaOrdenDia || this.hoy;
    const lista = this.tanques()
      .filter(t => t.fecha_programada === f && t.estado !== 'CANCELADA')
      .sort((a, b) => String(a.hora_programada || '').localeCompare(String(b.hora_programada || '')) || String(a.bloque || '').localeCompare(String(b.bloque || '')));
    if (!lista.length) { this.toast.error(`Sin tanques activos para ${f}`); return; }
    const fi = this.fechaInfo(f);
    this.abrirVentanaOrdenCampo(lista, `Orden Consolidada de Campo · ${fi.dia} ${f} (Sem ${fi.yyww})`);
  }

  private printHtml(html: string): void {
    const frame = document.createElement('iframe');
    frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden;';
    document.body.appendChild(frame);
    const doc = frame.contentDocument || frame.contentWindow?.document;
    if (!doc || !frame.contentWindow) { frame.remove(); window.print(); return; }
    doc.open();
    doc.write(html);
    doc.close();
    const cleanup = () => { try { frame.remove(); } catch {} };
    frame.contentWindow.onafterprint = cleanup;
    setTimeout(() => {
      frame.contentWindow?.focus();
      frame.contentWindow?.print();
      setTimeout(cleanup, 60000);
    }, 60);
  }

  private abrirVentanaOrdenCampo(lista: any[], titulo: string): void {
    const actor = this.nombreUsuario();
    const esc = this.reportCfg.escala_pct || 90;
    const fi = this.fechaInfo(lista[0]?.fecha_programada || this.hoy);
    const rows = lista.flatMap((t: any) =>
      (t.productos || []).map((p: any, idx: number) =>
        `<tr>
          ${idx === 0 ? `<td rowspan="${t.productos.length}"><b>${t.hora_programada || '-'}</b></td>
          <td rowspan="${t.productos.length}"><b>${t.bloque}</b><br/><small>${t.num_camas} cam.</small></td>
          <td rowspan="${t.productos.length}" style="text-align:center">S${t.edad_cultivo_sem || '-'}</td>
          <td rowspan="${t.productos.length}" style="text-align:right"><b>${this.fmtDec1(t.volumen_agua_l)} L</b></td>
          <td rowspan="${t.productos.length}"><small>${t.equipo || '-'}<br/>${t.direccion || '-'}</small></td>
          <td rowspan="${t.productos.length}">${t.bombero || '-'}</td>` : ''}
          <td><b>${p.producto}</b></td>
          <td>${p.ingrediente_activo || '-'}</td>
          <td style="text-align:center">${p.categoria_toxicologica || '-'}</td>
          <td>${p.objetivo_plaga || '-'}</td>
          <td>${p.dosis}</td>
          <td style="text-align:right"><b>${this.fmtDec1(p.cantidad_producto)}</b></td>
          <td style="text-align:center">${p.frac_irac || '-'}</td>
          ${idx === 0 ? `<td rowspan="${t.productos.length}" style="text-align:center"><b>${t.reentrada_segura_hora || '-'}</b></td>
          <td rowspan="${t.productos.length}"></td><td rowspan="${t.productos.length}"></td>
          <td rowspan="${t.productos.length}"></td><td rowspan="${t.productos.length}"></td>` : ''}
        </tr>`
      )
    ).join('');
    const fz = Math.max(8, +(10.5 * (esc / 100)).toFixed(1));
    this.printHtml(`<html><head><title>${titulo}</title><style>
      @page { size: letter landscape; margin: 4mm; }
      body { margin: 0; padding: 0; font-family: Arial, sans-serif; color: #111827; }
      h2 { margin: 0 0 4px; font-size: 13px; color: #1b4332; }
      .hdr { display:grid; grid-template-columns: repeat(4, 1fr); gap:2px 10px; background:#fef9c3; border:1px solid #ca8a04; border-radius:4px; padding:4px 8px; font-size:9.5px; margin-bottom:5px; }
      table { border-collapse: collapse; width: 100%; font-size: ${fz}px; }
      thead { display: table-header-group; }
      tr { page-break-inside: avoid; }
      th, td { border: 1px solid #9ca3af; padding: 2px 4px; vertical-align: middle; line-height: 1.2; }
      thead th { background: #1b4332; color: #fff; font-size: ${fz}px; }
      .blank-col { min-width: 26px; background: #f9fafb; }
      .signs { display:grid; grid-template-columns: repeat(3, 1fr); gap:18px; margin-top:14px; font-size:10px; page-break-inside: avoid; }
      .sign-box { border-top:1px solid #374151; padding-top:4px; text-align:center; }
    </style></head><body>
      <h2>${titulo} · Finca ${this.api.sedeId()}</h2>
      <div class="hdr">
        <div><b>Semana:</b> ${fi.yyww} (${fi.dia})</div>
        <div><b>Cultivo:</b> ${this.reportCfg.cultivo || 'Crisantemo'}</div>
        <div><b>Jefe MIPE:</b> ${this.reportCfg.jefe_mipe || '-'}</div>
        <div><b>Supervisor:</b> ${this.reportCfg.supervisor || '-'}</div>
        <div style="grid-column: span 3;"><b>Asperjadores:</b> ${this.reportCfg.asperjadores || '-'}</div>
        <div><b>Emitido por:</b> ${actor}</div>
      </div>
      <table>
        <thead><tr>
          <th>Hora</th><th>Bloque</th><th>Edad</th><th>Agua</th><th>Equipo / Dir.</th><th>Bombero</th>
          <th>Producto</th><th>I.A.</th><th>Tox</th><th>Blanco</th><th>Dosis</th><th>Cant.</th><th>FRAC</th><th>Re-ent.</th>
          <th class="blank-col">pH</th><th class="blank-col">CE</th><th class="blank-col">HR</th><th class="blank-col">TEMP.</th>
        </tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <div class="signs">
        <div class="sign-box"><b>Emitido por:</b> ${actor}</div>
        <div class="sign-box"><b>Jefe MIPE:</b> ${this.reportCfg.jefe_mipe || '________________'}</div>
        <div class="sign-box"><b>Supervisor / Recibe:</b> ${this.reportCfg.supervisor || '________________'}</div>
      </div>
    </body></html>`);
  }

  imprimirEtiquetasDia(): void {
    const f = this.fechaOrdenDia || this.hoy;
    const lista = this.tanques().filter(t => t.fecha_programada === f && t.estado !== 'CANCELADA');
    if (!lista.length) { this.toast.error(`Sin tanques activos para ${f}`); return; }
    this.imprimirEtiquetas100x50(lista);
  }

  private toxBadgeHtml(prods: any[]): string {
    const ranks: Record<string, { rank: number; cls: string; ico: string; lbl: string }> = {
      I: { rank: 1, cls: 'background:#dc2626;color:#fff;', ico: '☠', lbl: 'CAT. I' },
      II: { rank: 2, cls: 'background:#f59e0b;color:#111;', ico: '⚠', lbl: 'CAT. II' },
      III: { rank: 3, cls: 'background:#2563eb;color:#fff;', ico: '!', lbl: 'CAT. III' },
      IV: { rank: 4, cls: 'background:#16a34a;color:#fff;', ico: '✓', lbl: 'CAT. IV' },
    };
    let best = { rank: 9, cls: 'background:#4b5563;color:#fff;', ico: '!', lbl: 'TOX -' };
    for (const p of prods || []) {
      const k = String(p.categoria_toxicologica || '').trim().toUpperCase().replace(/[^IV]/g, '');
      if (ranks[k] && ranks[k].rank < best.rank) best = ranks[k];
    }
    return `<span style="padding:1px 6px;border-radius:4px;font-weight:700;font-size:9px;${best.cls}">${best.ico} ${best.lbl}</span>`;
  }

  imprimirEtiquetas100x50(lista: any[]): void {
    if (!lista.length) return;
    const pages = lista.map((t: any) => {
      const prods = (t.productos || []).filter((p: any) => String(p.producto || '').trim()).map((p: any) =>
        `<div style="font-size:8.5px;line-height:1.25;"><b>${p.producto}</b> · ${p.dosis} · <b>${this.fmtDec1(p.cantidad_producto)}</b> ${p.frac_irac ? `[FRAC ${p.frac_irac}]` : ''}</div>`
      ).join('');
      return `<div class="lbl">
        <div class="lbl-top">
          <span><b>TERRAPLAN · ${this.api.sedeId()}</b> · ${t.mezcla_id}</span>
          ${this.toxBadgeHtml(t.productos)}
        </div>
        <div class="lbl-meta">
          <span><b>Bloque ${t.bloque}</b> (${t.num_camas} cam)</span>
          <span><b>Agua: ${this.fmtDec1(t.volumen_agua_l)} L</b></span>
          <span>${t.fecha_programada} ${t.hora_programada || ''}</span>
        </div>
        <div class="lbl-prods">${prods}</div>
        <div class="lbl-foot">
          <span>Eq: ${t.equipo || '-'} · Bomb: ${t.bombero || '-'}</span>
          <span><b>Re-entrada: ${t.reentrada_segura_hora || '-'}</b></span>
        </div>
      </div>`;
    }).join('');
    this.printHtml(`<html><head><title>Etiquetas MIPE 100x50</title><style>
      @page { size: 100mm 50mm; margin: 0; }
      body { margin: 0; font-family: Arial, sans-serif; color: #111; }
      .lbl { width: 98mm; height: 48mm; margin: 1mm; box-sizing: border-box; border: 1px solid #111; border-radius: 3px; padding: 3px 5px; display: flex; flex-direction: column; justify-content: space-between; page-break-after: always; }
      .lbl-top { display: flex; justify-content: space-between; align-items: center; font-size: 8.5px; border-bottom: 1px solid #d1d5db; padding-bottom: 2px; }
      .lbl-meta { display: flex; justify-content: space-between; font-size: 9px; background: #f3f4f6; padding: 2px 4px; border-radius: 2px; }
      .lbl-prods { flex: 1; overflow: hidden; padding: 2px 0; }
      .lbl-foot { display: flex; justify-content: space-between; font-size: 8px; border-top: 1px solid #d1d5db; padding-top: 2px; }
    </style></head><body>${pages}</body></html>`);
  }

  imprimirOrdenAlmacen(): void {
    const items = this.almacenItems();
    if (!items.length) return;
    const actor = this.nombreUsuario();
    const tanquesProg = this.tanques().filter((t: any) => t.estado === 'PROGRAMADA');
    const rowsAlm = items.map((a: any) =>
      `<tr>
        <td><b>${a.producto}</b></td>
        <td>${a.ingrediente_activo || '-'}</td>
        <td style="text-align:center">${a.categoria_toxicologica || '-'}</td>
        <td>${a.frac_irac || '-'}</td>
        <td>${a.objetivos || '-'}</td>
        <td style="text-align:center">${a.reentrada_h || 4}h</td>
        <td style="text-align:right;font-weight:700">${this.fmtDec1(a.cantidad_total)}</td>
        <td style="text-align:right">${a.ordenes}</td>
        <td>${a.bloques || '-'}</td>
        <td>${a.fechas || '-'}</td>
      </tr>`
    ).join('');
    const rowsTan = tanquesProg.map((t: any) => {
      const prods = (t.productos || []).map((p: any) => `${p.producto} (${p.dosis} · ${this.fmtDec1(p.cantidad_producto)})`).join(' + ');
      return `<tr>
        <td>${t.fecha_programada} ${t.hora_programada || ''}</td>
        <td>${t.bloque} (${t.num_camas} cam.)</td>
        <td style="text-align:right">${this.fmtDec1(t.volumen_agua_l)} L</td>
        <td>${t.equipo || '-'}</td>
        <td>${prods}</td>
      </tr>`;
    }).join('');
    const semTxt = this.semanaAlmacen ? ` · Semana ${this.semanaAlmacen}` : '';
    this.printHtml(`<html><head><title>Orden de Almacén MIPE</title><style>@page{size:letter landscape;margin:5mm;}body{margin:0;padding:0;font-family:Arial,sans-serif;color:#111827;}thead{display:table-header-group;}tr{page-break-inside:avoid;}</style></head><body>
      <div style="display:flex;justify-content:space-between;align-items:flex-end;border-bottom:2px solid #1b4332;padding-bottom:8px;margin-bottom:14px;">
        <div>
          <h2 style="margin:0;color:#1b4332;">Orden Consolidada de Almacén · MIPE</h2>
          <p style="margin:4px 0 0;font-size:12px;color:#4b5563;">Finca: <b>${this.api.sedeId()}</b>${semTxt} · Cultivo: <b>${this.reportCfg.cultivo}</b> · Emisión: ${new Date().toLocaleDateString('es-CO')} · Generado por: <b>${actor}</b></p>
        </div>
        <span style="font-size:11px;font-weight:700;padding:3px 8px;border:1px solid #1b4332;border-radius:4px;color:#1b4332;">ÓRDENES PROGRAMADAS</span>
      </div>
      <h4 style="margin:0 0 6px;">1. Consolidado de Insumos a Despachar</h4>
      <table border="1" cellspacing="0" cellpadding="5" width="100%" style="border-collapse:collapse;font-size:11.5px;margin-bottom:16px;">
        <thead style="background:#f3f4f6;"><tr><th>Producto Comercial</th><th>I.A.</th><th>Tox</th><th>FRAC</th><th>Blanco</th><th>PR</th><th>Cantidad Total</th><th>Órd.</th><th>Bloques</th><th>Fechas</th></tr></thead>
        <tbody>${rowsAlm}</tbody>
      </table>
      ${rowsTan ? `<h4 style="margin:0 0 6px;">2. Detalle de Tanques Programados</h4>
      <table border="1" cellspacing="0" cellpadding="5" width="100%" style="border-collapse:collapse;font-size:11px;margin-bottom:22px;">
        <thead style="background:#f3f4f6;"><tr><th>Fecha / Hora</th><th>Bloque</th><th>Agua</th><th>Equipo</th><th>Mezcla</th></tr></thead>
        <tbody>${rowsTan}</tbody>
      </table>` : ''}
      <div style="display:grid;grid-template-columns:repeat(3, 1fr);gap:24px;margin-top:28px;font-size:12px;">
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Solicita:</b> ${actor}<br/><span style="color:#6b7280;font-size:11px;">Dirección de Producción</span></div>
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Autoriza:</b> ${this.reportCfg.jefe_mipe || 'Jefe MIPE'}</div>
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Entrega:</b> Almacén / Bodega</div>
      </div>
    </body></html>`);
  }

  abrirBnine(): void {
    const sel: Record<string, boolean> = {};
    for (const b of this.bloques()) sel[b] = false;
    this.bnineSel.set(sel);
    this.bnineForm.fecha_programada = this.tanqueForm.fecha_programada || this.hoy;
    this.bnineForm.bombero = this.tanqueForm.bombero || '';
    this.showBnineModal.set(true);
  }

  camasBloque(b: string): number {
    const info = this.mipeBase()?.bloques_info?.[String(b || '').trim().toUpperCase()];
    return Number(info?.camas_sembradas || info?.camas_totales || 0);
  }

  toggleBnineBloque(b: string): void {
    this.bnineSel.update(cur => ({ ...cur, [b]: !cur[b] }));
  }

  seleccionarTodosBnine(on: boolean): void {
    const next: Record<string, boolean> = {};
    for (const b of this.bloques()) next[b] = on;
    this.bnineSel.set(next);
  }

  programarBnine(): void {
    const elegidos = this.bloques().filter(b => this.bnineSel()[b]);
    if (!elegidos.length) { this.toast.error('Selecciona al menos un bloque'); return; }
    this.saving.set(true);
    const reqs = elegidos.map(b => {
      const info = this.mipeBase()?.bloques_info?.[String(b).toUpperCase()];
      const camas = Number(info?.camas_sembradas || info?.camas_totales || 10);
      const edad = Number(info?.edad_sem || 4);
      return this.api.crearMipeMezcla({
        fecha_programada: this.bnineForm.fecha_programada,
        hora_programada: this.bnineForm.hora_programada,
        bloque: b,
        edad_cultivo_sem: edad,
        num_camas: camas > 0 ? camas : 10,
        vol_por_cama_l: this.bnineForm.vol_por_cama_l,
        sobrante_l: this.bnineForm.sobrante_l,
        equipo: this.tanqueForm.equipo,
        direccion: this.tanqueForm.direccion,
        bombero: this.bnineForm.bombero,
        productos: [{
          producto_ingrediente: 'B-NINE',
          objetivo_plaga: 'Regulador de Crecimiento',
          dosis_litro: this.bnineForm.dosis_litro,
          frac_irac: 'PGR',
          periodo_reentrada_h: 4,
        }],
      });
    });
    forkJoin(reqs).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.showBnineModal.set(false);
        this.toast.success(`B-NINE programado en ${elegidos.length} bloque(s)`);
        this.cargarTodoTanques();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error programando B-NINE');
      },
    });
  }

  resProductos(t: any): string {
    return (t?.productos || []).map((p: any) => String(p?.producto || '').trim()).filter(Boolean).join(' + ') || t?.mezcla_id || '-';
  }

  moverCalendario(dir: -1 | 1): void {
    const ref = new Date(`${(this.calFechaRef() || this.hoy).slice(0, 10)}T12:00:00`);
    if (this.calModo() === 'semana') {
      ref.setDate(ref.getDate() + dir * 7);
    } else {
      ref.setMonth(ref.getMonth() + dir);
    }
    this.calFechaRef.set(ref.toISOString().slice(0, 10));
  }

  irHoyCalendario(): void {
    this.calFechaRef.set(this.hoy);
  }

  readonly calendarioDias = computed(() => {
    const ref = new Date(`${(this.calFechaRef() || this.hoy).slice(0, 10)}T12:00:00`);
    const days: Array<{ fecha: string; diaCorto: string; tanques: any[]; isPad?: boolean }> = [];
    const byDate = new Map<string, any[]>();
    for (const t of this.tanques()) {
      if (t.estado === 'CANCELADA') continue;
      const f = String(t.fecha_programada || '').slice(0, 10);
      if (!byDate.has(f)) byDate.set(f, []);
      byDate.get(f)!.push(t);
    }
    if (this.calModo() === 'semana') {
      const dow = ref.getDay() === 0 ? 6 : ref.getDay() - 1;
      const lunes = new Date(ref.getTime() - dow * 86400000);
      for (let i = 0; i < 7; i++) {
        const d = new Date(lunes.getTime() + i * 86400000);
        const f = d.toISOString().slice(0, 10);
        days.push({ fecha: f, diaCorto: this.fechaInfo(f).diaCorto, tanques: byDate.get(f) || [] });
      }
    } else {
      const y = ref.getFullYear(), m = ref.getMonth();
      const firstDow = new Date(y, m, 1).getDay();
      const offset = firstDow === 0 ? 6 : firstDow - 1;
      for (let i = 0; i < offset; i++) {
        days.push({ fecha: `pad-${i}`, diaCorto: '', tanques: [], isPad: true });
      }
      const total = new Date(y, m + 1, 0).getDate();
      for (let day = 1; day <= total; day++) {
        const f = `${y}-${String(m + 1).padStart(2, '0')}-${String(day).padStart(2, '0')}`;
        days.push({ fecha: f, diaCorto: this.fechaInfo(f).diaCorto, tanques: byDate.get(f) || [] });
      }
    }
    return days;
  });

  imprimirCalendario(): void {
    const cards = this.calendarioDias().map(d => {
      if (d.isPad) return '<div style="border:1px dashed #e5e7eb;border-radius:4px;min-height:90px;"></div>';
      const items = d.tanques.map(t =>
        `<div style="border-left:3px solid #1b4332;padding:3px 5px;margin-bottom:4px;background:#f9fafb;font-size:10.5px;">
          <b>B${t.bloque} · ${t.hora_programada}</b> (${this.fmtDec1(t.volumen_agua_l)}L)<br/>
          ${this.resProductos(t)} · <small>${t.estado}</small>
        </div>`
      ).join('') || '<div style="color:#9ca3af;font-size:10px;">Sin aplicaciones</div>';
      return `<div style="border:1px solid #d1d5db;border-radius:4px;padding:6px;min-height:90px;">
        <div style="font-weight:700;font-size:11px;border-bottom:1px solid #e5e7eb;margin-bottom:4px;">${d.diaCorto} ${d.fecha} (S${this.fechaInfo(d.fecha).yyww})</div>
        ${items}
      </div>`;
    }).join('');
    this.printHtml(`<html><head><title>Calendario MIPE</title><style>@page{size:letter landscape;margin:4mm;} body{margin:0;padding:0;font-family:Arial,sans-serif;}</style></head><body>
      <h2 style="margin:0 0 8px;color:#1b4332;">Calendario de Aspersión MIPE · Finca ${this.api.sedeId()} (${this.calModo().toUpperCase()})</h2>
      <div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px;">${cards}</div>
    </body></html>`);
  }

  exportarAlmacen(): void {
    this.api.exportMipeAlmacenExcel(this.semanaAlmacen).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, `Orden_Almacen_MIPE_${this.api.sedeId()}.xlsx`),
      error: () => this.toast.error('Error exportando orden de almacén'),
    });
  }

  guardarMonitoreo(): void {
    this.saving.set(true);
    this.api.registrarMipeMonitoreo(this.monForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => { this.saving.set(false); this.toast.success('Monitoreo registrado'); this.cargarMonitoreo(); },
      error: (err) => { this.saving.set(false); this.toast.error(err?.error?.detail || 'Error guardando monitoreo'); },
    });
  }

  guardarProducto(): void {
    if (!this.catForm.producto_comercial.trim()) { this.toast.error('Nombre comercial requerido'); return; }
    this.saving.set(true);
    this.api.guardarMipeProducto(this.catForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Producto guardado en catálogo');
        this.catForm.producto_comercial = '';
        this.cargarCatalogo();
      },
      error: (err) => { this.saving.set(false); this.toast.error(err?.error?.detail || 'Error guardando producto'); },
    });
  }

  async eliminarProducto(id: number, nombre?: string): Promise<void> {
    if (!this.catEditMode()) return;
    const ok = await this.confirm.confirm({
      title: 'Eliminar producto del catálogo ICA',
      message: `¿Desactivar "${nombre || 'este producto'}" del catálogo oficial ICA?`,
      confirmText: 'Sí, desactivar',
      danger: true,
    });
    if (!ok) return;
    this.api.eliminarMipeProducto(id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => { this.toast.success('Producto desactivado'); this.cargarCatalogo(); },
      error: () => this.toast.error('No se pudo eliminar'),
    });
  }

  onImportCatalogo(ev: Event): void {
    const file = (ev.target as HTMLInputElement)?.files?.[0];
    if (!file) return;
    this.api.importarMipeCatalogo(file).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => { this.toast.success(`Catálogo importado (${r.importados} productos)`); this.cargarCatalogo(); },
      error: (err) => this.toast.error(err?.error?.detail || 'Error importando catálogo'),
    });
  }

  onImportRotacion(ev: Event): void {
    const file = (ev.target as HTMLInputElement)?.files?.[0];
    if (!file) return;
    this.api.importarMipeRotacion(file).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => { this.toast.success(`Rotación importada (${r.importados} reglas)`); this.cargarRotacion(); },
      error: (err) => this.toast.error(err?.error?.detail || 'Error importando rotación'),
    });
  }
}

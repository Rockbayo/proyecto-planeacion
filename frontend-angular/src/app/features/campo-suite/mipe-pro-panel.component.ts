import { ChangeDetectionStrategy, Component, DestroyRef, Input, OnInit, computed, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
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
              <button type="button" class="apex-btn" (click)="pedirSugerenciaLru()">Sugerencia LRU</button>
            </div>

            @if (lruData(); as lru) {
              @if (lru.alerta_frac) {
                <div class="retry-banner warn" role="alert">
                  <span>{{ lru.alerta_mensaje }}</span>
                </div>
              }
              @if (lru.sugerencias?.length) {
                <div class="lru-box">
                  <small>Candidatos LRU Bloque {{ lru.bloque }}:</small>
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
              <label class="fld"><span>Fecha</span><input type="date" [(ngModel)]="tanqueForm.fecha_programada" /></label>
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
            <div class="sec-head"><h3>Tanques Programados ({{ tanques().length }})</h3></div>
            <div class="apex-table-wrap mp-tbl-wrap mp-tbl-tanques">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr><th>Fecha/Hora</th><th>Bloque</th><th>Mezcla &amp; Dosis</th><th class="num">Agua</th><th>Re-entrada</th><th>Estado</th><th>Acciones</th></tr>
                </thead>
                <tbody>
                  @for (t of tanques(); track t.mezcla_id) {
                    <tr>
                      <td><strong>{{ t.fecha_programada }}</strong><br /><small>{{ t.hora_programada }}</small></td>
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
        <div class="apex-card">
          <div class="sec-head">
            <h3>Orden Consolidada de Almacén (Órdenes PROGRAMADAS)</h3>
            <div class="act-btns">
              <input type="text" class="sm-inp" placeholder="Semana YYYYWW (opcional)" [(ngModel)]="semanaAlmacen" (keyup.enter)="cargarAlmacen()" />
              <button type="button" class="apex-btn" (click)="cargarAlmacen()">Filtrar</button>
              <button type="button" class="apex-btn primary" [disabled]="!almacenItems().length" (click)="imprimirOrdenAlmacen()">Imprimir Orden</button>
            </div>
          </div>
          <div class="apex-table-wrap mp-tbl-wrap">
            <table class="apex-table compact-tbl">
              <thead>
                <tr><th>Producto Comercial</th><th>FRAC / IRAC</th><th class="num">Cantidad Total</th><th class="num">Órdenes</th><th>Bloques</th><th>Fechas</th></tr>
              </thead>
              <tbody>
                @for (a of almacenItems(); track a.producto) {
                  <tr>
                    <td><strong>{{ a.producto }}</strong></td>
                    <td>{{ a.frac_irac || '-' }}</td>
                    <td class="num tabular-nums"><strong>{{ fmtDec1(a.cantidad_total) }}</strong></td>
                    <td class="num tabular-nums">{{ a.ordenes }}</td>
                    <td>{{ a.bloques }}</td>
                    <td>{{ a.fechas }}</td>
                  </tr>
                } @empty {
                  <tr><td colspan="6" class="u-empty-cell">Sin insumos pendientes en órdenes PROGRAMADA.</td></tr>
                }
              </tbody>
            </table>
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
    </div>
  `,
  styles: [`
    .mp-wrap { display: flex; flex-direction: column; gap: 10px; }
    .mp-subtabs, .act-btns, .lru-chips { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
    .mp-loader { display: flex; justify-content: center; padding: 36px; }
    .mp-split { display: grid; grid-template-columns: minmax(340px, 0.92fr) minmax(0, 1.28fr); gap: 12px; align-items: stretch; }
    .mp-split > .apex-card { display: flex; flex-direction: column; min-width: 0; }
    .sec-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 30px; margin-bottom: 8px; flex-wrap: wrap; h3 { margin: 0; font-size: 14px; font-weight: 700; } }
    .mp-grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; }
    .fld {
      display: flex; flex-direction: column; gap: 3px; font-size: 11px; font-weight: 600; color: var(--text-secondary);
      input, select { height: 31px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px; width: 100%; min-width: 0; box-sizing: border-box; }
    }
    .vol-pill {
      display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; margin: 8px 0 6px; padding: 6px 10px;
      border-radius: 8px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); font-size: 12px;
      strong { color: var(--tp-brand-primary); }
    }
    .sobr-lbl { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: var(--text-secondary); input { width: 56px; height: 26px; padding: 0 6px; border-radius: 5px; border: 1px solid var(--border-strong); background: var(--bg-card); color: var(--text-primary); font-size: 11.5px; text-align: right; } }
    .mix-lines { display: flex; flex-direction: column; gap: 5px; }
    .mix-hdr {
      display: grid; grid-template-columns: 1.55fr 1fr 0.68fr 0.58fr 0.58fr auto; gap: 5px;
      font-size: 10.5px; font-weight: 700; color: var(--text-muted); padding: 0 2px;
    }
    .mix-row {
      display: grid; grid-template-columns: 1.55fr 1fr 0.68fr 0.58fr 0.58fr auto; gap: 5px; align-items: center;
      input { height: 30px; padding: 0 6px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 11.5px; min-width: 0; width: 100%; box-sizing: border-box; }
    }
    .lru-box { margin-bottom: 8px; padding: 8px; border-radius: 8px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); display: flex; flex-direction: column; gap: 5px; small { font-size: 11px; color: var(--text-secondary); font-weight: 600; } }
    .act-end { display: flex; justify-content: flex-end; margin-top: 10px; }
    .mp-tbl-wrap { max-height: calc(100dvh - 300px); min-height: 200px; overflow: auto; margin-top: 4px; }
    .mp-tbl-tanques { max-height: calc(100dvh - 395px); }
    .mp-tbl-tall { max-height: calc(100dvh - 275px); }
    .prod-line { font-size: 11.5px; line-height: 1.4; display: flex; align-items: center; gap: 5px; flex-wrap: wrap; }
    .frac-pill {
      display: inline-flex; align-items: center; padding: 1px 6px; border-radius: 999px;
      font-size: 10px; font-weight: 700; background: var(--bg-subtle); border: 1px solid var(--border-subtle); color: var(--tp-brand-primary);
    }
    .tbl-acts { display: flex; align-items: center; gap: 4px; flex-wrap: nowrap; white-space: nowrap; }
    .btn-xs { height: 26px !important; padding: 0 8px !important; font-size: 11px !important; }
    .sm-inp { height: 30px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px; }
    .file-btn { cursor: pointer; }
    @media (max-width: 1120px) { .mp-split { grid-template-columns: 1fr; } }
    @media (max-width: 720px) { .mp-grid-3, .mix-row { grid-template-columns: 1fr; } .mix-hdr { display: none; } }
  `],
})
export class MipeProPanelComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly auth = inject(AuthService);
  private readonly toast = inject(ToastService);
  private readonly confirm = inject(ConfirmModalService);
  private readonly destroyRef = inject(DestroyRef);
  private lastSedeId = '';

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly sub = signal<'tanques' | 'almacen' | 'monitoreo' | 'catalogo'>('tanques');

  @Input() set subTab(v: 'tanques' | 'almacen' | 'monitoreo' | 'catalogo') {
    if (v && v !== this.sub()) this.irSub(v);
  }
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly catEditMode = signal(false);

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
  semanaAlmacen = '';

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
      if (!this.lastSedeId) { this.lastSedeId = s; return; }
      if (s !== this.lastSedeId) {
        this.lastSedeId = s;
        this.cargarTodoTanques();
      }
    });
  }

  ngOnInit(): void {
    this.cargarTodoTanques();
  }

  irSub(s: 'tanques' | 'almacen' | 'monitoreo' | 'catalogo'): void {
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
        error: () => this.toast.error('No se pudo calcular sugerencia LRU'),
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

  onProductoSelect(ln: any, nombre: string): void {
    const found = this.catalogo().find(p => p.producto_comercial.toLowerCase() === String(nombre || '').toLowerCase());
    if (found) {
      ln.dosis_litro = found.dosis_litro;
      ln.frac_irac = found.frac_irac;
      ln.periodo_reentrada_h = found.periodo_reentrada_horas;
      if (found.blancos_biologicos && (!ln.objetivo_plaga || ln.objetivo_plaga === 'Trips' || ln.objetivo_plaga === 'Preventivo')) {
        ln.objetivo_plaga = String(found.blancos_biologicos).trim();
      }
    }
  }

  agregarLineaMezcla(): void {
    this.mezclaLineas.update(l => [...l, { producto_ingrediente: '', objetivo_plaga: 'Preventivo', dosis_litro: 1.0, frac_irac: '', periodo_reentrada_h: 4 }]);
  }

  quitarLineaMezcla(idx: number): void {
    this.mezclaLineas.update(l => l.filter((_, i) => i !== idx));
  }

  guardarMezcla(): void {
    const validas = this.mezclaLineas().filter(l => l.producto_ingrediente.trim());
    if (!validas.length) { this.toast.error('Agrega al menos un producto a la mezcla'); return; }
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
    const win = window.open('', '_blank', 'width=720,height=560');
    if (!win) { window.print(); return; }
    const actor = this.nombreUsuario();
    const rows = (t.productos || []).map((p: any) =>
      `<tr><td><b>${p.producto}</b></td><td>${p.ingrediente_activo || '-'}</td><td style="text-align:center">${p.categoria_toxicologica || '-'}</td><td>${p.objetivo_plaga}</td><td>${p.dosis}</td><td style="text-align:right">${p.cantidad_producto}</td><td>${p.frac_irac || '-'}</td></tr>`
    ).join('');
    win.document.write(`<html><body style="font-family:sans-serif;padding:18px;">
      <h2>Orden de Campo MIPE · ${t.mezcla_id}</h2>
      <p><b>Fecha:</b> ${t.fecha_programada} ${t.hora_programada} · <b>Bloque:</b> ${t.bloque} (${t.num_camas} camas) · <b>Agua:</b> ${t.volumen_agua_l} L</p>
      <p><b>Equipo:</b> ${t.equipo} · <b>Dirección:</b> ${t.direccion} · <b>Bombero:</b> ${t.bombero || '-'} · <b>Re-entrada segura:</b> ${t.reentrada_segura_hora}</p>
      <table border="1" cellspacing="0" cellpadding="6" width="100%" style="border-collapse:collapse;font-size:12px;"><thead><tr><th>Producto</th><th>Ingrediente Activo</th><th>Cat. Tox</th><th>Blanco</th><th>Dosis</th><th>Cantidad</th><th>FRAC</th></tr></thead><tbody>${rows}</tbody></table>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:32px;margin-top:32px;font-size:12px;">
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Emitido por:</b> ${actor}</div>
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Recibe / Ejecuta:</b> ${t.bombero || 'Operario de Campo'}</div>
      </div>
    </body></html>`);
    win.document.close();
    win.focus();
    win.print();
  }

  imprimirOrdenAlmacen(): void {
    const items = this.almacenItems();
    if (!items.length) return;
    const actor = this.nombreUsuario();
    const tanquesProg = this.tanques().filter((t: any) => t.estado === 'PROGRAMADA');
    const win = window.open('', '_blank', 'width=840,height=680');
    if (!win) { window.print(); return; }
    const rowsAlm = items.map((a: any) =>
      `<tr>
        <td><b>${a.producto}</b></td>
        <td>${a.frac_irac || '-'}</td>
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
    win.document.write(`<html><head><title>Orden de Almacén MIPE</title></head><body style="font-family:Arial,sans-serif;padding:22px;color:#111827;">
      <div style="display:flex;justify-content:space-between;align-items:flex-end;border-bottom:2px solid #1b4332;padding-bottom:8px;margin-bottom:14px;">
        <div>
          <h2 style="margin:0;color:#1b4332;">Orden Consolidada de Almacén · MIPE</h2>
          <p style="margin:4px 0 0;font-size:12px;color:#4b5563;">Finca: <b>${this.api.sedeId()}</b>${semTxt} · Emisión: ${new Date().toLocaleDateString('es-CO')} · Generado por: <b>${actor}</b></p>
        </div>
        <span style="font-size:11px;font-weight:700;padding:3px 8px;border:1px solid #1b4332;border-radius:4px;color:#1b4332;">ÓRDENES PROGRAMADAS</span>
      </div>
      <h4 style="margin:0 0 6px;">1. Consolidado de Insumos a Despachar</h4>
      <table border="1" cellspacing="0" cellpadding="6" width="100%" style="border-collapse:collapse;font-size:12px;margin-bottom:16px;">
        <thead style="background:#f3f4f6;"><tr><th>Producto Comercial</th><th>FRAC / IRAC</th><th>Cantidad Total</th><th>Órdenes</th><th>Bloques</th><th>Fechas</th></tr></thead>
        <tbody>${rowsAlm}</tbody>
      </table>
      ${rowsTan ? `<h4 style="margin:0 0 6px;">2. Detalle de Tanques Programados</h4>
      <table border="1" cellspacing="0" cellpadding="6" width="100%" style="border-collapse:collapse;font-size:11.5px;margin-bottom:22px;">
        <thead style="background:#f3f4f6;"><tr><th>Fecha / Hora</th><th>Bloque</th><th>Agua</th><th>Equipo</th><th>Mezcla</th></tr></thead>
        <tbody>${rowsTan}</tbody>
      </table>` : ''}
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:32px;margin-top:28px;font-size:12px;">
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Solicita:</b> ${actor}<br/><span style="color:#6b7280;font-size:11px;">Dirección de Producción</span></div>
        <div style="border-top:1px solid #374151;padding-top:6px;text-align:center;"><b>Entrega:</b> Almacén / Bodega</div>
      </div>
    </body></html>`);
    win.document.close();
    win.focus();
    win.print();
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

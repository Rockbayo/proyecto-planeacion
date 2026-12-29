import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import QRCode from 'qrcode';
import { SopApiService } from '../../core/services/sop-api.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ClickOutsideDirective } from '../../shared/directives/click-outside.directive';
import { ToastService } from '../../shared/toast/toast.service';
import { MoreMenuComponent } from '../../shared/more-menu/more-menu.component';

@Component({
  selector: 'app-plano-poscosecha',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent, ClickOutsideDirective, MoreMenuComponent],
  template: `
    <div class="pp-page">
      <div class="apex-card pp-toolbar">
        <div class="pp-tabs">
          <button type="button" class="apex-btn" [class.primary]="tab() === 'plano'" (click)="seleccionarTab('plano')">
            Plano de Siembras Vivo (Cama a Cama)
          </button>
          <button type="button" class="apex-btn" [class.primary]="tab() === 'piloto'" (click)="seleccionarTab('piloto')">
            Camas Piloto (Sorteo WAPE)
          </button>
          <button type="button" class="apex-btn" [class.primary]="tab() === 'poscosecha'" (click)="seleccionarTab('poscosecha')">
            Poscosecha Operativa (Exp. vs. Nac.)
          </button>
        </div>
        <div class="pp-tools">
          @if (tab() === 'plano') {
            <button type="button" class="apex-btn" (click)="imprimirQrLote()">Imprimir QR Lote</button>
            <button type="button" class="apex-btn primary" (click)="abrirNueva()">+ Nueva Siembra</button>
          } @else if (tab() === 'piloto') {
            <button type="button" class="apex-btn" (click)="resortearPiloto()">Re-sortear</button>
            <button type="button" class="apex-btn primary" [disabled]="!(pilotoSorteo()?.items?.length)" (click)="construirEtiquetasQr(pilotoSorteo().items)">Imprimir QR Piloto</button>
          } @else {
            <app-more-menu (exported)="exportarPoscosecha()" />
          }
        </div>
      </div>

      @if (loading()) {
        <div class="apex-card pp-loader"><app-sprout-loader size="md" label="Cargando información de campo..." /></div>
      } @else if (tab() === 'plano') {
        @if (planoData(); as pl) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Siembras Listadas" [value]="fmtInt(pl.kpis.siembras_listadas)" delta="Plano vivo" status="neutral" />
            <app-kpi-card label="Camas Ocupadas" [value]="fmtInt(pl.kpis.camas_ocupadas)" delta="En producción" status="optimal" />
            <app-kpi-card label="Plantas Vivas" [value]="fmtInt(pl.kpis.plantas_vivas)" delta="Neto en suelo" status="optimal" />
            <app-kpi-card label="Área Sembrada" [value]="fmtDec1(pl.kpis.area_sembrada_m2) + ' m²'" delta="Cobertura" status="neutral" />
          </div>

          @if (showNewForm()) {
            <div class="apex-card">
              <div class="sec-head">
                <h3>Registrar Nueva Siembra (Cama a Cama)</h3>
                <button type="button" class="apex-btn" (click)="showNewForm.set(false)">Cancelar</button>
              </div>
              <div class="pp-grid-4">
                <label class="fld">
                  <span>Bloque *</span>
                  <select [(ngModel)]="newForm.bloque">
                    @for (b of pl.bloques || ['01']; track b) { <option [value]="b">{{ b }}</option> }
                  </select>
                </label>
                <label class="fld"><span>Nave</span><input type="text" [(ngModel)]="newForm.nave" /></label>
                <label class="fld">
                  <span>Lado</span>
                  <select [(ngModel)]="newForm.lado"><option value="A">A</option><option value="B">B</option></select>
                </label>
                <label class="fld"><span>Cama *</span><input type="text" placeholder="Ej. 001" [(ngModel)]="newForm.cama" /></label>
                <label class="fld">
                  <span>Variedad *</span>
                  <input type="text" list="pp-var-list" placeholder="Variedad" [(ngModel)]="newForm.variedad" />
                  <datalist id="pp-var-list">
                    @for (v of pl.variedades || []; track v) { <option [value]="v"></option> }
                  </datalist>
                </label>
                <label class="fld"><span>Fecha Siembra</span><input type="date" [(ngModel)]="newForm.fecha_siembra" /></label>
                <label class="fld"><span>Plantas Sembradas</span><input type="number" min="0" [(ngModel)]="newForm.plantas_sembradas" /></label>
                <label class="fld"><span>Área (m²)</span><input type="number" min="0" step="0.5" [(ngModel)]="newForm.area_m2" /></label>
                <label class="fld"><span>Pinch</span><input type="text" placeholder="Ej. Simple / Doble" [(ngModel)]="newForm.pinch" /></label>
                <label class="fld"><span>Noches Luz</span><input type="number" min="0" [(ngModel)]="newForm.noches_luz" /></label>
                <label class="fld span-2"><span>Observaciones</span><input type="text" [(ngModel)]="newForm.observaciones" /></label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="crearSiembra()">Guardar Siembra</button>
              </div>
            </div>
          }

          @if (editRow(); as er) {
            <div class="apex-card">
              <div class="sec-head">
                <h3>Editar Siembra #{{ er.id }} (B{{ er.bloque }}·N{{ er.nave }}·{{ er.lado }}{{ er.cama }})</h3>
                <button type="button" class="apex-btn" (click)="editRow.set(null)">Cerrar</button>
              </div>
              <div class="pp-grid-4">
                <label class="fld"><span>Variedad</span><input type="text" list="pp-var-list" [(ngModel)]="er.variedad" /></label>
                <label class="fld"><span>Fecha Siembra</span><input type="date" [(ngModel)]="er.fecha_siembra" /></label>
                <label class="fld"><span>Plantas Sembradas</span><input type="number" min="0" [(ngModel)]="er.plantas_sembradas" /></label>
                <label class="fld"><span>Plantas Muertas</span><input type="number" min="0" [(ngModel)]="er.plantas_muertas" /></label>
                <label class="fld"><span>Pinch</span><input type="text" [(ngModel)]="er.pinch" /></label>
                <label class="fld"><span>Noches Luz</span><input type="number" min="0" [(ngModel)]="er.noches_luz" /></label>
                <label class="fld span-2"><span>Observaciones</span><input type="text" [(ngModel)]="er.observaciones" /></label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarEdicion()">Actualizar Cama</button>
              </div>
            </div>
          }

          <div class="apex-card pp-fill-card">
            <div class="sec-head">
              <h3>Inventario Vivo por Cama</h3>
              <div class="pp-filters">
                <div class="flt-pop-wrap" appClickOutside (appClickOutside)="filtrosOpen.set(false)">
                  <button type="button" class="apex-btn" (click)="filtrosOpen.set(!filtrosOpen())">
                    Filtros @if (filtrosCount() > 0) { <span class="flt-badge">{{ filtrosCount() }}</span> } ▾
                  </button>
                  @if (filtrosOpen()) {
                    <div class="flt-pop">
                      <label class="flt-fld">
                        <span>Bloque</span>
                        <select [(ngModel)]="filtroBloque" (ngModelChange)="cargarPlano()">
                          <option value="">Todos los bloques</option>
                          @for (b of pl.bloques || []; track b) { <option [value]="b">Bloque {{ b }}</option> }
                        </select>
                      </label>
                      <label class="flt-fld">
                        <span>Buscar cama o variedad</span>
                        <input type="text" placeholder="Ej. Alma o B01..." [(ngModel)]="filtroQ" (keyup.enter)="cargarPlano(); filtrosOpen.set(false)" />
                      </label>
                      <label class="chk-inline">
                        <input type="checkbox" [(ngModel)]="soloActivas" (ngModelChange)="cargarPlano()" />
                        <span>Solo activas</span>
                      </label>
                      <button type="button" class="apex-btn primary" (click)="cargarPlano(); filtrosOpen.set(false)">Aplicar</button>
                    </div>
                  }
                </div>
                @if (filtrosCount() > 0) {
                  <button type="button" class="apex-btn filter-clear-pill" (click)="limpiarFiltros()" aria-label="Limpiar filtros" title="Limpiar filtros">
                    <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                  </button>
                }
              </div>
            </div>
            <div class="apex-table-wrap pp-tbl-wrap">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Ubicación</th><th>Variedad</th><th>Fecha</th><th class="num">Plantas</th>
                    <th>Pinch</th><th class="num">Noches Luz</th><th>Estado</th><th>Acciones</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of pl.items || []; track r.id) {
                    <tr>
                      <td><strong>B{{ r.bloque }}·N{{ r.nave }}·{{ r.lado }}{{ r.cama }}</strong></td>
                      <td>{{ r.variedad }} <small class="muted-txt">({{ r.flor }})</small></td>
                      <td>{{ r.fecha_siembra }}</td>
                      <td class="num tabular-nums">{{ fmtInt(r.plantas_vivas) }}</td>
                      <td>{{ r.pinch || '-' }}</td>
                      <td class="num tabular-nums">{{ r.noches_luz || 0 }}</td>
                      <td>
                        <app-status-badge
                          [label]="r.estado"
                          [status]="r.estado === 'Terminado' ? 'neutral' : 'optimal'" />
                      </td>
                      <td class="pp-actions">
                        <button type="button" class="apex-btn" (click)="generarQrFila(r)">QR</button>
                        <button type="button" class="apex-btn" (click)="abrirEdicion(r)">Editar</button>
                        @if (r.estado !== 'Terminado') {
                          <button type="button" class="apex-btn" (click)="erradicar(r.id)">Erradicar</button>
                        }
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="8" class="u-empty-cell">Sin siembras registradas con los filtros actuales.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        }
      } @else if (tab() === 'piloto') {
        <div class="apex-card pp-fill-card">
          <div class="sec-head">
            <div>
              <h3>Plano de Camas Piloto (Sorteo Ponderado por WAPE)</h3>
              @if (pilotoSorteo(); as ps) {
                <small class="muted-txt">Semana {{ ps.semana_iso }} · Ocupación finca {{ ps.ocupacion_finca_pct }}% · {{ ps.total_camas }} camas en {{ ps.bloques }} bloque(s)</small>
              }
            </div>
            <div class="pp-tools pp-filters">
              <select [(ngModel)]="pilotoBloque" (ngModelChange)="cargarPiloto(false)">
                <option value="">Todos los bloques (≥90%)</option>
                @for (b of (pilotoSorteo()?.bloques_aptos || []); track b) {
                  <option [value]="b">Bloque {{ b }}</option>
                }
              </select>
              <label class="chk-inline"><input type="checkbox" [(ngModel)]="pilotoVig" (ngModelChange)="cargarPiloto(false)" /> Vigilancia</label>
              <label class="chk-inline"><input type="checkbox" [(ngModel)]="pilotoEst" (ngModelChange)="cargarPiloto(false)" /> Estables</label>
            </div>
          </div>
          <div class="apex-table-wrap pp-tbl-wrap">
            <table class="apex-table compact-tbl">
              <thead>
                <tr>
                  <th>Bloque</th><th>Nave</th><th>Lado</th><th>Cama</th><th>Variedad</th><th>Flor</th>
                  <th>F. Siembra</th><th>Corte Est.</th><th class="num">Plantas</th><th class="num">WAPE %</th>
                  <th>Prioridad</th><th>QR</th>
                </tr>
              </thead>
              <tbody>
                @for (row of (pilotoSorteo()?.items || []); track row.bloque + '-' + row.cama + '-' + row.variedad) {
                  <tr>
                    <td><strong>{{ row.bloque }}</strong></td>
                    <td>{{ row.nave }}</td>
                    <td>{{ row.lado }}</td>
                    <td><strong>{{ row.cama }}</strong></td>
                    <td><strong>{{ row.variedad }}</strong></td>
                    <td>{{ row.flor }}</td>
                    <td>{{ row.fecha_siembra }}</td>
                    <td>{{ row.fecha_corte_est }}</td>
                    <td class="num tabular-nums">{{ fmtInt(row.plantas) }}</td>
                    <td class="num tabular-nums">{{ row.wape_pct !== null && row.wape_pct !== undefined ? fmtDec1(row.wape_pct) + '%' : 'N/A' }}</td>
                    <td>
                      <app-status-badge
                        [label]="row.nivel"
                        [status]="row.nivel === 'PRIORITARIA' ? 'warning' : (row.nivel === 'ESTABLE' ? 'optimal' : 'neutral')" />
                    </td>
                    <td><button type="button" class="apex-btn" (click)="generarQrFila(row)">QR</button></td>
                  </tr>
                } @empty {
                  <tr><td colspan="12" class="u-empty-cell">Sin camas piloto asignadas para los filtros seleccionados.</td></tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      } @else {
        @if (poscData(); as pc) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Tallos Recepción" [value]="fmtInt(pc.kpis.tallos_recepcion)" delta="Total recibido" status="neutral" />
            <app-kpi-card label="Tallos Exportables" [value]="fmtInt(pc.kpis.tallos_exportables)" [delta]="fmtDec1(pc.kpis.pct_exportable) + '%'" status="optimal" />
            <app-kpi-card label="Nacional (% Nac.)" [value]="fmtInt(pc.kpis.tallos_nacional)" [delta]="fmtDec1(pc.kpis.pct_nacional) + '%'" [status]="pc.kpis.pct_nacional <= 12 ? 'optimal' : 'warning'" />
            <app-kpi-card
              label="Prod. Exportable"
              [value]="fmtDec1(pc.kpis.productividad_exportable_m2_anual) + ' t/m²/año'"
              [delta]="'Área: ' + fmtInt(pc.kpis.area_productiva_m2) + ' m²'"
              status="optimal" />
          </div>

          <div class="pp-split">
            <div class="apex-card">
              <div class="sec-head"><h3>Registrar Clasificación Diaria</h3></div>
              <div class="pp-grid-2">
                <label class="fld"><span>Fecha</span><input type="date" [(ngModel)]="poscForm.fecha" /></label>
                <label class="fld">
                  <span>Bloque *</span>
                  <select [(ngModel)]="poscForm.bloque">
                    @for (b of pc.bloques || ['01']; track b) { <option [value]="b">{{ b }}</option> }
                  </select>
                </label>
                <label class="fld span-2">
                  <span>Variedad *</span>
                  <input type="text" list="pp-posc-vars" placeholder="Variedad" [(ngModel)]="poscForm.variedad" />
                  <datalist id="pp-posc-vars">
                    @for (v of pc.variedades || []; track v) { <option [value]="v"></option> }
                  </datalist>
                </label>
                <label class="fld"><span>Tallos Recepción *</span><input type="number" min="0" [(ngModel)]="poscForm.tallos_recepcion" /></label>
                <label class="fld"><span>Tallos Exportables *</span><input type="number" min="0" [(ngModel)]="poscForm.tallos_exportables" /></label>
                <label class="fld"><span>Tallos Nacional (auto si vacío)</span><input type="number" min="0" [(ngModel)]="poscForm.tallos_nacional" /></label>
                <label class="fld"><span>Observaciones</span><input type="text" [(ngModel)]="poscForm.observaciones" /></label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarPoscosecha()">Guardar Clasificación</button>
              </div>
            </div>

            <div class="apex-card">
              <div class="sec-head"><h3>Histórico de Poscosecha Operativa</h3></div>
              <div class="apex-table-wrap pp-tbl-wrap">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Fecha</th><th>Bloque</th><th>Variedad</th><th class="num">Recep.</th><th class="num">Export.</th><th class="num">Nac.</th><th class="num">% Nac.</th></tr>
                  </thead>
                  <tbody>
                    @for (r of pc.items || []; track r.id) {
                      <tr>
                        <td>{{ r.fecha }}</td>
                        <td><strong>{{ r.bloque }}</strong></td>
                        <td>{{ r.variedad }}</td>
                        <td class="num tabular-nums">{{ fmtInt(r.tallos_recepcion) }}</td>
                        <td class="num tabular-nums"><strong>{{ fmtInt(r.tallos_exportables) }}</strong></td>
                        <td class="num tabular-nums">{{ fmtInt(r.tallos_nacional) }}</td>
                        <td class="num tabular-nums">{{ fmtDec1(r.pct_nacional) }}%</td>
                      </tr>
                    } @empty {
                      <tr><td colspan="7" class="u-empty-cell">Sin registros de poscosecha todavía.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        }
      }

      @if (qrEtiquetas().length) {
        <div class="qr-modal-bg" (click)="qrEtiquetas.set([])" role="dialog" aria-modal="true" aria-label="Etiquetas QR de Camas">
          <div class="apex-card qr-modal" (click)="$event.stopPropagation()">
            <div class="sec-head">
              <h3>Etiquetas QR · Camas Piloto ({{ qrEtiquetas().length }})</h3>
              <div class="pp-actions">
                <button type="button" class="apex-btn primary" (click)="imprimirVentanaQr()">Imprimir</button>
                <button type="button" class="apex-btn" (click)="qrEtiquetas.set([])">Cerrar</button>
              </div>
            </div>
            <div class="qr-labels-grid">
              @for (et of qrEtiquetas(); track et.uri) {
                <div class="qr-label-card">
                  <img [src]="et.dataUrl" [alt]="et.titulo" width="132" height="132" />
                  <strong>{{ et.titulo }}</strong>
                  <small>{{ et.variedad }}</small>
                  <code>{{ et.uri }}</code>
                </div>
              }
            </div>
          </div>
        </div>
      }
    </div>
  `,
  styles: [`
    .pp-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; flex-shrink: 0; }
    .pp-tabs, .pp-tools, .pp-filters, .pp-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .pp-sede { font-size: 12px; color: var(--text-secondary); strong { color: var(--tp-brand-primary); } }
    .pp-page { display: flex; flex-direction: column; gap: 10px; flex: 1 1 0%; min-height: 0; }
    .pp-page > .apex-kpi-grid { flex-shrink: 0; }
    .pp-loader { display: flex; justify-content: center; padding: 36px; }
    .sec-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; flex-shrink: 0; h3 { margin: 0; font-size: 14px; font-weight: 700; } }
    .pp-grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
    .pp-grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .pp-split { display: grid; grid-template-columns: 0.9fr 1.3fr; gap: 12px; align-items: stretch; flex: 1 1 0%; min-height: 0; > .apex-card { display: flex; flex-direction: column; min-height: 0; } }
    .span-2 { grid-column: span 2; }
    .fld {
      display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; font-weight: 600; color: var(--text-secondary);
      input, select { height: 34px; padding: 0 9px; border-radius: 7px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12.5px; }
    }
    .pp-filters { select, input[type="text"] { height: 30px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px; } }
    .flt-pop-wrap { position: relative; display: inline-flex; }
    .flt-badge { display: inline-flex; align-items: center; justify-content: center; min-width: 17px; height: 17px; padding: 0 5px; border-radius: 999px; background: var(--tp-brand-primary); color: #fff; font-size: 10px; font-weight: 700; margin-left: 4px; }
    .flt-pop { position: absolute; top: calc(100% + 6px); right: 0; z-index: 45; width: 250px; padding: 12px; border-radius: 10px; background: var(--bg-surface); border: 1px solid var(--border-subtle); box-shadow: 0 12px 32px rgba(0, 0, 0, 0.18); display: flex; flex-direction: column; gap: 10px; }
    .flt-fld { display: flex; flex-direction: column; gap: 4px; font-size: 11px; font-weight: 600; color: var(--text-secondary); }
    .chk-inline { display: inline-flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text-secondary); cursor: pointer; }
    .act-end { display: flex; justify-content: flex-end; margin-top: 10px; }
    .pp-fill-card { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; }
    .pp-tbl-wrap { flex: 1 1 0%; min-height: 0; overflow: auto; }
    .muted-txt { color: var(--text-muted); font-size: 11px; }
    .qr-modal-bg { position: fixed; inset: 0; z-index: 120; background: var(--modal-backdrop); display: grid; place-items: center; padding: 16px; }
    .qr-modal { width: min(760px, 94vw); max-height: 85vh; overflow-y: auto; }
    .qr-labels-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(180px, 1fr)); gap: 10px; }
    .qr-label-card {
      display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px; border-radius: 9px;
      background: var(--bg-subtle); border: 1px solid var(--border-subtle); text-align: center;
      code { font-size: 9.5px; color: var(--text-muted); word-break: break-all; }
    }
    @media (max-width: 1120px) { .pp-grid-4, .pp-grid-2, .pp-split { grid-template-columns: 1fr; } .span-2 { grid-column: span 1; } .pp-tbl-wrap { max-height: 460px; } }
  `],
})
export class PlanoPoscosechaComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private lastSedeId = '';

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly tab = signal<'plano' | 'piloto' | 'poscosecha'>('plano');
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly showNewForm = signal(false);
  readonly editRow = signal<any>(null);
  readonly planoData = signal<any>(null);
  readonly pilotoSorteo = signal<any>(null);
  readonly poscData = signal<any>(null);
  readonly qrEtiquetas = signal<Array<{ titulo: string; variedad: string; uri: string; dataUrl: string }>>([]);

  pilotoBloque = '';
  pilotoVig = true;
  pilotoEst = false;
  private pilotoSeed = 0;

  readonly filtrosOpen = signal(false);
  filtroBloque = '';
  filtroQ = '';
  soloActivas = true;

  filtrosCount(): number {
    return (this.filtroBloque ? 1 : 0) + (this.filtroQ.trim() ? 1 : 0) + (!this.soloActivas ? 1 : 0);
  }

  limpiarFiltros(): void {
    this.filtroBloque = '';
    this.filtroQ = '';
    this.soloActivas = true;
    this.filtrosOpen.set(false);
    this.cargarPlano();
  }

  private readonly hoy = new Date().toISOString().slice(0, 10);

  newForm = {
    bloque: '01', nave: '01', lado: 'A', cama: '', variedad: '',
    fecha_siembra: this.hoy, plantas_sembradas: 4600, area_m2: 36,
    pinch: '', noches_luz: 0, observaciones: '',
  };

  poscForm: {
    fecha: string; bloque: string; variedad: string;
    tallos_recepcion: number; tallos_exportables: number;
    tallos_nacional: number | null; observaciones: string;
  } = {
    fecha: this.hoy, bloque: '01', variedad: '',
    tallos_recepcion: 0, tallos_exportables: 0, tallos_nacional: null, observaciones: '',
  };

  constructor() {
    effect(() => {
      const sede = this.api.sedeId();
      if (!this.lastSedeId) {
        this.lastSedeId = sede;
        return;
      }
      if (sede !== this.lastSedeId) {
        this.lastSedeId = sede;
        this.planoData.set(null);
        this.pilotoSorteo.set(null);
        this.poscData.set(null);
        this.editRow.set(null);
        this.showNewForm.set(false);
        if (this.tab() === 'plano') this.cargarPlano();
        else if (this.tab() === 'piloto') this.cargarPiloto(false);
        else this.cargarPoscosecha();
      }
    });
  }

  ngOnInit(): void {
    this.cargarPlano();
  }

  seleccionarTab(t: 'plano' | 'piloto' | 'poscosecha'): void {
    this.tab.set(t);
    if (t === 'plano' && !this.planoData()) this.cargarPlano();
    if (t === 'piloto' && !this.pilotoSorteo()) this.cargarPiloto(false);
    if (t === 'poscosecha' && !this.poscData()) this.cargarPoscosecha();
  }

  cargarPiloto(_resortear = false): void {
    this.loading.set(true);
    this.api.getM02PlanoPiloto({
      incluirVigilancia: this.pilotoVig,
      incluirEstables: this.pilotoEst,
      bloque: this.pilotoBloque || undefined,
      seedOffset: this.pilotoSeed,
    }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (res) => {
        this.pilotoSorteo.set(res);
        this.loading.set(false);
      },
      error: () => {
        this.loading.set(false);
        this.toast.error('No se pudo cargar el sorteo de Camas Piloto.');
      },
    });
  }

  resortearPiloto(): void {
    this.pilotoSeed += 1;
    this.cargarPiloto(true);
  }

  cargarPlano(): void {
    this.loading.set(true);
    this.api.getPlanoVivo(this.filtroBloque, this.filtroQ, this.soloActivas).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.planoData.set(r);
        if (r?.bloques?.length && !this.newForm.bloque) this.newForm.bloque = r.bloques[0];
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.toast.error(err?.error?.detail || 'Error cargando plano de siembras');
      },
    });
  }

  cargarPoscosecha(): void {
    this.loading.set(true);
    this.api.getPoscosechaOperativa().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.poscData.set(r);
        if (r?.bloques?.length) this.poscForm.bloque = r.bloques[0];
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.toast.error(err?.error?.detail || 'Error cargando poscosecha operativa');
      },
    });
  }

  abrirNueva(): void {
    this.editRow.set(null);
    this.showNewForm.set(!this.showNewForm());
  }

  crearSiembra(): void {
    if (!this.newForm.bloque || !this.newForm.cama.trim() || !this.newForm.variedad.trim()) {
      this.toast.error('Bloque, cama y variedad son requeridos');
      return;
    }
    this.saving.set(true);
    this.api.crearSiembraPlanoVivo(this.newForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.showNewForm.set(false);
        this.newForm.cama = '';
        this.toast.success('Siembra registrada en Plano Vivo');
        this.cargarPlano();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error creando siembra');
      },
    });
  }

  abrirEdicion(row: any): void {
    this.showNewForm.set(false);
    this.editRow.set({ ...row });
  }

  guardarEdicion(): void {
    const er = this.editRow();
    if (!er) return;
    this.saving.set(true);
    this.api.editarSiembraPlanoVivo(er.id, er).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.editRow.set(null);
        this.toast.success('Siembra actualizada');
        this.cargarPlano();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error actualizando siembra');
      },
    });
  }

  erradicar(id: number): void {
    this.api.cerrarSiembraPlanoVivo(id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.toast.success('Siembra cerrada / erradicada');
        this.cargarPlano();
      },
      error: () => this.toast.error('No se pudo cerrar la siembra'),
    });
  }

  guardarPoscosecha(): void {
    if (!this.poscForm.bloque || !this.poscForm.variedad.trim()) {
      this.toast.error('Bloque y variedad son requeridos');
      return;
    }
    this.saving.set(true);
    this.api.registrarPoscosechaDiaria(this.poscForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Clasificación diaria registrada');
        this.poscForm.tallos_recepcion = 0;
        this.poscForm.tallos_exportables = 0;
        this.poscForm.tallos_nacional = null;
        this.cargarPoscosecha();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error registrando poscosecha');
      },
    });
  }

  exportarPoscosecha(): void {
    this.api.exportPoscosechaExcel().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, `Poscosecha_Operativa_${this.api.sedeId()}.xlsx`),
      error: () => this.toast.error('No se pudo exportar Excel de poscosecha'),
    });
  }

  async generarQrFila(row: any): Promise<void> {
    await this.construirEtiquetasQr([row]);
  }

  imprimirQrLote(): void {
    this.api.getM02PlanoPiloto({
      incluirVigilancia: true,
      incluirEstables: false,
      bloque: this.filtroBloque || undefined,
    }).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: async (res) => {
        const rows = res?.items || [];
        if (!rows.length) {
          this.toast.error('No hay Camas Piloto asignadas para los filtros actuales (requiere bloques ≥90% ocupación).');
          return;
        }
        await this.construirEtiquetasQr(rows);
      },
      error: () => this.toast.error('No se pudo consultar el plano de Camas Piloto.'),
    });
  }

  async construirEtiquetasQr(rows: any[]): Promise<void> {
    const out: Array<{ titulo: string; variedad: string; uri: string; dataUrl: string }> = [];
    for (const r of rows) {
      const params = new URLSearchParams({
        b: String(r.bloque || ''),
        n: String(r.nave || ''),
        l: String(r.lado || ''),
        c: String(r.cama || ''),
        v: String(r.variedad || ''),
      });
      const uri = `terraplan://cama?${params.toString()}`;
      const dataUrl = await QRCode.toDataURL(uri, { width: 160, margin: 1 });
      out.push({
        titulo: `B${r.bloque} · N${r.nave} · ${r.lado}${r.cama}`,
        variedad: String(r.variedad || ''),
        uri,
        dataUrl,
      });
    }
    this.qrEtiquetas.set(out);
  }

  imprimirVentanaQr(): void {
    const items = this.qrEtiquetas();
    if (!items.length) return;
    const win = window.open('', '_blank', 'width=820,height=640');
    if (!win) {
      window.print();
      return;
    }
    const cards = items.map(et =>
      `<div style="border:1px solid #ccc;padding:10px;border-radius:8px;text-align:center;width:185px;font-family:sans-serif;">
        <img src="${et.dataUrl}" width="140" height="140"/>
        <div style="font-weight:700;font-size:13px;margin-top:4px;">${et.titulo}</div>
        <div style="font-size:11px;color:#444;">${et.variedad}</div>
      </div>`
    ).join('');
    win.document.write(`<html><body style="display:flex;flex-wrap:wrap;gap:12px;padding:16px;">${cards}</body></html>`);
    win.document.close();
    win.focus();
    win.print();
    this.qrEtiquetas.set([]);
  }
}

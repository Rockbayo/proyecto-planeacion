import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, OnDestroy, OnInit, ViewChild, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { SopApiService } from '../../core/services/sop-api.service';
import { OfflineCampoQueueService } from '../../core/services/offline-campo-queue.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-campo-suite',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent],
  template: `
    <div class="cs-page">
      <div class="apex-card cs-toolbar">
        <div class="cs-tabs">
          <button type="button" class="apex-btn" [class.primary]="tab() === 'movil'" (click)="seleccionarTab('movil')">
            Captura Móvil (Piloto &amp; Corte)
          </button>
          <button type="button" class="apex-btn" [class.primary]="tab() === 'mo'" (click)="seleccionarTab('mo')">
            Mano de Obra (MO)
          </button>
          <button type="button" class="apex-btn" [class.primary]="tab() === 'mipe'" (click)="seleccionarTab('mipe')">
            Planes Aspersión &amp; MIPE
          </button>
        </div>
        <div class="act-btns">
          <app-status-badge
            [label]="offlineQueue.online() ? 'En línea' : 'Sin red (Offline)'"
            [status]="offlineQueue.online() ? 'optimal' : 'warning'" />
          @if (offlineQueue.pendingCount() > 0) {
            <button
              type="button"
              class="apex-btn primary"
              [disabled]="!offlineQueue.online() || offlineQueue.syncing()"
              (click)="sincronizarPendientes()">
              {{ offlineQueue.syncing() ? 'Sincronizando...' : ('Sincronizar (' + offlineQueue.pendingCount() + ')') }}
            </button>
          }
          <button type="button" class="apex-btn" (click)="exportarExcel()">Exportar .xlsx</button>
          <span class="cs-sede">Finca: <strong>{{ api.sedeId() }}</strong></span>
        </div>
      </div>

      @if (loading()) {
        <div class="apex-card cs-loader"><app-sprout-loader size="md" label="Cargando Suite Autónoma de Campo..." /></div>
      } @else if (tab() === 'movil') {
        @if (movilData(); as m) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Capturas Recientes" [value]="fmtInt(m.kpis.capturas)" delta="Campo en vivo" status="neutral" />
            <app-kpi-card label="Tallos Cosechados" [value]="fmtInt(m.kpis.tallos_cosechados)" delta="Acumulado" status="optimal" />
            <app-kpi-card label="Tallos Descarte" [value]="fmtInt(m.kpis.tallos_descarte)" delta="Merma campo" status="warning" />
            <app-kpi-card label="% Merma" [value]="fmtDec1(m.kpis.merma_pct) + '%'" delta="Meta ≤ 5,0%" [status]="m.kpis.merma_pct <= 5 ? 'optimal' : 'critical'" />
          </div>

          <div class="cs-split">
            <div class="apex-card">
              <div class="sec-head">
                <h3>Captura Rápida en Invernadero</h3>
                <div class="mode-row">
                  <button type="button" class="apex-btn" [class.primary]="capForm.tipo === 'CORTE_DIARIO'" (click)="capForm.tipo = 'CORTE_DIARIO'">Corte Diario</button>
                  <button type="button" class="apex-btn" [class.primary]="capForm.tipo === 'PILOTO_CORTE'" (click)="capForm.tipo = 'PILOTO_CORTE'">Cama Piloto</button>
                </div>
              </div>
              <div class="qr-bar">
                <input
                  type="text"
                  class="qr-inp"
                  placeholder="Pegar o escanear QR: terraplan://cama?b=01&n=01&l=A&c=001&v=..."
                  [(ngModel)]="qrRawInput"
                  (keyup.enter)="aplicarQr()" />
                <button type="button" class="apex-btn" (click)="aplicarQr()">Aplicar QR</button>
                <button type="button" class="apex-btn" (click)="toggleCamaraQr()">{{ scanningQr() ? 'Detener Cámara' : 'Cámara QR' }}</button>
              </div>
              @if (scanningQr()) {
                <div class="qr-cam-box">
                  <video #qrVideo autoplay playsinline muted class="qr-video"></video>
                </div>
              }
              <div class="touch-grid">
                <label class="fld"><span>Fecha</span><input type="date" [(ngModel)]="capForm.fecha" /></label>
                <label class="fld">
                  <span>Bloque *</span>
                  <select [(ngModel)]="capForm.bloque">
                    @for (b of m.bloques || ['01']; track b) { <option [value]="b">{{ b }}</option> }
                  </select>
                </label>
                <label class="fld"><span>Nave</span><input type="text" placeholder="01" [(ngModel)]="capForm.nave" /></label>
                <label class="fld">
                  <span>Lado</span>
                  <select [(ngModel)]="capForm.lado">
                    <option value="A">A</option>
                    <option value="B">B</option>
                  </select>
                </label>
                <label class="fld"><span>Cama</span><input type="text" placeholder="001" [(ngModel)]="capForm.cama" /></label>
                <label class="fld">
                  <span>Variedad *</span>
                  <input type="text" list="var-list-campo" placeholder="Nombre variedad" [(ngModel)]="capForm.variedad" />
                  <datalist id="var-list-campo">
                    @for (v of m.variedades || []; track v) { <option [value]="v"></option> }
                  </datalist>
                </label>
                <label class="fld"><span>Tallos Cosechados</span><input type="number" min="0" [(ngModel)]="capForm.tallos_cosechados" /></label>
                <label class="fld"><span>Tallos Descarte</span><input type="number" min="0" [(ngModel)]="capForm.tallos_descarte" /></label>
                <label class="fld span-2">
                  <span>Causal de Merma (opcional)</span>
                  <select [(ngModel)]="capForm.causal_merma">
                    <option value="">Sin merma / N/A</option>
                    @for (c of m.causales || []; track c) { <option [value]="c">{{ c }}</option> }
                  </select>
                </label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary touch-submit" [disabled]="saving()" (click)="guardarCaptura()">
                  {{ saving() ? 'Guardando...' : 'Registrar Captura de Campo' }}
                </button>
              </div>
            </div>

            <div class="apex-card">
              <div class="sec-head"><h3>Últimas Capturas Registradas</h3></div>
              <div class="apex-table-wrap cs-tbl-wrap">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Fecha</th><th>Tipo</th><th>Ubicación</th><th>Variedad</th><th class="num">Cosech.</th><th class="num">Desc.</th><th>Causal</th></tr>
                  </thead>
                  <tbody>
                    @for (r of m.items || []; track r.id) {
                      <tr>
                        <td>{{ r.fecha }}</td>
                        <td><app-status-badge [label]="r.tipo === 'PILOTO_CORTE' ? 'Piloto' : 'Corte'" [status]="r.tipo === 'PILOTO_CORTE' ? 'optimal' : 'neutral'" /></td>
                        <td>B{{ r.bloque }}·N{{ r.nave || '-' }}·{{ r.lado || '-' }}{{ r.cama }}</td>
                        <td><strong>{{ r.variedad }}</strong></td>
                        <td class="num tabular-nums">{{ fmtInt(r.tallos_cosechados) }}</td>
                        <td class="num tabular-nums">{{ fmtInt(r.tallos_descarte) }}</td>
                        <td>{{ r.causal_merma || '-' }}</td>
                      </tr>
                    } @empty {
                      <tr><td colspan="7" class="u-empty-cell">Sin capturas móviles registradas todavía.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        }
      } @else if (tab() === 'mo') {
        @if (moData(); as mo) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Horas Programadas" [value]="fmtDec1(mo.kpis.horas_totales) + ' h'" delta="Presupuesto MO" status="neutral" />
            <app-kpi-card label="Operarios Req / Asig" [value]="mo.kpis.operarios_requeridos + ' / ' + mo.kpis.operarios_asignados" delta="Cuadrillas" status="optimal" />
            <app-kpi-card
              label="Brecha Operarios"
              [value]="(mo.kpis.brecha_operarios >= 0 ? '+' : '') + mo.kpis.brecha_operarios"
              delta="Asignados - Req."
              [status]="mo.kpis.brecha_operarios >= 0 ? 'optimal' : 'critical'" />
            <app-kpi-card label="Costo Estimado MO" [value]="'$' + fmtInt(mo.kpis.costo_estimado)" delta="Total programado" status="neutral" />
          </div>

          <div class="cs-split">
            <div class="apex-card">
              <div class="sec-head"><h3>Programar Cuadrilla &amp; Presupuesto MO</h3></div>
              <div class="touch-grid">
                <label class="fld"><span>Semana (YYYYWW) *</span><input type="text" placeholder="Ej. 202652" [(ngModel)]="moForm.semana" /></label>
                <label class="fld">
                  <span>Labor *</span>
                  <select [(ngModel)]="moForm.labor">
                    <option value="Propagación">Propagación</option>
                    <option value="Siembra">Siembra</option>
                    <option value="Desbotone">Desbotone</option>
                    <option value="Cosecha">Cosecha</option>
                    <option value="Fitosanidad">Fitosanidad / MIPE</option>
                    <option value="Mantenimiento">Mantenimiento</option>
                  </select>
                </label>
                <label class="fld"><span>Operarios Requeridos</span><input type="number" min="0" [(ngModel)]="moForm.operarios_requeridos" /></label>
                <label class="fld"><span>Operarios Asignados</span><input type="number" min="0" [(ngModel)]="moForm.operarios_asignados" /></label>
                <label class="fld"><span>Horas Totales</span><input type="number" min="0" step="0.5" [(ngModel)]="moForm.horas_totales" /></label>
                <label class="fld"><span>Costo / Hora</span><input type="number" min="0" [(ngModel)]="moForm.costo_hora" /></label>
                <label class="fld span-2"><span>Observaciones</span><input type="text" placeholder="Notas de cuadrilla" [(ngModel)]="moForm.observaciones" /></label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarMo()">Guardar Programación MO</button>
              </div>
            </div>

            <div class="apex-card">
              <div class="sec-head"><h3>Plan Semanal de Mano de Obra</h3></div>
              <div class="apex-table-wrap cs-tbl-wrap">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Semana</th><th>Labor</th><th class="num">Req.</th><th class="num">Asig.</th><th class="num">Brecha</th><th class="num">Horas</th><th class="num">Costo</th><th></th></tr>
                  </thead>
                  <tbody>
                    @for (r of mo.items || []; track r.id) {
                      <tr>
                        <td><strong>{{ r.semana }}</strong></td>
                        <td>{{ r.labor }}</td>
                        <td class="num tabular-nums">{{ r.operarios_requeridos }}</td>
                        <td class="num tabular-nums">{{ r.operarios_asignados }}</td>
                        <td class="num tabular-nums">{{ r.brecha_operarios >= 0 ? '+' : '' }}{{ r.brecha_operarios }}</td>
                        <td class="num tabular-nums">{{ fmtDec1(r.horas_totales) }}</td>
                        <td class="num tabular-nums">{{ '$' + fmtInt(r.costo_estimado) }}</td>
                        <td><button type="button" class="apex-btn" (click)="eliminarMo(r.id)">Eliminar</button></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="8" class="u-empty-cell">Sin registros de mano de obra todavía.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        }
      } @else {
        @if (mipeData(); as mp) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Órdenes Totales" [value]="fmtInt(mp.kpis.total)" delta="MIPE / Aspersión" status="neutral" />
            <app-kpi-card label="Programadas" [value]="fmtInt(mp.kpis.programadas)" delta="Pendientes" status="warning" />
            <app-kpi-card label="Aplicadas" [value]="fmtInt(mp.kpis.aplicadas)" delta="Ejecutadas" status="optimal" />
            <app-kpi-card label="% Cumplimiento" [value]="fmtDec1(mp.kpis.cumplimiento_pct) + '%'" delta="Meta ≥ 90%" [status]="mp.kpis.cumplimiento_pct >= 90 ? 'optimal' : 'warning'" />
          </div>

          <div class="cs-split">
            <div class="apex-card">
              <div class="sec-head"><h3>Nueva Orden de Aspersión / MIPE</h3></div>
              <div class="touch-grid">
                <label class="fld"><span>Fecha Programada</span><input type="date" [(ngModel)]="mipeForm.fecha_programada" /></label>
                <label class="fld">
                  <span>Bloque *</span>
                  <select [(ngModel)]="mipeForm.bloque">
                    @for (b of mp.bloques || ['01']; track b) { <option [value]="b">{{ b }}</option> }
                  </select>
                </label>
                <label class="fld"><span>Objetivo / Plaga *</span><input type="text" placeholder="Ej. Trips, Ácaros, Botrytis" [(ngModel)]="mipeForm.objetivo_plaga" /></label>
                <label class="fld"><span>Producto / Ingrediente *</span><input type="text" placeholder="Nombre comercial / i.a." [(ngModel)]="mipeForm.producto_ingrediente" /></label>
                <label class="fld"><span>Dosis / Ha</span><input type="text" placeholder="Ej. 1.5 cc/L" [(ngModel)]="mipeForm.dosis_ha" /></label>
                <label class="fld"><span>Volumen Agua (L)</span><input type="number" min="0" [(ngModel)]="mipeForm.volumen_agua_l" /></label>
                <label class="fld span-2"><span>Responsable</span><input type="text" placeholder="Operario o supervisor" [(ngModel)]="mipeForm.responsable" /></label>
              </div>
              <div class="act-end">
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="crearMipe()">Programar Aspersión</button>
              </div>
            </div>

            <div class="apex-card">
              <div class="sec-head"><h3>Programa Fitosanitario (MIPE)</h3></div>
              <div class="apex-table-wrap cs-tbl-wrap">
                <table class="apex-table compact-tbl">
                  <thead>
                    <tr><th>Fecha</th><th>Bloque</th><th>Plaga / Obj.</th><th>Producto</th><th>Dosis</th><th>Estado</th><th>Acciones</th></tr>
                  </thead>
                  <tbody>
                    @for (r of mp.items || []; track r.id) {
                      <tr>
                        <td>{{ r.fecha_programada }}</td>
                        <td><strong>{{ r.bloque }}</strong></td>
                        <td>{{ r.objetivo_plaga }}</td>
                        <td>{{ r.producto_ingrediente }}</td>
                        <td>{{ r.dosis_ha || '-' }}</td>
                        <td>
                          <app-status-badge
                            [label]="r.estado"
                            [status]="r.estado === 'APLICADA' ? 'optimal' : (r.estado === 'CANCELADA' ? 'neutral' : 'warning')" />
                        </td>
                        <td class="act-btns">
                          @if (r.estado === 'PROGRAMADA') {
                            <button type="button" class="apex-btn primary" (click)="cambiarEstadoMipe(r.id, 'APLICADA')">Aplicada</button>
                            <button type="button" class="apex-btn" (click)="cambiarEstadoMipe(r.id, 'CANCELADA')">Cancelar</button>
                          } @else {
                            <span>{{ r.fecha_ejecucion || '-' }}</span>
                          }
                        </td>
                      </tr>
                    } @empty {
                      <tr><td colspan="7" class="u-empty-cell">Sin órdenes de aspersión programadas.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        }
      }
    </div>
  `,
  styles: [`
    .cs-page { display: flex; flex-direction: column; gap: 12px; }
    .cs-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
    .cs-tabs, .mode-row, .act-btns { display: flex; gap: 6px; flex-wrap: wrap; }
    .cs-sede { font-size: 12px; color: var(--text-secondary); strong { color: var(--tp-brand-primary); } }
    .cs-loader { display: flex; justify-content: center; padding: 36px; }
    .cs-split { display: grid; grid-template-columns: 0.95fr 1.25fr; gap: 12px; align-items: start; }
    .sec-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; h3 { margin: 0; font-size: 14px; font-weight: 700; } }
    .touch-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .span-2 { grid-column: span 2; }
    .fld {
      display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; font-weight: 600; color: var(--text-secondary);
      input, select {
        height: 36px; padding: 0 9px; border-radius: 7px; border: 1px solid var(--border-strong);
        background: var(--bg-subtle); color: var(--text-primary); font-size: 13px;
      }
    }
    .act-end { display: flex; justify-content: flex-end; margin-top: 12px; }
    .touch-submit { min-height: 40px; padding: 0 16px; }
    .cs-tbl-wrap { max-height: calc(100dvh - 300px); min-height: 260px; overflow: auto; }
    .qr-bar { display: flex; gap: 6px; margin-bottom: 10px; flex-wrap: wrap; }
    .qr-inp { flex: 1; min-width: 180px; height: 34px; padding: 0 9px; border-radius: 7px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px; }
    .qr-cam-box { margin-bottom: 10px; border-radius: 8px; overflow: hidden; border: 1px solid var(--border-subtle); max-height: 220px; }
    .qr-video { width: 100%; max-height: 220px; object-fit: cover; display: block; }
    @media (max-width: 980px) { .cs-split, .touch-grid { grid-template-columns: 1fr; } .span-2 { grid-column: span 1; } .touch-submit { width: 100%; } }
  `],
})
export class CampoSuiteComponent implements OnInit, OnDestroy {
  readonly api = inject(SopApiService);
  readonly offlineQueue = inject(OfflineCampoQueueService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private lastSedeId = '';
  private lastSyncedSeen = 0;
  @ViewChild('qrVideo') qrVideo?: ElementRef<HTMLVideoElement>;

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly tab = signal<'movil' | 'mo' | 'mipe'>('movil');
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly scanningQr = signal(false);
  readonly movilData = signal<any>(null);
  readonly moData = signal<any>(null);
  readonly mipeData = signal<any>(null);
  private qrStream: MediaStream | null = null;
  private qrTimer: any = null;
  qrRawInput = '';

  private readonly hoy = new Date().toISOString().slice(0, 10);

  capForm = {
    tipo: 'CORTE_DIARIO' as 'CORTE_DIARIO' | 'PILOTO_CORTE',
    fecha: this.hoy,
    bloque: '01',
    nave: '01',
    lado: 'A',
    cama: '001',
    variedad: '',
    tallos_cosechados: 0,
    tallos_descarte: 0,
    causal_merma: '',
  };

  moForm = {
    semana: '202652',
    labor: 'Cosecha',
    operarios_requeridos: 8,
    operarios_asignados: 8,
    horas_totales: 332,
    costo_hora: 9500,
    observaciones: '',
  };

  mipeForm = {
    fecha_programada: this.hoy,
    bloque: '01',
    objetivo_plaga: '',
    producto_ingrediente: '',
    dosis_ha: '',
    volumen_agua_l: 400,
    responsable: '',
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
        this.movilData.set(null);
        this.moData.set(null);
        this.mipeData.set(null);
        const t = this.tab();
        if (t === 'movil') this.cargarMovil();
        else if (t === 'mo') this.cargarMo();
        else this.cargarMipe();
      }
    });
    effect(() => {
      const ts = this.offlineQueue.lastSyncedAt();
      if (ts > 0 && ts !== this.lastSyncedSeen) {
        this.lastSyncedSeen = ts;
        if (this.tab() === 'movil') {
          this.cargarMovil();
        }
      }
    });
  }

  ngOnInit(): void {
    this.cargarMovil();
  }

  seleccionarTab(t: 'movil' | 'mo' | 'mipe'): void {
    this.tab.set(t);
    if (t === 'movil' && !this.movilData()) this.cargarMovil();
    if (t === 'mo' && !this.moData()) this.cargarMo();
    if (t === 'mipe' && !this.mipeData()) this.cargarMipe();
  }

  cargarMovil(): void {
    this.loading.set(true);
    this.api.getCampoCapturaMovil().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.movilData.set(r);
        if (r?.bloques?.length) this.capForm.bloque = r.bloques[0];
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.toast.error(err?.error?.detail || 'Error cargando capturas móviles');
      },
    });
  }

  cargarMo(): void {
    this.loading.set(true);
    this.api.getCampoManoObra().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => { this.moData.set(r); this.loading.set(false); },
      error: (err) => {
        this.loading.set(false);
        this.toast.error(err?.error?.detail || 'Error cargando mano de obra');
      },
    });
  }

  cargarMipe(): void {
    this.loading.set(true);
    this.api.getCampoMipe().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.mipeData.set(r);
        if (r?.bloques?.length) this.mipeForm.bloque = r.bloques[0];
        this.loading.set(false);
      },
      error: (err) => {
        this.loading.set(false);
        this.toast.error(err?.error?.detail || 'Error cargando órdenes MIPE');
      },
    });
  }

  guardarCaptura(): void {
    if (!this.capForm.bloque || !this.capForm.variedad.trim()) {
      this.toast.error('Bloque y variedad son requeridos');
      return;
    }
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue(this.capForm);
      this.capForm.tallos_cosechados = 0;
      this.capForm.tallos_descarte = 0;
      this.toast.success(`Sin red: captura guardada offline (${this.offlineQueue.pendingCount()} pendiente/s)`);
      return;
    }
    this.saving.set(true);
    this.api.registrarCapturaMovil(this.capForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Captura de campo registrada');
        this.capForm.tallos_cosechados = 0;
        this.capForm.tallos_descarte = 0;
        this.cargarMovil();
      },
      error: (err) => {
        this.saving.set(false);
        if (err?.status === 0 || !navigator.onLine) {
          this.offlineQueue.enqueue(this.capForm);
          this.capForm.tallos_cosechados = 0;
          this.capForm.tallos_descarte = 0;
          this.toast.success(`Conexión perdida: captura encolada offline (${this.offlineQueue.pendingCount()} pendiente/s)`);
          return;
        }
        this.toast.error(err?.error?.detail || 'Error registrando captura');
      },
    });
  }

  async sincronizarPendientes(): Promise<void> {
    const res = await this.offlineQueue.syncAll();
    if (res.synced > 0) {
      this.toast.success(`${res.synced} captura(s) sincronizada(s)`);
      this.cargarMovil();
    }
    if (res.failed > 0) {
      this.toast.error(`${res.failed} captura(s) no pudieron sincronizarse`);
    }
  }

  aplicarQr(rawOverride?: string): void {
    const parsed = this.offlineQueue.parseQrCama(rawOverride ?? this.qrRawInput);
    if (!parsed) {
      this.toast.error('QR inválido. Formato esperado: terraplan://cama?b=..&n=..&l=..&c=..&v=..');
      return;
    }
    this.capForm.tipo = 'PILOTO_CORTE';
    if (parsed.bloque) this.capForm.bloque = parsed.bloque;
    if (parsed.nave) this.capForm.nave = parsed.nave;
    if (parsed.lado) this.capForm.lado = parsed.lado;
    if (parsed.cama) this.capForm.cama = parsed.cama;
    if (parsed.variedad) this.capForm.variedad = parsed.variedad;
    this.qrRawInput = '';
    this.toast.success(`Cama Piloto cargada: B${this.capForm.bloque}·N${this.capForm.nave}·${this.capForm.lado}${this.capForm.cama}`);
  }

  async toggleCamaraQr(): Promise<void> {
    if (this.scanningQr()) {
      this.stopQrCamera();
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      this.toast.error('Cámara no disponible en este navegador; pega el código QR manualmente.');
      return;
    }
    try {
      this.qrStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      this.scanningQr.set(true);
      setTimeout(() => {
        const videoEl = this.qrVideo?.nativeElement;
        if (videoEl && this.qrStream) {
          videoEl.srcObject = this.qrStream;
          this.iniciarDeteccionQr(videoEl);
        }
      }, 50);
    } catch {
      this.toast.error('No se pudo acceder a la cámara del dispositivo.');
    }
  }

  private iniciarDeteccionQr(videoEl: HTMLVideoElement): void {
    const Detector = (window as any).BarcodeDetector;
    if (!Detector) {
      this.toast.error('BarcodeDetector nativo no soportado; usa el campo de entrada QR.');
      return;
    }
    const detector = new Detector({ formats: ['qr_code'] });
    this.qrTimer = setInterval(async () => {
      if (!this.scanningQr() || videoEl.readyState < 2) return;
      try {
        const codes = await detector.detect(videoEl);
        if (codes?.length && codes[0]?.rawValue) {
          this.stopQrCamera();
          this.aplicarQr(codes[0].rawValue);
        }
      } catch { /* ignore frame errors */ }
    }, 350);
  }

  private stopQrCamera(): void {
    clearInterval(this.qrTimer);
    this.qrTimer = null;
    if (this.qrStream) {
      this.qrStream.getTracks().forEach(t => t.stop());
      this.qrStream = null;
    }
    this.scanningQr.set(false);
  }

  ngOnDestroy(): void {
    this.stopQrCamera();
  }

  guardarMo(): void {
    if (!this.moForm.semana.trim()) {
      this.toast.error('La semana es requerida');
      return;
    }
    this.saving.set(true);
    this.api.guardarCampoManoObra(this.moForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Programación de mano de obra guardada');
        this.cargarMo();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error guardando MO');
      },
    });
  }

  eliminarMo(id: number): void {
    this.api.eliminarCampoManoObra(id).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => { this.toast.success('Registro eliminado'); this.cargarMo(); },
      error: () => this.toast.error('No se pudo eliminar el registro'),
    });
  }

  crearMipe(): void {
    if (!this.mipeForm.objetivo_plaga.trim() || !this.mipeForm.producto_ingrediente.trim()) {
      this.toast.error('Objetivo/plaga y producto son requeridos');
      return;
    }
    this.saving.set(true);
    this.api.crearOrdenMipe(this.mipeForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Orden MIPE programada');
        this.mipeForm.objetivo_plaga = '';
        this.mipeForm.producto_ingrediente = '';
        this.cargarMipe();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error programando MIPE');
      },
    });
  }

  cambiarEstadoMipe(id: number, estado: 'APLICADA' | 'CANCELADA'): void {
    this.api.actualizarEstadoMipe(id, estado).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => { this.toast.success(`Orden marcada como ${estado}`); this.cargarMipe(); },
      error: () => this.toast.error('Error actualizando orden MIPE'),
    });
  }

  exportarExcel(): void {
    const mod = this.tab();
    this.api.exportCampoSuiteExcel(mod).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, `Suite_Campo_${mod}_${this.api.sedeId()}.xlsx`),
      error: () => this.toast.error('No se pudo exportar Excel de Campo'),
    });
  }
}

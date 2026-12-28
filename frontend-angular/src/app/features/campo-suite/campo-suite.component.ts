import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { SopApiService } from '../../core/services/sop-api.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ToastService } from '../../shared/toast/toast.service';
import { MipeProPanelComponent } from './mipe-pro-panel.component';

@Component({
  selector: 'app-campo-suite',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent, MipeProPanelComponent],
  template: `
    <div class="cs-page">
      <div class="subtabs-wrap">
        <nav class="subtabs-bar" aria-label="Vistas de Aspersión, MIPE y Mano de Obra">
          <button type="button" [class.active]="tab() === 'mipe' && mipeSub() === 'tanques'" (click)="seleccionarMipe('tanques')">
            Programación &amp; Tanques
          </button>
          <button type="button" [class.active]="tab() === 'mipe' && mipeSub() === 'almacen'" (click)="seleccionarMipe('almacen')">
            Orden de Almacén
          </button>
          <button type="button" [class.active]="tab() === 'mipe' && mipeSub() === 'monitoreo'" (click)="seleccionarMipe('monitoreo')">
            Monitoreo Semanal
          </button>
          <button type="button" [class.active]="tab() === 'mipe' && mipeSub() === 'catalogo'" (click)="seleccionarMipe('catalogo')">
            Catálogo ICA &amp; Rotación
          </button>
          <button type="button" [class.active]="tab() === 'mo'" (click)="seleccionarTab('mo')">
            Mano de Obra (MO)
          </button>
        </nav>
        <div class="act-btns">
          <button type="button" class="apex-btn" (click)="exportarExcel()">Exportar .xlsx</button>
        </div>
      </div>

      @if (loading()) {
        <div class="apex-card cs-loader"><app-sprout-loader size="md" label="Cargando Oficina Campo (MIPE & MO)..." /></div>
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
        <app-mipe-pro-panel [subTab]="mipeSub()" />
      }
    </div>
  `,
  styles: [`
    .cs-page { display: flex; flex-direction: column; gap: 12px; }
    .cs-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
    .cs-tabs, .mode-row, .act-btns { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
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
export class CampoSuiteComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private lastSedeId = '';

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly tab = signal<'mo' | 'mipe'>('mipe');
  readonly mipeSub = signal<'tanques' | 'almacen' | 'monitoreo' | 'catalogo'>('tanques');
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly moData = signal<any>(null);
  readonly mipeData = signal<any>(null);

  private readonly hoy = new Date().toISOString().slice(0, 10);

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
        this.moData.set(null);
        this.mipeData.set(null);
        if (this.tab() === 'mo') this.cargarMo();
        else this.cargarMipe();
      }
    });
  }

  ngOnInit(): void {
    this.cargarMipe();
  }

  seleccionarMipe(s: 'tanques' | 'almacen' | 'monitoreo' | 'catalogo'): void {
    this.tab.set('mipe');
    this.mipeSub.set(s);
  }

  seleccionarTab(t: 'mo' | 'mipe'): void {
    this.tab.set(t);
    if (t === 'mo' && !this.moData()) this.cargarMo();
    if (t === 'mipe' && !this.mipeData()) this.cargarMipe();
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

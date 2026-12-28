import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { SopApiService } from '../../core/services/sop-api.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ToastService } from '../../shared/toast/toast.service';
import { MoreMenuComponent } from '../../shared/more-menu/more-menu.component';

@Component({
  selector: 'app-mano-obra',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, SproutLoaderComponent, MoreMenuComponent],
  template: `
    <div class="mo-page">
      <div class="subtabs-wrap">
        <nav class="subtabs-bar" aria-label="Mano de Obra">
          <button type="button" class="active">Programación Semanal MO</button>
        </nav>
        <div class="act-btns">
          <app-more-menu (exported)="exportarExcel()" />
        </div>
      </div>

      @if (loading()) {
        <div class="apex-card mo-loader"><app-sprout-loader size="md" label="Cargando Mano de Obra..." /></div>
      } @else {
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

        <div class="mo-split">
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
            <div class="apex-table-wrap mo-tbl-wrap">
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
      }
    </div>
  `,
  styles: [`
    :host, .mo-page { display: flex; flex-direction: column; gap: 10px; flex: 1 1 0%; min-height: 0; }
    .mo-loader { display: flex; justify-content: center; padding: 36px; }
    .mo-split { display: grid; grid-template-columns: minmax(320px, 0.92fr) minmax(0, 1.28fr); gap: 12px; align-items: stretch; flex: 1 1 0%; min-height: 0; > .apex-card { display: flex; flex-direction: column; min-height: 0; } }
    .sec-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; flex-shrink: 0; h3 { margin: 0; font-size: 14px; font-weight: 700; } }
    .touch-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
    .span-2 { grid-column: span 2; }
    .fld {
      display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; font-weight: 600; color: var(--text-secondary);
      input, select { height: 34px; padding: 0 9px; border-radius: 7px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12.5px; width: 100%; min-width: 0; box-sizing: border-box; }
    }
    .act-end { display: flex; justify-content: flex-end; margin-top: 12px; flex-shrink: 0; }
    .mo-tbl-wrap { flex: 1 1 0%; min-height: 0; overflow: auto; }
    @media (max-width: 1120px) { .mo-split, .touch-grid { grid-template-columns: 1fr; } .span-2 { grid-column: span 1; } .mo-tbl-wrap { max-height: 460px; } }
  `],
})
export class ManoObraComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private lastSedeId = '';

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;
  readonly loading = signal(false);
  readonly saving = signal(false);
  readonly moData = signal<any>(null);

  moForm = {
    semana: '202652',
    labor: 'Cosecha',
    operarios_requeridos: 8,
    operarios_asignados: 8,
    horas_totales: 332,
    costo_hora: 9500,
    observaciones: '',
  };

  constructor() {
    effect(() => {
      const sede = this.api.sedeId();
      if (!this.lastSedeId) { this.lastSedeId = sede; return; }
      if (sede !== this.lastSedeId) {
        this.lastSedeId = sede;
        this.moData.set(null);
        this.cargarMo();
      }
    });
  }

  ngOnInit(): void {
    this.cargarMo();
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

  exportarExcel(): void {
    this.api.exportCampoSuiteExcel('mo').pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, `Mano_de_Obra_${this.api.sedeId()}.xlsx`),
      error: () => this.toast.error('No se pudo exportar Mano de Obra'),
    });
  }
}

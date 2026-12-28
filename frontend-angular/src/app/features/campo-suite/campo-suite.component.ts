import { ChangeDetectionStrategy, Component, DestroyRef, ViewChild, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { SopApiService } from '../../core/services/sop-api.service';
import { downloadBlob } from '../../core/utils/formatters';
import { ToastService } from '../../shared/toast/toast.service';
import { MipeProPanelComponent } from './mipe-pro-panel.component';

@Component({
  selector: 'app-campo-suite',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [MipeProPanelComponent],
  template: `
    <div class="cs-page">
      <div class="subtabs-wrap">
        <nav class="subtabs-bar" aria-label="Vistas de Aspersión y MIPE">
          <button type="button" [class.active]="mipeSub() === 'tanques'" (click)="mipeSub.set('tanques')">
            Programación &amp; Tanques
          </button>
          <button type="button" [class.active]="mipeSub() === 'almacen'" (click)="mipeSub.set('almacen')">
            Orden de Almacén
          </button>
          <button type="button" [class.active]="mipeSub() === 'calendario'" (click)="mipeSub.set('calendario')">
            Calendario
          </button>
          <button type="button" [class.active]="mipeSub() === 'monitoreo'" (click)="mipeSub.set('monitoreo')">
            Monitoreo Semanal
          </button>
          <button type="button" [class.active]="mipeSub() === 'catalogo'" (click)="mipeSub.set('catalogo')">
            Catálogo ICA &amp; Rotación
          </button>
        </nav>
        <div class="act-btns">
          @if (mipeSub() === 'almacen') {
            <button type="button" class="apex-btn" (click)="exportarExcel()">Exportar .xlsx</button>
          }
        </div>
      </div>

      <app-mipe-pro-panel [subTab]="mipeSub()" />
    </div>
  `,
  styles: [`
    :host, .cs-page { display: flex; flex-direction: column; gap: 10px; flex: 1 1 0%; min-height: 0; }
  `],
})
export class CampoSuiteComponent {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);

  readonly mipeSub = signal<'tanques' | 'almacen' | 'calendario' | 'monitoreo' | 'catalogo'>('tanques');
  @ViewChild(MipeProPanelComponent) mipePanel?: MipeProPanelComponent;

  exportarExcel(): void {
    if (this.mipeSub() === 'almacen' && this.mipePanel) {
      this.mipePanel.exportarAlmacen();
      return;
    }
    this.api.exportCampoSuiteExcel('mipe').pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, `Aspersion_MIPE_${this.api.sedeId()}.xlsx`),
      error: () => this.toast.error('No se pudo exportar MIPE a Excel'),
    });
  }
}

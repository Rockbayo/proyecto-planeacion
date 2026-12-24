import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output, inject, signal } from '@angular/core';
import { SopApiService } from '../../core/services/sop-api.service';
import { ConfirmModalService } from '../confirm-modal/confirm-modal.service';
import { ToastService } from '../toast/toast.service';

@Component({
  selector: 'app-excel-upload-btn',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <label
      class="apex-btn"
      [class.primary]="primary"
      [style.opacity]="(busy || previewing()) ? 0.6 : 1"
      [style.pointer-events]="(busy || previewing() || disabled) ? 'none' : 'auto'"
      [title]="tooltip">
      {{ previewing() ? 'Previsualizando...' : (busy ? busyLabel : label) }}
      <input type="file" [accept]="accept" (change)="onFileSelected($event)" hidden [disabled]="busy || previewing() || disabled" />
    </label>
  `,
})
export class ExcelUploadBtnComponent {
  private readonly api = inject(SopApiService);
  private readonly modal = inject(ConfirmModalService);
  private readonly toast = inject(ToastService);

  @Input() label = '↑ Cargar Excel';
  @Input() busyLabel = 'Procesando...';
  @Input() tooltip = 'Cargar archivo Excel (.xlsx / .xls)';
  @Input() accept = '.xlsx,.xls';
  @Input() confirmTitle = 'Confirmar carga de archivo';
  @Input() confirmSuffix = '¿Procesar e integrar?';
  @Input() confirmText = 'Cargar e integrar';
  @Input() primary = false;
  @Input() busy = false;
  @Input() disabled = false;

  @Output() fileConfirmed = new EventEmitter<File>();

  readonly previewing = signal(false);

  onFileSelected(ev: Event): void {
    const inp = ev.target as HTMLInputElement;
    const file = inp.files?.[0];
    inp.value = '';
    if (!file || this.busy || this.previewing() || this.disabled) return;

    this.previewing.set(true);
    this.api.previewExcelUpload(file).subscribe({
      next: async (prev) => {
        this.previewing.set(false);
        const hojas = (prev?.hojas || []).join(', ') || '1';
        const ok = await this.modal.confirm({
          title: this.confirmTitle,
          message: `Archivo: ${prev?.archivo || file.name} (${prev?.tamano_kb ?? 0} KB · ${prev?.filas ?? 0} filas · Hojas: ${hojas}). ${this.confirmSuffix}`,
          confirmText: this.confirmText,
        });
        if (ok) {
          this.fileConfirmed.emit(file);
        }
      },
      error: (err) => {
        this.previewing.set(false);
        this.toast.error(err?.error?.detail || 'Archivo Excel inválido');
      },
    });
  }
}

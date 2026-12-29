import { ChangeDetectionStrategy, Component, EventEmitter, HostListener, Input, Output } from '@angular/core';

@Component({
  selector: 'app-pdf-preview-modal',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (open) {
      <div class="pdf-modal-backdrop" (click)="closed.emit()">
        <div class="pdf-modal" [style.max-width]="maxWidth" (click)="$event.stopPropagation()">
          <div class="pdf-modal-head">
            <div>
              <h3 class="card-title">{{ title }}</h3>
              @if (subtitle) {
                <p class="card-sub u-m-0">{{ subtitle }}</p>
              }
            </div>
            <div class="head-tools">
              @if (showPrint) {
                <button type="button" class="apex-btn" [class.primary]="printPrimary" (click)="printed.emit(); closed.emit()">Imprimir</button>
              }
              @if (showDownload) {
                <button type="button" class="apex-btn" [class.primary]="!printPrimary" [disabled]="loading" (click)="downloaded.emit(); closed.emit()">
                  {{ loading ? 'Generando PDF...' : downloadLabel }}
                </button>
              }
              @if (showCsv) {
                <button type="button" class="apex-btn" (click)="csvExported.emit(); closed.emit()">Exportar .xlsx</button>
              }
              <button type="button" class="apex-btn" (click)="closed.emit()">Cerrar</button>
            </div>
          </div>
          <ng-content></ng-content>
        </div>
      </div>
    }
  `,
  styles: [`
    .pdf-modal-backdrop {
      position: fixed;
      inset: 0;
      z-index: 1250;
      background: rgba(15, 23, 42, 0.72);
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 20px;
    }
    .pdf-modal {
      width: 100%;
      max-width: 1020px;
      height: 88vh;
      background: var(--apex-card);
      border: 1px solid var(--apex-border);
      border-radius: 12px;
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 10px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
    }
    .pdf-modal-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }
  `],
})
export class PdfPreviewModalComponent {
  @Input() open = false;
  @Input() title = 'Vista Previa del Documento PDF';
  @Input() subtitle = '';
  @Input() maxWidth = '1020px';
  @Input() showPrint = true;
  @Input() showDownload = true;
  @Input() showCsv = false;
  @Input() printPrimary = false;
  @Input() loading = false;
  @Input() downloadLabel = 'Descargar PDF';

  @Output() printed = new EventEmitter<void>();
  @Output() downloaded = new EventEmitter<void>();
  @Output() csvExported = new EventEmitter<void>();
  @Output() closed = new EventEmitter<void>();

  @HostListener('document:keydown.escape')
  onEscape(): void {
    if (this.open) this.closed.emit();
  }
}

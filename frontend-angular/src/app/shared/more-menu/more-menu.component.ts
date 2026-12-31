import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output } from '@angular/core';

/**
 * UX-AUDIT-01: antes era un menú "⋮" de un solo ítem (Exportar). Ahora es un botón DIRECTO
 * de exportación (1 clic), conservando selector, inputs (label/disabled) y el output (exported)
 * para no tocar los sitios que lo usan.
 */
@Component({
  selector: 'app-more-menu',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <button
      type="button"
      class="apex-btn mm-export"
      [disabled]="disabled"
      [attr.aria-label]="label"
      [title]="label"
      (click)="onExport()">
      <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M8 1.8v8.4" />
        <path d="M4.6 6.8 8 10.2l3.4-3.4" />
        <path d="M2.5 11.5v1.4a1.2 1.2 0 0 0 1.2 1.2h8.6a1.2 1.2 0 0 0 1.2-1.2v-1.4" />
      </svg>
      <span>{{ label }}</span>
    </button>
  `,
  styles: [`
    .mm-export { display: inline-flex; align-items: center; gap: 6px; }
    .mm-export:disabled { opacity: 0.45; cursor: not-allowed; }
  `],
})
export class MoreMenuComponent {
  @Input() label = 'Exportar .xlsx';
  @Input() disabled = false;
  @Output() exported = new EventEmitter<void>();

  onExport(): void {
    if (this.disabled) return;
    this.exported.emit();
  }
}

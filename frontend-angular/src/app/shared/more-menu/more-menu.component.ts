import { ChangeDetectionStrategy, Component, EventEmitter, Input, Output, signal } from '@angular/core';
import { ClickOutsideDirective } from '../directives/click-outside.directive';

@Component({
  selector: 'app-more-menu',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [ClickOutsideDirective],
  template: `
    <div class="mm-wrap" (appClickOutside)="open.set(false)">
      <button
        type="button"
        class="apex-btn mm-trigger"
        [attr.aria-expanded]="open()"
        aria-label="Más acciones"
        title="Más acciones"
        (click)="open.set(!open())">
        <svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true">
          <circle cx="8" cy="3" r="1.4" />
          <circle cx="8" cy="8" r="1.4" />
          <circle cx="8" cy="13" r="1.4" />
        </svg>
      </button>
      @if (open()) {
        <div class="mm-pop" role="menu">
          <button
            type="button"
            class="mm-item"
            role="menuitem"
            [disabled]="disabled"
            (click)="onExport()">
            {{ label }}
          </button>
        </div>
      }
    </div>
  `,
  styles: [`
    .mm-wrap { position: relative; display: inline-flex; align-items: center; }
    .mm-trigger { width: var(--apex-ctrl-h); padding: 0 !important; justify-content: center; }
    .mm-pop {
      position: absolute; right: 0; top: calc(100% + 4px); min-width: 150px; z-index: 40;
      background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 9px;
      box-shadow: var(--shadow-popover); padding: 4px; display: flex; flex-direction: column;
    }
    .mm-item {
      border: 0; background: transparent; color: var(--text-primary); text-align: left;
      padding: 7px 10px; border-radius: 6px; font-size: 12px; font-weight: 600; cursor: pointer;
      &:hover:not(:disabled) { background: var(--bg-subtle); }
      &:disabled { opacity: 0.45; cursor: not-allowed; }
    }
  `],
})
export class MoreMenuComponent {
  @Input() label = 'Exportar .xlsx';
  @Input() disabled = false;
  @Output() exported = new EventEmitter<void>();

  readonly open = signal(false);

  onExport(): void {
    if (this.disabled) return;
    this.open.set(false);
    this.exported.emit();
  }
}

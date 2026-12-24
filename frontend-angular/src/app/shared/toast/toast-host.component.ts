import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { ToastService } from './toast.service';

@Component({
  selector: 'app-toast-host',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (toast.items().length) {
      <div class="toast-stack" role="status" aria-live="polite">
        @for (t of toast.items(); track t.id) {
          <div class="toast-item" [class]="'toast-item toast-' + t.kind">
            <span class="toast-dot"></span>
            <span class="toast-msg">{{ t.message }}</span>
            <button type="button" class="toast-close" (click)="toast.dismiss(t.id)" aria-label="Cerrar notificación">×</button>
          </div>
        }
      </div>
    }
  `,
  styles: [`
    .toast-stack {
      position: fixed;
      right: 18px;
      bottom: 18px;
      z-index: 1400;
      display: flex;
      flex-direction: column;
      gap: 8px;
      max-width: min(400px, calc(100vw - 32px));
      pointer-events: none;
    }
    .toast-item {
      pointer-events: auto;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 10px 14px;
      border-radius: 10px;
      background: var(--apex-card);
      color: var(--apex-fg);
      border: 1px solid var(--apex-border);
      box-shadow: 0 10px 28px rgba(15, 23, 42, 0.18);
      font-size: 12.5px;
      font-weight: 500;
    }
    .toast-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      flex-shrink: 0;
      background: var(--tp-brand-primary);
    }
    .toast-success { border-color: var(--state-ok-border); }
    .toast-success .toast-dot { background: var(--tp-brand-primary); }
    .toast-warning { border-color: color-mix(in srgb, var(--tp-state-warn) 55%, transparent); }
    .toast-warning .toast-dot { background: var(--tp-state-warn); }
    .toast-error { border-color: var(--danger-border); background: var(--danger-bg); color: var(--danger-text); }
    .toast-error .toast-dot { background: var(--tp-state-danger); }
    .toast-msg { flex: 1; line-height: 1.35; }
    .toast-close {
      background: transparent;
      border: 0;
      color: inherit;
      opacity: 0.7;
      font-size: 16px;
      line-height: 1;
      cursor: pointer;
      padding: 0 2px;
      &:hover { opacity: 1; }
    }
  `],
})
export class ToastHostComponent {
  readonly toast = inject(ToastService);
}

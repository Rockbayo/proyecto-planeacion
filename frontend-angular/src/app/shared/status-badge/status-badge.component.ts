import { Component, Input } from '@angular/core';
import { IbcsStatus } from '../../core/models/sop.model';

@Component({
  selector: 'app-status-badge',
  standalone: true,
  template: `
    <span class="ibcs-badge" [class]="'ibcs-' + status">
      @if (dot) { <span class="dot"></span> }
      {{ label }}
    </span>
  `,
  styles: [`
    .ibcs-badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 2px 9px;
      border-radius: var(--apex-radius-pill);
      font-size: 11px;
      font-weight: 600;
      border: 1px solid transparent;
      white-space: nowrap;
    }
    .dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: currentColor;
    }
    .ibcs-optimal {
      color: #065f46;
      background: var(--ibcs-optimal-bg);
      border-color: var(--ibcs-optimal-border);
    }
    .ibcs-warning {
      color: #78350f;
      background: var(--ibcs-warning-bg);
      border-color: #f59e0b;
    }
    .ibcs-critical {
      color: #991b1b;
      background: var(--ibcs-critical-bg);
      border-color: var(--ibcs-critical-border);
    }
    .ibcs-sealed {
      color: var(--ibcs-sealed);
      background: var(--ibcs-sealed-bg);
      border-color: var(--ibcs-sealed-border);
    }
    .ibcs-neutral {
      color: #334155;
      background: #f1f5f9;
      border-color: #94a3b8;
    }
    :host-context([data-theme='dark']) {
      .ibcs-optimal { color: var(--ibcs-optimal); }
      .ibcs-warning { color: var(--ibcs-warning); border-color: var(--ibcs-warning-border); }
      .ibcs-critical { color: var(--ibcs-critical); }
      .ibcs-neutral { color: var(--apex-muted-fg); background: var(--apex-muted); border-color: var(--apex-border); }
    }
  `]
})
export class StatusBadgeComponent {
  @Input({ required: true }) label!: string;
  @Input() status: IbcsStatus = 'neutral';
  @Input() dot = false;
}

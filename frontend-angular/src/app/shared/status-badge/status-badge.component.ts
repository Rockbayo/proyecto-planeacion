import { ChangeDetectionStrategy, Component, Input } from '@angular/core';
import { IbcsStatus } from '../../core/models/sop.model';

@Component({
  selector: 'app-status-badge',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span class="ibcs-badge" [class]="'ibcs-' + status" [attr.title]="tooltip || null">
      @if (dot) { <span class="dot"></span> }
      <span class="ibcs-label">{{ label }}</span>
    </span>
  `,
  styles: [`
    .ibcs-badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      max-width: 100%;
      padding: 2px 9px;
      border-radius: var(--apex-radius-pill);
      font-size: 11px;
      font-weight: 600;
      border: 1px solid transparent;
      white-space: nowrap;
      overflow: hidden;
    }
    .ibcs-label {
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
      background: currentColor;
    }
    .ibcs-optimal {
      color: var(--state-ok-fg);
      background: var(--state-ok-bg);
      border-color: var(--state-ok-border);
    }
    .ibcs-warning {
      color: var(--state-warn-fg);
      background: var(--state-warn-bg);
      border-color: var(--state-warn-border);
    }
    .ibcs-critical {
      color: var(--state-danger-fg);
      background: var(--state-danger-bg);
      border-color: var(--state-danger-border);
    }
    .ibcs-sealed {
      color: var(--ibcs-sealed);
      background: var(--ibcs-sealed-bg);
      border-color: var(--ibcs-sealed-border);
    }
    .ibcs-neutral {
      color: var(--text-secondary);
      background: var(--bg-subtle);
      border-color: var(--border-strong);
    }
  `]
})
export class StatusBadgeComponent {
  @Input({ required: true }) label!: string;
  @Input() status: IbcsStatus = 'neutral';
  @Input() dot = false;
  @Input() tooltip?: string;
}

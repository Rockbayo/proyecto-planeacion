import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-rp-logo',
  standalone: true,
  template: `
    <div class="rp-logo" [class.rp-stacked]="variant === 'stacked'" [class.rp-compact]="variant === 'compact'">
      <svg viewBox="0 0 64 64" [attr.width]="size" [attr.height]="size" aria-hidden="true" class="rp-svg">
        <defs>
          <linearGradient id="rpBgGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#0F172A" />
            <stop offset="100%" stop-color="#1D4ED8" />
          </linearGradient>
        </defs>
        <!-- Escudo circular/octagonal de coordinación regional -->
        <rect x="4" y="4" width="56" height="56" rx="16" fill="url(#rpBgGrad)" class="rp-badge-bg" />
        <!-- Anillo orbital de clúster regional -->
        <circle cx="32" cy="32" r="19" fill="none" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="2" stroke-dasharray="18 7" />
        <!-- Barras de proyección S&OP ascendentes (sin tallo ni hoja) -->
        <rect x="19" y="34" width="6" height="12" rx="2" fill="#93C5FD" />
        <rect x="29" y="25" width="6" height="21" rx="2" fill="#F8FAFC" />
        <rect x="39" y="18" width="6" height="28" rx="2" fill="#38BDF8" />
        <!-- Vector de trayectoria / balance -->
        <path d="M 18 28 L 32 20 L 45 15" fill="none" stroke="#F8FAFC" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
        <circle cx="45" cy="15" r="2.6" fill="#F8FAFC" />
      </svg>
      @if (variant === 'stacked') {
        <div class="rp-stacked-txt">
          <span class="rp-wordmark">Regional Planning</span>
          <span class="rp-tagline">{{ subtitle }}</span>
        </div>
      } @else if (variant === 'compact') {
        <span class="rp-compact-txt">Regional Planning <span class="rp-sop">S&amp;OP</span></span>
      }
    </div>
  `,
  styles: [`
    .rp-logo { display: inline-flex; align-items: center; }
    .rp-svg { display: block; flex-shrink: 0; }
    .rp-badge-bg { stroke: rgba(56, 189, 248, 0.4); stroke-width: 1.5; }
    .rp-stacked { flex-direction: column; text-align: center; gap: 8px; padding: 4px 0; }
    .rp-stacked-txt { display: flex; flex-direction: column; align-items: center; gap: 4px; line-height: 1.2; }
    .rp-wordmark { font-size: 17px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-primary); }
    .rp-tagline { font-size: 11px; font-weight: 700; letter-spacing: 0.08em; color: var(--tp-brand-primary, #1D4ED8); text-transform: uppercase; }
    .rp-compact { gap: 8px; white-space: nowrap; }
    .rp-compact-txt { font-size: 13px; font-weight: 700; letter-spacing: -0.01em; color: inherit; }
    .rp-sop { font-weight: 600; color: #38BDF8; }
  `],
})
export class RpLogoComponent {
  @Input() size = 28;
  @Input() variant: 'icon' | 'stacked' | 'compact' = 'icon';
  @Input() subtitle = 'S&OP · CLÚSTER MULTI-CULTIVO';
}

import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-rp-logo',
  standalone: true,
  template: `
    <div class="rp-logo" [class.rp-stacked]="variant === 'stacked'" [class.rp-compact]="variant === 'compact'">
      <svg viewBox="0 0 64 64" [attr.width]="size" [attr.height]="size" aria-hidden="true" class="rp-svg">
        <defs>
          <linearGradient id="rpBgGrad" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#0F2E3D" />
            <stop offset="100%" stop-color="#1F6F8B" />
          </linearGradient>
        </defs>
        <rect x="4" y="4" width="56" height="56" rx="14" fill="url(#rpBgGrad)" class="rp-badge-bg" />
        <!-- Red de clúster multi-finca (3 nodos conectados) -->
        <path d="M 19 42 L 32 22 L 45 42" fill="none" stroke="#38BDF8" stroke-opacity="0.45" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" />
        <path d="M 19 42 H 45" fill="none" stroke="#38BDF8" stroke-opacity="0.35" stroke-width="2.2" stroke-linecap="round" />
        <!-- Tallo y hoja estilizada de cultivo -->
        <path d="M 32 48 V 25" fill="none" stroke="#F8FAFC" stroke-width="3.6" stroke-linecap="round" />
        <path d="M 32 37 C 23 37 19 31 19 25 C 26 25 32 29 32 37 Z" fill="#F8FAFC" />
        <path d="M 32 33 C 32 22 39 18 46 18 C 46 28 40 33 32 33 Z" fill="#2A9D8F" />
        <!-- Nodos del clúster -->
        <circle cx="32" cy="20" r="3.4" fill="#F8FAFC" />
        <circle cx="19" cy="43" r="3.2" fill="#38BDF8" />
        <circle cx="45" cy="43" r="3.2" fill="#2A9D8F" />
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
    .rp-badge-bg { stroke: rgba(56, 189, 248, 0.35); stroke-width: 1.5; }
    .rp-stacked { flex-direction: column; text-align: center; gap: 8px; padding: 4px 0; }
    .rp-stacked-txt { display: flex; flex-direction: column; align-items: center; gap: 4px; line-height: 1.2; }
    .rp-wordmark { font-size: 17px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-primary); }
    .rp-tagline { font-size: 11px; font-weight: 700; letter-spacing: 0.08em; color: var(--tp-brand-primary, #1F6F8B); text-transform: uppercase; }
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

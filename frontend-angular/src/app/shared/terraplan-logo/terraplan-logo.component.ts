import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-terraplan-logo',
  standalone: true,
  template: `
    <div class="tp-logo" [class.tp-stacked]="variant === 'stacked'" [class.tp-compact]="variant === 'compact'">
      <svg viewBox="0 0 64 64" [attr.width]="size" [attr.height]="size" aria-hidden="true" class="tp-svg">
        <rect x="2" y="2" width="60" height="60" rx="14" class="tp-badge-bg" />
        <!-- Monograma geométrico TP de trazo limpio y uniforme -->
        <path d="M14 20 H34 M24 20 V46" fill="none" class="tp-stroke" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round" />
        <path d="M37 46 V20 H44 A8 8 0 0 1 44 36 H37" fill="none" class="tp-stroke" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round" />
        <!-- Único brote terracota -->
        <path d="M40 30 Q40 24 47 24 Q47 30 40 30 Z" class="tp-sprout" />
      </svg>
      @if (variant === 'stacked') {
        <div class="tp-stacked-txt">
          <span class="tp-wordmark">TerraPlan</span>
          <span class="tp-tagline">S&amp;OP · AGRO-ENGINEERING</span>
        </div>
      } @else if (variant === 'compact') {
        <span class="tp-compact-txt">TerraPlan <span class="tp-sop">S&amp;OP</span></span>
      }
    </div>
  `,
  styles: [`
    .tp-logo { display: inline-flex; align-items: center; }
    .tp-svg { display: block; flex-shrink: 0; }
    .tp-badge-bg { fill: var(--tp-editorial-slate, #18202C); stroke: color-mix(in srgb, var(--tp-editorial-primary, #0F766E) 55%, transparent); stroke-width: 1.5; }
    .tp-stroke { stroke: var(--tp-editorial-canvas, #F8FAFC); }
    .tp-sprout { fill: var(--tp-precision-accent, #EA580C); }
    :host-context([data-theme='dark']) .tp-badge-bg { fill: #121316; stroke: color-mix(in srgb, var(--tp-brand-primary) 55%, transparent); }
    :host-context([data-theme='dark']) .tp-stroke { stroke: #f4f4f5; }
    .tp-stacked { flex-direction: column; text-align: center; gap: 8px; padding: 4px 0; }
    .tp-stacked-txt { display: flex; flex-direction: column; align-items: center; gap: 4px; line-height: 1.2; }
    .tp-wordmark { font-size: 17px; font-weight: 700; letter-spacing: -0.02em; color: var(--text-primary); }
    .tp-tagline { font-size: 11px; font-weight: 700; letter-spacing: 0.1em; color: var(--apex-primary); text-transform: uppercase; }
    .tp-compact { gap: 8px; white-space: nowrap; }
    .tp-compact-txt { font-size: 13.5px; font-weight: 700; letter-spacing: -0.01em; color: inherit; }
    .tp-sop { font-weight: 600; color: var(--apex-sidebar-primary, #10b981); }
  `],
})
export class TerraPlanLogoComponent {
  @Input() size = 28;
  @Input() variant: 'icon' | 'stacked' | 'compact' = 'icon';
}

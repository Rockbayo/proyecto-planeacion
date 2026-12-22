import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-terraplan-logo',
  standalone: true,
  template: `
    <div class="tp-logo" [class.tp-stacked]="variant === 'stacked'" [class.tp-compact]="variant === 'compact'">
      <svg viewBox="0 0 64 64" [attr.width]="size" [attr.height]="size" aria-hidden="true" class="tp-svg">
        <path d="M 32 4 L 58 22 V 53 A 6 6 0 0 1 52 59 H 12 A 6 6 0 0 1 6 53 V 22 Z" class="tp-badge-bg" />
        <!-- Tallo limpio desde el borde inferior (sin barra horizontal) -->
        <path d="M 32 59 V 33" fill="none" class="tp-stroke" stroke-width="4.4" stroke-linecap="butt" />
        <!-- Hoja izquierda -->
        <path d="M 30 43 C 20 43 16 35 16 28 C 24 28 30 33 30 43 Z" class="tp-leaf" />
        <!-- Brote terracota -->
        <path d="M 32 39 C 32 25 40 20 49 20 C 49 32 42 39 32 39 Z" class="tp-sprout" />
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
    .tp-badge-bg { fill: #0b2922; stroke: rgba(16, 185, 129, 0.42); stroke-width: 1.6; stroke-linejoin: round; }
    .tp-stroke { stroke: var(--tp-editorial-canvas, #F8FAFC); }
    .tp-leaf { fill: var(--tp-editorial-canvas, #F8FAFC); }
    .tp-sprout { fill: var(--tp-precision-accent, #EA580C); }
    :host-context([data-theme='dark']) .tp-badge-bg { fill: #0b2922; stroke: color-mix(in srgb, var(--tp-brand-primary) 55%, transparent); }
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

import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-sprout-loader',
  standalone: true,
  template: `
    <div class="sprout-loader" [class]="'sprout-' + size" role="status" aria-live="polite">
      <svg [attr.width]="pxSize" [attr.height]="pxSize" viewBox="0 0 64 64" fill="none" aria-hidden="true" class="sprout-svg">
        <path d="M 32 4 L 58 22 V 53 A 6 6 0 0 1 52 59 H 12 A 6 6 0 0 1 6 53 V 22 Z" class="sprout-badge" />
        <!-- Tallo del logo TerraPlan -->
        <path
          d="M 32 59 V 33"
          class="sprout-stem"
          stroke-width="4.4"
          stroke-linecap="butt" />
        <!-- Hoja izquierda del logo TerraPlan -->
        <path
          d="M 30 43 C 20 43 16 35 16 28 C 24 28 30 33 30 43 Z"
          class="sprout-leaf sprout-leaf-l" />
        <!-- Brote terracota del logo TerraPlan -->
        <path
          d="M 32 39 C 32 25 40 20 49 20 C 49 32 42 39 32 39 Z"
          class="sprout-bud" />
      </svg>
      @if (label) {
        <span class="sprout-label tabular-nums">{{ label }}</span>
      }
    </div>
  `,
  styles: [`
    .sprout-loader {
      display: inline-flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 8px;
    }
    .sprout-loader.sprout-sm {
      flex-direction: row;
      gap: 6px;
      .sprout-label { font-size: 12px; }
    }
    .sprout-svg { display: block; overflow: visible; }
    .sprout-badge {
      fill: #0b2922;
      stroke: rgba(16, 185, 129, 0.42);
      stroke-width: 1.6;
      stroke-linejoin: round;
    }
    .sprout-stem {
      stroke: var(--tp-editorial-canvas, #F8FAFC);
      stroke-dasharray: 28;
      stroke-dashoffset: 28;
      animation: sprout-grow 1.6s cubic-bezier(0.22, 1, 0.36, 1) infinite;
    }
    .sprout-leaf {
      fill: var(--tp-editorial-canvas, #F8FAFC);
      transform-box: fill-box;
      opacity: 0.94;
    }
    .sprout-leaf-l {
      transform-origin: right bottom;
      animation: sprout-pop 1.6s cubic-bezier(0.22, 1, 0.36, 1) 0.14s infinite both;
    }
    .sprout-bud {
      fill: var(--tp-precision-accent, #EA580C);
      transform-box: fill-box;
      transform-origin: left bottom;
      animation: sprout-pop 1.6s cubic-bezier(0.22, 1, 0.36, 1) 0.3s infinite both;
    }
    .sprout-label {
      font-size: 12.5px;
      font-weight: 500;
      color: var(--text-secondary, var(--apex-muted-fg));
    }

    @keyframes sprout-grow {
      0% { stroke-dashoffset: 28; opacity: 0.4; }
      40%, 75% { stroke-dashoffset: 0; opacity: 1; }
      100% { stroke-dashoffset: 28; opacity: 0.4; }
    }
    @keyframes sprout-pop {
      0%, 10% { transform: scale(0.45); opacity: 0.25; }
      45%, 75% { transform: scale(1); opacity: 1; }
      100% { transform: scale(0.45); opacity: 0.25; }
    }

    @media (prefers-reduced-motion: reduce) {
      .sprout-stem {
        stroke-dashoffset: 0;
        animation: sprout-pulse 1.8s ease-in-out infinite;
      }
      .sprout-leaf-l,
      .sprout-bud {
        animation: sprout-pulse 1.8s ease-in-out infinite;
      }
      @keyframes sprout-pulse {
        0%, 100% { opacity: 0.45; }
        50% { opacity: 1; }
      }
    }
  `]
})
export class SproutLoaderComponent {
  @Input() size: 'sm' | 'md' | 'lg' = 'md';
  @Input() label?: string;

  get pxSize(): number {
    if (this.size === 'sm') return 22;
    if (this.size === 'lg') return 52;
    return 38;
  }
}

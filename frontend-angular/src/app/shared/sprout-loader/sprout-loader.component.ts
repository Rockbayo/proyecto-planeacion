import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-sprout-loader',
  standalone: true,
  template: `
    <div class="sprout-loader" [class]="'sprout-' + size" role="status" aria-live="polite">
      <svg [attr.width]="pxSize" [attr.height]="pxSize" viewBox="0 0 48 48" fill="none" aria-hidden="true" class="sprout-svg">
        <!-- Tallo -->
        <path
          d="M24 40 V19"
          class="sprout-stem"
          stroke-width="3.2"
          stroke-linecap="round" />
        <!-- Hoja izquierda -->
        <path
          d="M24 30 C16 30 12 24 12 19 C18 19 24 23 24 30 Z"
          class="sprout-leaf sprout-leaf-l" />
        <!-- Hoja derecha -->
        <path
          d="M24 26 C32 26 36 20 36 15 C30 15 24 19 24 26 Z"
          class="sprout-leaf sprout-leaf-r" />
        <!-- Brote terracota -->
        <path
          d="M24 18 C21 13 24 8 24 8 C24 8 27 13 24 18 Z"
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
    .sprout-stem {
      stroke: var(--apex-primary, #10b981);
      stroke-dasharray: 24;
      stroke-dashoffset: 24;
      animation: sprout-grow 1.4s cubic-bezier(0.22, 1, 0.36, 1) infinite;
    }
    .sprout-leaf {
      fill: var(--apex-primary, #10b981);
      transform-box: fill-box;
      opacity: 0.92;
    }
    .sprout-leaf-l {
      transform-origin: right bottom;
      animation: sprout-pop 1.4s cubic-bezier(0.22, 1, 0.36, 1) 0.15s infinite;
    }
    .sprout-leaf-r {
      transform-origin: left bottom;
      animation: sprout-pop 1.4s cubic-bezier(0.22, 1, 0.36, 1) 0.3s infinite;
    }
    .sprout-bud {
      fill: var(--apex-accent-terracota, #ea580c);
      transform-box: fill-box;
      transform-origin: center bottom;
      animation: sprout-pop 1.4s cubic-bezier(0.22, 1, 0.36, 1) 0.45s infinite;
    }
    .sprout-label {
      font-size: 12.5px;
      font-weight: 500;
      color: var(--text-secondary, var(--apex-muted-fg));
    }

    @keyframes sprout-grow {
      0% { stroke-dashoffset: 24; opacity: 0.4; }
      45%, 80% { stroke-dashoffset: 0; opacity: 1; }
      100% { stroke-dashoffset: 0; opacity: 0.35; }
    }
    @keyframes sprout-pop {
      0%, 15% { transform: scale(0.45); opacity: 0.3; }
      50%, 80% { transform: scale(1); opacity: 1; }
      100% { transform: scale(0.85); opacity: 0.35; }
    }

    @media (prefers-reduced-motion: reduce) {
      .sprout-stem {
        stroke-dashoffset: 0;
        animation: sprout-pulse 1.8s ease-in-out infinite;
      }
      .sprout-leaf-l,
      .sprout-leaf-r,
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
    if (this.size === 'sm') return 20;
    if (this.size === 'lg') return 48;
    return 32;
  }
}

import { Component, Input } from '@angular/core';
import { NgxEchartsDirective } from 'ngx-echarts';
import type { EChartsOption } from 'echarts';

@Component({
  selector: 'app-ibcs-chart-wrapper',
  standalone: true,
  imports: [NgxEchartsDirective],
  host: { '[attr.title]': 'null' },
  template: `
    <div class="apex-card chart-card">
      <div class="chart-header">
        <div>
          <h3>{{ title }}</h3>
          @if (subtitle) { <p>{{ subtitle }}</p> }
        </div>
        <ng-content select="[chart-actions]"></ng-content>
      </div>
      <div
        echarts
        [options]="options"
        [initOpts]="{ renderer: 'svg' }"
        [autoResize]="true"
        [style.height]="fluidHeight"
        class="chart-canvas"
      ></div>
    </div>
  `,
  styles: [`
    :host {
      display: block;
      min-width: 0;
    }
    :host(.stretch-card) {
      display: flex;
      flex-direction: column;
      height: 100%;
      .chart-card { flex: 1; }
    }
    :host(.fill-chart) {
      display: flex;
      flex-direction: column;
      .chart-card { flex: 1; }
      .chart-canvas { height: clamp(260px, 38vh, 420px); min-height: 260px; }
    }
    .chart-card {
      padding: 14px 16px;
      display: flex;
      flex-direction: column;
      gap: 8px;
      overflow: hidden;
    }
    .chart-header {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      h3 {
        margin: 0;
        font-size: 15px;
        font-weight: 600;
        color: var(--apex-fg);
      }
      p {
        margin: 2px 0 0;
        font-size: 12.5px;
        color: var(--apex-muted-fg);
      }
    }
    .chart-canvas {
      width: 100%;
    }
  `]
})
export class IbcsChartWrapperComponent {
  @Input({ required: true }) title!: string;
  @Input() subtitle = '';
  @Input() options: EChartsOption = {};
  @Input() height = 320;

  get fluidHeight(): string | null {
    if (this.height <= 0) return null;
    const minPx = Math.max(105, Math.round(this.height * 0.56));
    const dvh = ((this.height / 900) * 100).toFixed(1);
    return `clamp(${minPx}px, ${dvh}dvh, ${this.height}px)`;
  }
}

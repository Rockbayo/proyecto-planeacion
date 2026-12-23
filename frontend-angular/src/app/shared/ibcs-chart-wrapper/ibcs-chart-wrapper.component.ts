import { ChangeDetectionStrategy, Component, Input, computed, inject, signal } from '@angular/core';
import { NgxEchartsDirective } from 'ngx-echarts';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';

@Component({
  selector: 'app-ibcs-chart-wrapper',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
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
        [options]="normalizedOptions()"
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
      .chart-card { flex: 1; min-height: 0; }
      .chart-canvas { flex: 1; min-height: 0; height: auto !important; }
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
  private readonly api = inject(SopApiService);
  @Input({ required: true }) title!: string;
  @Input() subtitle = '';
  private readonly _options = signal<EChartsOption>({});
  @Input() set options(val: EChartsOption) {
    this._options.set(val || {});
  }
  @Input() height = 320;

  readonly normalizedOptions = computed<EChartsOption>(() => {
    this.api.palette();
    this.api.darkMode();
    const opt = this._options();
    if (!opt || Object.keys(opt).length === 0) return opt;

    const patchX = (ax: any) =>
      ax && typeof ax === 'object'
        ? {
            ...ax,
            splitLine: ax.splitLine ?? { show: false },
            axisLine: ax.axisLine ?? { onZero: true, lineStyle: { color: 'rgba(100, 116, 139, 0.42)', width: 1.5 } },
          }
        : ax;

    const patchY = (ax: any) =>
      ax && typeof ax === 'object'
        ? {
            ...ax,
            axisLine: ax.axisLine ?? { show: false },
            splitLine: ax.splitLine ?? { show: true, lineStyle: { color: 'rgba(148, 163, 184, 0.14)', type: 'dashed' } },
          }
        : ax;

    const patchSeries = (s: any) => {
      if (!s || typeof s !== 'object') return s;
      const base: any = {
        ...s,
        labelLayout: s.labelLayout ?? { hideOverlap: true },
      };
      if (s.type === 'bar') {
        base.itemStyle = { borderRadius: 4, ...(s.itemStyle || {}) };
      } else if (s.type === 'line') {
        base.lineStyle = { cap: 'round', join: 'round', ...(s.lineStyle || {}) };
        base.symbolSize = s.symbolSize ?? 5;
        base.emphasis = { scale: 1.35, ...(s.emphasis || {}) };
        if (s.areaStyle && typeof s.areaStyle === 'object') {
          base.areaStyle = { opacity: 0.10, ...s.areaStyle };
        }
      }
      if (s.markLine && typeof s.markLine === 'object') {
        base.markLine = { animation: false, silent: true, ...s.markLine };
      }
      return base;
    };

    const xAxis = Array.isArray(opt.xAxis) ? opt.xAxis.map(patchX) : patchX(opt.xAxis);
    const yAxis = Array.isArray(opt.yAxis) ? opt.yAxis.map(patchY) : patchY(opt.yAxis);
    const series = Array.isArray(opt.series) ? opt.series.map(patchSeries) : opt.series;

    return {
      animationDuration: 260,
      animationDurationUpdate: 160,
      animationEasing: 'cubicOut',
      ...opt,
      xAxis,
      yAxis,
      series,
    };
  });

  get fluidHeight(): string | null {
    if (this.height <= 0) return null;
    const minPx = Math.max(105, Math.round(this.height * 0.56));
    const dvh = ((this.height / 900) * 100).toFixed(1);
    return `clamp(${minPx}px, ${dvh}dvh, ${this.height}px)`;
  }
}

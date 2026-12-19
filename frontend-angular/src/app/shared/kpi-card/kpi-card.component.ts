import { Component, Input, OnChanges } from '@angular/core';
import { IbcsStatus } from '../../core/models/sop.model';

@Component({
  selector: 'app-kpi-card',
  standalone: true,
  template: `
    <div class="apex-card kpi-card">
      <div class="kpi-body">
        <div class="kpi-left">
          <span class="kpi-label">{{ label }}</span>
          <div class="kpi-value tabular-nums">
            {{ value }}@if (valueMeta) {<span class="kpi-value-meta"> {{ valueMeta }}</span>}
          </div>
          <div class="kpi-sub">
            @if (delta) {
              <span class="kpi-delta tabular-nums" [class]="'delta-' + status">
                {{ (status === 'critical' || delta.trim().startsWith('-')) ? '↘' : '↗' }} {{ delta }}
              </span>
            }
            <span>{{ subtitle }}</span>
          </div>
        </div>

        <div class="kpi-icon-box" [style.color]="accent" [style.borderColor]="accent + '33'" [style.backgroundColor]="accent + '18'">
          {{ icon }}
        </div>
      </div>

      @if (sparkData.length >= 2) {
        <svg class="kpi-spark" viewBox="0 0 240 42" preserveAspectRatio="none" aria-hidden="true">
          <defs>
            <linearGradient [attr.id]="'grad-' + gradId" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" [attr.stop-color]="accent" stop-opacity="0.32" />
              <stop offset="100%" [attr.stop-color]="accent" stop-opacity="0.0" />
            </linearGradient>
          </defs>
          <path [attr.d]="areaPath" [attr.fill]="'url(#grad-' + gradId + ')'" />
          <path [attr.d]="linePath" fill="none" [attr.stroke]="accent" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      }
    </div>
  `,
  styles: [`
    :host { display: flex; height: 100%; }
    .kpi-card {
      position: relative;
      overflow: hidden;
      width: 100%;
      height: 100%;
      padding: clamp(7px, 0.9dvh, 11px) clamp(10px, 1vw, 14px);
      display: flex;
      flex-direction: column;
      justify-content: center;
      min-height: clamp(54px, 7.8dvh, 84px);
      transition: border-color 0.15s ease;
      &:hover { border-color: var(--apex-input); }
    }
    .kpi-body {
      position: relative;
      z-index: 1;
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 8px;
    }
    .kpi-left { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
    .kpi-label { font-size: clamp(10px, 1.25dvh, 11px); font-weight: 500; color: var(--apex-muted-fg); line-height: 1.2; }
    .kpi-value { font-size: clamp(15px, 2.2dvh, 21px); font-weight: 600; letter-spacing: -0.02em; line-height: 1.15; color: var(--apex-fg); }
    .kpi-value-meta { font-size: clamp(11px, 1.35dvh, 13px); font-weight: 500; color: var(--apex-muted-fg); letter-spacing: 0; }
    .kpi-sub { display: flex; align-items: center; gap: 5px; font-size: clamp(10px, 1.25dvh, 11px); color: var(--apex-muted-fg); line-height: 1.2; }
    .kpi-delta {
      font-weight: 600;
      &.delta-optimal, &.delta-sealed { color: var(--ibcs-optimal); }
      &.delta-warning { color: var(--ibcs-warning); }
      &.delta-critical { color: var(--ibcs-critical); }
    }
    .kpi-icon-box {
      width: 28px;
      height: 28px;
      border-radius: 7px;
      border: 1px solid;
      display: grid;
      place-items: center;
      font-size: 12px;
      font-weight: 700;
      flex-shrink: 0;
    }
    .kpi-spark {
      position: absolute;
      left: 0;
      right: 0;
      bottom: 0;
      width: 100%;
      height: clamp(12px, 1.8dvh, 18px);
      pointer-events: none;
      opacity: 0.78;
      display: block;
    }
  `]
})
export class KpiCardComponent implements OnChanges {
  @Input({ required: true }) label!: string;
  @Input({ required: true }) value!: string;
  @Input() valueMeta = '';
  @Input() subtitle = '';
  @Input() delta = '';
  @Input() status: IbcsStatus = 'optimal';
  @Input() icon = '◈';
  @Input() accent = '#10b981';
  @Input() sparkData: number[] = [];

  readonly gradId = Math.random().toString(36).slice(2, 8);
  linePath = '';
  areaPath = '';

  ngOnChanges(): void {
    if (!this.sparkData || this.sparkData.length < 2) return;
    const min = Math.min(...this.sparkData);
    const max = Math.max(...this.sparkData);
    const span = max - min || 1;
    const pts = this.sparkData.map((v, i) => {
      const x = (i / (this.sparkData.length - 1)) * 240;
      const y = 34 - ((v - min) / span) * 26;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    this.linePath = `M${pts.join(' L')}`;
    this.areaPath = `${this.linePath} L240,42 L0,42 Z`;
  }
}

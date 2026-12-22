import { Component, Input, OnChanges } from '@angular/core';
import { IbcsStatus } from '../../core/models/sop.model';

@Component({
  selector: 'app-kpi-card',
  standalone: true,
  template: `
    <div class="apex-card kpi-card" [style.--kpi-accent]="accent">
      <div class="kpi-body">
        <div class="kpi-left">
          <span class="kpi-label">{{ label }}</span>
          <div class="kpi-value tabular-nums">
            {{ value }}@if (valueMeta) {<span class="kpi-value-meta"> {{ valueMeta }}</span>}
          </div>
          <div class="kpi-sub">
            @if (delta) {
              <span class="kpi-delta tabular-nums" [class]="'delta-' + status">
                {{ deltaPrefix() }}{{ delta }}
              </span>
            }
            <span>{{ subtitle }}</span>
          </div>
        </div>

        <div class="kpi-icon-box">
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
      border-bottom-color: var(--kpi-accent, var(--tp-brand-primary));
      border-bottom-color: color-mix(in srgb, var(--kpi-accent, var(--tp-brand-primary)) 40%, transparent);
      padding: clamp(9px, 1.1dvh, 13px) clamp(12px, 1.1vw, 15px);
      border-bottom-width: 2px;
      display: flex;
      flex-direction: column;
      justify-content: center;
      min-height: clamp(60px, 8.4dvh, 90px);
      transition: border-color 0.15s ease, box-shadow 0.15s ease;
      &:hover { border-color: var(--apex-input); }
    }
    .kpi-body {
      position: relative;
      z-index: 1;
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 10px;
    }
    .kpi-left { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
    .kpi-label { font-size: 11.5px; font-weight: 600; color: var(--text-secondary); line-height: 1.25; }
    .kpi-value {
      font-size: clamp(18px, 2.4dvh, 24px);
      font-weight: 700;
      letter-spacing: -0.025em;
      line-height: 1.12;
      color: var(--text-primary);
      font-variant-numeric: tabular-nums lining-nums;
    }
    .kpi-value-meta { font-size: clamp(11px, 1.35dvh, 13px); font-weight: 500; color: var(--text-secondary); letter-spacing: 0; }
    .kpi-sub {
      display: flex;
      align-items: center;
      gap: 6px;
      font-size: 12px;
      font-weight: 500;
      color: var(--text-secondary);
      line-height: 1.3;
      flex-wrap: wrap;
    }
    .kpi-delta {
      font-weight: 700;
      font-variant-numeric: tabular-nums lining-nums;
      &.delta-optimal, &.delta-sealed { color: var(--ibcs-optimal); }
      &.delta-warning { color: var(--ibcs-warning); }
      &.delta-critical { color: var(--ibcs-critical); }
    }
    .kpi-icon-box {
      width: 32px;
      height: 32px;
      border-radius: 8px;
      border: 1px solid var(--kpi-accent, var(--tp-brand-primary));
      border-color: color-mix(in srgb, var(--kpi-accent, var(--tp-brand-primary)) 18%, transparent);
      color: var(--kpi-accent, var(--tp-brand-primary));
      background-color: color-mix(in srgb, var(--kpi-accent, var(--tp-brand-primary)) 8%, transparent);
      display: grid;
      place-items: center;
      font-size: 13px;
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
      opacity: 0.42;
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

  deltaPrefix(): string {
    const d = (this.delta || '').trim();
    if (!d) return '';
    const isNumericDelta = /^[+-]?\s*\d[\d.,]*\s*(%|tallos|esq|band|camas|d[ií]as|lotes|sem)/i.test(d) || /^[+-]\s*\d/.test(d);
    if (!isNumericDelta) return '';
    return this.status === 'critical' || d.startsWith('-') ? '↘ ' : '↗ ';
  }
  @Input() status: IbcsStatus = 'optimal';
  @Input() icon = '◈';
  @Input() accent = 'var(--tp-brand-primary, #10b981)';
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

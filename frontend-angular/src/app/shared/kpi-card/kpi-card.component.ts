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

        <div class="kpi-icon-box" aria-hidden="true">
          @switch (icon) {
            @case ('target') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5" fill="currentColor"/></svg>
            }
            @case ('balance') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 20h18"/><rect x="5" y="11" width="3.5" height="6" rx="0.8"/><rect x="10.25" y="7" width="3.5" height="10" rx="0.8"/><rect x="15.5" y="4" width="3.5" height="13" rx="0.8"/></svg>
            }
            @case ('trend') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 17l6-6 4 4 7-7"/><path d="M15 8h5v5"/></svg>
            }
            @case ('beds') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9.5h18"/><path d="M3 14.5h18"/><path d="M12 4v16"/></svg>
            }
            @case ('sprout') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 20v-9"/><path d="M12 11c0-4 3-7 7-7 0 4-3 7-7 7z"/><path d="M12 14c0-3.5-2.5-6-6-6 0 3.5 2.5 6 6 6z"/></svg>
            }
            @case ('calendar') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4"/><path d="M8 3v4"/><path d="M3 10h18"/></svg>
            }
            @case ('shield') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l7 3v5c0 4.5-3 8.5-7 10-4-1.5-7-5.5-7-10V6l7-3z"/><path d="m9.5 12 1.8 1.8 3.2-3.6"/></svg>
            }
            @case ('area') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="4" y="4" width="16" height="16" rx="1.5"/><path d="M4 12h16"/><path d="M12 4v8"/></svg>
            }
            @case ('cycle') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 0 0-15.5-6.3L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 15.5 6.3L21 16"/><path d="M21 21v-5h-5"/></svg>
            }
            @case ('clock') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>
            }
            @case ('sun') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/></svg>
            }
            @case ('check') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="m9 12 2 2 4-4"/></svg>
            }
            @case ('snowflake') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2v20"/><path d="m4.93 7 14.14 10"/><path d="m19.07 7-14.14 10"/></svg>
            }
            @case ('truck') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="13" height="10" rx="1"/><path d="M15 9h4l3 3v4h-7V9z"/><circle cx="6.5" cy="18" r="2"/><circle cx="18.5" cy="18" r="2"/></svg>
            }
            @case ('layers') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3 9 4.5-9 4.5-9-4.5L12 3z"/><path d="m3 12 9 4.5 9-4.5"/><path d="m3 16.5 9 4.5 9-4.5"/></svg>
            }
            @case ('users') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="9" cy="8" r="3.5"/><path d="M3 20a6 6 0 0 1 12 0"/><circle cx="17" cy="9" r="2.5"/><path d="M16 14.5a4.5 4.5 0 0 1 5 5.5"/></svg>
            }
            @case ('percent') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="5" x2="5" y2="19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/></svg>
            }
            @case ('activity') {
              <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
            }
            @default {
              {{ icon }}
            }
          }
        </div>
      </div>

      @if (sparkData.length >= 2) {
        <svg class="kpi-spark" viewBox="0 0 240 42" preserveAspectRatio="none" aria-hidden="true">
          @if (sparkLabel) { <title>{{ sparkLabel }}</title> }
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
      svg { width: 16px; height: 16px; display: block; }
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
  @Input() sparkLabel = '';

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

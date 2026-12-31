import { Component, Input, OnChanges } from '@angular/core';
import { SerieSemanalItem } from '../../core/models/sop.model';
import { currentIsoWeek, fmtInt, fmtSem, fmtSignedInt, isActualIsoWeek } from '../../core/utils/formatters';

@Component({
  selector: 'app-transposed-balance-table',
  standalone: true,
  template: `
    <div class="apex-card table-card">
      <div class="table-head">
        <h3>Balance Transpuesto de Oferta por Tipo de Flor vs Plan ({{ series.length }} semanas)</h3>
      </div>
      <div class="matrix-scroll">
        <div class="matrix-grid" [style.grid-template-columns]="'140px 90px repeat(' + series.length + ', minmax(66px, 1fr))'">
          <div class="row-label header-cell">Concepto</div>
          <div class="col-header header-cell total-col tabular-nums">Total</div>
          @for (item of series; track item.semana) {
            <div class="col-header header-cell tabular-nums" [class.ref-col-head]="isActualWeek(item.semana)" [title]="isActualWeek(item.semana) ? 'Semana actual (Referencia PER1 — no cargar como semana futura a WF)' : ''">
              {{ fmtSem(item.semana) }}
            </div>
          }

          @if (totales.cushion > 0 || totales.daisy > 0 || totales.novelty > 0) {
            <div class="row-label"><i class="dot" style="background:var(--tp-series-secondary)"></i> Cushion</div>
            <div class="cell total-col tabular-nums">{{ fmtInt(totales.cushion) }}</div>
            @for (item of series; track item.semana) {
              <div class="cell tabular-nums" [class.ref-col]="isActualWeek(item.semana)">{{ fmtInt(item.oferta_cushion || 0) }}</div>
            }

            <div class="row-label"><i class="dot" style="background:var(--tp-brand-primary)"></i> Daisy</div>
            <div class="cell total-col tabular-nums">{{ fmtInt(totales.daisy) }}</div>
            @for (item of series; track item.semana) {
              <div class="cell tabular-nums" [class.ref-col]="isActualWeek(item.semana)">{{ fmtInt(item.oferta_daisy || 0) }}</div>
            }

            <div class="row-label"><i class="dot" style="background:var(--tp-state-warn)"></i> Novelty</div>
            <div class="cell total-col tabular-nums">{{ fmtInt(totales.novelty) }}</div>
            @for (item of series; track item.semana) {
              <div class="cell tabular-nums" [class.ref-col]="isActualWeek(item.semana)">{{ fmtInt(item.oferta_novelty || 0) }}</div>
            }
          }

          <div class="row-label strong">Oferta Total</div>
          <div class="cell strong total-col tabular-nums">{{ fmtInt(totales.oferta) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell strong tabular-nums" [class.ref-col]="isActualWeek(item.semana)">{{ fmtInt(item.oferta_total) }}</div>
          }

          <div class="row-label">Plan de Producción</div>
          <div class="cell total-col tabular-nums">{{ fmtInt(totales.plan) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell tabular-nums" [class.ref-col]="isActualWeek(item.semana)">{{ fmtInt(item.plan_maestro) }}</div>
          }

          <div class="row-label strong">Brecha Neta</div>
          <div class="cell strong total-col tabular-nums" [class.neg]="totales.brecha < 0" [class.pos]="totales.brecha >= 0">
            {{ fmtSignedInt(totales.brecha) }}
          </div>
          @for (item of series; track item.semana) {
            <div class="cell strong tabular-nums" [class.ref-col]="isActualWeek(item.semana)" [class.neg]="item.brecha < 0" [class.pos]="item.brecha >= 0">
              {{ fmtSignedInt(item.brecha) }}
            </div>
          }
        </div>
      </div>
    </div>
  `,
  styles: [`
    .table-card { padding: 10px 14px; }
    .table-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 6px;
      gap: 12px;
      flex-wrap: wrap;
      h3 { margin: 0; font-size: 13.5px; font-weight: 600; }
    }
    .matrix-scroll {
      overflow-x: auto;
      border: 1px solid var(--border-subtle);
      border-radius: 8px;
      scrollbar-gutter: stable;
    }
    .matrix-grid {
      display: grid;
      font-size: 11px;
      font-variant-numeric: tabular-nums lining-nums;
      padding-right: 12px;
    }
    .header-cell {
      background: var(--bg-subtle);
      font-weight: 600;
      color: var(--text-secondary);
      padding: 5px 8px;
      border-bottom: 1px solid var(--border-subtle);
      text-align: center;
    }
    .row-label {
      position: sticky;
      left: 0;
      z-index: 2;
      background: var(--bg-surface);
      padding: 4px 8px;
      border-right: 2px solid var(--border-subtle);
      border-bottom: 1px solid var(--border-subtle);
      font-weight: 500;
      display: flex;
      align-items: center;
      gap: 6px;
      &.header-cell { background: var(--bg-subtle); font-weight: 600; }
      &.strong { font-weight: 700; }
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
    .cell {
      padding: 4px 8px;
      text-align: right;
      border-right: 1px solid var(--border-subtle);
      border-bottom: 1px solid var(--border-subtle);
      &.strong { font-weight: 700; background: var(--bg-subtle); }
      &.neg { color: var(--ibcs-critical); }
      &.pos { color: var(--ibcs-optimal); }
    }
    .total-col {
      position: sticky;
      left: 140px;
      z-index: 2;
      background: var(--bg-subtle);
      font-weight: 700;
      border-right: 2px solid var(--border-subtle);
    }
    .ref-col-head {
      background: color-mix(in srgb, var(--tp-brand-primary) 12%, transparent);
      color: var(--apex-primary);
      font-weight: 700;
      border-left: 2px solid var(--apex-primary);
      border-right: 2px solid var(--apex-primary);
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
    }
    .ref-col {
      background: color-mix(in srgb, var(--tp-brand-primary) 5%, transparent);
      border-left: 2px solid color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
      border-right: 2px solid color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
    }
  `]
})
export class TransposedBalanceTableComponent implements OnChanges {
  @Input({ required: true }) series: SerieSemanalItem[] = [];
  @Input() semanaActual?: string;
  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtSignedInt = fmtSignedInt;

  private refWeek = currentIsoWeek();
  totales = { cushion: 0, daisy: 0, novelty: 0, oferta: 0, plan: 0, brecha: 0 };

  ngOnChanges(): void {
    this.refWeek = (this.semanaActual || currentIsoWeek()).replace(/^s/i, 'S').trim();
    let cushion = 0, daisy = 0, novelty = 0, oferta = 0, plan = 0, brecha = 0;
    for (const item of this.series || []) {
      cushion += Number(item.oferta_cushion ?? 0);
      daisy += Number(item.oferta_daisy ?? 0);
      novelty += Number(item.oferta_novelty ?? 0);
      oferta += Number(item.oferta_total ?? 0);
      plan += Number(item.plan_maestro ?? 0);
      brecha += Number(item.brecha ?? 0);
    }
    this.totales = { cushion, daisy, novelty, oferta, plan, brecha };
  }

  isActualWeek(sem: string): boolean {
    return isActualIsoWeek(sem, this.refWeek);
  }
}

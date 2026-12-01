import { Component, Input } from '@angular/core';
import { SerieSemanalItem } from '../../core/models/sop.model';
import { fmtInt, fmtSignedInt } from '../../core/utils/formatters';

@Component({
  selector: 'app-transposed-balance-table',
  standalone: true,
  template: `
    <div class="apex-card table-card">
      <div class="table-head">
        <h3>Balance Transpuesto de Oferta por Tipo de Flor vs Plan ({{ series.length }} semanas)</h3>
        <span class="hint">Tallos enteros · Daisy, Cushion, Novelty + Plan Maestro</span>
      </div>
      <div class="matrix-scroll">
        <div class="matrix-grid" [style.grid-template-columns]="'140px 90px repeat(' + series.length + ', minmax(66px, 1fr))'">
          <div class="row-label header-cell">Concepto</div>
          <div class="col-header header-cell total-col tabular-nums">Total</div>
          @for (item of series; track item.semana) {
            <div class="col-header header-cell tabular-nums">{{ item.semana }}</div>
          }

          <div class="row-label"><i class="dot" style="background:#10b981"></i> Daisy</div>
          <div class="cell total-col tabular-nums">{{ fmtInt(sumField('oferta_daisy')) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell tabular-nums">{{ fmtInt(item.oferta_daisy || 0) }}</div>
          }

          <div class="row-label"><i class="dot" style="background:#a855f7"></i> Cushion</div>
          <div class="cell total-col tabular-nums">{{ fmtInt(sumField('oferta_cushion')) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell tabular-nums">{{ fmtInt(item.oferta_cushion || 0) }}</div>
          }

          <div class="row-label"><i class="dot" style="background:#3b82f6"></i> Novelty</div>
          <div class="cell total-col tabular-nums">{{ fmtInt(sumField('oferta_novelty')) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell tabular-nums">{{ fmtInt(item.oferta_novelty || 0) }}</div>
          }

          <div class="row-label strong">Oferta Total</div>
          <div class="cell strong total-col tabular-nums">{{ fmtInt(sumField('oferta_total')) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell strong tabular-nums">{{ fmtInt(item.oferta_total) }}</div>
          }

          <div class="row-label">Plan Maestro</div>
          <div class="cell total-col tabular-nums">{{ fmtInt(sumField('plan_maestro')) }}</div>
          @for (item of series; track item.semana) {
            <div class="cell tabular-nums">{{ fmtInt(item.plan_maestro) }}</div>
          }

          <div class="row-label strong">Brecha Neta</div>
          <div class="cell strong total-col tabular-nums" [class.neg]="sumField('brecha') < 0" [class.pos]="sumField('brecha') >= 0">
            {{ fmtSignedInt(sumField('brecha')) }}
          </div>
          @for (item of series; track item.semana) {
            <div class="cell strong tabular-nums" [class.neg]="item.brecha < 0" [class.pos]="item.brecha >= 0">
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
      .hint { font-size: 11px; color: var(--apex-muted-fg); }
    }
    .matrix-scroll { overflow-x: auto; border: 1px solid var(--apex-border); border-radius: 8px; }
    .matrix-grid { display: grid; font-size: 10.5px; }
    .header-cell {
      background: var(--apex-muted);
      font-weight: 600;
      color: var(--apex-muted-fg);
      padding: 4px 4px;
      border-bottom: 1px solid var(--apex-border);
      text-align: center;
    }
    .row-label {
      position: sticky;
      left: 0;
      z-index: 2;
      background: var(--apex-card);
      padding: 3px 8px;
      border-right: 1px solid var(--apex-border);
      border-bottom: 1px solid var(--apex-border);
      font-weight: 500;
      display: flex;
      align-items: center;
      gap: 6px;
      &.header-cell { background: var(--apex-muted); font-weight: 600; }
      &.strong { font-weight: 700; }
    }
    .dot { width: 7px; height: 7px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
    .cell {
      padding: 3px 4px;
      text-align: right;
      border-right: 1px solid var(--apex-border);
      border-bottom: 1px solid var(--apex-border);
      &.strong { font-weight: 700; background: var(--apex-muted); }
      &.neg { color: var(--ibcs-critical); }
      &.pos { color: var(--ibcs-optimal); }
    }
    .total-col {
      position: sticky;
      left: 140px;
      z-index: 2;
      background: var(--apex-muted);
      font-weight: 700;
      border-right: 2px solid var(--apex-border);
    }
  `]
})
export class TransposedBalanceTableComponent {
  @Input({ required: true }) series: SerieSemanalItem[] = [];
  readonly fmtInt = fmtInt;
  readonly fmtSignedInt = fmtSignedInt;

  sumField(key: keyof SerieSemanalItem): number {
    return this.series.reduce((s, item) => s + Number(item[key] ?? 0), 0);
  }
}

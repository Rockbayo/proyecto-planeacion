import { Component, Input } from '@angular/core';
import { SerieSemanalItem } from '../../core/models/sop.model';
import { fmtInt } from '../../core/utils/formatters';

@Component({
  selector: 'app-risk-matrix-heatmap',
  standalone: true,
  template: `
    <div class="apex-card matrix-card" [class.compact]="compact">
      <div class="matrix-header">
        <div>
          <h3>Matriz de Riesgo Comercial por Semana</h3>
          @if (!compact) { <p>Cobertura IBCS ({{ series.length }} semanas) — etiquetas en enteros sin decimales</p> }
        </div>
        <div class="legend">
          <span class="leg-item"><i class="sw sw-crit"></i> &lt;90% Déficit</span>
          <span class="leg-item"><i class="sw sw-warn"></i> 90–94% Ajustado</span>
          <span class="leg-item"><i class="sw sw-opt"></i> 95–105% En Meta</span>
          <span class="leg-item"><i class="sw sw-over"></i> &gt;105% Superávit</span>
        </div>
      </div>

      <div class="matrix-scroll">
        <div class="matrix-grid" [style.grid-template-columns]="'140px repeat(' + series.length + ', minmax(66px, 1fr))'">
          <div class="row-label header-cell">Semana</div>
          @for (item of series; track item.semana) {
            <div class="col-header header-cell tabular-nums">{{ item.semana }}</div>
          }

          <div class="row-label">Cobertura %</div>
          @for (item of series; track item.semana) {
            <div
              class="heat-cell tabular-nums"
              [class]="cellClass(item.cobertura_pct)"
              [title]="item.semana + ': ' + fmtInt(item.cobertura_pct) + '% | Brecha: ' + fmtInt(item.brecha)">
              {{ fmtInt(item.cobertura_pct) }}%
            </div>
          }

          <div class="row-label">Brecha (Tallos)</div>
          @for (item of series; track item.semana) {
            <div class="val-cell tabular-nums" [class.neg]="item.brecha < 0">
              {{ fmtInt(item.brecha) }}
            </div>
          }
        </div>
      </div>
    </div>
  `,
  styles: [`
    .matrix-card {
      padding: 20px;
      &.compact {
        padding: 12px 16px;
        .matrix-header { margin-bottom: 8px; }
        .header-cell, .row-label, .heat-cell, .val-cell { padding: 4px 4px; font-size: 11px; }
      }
    }
    .matrix-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 14px;
      flex-wrap: wrap;
      h3 { margin: 0; font-size: 15px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 12.5px; color: var(--apex-muted-fg); }
    }
    .legend {
      display: flex;
      gap: 12px;
      flex-wrap: wrap;
      font-size: 11.5px;
      color: var(--apex-muted-fg);
    }
    .leg-item { display: inline-flex; align-items: center; gap: 5px; }
    .sw { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
    .sw-crit { background: var(--ibcs-critical); }
    .sw-warn { background: var(--ibcs-warning); }
    .sw-opt { background: var(--ibcs-optimal); }
    .sw-over { background: #0ea5e9; }

    .matrix-scroll { overflow-x: auto; border: 1px solid var(--apex-border); border-radius: 8px; }
    .matrix-grid { display: grid; font-size: 11.5px; }
    .header-cell {
      background: var(--apex-muted);
      font-weight: 600;
      color: var(--apex-muted-fg);
      padding: 8px 6px;
      border-bottom: 1px solid var(--apex-border);
      text-align: center;
    }
    .row-label {
      position: sticky;
      left: 0;
      z-index: 2;
      background: var(--apex-card);
      font-weight: 600;
      padding: 8px 10px;
      border-right: 1px solid var(--apex-border);
      border-bottom: 1px solid var(--apex-border);
      text-align: left;
      &.header-cell { background: var(--apex-muted); }
    }
    .heat-cell {
      padding: 8px 4px;
      text-align: center;
      font-weight: 700;
      border-right: 1px solid var(--apex-border);
      border-bottom: 1px solid var(--apex-border);
      &.cell-crit { background: var(--ibcs-critical-bg); color: var(--ibcs-critical); }
      &.cell-warn { background: var(--ibcs-warning-bg); color: var(--ibcs-warning); }
      &.cell-opt { background: var(--ibcs-optimal-bg); color: var(--ibcs-optimal); }
      &.cell-over { background: rgba(14, 165, 233, 0.12); color: #0284c7; }
    }
    .val-cell {
      padding: 7px 4px;
      text-align: center;
      border-right: 1px solid var(--apex-border);
      color: var(--apex-fg);
      &.neg { color: var(--ibcs-critical); font-weight: 600; }
    }
  `]
})
export class RiskMatrixHeatmapComponent {
  @Input({ required: true }) series: SerieSemanalItem[] = [];
  @Input() compact = false;
  readonly fmtInt = fmtInt;

  cellClass(pct: number): string {
    if (pct < 90) return 'cell-crit';
    if (pct < 95) return 'cell-warn';
    if (pct <= 105) return 'cell-opt';
    return 'cell-over';
  }
}

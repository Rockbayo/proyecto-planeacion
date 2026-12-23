import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { GOAL_LINE_STYLES, chartTheme, crispLabelPill, crispTooltip, downloadCsv, fmtInt, fmtPct, fmtSem, fmtSignedInt, goalLineStyleForKind, normalizeColorLabel, resolveIbcsColor, toCsvRow, withAlpha } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { TransposedBalanceTableComponent } from '../../shared/transposed-balance-table/transposed-balance-table.component';

@Component({
  selector: 'app-balance-sop',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    NgxEchartsDirective,
    KpiCardComponent,
    StatusBadgeComponent,
    IbcsChartWrapperComponent,
    TransposedBalanceTableComponent,
  ],
  template: `
    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="setHorizonte(horizonteActual(), modo())">Reintentar</button>
        </div>
      }
      <div class="apex-kpi-grid">
        <app-kpi-card label="Oferta de Cosecha" [value]="fmtInt(d.kpis.oferta_cosecha)" [subtitle]="d.horizonte + ' semanas'" icon="sprout" accent="var(--tp-brand-primary)" status="optimal" />
        <app-kpi-card label="Plan de Producción" [value]="fmtInt(d.kpis.plan_maestro)" subtitle="Meta oficial acordada" icon="target" accent="var(--tp-series-secondary)" status="optimal" />
        <app-kpi-card label="Diferencia Neta" [value]="fmtSignedInt(d.kpis.diferencia_neta)" [delta]="fmtPct(d.kpis.cobertura_pct)" subtitle="cobertura" icon="balance" accent="var(--tp-series-cap)" [status]="d.kpis.diferencia_neta >= 0 ? 'optimal' : 'critical'" />
        <app-kpi-card [label]="'PER4 · ' + (d.gobernanza['semana_objetivo'] ? fmtSem(d.gobernanza['semana_objetivo']) : 'W+4')" [value]="fmtInt(d.gobernanza['tallos_per4'] || d.gobernanza['total_tallos'] || 0)" [delta]="(d.gobernanza['es_sellado'] || d.gobernanza['sellado']) ? 'Congelado · Auto WF' : 'Por congelar al generar WF'" [subtitle]="'corte ' + (d.gobernanza['semana_corte'] ? fmtSem(d.gobernanza['semana_corte']) : 'actual')" icon="shield" accent="var(--tp-state-warn)" [status]="(d.gobernanza['es_sellado'] || d.gobernanza['sellado']) ? 'sealed' : 'warning'" />
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'balance'" (click)="tab.set('balance')">Balance Semanal (3 Tramos)</button>
          <button type="button" [class.active]="tab() === 'matriz'" (click)="tab.set('matriz')">Matriz por Tipo y Variedad</button>
          <button type="button" [class.active]="tab() === 'brechas'" (click)="abrirBrechas()">Diagnóstico de Brechas (SKU)</button>
          <button type="button" [class.active]="tab() === 'plantillas'" (click)="tab.set('plantillas')">Plantillas Oficiales (PER13 / PER52)</button>
        </div>
        <div class="header-actions">
          <div class="apex-segmented">
            <button type="button" [class.active]="modo() === '14'" (click)="setHorizonte(14, '14')">PER13 + Actual (14s)</button>
            <button type="button" [class.active]="modo() === '52'" (click)="setHorizonte(52, '52')">52 Semanas</button>
            <button type="button" [class.active]="modo() === 'custom'" (click)="setHorizonte(26, 'custom')">Personalizado</button>
          </div>
          @if (modo() === 'custom' && (d.semanas_disponibles || []).length) {
            <label class="rng-lbl">Desde
              <select class="apex-select" [ngModel]="semDesde()" (ngModelChange)="cambiarRango($event, semHasta())">
                @for (s of d.semanas_disponibles || []; track s) { <option [value]="s">{{ fmtSem(s) }}</option> }
              </select>
            </label>
            <label class="rng-lbl">Hasta
              <select class="apex-select" [ngModel]="semHasta()" (ngModelChange)="cambiarRango(semDesde(), $event)">
                @for (s of d.semanas_disponibles || []; track s) { <option [value]="s">{{ fmtSem(s) }}</option> }
              </select>
            </label>
          }
          <button type="button" class="apex-btn" (click)="exportCsv()">Exportar CSV</button>
        </div>
      </div>

      @if (tab() === 'balance') {
        <div class="bal-flex">
          <app-ibcs-chart-wrapper
            class="bal-top-chart"
            title="Proyección Biológica 3 Tramos vs Plan de Producción"
            [subtitle]="'Semana en Ejecución · T1: Inventario · T2: Enraizamiento · T3: Pedido MVA — Horizonte: ' + d.horizonte + ' semanas'"
            [options]="tramosAreaChart()"
            [height]="175" />

          <div class="apex-card ibcs-strip-card">
            <div class="ibcs-head">
              <div>
                <h3>Brecha Semanal IBCS (Cobertura y Riesgo Comercial)</h3>
                @if (d.inv_policy; as inv) {
                  <span class="inv-strip tabular-nums">
                    Camas: <strong>{{ fmtInt(inv.beds_physical) }}</strong> fís. · <strong>{{ fmtInt(inv.beds_commercial) }}</strong> com. · <strong>{{ fmtInt(inv.beds_inv) }}</strong> INV
                    @if (inv.excluded_from_commercial_cap) { (excluido de techo) }
                  </span>
                }
              </div>
              <div class="legend">
                <span class="leg-item"><i class="sw" style="background:var(--tp-state-danger)"></i> &lt;90% Déficit</span>
                <span class="leg-item"><i class="sw" style="background:var(--tp-state-warn)"></i> 90–94% Ajustado</span>
                <span class="leg-item"><i class="sw" style="background:var(--tp-brand-primary)"></i> 95–110% En Meta</span>
                <span class="leg-item"><i class="sw" style="background:var(--tp-series-secondary)"></i> &gt;110% Superávit</span>
              </div>
            </div>
            <div echarts [options]="ibcsBrechaChart()" [initOpts]="{ renderer: 'svg' }" [autoResize]="true" class="ibcs-chart"></div>
          </div>

          <div class="section-gap">
            <app-transposed-balance-table [series]="d.serie_semanal" />
          </div>
        </div>
      } @else if (tab() === 'matriz') {
        <div class="bal-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Matriz Cruzada Semanal por Tipo de Flor y Variedad ({{ matrizFiltrada().length }} variedades)</h3>
                <p class="card-sub" style="margin-bottom: 0;">Oferta biológica proyectada (tallos) por semana operativa</p>
              </div>
              <div class="header-actions">
                <label class="rng-lbl" style="cursor:pointer;">
                  <input type="checkbox" [ngModel]="mostrarInactivas()" (ngModelChange)="mostrarInactivas.set($event)" />
                  Mostrar en 0 ({{ inactivasCount() }})
                </label>
                <input
                  type="text"
                  class="apex-select"
                  placeholder="Buscar variedad o color..."
                  [ngModel]="queryMat()"
                  (ngModelChange)="queryMat.set($event)" />
                <select class="apex-select" [ngModel]="filtroFlorMat()" (ngModelChange)="filtroFlorMat.set($event)">
                  <option value="">Todas las flores</option>
                  @for (fl of floresMatriz(); track fl) { <option [value]="fl">{{ fl }}</option> }
                </select>
                <button type="button" class="apex-btn" (click)="exportMatrizCsv()">Exportar Excel/CSV</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th><th>Color</th><th>Variedad</th>
                    @for (s of semColsRaw(); track s) {
                      <th class="num" [class.ref-col-head]="isActualWeek('S' + s)" [title]="isActualWeek('S' + s) ? 'Semana actual (Referencia PER1)' : ''">{{ fmtSem(s) }}</th>
                    }
                    <th class="num">Total</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of matrizFiltrada(); track r['Flor'] + '|' + r['Color'] + '|' + r['Variedad']) {
                    <tr>
                      <td>{{ r['Flor'] }}</td>
                      <td>{{ r['Color'] }}</td>
                      <td><strong>{{ r['Variedad'] }}</strong></td>
                      @for (s of semColsRaw(); track s) { <td class="num" [class.ref-col]="isActualWeek('S' + s)">{{ fmtInt(r[s]) }}</td> }
                      <td class="num"><strong>{{ fmtInt(r['Total']) }}</strong></td>
                    </tr>
                  } @empty {
                    <tr>
                      <td [attr.colspan]="semColsRaw().length + 4" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                        Sin variedades que coincidan con los filtros actuales.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                    <td colspan="3"><strong>Total ({{ matrizFiltrada().length }} var.)</strong></td>
                    @for (s of semColsRaw(); track s) { <td class="num" [class.ref-col]="isActualWeek('S' + s)">{{ fmtInt(matrizTotales()[s] || 0) }}</td> }
                    <td class="num"><strong>{{ fmtInt(matrizTotales()['Total'] || 0) }}</strong></td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'brechas') {
        <div class="bal-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 6px;">
              <div>
                <h3 class="card-title">Diagnóstico de Brechas S&amp;OP ({{ brechasData()?.kpis?.total || 0 }} registros)</h3>
                <p class="card-sub" style="margin-bottom: 0;">
                  Déficit: <strong>{{ fmtInt(brechasData()?.kpis?.deficit) }}</strong> · Ajustado: <strong>{{ fmtInt(brechasData()?.kpis?.ajustado) }}</strong> · En Meta: <strong>{{ fmtInt(brechasData()?.kpis?.en_meta) }}</strong> · Superávit: <strong>{{ fmtInt(brechasData()?.kpis?.superavit) }}</strong>
                </p>
              </div>
              <div class="header-actions">
                <select class="apex-select" [(ngModel)]="gapSem" (ngModelChange)="cargarBrechas()">
                  <option value="Consolidado">Consolidado Horizonte</option>
                  @for (s of d.semanas || []; track s) { <option [value]="s">{{ s }}</option> }
                </select>
                <select class="apex-select" [(ngModel)]="gapFlor" (ngModelChange)="cargarBrechas()">
                  <option value="Todas">Todas las flores</option>
                  @for (fl of brechasData()?.flores || []; track fl) { <option [value]="fl">{{ fl }}</option> }
                </select>
                <select class="apex-select" [(ngModel)]="gapColor" (ngModelChange)="cargarBrechas()">
                  <option value="Todos">Todos los colores</option>
                  @for (c of coloresBrechas(); track c) { <option [value]="c">{{ c }}</option> }
                </select>
                <div class="apex-segmented">
                  <button type="button" [class.active]="gapGran() === 'flor'" (click)="setGranularidad('flor')">Por Flor</button>
                  <button type="button" [class.active]="gapGran() === 'flor_color'" (click)="setGranularidad('flor_color')">Flor + Color</button>
                  <button type="button" [class.active]="gapGran() === 'sku'" (click)="setGranularidad('sku')">Por SKU</button>
                </div>
              </div>
            </div>
            @if (brechasErr()) {
              <div class="retry-banner" role="alert">
                <span>{{ brechasErr() }}</span>
                <button type="button" class="apex-btn" (click)="cargarBrechas()">Reintentar</button>
              </div>
            }
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Flor</th>
                    @if (gapGran() !== 'flor') { <th>Color</th> }
                    @if (gapGran() === 'sku') { <th>Variedad</th> }
                    <th class="num">Oferta Biológica</th><th class="num">Plan de Producción</th><th class="num">Diferencia</th><th class="num">Cobertura</th><th>Diagnóstico S&amp;OP</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of brechasData()?.rows || []; track r['Flor'] + '|' + (r['Color'] || '') + '|' + (r['Variedad'] || '')) {
                    <tr>
                      <td><strong>{{ r['Flor'] }}</strong></td>
                      @if (gapGran() !== 'flor') { <td>{{ r['Color'] }}</td> }
                      @if (gapGran() === 'sku') { <td><strong>{{ r['Variedad'] }}</strong></td> }
                      <td class="num">{{ fmtInt(r['Oferta']) }}</td>
                      <td class="num">{{ fmtInt(r['Plan']) }}</td>
                      <td class="num" [style.color]="r['Diferencia'] >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'"><strong>{{ fmtSignedInt(r['Diferencia']) }}</strong></td>
                      <td class="num">{{ (r['Plan'] || 0) <= 0 ? '—' : fmtInt(r['Cobertura_Pct']) + '%' }}</td>
                      <td>
                        <app-status-badge
                          [label]="(r['Plan'] || 0) <= 0 && (r['Oferta'] || 0) > 0 ? 'Sin plan' : r['Diagnostico']"
                          [status]="(r['Plan'] || 0) <= 0 && (r['Oferta'] || 0) > 0 ? 'neutral' : (r['status'] || 'warning')" />
                      </td>
                    </tr>
                  } @empty {
                    <tr>
                      <td [attr.colspan]="gapGran() === 'sku' ? 8 : (gapGran() === 'flor_color' ? 7 : 6)" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">
                        Sin registros de brechas para los filtros seleccionados.
                      </td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                    <td><strong>Total</strong></td>
                    @if (gapGran() !== 'flor') { <td>-</td> }
                    @if (gapGran() === 'sku') { <td>-</td> }
                    <td class="num">{{ fmtInt(brechasTotales().oferta) }}</td>
                    <td class="num">{{ fmtInt(brechasTotales().plan) }}</td>
                    <td class="num" [style.color]="brechasTotales().diferencia >= 0 ? 'var(--ibcs-optimal)' : 'var(--ibcs-critical)'">
                      <strong>{{ fmtSignedInt(brechasTotales().diferencia) }}</strong>
                    </td>
                    <td class="num">{{ fmtPct(brechasTotales().cobertura_pct) }}</td>
                    <td>
                      <app-status-badge
                        [label]="brechasTotales().diagnostico"
                        [status]="brechasTotales().status" />
                    </td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else {
        <div class="bal-flex">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 12px;">
              <div>
                <h3 class="card-title">Plantillas Oficiales Webflowers (PER13 / PER52)</h3>
                <p class="card-sub" style="margin-bottom: 0;">Sube las plantillas Excel vacías para inyectar automáticamente las proyecciones conservando el formato original</p>
              </div>
              <div class="apex-segmented">
                <button type="button" [class.active]="tipoPlantilla() === 'PER13'" (click)="tipoPlantilla.set('PER13')">Webflowers (13 Sem - PER13)</button>
                <button type="button" [class.active]="tipoPlantilla() === 'PER52'" (click)="tipoPlantilla.set('PER52')">Anual (52 Sem - PER52)</button>
              </div>
            </div>
            <div class="tpl-drop">
              <label class="apex-btn" style="cursor: pointer;">
                Seleccionar archivo(s) .xlsx / .xls
                <input #tplFileInput type="file" multiple accept=".xlsx,.xls" (change)="onTemplatesSelected($event)" style="display: none;" />
              </label>
              <p class="card-sub" style="margin: 0;">
                {{ selectedFiles().length ? selectedFiles().length + ' archivo(s) listo(s): ' + selectedFileNames() : 'Ningún archivo seleccionado · Formato ' + tipoPlantilla() }}
              </p>
              <div class="header-actions">
                <button type="button" class="apex-btn apex-btn-primary" [disabled]="!selectedFiles().length || tplLoading()" (click)="procesarPlantillas(tplFileInput)">
                  {{ tplLoading() ? 'Procesando Plantillas...' : 'Procesar y Descargar Plantillas ' + tipoPlantilla() }}
                </button>
              </div>
              @if (tplMsg()) { <app-status-badge [label]="tplMsg()" status="optimal" [dot]="true" /> }
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p style="margin:0 0 10px;">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="setHorizonte(horizonteActual(), modo())">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Balance Oferta vs Plan de Producción...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .header-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .subtabs-wrap {
      display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-shrink: 0;
      border-bottom: 1px solid var(--apex-border); margin-bottom: 10px; flex-wrap: wrap;
    }
    .subtabs-bar {
      display: flex; gap: 18px; flex-wrap: wrap;
      button {
        background: transparent; border: 0; border-bottom: 2px solid transparent; padding: 6px 2px 8px;
        font-size: 13px; font-weight: 600; color: var(--apex-muted-fg); cursor: pointer;
        &.active { color: var(--apex-fg); border-bottom-color: var(--apex-primary); }
      }
    }
    .bal-top-chart { flex-shrink: 0; }
    .ibcs-strip-card { margin-top: 0; padding: 8px 14px; flex: 1 0 auto; display: flex; flex-direction: column; min-height: clamp(122px, 16dvh, 210px); }
    .ibcs-head {
      display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 4px; flex-wrap: wrap;
      h3 { margin: 0; font-size: 13.5px; font-weight: 600; }
    }
    .inv-strip { display: block; margin-top: 2px; font-size: 11px; color: var(--apex-muted-fg); }
    .legend { display: flex; gap: 12px; flex-wrap: wrap; font-size: 11px; color: var(--apex-muted-fg); }
    .leg-item { display: inline-flex; align-items: center; gap: 5px; }
    .sw { width: 9px; height: 9px; border-radius: 2px; display: inline-block; }
    .ibcs-chart { width: 100%; flex: 1; min-height: clamp(88px, 12dvh, 175px); }
    .section-gap { flex-shrink: 0; }
    .bal-flex { display: flex; flex-direction: column; gap: 8px; flex: 1; min-height: 0; }
    .full-card { padding: 10px 14px; flex: 1; min-height: clamp(260px, 42dvh, 520px); display: flex; flex-direction: column; }
    @media (max-width: 960px) {
      :host, .bal-flex, .full-card { height: auto; overflow: visible; }
      .scroll-body { max-height: 62vh; }
    }
    .scroll-body { flex: 1; min-height: 0; overflow: auto; thead th { position: sticky; top: 0; background: var(--apex-card); z-index: 2; } }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; white-space: nowrap; }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .card-sub { margin: 2px 0 8px; font-size: 11.5px; color: var(--apex-muted-fg); }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
    .rng-lbl { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--apex-muted-fg); }
    .tpl-drop {
      flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px;
      border: 1px dashed var(--apex-border); border-radius: 10px; padding: 24px;
    }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
    .ref-col-head {
      background: color-mix(in srgb, var(--tp-brand-primary) 12%, transparent);
      color: var(--apex-primary);
      font-weight: 700;
      border-left: 2px solid var(--apex-primary);
      border-right: 2px solid var(--apex-primary);
    }
    .ref-col {
      background: color-mix(in srgb, var(--tp-brand-primary) 5%, transparent);
      border-left: 2px solid color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
      border-right: 2px solid color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
    }
  `]
})
export class BalanceSopComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly loadBalance$ = new Subject<{ horizonte: number; semInicio?: string; semFin?: string }>();
  private readonly loadBrechas$ = new Subject<void>();

  readonly modo = signal<'14' | '52' | 'custom'>('52');
  readonly tab = signal<'balance' | 'matriz' | 'brechas' | 'plantillas'>('balance');
  readonly data = signal<any>(null);
  readonly errorMsg = signal<string | null>(null);
  readonly horizonteActual = signal(52);
  readonly semDesde = signal('');
  readonly semHasta = signal('');

  readonly filtroFlorMat = signal('');
  readonly queryMat = signal('');
  readonly mostrarInactivas = signal(false);
  readonly brechasData = signal<any>(null);
  readonly brechasErr = signal<string | null>(null);
  readonly coloresBrechas = computed<string[]>(() => {
    const raw: string[] = this.brechasData()?.colores || [];
    const seen = new Map<string, string>();
    for (const c of raw) {
      const norm = normalizeColorLabel(c);
      if (norm && !seen.has(norm.toLowerCase())) seen.set(norm.toLowerCase(), norm);
    }
    return Array.from(seen.values()).sort();
  });
  gapSem = 'Consolidado';
  gapFlor = 'Todas';
  gapColor = 'Todos';
  readonly gapGran = signal<'flor' | 'flor_color' | 'sku'>('flor');

  readonly tipoPlantilla = signal<'PER13' | 'PER52'>('PER13');
  readonly selectedFiles = signal<File[]>([]);
  readonly tplLoading = signal(false);
  readonly tplMsg = signal('');

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtSignedInt = fmtSignedInt;
  readonly fmtPct = fmtPct;

  readonly semColsRaw = computed(() => (this.data()?.semanas || []).map((s: string) => s.replace('S', '')));
  readonly floresMatriz = computed(() => {
    const rows = this.data()?.matriz_variedades || [];
    const activos = this.mostrarInactivas() ? rows : rows.filter((r: any) => Number(r['Total'] ?? 0) > 0);
    return Array.from(new Set(activos.map((r: any) => String(r['Flor'] || '')).filter(Boolean))).sort();
  });
  readonly inactivasCount = computed(() => {
    const rows = this.data()?.matriz_variedades || [];
    const fl = this.filtroFlorMat();
    const byFlor = fl ? rows.filter((r: any) => r['Flor'] === fl) : rows;
    return byFlor.filter((r: any) => Number(r['Total'] ?? 0) === 0).length;
  });
  readonly matrizFiltrada = computed(() => {
    const rows = this.data()?.matriz_variedades || [];
    const fl = this.filtroFlorMat();
    const q = this.queryMat().trim().toLowerCase();
    let res = fl ? rows.filter((r: any) => r['Flor'] === fl) : rows;
    if (q) {
      res = res.filter((r: any) =>
        String(r['Variedad'] || '').toLowerCase().includes(q) ||
        String(r['Color'] || '').toLowerCase().includes(q)
      );
    }
    return this.mostrarInactivas() ? res : res.filter((r: any) => Number(r['Total'] ?? 0) > 0);
  });
  readonly matrizTotales = computed<Record<string, number>>(() => {
    const rows = this.matrizFiltrada();
    const cols = this.semColsRaw();
    const totals: Record<string, number> = { Total: 0 };
    for (const s of cols) totals[s] = 0;
    for (const r of rows) {
      totals['Total'] += Number(r['Total'] ?? 0);
      for (const s of cols) totals[s] += Number(r[s] ?? 0);
    }
    return totals;
  });
  readonly brechasTotales = computed(() => this.brechasData()?.totales ?? {
    oferta: 0,
    plan: 0,
    diferencia: 0,
    cobertura_pct: 0,
    diagnostico: 'Sin datos',
    status: 'neutral' as const,
  });
  readonly selectedFileNames = computed(() => this.selectedFiles().map(f => f.name).join(', '));

  readonly tramosAreaChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const s = d.serie_semanal || [];
    const { axisClr, gridClr, pillBg, actual, tpPrimary, tpSecondary, tpCap, tpWarn, yAxisFormatCompact } = chartTheme(dark);

    const yrIdx = s.findIndex((x: any, i: number) => i > 0 && x.semana_num.slice(0, 4) !== s[i - 1].semana_num.slice(0, 4));
    const yrMark = yrIdx > 0 ? [{
      xAxis: yrIdx,
      label: {
        formatter: s[yrIdx].semana_num.slice(0, 4),
        color: axisClr,
        fontSize: 10,
        fontWeight: 700,
        position: 'end' as const,
        distance: 4,
        offset: [14, 14],
        backgroundColor: pillBg,
        padding: [1, 5],
        borderRadius: 4,
      },
      lineStyle: { color: axisClr, type: 'dashed' as const, width: 1.5 },
    }] : [];

    let t1End = -1;
    let t2End = -1;
    s.forEach((x: any, i: number) => {
      if (x.tramo_1_campo > 0) t1End = i;
      if (x.tramo_2_pedidos > 0) t2End = i;
    });
    const tramoAreas: any[] = [];
    if (t1End >= 0) {
      tramoAreas.push([
        {
          xAxis: 0,
          name: t1End >= 2 ? 'T1 · Campo' : 'T1',
          itemStyle: { color: withAlpha(tpPrimary, dark ? 0.14 : 0.10), borderColor: withAlpha(tpPrimary, 0.28), borderWidth: 1 },
          label: { show: t1End >= 1, position: 'insideTopLeft', fontSize: 10, fontWeight: 600, color: tpPrimary, distance: 4 },
        },
        { xAxis: t1End },
      ]);
    }
    if (t2End > t1End && t2End >= 0) {
      const t2Start = Math.max(0, t1End);
      const t2Len = t2End - t2Start + 1;
      tramoAreas.push([
        {
          xAxis: t2Start,
          name: t2Len >= 3 ? 'T2 · Enraiz.' : 'T2',
          itemStyle: { color: withAlpha(tpWarn, dark ? 0.16 : 0.12), borderColor: withAlpha(tpWarn, 0.34), borderWidth: 1 },
          label: { show: t2Len >= 2, position: 'insideTopLeft', fontSize: 10, fontWeight: 600, color: tpWarn, distance: 4 },
        },
        { xAxis: t2End },
      ]);
    }
    const t3Start = Math.max(0, t1End, t2End);
    if (s.length - 1 > t3Start || (t1End < 0 && t2End < 0 && s.length > 0)) {
      const startIdx = (t1End < 0 && t2End < 0) ? 0 : t3Start;
      const t3Len = s.length - startIdx;
      tramoAreas.push([
        {
          xAxis: startIdx,
          name: t3Len >= 4 ? 'T3 · Pedido MVA' : 'T3',
          itemStyle: { color: withAlpha(tpSecondary, dark ? 0.10 : 0.07), borderColor: withAlpha(tpSecondary, 0.22), borderWidth: 1 },
          label: { show: t3Len >= 2, position: 'insideTopLeft', fontSize: 10, fontWeight: 600, color: tpSecondary, distance: 4 },
        },
        { xAxis: s.length - 1 },
      ]);
    }

    const peakIndices = new Set<number>();
    const sortedByVal = s.map((x: any, i: number) => ({ v: Number(x.oferta_total || 0), i })).sort((a: any, b: any) => b.v - a.v);
    for (const item of sortedByVal) {
      if (Array.from(peakIndices).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIndices.add(item.i);
        if (peakIndices.size === 3) break;
      }
    }
    const minIdx = s.reduce((best: number, x: any, i: number) => (Number(x.oferta_total || 0) < Number(s[best]?.oferta_total || 0) ? i : best), 0);
    const maxVal = Math.max(...s.map((x: any) => Math.max(Number(x.oferta_total || 0), Number(x.plan_maestro || 0), Number(x.plan_original || 0))), 1);
    const yMax = Math.ceil((maxVal * 1.20) / 50000) * 50000;

    return {
      animation: false,
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, left: 0, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 46, right: 16, top: 38, bottom: 24 },
      xAxis: {
        type: 'category',
        boundaryGap: false,
        data: s.map((x: any) => fmtSem(x.semana_num)),
        axisLabel: { color: axisClr, fontSize: 10, interval: s.length > 36 ? 3 : (s.length > 18 ? 1 : 0), rotate: 0 },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: {
        type: 'value',
        max: yMax,
        axisLabel: {
          color: axisClr,
          fontSize: 10,
          formatter: yAxisFormatCompact,
        },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        {
          name: 'Oferta Biológica (3 Tramos)',
          type: 'line',
          smooth: 0.32,
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIndices.has(p.dataIndex) || p.dataIndex === minIdx ? 6 : 0),
          itemStyle: { color: tpPrimary },
          lineStyle: { width: 2.5 },
          areaStyle: { opacity: 0.16, color: tpPrimary },
          ...(tramoAreas.length ? { markArea: { silent: true, data: tramoAreas } } : {}),
          label: { show: false },
          data: s.map((x: any, i: number) => {
            const v = Number(x.oferta_total || 0);
            const isPeak = peakIndices.has(i);
            const isMin = i === minIdx;
            if (!isPeak && !isMin) return v;
            return {
              value: v,
              label: {
                show: true,
                position: 'top',
                distance: 8,
                offset: [0, -6],
                fontSize: 9.5,
                fontWeight: 700,
                ...crispLabelPill(dark),
                formatter: isPeak ? `${Math.round(v / 1000)}k` : `Min ${Math.round(v / 1000)}k`,
              },
            };
          }),
        },
        {
          name: 'Plan Ajustado (Capacidad)',
          type: 'line',
          smooth: 0.25,
          symbol: 'none',
          itemStyle: { color: actual },
          lineStyle: GOAL_LINE_STYLES.cap(actual),
          data: s.map((x: any) => x.plan_maestro),
          markLine: { symbol: 'none', silent: true, animation: false, data: yrMark },
        },
        {
          name: 'Plan Original',
          type: 'line',
          smooth: 0.25,
          symbol: 'none',
          itemStyle: { color: tpCap },
          lineStyle: GOAL_LINE_STYLES.stretch(tpCap),
          data: s.map((x: any) => x.plan_original ?? x.plan_maestro),
        },
      ],
    };
  });

  readonly ibcsBrechaChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const s = d.serie_semanal || [];
    const theme = chartTheme(dark);
    const { axisClr, gridClr, yAxisFormatCompact } = theme;
    const glZero = (d.goal_lines || []).find((g: any) => g.id === 'brecha_cero');
    const ibcsColor = (x: any): string => resolveIbcsColor(x, theme);
    const gapLabelIdx = new Set<number>();
    const byAbsGap = s.map((x: any, i: number) => ({ v: Math.abs(Number(x.brecha || 0)), i })).sort((a: any, b: any) => b.v - a.v);
    for (const item of byAbsGap) {
      if (Array.from(gapLabelIdx).every(idx => Math.abs(idx - item.i) >= 4)) {
        gapLabelIdx.add(item.i);
        if (gapLabelIdx.size === 4) break;
      }
    }
    const maxPos = Math.max(...s.map((x: any) => Number(x.brecha || 0)), 0);
    const minNeg = Math.min(...s.map((x: any) => Number(x.brecha || 0)), 0);
    const yMax = Math.ceil((maxPos * 1.28) / 50000) * 50000 || 50000;
    const yMin = Math.floor((minNeg * 1.38) / 50000) * 50000 || -50000;
    return {
      animation: false,
      tooltip: crispTooltip(dark, 'axis'),
      grid: { left: 48, right: 28, top: 22, bottom: 28 },
      xAxis: {
        type: 'category',
        data: s.map((x: any) => fmtSem(x.semana_num)),
        axisLabel: { color: axisClr, fontSize: 10, interval: s.length > 36 ? 3 : (s.length > 18 ? 1 : 0), rotate: 0 },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: {
        type: 'value',
        min: yMin,
        max: yMax,
        splitNumber: 2,
        axisLabel: {
          color: axisClr,
          fontSize: 10,
          formatter: yAxisFormatCompact,
        },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        {
          name: 'Brecha (Tallos)',
          type: 'bar',
          barWidth: 3,
          data: s.map((x: any) => ({ value: x.brecha, itemStyle: { color: ibcsColor(x) } })),
          markLine: { symbol: 'none', silent: true, animation: false, label: { show: false }, lineStyle: { ...goalLineStyleForKind(glZero?.kind, axisClr), width: 1.2 }, data: [{ yAxis: glZero?.value ?? 0 }] },
        },
        {
          name: 'Pin',
          type: 'scatter',
          symbolSize: 8,
          tooltip: { show: false },
          label: { show: false },
          data: s.map((x: any, i: number) => {
            const v = Number(x.brecha || 0);
            const showLbl = gapLabelIdx.has(i);
            const k = Math.round(v / 1000);
            return {
              value: x.brecha,
              itemStyle: { color: ibcsColor(x) },
              ...(showLbl ? {
                label: {
                  show: true,
                  position: v >= 0 ? 'top' : 'bottom',
                  distance: 4,
                  offset: [0, v >= 0 ? -2 : 2],
                  fontSize: 9.5,
                  fontWeight: 700,
                  ...crispLabelPill(dark),
                  formatter: k >= 0 ? `+${k}k` : `${k}k`,
                },
              } : {}),
            };
          }),
        },
      ],
    };
  });

  constructor() {
    this.loadBalance$
      .pipe(
        switchMap(({ horizonte, semInicio, semFin }) => {
          this.errorMsg.set(null);
          return this.api.getM03Balance(horizonte, semInicio, semFin).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Balance Oferta vs Plan de Producción. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        const disp = res?.semanas_disponibles || [];
        if (disp.length && !this.semDesde()) {
          this.semDesde.set(disp[0]);
          this.semHasta.set(disp[Math.min(13, disp.length - 1)]);
        }
        if (this.tab() === 'brechas') this.cargarBrechas();
      });

    this.loadBrechas$
      .pipe(
        switchMap(() => {
          this.brechasErr.set(null);
          const d = this.data();
          return this.api.getM03Brechas({
            horizonte: d?.horizonte ?? 52,
            semInicio: this.modo() === 'custom' ? this.semDesde() : undefined,
            semFin: this.modo() === 'custom' ? this.semHasta() : undefined,
            semana: this.gapSem,
            flor: this.gapFlor,
            color: this.gapColor,
            granularidad: this.gapGran(),
          }).pipe(
            catchError(() => {
              this.brechasErr.set('No se pudo cargar el diagnóstico de brechas.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        let changed = false;
        if (this.gapFlor !== 'Todas' && !(res?.flores || []).includes(this.gapFlor)) {
          this.gapFlor = 'Todas';
          changed = true;
        }
        if (this.gapColor !== 'Todos' && !(res?.colores || []).includes(this.gapColor)) {
          this.gapColor = 'Todos';
          changed = true;
        }
        this.brechasData.set(res);
        if (changed) this.cargarBrechas();
      });
  }

  ngOnInit(): void {
    this.setHorizonte(52, '52');
  }

  setHorizonte(h: number, m: '14' | '52' | 'custom'): void {
    this.horizonteActual.set(h);
    this.modo.set(m);
    this.loadBalance$.next({ horizonte: h });
  }

  cambiarRango(desde: string, hasta: string): void {
    this.semDesde.set(desde);
    const h = hasta >= desde ? hasta : desde;
    this.semHasta.set(h);
    this.loadBalance$.next({ horizonte: 52, semInicio: desde, semFin: h });
  }

  abrirBrechas(): void {
    this.tab.set('brechas');
    this.cargarBrechas();
  }

  setGranularidad(g: 'flor' | 'flor_color' | 'sku'): void {
    this.gapGran.set(g);
    this.cargarBrechas();
  }

  cargarBrechas(): void {
    this.loadBrechas$.next();
  }

  onTemplatesSelected(ev: Event): void {
    const inp = ev.target as HTMLInputElement;
    this.selectedFiles.set(inp.files ? Array.from(inp.files) : []);
  }

  isActualWeek(sem: string): boolean {
    const target = String(this.data()?.gobernanza?.semana_corte || '').trim();
    if (!target) return false;
    const norm = String(sem || '').trim();
    return norm === target || `S${norm}` === target;
  }

  procesarPlantillas(fileInput?: HTMLInputElement): void {
    const files = this.selectedFiles();
    if (!files.length) return;
    this.tplLoading.set(true);
    this.tplMsg.set('');
    this.api.procesarPlantillasM03(files).subscribe({
      next: res => {
        this.tplLoading.set(false);
        const list = (res.files || []).map(f => {
          const bin = atob(f.content_b64);
          const bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
          return {
            filename: f.filename,
            blob: new Blob([bytes], { type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' }),
          };
        });
        list.forEach((item, idx) => {
          setTimeout(() => {
            const url = URL.createObjectURL(item.blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = item.filename;
            a.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
          }, idx * 500);
        });
        this.selectedFiles.set([]);
        if (fileInput) fileInput.value = '';
        this.setHorizonte(this.data()?.horizonte ?? 52, this.modo());
        this.tplMsg.set(`${list.length} plantilla(s) descargadas · PER4 congelado automáticamente`);
      },
      error: () => { this.tplLoading.set(false); this.tplMsg.set('Error al procesar plantillas'); },
    });
  }

  exportCsv(): void {
    const d = this.data();
    if (!d) return;
    const header = toCsvRow(['Semana', 'Daisy', 'Cushion', 'Novelty', 'Oferta', 'Plan', 'Brecha', 'CoberturaPct']);
    const rows = (d.serie_semanal || []).map((s: any) => toCsvRow([
      s.semana, s.oferta_daisy || 0, s.oferta_cushion || 0, s.oferta_novelty || 0,
      s.oferta_total, s.plan_maestro, s.brecha, s.cobertura_pct,
    ]));
    downloadCsv([header, ...rows].join('\n'), `balance_sop_${d.horizonte}w.csv`, true);
  }

  exportMatrizCsv(): void {
    const rows = this.matrizFiltrada();
    if (!rows.length) return;
    const cols = ['Flor', 'Color', 'Variedad', ...this.semColsRaw(), 'Total'];
    const csv = [toCsvRow(cols), ...rows.map((r: any) => toCsvRow(cols.map(c => r[c] ?? '')))].join('\n');
    downloadCsv(csv, 'Matriz_Variedades_SOP.csv', true);
  }
}

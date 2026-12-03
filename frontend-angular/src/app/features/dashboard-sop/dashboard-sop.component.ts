import { Component, OnInit, computed, inject, signal } from '@angular/core';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { M01DashboardResponse } from '../../core/models/sop.model';
import { fmtDec1, fmtInt, fmtPct, fmtSignedInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';

@Component({
  selector: 'app-dashboard-sop',
  standalone: true,
  imports: [
    NgxEchartsDirective,
    KpiCardComponent,
    StatusBadgeComponent,
  ],
  template: `
    @if (data(); as d) {
      <!-- 4 Tarjetas KPI sin duplicación -->
      <div class="apex-kpi-grid">
        <app-kpi-card
          label="Oferta vs Demanda Plan"
          [value]="fmtInt(d.kpis.oferta_total)"
          [delta]="fmtInt(d.kpis.plan_maestro_total)"
          subtitle="tallos plan maestro"
          icon="✿"
          accent="#10b981"
          status="optimal" />
        <app-kpi-card
          label="Cumplimiento Plan S&amp;OP"
          [value]="fmtPct(d.kpis.cobertura_pct)"
          [delta]="fmtSignedInt(d.kpis.brecha_neta) + ' tallos'"
          subtitle="brecha neta"
          icon="⇄"
          accent="#14b8a6"
          [status]="d.kpis.brecha_neta >= 0 ? 'optimal' : 'critical'" />
        <app-kpi-card
          label="Ocupación en Suelo"
          [value]="fmtPct(d.kpis.ocupacion_camas.ocupacion_pct)"
          [delta]="fmtDec1(d.kpis.ocupacion_camas.camas_fisicas_ocupadas) + ' camas'"
          [subtitle]="'de ' + fmtInt(d.kpis.ocupacion_camas.capacidad_camas)"
          icon="▦"
          accent="#3b82f6"
          status="optimal" />
        <app-kpi-card
          label="Esquejes en Enraizamiento"
          [value]="fmtInt(d.kpis.enraizamiento_3w.esquejes)"
          [delta]="fmtDec1(d.kpis.enraizamiento_3w.camas) + ' camas'"
          subtitle="últimas 3 sem · sin sembrar"
          icon="◉"
          accent="#f59e0b"
          status="warning" />
      </div>

      <!-- Cinta Agroclimática Completa -->
      <div class="apex-card clima-strip">
        <div class="cl-item">
          <span class="cl-lbl">Estación</span>
          <strong>{{ d.clima.municipio_ciudad || 'Chía, Cundinamarca' }} ({{ d.clima.semana_iso }})</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">GDD Semanal</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.gdd_semanal) }} °C·d</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Radiación</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.radiacion_prom_mj) }} MJ/m²</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Lluvia / Humedad</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.lluvia_semanal_mm) }} mm · {{ fmtInt(d.clima.humedad_prom_pct) }}%</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Temp. Máx / Mín</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.temp_max_c ?? 22.8) }} °C / {{ fmtDec1(d.clima.temp_min_c ?? 7.8) }} °C</strong>
        </div>
        @if (d.per4_actual; as p4) {
          <div class="cl-item cl-per4" [title]="p4.ultimo_objetivo ? 'Último PER4 congelado: para ' + p4.ultimo_objetivo + ' se proyectaron ' + fmtInt(p4.ultimo_tallos) + ' tallos (corte ' + p4.ultimo_corte + ')' : ''">
            <span class="cl-lbl">PER4 Sem. Actual ({{ p4.semana_objetivo }})</span>
            <strong class="tabular-nums">
              @if (p4.tallos !== null && p4.tallos !== undefined) {
                {{ fmtInt(p4.tallos) }} tallos <small style="color: var(--apex-muted-fg); font-weight: 400;">(fijado en {{ p4.semana_corte }})</small>
              } @else {
                <span style="color: var(--apex-muted-fg); font-weight: 500;">Sin foto de hace 4 sem.</span>
              }
            </strong>
          </div>
        }
      </div>

        <!-- Grid asimétrico -->
        <div class="sop-split-grid">
          <!-- Columna Izquierda: Proyección S&OP Consolidada + Variance Pins + Footer -->
          <div class="apex-card consolidated-card">
            <div class="card-head-row">
              <div>
                <h3>Proyección S&amp;OP Consolidada</h3>
                <p>Desempeño semanal en 3 tramos vs Plan Maestro ({{ horizonte() }} semanas)</p>
              </div>
              <div class="apex-segmented">
                <button type="button" [class.active]="horizonte() === 14" (click)="cargar(14)">PER13 + Actual</button>
                <button type="button" [class.active]="horizonte() === 52" (click)="cargar(52)">52 Sem</button>
              </div>
            </div>

            <div echarts [options]="tramosChart()" [autoResize]="true" class="main-chart"></div>

            <div class="overview-footer">
              <div class="ov-stat">
                <span class="ov-lbl">PROMEDIO SEMANAL</span>
                <strong class="tabular-nums">{{ fmtInt(promedioSemanal()) }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANA PICO</span>
                <strong class="tabular-nums">{{ semanaPico() }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANA MÍNIMA</span>
                <strong class="tabular-nums">{{ semanaMinima() }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANAS ≥95% COB.</span>
                <strong class="tabular-nums pos">{{ semanasEnMeta() }}</strong>
              </div>
            </div>
          </div>

          <!-- Columna Derecha: Donut (Mix por Tipo) + Progress Goals (Corto Plazo W+1..W+4) -->
          <div class="side-stack">
            <div class="apex-card side-card">
              <div class="side-head">
                <h3>Balance y Mix por Tipo</h3>
                <p>Participación sobre oferta proyectada</p>
              </div>
              <div class="donut-wrap">
                <div echarts [options]="donutChart()" [autoResize]="true" class="donut-chart"></div>
                <div class="donut-legend">
                  @for (m of d.mix_flores; track m.tipo_flor) {
                    <div class="leg-row">
                      <div class="leg-top">
                        <span class="leg-left">
                          <i class="leg-dot" [style.background]="colorFlor(m.tipo_flor)"></i>
                          {{ m.tipo_flor }}
                        </span>
                      </div>
                      <div class="leg-sub tabular-nums">
                        <span>{{ (m.tallos / 1e6).toFixed(2) }}M</span>
                        <span class="leg-sep">·</span>
                        <span [class.pos]="(m.cumplimiento_pct || 0) >= 95" [class.neg]="(m.cumplimiento_pct || 0) < 95">
                          {{ fmtInt(m.cumplimiento_pct || 0) }}% plan
                        </span>
                      </div>
                    </div>
                  }
                </div>
              </div>
            </div>

            <div class="apex-card side-card">
              <div class="side-head">
                <h3>Cobertura Corto Plazo (W+1 a W+4)</h3>
                <p>Oferta vs Demanda por tipo de flor (4 semanas)</p>
              </div>
              <div class="goals-list">
                @for (r of d.cobertura_4w; track r.tipo_flor) {
                  <div class="goal-item">
                    <div class="goal-top">
                      <strong>{{ r.tipo_flor }}</strong>
                      <span class="tabular-nums" [class.neg]="r.brecha_tallos < 0" [class.pos]="r.brecha_tallos >= 0">
                        {{ fmtPct(r.cobertura_pct) }} · {{ fmtSignedInt(r.brecha_tallos) }}
                      </span>
                    </div>
                    <div class="dual-bars">
                      <div class="bar-row">
                        <span class="bar-lbl">Oferta</span>
                        <div class="goal-track">
                          <div class="goal-fill" [style.width.%]="barPct(r.oferta_tallos || 0, max4w())" [style.background]="colorFlor(r.tipo_flor)"></div>
                        </div>
                        <span class="bar-val tabular-nums">{{ fmtInt(r.oferta_tallos || 0) }}</span>
                      </div>
                      <div class="bar-row">
                        <span class="bar-lbl">Demanda</span>
                        <div class="goal-track">
                          <div class="goal-fill demand-fill" [style.width.%]="barPct(r.plan_tallos || 0, max4w())"></div>
                        </div>
                        <span class="bar-val tabular-nums">{{ fmtInt(r.plan_tallos || 0) }}</span>
                      </div>
                    </div>
                  </div>
                }
              </div>
            </div>
          </div>
        </div>
    } @else {
      <div class="apex-card loading-box">Cargando Dashboard Ejecutivo S&amp;OP...</div>
    }
  `,
  styles: [`
    :host {
      display: flex;
      flex-direction: column;
      flex: 1;
      min-height: 0;
    }
    .clima-strip {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 6px 14px;
      flex-wrap: wrap;
      margin-bottom: 8px;
    }
    .cl-item {
      display: flex;
      align-items: center;
      gap: 8px;
      font-size: 12px;
      .cl-lbl { font-size: 10.5px; color: var(--apex-muted-fg); text-transform: uppercase; font-weight: 600; }
    }

    .sop-split-grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) 400px;
      gap: 12px;
      align-items: stretch;
      flex: 1;
      @media (max-width: 1200px) {
        grid-template-columns: 1fr;
      }
    }

    .consolidated-card {
      padding: 14px 16px 12px;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .card-head-row {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      h3 { margin: 0; font-size: 14.5px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); }
    }
    .main-chart { width: 100%; flex: 1; min-height: 205px; }

    .overview-footer {
      margin-top: auto;
      padding-top: 8px;
      border-top: 1px solid var(--apex-border);
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
    }
    .ov-stat {
      display: flex;
      flex-direction: column;
      gap: 1px;
      .ov-lbl { font-size: 10px; font-weight: 600; color: var(--apex-muted-fg); letter-spacing: 0.04em; }
      strong { font-size: 15px; font-weight: 700; }
      .pos { color: var(--ibcs-optimal); }
    }

    .side-stack {
      display: flex;
      flex-direction: column;
      gap: 10px;
    }
    .side-card {
      padding: 12px 16px;
      flex: 1;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      gap: 10px;
    }
    .side-head {
      h3 { margin: 0; font-size: 14px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); }
    }

    .donut-wrap {
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      align-items: stretch;
      gap: 6px;
    }
    .donut-chart { width: 100%; flex: 1; min-height: 185px; }
    .donut-legend {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 8px;
      padding-top: 6px;
      border-top: 1px solid var(--apex-border);
    }
    .leg-row {
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      gap: 2px;
      font-size: 12px;
    }
    .leg-top {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
    }
    .leg-sub {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 4px;
      font-size: 10.5px;
      color: var(--apex-muted-fg);
      white-space: nowrap;
    }
    .leg-sep { opacity: 0.5; }
    .leg-left { display: inline-flex; align-items: center; gap: 8px; color: var(--apex-fg); font-weight: 500; }
    .leg-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex-shrink: 0; }

    .goals-list { flex: 1; display: flex; flex-direction: column; justify-content: space-evenly; gap: 8px; }
    .goal-item { display: flex; flex-direction: column; gap: 5px; }
    .goal-top { display: flex; justify-content: space-between; font-size: 12.5px; }
    .dual-bars { display: flex; flex-direction: column; gap: 4px; }
    .bar-row {
      display: grid;
      grid-template-columns: 54px 1fr 56px;
      align-items: center;
      gap: 8px;
    }
    .bar-lbl { font-size: 11px; color: var(--apex-muted-fg); }
    .bar-val { font-size: 11px; text-align: right; color: var(--apex-fg); }
    .goal-track {
      height: 8px;
      border-radius: 999px;
      background: var(--apex-muted);
      overflow: hidden;
    }
    .goal-fill { height: 100%; border-radius: 999px; }
    .demand-fill { background: var(--apex-muted-fg); opacity: 0.7; }
    .neg { color: var(--ibcs-critical); font-weight: 600; }
    .pos { color: var(--ibcs-optimal); font-weight: 600; }

    .matrix-bottom { margin-top: 12px; }
    .tab2-stack { display: flex; flex-direction: column; gap: 12px; }
    .card-title { margin: 0 0 10px; font-size: 15px; font-weight: 600; }
    .empty-msg { font-size: 13px; color: var(--apex-muted-fg); }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
  `]
})
export class DashboardSopComponent implements OnInit {
  private readonly api = inject(SopApiService);

  readonly horizonte = signal(52);
  readonly data = signal<M01DashboardResponse | null>(null);
  readonly donutColors = ['#10b981', '#a855f7', '#3b82f6', '#f59e0b'];

  colorFlor(flor: string): string {
    const f = flor.toLowerCase();
    if (f.includes('daisy')) return '#f59e0b';
    if (f.includes('cushion')) return this.api.darkMode() ? '#60a5fa' : '#1c2541';
    if (f.includes('novelty')) return '#f97316';
    return '#64748b';
  }

  readonly fmtInt = fmtInt;
  readonly fmtSignedInt = fmtSignedInt;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly max4w = computed(() => {
    const d = this.data();
    if (!d || !d.cobertura_4w.length) return 1;
    return Math.max(...d.cobertura_4w.map(r => Math.max(r.oferta_tallos || 0, r.plan_tallos || 0)), 1);
  });

  barPct(val: number, maxVal: number): number {
    return Math.min(100, Math.max(2, (val * 100) / (maxVal || 1)));
  }

  readonly sparkOferta = computed(() => {
    const d = this.data();
    return d ? d.serie_semanal.slice(0, 16).map(x => x.oferta_total) : [];
  });

  readonly sparkCobertura = computed(() => {
    const d = this.data();
    return d ? d.serie_semanal.slice(0, 16).map(x => x.cobertura_pct) : [];
  });

  readonly promedioSemanal = computed(() => {
    const d = this.data();
    if (!d || !d.serie_semanal.length) return 0;
    return d.kpis.oferta_total / d.serie_semanal.length;
  });

  readonly semanaPico = computed(() => {
    const d = this.data();
    if (!d || !d.serie_semanal.length) return '-';
    const p = d.serie_semanal.reduce((a, b) => (b.oferta_total > a.oferta_total ? b : a));
    return `${p.semana} (${Math.round(p.oferta_total / 1000)}k)`;
  });

  readonly semanaMinima = computed(() => {
    const d = this.data();
    if (!d || !d.serie_semanal.length) return '-';
    const m = d.serie_semanal.reduce((a, b) => (b.oferta_total < a.oferta_total ? b : a));
    return `${m.semana} (${Math.round(m.oferta_total / 1000)}k)`;
  });

  readonly semanasEnMeta = computed(() => {
    const d = this.data();
    if (!d || !d.serie_semanal.length) return '0 / 0';
    const ok = d.serie_semanal.filter(x => x.cobertura_pct >= 95).length;
    return `${ok} / ${d.serie_semanal.length}`;
  });

  readonly resumenEjecutivo = computed(() => {
    const d = this.data();
    if (!d) return '';
    const ofTxt = fmtInt(d.kpis.oferta_total);
    const plTxt = fmtInt(d.kpis.plan_maestro_total);
    const cobTxt = fmtPct(d.kpis.cobertura_pct);
    const ocTxt = fmtPct(d.kpis.ocupacion_camas.ocupacion_pct);
    const enrTxt = fmtInt(d.kpis.enraizamiento_3w.esquejes);
    const c4 = d.cobertura_4w.map(r => `${r.tipo_flor} (${fmtPct(r.cobertura_pct)})`).join(', ');
    return `La proyección de ${d.horizonte} semanas alcanza ${ofTxt} tallos frente a ${plTxt} del Plan Maestro (${cobTxt} de cobertura). La ocupación física en suelo es de ${ocTxt} con ${enrTxt} esquejes en enraizamiento sin sembrar. En corto plazo (W+1 a W+4): ${c4}.`;
  });

  readonly tramosChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    if (!d) return {};
    const s = d.serie_semanal;
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    const tipBg = dark ? '#181b20' : '#ffffff';
    const tipBorder = dark ? '#2b303a' : '#e2e8f0';
    const tipFg = dark ? '#f8fafc' : '#0f172a';
    const yrIdx = s.findIndex((x, i) => i > 0 && x.semana_num.slice(0, 4) !== s[i - 1].semana_num.slice(0, 4));
    const yrMark = yrIdx > 0 ? [{
      xAxis: yrIdx,
      label: { formatter: s[yrIdx].semana_num.slice(0, 4), color: axisClr, fontSize: 10.5, fontWeight: 700, position: 'insideEndTop' as const },
      lineStyle: { color: axisClr, type: 'dashed' as const, width: 1.5 },
    }] : [];
    const peakIndices = new Set<number>();
    const sortedByVal = s.map((x, i) => ({ v: x.oferta_total, i })).sort((a, b) => b.v - a.v);
    for (const item of sortedByVal) {
      if (Array.from(peakIndices).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIndices.add(item.i);
        if (peakIndices.size === 3) break;
      }
    }
    const minIdx = s.reduce((best, x, i) => (x.oferta_total < s[best].oferta_total ? i : best), 0);
    const maxVal = Math.max(...s.map(x => Math.max(x.oferta_total || 0, x.plan_maestro || 0)), 1);
    const yMax = Math.ceil((maxVal * 1.15) / 50000) * 50000;
    const isShort = s.length <= 16;
    return {
      tooltip: { show: false },
      legend: { top: 0, left: 0, data: ['0. En Ejecución', '1. Inventario en Suelo', '2. Enraizamiento', '3. Pedido MVA', 'Plan Maestro'], textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 52, right: 14, top: 38, bottom: 26 },
      xAxis: {
        type: 'category',
        data: s.map(x => 'S' + x.semana_num.slice(4)),
        axisLabel: { color: axisClr, fontSize: 8.5, interval: 0, rotate: 45 },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: { type: 'value', max: yMax, axisLabel: { color: axisClr, fontSize: 10 }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        { name: '0. En Ejecución', type: 'bar', stack: 'oferta', itemStyle: { color: '#38bdf8', borderRadius: [2, 2, 0, 0] }, data: s.map((x, i) => (i === 0 ? x.oferta_total : 0)), markLine: { symbol: 'none', silent: true, data: yrMark } },
        { name: '1. Inventario en Suelo', type: 'bar', stack: 'oferta', itemStyle: { color: '#10b981', borderRadius: [2, 2, 0, 0] }, data: s.map((x, i) => (i === 0 ? 0 : x.tramo_1_campo)) },
        { name: '2. Enraizamiento', type: 'bar', stack: 'oferta', itemStyle: { color: '#64748b', borderRadius: [2, 2, 0, 0] }, data: s.map((x, i) => (i === 0 ? 0 : x.tramo_2_pedidos)) },
        { name: '3. Pedido MVA', type: 'bar', stack: 'oferta', itemStyle: { color: '#3b82f6', borderRadius: [2, 2, 0, 0] }, data: s.map((x, i) => (i === 0 ? 0 : x.tramo_3_plan)) },
        {
          name: 'Plan Maestro',
          type: 'line',
          smooth: true,
          symbol: 'none',
          lineStyle: { color: dark ? '#f8fafc' : '#0f172a', width: 2, type: 'dashed' },
          data: s.map(x => x.plan_maestro),
        },
        {
          name: '_labels',
          type: 'line',
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIndices.has(p.dataIndex) || p.dataIndex === minIdx ? 5 : 0),
          itemStyle: { color: dark ? '#e2e8f0' : '#0f172a' },
          lineStyle: { width: 0, opacity: 0 },
          silent: true,
          z: 10,
          label: {
            show: true,
            position: 'top',
            distance: 6,
            fontSize: 10,
            fontWeight: 600,
            color: dark ? '#e2e8f0' : '#0f172a',
            formatter: (p: any) => {
              const v = Number(p.value || 0);
              if (peakIndices.has(p.dataIndex)) return `${Math.round(v / 1000)}k`;
              if (p.dataIndex === minIdx) return `Mín ${Math.round(v / 1000)}k`;
              return '';
            },
          },
          data: s.map(x => x.oferta_total),
        },
      ],
    };
  });

  readonly donutChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    if (!d || !d.mix_flores.length) return {};
    const totalM = (d.kpis.oferta_total / 1e6).toFixed(2) + 'M';
    const fg = dark ? '#f8fafc' : '#0f172a';
    const subClr = dark ? '#8b94a3' : '#64748b';
    return {
      tooltip: { show: false },
      series: [
        {
          type: 'pie',
          radius: ['0%', '46%'],
          center: ['50%', '50%'],
          silent: true,
          itemStyle: { color: 'transparent' },
          label: {
            show: true,
            position: 'center',
            formatter: `{val|${totalM}}\n{sub|Tallos}`,
            rich: {
              val: { fontSize: 16, fontWeight: 700, color: fg, lineHeight: 20 },
              sub: { fontSize: 10.5, color: subClr },
            },
          },
          data: [{ value: 1 }],
        },
        {
          type: 'pie',
          radius: ['48%', '76%'],
          center: ['50%', '50%'],
          padAngle: 2,
          avoidLabelOverlap: true,
          label: {
            show: true,
            position: 'outside',
            fontSize: 11.5,
            fontWeight: 700,
            color: fg,
            formatter: (p: any) => `${Number(p.percent || 0).toFixed(1).replace('.', ',')}%`,
          },
          labelLine: { show: true, length: 14, length2: 12 },
          data: d.mix_flores.map((m) => ({
            name: m.tipo_flor,
            value: m.tallos,
            itemStyle: { color: this.colorFlor(m.tipo_flor) },
          })),
        },
      ],
    };
  });

  ngOnInit(): void {
    this.cargar(52);
  }

  cargar(h: number): void {
    this.horizonte.set(h);
    this.api.getM01Dashboard(h).subscribe(res => this.data.set(res));
  }
}

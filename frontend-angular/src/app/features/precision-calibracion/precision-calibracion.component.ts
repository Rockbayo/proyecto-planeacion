import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { M02PrecisionResponse } from '../../core/models/sop.model';
import { fmtDec1, fmtInt, fmtPct } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { FileDropzoneComponent } from '../../shared/file-dropzone/file-dropzone.component';

@Component({
  selector: 'app-precision-calibracion',
  standalone: true,
  imports: [FormsModule, NgxEchartsDirective, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, FileDropzoneComponent],
  template: `
    <div class="apex-page-header">
      <div>
        <h1>Precisión &amp; Calibración ML</h1>
        <p>WAPE vigente por tipo de flor (meta IBCS &le; 18,0%), telemetría GDD, gobernanza Fase 4.0 e ingesta por cama (A/B)</p>
      </div>
      <app-status-badge label="Gobernanza SQLite SSOT · 2.000 pruebas" status="sealed" [dot]="true" />
    </div>

    @if (data(); as d) {
      <div class="apex-kpi-grid">
        <app-kpi-card
          label="Ritmo por Clima"
          [value]="fmtDec1(d.pulso_termico?.delta_dias_promedio ?? 0) + ' días'"
          [delta]="(d.pulso_termico?.delta_dias_promedio ?? 0) < -0.5 ? 'Adelantada' : ((d.pulso_termico?.delta_dias_promedio ?? 0) > 0.5 ? 'Atrasada' : 'En Tiempo')"
          [subtitle]="'Clima sem: ' + fmtDec1(d.clima.gdd_semanal) + ' GDD · ' + fmtDec1(d.clima['lluvia_semanal_mm'] || 0) + ' mm lluvia'"
          icon="☀"
          accent="#3b82f6"
          status="optimal" />
        <app-kpi-card
          label="Lotes Adelantados"
          [value]="fmtPct(d.pulso_termico?.pct_adelantados ?? 0)"
          [delta]="fmtInt(d.pulso_termico?.adelantados ?? 0) + ' lotes'"
          subtitle="Abren más de 1,5 días antes"
          icon="↗"
          accent="#10b981"
          status="optimal" />
        <app-kpi-card
          label="Lotes en Tiempo"
          [value]="fmtPct(d.pulso_termico?.pct_normales ?? 0)"
          [delta]="fmtInt(d.pulso_termico?.normales ?? 0) + ' lotes'"
          [subtitle]="'Atrasados: ' + fmtPct(d.pulso_termico?.pct_atrasados ?? 0) + ' (' + fmtInt(d.pulso_termico?.atrasados ?? 0) + ' lotes)'"
          icon="✓"
          accent="#a855f7"
          status="optimal" />
        <app-kpi-card
          label="Precisión Modelo Oficial"
          [value]="fmtPct(d.calibracion.global['wape_%'] || 0)"
          [delta]="'Bias ' + fmtDec1(d.calibracion.global['bias_%'] || 0) + '%'"
          [subtitle]="'α=' + d.calibracion.global.alpha + ' · ' + fmtInt(d.recepcion_diaria['total_registros'] || d.recepcion_diaria['registros'] || 0) + ' recep.'"
          icon="◎"
          accent="#f59e0b"
          [status]="(d.calibracion.global['wape_%'] || 0) <= d.meta_wape_pct ? 'optimal' : 'warning'" />
      </div>

      <div class="m02-mid-grid">
        <div class="apex-card">
          <h3 class="card-title">Parámetros Fenológicos y Pesos Vigentes (SQLite)</h3>
          <p class="card-sub">Configuración activa en gobernanza y ponderación exponencial (α)</p>
          <div class="apex-table-wrap">
            <table class="apex-table">
              <thead>
                <tr>
                  <th>Tipo / Ámbito</th>
                  <th class="num">Peso Reciente (α)</th>
                  <th class="num">Ciclos</th>
                  <th class="num">WAPE %</th>
                  <th class="num">Bias %</th>
                  <th>Estado</th>
                </tr>
              </thead>
              <tbody>
                @for (row of wapeRows(); track row.flor) {
                  <tr>
                    <td><strong>{{ row.flor }}</strong></td>
                    <td class="num">{{ fmtPct(row.ponderacion) }} (α={{ row.alpha }})</td>
                    <td class="num">{{ fmtInt(row.ciclos) }}</td>
                    <td class="num"><strong>{{ fmtPct(row.wape) }}</strong></td>
                    <td class="num">{{ fmtDec1(row.bias) }}%</td>
                    <td>
                      <app-status-badge
                        [label]="row.wape <= d.meta_wape_pct ? 'En Rango Óptimo' : 'Desviación Moderada'"
                        [status]="row.wape <= d.meta_wape_pct ? 'optimal' : 'warning'" />
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>

        <app-ibcs-chart-wrapper
          title="WAPE Vigente vs Meta S&amp;OP (18,0%)"
          subtitle="Comparativa contra el umbral de excelencia corporativa (18,0%)"
          [options]="wapeChart()"
          [height]="225" />
      </div>

      @if (inconsistencias().length > 0) {
        <div class="alert-inconsistencia">
          <div class="alert-text">
            <strong>⚠ Diferencia detectada en {{ inconsistencias()[0]['Semana'] }}:</strong>
            Recepción Diaria ({{ fmtInt(inconsistencias()[0]['Recepción Diaria (Real)']) }}) vs PER4 ({{ fmtInt(inconsistencias()[0]['PER 4 (Webflowers)']) }})
            · Dif: <strong>{{ fmtInt(inconsistencias()[0]['Diferencia (PER4 - Diaria)']) }}</strong> ({{ fmtDec1(inconsistencias()[0]['Desviación %']) }}%)
            @if (inconsistencias().length > 1) {
              <span> · +{{ inconsistencias().length - 1 }} semana(s)</span>
            }
          </div>
          <div class="alert-actions">
            <select class="apex-input" [(ngModel)]="semConciliar">
              @for (inc of inconsistencias(); track inc['Semana']) {
                <option [value]="inc['Semana']">{{ inc['Semana'] }}</option>
              }
            </select>
            <button type="button" class="apex-btn primary" (click)="conciliar()">Conciliar {{ semConciliar }} con Real</button>
          </div>
        </div>
      }

      @if (uploadMsg()) {
        <div class="strip-toast">
          <app-status-badge [label]="uploadMsg()" status="optimal" [dot]="true" />
        </div>
      }

      <div class="apex-card ingest-strip" [class.section-gap]="!uploadMsg()">
        <div class="strip-uploads">
          <app-file-dropzone
            [compact]="true"
            accept=".xls,.xlsx"
            title="Camas Piloto"
            subtitle=".xlsx / .xls"
            (fileSelected)="onUploadPiloto($event)" />
          <app-file-dropzone
            [compact]="true"
            accept=".xls,.xlsx,.csv"
            title="Cumplimiento PER4"
            subtitle=".xls / .xlsx / .csv"
            (fileSelected)="onUploadPer4($event)" />
          <app-file-dropzone
            [compact]="true"
            accept=".xls,.xlsx"
            title="Recepción Diaria"
            subtitle=".xls / .xlsx"
            (fileSelected)="onUpload($event)" />
        </div>
        <div class="strip-actions">
          <button type="button" class="apex-btn primary" [disabled]="calLoading()" (click)="calibrar()">
            {{ calLoading() ? 'Calibrando...' : 'Calibrar ML (400 iter.)' }}
          </button>
          <button type="button" class="apex-btn" [disabled]="calLoading()" (click)="restablecer()">Restablecer</button>
          <input type="text" class="apex-input" placeholder="Semana (ej. 202649)" [(ngModel)]="semConciliar" style="width: 104px;" />
          <button type="button" class="apex-btn" (click)="conciliar()">Conciliar</button>
        </div>
      </div>

      @if (yoyData(); as yoy) {
        <div class="apex-card yoy-card">
          <div class="yoy-head">
            <div>
              <h3 class="card-title">Comparativo Histórico entre Años ({{ yoy.anio_prev }} vs {{ yoy.anio_curr }})</h3>
              <p class="card-sub" style="margin-bottom: 0;">
                {{ yoy.anio_prev }}: <strong>{{ fmtInt(yoy.vol_prev) }}</strong> · {{ yoy.anio_curr }}: <strong>{{ fmtInt(yoy.vol_curr) }}</strong> tallos (ISO 1..{{ yoy.semanas.length }})
              </p>
            </div>
            <div class="yoy-tools">
              <app-status-badge
                [label]="(yoy.delta_pct >= 0 ? '+' : '') + fmtDec1(yoy.delta_pct) + '% YoY'"
                [status]="yoy.delta_pct >= 0 ? 'optimal' : 'warning'"
                [dot]="true" />
              <div class="apex-segmented">
                @for (fl of ['', 'Cushion', 'Daisy', 'Novelty']; track fl) {
                  <button type="button" [class.active]="florYoy() === fl" (click)="filtrarYoy(fl)">{{ fl || 'Todas' }}</button>
                }
              </div>
            </div>
          </div>
          <div echarts [options]="yoyChart()" [autoResize]="true" class="yoy-echarts"></div>
        </div>
      }
    } @else {
      <div class="apex-card loading-box">Cargando telemetría de precisión y calibración...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .m02-mid-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 12px;
      align-items: stretch;
      @media (max-width: 1100px) { grid-template-columns: 1fr; }
    }
    .card-title { margin: 0; font-size: 14.5px; font-weight: 600; }
    .card-sub { margin: 2px 0 10px; font-size: 12px; color: var(--apex-muted-fg); }
    .section-gap { margin-top: 12px; }
    .alert-inconsistencia {
      margin-top: 10px;
      padding: 8px 14px;
      border-radius: 8px;
      border: 1px solid rgba(245, 158, 11, 0.45);
      background: rgba(245, 158, 11, 0.12);
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      flex-wrap: wrap;
      font-size: 12.5px;
      color: var(--apex-fg);
    }
    .alert-actions { display: flex; align-items: center; gap: 8px; }
    .strip-toast { display: flex; justify-content: flex-end; margin: 8px 0 6px; }
    .ingest-strip {
      padding: 6px 12px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      flex-wrap: wrap;
      ::ng-deep .dropzone.compact { padding: 4px 10px; gap: 8px; }
      ::ng-deep .dz-icon { width: 24px; height: 24px; font-size: 11px; }
      ::ng-deep .dz-title { font-size: 12px; }
      ::ng-deep .dz-sub { font-size: 10.5px; }
    }
    .strip-uploads {
      display: grid;
      grid-template-columns: repeat(3, minmax(170px, 1fr));
      gap: 8px;
      flex: 1 1 560px;
    }
    .strip-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .apex-input {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 7px; padding: 6px 10px; font-size: 12px;
    }
    .apex-btn.primary { background: var(--apex-primary); color: #fff; border-color: var(--apex-primary); }
    .yoy-card {
      margin-top: 10px;
      padding: 10px 14px 8px;
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .yoy-echarts { flex: 1; min-height: 140px; width: 100%; }
    .yoy-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 4px; }
    .yoy-tools { display: flex; align-items: center; gap: 8px; }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
  `]
})
export class PrecisionCalibracionComponent implements OnInit {
  private readonly api = inject(SopApiService);
  readonly data = signal<M02PrecisionResponse | null>(null);
  readonly uploadMsg = signal('');
  readonly calLoading = signal(false);
  readonly florYoy = signal('');
  semConciliar = (() => {
    const d = new Date();
    d.setDate(d.getDate() - 7);
    const tmp = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    tmp.setUTCDate(tmp.getUTCDate() + 4 - (tmp.getUTCDay() || 7));
    const yearStart = new Date(Date.UTC(tmp.getUTCFullYear(), 0, 1));
    const weekNo = Math.ceil((((tmp.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
    return `${tmp.getUTCFullYear()}${String(weekNo).padStart(2, '0')}`;
  })();

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly inconsistencias = computed<any[]>(() => {
    const d: any = this.data();
    return d?.auditoria_consistencia?.inconsistencias || [];
  });

  readonly yoyData = computed<any>(() => {
    const d: any = this.data();
    const y = d?.comparativo_yoy;
    return y?.semanas?.length ? y : null;
  });

  readonly yoyChart = computed<EChartsOption>(() => {
    const y = this.yoyData();
    const dark = this.api.darkMode();
    if (!y) return {};
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    const curr: number[] = (y.serie_curr || []).map((v: any) => Number(v || 0));
    const prev: number[] = (y.serie_prev || []).map((v: any) => Number(v || 0));
    const peakIdx = new Set<number>();
    const sorted = curr.map((v, i) => ({ v, i })).sort((a, b) => b.v - a.v);
    for (const item of sorted) {
      if (Array.from(peakIdx).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIdx.add(item.i);
        if (peakIdx.size === 2) break;
      }
    }
    const maxVal = Math.max(...curr, ...prev, 1);
    const yMax = Math.ceil((maxVal * 1.18) / 100000) * 100000;
    return {
      tooltip: { show: false },
      legend: { top: 0, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 52, right: 20, top: 30, bottom: 20 },
      xAxis: { type: 'category', data: y.semanas, axisLabel: { color: axisClr, fontSize: 10, interval: 2 } },
      yAxis: { type: 'value', max: yMax, axisLabel: { color: axisClr, formatter: (v: number) => `${Math.round(v / 1000)}k` }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        { name: `Año ${y.anio_prev}`, type: 'line', smooth: 0.25, symbol: 'none', lineStyle: { color: dark ? '#60a5fa' : '#1c2541', width: 2 }, data: y.serie_prev },
        {
          name: `Año ${y.anio_curr}`,
          type: 'line',
          smooth: 0.25,
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIdx.has(p.dataIndex) ? 5 : 0),
          lineStyle: { color: '#f97316', width: 2.5 },
          areaStyle: { opacity: 0.12, color: '#f97316' },
          label: {
            show: true,
            position: 'top',
            distance: 5,
            fontSize: 9.5,
            fontWeight: 700,
            color: dark ? '#fbbf24' : '#b45309',
            formatter: (p: any) => (peakIdx.has(p.dataIndex) ? `${Math.round(Number(p.value || 0) / 1000)}k` : ''),
          },
          data: y.serie_curr,
        },
      ],
    };
  });

  readonly wapeRows = computed(() => {
    const d = this.data();
    if (!d) return [];
    const rows = Object.entries(d.calibracion.por_flor || {}).map(([flor, v]) => ({
      flor,
      alpha: v.alpha,
      ponderacion: v['ponderacion_%'],
      ciclos: v.num_ciclos,
      wape: v['wape_%'],
      bias: v['bias_%'],
    }));
    const g = d.calibracion.global;
    if (g) {
      rows.push({
        flor: 'Global',
        alpha: g.alpha,
        ponderacion: g['ponderacion_%'],
        ciclos: g.num_ciclos,
        wape: g['wape_%'],
        bias: g['bias_%'],
      });
    }
    return rows;
  });

  readonly wapeChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    const rows = this.wapeRows();
    if (!d || !rows.length) return {};
    const fg = dark ? '#f8fafc' : '#0f172a';
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    const tipBg = dark ? '#181b20' : '#ffffff';
    const tipBorder = dark ? '#2b303a' : '#e2e8f0';
    return {
      tooltip: { show: false },
      grid: { left: 46, right: 20, top: 24, bottom: 24 },
      xAxis: { type: 'category', data: rows.map(r => r.flor), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', max: 30, axisLabel: { color: axisClr, formatter: '{value}%' }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'WAPE %',
          type: 'bar',
          barWidth: 42,
          label: { show: true, position: 'top', distance: 6, formatter: (p: any) => `${fmtDec1(Number(p.value || 0))}%`, fontWeight: 700, color: fg },
          data: rows.map(r => ({
            value: Number((r.wape ?? 0).toFixed(1)),
            itemStyle: { color: (r.wape ?? 0) <= d.meta_wape_pct ? '#10b981' : '#f59e0b', borderRadius: [6, 6, 0, 0] },
          })),
          markLine: {
            symbol: 'none',
            label: { position: 'insideEndTop', distance: 4, formatter: `Meta ${fmtDec1(d.meta_wape_pct)}%`, color: '#ef4444', fontWeight: 700 },
            lineStyle: { color: '#ef4444', type: 'dashed', width: 2 },
            data: [{ yAxis: d.meta_wape_pct }],
          },
        },
      ],
    };
  });

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    this.api.getM02Precision(this.florYoy() || undefined).subscribe((res: any) => {
      this.data.set(res);
      const incs = res?.auditoria_consistencia?.inconsistencias || [];
      if (incs.length && !incs.some((x: any) => x.Semana === this.semConciliar)) {
        this.semConciliar = incs[0].Semana;
      }
    });
  }

  filtrarYoy(flor: string): void {
    this.florYoy.set(flor);
    this.cargar();
  }

  onUploadPiloto(file: File): void {
    this.uploadMsg.set('Integrando Camas Piloto ' + file.name + '...');
    this.api.uploadCamasPiloto(file).subscribe({
      next: res => {
        this.uploadMsg.set(res.mensaje || `Camas Piloto integradas: ${res.archivo}`);
        this.api.getM02Precision().subscribe(r => this.data.set(r));
      },
      error: () => this.uploadMsg.set('Error al procesar Camas Piloto'),
    });
  }

  onUploadPer4(file: File): void {
    this.uploadMsg.set('Procesando PER4 ' + file.name + '...');
    this.api.uploadPer4Cumplimiento(file).subscribe({
      next: res => {
        this.uploadMsg.set(`PER4 integrado (${res.semana}): +${res.nuevos} registros (histórico: ${res.total_historico})`);
        this.api.getM02Precision().subscribe(r => this.data.set(r));
      },
      error: () => this.uploadMsg.set('Error al procesar archivo PER4'),
    });
  }

  onUpload(file: File): void {
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadRecepcionDiaria(file).subscribe({
      next: res => {
        this.uploadMsg.set(`Ingesta completada: ${res.archivo}`);
        this.api.getM02Precision().subscribe(r => this.data.set(r));
      },
      error: () => this.uploadMsg.set('Error al procesar archivo Excel'),
    });
  }

  calibrar(): void {
    this.calLoading.set(true);
    this.uploadMsg.set('Ejecutando calibración ML (2,000 iteraciones Walk-Forward)...');
    this.api.calibrarMl(2000).subscribe({
      next: () => {
        this.calLoading.set(false);
        this.uploadMsg.set('Calibración ML guardada en SQLite');
        this.api.getM02Precision().subscribe(r => this.data.set(r));
      },
      error: () => {
        this.calLoading.set(false);
        this.uploadMsg.set('Error en calibración ML');
      },
    });
  }

  restablecer(): void {
    this.calLoading.set(true);
    this.api.restablecerMl().subscribe({
      next: () => {
        this.calLoading.set(false);
        this.uploadMsg.set('Parámetros estándar restablecidos');
        this.api.getM02Precision().subscribe(r => this.data.set(r));
      },
      error: () => this.calLoading.set(false),
    });
  }

  conciliar(): void {
    if (!this.semConciliar.trim()) return;
    this.uploadMsg.set(`Conciliando ${this.semConciliar}...`);
    this.api.conciliarSemanaRecepcion(this.semConciliar.trim()).subscribe({
      next: () => {
        this.uploadMsg.set(`Semana ${this.semConciliar} conciliada con Recepción Diaria`);
        this.cargar();
      },
      error: () => this.uploadMsg.set('No se pudo conciliar la semana indicada'),
    });
  }
}

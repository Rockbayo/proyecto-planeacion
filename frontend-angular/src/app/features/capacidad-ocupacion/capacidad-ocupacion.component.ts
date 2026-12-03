import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { Subject, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { CapacidadOcupacionResponse } from '../../core/models/sop.model';
import { fmtDec1, fmtInt, fmtPct } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { FileDropzoneComponent } from '../../shared/file-dropzone/file-dropzone.component';

@Component({
  selector: 'app-capacidad-ocupacion',
  standalone: true,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, FileDropzoneComponent],
  template: `

    @if (data(); as d) {
      <div class="apex-kpi-grid">
        <app-kpi-card
          label="Área Productiva & Capacidad"
          [value]="fmtInt(d.area_resumen?.area_total_m2 || 0) + ' m²'"
          [delta]="fmtInt(d.ocupacion_fisica.capacidad_camas) + ' camas totales'"
          [subtitle]="fmtInt(d.area_resumen?.camas_libres_hoy || 0) + ' camas · ' + fmtInt(d.area_resumen?.area_libre_m2 || 0) + ' m² libres'"
          icon="◫"
          accent="#3b82f6"
          status="optimal" />
        <app-kpi-card
          label="Ocupación Actual en Suelo"
          [value]="fmtDec1(d.ocupacion_fisica.camas_fisicas_ocupadas) + ' / ' + fmtInt(d.ocupacion_fisica.capacidad_camas)"
          [delta]="fmtPct(d.ocupacion_fisica.ocupacion_pct)"
          subtitle="camas ocupadas"
          icon="▦"
          accent="#10b981"
          status="optimal" />
        <app-kpi-card
          label="Lotes en Producción"
          [value]="fmtInt(d.ocupacion_fisica.total_lotes)"
          [delta]="fmtInt(d.ocupacion_fisica.camas_compartidas) + ' compartidas'"
          subtitle="cama compartida = 1,0"
          icon="✿"
          accent="#a855f7"
          status="optimal" />
        <app-kpi-card
          label="Rotación y Ciclos"
          [value]="fmtDec1(d.rotacion?.ciclos_anuales ?? 3.5) + ' ciclos/año'"
          [delta]="'Meta: ' + fmtInt(d.rotacion?.meta_tallos_m2 ?? 265) + ' t/m²'"
          subtitle="Duración media: ~14,9 sem / ciclo"
          icon="↻"
          accent="#f59e0b"
          status="optimal" />
      </div>

      <div class="subtabs-bar">
        <button type="button" [class.active]="tab() === 'resumen'" (click)="tab.set('resumen')">Ocupación 52 Semanas &amp; Bloques</button>
        <button type="button" [class.active]="tab() === 'catalogo'" (click)="tab.set('catalogo')">Catálogo Maestro (A/B)</button>
        <button type="button" [class.active]="tab() === 'siembra'" (click)="abrirTabSiembra()">Siembra Actual &amp; Cédulas</button>
      </div>

      @if (tab() === 'resumen') {
        <div class="resumen-flex">
          <div class="apex-grid-2">
            <app-ibcs-chart-wrapper
              title="Ocupación Semanal Proyectada (52 Semanas)"
              subtitle="Camas ocupadas vs techo operativo vigente"
              [options]="ocupacion52Chart()"
              [height]="265" />

            <app-ibcs-chart-wrapper
              title="Ocupación Actual vs. Disponible por Bloque"
              subtitle="Camas ocupadas hoy frente a camas libres operativas (1.120 comerciales)"
              [options]="bloquesChart()"
              [height]="265" />
          </div>

          <div class="apex-card censo-card">
            <h3 class="card-title" style="margin-bottom: 8px;">Censo Real por Bloque</h3>
            <div class="apex-table-wrap censo-scroll">
              <table class="apex-table censo-table">
                <thead>
                  <tr>
                    <th>Bloque</th><th>Uso</th><th class="num">Naves</th><th class="num">Capacidad</th>
                    <th class="num">Ocupadas Hoy</th><th class="num">Libres Hoy</th><th class="num">Ocupación %</th>
                    <th class="num">Lotes</th><th class="num">Compartidas</th><th class="num">Área Prod. m²</th>
                  </tr>
                </thead>
                <tbody>
                  @for (b of d.censo_bloques; track b['Bloque']) {
                    <tr>
                      <td><strong>Bloque {{ b['Bloque'] }}</strong></td>
                      <td class="apex-meta-cell">{{ b['Uso'] }}</td>
                      <td class="num">{{ fmtInt(b['Naves']) }}</td>
                      <td class="num">{{ fmtInt(b['Camas_Capacidad']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Camas_Ocupadas_Hoy'])">{{ fmtDec1(b['Camas_Ocupadas_Hoy']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Camas_Libres_Hoy'])">{{ fmtDec1(b['Camas_Libres_Hoy']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Ocupacion_%'])"><strong>{{ fmtPct(b['Ocupacion_%']) }}</strong></td>
                      <td class="num" [class.apex-zero]="!(b['Lotes_Sembrados'])">{{ fmtInt(b['Lotes_Sembrados']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Camas_Compartidas'])">{{ fmtInt(b['Camas_Compartidas']) }}</td>
                      <td class="num">{{ fmtInt(b['Area_Productiva_m2']) }}</td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                    <td><strong>Total Comercial</strong></td>
                    <td>Comercial</td>
                    <td class="num">{{ fmtInt(censoTotales().naves) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().capacidad) }}</td>
                    <td class="num">{{ fmtDec1(censoTotales().ocupadas) }}</td>
                    <td class="num">{{ fmtDec1(censoTotales().libres) }}</td>
                    <td class="num"><strong>{{ fmtPct(censoTotales().ocupacionPct) }}</strong></td>
                    <td class="num">{{ fmtInt(censoTotales().lotes) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().compartidas) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().areaM2) }}</td>
                  </tr>
                </tfoot>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'catalogo') {
        <div class="apex-card catalogo-card">
          <div class="cat-head">
            <div>
              <h3 class="card-title">Catálogo Maestro de Naves y Camas (A/B)</h3>
              <p class="card-sub">Mostrando {{ catalogoFiltrado().length }} de {{ fmtInt(d.total_catalogo) }} registros certificados</p>
            </div>
            <div class="head-tools">
              <div class="apex-segmented">
                <button type="button" [class.active]="bloqueFiltro() === ''" (click)="filtrarBloque('')">Todos</button>
                @for (b of d.resumen_maestro.por_bloque; track b['Bloque']) {
                  <button type="button" [class.active]="bloqueFiltro() === b['Bloque']" (click)="filtrarBloque(b['Bloque'])">
                    B{{ b['Bloque'] }}
                  </button>
                }
              </div>
              <input class="apex-input" style="width: 78px;" placeholder="Nave (ej. 1)" [(ngModel)]="naveBajaInput" />
              <button type="button" class="apex-btn" [disabled]="!bloqueFiltro() || !naveBajaInput.trim()" (click)="darBajaNave()">Baja Nave</button>
              <button type="button" class="apex-btn" (click)="exportCsv()">Exportar CSV</button>
            </div>
          </div>

          <div class="apex-table-wrap catalogo-scroll">
            <table class="apex-table">
              <thead>
                <tr><th>Bloque</th><th>Nave</th><th>Cama</th><th>Lado</th><th class="num">Área m²</th><th>Semana Baja</th><th>Estado</th><th>Acción</th></tr>
              </thead>
              <tbody>
                @for (c of catalogoFiltrado(); track c['ID']) {
                  <tr>
                    <td>{{ c['Bloque'] }}</td>
                    <td>{{ c['Nave'] }}</td>
                    <td><strong>{{ c['Cama_ID'] }}</strong></td>
                    <td>{{ c['Lado'] }}</td>
                    <td class="num">{{ fmtDec1(c['Area_m2']) }}</td>
                    <td>{{ c['Semana_Baja'] || '-' }}</td>
                    <td>
                      <app-status-badge
                        [label]="c['Activa'] === 1 ? 'ACTIVA' : 'BAJA'"
                        [status]="c['Activa'] === 1 ? 'optimal' : 'critical'" />
                    </td>
                    <td>
                      <button type="button" class="mini-btn" (click)="toggleCama(c)">
                        {{ c['Activa'] === 1 ? 'Marcar Baja' : 'Reactivar' }}
                      </button>
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      } @else {
        <div class="siembra-stack">
          <div class="siembra-top-grid">
            <div class="apex-card" style="padding: 12px 16px;">
              <div class="cat-head" style="margin-bottom: 8px;">
                <div>
                  <h3 class="card-title">Procesar e Integrar Siembra Actual (.xlsx)</h3>
                  <p class="card-sub" style="margin-bottom: 0;">Actualiza el censo en SQLite SSOT mediante el servicio oficial</p>
                </div>
                @if (uploadMsg()) {
                  <app-status-badge [label]="uploadMsg()" status="optimal" [dot]="true" />
                }
              </div>
              <app-file-dropzone [compact]="true" title="Cargar archivo Siembra Actual" subtitle="Archivo Excel (.xlsx / .xls) con inventario vivo por cama" (fileSelected)="onUploadSiembra($event)" />
            </div>

            <div class="apex-card siembra-info-card">
              <div class="cat-head" style="margin-bottom: 8px;">
                <h3 class="card-title">Estado del Plano de Siembra</h3>
                <app-status-badge label="SSOT Activo" status="optimal" [dot]="true" />
              </div>
              <div class="info-rows">
                <div class="info-row">
                  <span>Última carga de archivo</span>
                  <strong>{{ cedulasData()?.ultima_carga_fecha || '-' }}</strong>
                </div>
                <div class="info-row">
                  <span>Archivo origen</span>
                  <strong>{{ cedulasData()?.ultima_carga_archivo || '-' }}</strong>
                </div>
                <div class="info-row">
                  <span>Última fecha de siembra</span>
                  <strong class="accent-ok">{{ cedulasData()?.ultima_fecha_siembra || '-' }}</strong>
                </div>
                <div class="info-row">
                  <span>Registros en inventario vivo</span>
                  <strong>{{ fmtInt(cedulasData()?.total_inventario || 0) }} lotes</strong>
                </div>
              </div>
            </div>
          </div>

          <div class="apex-card cedulas-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <div>
                <h3 class="card-title">Emisión de Cédulas de Cama (100×55 mm)</h3>
                <p class="card-sub">Rollo térmico 203 DPI · {{ fmtInt(cedulasTotales().lotes) }} lotes filtrados · {{ fmtInt(cedulasTotales().plantas) }} plantas</p>
              </div>
              <div class="head-tools">
                <button type="button" class="apex-btn" [disabled]="!(cedulasData()?.total)" (click)="exportCedulasCsv()">Exportar CSV</button>
                <button
                  type="button"
                  class="apex-btn primary"
                  [disabled]="!(cedulasData()?.total)"
                  (click)="abrirVisorCedulas()">
                  Vista Previa / Imprimir ({{ fmtInt(cedulasData()?.total || 0) }})
                </button>
              </div>
            </div>

            <div class="head-tools" style="flex-wrap: wrap; margin-bottom: 10px; gap: 6px;">
              <input
                type="date"
                class="apex-input"
                title="Fecha siembra desde"
                [ngModel]="cedFechaDesde()"
                (ngModelChange)="cedFechaDesde.set($event); cargarCedulas()" />
              <input
                type="date"
                class="apex-input"
                title="Fecha siembra hasta"
                [ngModel]="cedFechaHasta()"
                (ngModelChange)="cedFechaHasta.set($event); cargarCedulas()" />
              <button type="button" class="apex-btn" (click)="usarUltimaSiembra()">Última Siembra (7d)</button>
              <button type="button" class="apex-btn" (click)="limpiarFiltrosCedulas()">Ver Todos</button>
              <select class="apex-select" [ngModel]="cedBloque()" (ngModelChange)="cedBloque.set($event); cargarCedulas()">
                <option value="">Todos los bloques</option>
                @for (b of cedulasData()?.bloques || []; track b) {
                  <option [value]="b">Bloque {{ b }}</option>
                }
              </select>
              <select class="apex-select" [ngModel]="cedVariedad()" (ngModelChange)="cedVariedad.set($event); cargarCedulas()">
                <option value="">Todas las variedades</option>
                @for (v of cedulasData()?.variedades || []; track v) {
                  <option [value]="v">{{ v }}</option>
                }
              </select>
              <input
                type="text"
                class="apex-input"
                placeholder="Buscar cama o código..."
                [ngModel]="cedQ()"
                (ngModelChange)="cedQ.set($event); cargarCedulas()" />
            </div>

            @if (cedulasData(); as cd) {
              <div class="apex-table-wrap cedulas-scroll">
                <table class="apex-table censo-table">
                  <thead>
                    <tr>
                      <th>Código</th><th>Variedad</th><th>Flor</th><th>Color</th><th>Temporada</th><th>Siembra</th><th>Corte Luz</th><th>Pico Est.</th><th>Arranque</th><th class="num">Plantas</th>
                    </tr>
                  </thead>
                  <tbody>
                    @for (c of cd.cedulas; track c['id']) {
                      <tr>
                        <td><strong>{{ c['concat'] }}</strong></td>
                        <td><strong>{{ c['variedad'] }}</strong></td>
                        <td>{{ c['flor'] }}</td>
                        <td>{{ c['color'] }}</td>
                        <td>{{ c['temporada'] || '-' }}</td>
                        <td>{{ c['fecha_siembra_str'] || c['semana_siembra_str'] }}</td>
                        <td>{{ c['corte_luz_str'] || '-' }}</td>
                        <td><strong>{{ c['semana_pico_str'] }}</strong></td>
                        <td>{{ c['arranque_str'] || '-' }}</td>
                        <td class="num">{{ fmtInt(c['plantas']) }}</td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr style="border-top: 2px solid var(--apex-border); background: var(--apex-muted); font-weight: 700;">
                      <td><strong>Total Filtrado</strong></td>
                      <td colspan="8">{{ fmtInt(cedulasTotales().lotes) }} lotes</td>
                      <td class="num"><strong>{{ fmtInt(cedulasTotales().plantas) }}</strong></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            } @else {
              <p class="card-sub">Cargando inventario vivo para cédulas...</p>
            }
          </div>
        </div>

        @if (visorAbierto()) {
          <div class="pdf-modal-backdrop" (click)="cerrarVisor()">
            <div class="pdf-modal" (click)="$event.stopPropagation()">
              <div class="pdf-modal-head">
                <div>
                  <h3 class="card-title">Visor de Cédulas de Cama (100×55 mm)</h3>
                  <p class="card-sub" style="margin: 0;">{{ fmtInt(cedulasData()?.total || 0) }} etiquetas listas para impresión en rollo térmico (203 DPI)</p>
                </div>
                <div class="head-tools">
                  <button type="button" class="apex-btn primary" (click)="imprimirVisor()">Imprimir</button>
                  <button type="button" class="apex-btn" [disabled]="pdfLoading()" (click)="descargarDesdeVisor()">
                    {{ pdfLoading() ? 'Generando PDF...' : 'Descargar PDF' }}
                  </button>
                  <button type="button" class="apex-btn" (click)="cerrarVisor()">Cerrar</button>
                </div>
              </div>
              <div class="cedulas-grid-preview">
                @for (c of cedulasData()?.cedulas || []; track c['id']) {
                  <div class="ced-card-wrap" [innerHTML]="safeHtml(c['html_card'])"></div>
                }
              </div>
            </div>
          </div>
        }
      }
    } @else {
      <div class="apex-card loading-box">Cargando capacidad y maestro de camas...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .subtabs-bar {
      display: flex; gap: 20px; border-bottom: 1px solid var(--apex-border); margin-bottom: 14px;
      button {
        background: transparent; border: 0; border-bottom: 2px solid transparent; padding: 4px 2px 8px;
        font-size: 13px; font-weight: 600; color: var(--apex-muted-fg); cursor: pointer;
        &.active { color: var(--apex-fg); border-bottom-color: var(--apex-primary); }
      }
    }
    .card-title { margin: 0; font-size: 14.5px; font-weight: 600; }
    .card-sub { margin: 2px 0 12px; font-size: 12px; color: var(--apex-muted-fg); }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 10px; }
    .head-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .mini-btn {
      padding: 3px 8px; font-size: 11px; font-weight: 600; border-radius: 6px;
      border: 1px solid var(--apex-border); background: var(--apex-muted); color: var(--apex-fg); cursor: pointer;
      &:hover { border-color: var(--apex-primary); }
    }
    .resumen-flex {
      display: flex;
      flex-direction: column;
      gap: 12px;
      flex: 1;
      min-height: 0;
    }
    .section-gap { margin-top: 10px; }
    .censo-card {
      padding: 12px 16px;
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
    }
    .censo-table th, .censo-table td { padding: 8px 10px; font-size: 12px; }
    .censo-scroll { flex: 1; min-height: 0; overflow-y: auto; }
    .loading-box { text-align: center; color: var(--apex-muted-fg); padding: 48px; }
    .catalogo-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
    .catalogo-scroll {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      overflow-x: auto;
      thead th {
        position: sticky;
        top: 0;
        background: var(--apex-card);
        z-index: 2;
      }
    }
    .siembra-stack { display: flex; flex-direction: column; gap: 12px; flex: 1; min-height: 0; }
    .siembra-top-grid {
      display: grid;
      grid-template-columns: 0.85fr 1.15fr;
      gap: 12px;
      align-items: stretch;
    }
    .siembra-info-card { padding: 12px 16px; display: flex; flex-direction: column; justify-content: space-between; }
    .info-rows { display: grid; grid-template-columns: 1fr 1fr; gap: 8px 16px; }
    .info-row {
      display: flex; flex-direction: column; gap: 2px;
      span { font-size: 11px; color: var(--apex-muted-fg); }
      strong { font-size: 12.5px; color: var(--apex-fg); }
      strong.accent-ok { color: var(--ibcs-optimal); }
    }
    .cedulas-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
    .cedulas-scroll {
      flex: 1;
      min-height: 180px;
      overflow-y: auto;
      thead th {
        position: sticky;
        top: 0;
        background: var(--apex-card);
        z-index: 2;
      }
    }
    .apex-select, .apex-input {
      background: var(--apex-muted);
      border: 1px solid var(--apex-border);
      color: var(--apex-fg);
      border-radius: 7px;
      padding: 6px 10px;
      font-size: 12px;
    }
    .apex-btn.primary {
      background: var(--apex-primary);
      color: #ffffff;
      border-color: var(--apex-primary);
      &:disabled { opacity: 0.5; cursor: not-allowed; }
    }
    .pdf-modal-backdrop {
      position: fixed; inset: 0; background: rgba(0, 0, 0, 0.72);
      display: grid; place-items: center; z-index: 90; padding: 24px;
    }
    .pdf-modal {
      width: min(980px, 92vw); height: min(860px, 90vh);
      background: var(--apex-card); border: 1px solid var(--apex-border);
      border-radius: 12px; padding: 14px 16px;
      display: flex; flex-direction: column; gap: 10px;
    }
    .pdf-modal-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .cedulas-grid-preview {
      flex: 1; overflow-y: auto; display: grid;
      grid-template-columns: repeat(auto-fill, minmax(380px, 1fr));
      gap: 10px; padding: 6px; background: var(--apex-muted); border-radius: 8px;
      align-content: start;
    }
    .ced-card {
      background: #ffffff; color: #0f172a; border: 1.5px solid #cbd5e1; border-radius: 6px;
      padding: 8px 10px; display: flex; flex-direction: column; gap: 4px; font-size: 11px;
    }
    .ced-head { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #e2e8f0; padding-bottom: 3px; }
    .ced-head strong { font-size: 13px; letter-spacing: 0.02em; }
    .ced-var { font-size: 12px; font-weight: 700; color: #0f172a; small { font-weight: 500; color: #475569; } }
    .ced-meta { display: flex; justify-content: space-between; color: #334155; }
    .ced-hitos { display: grid; grid-template-columns: repeat(4, 1fr); gap: 4px; font-size: 10px; background: #f8fafc; padding: 4px 6px; border-radius: 4px; color: #334155; }
  `]
})
export class CapacidadOcupacionComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly sanitizer = inject(DomSanitizer);
  readonly data = signal<CapacidadOcupacionResponse | null>(null);
  readonly bloqueFiltro = signal('');
  readonly tab = signal<'resumen' | 'catalogo' | 'siembra'>('resumen');
  readonly uploadMsg = signal('');
  readonly cedulasData = signal<any | null>(null);
  readonly cedBloque = signal('');
  readonly cedVariedad = signal('');
  readonly cedQ = signal('');
  readonly cedFechaDesde = signal('');
  readonly cedFechaHasta = signal('');
  readonly cedInitDefault = signal(false);
  readonly pdfLoading = signal(false);
  readonly visorAbierto = signal(false);

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly censoTotales = computed(() => {
    const rows = (this.data()?.censo_bloques || []).filter(r => r['Uso'] === 'Comercial');
    const naves = rows.reduce((s, r) => s + Number(r['Naves'] ?? 0), 0);
    const capacidad = rows.reduce((s, r) => s + Number(r['Camas_Capacidad'] ?? 0), 0);
    const ocupadas = rows.reduce((s, r) => s + Number(r['Camas_Ocupadas_Hoy'] ?? 0), 0);
    const libres = rows.reduce((s, r) => s + Number(r['Camas_Libres_Hoy'] ?? 0), 0);
    const lotes = rows.reduce((s, r) => s + Number(r['Lotes_Sembrados'] ?? 0), 0);
    const compartidas = rows.reduce((s, r) => s + Number(r['Camas_Compartidas'] ?? 0), 0);
    const areaM2 = rows.reduce((s, r) => s + Number(r['Area_Productiva_m2'] ?? 0), 0);
    return {
      naves,
      capacidad,
      ocupadas,
      libres,
      ocupacionPct: capacidad > 0 ? (ocupadas / capacidad) * 100 : 0,
      lotes,
      compartidas,
      areaM2,
    };
  });

  readonly ocupacion52Chart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    if (!d?.ocupacion_52w?.length) return {};
    const rows = d.ocupacion_52w;
    const techoAct = d.resumen_maestro.total_activas || 1168;
    const techoPost = d.resumen_maestro.post_transicion || 1120;
    const minVal = Math.min(...rows.map(r => Number(r['Camas_Ocupadas'] ?? 0)));
    const maxBruta = Math.max(...rows.map(r => Number(r['Camas_Plan_Original'] ?? r['Camas_Ocupadas'] ?? 0)));
    const yMin = Math.max(0, Math.floor((minVal - 60) / 50) * 50);
    const yMax = Math.ceil((Math.max(maxBruta, techoPost) + 80) / 50) * 50;
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    const frenos = rows.map((r, i) => ({ r, i })).filter(x => Number(x.r['Camas_Frenadas'] ?? 0) > 0);
    const totalFrenado = frenos.reduce((s, x) => s + Number(x.r['Camas_Frenadas'] ?? 0), 0);
    const picoIdx = frenos.length
      ? frenos.reduce((best, x) => Number(x.r['Camas_Plan_Original'] ?? 0) > Number(best.r['Camas_Plan_Original'] ?? 0) ? x : best, frenos[0]).i
      : -1;
    const minIdx = rows.reduce((best, r, i) => Number(r['Camas_Ocupadas'] ?? 0) < Number(rows[best]['Camas_Ocupadas'] ?? 0) ? i : best, 0);

    return {
      tooltip: { show: false },
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 48, right: 20, top: 42, bottom: 26 },
      xAxis: { type: 'category', data: rows.map(r => r['Semana_Label']), axisLabel: { color: axisClr, fontSize: 9.5, interval: 3 } },
      yAxis: { type: 'value', min: yMin, max: yMax, axisLabel: { color: axisClr }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'Camas Ocupadas (Con Freno)', type: 'line', smooth: 0.3, symbol: 'circle', symbolSize: (v: any, p: any) => (p.dataIndex === minIdx ? 6 : 0),
          lineStyle: { color: dark ? '#60a5fa' : '#1c2541', width: 2.5 }, areaStyle: { opacity: 0.14, color: dark ? '#60a5fa' : '#1c2541' },
          label: {
            show: true,
            position: 'top',
            distance: 6,
            fontSize: 10,
            fontWeight: 700,
            color: dark ? '#e2e8f0' : '#0f172a',
            formatter: (p: any) => (p.dataIndex === minIdx ? `Mín: ${fmtInt(p.value)}` : ''),
          },
          data: rows.map(r => Math.round(Number(r['Camas_Ocupadas'] ?? 0))),
        },
        {
          name: 'Demanda Bruta (Sin Freno)', type: 'line', smooth: 0.3, symbol: 'circle', symbolSize: (v: any, p: any) => (p.dataIndex === picoIdx ? 6 : 0),
          lineStyle: { color: '#94a3b8', width: 1.5, type: 'dotted' },
          itemStyle: { color: '#f59e0b' },
          label: {
            show: true,
            position: 'top',
            distance: 6,
            fontSize: 10,
            fontWeight: 700,
            color: '#f59e0b',
            formatter: (p: any) => (p.dataIndex === picoIdx && totalFrenado > 0 ? `Freno: -${fmtDec1(totalFrenado)} camas` : ''),
          },
          data: rows.map(r => Math.round(Number(r['Camas_Plan_Original'] ?? r['Camas_Ocupadas'] ?? 0))),
        },
        { name: 'Techo Operativo', type: 'line', symbol: 'none', lineStyle: { color: '#f59e0b', width: 2, type: 'dashed' }, data: rows.map(r => (Number(String(r['Semana']).replace('S', '')) >= 202648 ? techoPost : techoAct)) },
      ],
    };
  });

  readonly bloquesChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    if (!d) return {};
    const rows = (d.censo_bloques || []).filter(r => r['Uso'] === 'Comercial');
    const axisClr = dark ? '#8b94a3' : '#475569';
    const gridClr = dark ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.08)';
    return {
      tooltip: { show: false },
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 48, right: 20, top: 34, bottom: 26 },
      xAxis: { type: 'category', data: rows.map(r => 'Bloque ' + r['Bloque']), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', axisLabel: { color: axisClr }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'Ocupadas Hoy', type: 'bar', stack: 'cap', itemStyle: { color: dark ? '#3b82f6' : '#1c2541' },
          label: { show: true, position: 'inside', fontSize: 10, fontWeight: 700, color: '#ffffff', formatter: (p: any) => (p.value >= 35 ? fmtInt(p.value) : '') },
          data: rows.map(r => Number(r['Camas_Ocupadas_Hoy'] ?? 0)),
        },
        {
          name: 'Libres Hoy', type: 'bar', stack: 'cap', itemStyle: { color: '#10b981', borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', distance: 4, fontSize: 10, fontWeight: 700, color: '#10b981', formatter: (p: any) => (p.value > 0 ? `+${fmtInt(p.value)}` : '') },
          data: rows.map(r => Number(r['Camas_Libres_Hoy'] ?? 0)),
        },
      ],
    };
  });

  private readonly loadOcupacion$ = new Subject<void>();
  private readonly loadCedulas$ = new Subject<boolean>();

  readonly catalogoFiltrado = computed(() => {
    const rows = this.data()?.catalogo_camas || [];
    const b = this.bloqueFiltro();
    return b ? rows.filter((c: any) => String(c['Bloque']) === b) : rows;
  });

  constructor() {
    this.loadOcupacion$
      .pipe(
        switchMap(() => this.api.getCapacidadOcupacion()),
        takeUntilDestroyed(),
      )
      .subscribe((res) => this.data.set(res));

    this.loadCedulas$
      .pipe(
        switchMap((isInit) =>
          this.api.getCedulasInventario(
            this.cedBloque() || undefined,
            this.cedVariedad() || undefined,
            this.cedQ() || undefined,
            this.cedFechaDesde() || undefined,
            this.cedFechaHasta() || undefined,
            isInit,
          ),
        ),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!this.cedInitDefault() && res?.reciente_desde && res?.reciente_hasta) {
          this.cedInitDefault.set(true);
          this.cedFechaDesde.set(res.reciente_desde);
          this.cedFechaHasta.set(res.reciente_hasta);
        }
        this.cedulasData.set(res);
      });
  }

  ngOnInit(): void {
    this.cargarOcupacion();
  }

  cargarOcupacion(): void {
    this.loadOcupacion$.next();
  }

  filtrarBloque(b: string): void {
    this.bloqueFiltro.set(b);
  }

  naveBajaInput = '';

  darBajaNave(): void {
    const b = this.bloqueFiltro();
    const n = this.naveBajaInput.trim();
    if (!b || !n) return;
    const d = new Date();
    const tmp = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    tmp.setUTCDate(tmp.getUTCDate() + 4 - (tmp.getUTCDay() || 7));
    const yearStart = new Date(Date.UTC(tmp.getUTCFullYear(), 0, 1));
    const weekNo = Math.ceil((((tmp.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
    const semBaja = `S${tmp.getUTCFullYear()}${String(weekNo).padStart(2, '0')}`;
    this.api.marcarNaveBaja(b, n, semBaja).subscribe(() => {
      this.naveBajaInput = '';
      this.cargarOcupacion();
    });
  }

  toggleCama(c: any): void {
    const nextActiva = c['Activa'] !== 1;
    let semBaja = '';
    if (!nextActiva) {
      const d = new Date();
      const tmp = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
      tmp.setUTCDate(tmp.getUTCDate() + 4 - (tmp.getUTCDay() || 7));
      const yearStart = new Date(Date.UTC(tmp.getUTCFullYear(), 0, 1));
      const weekNo = Math.ceil((((tmp.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
      semBaja = `S${tmp.getUTCFullYear()}${String(weekNo).padStart(2, '0')}`;
    }
    this.api.actualizarEstadoCama(c['Cama_ID'], nextActiva, semBaja).subscribe(() => {
      this.cargarOcupacion();
    });
  }

  onUploadSiembra(file: File): void {
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadSiembraActual(file).subscribe({
      next: res => {
        this.uploadMsg.set(`Siembra integrada: ${res.archivo}`);
        this.cargarOcupacion();
        this.cargarCedulas();
      },
      error: () => this.uploadMsg.set('Error al procesar archivo de siembra'),
    });
  }

  abrirTabSiembra(): void {
    this.tab.set('siembra');
    if (!this.cedulasData()) {
      this.loadCedulas$.next(!this.cedInitDefault());
    }
  }

  cargarCedulas(): void {
    this.loadCedulas$.next(false);
  }

  readonly cedulasTotales = computed(() => {
    const rows = this.cedulasData()?.cedulas || [];
    return {
      lotes: rows.length,
      plantas: rows.reduce((s: number, c: any) => s + Number(c['plantas'] ?? 0), 0),
    };
  });

  usarUltimaSiembra(): void {
    const d = this.cedulasData();
    if (d?.reciente_desde && d?.reciente_hasta) {
      this.cedFechaDesde.set(d.reciente_desde);
      this.cedFechaHasta.set(d.reciente_hasta);
      this.cargarCedulas();
    }
  }

  limpiarFiltrosCedulas(): void {
    this.cedFechaDesde.set('');
    this.cedFechaHasta.set('');
    this.cedBloque.set('');
    this.cedVariedad.set('');
    this.cedQ.set('');
    this.cargarCedulas();
  }

  exportCedulasCsv(): void {
    const rows = this.cedulasData()?.cedulas || [];
    if (!rows.length) return;
    const headers = ['Codigo', 'Bloque', 'Nave', 'Cama', 'Lado', 'Variedad', 'Flor', 'Color', 'Temporada', 'Siembra', 'Corte_Luz', 'Pico_Est', 'Arranque', 'Plantas'];
    const lines = [
      headers.join(','),
      ...rows.map((r: any) => [
        r.concat, r.bloque, r.nave, r.cama, r.lado,
        `"${r.variedad || ''}"`, `"${r.flor || ''}"`, `"${r.color || ''}"`, `"${r.temporada || ''}"`,
        r.fecha_siembra, r.fecha_corte_luz, r.semana_pico_str, r.fecha_arranque, r.plantas,
      ].join(',')),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'siembra_actual_cedulas.csv';
    a.click();
    URL.revokeObjectURL(url);
  }

  safeHtml(html: string): SafeHtml {
    return this.sanitizer.bypassSecurityTrustHtml(html || '');
  }

  abrirVisorCedulas(): void {
    this.visorAbierto.set(true);
  }

  imprimirVisor(): void {
    const cards = (this.cedulasData()?.cedulas || [])
      .map((c: any) => `<div class="page-lbl">${c.html_card || ''}</div>`)
      .join('');
    if (!cards) return;
    const html = `<!doctype html><html><head><title>Cédulas 100x55 mm</title><style>
      @page { size: 100mm 55mm; margin: 1mm; }
      body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 0; background: #fff; }
      .page-lbl { page-break-after: always; display: flex; justify-content: center; }
    </style></head><body>${cards}</body></html>`;
    const iframe = document.createElement('iframe');
    iframe.style.position = 'fixed';
    iframe.style.right = '0';
    iframe.style.bottom = '0';
    iframe.style.width = '0';
    iframe.style.height = '0';
    iframe.style.border = '0';
    document.body.appendChild(iframe);
    const doc = iframe.contentDocument || iframe.contentWindow?.document;
    if (!doc) {
      iframe.remove();
      return;
    }
    doc.open();
    doc.write(html);
    doc.close();
    setTimeout(() => {
      try {
        iframe.contentWindow?.focus();
        iframe.contentWindow?.print();
      } finally {
        setTimeout(() => iframe.remove(), 1500);
      }
    }, 250);
  }

  descargarDesdeVisor(): void {
    this.pdfLoading.set(true);
    this.api.descargarCedulasPdf(
      this.cedBloque() || undefined,
      this.cedVariedad() || undefined,
      this.cedQ() || undefined,
      this.cedFechaDesde() || undefined,
      this.cedFechaHasta() || undefined,
    ).subscribe({
      next: blob => {
        this.pdfLoading.set(false);
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `Cedulas_Camas_${this.cedBloque() || 'Todas'}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
      },
      error: () => this.pdfLoading.set(false),
    });
  }

  cerrarVisor(): void {
    this.visorAbierto.set(false);
  }

  exportCsv(): void {
    const rows = this.catalogoFiltrado();
    if (!rows.length) return;
    const hdr = 'Bloque,Nave,Cama_ID,Lado,Area_m2,Activa,Semana_Baja\n';
    const body = rows.map(c => `${c['Bloque']},${c['Nave']},${c['Cama_ID']},${c['Lado']},${c['Area_m2']},${c['Activa']},${c['Semana_Baja'] || ''}`).join('\n');
    const blob = new Blob([hdr + body], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'maestro_camas.csv';
    a.click();
    URL.revokeObjectURL(url);
  }
}

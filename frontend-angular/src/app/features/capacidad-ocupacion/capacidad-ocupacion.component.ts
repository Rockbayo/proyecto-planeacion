import { ChangeDetectionStrategy, Component, HostListener, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { CapacidadOcupacionResponse } from '../../core/models/sop.model';
import { GOAL_LINE_STYLES, chartTheme, copyTextToClipboard, crispLabelPill, crispTooltip, downloadBlob, downloadCsv, fmtDec1, fmtInt, fmtPct, goalLineStyleForKind, toCsvRow } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { ExcelUploadBtnComponent } from '../../shared/excel-upload-btn/excel-upload-btn.component';
import { PdfPreviewModalComponent } from '../../shared/pdf-preview-modal/pdf-preview-modal.component';
import { ClickOutsideDirective } from '../../shared/directives/click-outside.directive';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-capacidad-ocupacion',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, IbcsChartWrapperComponent, ExcelUploadBtnComponent, PdfPreviewModalComponent, ClickOutsideDirective],
  template: `

    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="cargarOcupacion()">Reintentar</button>
        </div>
      }
      @if (mutErr()) {
        <div class="retry-banner" role="alert">
          <span>{{ mutErr() }}</span>
          <button type="button" class="apex-btn" (click)="mutErr.set(null)">Cerrar</button>
        </div>
      }
      <div class="apex-kpi-grid">
        <app-kpi-card
          label="Área Productiva & Capacidad"
          [value]="fmtInt(d.area_resumen?.area_total_m2 || 0) + ' m²'"
          [delta]="fmtInt(d.area_resumen?.area_ocupada_m2 || 0) + ' m² en uso'"
          [subtitle]="fmtInt(d.area_resumen?.camas_libres_hoy || 0) + ' camas · ' + fmtInt(d.area_resumen?.area_libre_m2 || 0) + ' m² libres'"
          icon="area"
          accent="var(--tp-series-cap)"
          status="optimal" />
        <app-kpi-card
          label="Ocupación Actual en Suelo"
          [value]="fmtInt(d.ocupacion_fisica.camas_comerciales_ocupadas ?? censoTotales().ocupadas) + ' / ' + fmtInt(d.ocupacion_fisica.capacidad_camas)"
          [delta]="fmtPct(d.ocupacion_fisica.ocupacion_pct)"
          [subtitle]="ocupacionSub(d.ocupacion_fisica.camas_fisicas_ocupadas)"
          icon="beds"
          accent="var(--tp-brand-primary)"
          [status]="d.ocupacion_fisica.status_ocupacion || 'optimal'" />
        <app-kpi-card
          label="Lotes en Producción"
          [value]="fmtInt(d.ocupacion_fisica.total_lotes)"
          [delta]="fmtInt(d.ocupacion_fisica.camas_compartidas) + ' compartidas'"
          subtitle="cama compartida = 1,0"
          icon="layers"
          accent="var(--tp-series-secondary)"
          status="optimal" />
        <app-kpi-card
          label="Rotación y Ciclos (ciclos/año)"
          [value]="fmtDec1(d.rotacion?.ciclos_anuales || 0)"
          [delta]="'Meta: ' + fmtInt(d.rotacion?.meta_tallos_m2 || 0) + ' t/m²'"
          [subtitle]="'Duración media: ~' + fmtDec1(d.rotacion?.duracion_media_sem || 0) + ' sem / ciclo'"
          icon="cycle"
          accent="var(--tp-state-warn)"
          status="optimal" />
      </div>

      <div class="subtabs-wrap">
        <div class="subtabs-bar">
          <button type="button" [class.active]="tab() === 'resumen'" (click)="tab.set('resumen')">Ocupación 52 Semanas &amp; Bloques</button>
          <button type="button" [class.active]="tab() === 'catalogo'" (click)="tab.set('catalogo')">Catálogo Maestro (A/B)</button>
          <button type="button" [class.active]="tab() === 'siembra'" (click)="abrirTabSiembra()">Siembra Actual &amp; Cédulas</button>
        </div>
        <div class="tab-tools">
          @if (tab() === 'resumen') {
            <button type="button" class="apex-btn" (click)="copiarArea52s()" title="Copiar Área Productiva Comercial real (52 semanas) para plantilla de Planeación">
              {{ copiadoAreaMsg() || 'Copiar Área 52s' }}
            </button>
          }
          @if (tab() === 'siembra') {
            @if (api.sedeId() === 'CH') {
              <button type="button" class="apex-btn" (click)="abrirBloque07()" title="Registrar siembras manuales en Bloque 07 (8 camas adicionales)">
                Bloque 07 (8 camas)
              </button>
            }
            @if (cedulasData(); as cd) {
              <span class="tab-meta" [title]="'Archivo: ' + (cd.ultima_carga_archivo || '-')">
                Últ. carga: <strong>{{ cd.ultima_carga_fecha || '-' }}</strong>
              </span>
            }
          }
          <app-excel-upload-btn
            label="↑ Cargar Siembra Actual"
            busyLabel="Procesando..."
            tooltip="Cargar archivo Excel (.xlsx / .xls) de Siembra Actual"
            confirmTitle="Confirmar carga de Siembra Actual"
            confirmSuffix="¿Procesar e integrar a SQLite?"
            [busy]="uploadingSiembra()"
            (fileConfirmed)="onUploadSiembra($event)" />
        </div>
      </div>

      @if (tab() === 'resumen') {
        <div class="resumen-flex">
          <div class="apex-grid-2">
            <app-ibcs-chart-wrapper
              title="Ocupación Semanal Proyectada (52 Semanas)"
              subtitle="Camas comerciales ocupadas (excl. INV) vs techo operativo vigente"
              [options]="ocupacion52Chart()"
              [height]="235" />

            <app-ibcs-chart-wrapper
              title="Ocupación Actual vs. Disponible por Bloque"
              [subtitle]="'Camas ocupadas hoy frente a camas libres operativas (' + fmtInt(d.ocupacion_fisica.capacidad_camas) + ' comerciales)'"
              [options]="bloquesChart()"
              [height]="235" />
          </div>

          <div class="apex-card censo-card">
            <div class="censo-head">
              <h3 class="card-title">Censo Real por Bloque</h3>
              @if (censoInv().length > 0) {
                <div class="inv-badges">
                  @for (b of censoInv(); track b['Bloque']) {
                    <span class="inv-pill" title="Bloque de investigación fuera del techo comercial">
                      Bloque {{ b['Bloque'] }} (Investigación · fuera de techo):
                      <strong>{{ fmtInt(b['Camas_Ocupadas_Hoy']) }} / {{ fmtInt(b['Camas_Capacidad']) }}</strong> camas
                      ({{ fmtPct(b['Ocupacion_%']) }}) · {{ fmtInt(b['Area_Productiva_m2']) }} m²
                    </span>
                  }
                </div>
              }
            </div>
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
                  @for (b of censoComercial(); track b['Bloque']) {
                    <tr>
                      <td><strong>Bloque {{ b['Bloque'] }}</strong></td>
                      <td class="apex-meta-cell">{{ b['Uso'] }}</td>
                      <td class="num">{{ fmtInt(b['Naves']) }}</td>
                      <td class="num">{{ fmtInt(b['Camas_Capacidad']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Camas_Ocupadas_Hoy'])">{{ fmtInt(b['Camas_Ocupadas_Hoy']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Camas_Libres_Hoy'])">{{ fmtInt(b['Camas_Libres_Hoy']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Ocupacion_%'])"><strong>{{ fmtPct(b['Ocupacion_%']) }}</strong></td>
                      <td class="num" [class.apex-zero]="!(b['Lotes_Sembrados'])">{{ fmtInt(b['Lotes_Sembrados']) }}</td>
                      <td class="num" [class.apex-zero]="!(b['Camas_Compartidas'])">{{ fmtInt(b['Camas_Compartidas']) }}</td>
                      <td class="num">{{ fmtInt(b['Area_Productiva_m2']) }}</td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="10" class="u-empty-cell">Sin bloques registrados.</td>
                    </tr>
                  }
                </tbody>
                <tfoot>
                  <tr class="u-tot-row">
                    <td><strong>Total Comercial</strong></td>
                    <td>Comercial</td>
                    <td class="num">{{ fmtInt(censoTotales().naves) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().capacidad) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().ocupadas) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().libres) }}</td>
                    <td class="num"><strong>{{ fmtPct(censoTotales().ocupacion_pct) }}</strong></td>
                    <td class="num">{{ fmtInt(censoTotales().lotes) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().compartidas) }}</td>
                    <td class="num">{{ fmtInt(censoTotales().area_m2) }}</td>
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
              <div class="flt-pop-wrap" appClickOutside (appClickOutside)="catFiltrosOpen.set(false)">
                <button type="button" class="apex-btn" (click)="catFiltrosOpen.set(!catFiltrosOpen())">
                  Filtros @if (catFiltrosCount() > 0) { <span class="flt-badge">{{ catFiltrosCount() }}</span> } ▾
                </button>
                @if (catFiltrosOpen()) {
                  <div class="flt-pop">
                    <label class="flt-fld">
                      <span>Bloque</span>
                      <select class="apex-select" [ngModel]="bloqueFiltro()" (ngModelChange)="filtrarBloque($event)">
                        <option value="">Todos los bloques</option>
                        @for (b of d.resumen_maestro.por_bloque; track b['Bloque']) {
                          <option [value]="b['Bloque']">Bloque {{ b['Bloque'] }}</option>
                        }
                      </select>
                    </label>
                    <label class="flt-fld">
                      <span>Nave (ej. 1 o 25)</span>
                      <input class="apex-input" placeholder="Todas las naves" aria-label="Filtrar o dar de baja por número de nave" [ngModel]="naveFiltro()" (ngModelChange)="naveFiltro.set($event)" />
                    </label>
                  </div>
                }
              </div>
              @if (bloqueFiltro() || naveFiltro()) {
                <button type="button" class="apex-btn filter-clear-pill" title="Limpiar filtros" aria-label="Limpiar filtros" (click)="limpiarFiltrosCatalogo()">
                  <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                </button>
              }
              @if (bloqueFiltro() && naveFiltro().trim()) {
                <button type="button" class="apex-btn" [disabled]="mutSaving()" (click)="darBajaNave()">Baja Nave {{ naveFiltro().trim() }}</button>
              }
              <button type="button" class="apex-btn" [disabled]="!catalogoFiltrado().length" (click)="exportCsv()">Exportar CSV</button>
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
                      <button type="button" class="mini-btn" [disabled]="mutSaving()" (click)="toggleCama(c)">
                        {{ c['Activa'] === 1 ? 'Marcar Baja' : 'Reactivar' }}
                      </button>
                    </td>
                  </tr>
                } @empty {
                  <tr>
                    <td colspan="8" class="u-empty-cell">Sin camas que coincidan con el bloque seleccionado.</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      } @else {
        <div class="siembra-stack">
          <div class="apex-card cedulas-card">
            <div class="cat-head u-mb-8">
              <div>
                <h3 class="card-title">Emisión de Cédulas de Cama (9,5 × 5,5 cm)</h3>
                <p class="card-sub">Rollo térmico 203 DPI (9,5 × 5,5 cm · Zebra / TSC 2410) · {{ fmtInt(cedulasTotales().lotes) }} lotes filtrados · {{ fmtInt(cedulasTotales().plantas) }} plantas</p>
              </div>
              <div class="head-tools">
                <div class="flt-pop-wrap" appClickOutside (appClickOutside)="cedFiltrosOpen.set(false)">
                  <button type="button" class="apex-btn" (click)="cedFiltrosOpen.set(!cedFiltrosOpen())">
                    Filtros @if (cedFiltrosCount() > 0) { <span class="flt-badge">{{ cedFiltrosCount() }}</span> } ▾
                  </button>
                  @if (cedFiltrosOpen()) {
                    <div class="flt-pop">
                      <label class="flt-fld">
                        <span>Buscar cama o código</span>
                        <input
                          type="text"
                          class="apex-input"
                          placeholder="Ej. 063 B o Alma..."
                          aria-label="Buscar cama o código"
                          [ngModel]="cedQ()"
                          (ngModelChange)="cedQ.set($event); cargarCedulas()" />
                      </label>
                      <label class="flt-fld">
                        <span>Desde siembra</span>
                        <input type="date" class="apex-input" [ngModel]="cedFechaDesde()" (ngModelChange)="cedFechaDesde.set($event); cargarCedulas()" />
                      </label>
                      <label class="flt-fld">
                        <span>Hasta siembra</span>
                        <input type="date" class="apex-input" [ngModel]="cedFechaHasta()" (ngModelChange)="cedFechaHasta.set($event); cargarCedulas()" />
                      </label>
                      <label class="flt-fld">
                        <span>Bloque</span>
                        <select class="apex-select" [ngModel]="cedBloque()" (ngModelChange)="cedBloque.set($event); cargarCedulas()">
                          <option value="">Todos los bloques</option>
                          @for (b of cedulasData()?.bloques || []; track b) {
                            <option [value]="b">Bloque {{ b }}</option>
                          }
                        </select>
                      </label>
                      <label class="flt-fld">
                        <span>Variedad</span>
                        <select class="apex-select" [ngModel]="cedVariedad()" (ngModelChange)="cedVariedad.set($event); cargarCedulas()">
                          <option value="">Todas las variedades</option>
                          @for (v of cedulasData()?.variedades || []; track v) {
                            <option [value]="v">{{ v }}</option>
                          }
                        </select>
                      </label>
                      <button type="button" class="apex-btn" (click)="usarUltimaSiembra(); cedFiltrosOpen.set(false)">Última Siembra (7d)</button>
                    </div>
                  }
                </div>
                @if (cedFiltrosCount() > 0) {
                  <button type="button" class="apex-btn filter-clear-pill" title="Limpiar filtros" aria-label="Limpiar filtros" (click)="limpiarFiltrosCedulas()">
                    <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                  </button>
                }
                <button
                  type="button"
                  class="apex-btn soft-primary"
                  [disabled]="!(cedulasData()?.total)"
                  (click)="abrirVisorCedulas()">
                  Vista Previa / Imprimir ({{ fmtInt(cedulasData()?.total || 0) }})
                </button>
              </div>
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
                    } @empty {
                      <tr>
                        <td colspan="10" class="u-empty-cell">Sin cédulas para los filtros aplicados.</td>
                      </tr>
                    }
                  </tbody>
                  <tfoot>
                    <tr class="u-tot-row">
                      <td><strong>Total Filtrado</strong></td>
                      <td colspan="8">{{ fmtInt(cedulasTotales().lotes) }} lotes</td>
                      <td class="num"><strong>{{ fmtInt(cedulasTotales().plantas) }}</strong></td>
                    </tr>
                  </tfoot>
                </table>
              </div>
            } @else if (cedulasErr()) {
              <div class="retry-banner" role="alert">
                <span>{{ cedulasErr() }}</span>
                <button type="button" class="apex-btn" (click)="cargarCedulas()">Reintentar</button>
              </div>
            } @else {
              <p class="card-sub">Cargando inventario vivo para cédulas...</p>
            }
          </div>
        </div>

        <app-pdf-preview-modal
          [open]="visorAbierto()"
          title="Visor de Cédulas de Cama (9,5 × 5,5 cm)"
          [subtitle]="fmtInt(cedulasData()?.total || 0) + ' etiquetas calibradas 9,5 × 5,5 cm (Zebra / TSC 2410 · 203 DPI)'"
          [printPrimary]="true"
          [showCsv]="true"
          [loading]="pdfLoading()"
          (printed)="imprimirVisor()"
          (downloaded)="descargarDesdeVisor()"
          (csvExported)="exportCedulasCsv()"
          (closed)="cerrarVisor()">
          <div class="cedulas-grid-preview">
            @for (c of cedulasData()?.cedulas || []; track c['id']) {
              <div class="ced-card-wrap" [innerHTML]="safeHtml(c['html_card'])"></div>
            }
          </div>
        </app-pdf-preview-modal>
      }

      @if (b07ModalOpen()) {
        <div class="pdf-modal-backdrop" (click)="b07ModalOpen.set(false)">
          <div class="pdf-modal" style="max-width: 920px;" (click)="$event.stopPropagation()">
            <div class="pdf-modal-head">
              <div>
                <h3 class="card-title">Bloque 07 — Registro Manual de Siembras (8 camas adicionales)</h3>
                <p class="card-sub" style="margin: 0;">
                  Ocupadas: <strong>{{ b07Data()?.ocupadas || 0 }} / 8</strong> · Forman parte de las {{ fmtInt(d.ocupacion_fisica.capacidad_camas) }} camas comerciales y se suman a la proyección de cosecha.
                </p>
              </div>
              <div class="head-tools">
                @if (b07Msg()) { <app-status-badge [label]="b07Msg()" status="optimal" [dot]="true" /> }
                <button type="button" class="apex-btn" (click)="b07ModalOpen.set(false)">Cerrar</button>
              </div>
            </div>

            <div class="b07-form">
              <div class="b07-fld" title="Siembra múltiple: permite compartir una cama">
                <span>Parcial</span>
                <label class="b07-parcial">
                  <input type="checkbox" [checked]="b07Parcial()" (change)="b07Parcial.set($any($event.target).checked)" />
                  <span>Sí</span>
                </label>
              </div>
              @if (b07Parcial()) {
                <label class="b07-fld b07-w-cama">
                  <span>Cama (1–8)</span>
                  <select class="apex-select" [ngModel]="b07Cama()" (ngModelChange)="b07Cama.set(+$event)">
                    @for (n of [1,2,3,4,5,6,7,8]; track n) { <option [value]="n">Cama {{ n }}</option> }
                  </select>
                </label>
              }
              <label class="b07-fld b07-f-var">
                <span>Variedad</span>
                <select class="apex-select" [ngModel]="b07VariedadId()" (ngModelChange)="b07VariedadId.set(+$event)">
                  <option [value]="0">Seleccionar variedad...</option>
                  @for (v of b07Data()?.variedades || []; track v.id) {
                    <option [value]="v.id">{{ v.nombre }} ({{ v.flor }})</option>
                  }
                </select>
              </label>
              <label class="b07-fld b07-f-fecha">
                <span>Fecha Siembra</span>
                <input type="date" class="apex-input" [ngModel]="b07Fecha()" (ngModelChange)="b07Fecha.set($event)" />
              </label>
              <label class="b07-fld b07-f-pl">
                <span>Plantas</span>
                <input type="number" min="1" step="100" class="apex-input" [ngModel]="b07Plantas()" (ngModelChange)="b07Plantas.set(+$event)" />
              </label>
              <label class="b07-fld b07-f-area">
                <span>Área (m²)</span>
                <input type="number" min="0" step="0.1" class="apex-input" [ngModel]="b07Area()" (ngModelChange)="b07Area.set(+$event)" />
              </label>
              <button type="button" class="apex-btn primary" [disabled]="b07Saving() || (!b07Parcial() && b07ProximaLibre() === 0)" (click)="registrarSiembraB07()">
                {{ b07Saving() ? 'Guardando...' : '+ Registrar' }}
              </button>
            </div>

            <div class="apex-table-wrap b07-table-wrap">
              <table class="apex-table censo-table">
                <thead>
                  <tr>
                    <th>Cama</th>
                    <th>Estado</th>
                    <th>Variedad</th>
                    <th>Flor / Color</th>
                    <th>Fecha Siembra</th>
                    <th class="num">Plantas</th>
                    <th class="num">Área (m²)</th>
                    <th>Acción</th>
                  </tr>
                </thead>
                <tbody>
                  @for (row of b07Data()?.camas || []; track row.cama + '-' + (row.siembra_id || 'empty')) {
                    <tr>
                      <td><strong>Cama {{ row.cama }}</strong></td>
                      <td>
                        <app-status-badge [label]="row.ocupada ? 'En Producción' : 'Libre'" [status]="row.ocupada ? 'optimal' : 'warning'" [dot]="true" />
                      </td>
                      <td><strong>{{ row.variedad || '-' }}</strong></td>
                      <td>{{ row.ocupada ? (row.flor + ' · ' + row.color) : '-' }}</td>
                      <td>{{ row.fecha_siembra || '-' }}</td>
                      <td class="num tabular-nums">{{ row.ocupada ? fmtInt(row.plantas_sembradas) : '-' }}</td>
                      <td class="num tabular-nums">{{ row.area_m2 > 0 ? row.area_m2.toFixed(1) : '-' }}</td>
                      <td>
                        @if (row.ocupada && row.siembra_id) {
                          <button type="button" class="mini-btn" [disabled]="b07Saving()" (click)="finalizarSiembraB07(row.siembra_id)">Finalizar</button>
                        } @else {
                          <button type="button" class="mini-btn" (click)="b07Cama.set(row.cama)">Usar</button>
                        }
                      </td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="8" class="u-empty-cell">Sin camas registradas en Bloque 07.</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargarOcupacion()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando capacidad y maestro de camas...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .tab-meta {
      padding: 4px 10px;
      border-radius: 8px;
      background: var(--bg-subtle);
      border: 1px solid var(--border-subtle);
      margin-right: 2px;
    }
    .mini-btn {
      padding: 4px 10px; font-size: 11px; font-weight: 600; border-radius: 6px;
      border: 1px solid var(--border-subtle); background: transparent; color: var(--text-secondary); cursor: pointer;
      transition: border-color 0.15s ease, color 0.15s ease, background-color 0.15s ease;
      &:hover { border-color: var(--apex-primary); color: var(--apex-primary); background: color-mix(in srgb, var(--tp-brand-primary) 6%, transparent); }
    }
    .resumen-flex {
      display: flex;
      flex-direction: column;
      gap: 10px;
      flex: 1;
      min-height: 0;
    }
    .censo-card {
      padding: 10px 14px;
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
    }
    .censo-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
    .inv-badges { display: flex; gap: 6px; flex-wrap: wrap; }
    .inv-pill { font-size: 11px; color: var(--text-secondary); background: var(--bg-subtle); border: 1px solid var(--border-subtle); border-radius: 999px; padding: 3px 10px; }
    .flt-pop-wrap { position: relative; display: inline-flex; }
    .flt-badge { display: inline-flex; align-items: center; justify-content: center; min-width: 17px; height: 17px; padding: 0 5px; border-radius: 999px; background: var(--tp-brand-primary); color: #fff; font-size: 10px; font-weight: 700; margin-left: 4px; }
    .flt-pop { position: absolute; top: calc(100% + 6px); right: 0; z-index: 45; width: 260px; padding: 12px; border-radius: 10px; background: var(--bg-surface); border: 1px solid var(--border-subtle); box-shadow: 0 12px 32px rgba(0, 0, 0, 0.18); display: flex; flex-direction: column; gap: 10px; }
    .flt-fld { display: flex; flex-direction: column; gap: 4px; font-size: 11px; font-weight: 600; color: var(--text-secondary); }
    .censo-table { font-variant-numeric: tabular-nums lining-nums; }
    .censo-table th, .censo-table td { padding: 5px 10px; font-size: 12px; }
    .censo-scroll {
      flex: 1;
      min-height: 0;
      overflow-x: auto;
      overflow-y: visible;
      border: 1px solid var(--border-subtle);
      border-radius: 8px;
      thead th { position: sticky; top: 0; background: var(--bg-subtle); z-index: 2; }
    }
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
    .cedulas-card { flex: 1; min-height: 0; display: flex; flex-direction: column; }
    @media (max-width: 960px) {
      :host, .resumen-flex, .siembra-stack { height: auto; flex: none; }
      .censo-card { min-height: 260px; max-height: 62vh; }
      .catalogo-card, .cedulas-card { min-height: 340px; max-height: 68vh; }
    }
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
      height: var(--apex-ctrl-h);
      background: var(--bg-surface);
      border: 1px solid var(--apex-input);
      color: var(--text-primary);
      border-radius: 8px;
      padding: 0 10px;
      font-size: 12px;
      &::placeholder { color: var(--text-muted); opacity: 0.9; }
    }
    .apex-btn:disabled {
      opacity: 0.65;
      color: var(--text-secondary);
      background: var(--bg-subtle);
      cursor: not-allowed;
    }
    .apex-btn.soft-primary {
      background: color-mix(in srgb, var(--tp-brand-primary) 12%, transparent);
      color: var(--tp-brand-primary);
      border-color: color-mix(in srgb, var(--tp-brand-primary) 42%, transparent);
      font-weight: 700;
      &:hover:not(:disabled) {
        background: color-mix(in srgb, var(--tp-brand-primary) 20%, transparent);
        border-color: var(--apex-primary);
      }
    }
    .apex-btn.primary {
      background: var(--apex-primary);
      color: #ffffff;
      border-color: var(--apex-primary);
      &:disabled { opacity: 0.55; cursor: not-allowed; }
    }
    .pdf-modal-backdrop {
      position: fixed; inset: 0; background: var(--modal-backdrop);
      display: grid; place-items: center; z-index: 90; padding: 24px;
    }
    .pdf-modal {
      width: min(980px, 92vw); height: min(860px, 90vh);
      background: var(--apex-card); border: 1px solid var(--apex-border);
      border-radius: 12px; padding: 14px 16px;
      display: flex; flex-direction: column; gap: 10px;
    }
    .pdf-modal-head { display: flex; justify-content: space-between; align-items: center; gap: 12px; }
    .b07-form {
      display: flex;
      align-items: flex-end;
      gap: 12px;
      padding: 10px 14px; border: 1px solid var(--apex-border); border-radius: 8px;
      background: var(--apex-muted); margin-bottom: 12px;
    }
    .b07-fld {
      display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--apex-muted-fg);
      span { font-weight: 600; }
      select, input.apex-input { width: 100%; height: 32px; }
    }
    .b07-parcial { display: inline-flex; align-items: center; gap: 5px; cursor: pointer; font-size: 12px; color: var(--apex-fg); height: 32px; }
    .b07-w-cama { width: 110px; }
    .b07-f-var { flex: 1.6; min-width: 180px; }
    .b07-f-fecha { flex: 1; min-width: 135px; }
    .b07-f-pl { flex: 0.7; min-width: 85px; }
    .b07-f-area { flex: 0.6; min-width: 75px; }
    .b07-table-wrap { max-height: 360px; overflow-y: auto; }
    .cedulas-grid-preview {
      flex: 1; overflow-y: auto; display: grid;
      grid-template-columns: repeat(auto-fill, minmax(min(340px, 100%), 1fr));
      gap: 10px; padding: 6px; background: var(--apex-muted); border-radius: 8px;
      align-content: start;
    }
  `]
})
export class CapacidadOcupacionComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly sanitizer = inject(DomSanitizer);
  private readonly toast = inject(ToastService);
  readonly uploadingSiembra = signal(false);
  readonly data = signal<CapacidadOcupacionResponse | null>(null);
  readonly errorMsg = signal<string | null>(null);
  readonly cedulasErr = signal<string | null>(null);
  readonly mutSaving = signal(false);
  readonly mutErr = signal<string | null>(null);

  @HostListener('document:keydown.escape')
  onEscapeKey(): void {
    if (this.visorAbierto()) this.visorAbierto.set(false);
    if (this.b07ModalOpen()) this.b07ModalOpen.set(false);
  }

  ocupacionSub(totalFisico: number): string {
    const com = this.censoTotales().ocupadas;
    const inv = Math.round((Number(totalFisico || 0) - com) * 10) / 10;
    return inv > 0 ? `+ ${fmtInt(inv)} INV` : 'camas ocupadas';
  }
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
  readonly copiadoAreaMsg = signal('');

  copiarArea52s(): void {
    const d = this.data();
    const areaActual = Math.round(Number(d?.area_resumen?.area_total_m2 || 0));
    const rows = d?.ocupacion_52w || [];
    if (!rows.length && !areaActual) return;
    const tsv = rows.length
      ? ['Semana\tArea_Prod_m2', ...rows.map((r: any) => `${String(r['Semana'] || '').replace(/^S/, '')}\t${areaActual}`)].join('\n')
      : `Area_Prod_m2\t${areaActual}`;
    copyTextToClipboard(tsv).then((ok) => {
      this.copiadoAreaMsg.set(ok ? 'Copiado' : 'No disponible');
      setTimeout(() => this.copiadoAreaMsg.set(''), 2500);
    });
  }

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  readonly censoComercial = computed(() =>
    (this.data()?.censo_bloques ?? []).filter(b => b['Uso'] !== 'Investigación')
  );

  readonly censoInv = computed(() =>
    (this.data()?.censo_bloques ?? []).filter(b => b['Uso'] === 'Investigación')
  );

  readonly censoTotales = computed(() => this.data()?.censo_totales ?? {
    naves: 0,
    capacidad: 0,
    ocupadas: 0,
    libres: 0,
    ocupacion_pct: 0,
    lotes: 0,
    compartidas: 0,
    area_m2: 0,
  });

  readonly ocupacion52Chart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d?.ocupacion_52w?.length) return {};
    const rows = d.ocupacion_52w;
    const techoAct = d.resumen_maestro.total_activas || 1168;
    const techoPost = d.resumen_maestro.post_transicion || 1128;
    const minVal = Math.min(...rows.map(r => Number(r['Camas_Ocupadas'] ?? 0)));
    const maxBruta = Math.max(...rows.map(r => Number(r['Camas_Plan_Original'] ?? r['Camas_Ocupadas'] ?? 0)));
    const yMin = Math.max(0, Math.floor((minVal - 60) / 50) * 50);
    const yMax = Math.ceil((Math.max(maxBruta, techoPost) + 130) / 50) * 50;
    const { axisClr, gridClr, tpPrimary, tpCap, tpDanger } = chartTheme(dark);
    const frenos = rows.map((r, i) => ({ r, i })).filter(x => Number(x.r['Camas_Frenadas'] ?? 0) > 0);
    const totalFrenado = frenos.reduce((s, x) => s + Number(x.r['Camas_Frenadas'] ?? 0), 0);
    const picoIdx = frenos.length
      ? frenos.reduce((best, x) => Number(x.r['Camas_Plan_Original'] ?? 0) > Number(best.r['Camas_Plan_Original'] ?? 0) ? x : best, frenos[0]).i
      : -1;
    const minIdx = rows.reduce((best, r, i) => Number(r['Camas_Ocupadas'] ?? 0) < Number(rows[best]['Camas_Ocupadas'] ?? 0) ? i : best, 0);

    return {
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 48, right: 20, top: 46, bottom: 26 },
      xAxis: { type: 'category', data: rows.map(r => r['Semana_Label']), axisLabel: { color: axisClr, fontSize: 9.5, interval: 3 } },
      yAxis: { type: 'value', min: yMin, max: yMax, axisLabel: { color: axisClr }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'Camas Ocupadas (Con Freno)', type: 'line', smooth: 0.3, symbol: 'circle', symbolSize: (_v: any, p: any) => (p.dataIndex === minIdx ? 6 : 0),
          lineStyle: { color: tpPrimary, width: 2.5 }, areaStyle: { opacity: 0.10, color: tpPrimary },
          label: { show: false },
          data: rows.map((r, i) => {
            const v = Math.round(Number(r['Camas_Ocupadas'] ?? 0));
            if (i !== minIdx) return v;
            return {
              value: v,
              label: {
                show: true,
                position: 'top',
                distance: 8,
                offset: [0, -6],
                fontSize: 10,
                fontWeight: 700,
                ...crispLabelPill(dark),
                formatter: `Mín: ${fmtInt(v)}`,
              },
            };
          }),
        },
        {
          name: 'Plan de Producción Bruto (Sin Freno)', type: 'line', smooth: 0.3, symbol: 'circle', symbolSize: (_v: any, p: any) => (p.dataIndex === picoIdx ? 6 : 0),
          lineStyle: GOAL_LINE_STYLES.stretch(tpCap),
          itemStyle: { color: tpDanger },
          label: { show: false },
          data: rows.map((r, i) => {
            const v = Math.round(Number(r['Camas_Plan_Original'] ?? r['Camas_Ocupadas'] ?? 0));
            if (i !== picoIdx || totalFrenado <= 0) return v;
            return {
              value: v,
              label: {
                show: true,
                position: 'top',
                distance: 10,
                offset: [0, -12],
                fontSize: 10,
                fontWeight: 700,
                ...crispLabelPill(dark, tpDanger),
                formatter: `Freno: -${fmtInt(totalFrenado)} camas`,
              },
            };
          }),
        },
        { name: 'Techo Operativo', type: 'line', symbol: 'none', lineStyle: goalLineStyleForKind((d.goal_lines || []).find(g => g.id === 'cap_actual')?.kind || 'cap', tpCap), data: rows.map(r => (Number(String(r['Semana']).replace('S', '')) >= (d.resumen_maestro.semana_corte_num || 202648) ? ((d.goal_lines || []).find(g => g.id === 'cap_post_corte')?.value ?? techoPost) : ((d.goal_lines || []).find(g => g.id === 'cap_actual')?.value ?? techoAct))) },
      ],
    };
  });

  readonly bloquesChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const rows = (d.censo_bloques || []).filter(r => r['Uso'] !== 'Investigación');
    const { axisClr, gridClr, tpPrimary, tpSlack } = chartTheme(dark);
    return {
      tooltip: crispTooltip(dark, 'axis'),
      legend: { top: 0, textStyle: { color: axisClr } },
      grid: { left: 48, right: 20, top: 34, bottom: 26 },
      xAxis: { type: 'category', data: rows.map(r => 'Bloque ' + r['Bloque']), axisLabel: { color: axisClr } },
      yAxis: { type: 'value', axisLabel: { color: axisClr }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
      series: [
        {
          name: 'Ocupadas Hoy', type: 'bar', stack: 'cap', itemStyle: { color: tpPrimary },
          label: { show: true, position: 'inside', fontSize: 10, fontWeight: 700, color: '#ffffff', formatter: (p: any) => (p.value >= 35 ? fmtInt(p.value) : '') },
          data: rows.map(r => Number(r['Camas_Ocupadas_Hoy'] ?? 0)),
        },
        {
          name: 'Libres Hoy', type: 'bar', stack: 'cap', itemStyle: { color: tpSlack, borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', distance: 4, fontSize: 10, fontWeight: 600, color: axisClr, formatter: (p: any) => (p.value > 0 ? `+${fmtInt(p.value)}` : '') },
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
    const nf = this.naveFiltro().trim().replace(/^0+/, '');
    return rows.filter((c: any) => {
      if (b && String(c['Bloque']) !== b) return false;
      if (nf) {
        const nav = String(c['Nave'] ?? '').trim().replace(/^0+/, '');
        if (nav !== nf) return false;
      }
      return true;
    });
  });

  constructor() {
    this.loadOcupacion$
      .pipe(
        switchMap(() => {
          this.errorMsg.set(null);
          return this.api.getCapacidadOcupacion().pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Capacidad & Ocupación. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (res) this.data.set(res);
      });

    this.loadCedulas$
      .pipe(
        switchMap((isInit) => {
          this.cedulasErr.set(null);
          return this.api.getCedulasInventario(
            this.cedBloque() || undefined,
            this.cedVariedad() || undefined,
            this.cedQ() || undefined,
            this.cedFechaDesde() || undefined,
            this.cedFechaHasta() || undefined,
            isInit,
          ).pipe(
            catchError(() => {
              this.cedulasErr.set('No se pudo cargar el inventario de cédulas. Verifica la conexión.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        if (!this.cedInitDefault() && res?.reciente_desde && res?.reciente_hasta) {
          this.cedInitDefault.set(true);
          this.cedFechaDesde.set(res.reciente_desde);
          this.cedFechaHasta.set(res.reciente_hasta);
        }
        let changed = false;
        const blq = this.cedBloque();
        if (blq && !(res?.bloques || []).includes(blq)) {
          this.cedBloque.set('');
          changed = true;
        }
        const vr = this.cedVariedad();
        if (vr && !(res?.variedades || []).includes(vr)) {
          this.cedVariedad.set('');
          changed = true;
        }
        this.cedulasData.set(res);
        if (changed) this.cargarCedulas();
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

  readonly naveFiltro = signal('');
  readonly catFiltrosOpen = signal(false);
  readonly catFiltrosCount = computed(() => (this.bloqueFiltro() ? 1 : 0) + (this.naveFiltro().trim() ? 1 : 0));

  limpiarFiltrosCatalogo(): void {
    this.bloqueFiltro.set('');
    this.naveFiltro.set('');
  }

  private semanaActualSrv(): string {
    return this.data()?.semana_actual || '';
  }

  darBajaNave(): void {
    const b = this.bloqueFiltro();
    const n = this.naveFiltro().trim();
    if (!b || !n || this.mutSaving()) return;
    this.mutSaving.set(true);
    this.mutErr.set(null);
    this.api.marcarNaveBaja(b, n, this.semanaActualSrv()).subscribe({
      next: () => {
        this.mutSaving.set(false);
        this.naveFiltro.set('');
        this.cargarOcupacion();
      },
      error: (err) => {
        this.mutSaving.set(false);
        this.mutErr.set(err?.error?.detail || 'No se pudo dar de baja la nave.');
      },
    });
  }

  toggleCama(c: any): void {
    if (this.mutSaving()) return;
    this.mutSaving.set(true);
    this.mutErr.set(null);
    const nextActiva = c['Activa'] !== 1;
    const semBaja = nextActiva ? '' : this.semanaActualSrv();
    this.api.actualizarEstadoCama(c['Cama_ID'], nextActiva, semBaja).subscribe({
      next: () => {
        this.mutSaving.set(false);
        this.cargarOcupacion();
      },
      error: (err) => {
        this.mutSaving.set(false);
        this.mutErr.set(err?.error?.detail || 'No se pudo actualizar el estado de la cama.');
      },
    });
  }

  onUploadSiembra(file: File): void {
    if (this.uploadingSiembra()) return;
    this.uploadingSiembra.set(true);
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadSiembraActual(file).subscribe({
      next: res => {
        this.uploadingSiembra.set(false);
        const msg = `Siembra integrada: ${res.archivo}`;
        this.uploadMsg.set(msg);
        this.toast.success(msg);
        this.cargarOcupacion();
        this.cargarCedulas();
      },
      error: (err) => {
        this.uploadingSiembra.set(false);
        const msg = err?.error?.detail || 'Error al procesar archivo de siembra';
        this.uploadMsg.set(msg);
        this.toast.error(msg);
      },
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

  readonly cedulasTotales = computed(() => this.cedulasData()?.totales ?? { lotes: 0, plantas: 0 });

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
      toCsvRow(headers),
      ...rows.map((r: any) => toCsvRow([
        r.concat, r.bloque, r.nave, r.cama, r.lado,
        r.variedad || '', r.flor || '', r.color || '', r.temporada || '',
        r.fecha_siembra, r.fecha_corte_luz, r.semana_pico_str, r.fecha_arranque, r.plantas,
      ])),
    ];
    downloadCsv(lines.join('\n'), 'siembra_actual_cedulas.csv', true);
  }

  safeHtml(html: string): SafeHtml {
    return this.sanitizer.bypassSecurityTrustHtml(html || '');
  }

  readonly cedFiltrosOpen = signal(false);
  readonly cedFiltrosCount = computed(() => {
    let n = 0;
    if (this.cedQ().trim()) n++;
    if (this.cedFechaDesde()) n++;
    if (this.cedFechaHasta()) n++;
    if (this.cedBloque()) n++;
    if (this.cedVariedad()) n++;
    return n;
  });

  abrirVisorCedulas(): void {
    this.visorAbierto.set(true);
  }

  imprimirVisor(): void {
    if (this.pdfLoading()) return;
    this.pdfLoading.set(true);
    this.api.descargarCedulasPdf(
      this.cedBloque() || undefined,
      this.cedVariedad() || undefined,
      this.cedQ() || undefined,
      this.cedFechaDesde() || undefined,
      this.cedFechaHasta() || undefined,
    ).subscribe({
      next: (blob) => {
        this.pdfLoading.set(false);
        const url = URL.createObjectURL(blob);
        const iframe = document.createElement('iframe');
        iframe.style.position = 'fixed';
        iframe.style.right = '0';
        iframe.style.bottom = '0';
        iframe.style.width = '0';
        iframe.style.height = '0';
        iframe.style.border = '0';
        iframe.src = url;
        iframe.onload = () => {
          setTimeout(() => {
            try {
              iframe.contentWindow?.focus();
              iframe.contentWindow?.print();
            } finally {
              setTimeout(() => {
                URL.revokeObjectURL(url);
                iframe.remove();
              }, 3000);
            }
          }, 150);
        };
        document.body.appendChild(iframe);
      },
      error: () => {
        this.pdfLoading.set(false);
        this.toast.error('No se pudo generar el PDF 9,5 × 5,5 cm para imprimir.');
      },
    });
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
        downloadBlob(blob, `Cedulas_Camas_${this.cedBloque() || 'Todas'}.pdf`);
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
    const hdr = toCsvRow(['Bloque', 'Nave', 'Cama_ID', 'Lado', 'Area_m2', 'Activa', 'Semana_Baja']);
    const body = rows.map(c => toCsvRow([c['Bloque'], c['Nave'], c['Cama_ID'], c['Lado'], c['Area_m2'], c['Activa'], c['Semana_Baja'] || '']));
    downloadCsv([hdr, ...body].join('\n'), 'maestro_camas.csv', true);
  }

  readonly b07ModalOpen = signal(false);
  readonly b07Data = signal<{ camas: any[]; variedades: any[]; ocupadas: number; total_camas: number } | null>(null);
  readonly b07Saving = signal(false);
  readonly b07Msg = signal('');
  readonly b07Cama = signal(1);
  readonly b07Parcial = signal(false);
  readonly b07ProximaLibre = computed(() => (this.b07Data()?.camas || []).find(c => !c.ocupada)?.cama ?? 0);
  readonly b07VariedadId = signal(0);
  readonly b07Fecha = signal(new Date().toISOString().slice(0, 10));
  readonly b07Plantas = signal(5200);
  readonly b07Area = signal(0);

  abrirBloque07(): void {
    this.b07Msg.set('');
    this.b07Parcial.set(false);
    this.b07ModalOpen.set(true);
    this.cargarBloque07();
  }

  cargarBloque07(): void {
    this.api.getBloque07().subscribe({
      next: (res) => {
        this.b07Data.set(res);
        const libre = (res?.camas || []).find((c: any) => !c.ocupada)?.cama;
        if (libre) this.b07Cama.set(libre);
      },
      error: () => this.b07Msg.set('Error cargando Bloque 07'),
    });
  }

  registrarSiembraB07(): void {
    if (!this.b07VariedadId() || this.b07Plantas() <= 0 || !this.b07Fecha()) {
      this.b07Msg.set('Completa variedad, fecha y plantas');
      return;
    }
    this.b07Saving.set(true);
    this.b07Msg.set('');
    this.api.registrarBloque07({
      cama: this.b07Parcial() ? this.b07Cama() : this.b07ProximaLibre(),
      es_parcial: this.b07Parcial(),
      variedad_id: this.b07VariedadId(),
      fecha_siembra: this.b07Fecha(),
      plantas_sembradas: this.b07Plantas(),
      area_m2: Number(this.b07Area() || 0),
    }).subscribe({
      next: () => {
        this.b07Saving.set(false);
        this.b07Parcial.set(false);
        this.b07Msg.set('Siembra registrada y proyectada');
        this.cargarBloque07();
        this.cargarOcupacion();
      },
      error: (err) => {
        this.b07Saving.set(false);
        this.b07Msg.set(err?.error?.detail || 'Error al registrar');
      },
    });
  }

  finalizarSiembraB07(siembraId: number): void {
    this.b07Saving.set(true);
    this.api.finalizarBloque07(siembraId).subscribe({
      next: () => {
        this.b07Saving.set(false);
        this.b07Msg.set('Cama finalizada');
        this.cargarBloque07();
        this.cargarOcupacion();
      },
      error: (err) => {
        this.b07Saving.set(false);
        this.b07Msg.set(err?.error?.detail || 'Error al finalizar');
      },
    });
  }
}

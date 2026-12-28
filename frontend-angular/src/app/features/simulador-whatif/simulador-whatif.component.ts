import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { Subject, catchError, debounceTime, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { downloadBlob, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-simulador-whatif',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent, IbcsChartWrapperComponent],
  template: `
    <div class="sim-page">
      <div class="apex-card sim-toolbar">
        <div class="sim-tabs">
          <button type="button" class="apex-btn" [class.primary]="tab() === 'whatif'" (click)="tab.set('whatif')">
            Simulador What-If
          </button>
          <button type="button" class="apex-btn" [class.primary]="tab() === 'per'" (click)="abrirPer()">
            Auditoría PER 4 / PER 1 · Banda 95–110%
          </button>
          @if (contextoSede(); as ctx) {
            <span class="tramo-pill">{{ ctx.num_tramos }} Tramos · {{ ctx.es_perenne ? 'Perenne' : 'Ciclo Corto' }}</span>
          }
        </div>
        <div class="sim-links">
          <a routerLink="/balance-sop" class="apex-btn">Balance S&amp;OP</a>
          <a routerLink="/actas" class="apex-btn">Plan Maestro &amp; MVA</a>
        </div>
      </div>

      @if (tab() === 'whatif') {
        <div class="sim-layout">
          <aside class="apex-card sim-controls">
            <div class="ctrl-head">
              <h3>Tipo de Escenario</h3>
              <button type="button" class="apex-btn" (click)="resetEscenario()">Restablecer</button>
            </div>

            <div class="mode-seg" [class.four-cols]="!contextoSede()?.es_perenne" role="tablist" aria-label="Tipo de Escenario What-If">
              <button type="button" [class.active]="tipoEscenario() === 'clima_capacidad'" (click)="cambiarEscenario('clima_capacidad')">Clima &amp; Demanda</button>
              <button type="button" [class.active]="tipoEscenario() === 'contingencia_mva'" (click)="cambiarEscenario('contingencia_mva')">Contingencia MVA</button>
              <button type="button" [class.active]="tipoEscenario() === 'arranque_fitosanitario'" (click)="cambiarEscenario('arranque_fitosanitario')">Arranque / Fito</button>
              @if (!contextoSede()?.es_perenne) {
                <button type="button" [class.active]="tipoEscenario() === 'no_siembra_tramo2'" (click)="cambiarEscenario('no_siembra_tramo2')">No Siembra T2</button>
              }
            </div>

            @if (tipoEscenario() === 'clima_capacidad') {
              <label class="ctrl-fld">
                <div class="ctrl-lbl">
                  <span>Anomalía Térmica (°C)</span>
                  <strong class="tabular-nums">{{ deltaTemp > 0 ? '+' : '' }}{{ deltaTemp }} °C</strong>
                </div>
                <input type="range" min="-5" max="5" step="0.5" [(ngModel)]="deltaTemp" (ngModelChange)="simular()" />
                <small>Calor adelanta cosecha; frío retrasa curvas GDD.</small>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl">
                  <span>Variación Demanda / Meta (%)</span>
                  <strong class="tabular-nums">{{ variacionDemanda > 0 ? '+' : '' }}{{ variacionDemanda }}%</strong>
                </div>
                <input type="range" min="-30" max="50" step="5" [(ngModel)]="variacionDemanda" (ngModelChange)="simular()" />
                <small>Evalúa camas requeridas y % ocupación vs. capacidad instalada ({{ fmtInt(contextoSede()?.capacidad_instalada_camas || 0) }} camas).</small>
              </label>

              <div class="mix-box">
                <span class="mix-title">Mezcla Dinámica por Especie (%)</span>
                @for (esp of especiesActivas(); track esp) {
                  <label class="ctrl-fld compact">
                    <div class="ctrl-lbl">
                      <span>{{ esp }}</span>
                      <strong class="tabular-nums">{{ getMixVal(esp) > 0 ? '+' : '' }}{{ getMixVal(esp) }}%</strong>
                    </div>
                    <input type="range" min="-40" max="40" step="5" [ngModel]="getMixVal(esp)" (ngModelChange)="setMixVal(esp, $event)" />
                  </label>
                } @empty {
                  <small>Sin especies activas configuradas en esta sede.</small>
                }
              </div>
            } @else if (tipoEscenario() === 'contingencia_mva') {
              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Temporada</span></div>
                <select [(ngModel)]="mvaTemporada" (ngModelChange)="simular()">
                  @for (t of opciones()?.temporadas || ['EVERYDAY']; track t) {
                    <option [value]="t">{{ t }}</option>
                  }
                </select>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Grupo Flor · Color</span></div>
                <select [(ngModel)]="mvaGrupoColor" (ngModelChange)="simular()">
                  <option value="">Todos / Según variedad</option>
                  @for (g of opciones()?.grupos_color || []; track g) {
                    <option [value]="g">{{ g }}</option>
                  }
                </select>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Variedad Saliente</span></div>
                <input type="text" list="sim-vars-list" [(ngModel)]="mvaVarSaliente" (ngModelChange)="simular()" placeholder="Ej. Phoenix Eagle" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Variedad Entrante (Comercial / BackUp)</span></div>
                <input type="text" list="sim-vars-list" [(ngModel)]="mvaVarEntrante" (ngModelChange)="simular()" placeholder="Ej. Redbone" />
              </label>

              <datalist id="sim-vars-list">
                @for (v of opciones()?.variedades || []; track v.nombre) {
                  <option [value]="v.nombre">{{ v.flor }} · {{ v.color }} ({{ v.status }})</option>
                }
              </datalist>

              <label class="ctrl-fld">
                <div class="ctrl-lbl">
                  <span>% Reemplazo en MVA</span>
                  <strong class="tabular-nums">{{ mvaPctReemplazo }}%</strong>
                </div>
                <input type="range" min="10" max="100" step="10" [(ngModel)]="mvaPctReemplazo" (ngModelChange)="simular()" />
              </label>

              @if (simData()?.mva_propuesta) {
                <button type="button" class="apex-btn primary" (click)="aplicarMvaEnActas()">
                  Aplicar cambio al MVA / Acta
                </button>
              }
            } @else if (tipoEscenario() === 'arranque_fitosanitario') {
              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Bloque afectado</span></div>
                <select [(ngModel)]="arrBloque" (ngModelChange)="cargarSiembrasBloque()">
                  <option value="">Todos los bloques</option>
                  @for (b of opciones()?.bloques || []; track b) {
                    <option [value]="b">Bloque {{ b }}</option>
                  }
                </select>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Semana Siembra (filtro opcional)</span></div>
                <input type="text" [(ngModel)]="arrSemSiembraFlt" (ngModelChange)="cargarSiembrasBloque()" placeholder="Ej. 202701" />
              </label>

              @if (siembrasBloque().length > 0) {
                <div class="mix-box">
                  <div class="ctrl-lbl">
                    <span class="mix-title">Camas Activas ({{ selectedSiembraIds().length }} sel.)</span>
                    @if (selectedSiembraIds().length > 0) {
                      <button type="button" class="mini-lnk" (click)="limpiarCamasSel()">Limpiar</button>
                    }
                  </div>
                  <div class="beds-list">
                    @for (sb of siembrasBloque(); track sb.siembra_id) {
                      <label class="bed-item">
                        <input type="checkbox" [checked]="isBedSelected(sb.siembra_id)" (change)="toggleBed(sb.siembra_id)" />
                        <span><strong>{{ sb.cama_label }}</strong> · {{ sb.variedad }} ({{ fmtInt(sb.tallos_estimados) }} t · S{{ sb.semana_siembra }})</span>
                      </label>
                    }
                  </div>
                </div>
              } @else {
                <label class="ctrl-fld">
                  <div class="ctrl-lbl"><span>Camas a arrancar (manual)</span><strong>{{ arrCamas }}</strong></div>
                  <input type="number" min="0" max="500" step="1" [(ngModel)]="arrCamas" (ngModelChange)="simular()" />
                </label>
              }

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Semana Arranque (YYYYWW)</span></div>
                <input type="text" [(ngModel)]="arrSemana" (ngModelChange)="simular()" placeholder="Ej. 202704" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Semana Resiembra (opcional)</span></div>
                <input type="text" [(ngModel)]="arrSemResiembra" (ngModelChange)="simular()" placeholder="Ej. 202706" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Variedad Resiembra (opcional)</span></div>
                <input type="text" list="sim-vars-list" [(ngModel)]="arrVarResiembra" (ngModelChange)="simular()" placeholder="Misma u otra" />
              </label>
            } @else {
              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Semana Pedido / Siembra (Tramo 2)</span></div>
                <input type="text" [(ngModel)]="nsSemanaPedido" (ngModelChange)="simular()" placeholder="Ej. 202710" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Variedad / Flor a descartar</span></div>
                <input type="text" list="sim-vars-list" [(ngModel)]="nsVariedad" (ngModelChange)="simular()" placeholder="Ej. Phoenix Eagle" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Camas a descartar (no sembrar)</span><strong>{{ nsCamas }}</strong></div>
                <input type="number" min="0" max="500" step="1" [(ngModel)]="nsCamas" (ngModelChange)="simular()" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Esquejes a descartar (opcional)</span><strong>{{ fmtInt(nsEsquejes) }}</strong></div>
                <input type="number" min="0" max="2000000" step="500" [(ngModel)]="nsEsquejes" (ngModelChange)="simular()" />
                <small>Si camas es 0, calcula camas liberadas desde los esquejes.</small>
              </label>
            }

            <label class="ctrl-fld">
              <div class="ctrl-lbl"><span>Horizonte</span><strong>{{ horizonte }} sem</strong></div>
              <select [(ngModel)]="horizonte" (ngModelChange)="simular()">
                <option [ngValue]="13">13 semanas (Corto Plazo)</option>
                <option [ngValue]="24">24 semanas (Mediano Plazo)</option>
                <option [ngValue]="36">36 semanas</option>
                <option [ngValue]="52">52 semanas (Anual)</option>
              </select>
            </label>
          </aside>

          <div class="sim-results">
            @if (loadingSim() && !simData()) {
              <div class="apex-card sim-loader"><app-sprout-loader size="md" label="Simulando escenario S&OP..." /></div>
            } @else {
              @if (simData(); as d) {
              <div class="apex-kpi-grid">
                <app-kpi-card
                  label="Oferta Simulada"
                  [value]="fmtInt(d.kpis.oferta_total_simulada)"
                  [delta]="(d.kpis.delta_tallos >= 0 ? '+' : '') + fmtInt(d.kpis.delta_tallos) + ' (' + d.kpis.delta_pct + '%)'"
                  [status]="d.kpis.delta_tallos >= 0 ? 'optimal' : 'warning'" />
                <app-kpi-card
                  label="Cobertura Global vs. Meta"
                  [value]="fmtDec1(d.kpis.cobertura_simulada_pct) + '%'"
                  [delta]="'Base: ' + fmtDec1(d.kpis.cobertura_base_pct) + '%'"
                  [status]="d.kpis.cobertura_simulada_pct >= 95 && d.kpis.cobertura_simulada_pct <= 110 ? 'optimal' : 'warning'" />
                <app-kpi-card
                  label="Ocupación Pico Requerida"
                  [value]="fmtDec1(d.kpis.ocupacion_requerida_pico_pct || 0) + '%'"
                  [delta]="d.kpis.alerta_sobrecapacidad ? ('Sobrecapacidad: ' + d.kpis.semanas_sobrecapacidad + ' sem.') : (fmtDec1(d.kpis.camas_requeridas_pico || 0) + ' / ' + fmtInt(d.kpis.capacidad_instalada_camas || 0) + ' camas')"
                  [status]="d.kpis.alerta_sobrecapacidad ? 'critical' : 'optimal'" />
                <app-kpi-card
                  label="Brecha Neta Simulada"
                  [value]="(d.kpis.brecha_simulada >= 0 ? '+' : '') + fmtInt(d.kpis.brecha_simulada)"
                  [delta]="'Banda: ' + d.kpis.semanas_en_banda_simulada + '/' + d.kpis.semanas_totales + ' sem.'"
                  [status]="d.kpis.brecha_simulada >= 0 ? 'optimal' : 'critical'" />
              </div>

              @if (d.kpis.alerta_sobrecapacidad) {
                <div class="apex-card overcap-alert">
                  <strong>Alerta de Sobrecapacidad (&gt;100%):</strong>
                  <span>La meta simulada exige hasta <b>{{ fmtDec1(d.kpis.ocupacion_requerida_pico_pct) }}%</b> ({{ fmtDec1(d.kpis.camas_requeridas_pico) }} camas vs. {{ fmtInt(d.kpis.capacidad_instalada_camas) }} instaladas) durante {{ d.kpis.semanas_sobrecapacidad }} semana(s).</span>
                </div>
              }

              @if (d.comparativo_tecnico; as ct) {
                <div class="apex-card mva-summary">
                  <strong>Comparativo Técnico ({{ ct.variedad_saliente }} → {{ ct.variedad_entrante }} · {{ ct.status_entrante }}):</strong>
                  <span>Δ Ciclo: <b>{{ ct.delta_dias_ciclo > 0 ? '+' : '' }}{{ ct.delta_dias_ciclo }} d</b></span>
                  <span>Δ Prod/m²: <b>{{ ct.delta_productividad_m2 > 0 ? '+' : '' }}{{ ct.delta_productividad_m2 }}</b></span>
                  <span>Δ Aprov: <b>{{ ct.delta_aprovechamiento_pct > 0 ? '+' : '' }}{{ ct.delta_aprovechamiento_pct }}%</b></span>
                  <span>Δ Luces: <b>{{ ct.delta_dias_luces > 0 ? '+' : '' }}{{ ct.delta_dias_luces }} d</b></span>
                  @if (d.impacto_sop; as is) {
                    <span>Δ Camas: <b>{{ is.delta_camas_requeridas }}</b></span>
                    @if (!d.contexto_sede?.es_perenne) {
                      <span>Δ Esquejes: <b>{{ fmtInt(is.delta_esquejes_propagacion) }}</b></span>
                    }
                  }
                </div>
              }

              @if (d.arranque_resumen; as ar) {
                <div class="apex-card mva-summary">
                  <strong>Arranque ({{ ar.camas_liberadas }} camas liberadas · {{ ar.semana_arranque }}):</strong>
                  <span>Recorte en cosecha: <b>-{{ fmtInt(ar.recorte_t1_tallos) }} tallos</b></span>
                  @if ((ar.camas_detalle || []).length > 0) {
                    <span>Camas: <b>{{ ar.camas_detalle.join(', ') }}</b></span>
                  }
                  @if (ar.semana_resiembra) {
                    <span>Resiembra {{ ar.semana_resiembra }} ({{ ar.variedad_resiembra }}) → Pico {{ ar.semana_pico_recuperacion || 'fuera horizonte' }}: <b>+{{ fmtInt(ar.recuperacion_tallos) }} tallos</b></span>
                  }
                </div>
              }

              @if (d.no_siembra_resumen; as ns) {
                <div class="apex-card mva-summary">
                  <strong>No Siembra T2 ({{ ns.semana_pedido }} · {{ ns.variedad }}):</strong>
                  <span>Camas liberadas: <b>{{ ns.camas_liberadas }}</b> ({{ fmtInt(ns.esquejes_descartados) }} esq.)</span>
                  <span>Impacto cosecha ({{ ns.semana_cosecha_impactada || 'fuera horizonte' }}): <b>-{{ fmtInt(ns.impacto_tallos) }} tallos</b></span>
                </div>
              }

              <app-ibcs-chart-wrapper
                title="Comparativo What-If: Oferta Base vs. Simulada vs. Meta"
                subtitle="Clonación en memoria sin alterar la proyección oficial"
                [options]="chartOptions()"
                fluidHeight="clamp(180px, 23vh, 250px)" />

              <div class="apex-card sim-tbl-card">
                <div class="tbl-head">
                  <strong>Detalle Semanal &amp; Capacidad Instalada</strong>
                  <span class="hint-txt">Desplazamiento aplicado: {{ d.parametros.shift_semanas }} semana(s)</span>
                </div>
                <div class="apex-table-wrap sim-tbl-wrap">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr>
                        <th>Semana</th>
                        <th>Tramo</th>
                        <th class="num">Oferta Base</th>
                        <th class="num">Oferta Sim.</th>
                        <th class="num">Meta Sim.</th>
                        <th class="num">Camas Req.</th>
                        <th class="num">% Ocup.</th>
                        <th class="num">Cob. Sim.</th>
                        <th>Diagnóstico</th>
                      </tr>
                    </thead>
                    <tbody>
                      @for (r of d.serie || []; track r.semana_num) {
                        <tr>
                          <td><strong>{{ r.semana }}</strong></td>
                          <td>{{ r.tramo }}</td>
                          <td class="num tabular-nums">{{ fmtInt(r.oferta_base) }}</td>
                          <td class="num tabular-nums"><strong>{{ fmtInt(r.oferta_simulada) }}</strong></td>
                          <td class="num tabular-nums">{{ fmtInt(r.plan_maestro) }}</td>
                          <td class="num tabular-nums">{{ fmtDec1(r.camas_requeridas || 0) }}</td>
                          <td class="num tabular-nums" [class.overcap-txt]="r.sobrecapacidad">
                            {{ r.ocupacion_requerida_pct !== null && r.ocupacion_requerida_pct !== undefined ? fmtDec1(r.ocupacion_requerida_pct) + '%' : '—' }}
                          </td>
                          <td class="num tabular-nums">{{ fmtDec1(r.cobertura_simulada_pct) }}%</td>
                          <td><app-status-badge [label]="r.diagnostico" [status]="r.status" /></td>
                        </tr>
                      } @empty {
                        <tr><td colspan="9" class="u-empty-cell">Sin semanas proyectadas para simular.</td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              </div>
              }
            }
          </div>
        </div>
      } @else {
        @if (loadingPer()) {
          <div class="apex-card sim-loader"><app-sprout-loader size="md" label="Consultando snapshots PER 4 / PER 1..." /></div>
        } @else {
          @if (perData(); as p) {
          <div class="apex-kpi-grid">
            <app-kpi-card label="Semanas con Snapshot" [value]="fmtInt(p.kpis.semanas_snapshot)" delta="PER 4 / PER 1" status="neutral" />
            <app-kpi-card label="Semanas con Real" [value]="fmtInt(p.kpis.semanas_con_real)" delta="Conciliadas" status="optimal" />
            <app-kpi-card
              label="En Banda 95–110%"
              [value]="p.kpis.en_banda_95_110 + ' (' + fmtDec1(p.kpis.pct_en_banda) + '%)'"
              delta="Meta precisión S&OP"
              [status]="p.kpis.pct_en_banda >= 70 ? 'optimal' : 'warning'" />
            <app-kpi-card label="Snapshots Sellados" [value]="fmtInt(p.kpis.snapshots_sellados)" delta="SELLADO_SABADO" status="sealed" />
          </div>

          <div class="apex-card sim-tbl-card">
            <div class="tbl-head">
              <strong>Auditoría Semanal PER 4 (W+4) vs. PER 1 vs. Recepción Real</strong>
              <div class="sim-links">
                <button type="button" class="apex-btn" (click)="exportarPerExcel()">Exportar .xlsx</button>
                <a routerLink="/actas" class="apex-btn">Ir a Plan Maestro &amp; MVA</a>
              </div>
            </div>
            <div class="apex-table-wrap sim-tbl-wrap">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Sem. Objetivo</th>
                    <th>Corte PER 4</th>
                    <th class="num">Tallos PER 4</th>
                    <th>Corte PER 1</th>
                    <th class="num">Tallos PER 1</th>
                    <th class="num">Real Cosechado</th>
                    <th class="num">% Cumpl. PER 4</th>
                    <th>Banda 95–110%</th>
                    <th>Cierre</th>
                  </tr>
                </thead>
                <tbody>
                  @for (r of p.registros || []; track r.semana_objetivo) {
                    <tr>
                      <td><strong>{{ r.semana_objetivo }}</strong></td>
                      <td>{{ r.corte_per4 }}</td>
                      <td class="num tabular-nums">{{ fmtInt(r.tallos_per4) }}</td>
                      <td>{{ r.corte_per1 }}</td>
                      <td class="num tabular-nums">{{ fmtInt(r.tallos_per1) }}</td>
                      <td class="num tabular-nums">{{ r.tallos_reales > 0 ? fmtInt(r.tallos_reales) : '-' }}</td>
                      <td class="num tabular-nums">{{ r.cumplimiento_per4_pct !== null ? fmtDec1(r.cumplimiento_per4_pct) + '%' : '-' }}</td>
                      <td><app-status-badge [label]="r.diagnostico" [status]="r.status" /></td>
                      <td>
                        <app-status-badge
                          [label]="r.estado_cierre === 'SELLADO_SABADO' ? 'Sellado' : 'Provisional'"
                          [status]="r.estado_cierre === 'SELLADO_SABADO' ? 'sealed' : 'neutral'" />
                      </td>
                    </tr>
                  } @empty {
                    <tr><td colspan="9" class="u-empty-cell">No hay snapshots PER 4 registrados todavía en esta finca.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
          }
        }
      }
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; }
    .sim-page { display: flex; flex-direction: column; gap: 10px; flex: 1 1 0%; min-height: 0; }
    .sim-toolbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; flex-shrink: 0; }
    .sim-tabs, .sim-links { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
    .tramo-pill { font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 999px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); color: var(--text-secondary); }
    .sim-layout { display: grid; grid-template-columns: 310px minmax(0, 1fr); gap: 12px; align-items: stretch; flex: 1 1 0%; min-height: 0; }
    .sim-controls { display: flex; flex-direction: column; gap: 10px; overflow-y: auto; max-height: 100%; }
    .ctrl-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; h3 { margin: 0; font-size: 13.5px; font-weight: 700; } }
    .mode-seg { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid var(--border-subtle); border-radius: 7px; overflow: hidden; background: var(--bg-subtle); flex-shrink: 0; }
    .mode-seg.four-cols { grid-template-columns: repeat(4, 1fr); }
    .mode-seg button { border: 0; background: transparent; padding: 6px 3px; font-size: 10px; font-weight: 600; color: var(--text-muted); cursor: pointer; }
    .mode-seg button.active { background: var(--tp-brand-primary); color: var(--text-inverse); }
    .ctrl-fld {
      display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--text-secondary);
      small { font-size: 11px; color: var(--text-muted); line-height: 1.3; }
      input[type="range"] { width: 100%; accent-color: var(--tp-brand-primary); cursor: pointer; }
      select, input[type="text"], input[type="number"] {
        height: 30px; padding: 0 8px; border-radius: 7px; border: 1px solid var(--border-strong);
        background: var(--bg-subtle); color: var(--text-primary); font-size: 12px;
      }
    }
    .ctrl-lbl { display: flex; justify-content: space-between; gap: 8px; font-weight: 600; strong { color: var(--tp-brand-primary); } }
    .mix-box {
      display: flex; flex-direction: column; gap: 8px; padding: 10px; border-radius: 9px;
      background: var(--bg-subtle); border: 1px solid var(--border-subtle);
    }
    .mix-title { font-size: 11.5px; font-weight: 700; color: var(--text-primary); }
    .beds-list { max-height: 140px; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; }
    .bed-item { display: flex; align-items: flex-start; gap: 6px; font-size: 11px; cursor: pointer; color: var(--text-secondary); }
    .mini-lnk { border: 0; background: transparent; color: var(--tp-brand-primary); font-size: 11px; cursor: pointer; padding: 0; }
    .overcap-alert {
      display: flex; gap: 8px; align-items: center; padding: 8px 12px; font-size: 12px; flex-shrink: 0;
      border-left: 3px solid var(--tp-state-critical); color: var(--tp-state-critical);
    }
    .overcap-txt { color: var(--tp-state-critical); font-weight: 700; }
    .mva-summary { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; font-size: 12px; padding: 8px 12px; flex-shrink: 0; }
    .sim-results { display: flex; flex-direction: column; gap: 10px; min-width: 0; min-height: 0; height: 100%; }
    .sim-loader { display: flex; justify-content: center; padding: 36px; }
    .sim-tbl-card { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 170px; }
    .tbl-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; flex-shrink: 0; }
    .hint-txt { font-size: 11.5px; color: var(--text-muted); }
    .sim-tbl-wrap { flex: 1 1 0%; min-height: 0; overflow: auto; }
    @media (max-width: 980px) { :host, .sim-page, .sim-layout, .sim-results { height: auto; min-height: auto; } .sim-layout { grid-template-columns: 1fr; } .sim-tbl-wrap { max-height: 420px; } }
  `],
})
export class SimuladorWhatIfComponent implements OnInit {
  private readonly api = inject(SopApiService);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly simTrigger$ = new Subject<void>();

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly tab = signal<'whatif' | 'per'>('whatif');
  readonly tipoEscenario = signal<'clima_capacidad' | 'contingencia_mva' | 'arranque_fitosanitario' | 'no_siembra_tramo2'>('clima_capacidad');
  readonly loadingSim = signal(false);
  readonly loadingPer = signal(false);
  readonly simData = signal<any>(null);
  readonly perData = signal<any>(null);
  readonly opciones = signal<any>(null);
  readonly siembrasBloque = signal<any[]>([]);
  readonly selectedSiembraIds = signal<number[]>([]);

  readonly contextoSede = computed(() => this.simData()?.contexto_sede || this.opciones()?.contexto_sede || null);
  readonly especiesActivas = computed<string[]>(() => this.opciones()?.contexto_sede?.especies_activas || this.simData()?.contexto_sede?.especies_activas || []);

  horizonte = 24;
  deltaTemp = 0;
  variacionDemanda = 0;
  mixDeltas: Record<string, number> = {};

  mvaTemporada = 'EVERYDAY';
  mvaGrupoColor = '';
  mvaVarSaliente = '';
  mvaVarEntrante = '';
  mvaPctReemplazo = 100;

  arrBloque = '';
  arrSemSiembraFlt = '';
  arrVariedad = '';
  arrCamas = 0;
  arrSemana = '';
  arrSemResiembra = '';
  arrVarResiembra = '';

  nsSemanaPedido = '';
  nsVariedad = '';
  nsCamas = 0;
  nsEsquejes = 0;

  readonly chartOptions = computed<EChartsOption>(() => {
    const d = this.simData();
    const serie = d?.serie || [];
    const cats = serie.map((r: any) => r.semana);
    const base = serie.map((r: any) => r.oferta_base);
    const sim = serie.map((r: any) => r.oferta_simulada);
    const plan = serie.map((r: any) => r.plan_maestro);
    return {
      tooltip: { trigger: 'axis' },
      legend: { data: ['Oferta Simulada', 'Oferta Base', 'Meta / Plan'], bottom: 0 },
      grid: { left: 56, right: 20, top: 24, bottom: 40 },
      xAxis: { type: 'category', data: cats },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => fmtInt(v) } },
      series: [
        { name: 'Oferta Simulada', type: 'bar', data: sim, itemStyle: { color: 'var(--tp-series-primary)' } },
        { name: 'Oferta Base', type: 'line', data: base, lineStyle: { type: 'dashed', width: 2 }, itemStyle: { color: 'var(--tp-series-secondary)' } },
        { name: 'Meta / Plan', type: 'line', data: plan, lineStyle: { width: 2.2 }, itemStyle: { color: 'var(--tp-state-warn)' } },
      ],
    };
  });

  ngOnInit(): void {
    this.api.getWhatIfOpciones().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (ops) => {
        this.opciones.set(ops);
        this.siembrasBloque.set(ops?.siembras_activas || []);
      },
      error: () => {},
    });

    this.simTrigger$.pipe(
      debounceTime(160),
      switchMap(() =>
        this.api.simularWhatIf({
          tipo_escenario: this.tipoEscenario(),
          horizonte: this.horizonte,
          delta_temp_c: this.deltaTemp,
          variacion_demanda_pct: this.variacionDemanda,
          mix_flor_deltas: this.mixDeltas,
          temporada: this.mvaTemporada,
          grupo_color: this.mvaGrupoColor,
          variedad_saliente: this.mvaVarSaliente,
          variedad_entrante: this.mvaVarEntrante,
          pct_reemplazo: this.mvaPctReemplazo,
          bloque: this.arrBloque,
          variedad: this.tipoEscenario() === 'no_siembra_tramo2' ? this.nsVariedad : this.arrVariedad,
          camas_arranque: this.arrCamas,
          semana_arranque: this.arrSemana,
          semana_resiembra: this.arrSemResiembra,
          variedad_resiembra: this.arrVarResiembra,
          siembra_ids: this.selectedSiembraIds(),
          semana_pedido: this.nsSemanaPedido,
          camas_descarte: this.nsCamas,
          esquejes_descarte: this.nsEsquejes,
        }).pipe(
          catchError((err) => {
            this.loadingSim.set(false);
            this.toast.error(err?.error?.detail || 'Error ejecutando simulación What-If');
            return of(null);
          }),
        ),
      ),
      takeUntilDestroyed(this.destroyRef),
    ).subscribe((r) => {
      if (r) {
        this.simData.set(r);
        this.loadingSim.set(false);
      }
    });
    this.simular();
  }

  cargarSiembrasBloque(): void {
    this.selectedSiembraIds.set([]);
    this.api.getWhatIfSiembrasActivas(this.arrBloque || undefined, this.arrSemSiembraFlt || undefined)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: (res) => {
          this.siembrasBloque.set(res?.siembras || []);
          this.simular();
        },
        error: () => {},
      });
  }

  isBedSelected(id: number): boolean {
    return this.selectedSiembraIds().includes(id);
  }

  toggleBed(id: number): void {
    const cur = this.selectedSiembraIds();
    this.selectedSiembraIds.set(cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]);
    this.simular();
  }

  limpiarCamasSel(): void {
    this.selectedSiembraIds.set([]);
    this.simular();
  }

  getMixVal(esp: string): number {
    return this.mixDeltas[esp.toLowerCase()] || 0;
  }

  setMixVal(esp: string, val: number): void {
    this.mixDeltas[esp.toLowerCase()] = Number(val || 0);
    this.simular();
  }

  cambiarEscenario(modo: 'clima_capacidad' | 'contingencia_mva' | 'arranque_fitosanitario' | 'no_siembra_tramo2'): void {
    this.tipoEscenario.set(modo);
    this.simular();
  }

  resetEscenario(): void {
    this.deltaTemp = 0;
    this.variacionDemanda = 0;
    this.mixDeltas = {};
    this.mvaGrupoColor = '';
    this.mvaVarSaliente = '';
    this.mvaVarEntrante = '';
    this.mvaPctReemplazo = 100;
    this.arrBloque = '';
    this.arrSemSiembraFlt = '';
    this.arrVariedad = '';
    this.arrCamas = 0;
    this.arrSemana = '';
    this.arrSemResiembra = '';
    this.arrVarResiembra = '';
    this.selectedSiembraIds.set([]);
    this.nsSemanaPedido = '';
    this.nsVariedad = '';
    this.nsCamas = 0;
    this.nsEsquejes = 0;
    this.simular();
  }

  simular(): void {
    this.loadingSim.set(true);
    this.simTrigger$.next();
  }

  aplicarMvaEnActas(): void {
    const prop = this.simData()?.mva_propuesta;
    if (!prop) return;
    this.router.navigate(['/actas'], { queryParams: { tab: 'mva', ...prop } });
  }

  abrirPer(): void {
    this.tab.set('per');
    if (this.perData()) return;
    this.loadingPer.set(true);
    this.api.getPerAuditoria(24).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.perData.set(r);
        this.loadingPer.set(false);
      },
      error: (err) => {
        this.loadingPer.set(false);
        this.toast.error(err?.error?.detail || 'Error consultando auditoría PER 4 / PER 1');
      },
    });
  }

  exportarPerExcel(): void {
    this.api.exportPerAuditoriaExcel(24).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (blob) => downloadBlob(blob, 'Auditoria_PER4_PER1.xlsx'),
      error: () => this.toast.error('No se pudo exportar Auditoría PER 4 / PER 1'),
    });
  }
}

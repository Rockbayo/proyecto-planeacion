import { ChangeDetectionStrategy, Component, DestroyRef, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { Subject, catchError, debounceTime, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { chartTheme, crispTooltip, fmtDec1, fmtInt } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { IbcsChartWrapperComponent } from '../../shared/ibcs-chart-wrapper/ibcs-chart-wrapper.component';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-simulador-whatif',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent, SproutLoaderComponent, IbcsChartWrapperComponent],
  template: `
    <div class="sim-page">
      <div class="apex-card sim-topbar">
        <div class="sim-modes" role="tablist" aria-label="Tipo de Escenario What-If">
          <button type="button" class="mode-pill" [class.active]="tipoEscenario() === 'clima_capacidad'" (click)="cambiarEscenario('clima_capacidad')">Clima &amp; Demanda</button>
          <button type="button" class="mode-pill" [class.active]="tipoEscenario() === 'contingencia_mva'" (click)="cambiarEscenario('contingencia_mva')">Contingencia MVA</button>
          <button type="button" class="mode-pill" [class.active]="tipoEscenario() === 'arranque_fitosanitario'" (click)="cambiarEscenario('arranque_fitosanitario')">Arranque / Fito</button>
          @if (!contextoSede()?.es_perenne) {
            <button type="button" class="mode-pill" [class.active]="tipoEscenario() === 'no_siembra_tramo2'" (click)="cambiarEscenario('no_siembra_tramo2')">No Siembra T2</button>
          }
        </div>
        <div class="sim-top-tools">
          @if (contextoSede(); as ctx) {
            <span class="tramo-pill">{{ ctx.num_tramos }} Tramos · {{ ctx.es_perenne ? 'Perenne' : 'Ciclo Corto' }}</span>
          }
          <label class="hz-inline">
            <span>Horizonte</span>
            <select [(ngModel)]="horizonte" (ngModelChange)="simular()">
              <option [ngValue]="13">13 sem</option>
              <option [ngValue]="24">24 sem</option>
              <option [ngValue]="36">36 sem</option>
              <option [ngValue]="52">52 sem</option>
            </select>
          </label>
          <button type="button" class="apex-btn" (click)="resetEscenario()">Restablecer</button>
        </div>
      </div>

      <div class="sim-layout">
          <aside class="apex-card sim-controls">
            <div class="ctrl-head">
              <h3>Parámetros del Escenario</h3>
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
                <select [(ngModel)]="mvaTemporada" (ngModelChange)="onMvaContextChange()">
                  @for (t of opciones()?.temporadas || ['EVERYDAY']; track t) {
                    <option [value]="t">{{ t }}</option>
                  }
                </select>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Grupo Flor · Color</span></div>
                <select [(ngModel)]="mvaGrupoColor" (ngModelChange)="onMvaContextChange()">
                  <option value="">Todos / Según variedad</option>
                  @for (g of opciones()?.grupos_color || []; track g) {
                    <option [value]="g">{{ g }}</option>
                  }
                </select>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl">
                  <span>Variedad Saliente</span>
                  @if (mvaParticipacionActual() !== null) {
                    <strong class="tabular-nums">{{ mvaParticipacionActual() }}% MVA</strong>
                  }
                </div>
                <input type="text" list="sim-vars-salientes" [(ngModel)]="mvaVarSaliente" (ngModelChange)="onVarSalienteChange()" placeholder="Ej. Phoenix Eagle" />
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Variedad Entrante (Comercial / BackUp)</span></div>
                <input type="text" list="sim-vars-entrantes" [(ngModel)]="mvaVarEntrante" (ngModelChange)="simular()" placeholder="Ej. Redbone" />
              </label>

              <datalist id="sim-vars-salientes">
                @for (v of variedadesSalientes(); track v.nombre) {
                  <option [value]="v.nombre">{{ v.label }}</option>
                }
              </datalist>

              <datalist id="sim-vars-entrantes">
                @for (v of variedadesEntrantes(); track v.nombre) {
                  <option [value]="v.nombre">{{ v.flor }} · {{ v.color }} ({{ v.status }})</option>
                }
              </datalist>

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
                <input type="range" [min]="5" [max]="mvaParticipacionActual() || 100" step="5" [(ngModel)]="mvaPctReemplazo" (ngModelChange)="simular()" />
                @if (mvaParticipacionActual() !== null) {
                  <small>Tope según participación actual en MVA ({{ mvaParticipacionActual() }}%).</small>
                }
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
                  <option value="">Selecciona un bloque...</option>
                  @for (b of opciones()?.bloques || []; track b) {
                    <option [value]="b">Bloque {{ b }}</option>
                  }
                </select>
              </label>

              @if (arrBloque) {
                <div class="arr-subfilters">
                  <label class="ctrl-fld">
                    <div class="ctrl-lbl"><span>Lado (opc.)</span></div>
                    <select [(ngModel)]="arrLadoFlt" (ngModelChange)="limpiarCamasSel()">
                      <option value="">Todos</option>
                      @for (ld of ladosDisponibles(); track ld) {
                        <option [value]="ld">Lado {{ ld }}</option>
                      }
                    </select>
                  </label>
                  <label class="ctrl-fld">
                    <div class="ctrl-lbl"><span>Sem. Siembra (opc.)</span></div>
                    <select [(ngModel)]="arrSemSiembraFlt" (ngModelChange)="cargarSiembrasBloque()">
                      <option value="">Todas</option>
                      @for (ss of semanasSiembraBloque(); track ss) {
                        <option [value]="ss">S{{ ss }}</option>
                      }
                    </select>
                  </label>
                </div>
              }

              @if (arrBloque && siembrasBloque().length > 0) {
                <div class="mix-box">
                  <div class="ctrl-lbl">
                    <span class="mix-title">Camas ({{ selectedSiembraIds().length }}/{{ siembrasFiltradas().length }})</span>
                    <div class="bed-actions">
                      @if (selectedSiembraIds().length < siembrasFiltradas().length && siembrasFiltradas().length > 0) {
                        <button type="button" class="mini-lnk" (click)="seleccionarTodasCamas()">Todas</button>
                      }
                      @if (selectedSiembraIds().length > 0) {
                        <button type="button" class="mini-lnk" (click)="limpiarCamasSel()">Limpiar</button>
                      }
                    </div>
                  </div>
                  <div class="bed-range-row">
                    <input type="number" min="1" placeholder="Desde cama" [(ngModel)]="arrCamaDesde" (ngModelChange)="aplicarRangoCamas()" />
                    <span>a</span>
                    <input type="number" min="1" placeholder="Hasta cama" [(ngModel)]="arrCamaHasta" (ngModelChange)="aplicarRangoCamas()" />
                  </div>
                  <div class="beds-list">
                    @for (sb of siembrasFiltradas(); track sb.siembra_id) {
                      <label class="bed-item">
                        <input type="checkbox" [checked]="isBedSelected(sb.siembra_id)" (change)="toggleBed(sb.siembra_id)" />
                        <span><strong>Cama {{ sb.cama }}</strong>@if (!arrLadoFlt && sb.lado) { · Lado {{ sb.lado }} } <small class="bed-meta">· {{ sb.variedad }}</small></span>
                      </label>
                    } @empty {
                      <span class="bed-meta">Sin camas para ese filtro.</span>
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
              <div class="arr-subfilters">
                <label class="ctrl-fld">
                  <div class="ctrl-lbl"><span>Desde Semana</span></div>
                  <select [(ngModel)]="nsSemanaPedido" (ngModelChange)="simular()">
                    <option value="">Sem. actual</option>
                    @for (s of opciones()?.semanas_horizonte || []; track s) {
                      <option [value]="s">S{{ s }}</option>
                    }
                  </select>
                </label>
                <label class="ctrl-fld">
                  <div class="ctrl-lbl"><span>Hasta (opc.)</span></div>
                  <select [(ngModel)]="nsSemanaHasta" (ngModelChange)="simular()">
                    <option value="">Solo 1 sem.</option>
                    @for (s of opciones()?.semanas_horizonte || []; track s) {
                      <option [value]="s">S{{ s }}</option>
                    }
                  </select>
                </label>
              </div>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Variedad a no sembrar</span></div>
                <select [(ngModel)]="nsVariedad" (ngModelChange)="simular()">
                  <option value="">Selecciona variedad...</option>
                  @for (v of opciones()?.variedades_pedido || opciones()?.variedades || []; track v.nombre) {
                    <option [value]="v.nombre">{{ v.nombre }} · {{ v.flor }} {{ v.color }}</option>
                  }
                </select>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Camas/sem a descartar</span><strong>{{ nsCamas === 0 && nsVariedad ? 'Auto (100% var.)' : nsCamas }}</strong></div>
                <input type="number" min="0" max="500" step="1" [(ngModel)]="nsCamas" (ngModelChange)="simular()" />
                <small>Deja en 0 para simular no sembrar toda la participación de esa variedad.</small>
              </label>

              <label class="ctrl-fld">
                <div class="ctrl-lbl"><span>Esquejes a descartar (opcional)</span><strong>{{ fmtInt(nsEsquejes) }}</strong></div>
                <input type="number" min="0" max="2000000" step="500" [(ngModel)]="nsEsquejes" (ngModelChange)="simular()" />
                <small>Si camas es 0, calcula camas liberadas desde los esquejes.</small>
              </label>
            }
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
                  label="Cobertura vs. Meta"
                  [value]="fmtDec1(d.kpis.cobertura_simulada_pct) + '%'"
                  [delta]="'Base: ' + fmtDec1(d.kpis.cobertura_base_pct) + '%'"
                  [status]="d.kpis.cobertura_simulada_pct >= 95 && d.kpis.cobertura_simulada_pct <= 110 ? 'optimal' : 'warning'" />

                @if (tipoEscenario() === 'arranque_fitosanitario' && d.arranque_resumen; as ar) {
                  <app-kpi-card
                    label="Camas Liberadas"
                    [value]="fmtDec1(ar.camas_liberadas || 0)"
                    [delta]="'-' + fmtInt(ar.recorte_t1_tallos || 0) + ' tallos · ' + (ar.semana_arranque || 'T1')"
                    [status]="(ar.camas_liberadas || 0) > 0 ? 'warning' : 'neutral'" />
                } @else if (tipoEscenario() === 'no_siembra_tramo2' && d.no_siembra_resumen) {
                  <app-kpi-card
                    label="Camas Liberadas (T2)"
                    [value]="fmtDec1(d.no_siembra_resumen.camas_liberadas || 0)"
                    [delta]="'-' + fmtInt(d.no_siembra_resumen.impacto_tallos || 0) + ' t · ' + fmtInt(d.no_siembra_resumen.esquejes_descartados || 0) + ' esq.'"
                    [status]="(d.no_siembra_resumen.camas_liberadas || 0) > 0 ? 'warning' : 'neutral'" />
                } @else if (tipoEscenario() === 'contingencia_mva' && d.comparativo_tecnico) {
                  <app-kpi-card
                    label="Impacto Técnico MVA"
                    [value]="(d.comparativo_tecnico.delta_dias_ciclo > 0 ? '+' : '') + d.comparativo_tecnico.delta_dias_ciclo + ' d ciclo'"
                    [delta]="'Δ Camas: ' + (d.impacto_sop?.delta_camas_requeridas ?? 0)"
                    [status]="d.comparativo_tecnico.delta_dias_ciclo <= 0 ? 'optimal' : 'warning'" />
                } @else {
                  <app-kpi-card
                    label="Ocupación Pico Requerida"
                    [value]="fmtDec1(d.kpis.ocupacion_requerida_pico_pct || 0) + '%'"
                    [delta]="d.kpis.alerta_sobrecapacidad ? ('Sobrecapacidad: ' + d.kpis.semanas_sobrecapacidad + ' sem.') : (fmtDec1(d.kpis.camas_requeridas_pico || 0) + ' / ' + fmtInt(d.kpis.capacidad_instalada_camas || 0) + ' camas')"
                    [status]="d.kpis.alerta_sobrecapacidad ? 'critical' : 'optimal'" />
                }

                <app-kpi-card
                  label="Brecha Neta Simulada"
                  [value]="(d.kpis.brecha_simulada >= 0 ? '+' : '') + fmtInt(d.kpis.brecha_simulada)"
                  [delta]="'En banda: ' + d.kpis.semanas_en_banda_simulada + '/' + d.kpis.semanas_totales + ' sem.'"
                  [status]="d.kpis.brecha_simulada >= 0 ? 'optimal' : 'critical'" />
              </div>

              @if (tipoEscenario() === 'clima_capacidad' && d.kpis.alerta_sobrecapacidad) {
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
    </div>
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1 1 0%; min-height: 0; }
    .sim-page { display: flex; flex-direction: column; gap: 10px; flex: 1 1 0%; min-height: 0; }
    .sim-topbar { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 8px 12px; flex-shrink: 0; }
    .sim-modes { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .mode-pill { border: 1px solid var(--border-subtle); background: var(--bg-subtle); color: var(--text-secondary); padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; cursor: pointer; transition: all 140ms ease; }
    .mode-pill.active { background: var(--tp-brand-primary); border-color: var(--tp-brand-primary); color: #ffffff; }
    .sim-top-tools { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .hz-inline { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-secondary);
      select { border: 1px solid var(--border-subtle); background: var(--bg-surface); color: var(--text-primary); border-radius: 6px; padding: 5px 8px; font-size: 12px; }
    }
    .tramo-pill { font-size: 11px; font-weight: 700; padding: 4px 9px; border-radius: 999px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); color: var(--text-secondary); }
    .sim-layout { display: grid; grid-template-columns: 300px minmax(0, 1fr); gap: 12px; align-items: stretch; flex: 1 1 0%; min-height: 0; }
    .sim-controls { display: flex; flex-direction: column; gap: 10px; overflow-y: auto; max-height: 100%; }
    .ctrl-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; h3 { margin: 0; font-size: 13px; font-weight: 700; } }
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
    .bed-item { display: flex; align-items: flex-start; gap: 6px; font-size: 11px; cursor: pointer; color: var(--text-secondary); line-height: 1.3; }
    .bed-meta { color: var(--text-muted); font-size: 10.5px; }
    .arr-subfilters { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
    .bed-actions { display: flex; gap: 8px; align-items: center; }
    .bed-range-row { display: grid; grid-template-columns: 1fr auto 1fr; gap: 6px; align-items: center; font-size: 11px; color: var(--text-muted);
      input { width: 100%; border: 1px solid var(--border-subtle); background: var(--bg-surface); color: var(--text-primary); border-radius: 6px; padding: 4px 7px; font-size: 11px; }
    }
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
  readonly api = inject(SopApiService);
  private readonly router = inject(Router);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);
  private readonly simTrigger$ = new Subject<void>();

  readonly fmtInt = fmtInt;
  readonly fmtDec1 = fmtDec1;

  readonly tipoEscenario = signal<'clima_capacidad' | 'contingencia_mva' | 'arranque_fitosanitario' | 'no_siembra_tramo2'>('clima_capacidad');
  readonly loadingSim = signal(false);
  readonly simData = signal<any>(null);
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
  arrLadoFlt = '';
  arrCamaDesde: number | null = null;
  arrCamaHasta: number | null = null;
  arrSemSiembraFlt = '';
  arrVariedad = '';
  arrSemSiembra = '';
  arrCamas = 0;
  arrSemana = '';
  arrSemResiembra = '';
  arrVarResiembra = '';

  nsSemanaPedido = '';
  nsSemanaHasta = '';
  nsVariedad = '';
  nsCamas = 0;
  nsEsquejes = 0;

  readonly chartOptions = computed<EChartsOption>(() => {
    const d = this.simData();
    const dark = this.api.darkMode();
    this.api.palette();
    const { tpSecondary, tpWarn, tpCap } = chartTheme(dark);
    const serie = d?.serie || [];
    const cats = serie.map((r: any) => r.semana);
    const base = serie.map((r: any) => r.oferta_base);
    const sim = serie.map((r: any) => r.oferta_simulada);
    const plan = serie.map((r: any) => r.plan_maestro);
    return {
      tooltip: { ...crispTooltip(dark, 'axis') },
      legend: { data: ['Oferta Simulada', 'Oferta Base', 'Meta / Plan'], bottom: 0 },
      grid: { left: 56, right: 20, top: 24, bottom: 40 },
      xAxis: { type: 'category', data: cats },
      yAxis: { type: 'value', axisLabel: { formatter: (v: number) => fmtInt(v) } },
      series: [
        { name: 'Oferta Simulada', type: 'bar', z: 1, data: sim, itemStyle: { color: tpCap }, emphasis: { focus: 'none' } },
        { name: 'Oferta Base', type: 'line', z: 3, data: base, lineStyle: { type: 'dashed', width: 2, color: tpSecondary }, itemStyle: { color: tpSecondary }, emphasis: { focus: 'none' } },
        { name: 'Meta / Plan', type: 'line', z: 4, data: plan, lineStyle: { width: 2.2, color: tpWarn }, itemStyle: { color: tpWarn }, emphasis: { focus: 'none' } },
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
          semana_siembra: this.arrSemSiembraFlt,
          camas_arranque: this.arrCamas,
          semana_arranque: this.arrSemana,
          semana_resiembra: this.arrSemResiembra,
          variedad_resiembra: this.arrVarResiembra,
          siembra_ids: this.selectedSiembraIds(),
          semana_pedido: this.nsSemanaPedido,
          semana_pedido_hasta: this.nsSemanaHasta,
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

  variedadesGrupo(): any[] {
    const all: any[] = this.opciones()?.variedades || [];
    const gc = (this.mvaGrupoColor || '').trim();
    if (!gc || !gc.includes('·')) return all;
    const [fl, col] = gc.split('·').map((x) => x.trim().toLowerCase());
    return all.filter((v) => String(v.flor || '').trim().toLowerCase() === fl && String(v.color || '').trim().toLowerCase() === col);
  }

  variedadesSalientes(): { nombre: string; label: string }[] {
    const parts: any[] = this.opciones()?.mva_participaciones || [];
    const temp = (this.mvaTemporada || '').trim().toUpperCase();
    const gc = (this.mvaGrupoColor || '').trim().toLowerCase();
    const mvaMatches = parts.filter((p) =>
      (!temp || String(p.temporada || '').toUpperCase() === temp) &&
      (!gc || String(p.grupo_color || '').trim().toLowerCase() === gc),
    );
    if (mvaMatches.length > 0) {
      return mvaMatches.map((p) => ({
        nombre: p.variedad,
        label: `${p.grupo_color} · ${p.participacion_pct}% en MVA`,
      }));
    }
    return this.variedadesGrupo().map((v) => ({
      nombre: v.nombre,
      label: `${v.flor} · ${v.color} (${v.status})`,
    }));
  }

  variedadesEntrantes(): any[] {
    const sal = (this.mvaVarSaliente || '').trim().toLowerCase();
    return this.variedadesGrupo().filter((v) => String(v.nombre || '').trim().toLowerCase() !== sal);
  }

  mvaParticipacionActual(): number | null {
    const sal = (this.mvaVarSaliente || '').trim().toLowerCase();
    if (!sal) return null;
    const temp = (this.mvaTemporada || '').trim().toUpperCase();
    const gc = (this.mvaGrupoColor || '').trim().toLowerCase();
    const parts: any[] = this.opciones()?.mva_participaciones || [];
    const hit = parts.find((p) =>
      String(p.variedad || '').trim().toLowerCase() === sal &&
      (!temp || String(p.temporada || '').toUpperCase() === temp) &&
      (!gc || String(p.grupo_color || '').trim().toLowerCase() === gc),
    );
    return hit ? Number(hit.participacion_pct) : null;
  }

  onMvaContextChange(): void {
    const validSal = this.variedadesSalientes().some(
      (v) => v.nombre.toLowerCase() === (this.mvaVarSaliente || '').trim().toLowerCase(),
    );
    if (!validSal) {
      this.mvaVarSaliente = '';
      this.mvaPctReemplazo = 100;
    } else {
      const p = this.mvaParticipacionActual();
      if (p !== null && p > 0) this.mvaPctReemplazo = p;
    }
    const validEnt = this.variedadesEntrantes().some(
      (v) => String(v.nombre || '').toLowerCase() === (this.mvaVarEntrante || '').trim().toLowerCase(),
    );
    if (!validEnt) this.mvaVarEntrante = '';
    this.simular();
  }

  onVarSalienteChange(): void {
    const p = this.mvaParticipacionActual();
    if (p !== null && p > 0) {
      this.mvaPctReemplazo = p;
    }
    this.simular();
  }

  ladosDisponibles(): string[] {
    const set = new Set<string>();
    for (const s of this.siembrasBloque()) {
      const ld = String(s.lado || '').trim();
      if (ld) set.add(ld);
    }
    return Array.from(set).sort();
  }

  semanasSiembraBloque(): string[] {
    const set = new Set<string>();
    for (const s of this.siembrasBloque()) {
      const sem = String(s.semana_siembra || '').trim();
      if (sem) set.add(sem);
    }
    return Array.from(set).sort();
  }

  siembrasFiltradas(): any[] {
    const ld = (this.arrLadoFlt || '').trim().toUpperCase();
    return this.siembrasBloque().filter((s) => !ld || String(s.lado || '').trim().toUpperCase() === ld);
  }

  aplicarRangoCamas(): void {
    const d = this.arrCamaDesde;
    const h = this.arrCamaHasta;
    if (d == null && h == null) return;
    const minC = d != null ? Number(d) : 1;
    const maxC = h != null ? Number(h) : minC;
    const ids = this.siembrasFiltradas()
      .filter((s) => {
        const cn = Number(s.cama_num ?? s.cama ?? 0);
        return cn >= minC && cn <= maxC;
      })
      .map((s) => Number(s.siembra_id));
    this.selectedSiembraIds.set(ids);
    this.simular();
  }

  seleccionarTodasCamas(): void {
    this.selectedSiembraIds.set(this.siembrasFiltradas().map((s) => Number(s.siembra_id)));
    this.simular();
  }

  cargarSiembrasBloque(): void {
    this.selectedSiembraIds.set([]);
    if (!this.arrBloque) {
      this.arrLadoFlt = '';
      this.siembrasBloque.set([]);
      this.simular();
      return;
    }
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
    if (modo === 'arranque_fitosanitario' && !this.arrBloque) {
      const firstBloque = this.opciones()?.bloques?.[0];
      if (firstBloque) {
        this.arrBloque = String(firstBloque);
        this.cargarSiembrasBloque();
        return;
      }
    }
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

}

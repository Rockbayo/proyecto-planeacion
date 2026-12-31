import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { Subject, catchError, of, switchMap } from 'rxjs';
import type { EChartsOption } from 'echarts';
import { NgxEchartsDirective } from 'ngx-echarts';
import { SopApiService } from '../../core/services/sop-api.service';
import { M01DashboardResponse } from '../../core/models/sop.model';
import { GOAL_LINE_STYLES, chartTheme, crispLabelPill, crispTooltip, fmtDec1, fmtInt, fmtPct, fmtSem, fmtSignedInt, goalLineStyleForKind, withAlpha } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { ClickOutsideDirective } from '../../shared/directives/click-outside.directive';

@Component({
  selector: 'app-dashboard-sop',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [
    FormsModule,
    RouterLink,
    NgxEchartsDirective,
    KpiCardComponent,
    ClickOutsideDirective,
  ],
  template: `
    @if (data(); as d) {
      @if (errorMsg()) {
        <div class="retry-banner" role="alert">
          <span>{{ errorMsg() }}</span>
          <button type="button" class="apex-btn" (click)="cargar(horizonte())">Reintentar</button>
        </div>
      }
      @if (!freshnessDismissed() && fuentesDesactualizadas().length > 0) {
        <div class="retry-banner warn" role="status">
          <span>
            <strong>Actualización de datos:</strong>
            {{ fuentesDesactualizadas().length }} fuente(s) sin datos o pendientes de actualizar:
            @for (f of fuentesDesactualizadas(); track f.nombre; let last = $last) {
              <a [routerLink]="f.ruta" class="u-link-primary">{{ f.nombre }}</a>@if (!last) {, }
            }
          </span>
          <button type="button" class="apex-btn" (click)="freshnessDismissed.set(true)" aria-label="Ocultar aviso">Ocultar</button>
        </div>
      }
      <!-- Tarjetas KPI Gerenciales -->
      <div class="apex-kpi-grid kpi-grid-5">
        <app-kpi-card
          label="Oferta vs. Presupuesto"
          [value]="d.kpis.tiene_presupuesto ? fmtPct(d.kpis.cumplimiento_presupuesto_pct || 0) : '—'"
          [delta]="d.kpis.tiene_presupuesto ? fmtSignedInt(d.kpis.brecha_vs_presupuesto || 0) : ''"
          [subtitle]="d.kpis.tiene_presupuesto ? ('Meta: ' + fmtInt(d.kpis.presupuesto_total || 0) + ' tallos') : 'Sin presupuesto cargado'"
          icon="target"
          accent="var(--tp-state-warn)"
          [sparkData]="d.kpis.tiene_presupuesto ? sparkOferta12w() : []"
          sparkLabel="Tendencia oferta 12 semanas"
          [status]="d.kpis.tiene_presupuesto ? (d.kpis.status_presupuesto || 'optimal') : 'neutral'" />
        <app-kpi-card
          label="Oferta vs. Plan"
          [value]="(d.kpis.oferta_total === 0 && d.kpis.plan_maestro_total === 0) ? '—' : fmtPct(d.kpis.cobertura_pct || 0)"
          [delta]="(d.kpis.oferta_total === 0 && d.kpis.plan_maestro_total === 0) ? '' : fmtSignedInt(d.kpis.brecha_neta || 0)"
          [subtitle]="(d.kpis.oferta_total === 0 && d.kpis.plan_maestro_total === 0) ? 'Sin plan maestro cargado' : ('Plan: ' + fmtInt(d.kpis.plan_maestro_total || 0) + ' tallos')"
          icon="balance"
          accent="var(--tp-brand-primary)"
          [sparkData]="(d.kpis.oferta_total === 0 && d.kpis.plan_maestro_total === 0) ? [] : sparkCobertura12w()"
          sparkLabel="Tendencia cobertura 12 semanas"
          [status]="(d.kpis.oferta_total === 0 && d.kpis.plan_maestro_total === 0) ? 'neutral' : (d.kpis.status_plan || 'optimal')" />
        <app-kpi-card
          [label]="(prodResumen().es_ytd ? 'Productividad ' : 'Prod. Proy. ') + (prodResumen().anio || '') + ' (t/m²)'"
          [value]="(prodResumen().semanas > 0 || prodResumen().acumulado_m2 > 0) ? fmtDec1(prodResumen().acumulado_m2) : '—'"
          [valueMeta]="(prodResumen().semanas > 0 || prodResumen().acumulado_m2 > 0) ? ('/ Meta ' + fmtDec1(prodResumen().meta_anio_m2)) : ''"
          [delta]="(prodResumen().semanas > 0 || prodResumen().acumulado_m2 > 0) ? ((prodResumen().brecha_m2 >= 0 ? '+' : '') + fmtDec1(prodResumen().brecha_m2)) : ''"
          [subtitle]="(prodResumen().semanas > 0 || prodResumen().acumulado_m2 > 0) ? (fmtPct(prodResumen().avance_pct) + ' · ' + prodResumen().semanas + ' sem') : 'Sin datos de productividad'"
          icon="trend"
          accent="var(--tp-brand-primary)"
          [sparkData]="(prodResumen().semanas > 0 || prodResumen().acumulado_m2 > 0) ? prodResumen().serie_acum : []"
          [status]="(prodResumen().semanas > 0 || prodResumen().acumulado_m2 > 0) ? prodResumen().status : 'neutral'" />
        <app-kpi-card
          label="Ocupación (camas)"
          [value]="fmtPct(ocupacionPctComercial(d.kpis.ocupacion_camas))"
          [delta]="fmtInt(d.kpis.ocupacion_camas.camas_comerciales_ocupadas ?? d.kpis.ocupacion_camas.camas_fisicas_ocupadas) + ' / ' + fmtInt(d.kpis.ocupacion_camas.capacidad_camas)"
          [subtitle]="ocupacionSub(d.kpis)"
          icon="beds"
          accent="var(--tp-series-cap)"
          [status]="d.kpis.status_ocupacion || 'optimal'" />
        <app-kpi-card
          label="Aprovechamiento"
          [value]="aprovResumen().tiene_datos ? fmtPct(aprovResumen().mensual_pct) : '—'"
          [valueMeta]="aprovResumen().tiene_datos && aprovResumen().anio_pasado_mes_pct !== null && aprovResumen().anio_pasado_mes_pct !== undefined ? ('/ ' + fmtPct(aprovResumen().anio_pasado_mes_pct) + ' ant.') : ''"
          [delta]="aprovResumen().tiene_datos && aprovResumen().delta_yoy_pp !== null && aprovResumen().delta_yoy_pp !== undefined ? ((aprovResumen().delta_yoy_pp! >= 0 ? '+' : '') + fmtDec1(aprovResumen().delta_yoy_pp!) + ' pp') : ''"
          [subtitle]="aprovResumen().tiene_datos ? ('Año 12M: ' + fmtPct(aprovResumen().movil_12m_pct)) : 'Sin registros de aprovechamiento'"
          icon="percent"
          accent="var(--tp-brand-primary)"
          [sparkData]="aprovResumen().tiene_datos ? aprovResumen().serie_12m : []"
          [status]="aprovResumen().tiene_datos ? aprovResumen().status : 'neutral'" />
      </div>

      <!-- Cinta Agroclimática Compacta -->
      <div class="apex-card clima-strip">
        <div class="cl-item">
          <span class="cl-lbl">Estación</span>
          <strong>{{ (d.clima.municipio_ciudad || 'Sede Principal').split(',')[0] }} ({{ fmtSem(d.clima.semana_iso) }})</strong>
        </div>
        <div class="cl-item" [title]="d.clima.gdd_acum_hoy !== undefined && (d.clima.gdd_dias_transcurridos ?? 7) < (d.clima.gdd_dias_total ?? 7) ? ('Avance ' + d.clima.gdd_dias_transcurridos + '/' + (d.clima.gdd_dias_total ?? 7) + 'd · Proyección semanal: ' + fmtDec1(d.clima.gdd_semanal) + ' °C·d') : ('GDD semanal: ' + fmtDec1(d.clima.gdd_semanal) + ' °C·d')">
          <span class="cl-lbl">Grados Día</span>
          <div class="cl-val-row">
            <strong class="tabular-nums">
              @if (d.clima.gdd_acum_hoy !== undefined && (d.clima.gdd_dias_transcurridos ?? 7) < (d.clima.gdd_dias_total ?? 7)) {
                {{ fmtDec1(d.clima.gdd_acum_hoy) }} °C·d
              } @else {
                {{ fmtDec1(d.clima.gdd_semanal) }} °C·d
              }
            </strong>
            @if (climaEstadoGdd(d.clima); as gddSt) {
              <span class="cl-badge" [class]="'cl-badge-' + gddSt.tone">{{ gddSt.label }}</span>
            }
          </div>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Radiación</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.radiacion_prom_mj) }} MJ/m²</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Lluvia / HR</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.lluvia_semanal_mm) }} mm · {{ fmtInt(d.clima.humedad_prom_pct) }}%</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Temp.</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.temp_actual_c ?? d.clima.temp_max_c ?? 15.0) }} °C</strong>
        </div>
        <div class="cl-item">
          <span class="cl-lbl">Máx / Mín</span>
          <strong class="tabular-nums">{{ fmtDec1(d.clima.temp_max_c ?? 22.8) }}° / {{ fmtDec1(d.clima.temp_min_c ?? 7.8) }}°</strong>
        </div>
      </div>

        <!-- Grid asimétrico -->
        <div class="sop-split-grid">
          <!-- Columna Izquierda: Proyección S&OP Consolidada + Variance Pins + Footer -->
          <div class="apex-card consolidated-card">
            <div class="card-head-row">
              <div>
                <h3>Oferta vs. Plan y Presupuesto</h3>
              </div>
              <div class="u-flex-row filter-toolbar">
                <div class="filter-popover-wrap" (appClickOutside)="filtrosAbiertos.set(false)">
                  <button
                    type="button"
                    class="apex-btn filter-trigger"
                    [class.active]="filtrosAbiertos() || activeFiltersCount() > 0"
                    (click)="filtrosAbiertos.set(!filtrosAbiertos())">
                    <span>Filtros</span>
                    @if (activeFiltersCount() > 0) {
                      <span class="filter-count">{{ activeFiltersCount() }}</span>
                    }
                    <span class="filter-caret">▾</span>
                  </button>
                  @if (activeFiltersCount() > 0) {
                    <button type="button" class="apex-btn filter-clear-pill" (click)="limpiarFiltros()" aria-label="Limpiar filtros" title="Limpiar filtros">
                      <svg viewBox="0 0 16 16" width="13" height="13" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 3h12l-4.5 5.2V13l-3-1.5V8.2L2 3z"/><path d="m11 11 3 3m0-3-3 3"/></svg>
                    </button>
                  }
                  @if (filtrosAbiertos()) {
                    <div class="filter-popover apex-card" role="dialog" aria-label="Filtros de proyección">
                      <div class="fp-grid">
                        <div class="fp-field">
                          <span>Vista</span>
                          <div class="apex-segmented">
                            <button type="button" [class.active]="vista() === 'semanal'" (click)="vista.set('semanal')">Semanal</button>
                            @if (d.kpis.tiene_presupuesto) {
                              <button type="button" [class.active]="vista() === 'mensual'" (click)="vista.set('mensual')">Mensual</button>
                            }
                            <button type="button" [class.active]="vista() === 'acumulado'" (click)="vista.set('acumulado')">Acumulado</button>
                          </div>
                        </div>
                        <div class="fp-field">
                          <span>Horizonte</span>
                          <div class="apex-segmented">
                            <button type="button" [class.active]="horizonte() === 14" (click)="cargar(14)">PER13 + Actual</button>
                            <button type="button" [class.active]="horizonte() >= 52" (click)="cargar(52)">52 Sem</button>
                          </div>
                        </div>
                        @if (especiesDisponibles().length > 1) {
                          <label class="fp-field">
                            <span>Especie</span>
                            <select class="apex-select" [ngModel]="especieFiltro()" (ngModelChange)="onEspecieChange($event)">
                              <option value="">Todas las especies</option>
                              @for (e of especiesDisponibles(); track e) { <option [value]="e">{{ e }}</option> }
                            </select>
                          </label>
                        }
                        @if (aniosDisponibles().length > 1) {
                          <label class="fp-field">
                            <span>Año</span>
                            <select class="apex-select" [ngModel]="anioFiltro()" (ngModelChange)="onAnioChange($event)">
                              <option value="">Todos los años</option>
                              @for (y of aniosDisponibles(); track y) { <option [value]="y">{{ y }}</option> }
                            </select>
                          </label>
                        }
                        @if (temporadasDisponibles().length > 0) {
                          <label class="fp-field">
                            <span>Temporada</span>
                            <select class="apex-select" [ngModel]="tempFiltro()" (ngModelChange)="onTempChange($event)">
                              <option value="">Todas las temporadas</option>
                              @for (t of temporadasDisponibles(); track t) { <option [value]="t">{{ t }}</option> }
                            </select>
                          </label>
                        }
                        @if (semanasDisponibles().length > 1) {
                          <div class="fp-range-row">
                            <label class="fp-field">
                              <span>Desde sem.</span>
                              <select class="apex-select" [ngModel]="semDesdeFiltro()" (ngModelChange)="semDesdeFiltro.set($event)">
                                <option value="">Inicio</option>
                                @for (sw of semanasDisponibles(); track sw) { <option [value]="sw">{{ fmtSem(sw) }}</option> }
                              </select>
                            </label>
                            <label class="fp-field">
                              <span>Hasta sem.</span>
                              <select class="apex-select" [ngModel]="semHastaFiltro()" (ngModelChange)="semHastaFiltro.set($event)">
                                <option value="">Fin</option>
                                @for (sw of semanasDisponibles(); track sw) { <option [value]="sw">{{ fmtSem(sw) }}</option> }
                              </select>
                            </label>
                          </div>
                        }
                      </div>
                      <div class="fp-actions">
                        <button type="button" class="apex-btn" [disabled]="activeFiltersCount() === 0" (click)="limpiarFiltros()">Limpiar filtros</button>
                        <button type="button" class="apex-btn primary" (click)="filtrosAbiertos.set(false)">Listo</button>
                      </div>
                    </div>
                  }
                </div>
              </div>
            </div>

            <div echarts [options]="tramosChart()" [initOpts]="chartInitOpts" [autoResize]="true" class="main-chart"></div>

            <div class="overview-footer" [class.ov-footer-5]="!!d.per4_actual">
              <div class="ov-stat">
                <span class="ov-lbl">PROMEDIO SEMANAL</span>
                <strong class="tabular-nums">{{ fmtInt(promedioSemanal()) }}</strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANA PICO</span>
                <strong class="tabular-nums ov-val-row">
                  @if (splitSemStat(semanaPico()); as sp) {
                    @if (sp.code) { <span class="ov-sem-code">{{ sp.code }}</span> }
                    <span>{{ sp.val }}</span>
                  }
                </strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANA MÍNIMA</span>
                <strong class="tabular-nums ov-val-row">
                  @if (splitSemStat(semanaMinima()); as sm) {
                    @if (sm.code) { <span class="ov-sem-code">{{ sm.code }}</span> }
                    <span>{{ sm.val }}</span>
                  }
                </strong>
              </div>
              <div class="ov-stat">
                <span class="ov-lbl">SEMANAS ≥95% COB.</span>
                <strong class="tabular-nums pos">{{ semanasEnMeta() }}</strong>
              </div>
              @if (d.per4_actual; as p4) {
                <div class="ov-stat" [title]="p4.tallos !== null && p4.tallos !== undefined ? ('Fijado en ' + fmtSem(p4.semana_corte) + (p4.ultimo_objetivo ? ' · Último PER4: ' + fmtSem(p4.ultimo_objetivo) + ' (' + fmtInt(p4.ultimo_tallos) + ' tll)' : '')) : 'Sin foto de hace 4 semanas'">
                  <span class="ov-lbl" title="PER 4: proyección congelada 4 semanas antes de la cosecha (Webflowers)">PER4 ACTUAL</span>
                  <strong class="tabular-nums">
                    @if (p4.tallos !== null && p4.tallos !== undefined) {
                      {{ fmtInt(p4.tallos) }}
                    } @else {
                      <span class="u-muted-lbl">Sin registro</span>
                    }
                  </strong>
                </div>
              }
            </div>
          </div>

          <!-- Columna Derecha: Mix por Tipo (Barra Segmentada 100%) + Cumplimiento por Temporada -->
          <div class="side-stack">
            <div class="apex-card side-card mix-card">
              <div class="side-head-row">
                <div class="side-head">
                  <h3>Mix por Tipo</h3>
                </div>
                <div class="mix-total-pill tabular-nums">
                  <strong>{{ fmtInt(totalMix()) }}</strong>
                  <span>Tallos</span>
                </div>
              </div>
              <div class="mix-bar-wrap">
                <div class="mix-bar-track">
                  @for (m of mixOrdenado(); track m.tipo_flor) {
                    <div
                      class="mix-bar-seg"
                      [style.width.%]="m.participacion_pct"
                      [style.background]="colorFlor(m.tipo_flor)"
                      [style.color]="textColorFlor(m.tipo_flor)"
                      [title]="m.tipo_flor + ': ' + fmtInt(m.tallos) + ' tallos (' + fmtPct(m.participacion_pct) + ')'">
                      @if ((m.participacion_pct || 0) >= 14) {
                        <span class="tabular-nums">{{ fmtPct(m.participacion_pct) }}</span>
                      }
                    </div>
                  }
                </div>
                <div class="donut-legend">
                  @for (m of mixOrdenado(); track m.tipo_flor) {
                    <div class="leg-row">
                      <div class="leg-top">
                        <span class="leg-left">
                          <i class="leg-dot" [style.background]="colorFlor(m.tipo_flor)"></i>
                          {{ m.tipo_flor }}
                        </span>
                      </div>
                      <div class="leg-sub tabular-nums">
                        <span>{{ fmtInt(m.tallos) }}</span>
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

            @if (d.kpis.tiene_presupuesto && (d.resumen_holidays?.length || 0) > 0) {
              <div class="apex-card side-card">
                <div class="side-head">
                  <h3>Temporadas vs. Presupuesto</h3>
                </div>
                <div class="goals-list">
                  @for (h of holidaysFiltrados(); track h.holiday) {
                    <div class="goal-item" [title]="h.holiday + ' (' + h.semanas + ' sem.) · Oferta: ' + fmtInt(h.oferta_tallos) + ' · Presupuesto: ' + fmtInt(h.presupuesto_tallos)">
                      <div class="goal-top">
                        <strong>{{ h.holiday }}</strong>
                        <span class="tabular-nums" [class.neg]="h.brecha_presup < 0" [class.pos]="h.brecha_presup >= 0">
                          {{ fmtPct(h.cumplimiento_presup_pct) }} ({{ fmtSignedInt(h.brecha_presup) }})
                        </span>
                      </div>
                      <div class="goal-line2">
                        <div class="goal-track">
                          <div class="goal-fill" [style.width.%]="barPct(h.oferta_tallos, maxHoliday())" style="background: var(--tp-brand-primary);"></div>
                          <span class="goal-target-tick" [style.left.%]="barPct(h.presupuesto_tallos, maxHoliday())" [title]="'Presupuesto: ' + fmtInt(h.presupuesto_tallos)"></span>
                        </div>
                      </div>
                    </div>
                  }
                </div>
              </div>
            } @else {
              <div class="apex-card side-card">
                <div class="side-head">
                  <h3>Cobertura 4 Semanas</h3>
                </div>
                <div class="goals-list">
                  @for (r of d.cobertura_4w; track r.tipo_flor) {
                    <div class="goal-item" [title]="r.tipo_flor + ' · Oferta: ' + fmtInt(r.oferta_tallos || 0) + ' · Plan: ' + fmtInt(r.plan_tallos || 0)">
                      <div class="goal-top">
                        <strong>{{ r.tipo_flor }}</strong>
                        <span class="tabular-nums" [class.neg]="r.brecha_tallos < 0" [class.pos]="r.brecha_tallos >= 0">
                          {{ fmtPct(r.cobertura_pct) }} ({{ fmtSignedInt(r.brecha_tallos) }})
                        </span>
                      </div>
                      <div class="goal-line2">
                        <div class="goal-track">
                          <div class="goal-fill" [style.width.%]="barPct(r.oferta_tallos || 0, max4w())" [style.background]="colorFlor(r.tipo_flor)"></div>
                          <span class="goal-target-tick" [style.left.%]="barPct(r.plan_tallos || 0, max4w())" [title]="'Plan Prod.: ' + fmtInt(r.plan_tallos || 0)"></span>
                        </div>
                      </div>
                    </div>
                  }
                </div>
              </div>
            }
          </div>
        </div>
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargar(horizonte())">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Resumen Ejecutivo...</div>
    }
  `,
  styles: [`
    :host {
      display: flex;
      flex-direction: column;
      flex: 1 1 0%;
      min-height: 0;
      overflow: hidden;
    }
    .clima-strip {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 10px 18px;
      padding: 8px 14px;
      background: var(--bg-subtle);
      border: 1px solid var(--border-subtle);
      border-radius: var(--radius-card);
      flex-wrap: wrap;
      margin-bottom: clamp(6px, 0.8dvh, 10px);
    }
    .cl-item {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 1px;
      .cl-lbl { font-size: 10px; letter-spacing: 0.05em; color: var(--text-muted); text-transform: uppercase; font-weight: 600; line-height: 1.2; }
      strong { font-size: 12.5px; font-weight: 600; color: var(--text-primary); line-height: 1.25; }
    }
    .sop-split-grid {
      display: grid;
      grid-template-columns: minmax(0, 1fr) clamp(310px, 27vw, 400px);
      gap: clamp(8px, 0.9vw, 12px);
      align-items: stretch;
      flex: 1 1 0%;
      min-height: 270px;
    }
    @media (max-width: 1024px) {
      :host { height: auto; max-height: none; overflow: visible; }
      .sop-split-grid { grid-template-columns: 1fr; overflow: visible; }
      .consolidated-card { min-height: 380px; }
      .side-stack { overflow: visible; }
      .side-card { flex: none; height: auto; overflow: visible; }
    }

    .consolidated-card {
      padding: 12px 16px 10px;
      display: flex;
      flex-direction: column;
      gap: 4px;
      min-width: 0;
      min-height: 0;
      height: 100%;
      overflow: hidden;
    }
    .card-head-row {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      h3 { margin: 0; font-size: 14.5px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); }
    }
    .main-chart { width: 100%; max-width: 100%; min-width: 0; overflow: hidden; flex: 1; min-height: 170px; }

    .overview-footer {
      margin-top: 12px;
      padding: 10px 14px;
      background: var(--bg-subtle);
      border: 1px solid var(--border-subtle);
      border-radius: 8px;
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
      &.ov-footer-5 { grid-template-columns: repeat(5, minmax(0, 1fr)); }
    }
    .ov-stat {
      display: flex;
      flex-direction: column;
      gap: 4px;
      line-height: 1.35;
      & + .ov-stat { border-left: 1px solid var(--border-subtle); padding-left: 12px; }
      .ov-lbl { font-size: 10px; font-weight: 600; color: var(--text-muted); letter-spacing: 0.04em; }
      strong { font-size: 15px; font-weight: 700; color: var(--text-primary); }
      .ov-val-row { display: inline-flex; align-items: baseline; gap: 6px; flex-wrap: wrap; }
      .ov-sem-code { font-size: 11px; font-weight: 600; color: var(--text-secondary); background: var(--bg-surface); border: 1px solid var(--border-subtle); border-radius: 5px; padding: 1px 5px; }
      .pos { color: var(--ibcs-optimal); }
    }

    .side-stack {
      display: flex;
      flex-direction: column;
      gap: 10px;
      min-height: 0;
    }
    .side-card {
      padding: 10px 14px;
      flex: 1;
      min-height: 0;
      display: flex;
      flex-direction: column;
      justify-content: flex-start;
      gap: 8px;
    }
    .side-head {
      h3 { margin: 0; font-size: 14px; font-weight: 600; }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); }
    }

    .mix-card { flex: 0 0 auto; }
    .side-head-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
    .mix-total-pill {
      display: flex; flex-direction: column; align-items: flex-end; line-height: 1.1;
      strong { font-size: 16px; font-weight: 700; color: var(--apex-fg); }
      span { font-size: 10.5px; color: var(--apex-muted-fg); }
    }
    .mix-bar-wrap { display: flex; flex-direction: column; gap: 10px; margin-top: 4px; }
    .mix-bar-track { height: 26px; width: 100%; border-radius: 8px; overflow: hidden; display: flex; gap: 0; background: var(--bg-subtle); }
    .mix-bar-seg { height: 100%; display: flex; align-items: center; justify-content: center; font-size: 11px; font-weight: 700; color: #fff; font-variant-numeric: tabular-nums lining-nums; white-space: nowrap; transition: width 0.25s ease; }
    .donut-legend { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; padding-top: 6px; border-top: 1px solid var(--apex-border); }
    .leg-row { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 4px; padding: 2px 0; font-size: 12px; min-width: 0; }
    .leg-top { display: flex; align-items: center; justify-content: center; gap: 6px; }
    .leg-sub { display: flex; align-items: center; justify-content: center; flex-wrap: wrap; gap: 2px 4px; font-size: 10px; line-height: 1.25; color: var(--apex-muted-fg); white-space: normal; }
    .leg-sep { opacity: 0.5; }
    .leg-left { display: inline-flex; align-items: center; gap: 8px; color: var(--apex-fg); font-weight: 500; }
    .leg-dot { width: 9px; height: 9px; border-radius: 50%; display: inline-block; flex-shrink: 0; }

    .goals-list { flex: 1; min-height: 0; overflow-y: auto; padding-right: 4px; display: flex; flex-direction: column; gap: 13px; }
    .goal-item { display: flex; flex-direction: column; gap: 6px; line-height: 1.4; }
    .goal-top {
      display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 12.5px; line-height: 1.4;
      strong { color: var(--text-primary); }
    }
    .goal-line2 { display: block; }
    .goal-track { position: relative; height: 6px; border-radius: 999px; background: var(--bg-subtle); overflow: hidden; }
    .goal-fill { height: 100%; border-radius: 999px; }
    .goal-target-tick { position: absolute; top: 0; bottom: 0; width: 2.5px; background: var(--tp-state-warn); opacity: 0.95; transform: translateX(-1px); }
    .neg { color: var(--ibcs-critical); font-weight: 600; }
    .pos { color: var(--ibcs-optimal); font-weight: 600; }
  `]
})
export class DashboardSopComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly load$ = new Subject<{ horizonte: number; anio: string; temporada: string; especie?: string }>();
  readonly especieFiltro = signal<string>('');
  readonly especiesDisponibles = computed<string[]>(() => (this.data()?.filtros as any)?.especies_disponibles || []);

  readonly horizonte = signal(52);
  readonly vista = signal<'semanal' | 'mensual' | 'acumulado'>('semanal');
  readonly anioFiltro = signal('');
  readonly tempFiltro = signal('');
  readonly semDesdeFiltro = signal('');
  readonly semHastaFiltro = signal('');
  readonly filtrosAbiertos = signal(false);
  readonly activeFiltersCount = computed(() =>
    [
      this.especieFiltro(),
      this.anioFiltro(),
      this.tempFiltro(),
      this.semDesdeFiltro(),
      this.semHastaFiltro(),
      this.vista() !== 'semanal' ? 'vista' : '',
      this.horizonte() === 14 ? 'horizonte' : '',
    ].filter((v) => String(v || '').trim().length > 0).length
  );
  readonly freshnessDismissed = signal(false);
  readonly fuentesIngesta = signal<any[]>([]);
  readonly fuentesDesactualizadas = computed(() => {
    const now = Date.now();
    const sevenDaysMs = 7 * 86400 * 1000;
    const fourteenDaysMs = 14 * 86400 * 1000;
    return this.fuentesIngesta()
      .filter((f) => {
        const clave = String(f?.clave ?? '').trim();
        const reg = Number(f?.registros ?? 0);
        if (reg <= 0) return true;
        // Presupuesto es anual (Oct-Dic) y Pedido Consolidado depende de aprobación de propagación:
        // si ya tienen datos, no se marcan como vencidos a los 7 días.
        if (clave === 'presupuesto' || clave === 'pedido_consolidado') return false;
        const fc = String(f?.fecha_carga ?? '').trim();
        if (!fc || fc === '-') return false;
        const ts = Date.parse(fc.replace(' ', 'T'));
        const maxAge = clave === 'camas_piloto' ? fourteenDaysMs : sevenDaysMs;
        return Number.isFinite(ts) && (now - ts) > maxAge;
      })
      .map((f) => ({
        nombre: String(f?.fuente || f?.clave || 'Fuente').replace(/\s*\(M\d{2}\)\s*/gi, '').trim(),
        ruta: String(f?.ruta_ui || '/parametrizacion'),
      }));
  });
  readonly chartInitOpts = { renderer: 'svg' as const };
  readonly data = signal<M01DashboardResponse | null>(null);
  readonly errorMsg = signal<string | null>(null);

  constructor() {
    this.load$
      .pipe(
        switchMap((req) => {
          this.errorMsg.set(null);
          return this.api.getM01Dashboard(req.horizonte, req.anio, req.temporada, req.especie).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Resumen Ejecutivo. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        const temps: string[] = res?.filtros?.temporadas_disponibles || [];
        if (this.tempFiltro() && !temps.includes(this.tempFiltro())) {
          this.tempFiltro.set('');
          this.load$.next({ horizonte: this.horizonte(), anio: this.anioFiltro(), temporada: '' });
          return;
        }
        this.data.set(res);
      });
  }

  colorFlor(flor: string): string {
    const f = flor.toLowerCase();
    this.api.palette();
    const { mixPalette } = chartTheme(this.api.darkMode());
    if (f.includes('daisy')) return mixPalette[0];
    if (f.includes('novelty')) return mixPalette[1];
    if (f.includes('cushion')) return mixPalette[2];
    return mixPalette[3] || chartTheme(this.api.darkMode()).tpCap;
  }

  textColorFlor(flor: string): string {
    const hex = this.colorFlor(flor).replace('#', '');
    if (hex.length !== 6) return '#ffffff';
    const r = parseInt(hex.slice(0, 2), 16) / 255;
    const g = parseInt(hex.slice(2, 4), 16) / 255;
    const b = parseInt(hex.slice(4, 6), 16) / 255;
    const lum = 0.2126 * r + 0.7152 * g + 0.0722 * b;
    return lum > 0.64 ? '#0f172a' : '#ffffff';
  }

  readonly fmtInt = fmtInt;
  readonly fmtSignedInt = fmtSignedInt;
  readonly fmtSem = fmtSem;
  readonly fmtPct = fmtPct;
  readonly fmtDec1 = fmtDec1;

  ocupacionPctComercial(occ: any): number {
    const cap = Number(occ?.capacidad_camas || 0);
    const com = occ?.camas_comerciales_ocupadas;
    if (cap > 0 && com !== null && com !== undefined) {
      return (Number(com) / cap) * 100;
    }
    return Number(occ?.ocupacion_pct || 0);
  }

  ocupacionSub(kpis: any): string {
    const base = `óptimo ${fmtInt(kpis?.ocupacion_min_optima_pct || 85)}–${fmtInt(kpis?.ocupacion_max_optima_pct || 95)}%`;
    const occ = kpis?.ocupacion_camas;
    const fis = Number(occ?.camas_fisicas_ocupadas || 0);
    const com = Number(occ?.camas_comerciales_ocupadas ?? fis);
    const inv = Math.round((fis - com) * 10) / 10;
    return inv > 0 ? `${base} · INV ${fmtInt(inv)}` : base;
  }

  readonly max4w = computed(() => {
    const d = this.data();
    if (!d || !d.cobertura_4w.length) return 1;
    return Math.max(...d.cobertura_4w.map(r => Math.max(r.oferta_tallos || 0, r.plan_tallos || 0)), 1);
  });

  readonly maxHoliday = computed(() => {
    const hols = this.data()?.resumen_holidays || [];
    if (!hols.length) return 1;
    return Math.max(...hols.map(h => Math.max(h.oferta_tallos || 0, h.presupuesto_tallos || 0)), 1);
  });

  barPct(val: number, maxVal: number): number {
    return Math.min(100, Math.max(2, (val * 100) / (maxVal || 1)));
  }

  readonly holidaysFiltrados = computed(() => this.data()?.resumen_holidays || []);
  readonly mixFiltrado = computed(() => this.data()?.mix_flores || []);
  readonly mensualFiltrado = computed(() => this.data()?.resumen_mensual || []);

  readonly mixOrdenado = computed(() =>
    [...this.mixFiltrado()].sort((a, b) => (b.tallos || 0) - (a.tallos || 0))
  );

  readonly totalMix = computed(() =>
    this.mixFiltrado().reduce((s, m) => s + (m.tallos || 0), 0)
  );

  readonly aniosDisponibles = computed(() => this.data()?.filtros?.anios_disponibles || []);
  readonly temporadasDisponibles = computed(() => this.data()?.filtros?.temporadas_disponibles || []);
  readonly semanasDisponibles = computed(() =>
    (this.data()?.serie_semanal || []).map((r: any) => String(r?.semana_num || '')).filter((s: string) => s.length > 0),
  );
  readonly serieFiltrada = computed(() => {
    const base = this.data()?.serie_semanal || [];
    const desde = this.semDesdeFiltro();
    const hasta = this.semHastaFiltro();
    if (!desde && !hasta) return base;
    const dNum = desde ? Number(desde) : -Infinity;
    const hNum = hasta ? Number(hasta) : Infinity;
    const lo = Math.min(dNum, hNum);
    const hi = Math.max(dNum, hNum);
    return base.filter((r: any) => {
      const sNum = Number(r?.semana_num || 0);
      return sNum >= lo && sNum <= hi;
    });
  });
  readonly sparkOferta12w = computed(() =>
    this.serieFiltrada().slice(0, 12).map((r: any) => Number(r?.oferta_total || 0)),
  );
  readonly sparkCobertura12w = computed(() =>
    this.serieFiltrada().slice(0, 12).map((r: any) => Number(r?.cobertura_pct || 0)),
  );

  readonly prodResumen = computed(() => this.data()?.kpis?.productividad_resumen ?? {
    anio: '',
    es_ytd: true,
    semanas: 0,
    acumulado_m2: 0,
    meta_anio_m2: 0,
    brecha_m2: 0,
    avance_pct: 0,
    ritmo_sem_m2: 0,
    status: 'optimal' as const,
    serie_acum: [] as number[],
  });

  readonly aprovResumen = computed(() => this.data()?.kpis?.aprovechamiento_resumen ?? {
    tiene_datos: false,
    mes_codigo: '',
    mes_label: '',
    mensual_pct: 0,
    movil_12m_pct: 0,
    anio_corrido_pct: 0,
    anio_pasado_mes_pct: null,
    anio_pasado_mes_label: null,
    delta_yoy_pp: null,
    ciclos_mes: 0,
    ciclos_12m: 0,
    status: 'neutral' as const,
    serie_12m: [] as number[],
  });

  splitSemStat(raw: string): { code: string; val: string } {
    const s = String(raw || '-').trim();
    const m = s.match(/^([A-Za-z]?\d{4,6})\s*[·(]\s*([^)]+)\)?$/);
    if (m) return { code: fmtSem(m[1]), val: m[2].trim() };
    return { code: '', val: s };
  }

  readonly promedioSemanal = computed(() => {
    if (!this.semDesdeFiltro() && !this.semHastaFiltro()) return this.data()?.estadisticas?.promedio_semanal ?? 0;
    const s = this.serieFiltrada();
    if (!s.length) return 0;
    return Math.round(s.reduce((acc: number, r: any) => acc + Number(r?.oferta_total || 0), 0) / s.length);
  });
  readonly semanaPico = computed(() => {
    if (!this.semDesdeFiltro() && !this.semHastaFiltro()) return this.data()?.estadisticas?.semana_pico ?? '-';
    const s = this.serieFiltrada();
    if (!s.length) return '-';
    const best = s.reduce((a: any, b: any) => (Number(b?.oferta_total || 0) > Number(a?.oferta_total || 0) ? b : a), s[0]);
    return `${best.semana_num} (${fmtInt(best.oferta_total)})`;
  });
  readonly semanaMinima = computed(() => {
    if (!this.semDesdeFiltro() && !this.semHastaFiltro()) return this.data()?.estadisticas?.semana_minima ?? '-';
    const s = this.serieFiltrada();
    if (!s.length) return '-';
    const min = s.reduce((a: any, b: any) => (Number(b?.oferta_total || 0) < Number(a?.oferta_total || 0) ? b : a), s[0]);
    return `${min.semana_num} (${fmtInt(min.oferta_total)})`;
  });
  readonly semanasEnMeta = computed(() => {
    const d = this.data();
    if (!d) return '0 / 0';
    if (!this.semDesdeFiltro() && !this.semHastaFiltro()) {
      if ((d.kpis?.oferta_total ?? 0) === 0 && (d.kpis?.plan_maestro_total ?? 0) === 0) return '0 / 0';
      return d.estadisticas?.semanas_en_meta ?? '0 / 0';
    }
    const s = this.serieFiltrada();
    if (!s.length) return '0 / 0';
    const enMeta = s.filter((r: any) => Number(r?.cobertura_pct || 0) >= 95).length;
    return `${enMeta} / ${s.length}`;
  });

  climaEstadoGdd(clima: any): { label: string; tone: 'optimal' | 'warn' | 'cool' } | null {
    const gdd = Number(clima?.gdd_semanal ?? 0);
    if (!Number.isFinite(gdd) || gdd <= 0) return null;
    if (gdd < 3.6) return { label: 'Frío', tone: 'cool' };
    if (gdd > 5.4) return { label: 'Cálido', tone: 'warn' };
    return { label: 'Normal', tone: 'optimal' };
  }

  limpiarFiltros(): void {
    this.especieFiltro.set('');
    this.anioFiltro.set('');
    this.tempFiltro.set('');
    this.semDesdeFiltro.set('');
    this.semHastaFiltro.set('');
    this.vista.set('semanal');
    this.filtrosAbiertos.set(false);
    this.cargar(52);
  }

  /** Centraliza bandas translúcidas (0.04–0.07) y línea divisoria de año desde tokens activos. */
  private seasonBandItemStyle(esEveryDay: boolean, isEmerald: boolean, dark: boolean, tpPrimary: string, tpCap: string) {
    const color = esEveryDay
      ? withAlpha(tpCap, dark ? 0.04 : 0.045)
      : isEmerald
        ? withAlpha(tpPrimary, dark ? 0.07 : 0.065)
        : withAlpha(tpCap, dark ? 0.06 : 0.055);
    const borderColor = isEmerald ? withAlpha(tpPrimary, 0.2) : withAlpha(tpCap, 0.18);
    return { color, borderColor, borderWidth: 1 };
  }

  private yrMarkLineStyle(dark: boolean, tpCap: string) {
    return {
      color: withAlpha(tpCap, dark ? 0.35 : 0.38),
      type: 'dashed' as const,
      width: 1.2,
    };
  }

  readonly tramosChart = computed<EChartsOption>(() => {
    const d = this.data();
    const dark = this.api.darkMode();
    this.api.palette();
    if (!d) return {};
    const theme = chartTheme(dark);
    const { axisClr, gridClr } = theme;

    if (this.vista() === 'mensual' && this.mensualFiltrado().length > 0) {
      const m = this.mensualFiltrado();
      const maxM = Math.max(...m.map(x => Math.max(x.oferta_total, x.plan_maestro, x.presupuesto)), 1);
      const yMaxM = Math.ceil((maxM * 1.18) / 100000) * 100000;
      return {
        tooltip: crispTooltip(dark, 'axis'),
        legend: { top: 0, left: 0, data: ['Oferta S&OP', 'Plan de Producción', 'Presupuesto'], textStyle: { color: axisClr, fontSize: 11 } },
        grid: { left: 54, right: 16, top: 44, bottom: 28 },
        xAxis: { type: 'category', data: m.map(x => x.mes), axisLabel: { color: axisClr, fontSize: 11 }, axisLine: { lineStyle: { color: gridClr } } },
        yAxis: { type: 'value', max: yMaxM, axisLabel: { color: axisClr, fontSize: 10, formatter: theme.yAxisFormatCompact }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
        series: [
          { name: 'Oferta S&OP', type: 'bar', itemStyle: { color: theme.tpPrimary, borderRadius: [4, 4, 0, 0] }, data: m.map(x => x.oferta_total) },
          { name: 'Plan de Producción', type: 'line', smooth: true, symbol: 'circle', symbolSize: 5, lineStyle: GOAL_LINE_STYLES.base(theme.tpCap), itemStyle: { color: theme.tpCap }, data: m.map(x => x.plan_maestro) },
          { name: 'Presupuesto', type: 'line', smooth: true, symbol: 'diamond', symbolSize: 6, lineStyle: { ...GOAL_LINE_STYLES.stretch(theme.budget), width: 2.2 }, itemStyle: { color: theme.budget }, data: m.map(x => x.presupuesto) },
        ],
      };
    }

    if (this.vista() === 'acumulado') {
      const sAc = this.serieFiltrada();
      let accOf = 0;
      let accPl = 0;
      let accPr = 0;
      const ofData: number[] = [];
      const plData: number[] = [];
      const prData: number[] = [];
      for (const r of sAc) {
        accOf += Number(r.oferta_total || 0);
        accPl += Number(r.plan_maestro || 0);
        accPr += Number(r.presupuesto || 0);
        ofData.push(Math.round(accOf));
        plData.push(Math.round(accPl));
        prData.push(Math.round(accPr));
      }
      const maxA = Math.max(accOf, accPl, accPr, 1);
      const yMaxA = Math.ceil((maxA * 1.12) / 100000) * 100000;
      return {
        tooltip: crispTooltip(dark, 'axis'),
        legend: { top: 0, left: 0, data: ['Oferta Acumulada', 'Plan Acumulado', 'Presupuesto Acumulado'], textStyle: { color: axisClr, fontSize: 11 } },
        grid: { left: 54, right: 16, top: 44, bottom: 28 },
        xAxis: { type: 'category', data: sAc.map(x => x.semana_num), axisLabel: { color: axisClr, fontSize: 10, interval: Math.max(0, Math.floor(sAc.length / 10) - 1) }, axisLine: { lineStyle: { color: gridClr } } },
        yAxis: { type: 'value', max: yMaxA, axisLabel: { color: axisClr, fontSize: 10, formatter: theme.yAxisFormatCompact }, splitLine: { lineStyle: { color: gridClr, type: 'dashed' } } },
        series: [
          {
            name: 'Oferta Acumulada',
            type: 'line',
            smooth: true,
            symbol: 'none',
            lineStyle: { width: 2.6, color: theme.tpPrimary },
            itemStyle: { color: theme.tpPrimary },
            areaStyle: { color: withAlpha(theme.tpPrimary, dark ? 0.18 : 0.12) },
            data: ofData,
          },
          {
            name: 'Plan Acumulado',
            type: 'line',
            smooth: true,
            symbol: 'none',
            lineStyle: GOAL_LINE_STYLES.base(theme.tpCap),
            itemStyle: { color: theme.tpCap },
            data: plData,
          },
          {
            name: 'Presupuesto Acumulado',
            type: 'line',
            smooth: true,
            symbol: 'none',
            lineStyle: { ...GOAL_LINE_STYLES.stretch(theme.budget), width: 2.2 },
            itemStyle: { color: theme.budget },
            data: prData,
          },
        ],
      };
    }

    const s = this.serieFiltrada();
    const glPlanProm = (d.goal_lines || []).find((g) => g.id === 'plan_maestro_promedio');
    const yrIdx = s.findIndex((x, i) => i > 0 && x.semana_num.slice(0, 4) !== s[i - 1].semana_num.slice(0, 4));
    const yrMark: any[] = yrIdx > 0 ? [{
      xAxis: yrIdx,
      label: {
        formatter: s[yrIdx].semana_num.slice(0, 4),
        color: theme.axisClr,
        fontSize: 10,
        fontWeight: 700,
        position: 'insideEndTop' as const,
        distance: 22,
        backgroundColor: theme.pillBg,
        borderRadius: 4,
        padding: [2, 5],
      },
      lineStyle: this.yrMarkLineStyle(dark, theme.tpCap),
    }] : [];
    if (glPlanProm && glPlanProm.value > 0) {
      yrMark.push({
        yAxis: glPlanProm.value,
        label: { show: false },
        lineStyle: goalLineStyleForKind(glPlanProm.kind, withAlpha(theme.tpCap, 0.45)),
      });
    }

    // Franjas de temporadas configuradas con índice entero exacto + padding ±bw/2 (evita redondeo OrdinalScale de x.5)
    interface SeasonBand {
      startIdx: number;
      endIdx: number;
      title: string;
      showLabel: boolean;
      style: { color: string; borderColor: string; borderWidth: number };
    }
    const seasonBands: SeasonBand[] = [];
    let hStart = -1;
    let hCurr = '';
    let bandIdx = 0;
    for (let i = 0; i <= s.length; i++) {
      const rawName = i < s.length ? String(s[i].holiday || 'Regular') : '';
      const isReg = rawName.toLowerCase() === 'regular' || rawName.toLowerCase() === 'everyday';
      const hName = i < s.length ? (isReg ? 'Every Day' : rawName) : '';
      if (i < s.length && hName === hCurr) continue;
      if (hStart >= 0 && hCurr) {
        const span = i - hStart;
        const esEveryDay = hCurr === 'Every Day';
        const isEmerald = !esEveryDay && bandIdx % 2 === 1;
        bandIdx++;
        const semIni = fmtSem(s[hStart].semana_num);
        const semFin = fmtSem(s[i - 1].semana_num);
        const bandTitle = !esEveryDay && span >= 2 ? `${hCurr}\n${semIni}–${semFin}` : hCurr;
        seasonBands.push({
          startIdx: hStart,
          endIdx: i - 1,
          title: bandTitle,
          showLabel: !esEveryDay || span >= 6,
          style: this.seasonBandItemStyle(esEveryDay, isEmerald, dark, theme.tpPrimary, theme.tpCap),
        });
      }
      if (i < s.length) {
        hStart = i;
        hCurr = hName;
      }
    }

    const peakIndices = new Set<number>();
    const sortedByVal = s.map((x, i) => ({ v: x.oferta_total, i })).sort((a, b) => b.v - a.v);
    for (const item of sortedByVal) {
      if (Array.from(peakIndices).every(idx => Math.abs(idx - item.i) >= 6)) {
        peakIndices.add(item.i);
        if (peakIndices.size === 3) break;
      }
    }
    const minIdx = s.reduce((best, x, i) => (x.oferta_total < s[best].oferta_total ? i : best), 0);
    const maxVal = Math.max(...s.map(x => Math.max(x.oferta_total || 0, x.plan_maestro || 0, x.presupuesto || 0)), 1);
    const yMax = Math.ceil((maxVal * 1.4) / 50000) * 50000;
    const hasPres = Boolean(d.kpis.tiene_presupuesto);
    const legendData = ['Oferta Proyectada', 'Plan de Producción'];
    if (hasPres) legendData.push('Presupuesto');
    return {
      animationDuration: 260,
      animationDurationUpdate: 160,
      tooltip: {
        ...crispTooltip(dark, 'axis'),
        formatter: (params: any) => {
          const items = (Array.isArray(params) ? params : [params]).filter(
            (p: any) => p.seriesName !== '_labels' && p.seriesName !== '_season_bands',
          );
          if (!items.length) return '';
          const idx = items[0].dataIndex;
          const hol = s[idx]?.holiday && s[idx].holiday !== 'Every Day' ? ` · <b>${s[idx].holiday}</b>` : '';
          const lines = [`<div style="font-weight:700;margin-bottom:4px;">${items[0].axisValue}${hol}</div>`];
          for (const it of items) {
            lines.push(`<div>${it.marker} ${it.seriesName}: <b>${fmtInt(Number(it.value || 0))}</b></div>`);
          }
          return lines.join('');
        },
      },
      legend: { top: 0, left: 0, data: legendData, textStyle: { color: axisClr, fontSize: 11 } },
      grid: { left: 48, right: 14, top: 52, bottom: 26 },
      xAxis: {
        type: 'category',
        data: s.map(x => fmtSem(x.semana_num)),
        axisLabel: {
          color: axisClr,
          fontSize: 10.5,
          interval: s.length > 36 ? 3 : (s.length > 18 ? 1 : 0),
          rotate: 0,
        },
        axisLine: { lineStyle: { color: gridClr } },
      },
      yAxis: {
        type: 'value',
        max: yMax,
        axisLabel: {
          color: axisClr,
          fontSize: 10.5,
          formatter: theme.yAxisFormatCompact,
        },
        splitLine: { lineStyle: { color: gridClr, type: 'dashed' } },
      },
      series: [
        {
          name: '_season_bands',
          type: 'custom',
          silent: true,
          tooltip: { show: false },
          z: 0,
          encode: { x: -1, y: -1 },
          data: seasonBands.map((_, idx) => idx),
          renderItem: (params: any, api: any) => {
            const band = seasonBands[params.dataIndex];
            if (!band) return null;
            const x0 = api.coord([band.startIdx, 0])[0];
            const x1 = api.coord([band.endIdx, 0])[0];
            const bw = api.size([1, 0])[0];
            const left = x0 - bw / 2;
            const width = (x1 - x0) + bw;
            const cs = params.coordSys;
            const children: any[] = [
              {
                type: 'rect',
                shape: { x: left, y: cs.y, width, height: cs.height },
                style: {
                  fill: band.style.color,
                  stroke: band.style.borderColor,
                  lineWidth: band.style.borderWidth,
                },
              },
            ];
            if (band.showLabel) {
              children.push({
                type: 'text',
                style: {
                  text: band.title,
                  x: left + width / 2,
                  y: cs.y + 6,
                  fill: theme.axisClr,
                  font: '600 10px Inter, system-ui, sans-serif',
                  textAlign: 'center',
                  textVerticalAlign: 'top',
                  lineHeight: 13,
                },
              });
            }
            return { type: 'group', children };
          },
        },
        {
          name: 'Oferta Proyectada',
          type: 'bar',
          itemStyle: {
            color: theme.tpPrimary,
            borderRadius: [4, 4, 0, 0],
          },
          data: s.map(x => x.oferta_total),
          markLine: { symbol: 'none', silent: true, animation: false, data: yrMark },
        },
        {
          name: 'Plan de Producción',
          type: 'line',
          smooth: true,
          symbol: 'none',
          lineStyle: GOAL_LINE_STYLES.base(theme.tpCap),
          itemStyle: { color: theme.tpCap },
          data: s.map(x => x.plan_maestro),
        },
        ...(hasPres ? [{
          name: 'Presupuesto',
          type: 'line' as const,
          smooth: true,
          symbol: 'none',
          lineStyle: { ...GOAL_LINE_STYLES.stretch(theme.budget), width: 2.2 },
          itemStyle: { color: theme.budget },
          data: s.map(x => x.presupuesto || 0),
        }] : []),
        {
          name: '_labels',
          type: 'line',
          symbol: 'circle',
          symbolSize: (_v: any, p: any) => (peakIndices.has(p.dataIndex) || p.dataIndex === minIdx ? 5 : 0),
          itemStyle: { color: theme.labelClr },
          lineStyle: { width: 0, opacity: 0 },
          silent: true,
          z: 10,
          label: { show: false },
          data: s.map((x, i) => {
            const v = Number(x.oferta_total || 0);
            const isPeak = peakIndices.has(i);
            const isMin = i === minIdx;
            if (!isPeak && !isMin) return v;
            const topAnchor = Math.max(
              v,
              Number(x.plan_maestro || 0),
              hasPres ? Number(x.presupuesto || 0) : 0,
            );
            return {
              value: topAnchor,
              label: {
                show: true,
                position: 'top',
                distance: 4,
                offset: [0, -2],
                fontSize: 10,
                fontWeight: 700,
                ...crispLabelPill(dark),
                formatter: isPeak ? `${Math.round(v / 1000)}k` : `Min ${Math.round(v / 1000)}k`,
              },
            };
          }),
        },
      ],
    };
  });

  ngOnInit(): void {
    this.cargar(52);
    this.api.getEstadoIngestas().subscribe({
      next: (r) => this.fuentesIngesta.set(r?.fuentes || []),
      error: () => {},
    });
  }

  onAnioChange(y: string): void {
    this.anioFiltro.set(y);
    const nextH = y ? Math.max(this.horizonte(), 55) : (this.horizonte() === 55 ? 52 : this.horizonte());
    this.cargar(nextH);
  }

  onTempChange(t: string): void {
    this.tempFiltro.set(t);
    this.cargar(this.horizonte());
  }

  onEspecieChange(e: string): void {
    this.especieFiltro.set(e);
    this.cargar(this.horizonte());
  }

  cargar(h: number): void {
    this.horizonte.set(h);
    if (h <= 14 && this.anioFiltro()) {
      this.anioFiltro.set('');
    }
    this.load$.next({ horizonte: h, anio: this.anioFiltro(), temporada: this.tempFiltro(), especie: this.especieFiltro() });
  }
}

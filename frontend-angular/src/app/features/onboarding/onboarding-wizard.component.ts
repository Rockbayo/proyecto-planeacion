import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { SopApiService } from '../../core/services/sop-api.service';
import { ToastService } from '../../shared/toast/toast.service';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ExcelPreviewResponse } from '../../core/models/sop.model';

type PlantillaKey = 'bloques_camas' | 'variedades' | 'siembra_actual' | 'presupuesto';

interface PlantillaSlot {
  key: PlantillaKey;
  titulo: string;
  desc: string;
  archivo: string;
}

const PLANTILLA_SLOTS: PlantillaSlot[] = [
  {
    key: 'bloques_camas',
    titulo: '1. Bloques, Naves & Camas',
    desc: 'Define la estructura física exacta (Bloque, Nave, Lado, Cama, Area_m2) y actualiza Capacidad.',
    archivo: 'Plantilla_TerraPlan_Bloques_Camas.xlsx',
  },
  {
    key: 'variedades',
    titulo: '2. Catálogo de Variedades',
    desc: 'Registra variedades, flor, color, estado y duración del ciclo fenológico en semanas.',
    archivo: 'Plantilla_TerraPlan_Variedades.xlsx',
  },
  {
    key: 'siembra_actual',
    titulo: '3. Inventario de Siembra Actual',
    desc: 'Carga las camas sembradas en suelo (hoja Export) con fecha de siembra y plantas.',
    archivo: 'Plantilla_TerraPlan_Siembra_Actual.xlsx',
  },
  {
    key: 'presupuesto',
    titulo: '4. Plan / Presupuesto Semanal',
    desc: 'Carga metas semanales (Unids Semana) por año y temporada comercial (Holiday).',
    archivo: 'Plantilla_TerraPlan_Presupuesto.xlsx',
  },
];

@Component({
  selector: 'app-onboarding-wizard',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, StatusBadgeComponent, SproutLoaderComponent],
  template: `
    <div class="onb-page">
      <div class="apex-card onb-header-card">
        <div class="onb-top-row">
          <div>
            <h2 class="onb-title">Asistente de Finca — Listo en 15 Minutos</h2>
            <p class="onb-sub">Configuración guiada de identidad climática, cultivos, plantillas oficiales y primer Balance S&amp;OP.</p>
          </div>
          <div class="onb-sede-pill">
            <span>Finca activa:</span>
            <strong>{{ api.sedeId() }}</strong>
          </div>
        </div>

        <div class="onb-stepper" role="tablist" aria-label="Pasos de configuración">
          @for (st of steps; track st.num) {
            <button
              type="button"
              class="step-btn"
              [class.active]="step() === st.num"
              [class.done]="step() > st.num"
              (click)="step.set(st.num)">
              <span class="step-num">{{ st.num }}</span>
              <span class="step-txt">
                <strong>{{ st.title }}</strong>
                <small>{{ st.sub }}</small>
              </span>
            </button>
          }
        </div>
      </div>

      @if (loading()) {
        <div class="apex-card onb-loading">
          <app-sprout-loader size="md" label="Cargando configuración de la finca..." />
        </div>
      } @else {
        <!-- PASO 1: Identidad & Clima Satelital -->
        @if (step() === 1) {
          <div class="apex-card onb-body">
            <div class="onb-sec-head">
              <div>
                <h3>Paso 1 · Identidad &amp; Clima Satelital (Open-Meteo)</h3>
                <p>Selecciona si deseas configurar la finca actual o dar de alta una nueva sede en el clúster.</p>
              </div>
              @if (actorIsSuper()) {
                <div class="mode-switch">
                  <button type="button" class="apex-btn" [class.primary]="!createMode()" (click)="createMode.set(false)">Finca Activa ({{ api.sedeId() }})</button>
                  <button type="button" class="apex-btn" [class.primary]="createMode()" (click)="createMode.set(true)">+ Nueva Finca</button>
                </div>
              }
            </div>

            @if (createMode()) {
              <div class="form-grid-3">
                <label class="fld"><span>Código Sede *</span><input type="text" placeholder="Ej. S2" [(ngModel)]="newSede.codigo" /></label>
                <label class="fld"><span>Nombre Comercial *</span><input type="text" placeholder="Ej. Finca La Pradera" [(ngModel)]="newSede.nombre" /></label>
                <label class="fld"><span>Finca / Grupo</span><input type="text" placeholder="Ej. Grupo Norte" [(ngModel)]="newSede.finca_grupo" /></label>
                <label class="fld">
                  <span>Perfil de Cultivo</span>
                  <select [(ngModel)]="newSede.tipo_cultivo">
                    <option value="ciclo_corto">Ciclo corto</option>
                    <option value="perenne">Perenne</option>
                    <option value="mixto">Mixto</option>
                  </select>
                </label>
                <label class="fld">
                  <span>País</span>
                  <select [ngModel]="newSede.pais" (ngModelChange)="onPaisChange(newSede, $event)">
                    @for (p of geoPaises(); track p) { <option [value]="p">{{ p }}</option> }
                  </select>
                </label>
                @if (newSede.pais === 'Colombia' && geoDepartamentos().length) {
                  <label class="fld">
                    <span>Departamento</span>
                    <select [ngModel]="newSede.departamento" (ngModelChange)="onDptoChange(newSede, $event)">
                      <option value="">Seleccionar...</option>
                      @for (dp of geoDepartamentos(); track dp.codigo) { <option [value]="dp.nombre">{{ dp.nombre }}</option> }
                    </select>
                  </label>
                  <label class="fld">
                    <span>Municipio (DIVIPOLA)</span>
                    <select [ngModel]="newSede.municipio_ciudad" (ngModelChange)="onMpioChange(newSede, $event)" [disabled]="!newSede.departamento">
                      <option value="">Seleccionar...</option>
                      @for (mp of municipiosPara(newSede.departamento); track mp.codigo) { <option [value]="mp.nombre">{{ mp.nombre }}</option> }
                    </select>
                  </label>
                } @else {
                  <label class="fld"><span>Departamento / Estado</span><input type="text" [(ngModel)]="newSede.departamento" /></label>
                  <label class="fld"><span>Municipio / Ciudad</span><input type="text" [(ngModel)]="newSede.municipio_ciudad" /></label>
                }
                <label class="fld"><span>Latitud</span><input type="number" step="any" [(ngModel)]="newSede.latitud" /></label>
                <label class="fld"><span>Longitud</span><input type="number" step="any" [(ngModel)]="newSede.longitud" /></label>
                <label class="fld"><span>Camas Comerciales Iniciales</span><input type="number" [(ngModel)]="newSede.camas_comerciales_actual" /></label>
                <label class="fld"><span>Área Productiva Inicial (m²)</span><input type="number" [(ngModel)]="newSede.area_productiva_actual_m2" /></label>
                <label class="fld"><span>Zona Horaria IANA</span><input type="text" [(ngModel)]="newSede.timezone" /></label>
              </div>
            } @else {
              <div class="form-grid-3">
                <label class="fld"><span>Código</span><input type="text" [value]="sede.codigo || api.sedeId()" disabled /></label>
                <label class="fld"><span>Finca / Grupo</span><input type="text" [(ngModel)]="sede.finca_grupo" /></label>
                <label class="fld">
                  <span>Perfil de Cultivo</span>
                  <select [(ngModel)]="sede.tipo_cultivo">
                    <option value="ciclo_corto">Ciclo corto</option>
                    <option value="perenne">Perenne</option>
                    <option value="mixto">Mixto</option>
                  </select>
                </label>
                <label class="fld">
                  <span>País</span>
                  <select [ngModel]="sede.pais || 'Colombia'" (ngModelChange)="onPaisChange(sede, $event)">
                    @for (p of geoPaises(); track p) { <option [value]="p">{{ p }}</option> }
                  </select>
                </label>
                @if ((sede.pais || 'Colombia') === 'Colombia' && geoDepartamentos().length) {
                  <label class="fld">
                    <span>Departamento</span>
                    <select [ngModel]="sede.departamento || ''" (ngModelChange)="onDptoChange(sede, $event)">
                      <option value="">Seleccionar...</option>
                      @for (dp of geoDepartamentos(); track dp.codigo) { <option [value]="dp.nombre">{{ dp.nombre }}</option> }
                    </select>
                  </label>
                  <label class="fld">
                    <span>Municipio (DIVIPOLA)</span>
                    <select [ngModel]="sede.municipio_ciudad || ''" (ngModelChange)="onMpioChange(sede, $event)" [disabled]="!sede.departamento">
                      <option value="">Seleccionar...</option>
                      @for (mp of municipiosPara(sede.departamento); track mp.codigo) { <option [value]="mp.nombre">{{ mp.nombre }}</option> }
                    </select>
                  </label>
                } @else {
                  <label class="fld"><span>Departamento / Estado</span><input type="text" [(ngModel)]="sede.departamento" /></label>
                  <label class="fld"><span>Municipio / Ciudad</span><input type="text" [(ngModel)]="sede.municipio_ciudad" /></label>
                }
                <label class="fld"><span>Latitud (Open-Meteo)</span><input type="number" step="any" [(ngModel)]="sede.latitud" /></label>
                <label class="fld"><span>Longitud (Open-Meteo)</span><input type="number" step="any" [(ngModel)]="sede.longitud" /></label>
                <label class="fld"><span>Zona Horaria IANA</span><input type="text" [(ngModel)]="sede.timezone" /></label>
              </div>
            }

            <div class="onb-actions">
              <span class="hint-txt">Las coordenadas enlazan automáticamente la telemetría climática GDD de la finca.</span>
              <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarPaso1()">
                {{ saving() ? 'Guardando...' : (createMode() ? 'Crear Finca y Continuar →' : 'Guardar Identidad y Continuar →') }}
              </button>
            </div>
          </div>
        }

        <!-- PASO 2: Cultivos, Ciclos & Temporadas -->
        @if (step() === 2) {
          <div class="apex-card onb-body">
            <div class="onb-sec-head">
              <div>
                <h3>Paso 2 · Cultivos, Ciclos &amp; Temporadas</h3>
                <p>Define las especies productivas, su unidad de medida, días de preparación de cama y temporadas activas.</p>
              </div>
            </div>

            <div class="two-col">
              <div class="sub-panel">
                <h4>Especies Configuradas ({{ cultivos().length }})</h4>
                <div class="apex-table-wrap">
                  <table class="apex-table compact-tbl">
                    <thead>
                      <tr><th>Especie</th><th>Ciclo</th><th>Unidad</th><th>Prep. Cama</th><th>Ciclo (d)</th><th>Estado</th></tr>
                    </thead>
                    <tbody>
                      @for (c of cultivos(); track c.id) {
                        <tr>
                          <td><strong>{{ c.nombre }}</strong></td>
                          <td>{{ c.tipo_ciclo === 'perenne' ? 'Perenne' : 'Ciclo corto' }}</td>
                          <td>{{ c.unidad_produccion || 'tallos' }}</td>
                          <td class="tabular-nums">{{ c.dias_preparacion_cama ?? 3 }} d</td>
                          <td class="tabular-nums">{{ c.dias_ciclo }} d</td>
                          <td><app-status-badge [label]="c.activa ? 'Activa' : 'Inactiva'" [status]="c.activa ? 'optimal' : 'neutral'" /></td>
                        </tr>
                      } @empty {
                        <tr><td colspan="6" class="u-empty-cell">Sin especies registradas todavía.</td></tr>
                      }
                    </tbody>
                  </table>
                </div>
              </div>

              <div class="sub-panel">
                <h4>Agregar o Actualizar Especie</h4>
                <div class="form-grid-2">
                  <label class="fld"><span>Nombre Especie *</span><input type="text" placeholder="Ej. Rosa, Daisy, Hydrangea" [(ngModel)]="newCultivo.nombre" /></label>
                  <label class="fld">
                    <span>Tipo de Ciclo</span>
                    <select [(ngModel)]="newCultivo.tipo_ciclo">
                      <option value="ciclo_corto">Ciclo corto</option>
                      <option value="perenne">Perenne</option>
                    </select>
                  </label>
                  <label class="fld">
                    <span>Unidad Producción</span>
                    <select [(ngModel)]="newCultivo.unidad_produccion">
                      <option value="tallos">Tallos</option>
                      <option value="ramos">Ramos</option>
                      <option value="kg">Kilogramos (kg)</option>
                    </select>
                  </label>
                  <label class="fld"><span>Días Prep. Cama</span><input type="number" [(ngModel)]="newCultivo.dias_preparacion_cama" /></label>
                  <label class="fld"><span>Días Ciclo</span><input type="number" [(ngModel)]="newCultivo.dias_ciclo" /></label>
                  <label class="fld"><span>Semanas Enraizamiento</span><input type="number" [(ngModel)]="newCultivo.semanas_enraizamiento" /></label>
                </div>
                <div class="inline-end">
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="agregarCultivo()">Guardar Especie</button>
                </div>

                <div class="temp-box">
                  <h4>Temporadas Comerciales ({{ temporadas().length }})</h4>
                  <div class="temp-chips">
                    @for (t of temporadas(); track t) {
                      <span class="temp-chip">{{ t }}</span>
                    } @empty {
                      <span class="hint-txt">Se poblarán al cargar el Presupuesto o MVA.</span>
                    }
                  </div>
                  @if (temporadas().length) {
                    <div class="temp-create-row">
                      <input type="text" placeholder="Nueva temporada (ej. MADRES_27)" [(ngModel)]="newTemporada.nueva" />
                      <select [(ngModel)]="newTemporada.base">
                        @for (t of temporadas(); track t) { <option [value]="t">Base: {{ t }}</option> }
                      </select>
                      <button type="button" class="apex-btn" [disabled]="saving()" (click)="crearTemporada()">Crear</button>
                    </div>
                  }
                </div>
              </div>
            </div>

            <div class="onb-actions">
              <button type="button" class="apex-btn" (click)="step.set(1)">← Paso 1</button>
              <button type="button" class="apex-btn primary" (click)="step.set(3)">Continuar a Plantillas →</button>
            </div>
          </div>
        }

        <!-- PASO 3: Estructura & Datos (Plantillas Oficiales TerraPlan) -->
        @if (step() === 3) {
          <div class="apex-card onb-body">
            <div class="onb-sec-head">
              <div>
                <h3>Paso 3 · Estructura &amp; Datos (Plantillas Oficiales TerraPlan)</h3>
                <p>Descarga cada plantilla oficial, selecciona tu archivo Excel para previsualizar columnas y confirma la carga.</p>
              </div>
            </div>

            <div class="tpl-grid">
              @for (slot of plantillaSlots; track slot.key) {
                <div class="tpl-card">
                  <div class="tpl-head">
                    <div>
                      <strong>{{ slot.titulo }}</strong>
                      <p>{{ slot.desc }}</p>
                    </div>
                    <button type="button" class="apex-btn" (click)="descargarPlantilla(slot.key, slot.archivo)">
                      Descargar .xlsx
                    </button>
                  </div>

                  <div class="tpl-upload-row">
                    <input
                      #fileInp
                      type="file"
                      accept=".xlsx,.xls"
                      hidden
                      (change)="onSelectArchivo(slot.key, $event)" />
                    <button type="button" class="apex-btn" (click)="fileInp.click()">
                      ↑ Seleccionar Excel (.xlsx)
                    </button>
                    @if (selectedFiles()[slot.key]) {
                      <button
                        type="button"
                        class="apex-btn primary"
                        [disabled]="uploadingKey() === slot.key"
                        (click)="confirmarCarga(slot.key)">
                        {{ uploadingKey() === slot.key ? 'Cargando...' : 'Confirmar Carga' }}
                      </button>
                    }
                  </div>

                  @if (previews()[slot.key]; as prev) {
                    <div class="preview-box">
                      <div class="prev-meta">
                        <span><strong>{{ prev.archivo }}</strong> ({{ prev.tamano_kb }} KB)</span>
                        <span>{{ prev.filas }} filas · Hojas: {{ prev.hojas.join(', ') }}</span>
                      </div>
                      <div class="prev-cols">
                        @for (col of prev.columnas.slice(0, 8); track col) {
                          <span class="col-tag">{{ col }}</span>
                        }
                      </div>
                    </div>
                  }

                  @if (uploadStatus()[slot.key]; as st) {
                    <div class="upload-res">
                      <app-status-badge [label]="st.msg" [status]="st.ok ? 'optimal' : 'critical'" />
                    </div>
                  }
                </div>
              }
            </div>

            <div class="onb-actions">
              <button type="button" class="apex-btn" (click)="step.set(2)">← Paso 2</button>
              <button type="button" class="apex-btn primary" (click)="irPaso4()">Verificar Salud y Primer Balance →</button>
            </div>
          </div>
        }

        <!-- PASO 4: Primer Balance S&OP -->
        @if (step() === 4) {
          <div class="apex-card onb-body">
            <div class="onb-sec-head">
              <div>
                <h3>Paso 4 · Verificación de Salud &amp; Primer Balance S&amp;OP</h3>
                <p>Diagnóstico automático de la finca <strong>{{ salud()?.sede?.codigo || api.sedeId() }}</strong> antes de iniciar la planeación.</p>
              </div>
              <button type="button" class="apex-btn" (click)="cargarSalud()">Recalcular Diagnóstico</button>
            </div>

            @if (salud(); as s) {
              <div class="apex-kpi-grid">
                <div class="apex-card kpi-mini">
                  <span>Camas Maestro</span>
                  <strong class="tabular-nums">{{ s.camas_maestro_count }}</strong>
                  <small>{{ s.bloques_count }} bloque(s)</small>
                </div>
                <div class="apex-card kpi-mini">
                  <span>Especies Activas</span>
                  <strong class="tabular-nums">{{ s.cultivos_activos }}</strong>
                  <small>{{ s.sede?.tipo_cultivo || 'ciclo_corto' }}</small>
                </div>
                <div class="apex-card kpi-mini">
                  <span>Variedades</span>
                  <strong class="tabular-nums">{{ s.variedades_count }}</strong>
                  <small>Catálogo maestro</small>
                </div>
                <div class="apex-card kpi-mini">
                  <span>Siembras / Presupuesto</span>
                  <strong class="tabular-nums">{{ s.siembras_count }} / {{ s.presupuesto_count }}</strong>
                  <small>Lotes / Semanas</small>
                </div>
              </div>

              <div class="checks-list">
                @for (chk of s.checks || []; track chk.key) {
                  <div class="check-row">
                    <div>
                      <strong>{{ chk.label }}</strong>
                      <small>{{ chk.detalle }}</small>
                    </div>
                    <app-status-badge [label]="chk.ok ? 'Listo' : 'Pendiente'" [status]="chk.ok ? 'optimal' : 'warning'" />
                  </div>
                }
              </div>

              <div class="onb-actions">
                <button type="button" class="apex-btn" (click)="step.set(3)">← Volver a Plantillas</button>
                <button type="button" class="apex-btn primary" (click)="irResumen()">
                  Ir al Resumen Ejecutivo S&amp;OP →
                </button>
              </div>
            }
          </div>
        }
      }
    </div>
  `,
  styles: [`
    .onb-page { display: flex; flex-direction: column; gap: 12px; }
    .onb-header-card { display: flex; flex-direction: column; gap: 14px; }
    .onb-top-row { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
    .onb-title { margin: 0; font-size: 18px; font-weight: 700; color: var(--text-primary); }
    .onb-sub { margin: 2px 0 0; font-size: 12.5px; color: var(--text-secondary); }
    .onb-sede-pill {
      display: inline-flex; align-items: center; gap: 6px; padding: 5px 12px; border-radius: 9999px;
      background: var(--bg-subtle); border: 1px solid var(--border-subtle); font-size: 12px; color: var(--text-secondary);
      strong { color: var(--tp-brand-primary); }
    }
    .onb-stepper { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
    .step-btn {
      display: flex; align-items: center; gap: 10px; padding: 10px 12px; border-radius: 10px;
      border: 1px solid var(--border-subtle); background: var(--bg-subtle); color: var(--text-secondary);
      text-align: left; cursor: pointer;
      &.active { border-color: var(--tp-brand-primary); background: var(--surface-nav-active); color: var(--text-primary); }
      &.done .step-num { background: var(--tp-brand-primary); color: #fff; }
    }
    .step-num {
      width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; flex-shrink: 0;
      font-size: 11.5px; font-weight: 700; background: var(--bg-surface); border: 1px solid var(--border-strong);
    }
    .step-txt { display: flex; flex-direction: column; min-width: 0; strong { font-size: 12.5px; } small { font-size: 11px; color: var(--text-muted); } }
    .onb-loading { display: flex; justify-content: center; padding: 36px; }
    .onb-wrap, .onb-body, .sub-panel, .temp-box, .fld { display: flex; flex-direction: column; }
    .onb-wrap, .onb-body { flex: 1 1 0%; min-height: 0; }
    .onb-wrap { gap: 12px; }
    .onb-body { gap: 16px; overflow: auto; }
    .onb-actions { margin-top: auto; flex-shrink: 0; }
    .onb-sec-head {
      display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap;
      h3 { margin: 0; font-size: 15px; font-weight: 700; color: var(--text-primary); }
      p { margin: 2px 0 0; font-size: 12px; color: var(--text-secondary); }
    }
    .mode-switch { display: flex; gap: 6px; }
    .form-grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
    .form-grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .two-col { display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 16px; }
    .sub-panel { gap: 10px; h4 { margin: 0; font-size: 13px; font-weight: 700; } }
    .fld {
      gap: 4px; font-size: 11.5px; font-weight: 600; color: var(--text-secondary);
      input, select {
        height: 34px; padding: 0 9px; border-radius: 7px; border: 1px solid var(--border-strong);
        background: var(--bg-subtle); color: var(--text-primary); font-size: 12.5px;
      }
    }
    .inline-end { display: flex; justify-content: flex-end; }
    .temp-box { border-top: 1px solid var(--border-subtle); padding-top: 10px; gap: 8px; }
    .temp-chips { display: flex; flex-wrap: wrap; gap: 6px; }
    .temp-chip { padding: 3px 9px; border-radius: 9999px; font-size: 11px; font-weight: 600; background: var(--bg-subtle); border: 1px solid var(--border-subtle); }
    .temp-create-row {
      display: flex; gap: 6px; flex-wrap: wrap;
      input, select { height: 30px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px; }
    }
    .tpl-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
    .tpl-card {
      display: flex; flex-direction: column; gap: 10px; padding: 14px; border-radius: 10px;
      background: var(--bg-subtle); border: 1px solid var(--border-subtle);
    }
    .tpl-head {
      display: flex; align-items: flex-start; justify-content: space-between; gap: 10px;
      strong { font-size: 13px; color: var(--text-primary); }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--text-secondary); }
    }
    .tpl-upload-row { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 12px; }
    .preview-box {
      padding: 8px 10px; border-radius: 8px; background: var(--bg-surface); border: 1px solid var(--border-subtle);
      display: flex; flex-direction: column; gap: 6px;
    }
    .prev-meta { display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px; color: var(--text-secondary); flex-wrap: wrap; }
    .prev-cols { display: flex; flex-wrap: wrap; gap: 4px; }
    .col-tag { font-size: 10.5px; padding: 2px 6px; border-radius: 4px; background: var(--bg-subtle); border: 1px solid var(--border-subtle); }
    .kpi-mini {
      display: flex; flex-direction: column; gap: 2px;
      span { font-size: 11px; color: var(--text-muted); font-weight: 600; }
      strong { font-size: 20px; color: var(--text-primary); }
      small { font-size: 11px; color: var(--text-secondary); }
    }
    .checks-list { display: flex; flex-direction: column; gap: 8px; }
    .check-row {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 10px 12px; border-radius: 9px; background: var(--bg-subtle); border: 1px solid var(--border-subtle);
      strong { display: block; font-size: 13px; color: var(--text-primary); }
      small { font-size: 11.5px; color: var(--text-secondary); }
    }
    .onb-actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-top: 8px; border-top: 1px solid var(--border-subtle); flex-wrap: wrap; }
    .hint-txt { font-size: 11.5px; color: var(--text-muted); }
    @media (max-width: 960px) {
      .onb-stepper, .form-grid-3, .two-col, .tpl-grid { grid-template-columns: 1fr; }
    }
  `],
})
export class OnboardingWizardComponent implements OnInit {
  readonly api = inject(SopApiService);
  private readonly toast = inject(ToastService);
  private readonly router = inject(Router);

  readonly steps = [
    { num: 1, title: 'Identidad & Clima', sub: 'Sede y Open-Meteo' },
    { num: 2, title: 'Cultivos & Ciclos', sub: 'Especies y temporadas' },
    { num: 3, title: 'Estructura & Datos', sub: 'Plantillas oficiales' },
    { num: 4, title: 'Primer Balance', sub: 'Salud S&OP' },
  ];

  readonly plantillaSlots = PLANTILLA_SLOTS;
  readonly step = signal(1);
  readonly loading = signal(true);
  readonly saving = signal(false);
  readonly createMode = signal(false);
  readonly actorIsSuper = signal(false);

  readonly geoPaises = signal<string[]>(['Colombia', 'Ecuador', 'México', 'Perú', 'Chile', 'Estados Unidos', 'Otro']);
  readonly geoDepartamentos = signal<Array<{ codigo: string; nombre: string; municipios: Array<{ codigo: string; nombre: string; latitud: number; longitud: number }> }>>([]);

  readonly cultivos = signal<any[]>([]);
  readonly temporadas = signal<string[]>([]);
  readonly salud = signal<any>(null);

  readonly selectedFiles = signal<Partial<Record<PlantillaKey, File>>>({});
  readonly previews = signal<Partial<Record<PlantillaKey, ExcelPreviewResponse>>>({});
  readonly uploadStatus = signal<Partial<Record<PlantillaKey, { ok: boolean; msg: string }>>>({});
  readonly uploadingKey = signal<PlantillaKey | null>(null);

  sede: any = {
    codigo: '', finca_grupo: 'Principal', tipo_cultivo: 'ciclo_corto',
    pais: 'Colombia', departamento: '', municipio_ciudad: '',
    latitud: 4.86, longitud: -74.06, timezone: 'America/Bogota',
  };

  newSede: any = {
    codigo: '', nombre: '', finca_grupo: '', tipo_cultivo: 'ciclo_corto',
    pais: 'Colombia', departamento: '', municipio_ciudad: '',
    latitud: 4.86, longitud: -74.06, timezone: 'America/Bogota',
    camas_comerciales_actual: 200, area_productiva_actual_m2: 7200,
  };

  newCultivo = {
    nombre: '', tipo_ciclo: 'ciclo_corto', unidad_produccion: 'tallos',
    dias_preparacion_cama: 3, dias_ciclo: 84, semanas_enraizamiento: 3, activa: true,
  };

  newTemporada = { nueva: '', base: '' };

  ngOnInit(): void {
    this.api.getGeoUbicaciones().subscribe({
      next: (g) => {
        if (Array.isArray(g?.paises) && g.paises.length) this.geoPaises.set(g.paises);
        if (Array.isArray(g?.departamentos)) {
          this.geoDepartamentos.set(g.departamentos);
          this.precargarDivipolaSede();
        }
      },
      error: () => {},
    });
    this.cargarEstadoInicial();
  }

  cargarEstadoInicial(): void {
    this.loading.set(true);
    this.api.getParametrizacion(this.api.sedeId()).subscribe({
      next: (d) => {
        this.actorIsSuper.set(Boolean(d?.actor_is_super));
        if (d?.sede) {
          this.sede = { ...this.sede, ...d.sede };
          this.precargarDivipolaSede();
        }
        this.cultivos.set(Array.isArray(d?.cultivos) ? d.cultivos : []);
        this.loading.set(false);
        this.cargarSalud();
      },
      error: () => {
        this.loading.set(false);
      },
    });
  }

  private precargarDivipolaSede(): void {
    const dptos = this.geoDepartamentos();
    if (!dptos.length || (this.sede.pais || 'Colombia') !== 'Colombia') return;
    const mpioRaw = String(this.sede.municipio_ciudad || '').trim().toLowerCase();
    if (mpioRaw && !this.sede.departamento) {
      for (const dp of dptos) {
        const hit = dp.municipios.find(m => m.nombre.toLowerCase() === mpioRaw);
        if (hit) {
          this.sede.departamento = dp.nombre;
          this.sede.municipio_ciudad = hit.nombre;
          return;
        }
      }
    }
    const lat = Number(this.sede.latitud);
    const lon = Number(this.sede.longitud);
    if (!this.sede.departamento && Number.isFinite(lat) && Number.isFinite(lon) && (lat !== 0 || lon !== 0)) {
      let bestDp = '';
      let bestMp = '';
      let bestDist = 0.25;
      for (const dp of dptos) {
        for (const mp of dp.municipios) {
          const dist = Math.hypot(Number(mp.latitud) - lat, Number(mp.longitud) - lon);
          if (dist < bestDist) {
            bestDist = dist;
            bestDp = dp.nombre;
            bestMp = mp.nombre;
          }
        }
      }
      if (bestDp && bestMp) {
        this.sede.departamento = bestDp;
        this.sede.municipio_ciudad = bestMp;
      }
    }
  }

  cargarSalud(): void {
    this.api.getOnboardingSalud().subscribe({
      next: (s) => {
        this.salud.set(s);
        const temps = Array.isArray(s?.temporadas) ? s.temporadas : [];
        this.temporadas.set(temps);
        if (temps.length && !this.newTemporada.base) {
          this.newTemporada.base = temps[0];
        }
      },
      error: () => {},
    });
  }

  municipiosPara(dpto: string) {
    const found = this.geoDepartamentos().find(d => d.nombre === dpto);
    return found ? found.municipios : [];
  }

  onPaisChange(target: any, pais: string): void {
    target.pais = pais;
    if (pais !== 'Colombia') {
      target.departamento = '';
      target.municipio_ciudad = '';
    }
  }

  onDptoChange(target: any, dpto: string): void {
    target.departamento = dpto;
    target.municipio_ciudad = '';
  }

  onMpioChange(target: any, mpio: string): void {
    target.municipio_ciudad = mpio;
    const found = this.municipiosPara(target.departamento).find(m => m.nombre === mpio);
    if (found) {
      target.latitud = found.latitud;
      target.longitud = found.longitud;
    }
  }

  guardarPaso1(): void {
    this.saving.set(true);
    if (this.createMode()) {
      if (!this.newSede.codigo?.trim() || !this.newSede.nombre?.trim()) {
        this.saving.set(false);
        this.toast.error('Código y nombre comercial son requeridos');
        return;
      }
      this.api.crearSedeParam(this.newSede).subscribe({
        next: (r) => {
          this.saving.set(false);
          const cod = String(r?.codigo || this.newSede.codigo).toUpperCase();
          this.api.setSedeId(cod);
          this.api.cargarSedes();
          this.createMode.set(false);
          this.toast.success(`Finca ${cod} creada y activada`);
          this.cargarEstadoInicial();
          this.step.set(2);
        },
        error: (err) => {
          this.saving.set(false);
          this.toast.error(err?.error?.detail || 'Error creando finca');
        },
      });
      return;
    }

    this.api.guardarInfraestructuraParam(this.sede).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Identidad y coordenadas guardadas');
        this.cargarSalud();
        this.step.set(2);
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error guardando identidad');
      },
    });
  }

  agregarCultivo(): void {
    if (!this.newCultivo.nombre.trim()) {
      this.toast.error('Ingresa el nombre de la especie');
      return;
    }
    this.saving.set(true);
    this.api.guardarCultivoParam(this.newCultivo).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success(`Especie '${this.newCultivo.nombre}' guardada`);
        this.newCultivo = { ...this.newCultivo, nombre: '' };
        this.cargarEstadoInicial();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error guardando especie');
      },
    });
  }

  crearTemporada(): void {
    const nueva = this.newTemporada.nueva.trim().toUpperCase();
    const base = this.newTemporada.base.trim();
    if (!nueva || !base) {
      this.toast.error('Indica nombre de temporada y base');
      return;
    }
    this.saving.set(true);
    this.api.crearTemporadaActas(nueva, base).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success(`Temporada ${nueva} creada`);
        this.newTemporada.nueva = '';
        this.cargarSalud();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast.error(err?.error?.detail || 'Error creando temporada');
      },
    });
  }

  descargarPlantilla(tipo: PlantillaKey, filename: string): void {
    this.api.downloadPlantillaOficial(tipo).subscribe({
      next: (blob) => {
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        a.click();
        URL.revokeObjectURL(url);
      },
      error: (err) => {
        this.toast.error(err?.error?.detail || 'No se pudo descargar la plantilla');
      },
    });
  }

  onSelectArchivo(key: PlantillaKey, ev: Event): void {
    const input = ev.target as HTMLInputElement;
    const file = input?.files?.[0];
    if (!file) return;
    this.selectedFiles.update(m => ({ ...m, [key]: file }));
    this.uploadStatus.update(m => ({ ...m, [key]: undefined }));
    this.api.previewExcelUpload(file).subscribe({
      next: (prev) => {
        this.previews.update(m => ({ ...m, [key]: prev }));
      },
      error: (err) => {
        this.uploadStatus.update(m => ({
          ...m,
          [key]: { ok: false, msg: err?.error?.detail || 'Error previsualizando Excel' },
        }));
      },
    });
  }

  confirmarCarga(key: PlantillaKey): void {
    const file = this.selectedFiles()[key];
    if (!file) return;
    this.uploadingKey.set(key);

    const req$ =
      key === 'bloques_camas' ? this.api.uploadEstructuraBloques(file)
      : key === 'variedades' ? this.api.uploadVariedades(file)
      : key === 'siembra_actual' ? this.api.uploadSiembraActual(file)
      : this.api.uploadPresupuesto(file);

    req$.subscribe({
      next: () => {
        this.uploadingKey.set(null);
        this.uploadStatus.update(m => ({ ...m, [key]: { ok: true, msg: `Cargado: ${file.name}` } }));
        this.toast.success(`Plantilla ${key} integrada correctamente`);
        this.cargarSalud();
      },
      error: (err) => {
        this.uploadingKey.set(null);
        this.uploadStatus.update(m => ({ ...m, [key]: { ok: false, msg: err?.error?.detail || 'Error al cargar archivo' } }));
      },
    });
  }

  irPaso4(): void {
    this.cargarSalud();
    this.step.set(4);
  }

  irResumen(): void {
    this.router.navigateByUrl('/dashboard-sop');
  }
}

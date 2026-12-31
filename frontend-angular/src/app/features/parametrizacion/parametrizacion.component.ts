import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subject, catchError, of, switchMap } from 'rxjs';
import { SopApiService } from '../../core/services/sop-api.service';
import { AuthService } from '../../core/services/auth.service';
import { fmtDec1, fmtInt, fmtSem, downloadBlob } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { FileDropzoneComponent } from '../../shared/file-dropzone/file-dropzone.component';
import { SproutLoaderComponent } from '../../shared/sprout-loader/sprout-loader.component';
import { ConfirmModalService } from '../../shared/confirm-modal/confirm-modal.service';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-parametrizacion',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, KpiCardComponent, StatusBadgeComponent, FileDropzoneComponent, SproutLoaderComponent],
  template: `
    @if (data(); as d) {
      <div class="apex-kpi-grid">
        <app-kpi-card label="Organización Activa" [value]="brand.nombre_comercial || 'Finca'" delta="Identidad Finca" [subtitle]="brand.razon_social" icon="layers" accent="var(--tp-series-cap)" status="optimal" />
        <app-kpi-card label="Capacidad Comercial" [value]="fmtInt(sede.camas_comerciales_actual) + ' camas'" [delta]="'Corte ' + fmtSem(sede.semana_corte_reduccion)" [subtitle]="'Post-reducción: ' + fmtInt(sede.camas_comerciales_reducida) + ' camas'" icon="beds" accent="var(--tp-brand-primary)" status="optimal" />
        <app-kpi-card label="Catálogo de Cultivos" [value]="fmtInt(cultivosActivos()) + ' tipos'" delta="Dinámico" [subtitle]="cultivosActivosNombres()" icon="sprout" accent="var(--tp-series-secondary)" status="optimal" />
        <app-kpi-card label="Ventana Congelada" [value]="fmtInt(gob.semanas_piedra) + ' semanas'" delta="Ventana Fija" [subtitle]="'Techo: ' + fmtInt(gob.buffer_cap_pct) + '% capacidad'" icon="shield" accent="var(--tp-state-warn)" status="warning" />
      </div>

      <div class="subtabs-bar">
        <button type="button" [class.active]="tab() === 'identidad'" (click)="tab.set('identidad')">Identidad y Marca</button>
        <button type="button" [class.active]="tab() === 'cultivos'" (click)="tab.set('cultivos')">Cultivos y Fenología</button>
        <button type="button" [class.active]="tab() === 'infra'" (click)="tab.set('infra')">Capacidad e Infraestructura</button>
        <button type="button" [class.active]="tab() === 'mano'" (click)="tab.set('mano')">Mano de Obra y Calendario</button>
        <button type="button" [class.active]="tab() === 'gobernanza'" (click)="tab.set('gobernanza')">Gobernanza S&amp;OP y Maestros</button>
      </div>

      @if (tab() === 'identidad') {
        <div class="param-flex">
          <div class="apex-card full-card" style="flex: 1.2;">
            <div class="cat-head" style="margin-bottom: 8px;">
              <div>
                <h3 class="card-title">Identidad Corporativa</h3>
                <p class="card-sub u-mb-0">Configura razón social, marca, versión y unidades de dominio de la empresa</p>
              </div>
              <div class="head-tools">
                @if (!editIdentidad()) {
                  <button type="button" class="apex-btn" (click)="toggleEdit('identidad', true)">Editar</button>
                } @else {
                  <button type="button" class="apex-btn" (click)="toggleEdit('identidad', false)">Cancelar</button>
                  <button type="button" class="apex-btn primary" [disabled]="saving() || !isDirty('identidad')" (click)="guardarIdentidad()">Guardar</button>
                }
              </div>
            </div>
            <div class="scroll-body">
              <fieldset class="form-lock-fs" [disabled]="!editIdentidad()">
              <div class="form-grid-4">
                <label class="fld"><span>Razón Social Legal</span><input name="brand_razon_social" type="text" [(ngModel)]="brand.razon_social" /></label>
                <label class="fld"><span>Nombre Comercial / Sede</span><input name="brand_nombre_comercial" type="text" [(ngModel)]="brand.nombre_comercial" /></label>
                <label class="fld"><span>Título Top Bar</span><input name="brand_app_title" type="text" [(ngModel)]="brand.app_title" /></label>
                <label class="fld"><span>Subtítulo</span><input name="brand_app_subtitle" type="text" [(ngModel)]="brand.app_subtitle" /></label>
                <label class="fld"><span>Monograma (2-4 car.)</span><input name="brand_monogram" type="text" [(ngModel)]="brand.monogram" /></label>
                <label class="fld"><span>Versión del Sistema</span><input name="brand_app_version" type="text" [(ngModel)]="brand.app_version" /></label>
                <label class="fld"><span>Derechos de Autor</span><input name="brand_copyright_text" type="text" [(ngModel)]="brand.copyright_text" /></label>
                <label class="fld"><span>Logotipo Corporativo</span>
                  <div class="logo-up-row">
                    <label class="apex-btn logo-btn">
                      Subir archivo
                      <input type="file" accept=".png,.jpg,.jpeg,.webp,.svg" (change)="onUploadLogo($event)" hidden />
                    </label>
                    <span class="logo-status">{{ brand.logo_disponible ? 'Guardado en servidor' : 'Sin logotipo' }}</span>
                  </div>
                </label>
                <label class="fld"><span>Unidad de Área</span><input name="brand_unidad_area" type="text" [(ngModel)]="brand.unidad_area" /></label>
                <label class="fld"><span>Unidad Propagación</span><input name="brand_unidad_propagacion" type="text" [(ngModel)]="brand.unidad_propagacion" /></label>
                <label class="fld"><span>Unidad Cosecha</span><input name="brand_unidad_cosecha" type="text" [(ngModel)]="brand.unidad_cosecha" /></label>
                <label class="fld"><span>Unidad Envase/Empaque</span><input name="brand_unidad_envase" type="text" [(ngModel)]="brand.unidad_envase" /></label>
              </div>
              </fieldset>
            </div>
          </div>

          <div class="grid-2" style="flex: 0.9;">
            <div class="apex-card full-card">
              <h3 class="card-title u-mb-8">Previsualización Membrete Institucional</h3>
              <div class="brand-preview">
                <div class="bp-top">
                  <div class="bp-brand-left">
                    @if (brand.logo_disponible) {
                      <img [src]="logoPreviewUrl()" alt="Logo" class="bp-logo-img" />
                    }
                    <div>
                      <strong>{{ brand.monogram }} · {{ brand.app_title }}</strong>
                      <div class="apex-meta-cell">{{ brand.app_subtitle }} — {{ brand.razon_social }}</div>
                    </div>
                  </div>
                  <app-status-badge [label]="brand.app_version" status="sealed" />
                </div>
                <div class="bp-units">
                  <div><span>Área</span><strong>{{ brand.unidad_area }}</strong></div>
                  <div><span>Propagación</span><strong>{{ brand.unidad_propagacion }}</strong></div>
                  <div><span>Cosecha</span><strong>{{ brand.unidad_cosecha }}</strong></div>
                  <div><span>Empaque</span><strong>{{ brand.unidad_envase }}</strong></div>
                </div>
                <div class="apex-meta-cell" style="font-size: 11px;">{{ brand.copyright_text }} · Licenciatario: {{ brand.razon_social }}</div>
              </div>
            </div>

            <div class="apex-card full-card">
              <h3 class="card-title u-mb-6">Factores de Conversión</h3>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead><tr><th>Parámetro</th><th>Valor Oficial</th><th>Unidad</th></tr></thead>
                  <tbody>
                    <tr><td>Densidad Estándar por Cama</td><td><strong>{{ fmtInt(gob.minimo_compensacion_esquejes) }} esquejes / cama</strong></td><td class="apex-meta-cell">{{ brand.unidad_area }} física</td></tr>
                    <tr><td>Capacidad Bandeja Propagación</td><td><strong>112 alvéolos / bandeja</strong></td><td class="apex-meta-cell">{{ brand.unidad_envase }} 112</td></tr>
                    <tr><td>Jornada Ordinaria Semanal</td><td><strong>{{ fmtDec1(gob.jornada_corte_estandar_h) }} h/semana</strong></td><td class="apex-meta-cell">Jornada vigente</td></tr>
                    <tr><td>Ventana Congelada</td><td><strong>{{ fmtInt(gob.semanas_piedra) }} semanas continuas</strong></td><td class="apex-meta-cell">Horizonte S&amp;OP</td></tr>
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          @if (!api.isWhiteLabelCluster()) {
            <div class="apex-card auto-card">
              <div class="editorial-brand-strip" style="margin-top:0; padding-top:0; border-top:none;">
                <div class="ebs-item">
                  <img src="/assets/brand/terraplan/logo-primary.svg" alt="TerraPlan Editorial Agro" height="30" />
                </div>
                <div class="ebs-item">
                  <img src="/assets/brand/ingor/logo-engineering-light.svg" alt="INGOR" height="28" />
                </div>
              </div>
            </div>
          }
        </div>
      } @else if (tab() === 'cultivos') {
        <div class="param-flex">
          <div class="apex-card full-card" style="flex: 0.8;">
            <div class="cat-head" style="margin-bottom: 6px;">
              <h3 class="card-title">Catálogo Dinámico de Tipos y Fenología ({{ d.cultivos.length }})</h3>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Estado</th><th>Tipo / Flor</th><th class="num">Dens. Est.</th><th class="num">Dens. Plantas</th>
                    <th class="num">Dens. Esq.</th><th class="num">Días Ciclo</th><th class="num">Sem. Cos.</th>
                    <th class="num">Día Pico</th><th class="num">Desb.</th><th class="num">Alpha</th><th class="num">WAPE %</th>
                  </tr>
                </thead>
                <tbody>
                  @for (c of d.cultivos; track c.id) {
                    <tr class="click-row" [class.sel-row]="cultivoEdit.nombre === c.nombre" (click)="seleccionarCultivo(c)">
                      <td><app-status-badge [label]="c.activa ? 'Activa' : 'Inactiva'" [status]="c.ibcs_tier === 'inv' ? 'sealed' : (c.ibcs_tier === 'warn' || !c.activa ? 'warning' : (c.ibcs_tier === 'danger' ? 'critical' : 'optimal'))" /></td>
                      <td><strong>{{ c.nombre }}</strong></td>
                      <td class="num">{{ fmtInt(c.densidad_estandar) }}</td>
                      <td class="num">{{ fmtInt(c.densidad_ponderada_plantas) }}</td>
                      <td class="num">{{ fmtInt(c.densidad_ponderada_esquejes) }}</td>
                      <td class="num">{{ fmtInt(c.dias_ciclo) }}</td>
                      <td class="num">{{ fmtInt(c.semanas_a_cosecha) }}</td>
                      <td class="num">{{ fmtInt(c.dia_pico) }}</td>
                      <td class="num">{{ fmtInt(c.dias_desbotone) }}</td>
                      <td class="num">{{ (c.alpha_calibrado ?? 1).toFixed(2) }}</td>
                      <td class="num">{{ c.wape_pct !== null ? fmtDec1(c.wape_pct) + '%' : '-' }}</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>

          <div class="apex-card full-card" style="flex: 1;">
            <div class="cat-head" style="margin-bottom: 8px;">
              <h3 class="card-title">Detalle de Cultivo / Producto</h3>
              <div class="head-tools">
                @if (!cultivoEditMode()) {
                  <button type="button" class="apex-btn" (click)="cultivoEditMode.set(true)">Editar</button>
                } @else {
                  <button type="button" class="apex-btn" (click)="nuevoCultivo()">+ Nuevo</button>
                  <button type="button" class="apex-btn" (click)="cultivoEditMode.set(false)">Cancelar</button>
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarCultivo()">Guardar</button>
                  @if (cultivoEdit.id) {
                    <button type="button" class="apex-btn danger" (click)="confirmarBorrarCultivo()">Eliminar</button>
                  }
                }
              </div>
            </div>
            <div class="scroll-body">
              <fieldset class="form-lock-fs" [disabled]="!cultivoEditMode()">
              <div class="form-grid-4">
                <label class="fld"><span>Nombre del Tipo</span><input name="cultivo_nombre" type="text" [(ngModel)]="cultivoEdit.nombre" /></label>
                <label class="fld">
                  <span>Tipo de Ciclo</span>
                  <select name="cultivo_tipo_ciclo" [(ngModel)]="cultivoEdit.tipo_ciclo">
                    <option value="ciclo_corto">Ciclo corto</option>
                    <option value="perenne">Perenne</option>
                  </select>
                </label>
                <label class="fld">
                  <span>Unidad Producción</span>
                  <select name="cultivo_unidad_produccion" [(ngModel)]="cultivoEdit.unidad_produccion">
                    <option value="tallos">Tallos</option>
                    <option value="kg">Kg</option>
                    <option value="manojos">Manojos</option>
                    <option value="ramos">Ramos</option>
                    <option value="vainas">Vainas</option>
                  </select>
                </label>
                <label class="fld">
                  <span>Granularidad Curva</span>
                  <select [(ngModel)]="cultivoEdit.granularidad_curva">
                    <option value="diaria">Diaria</option>
                    <option value="semanal">Semanal</option>
                  </select>
                </label>
                <label class="fld"><span>Días Prep. Cama</span><input name="cultivo_dias_prep" type="number" min="0" [(ngModel)]="cultivoEdit.dias_preparacion_cama" /></label>
                <label class="fld"><span>Temp. Base GDD (°C)</span><input name="cultivo_temp_base_gdd" type="number" step="0.5" min="0" max="30" [(ngModel)]="cultivoEdit.temp_base_gdd" /></label>
                <label class="fld"><span>% Fase Vegetativa</span><input name="cultivo_pct_veg" type="number" step="0.01" min="0.05" max="0.95" [(ngModel)]="cultivoEdit.pct_fase_vegetativa" /></label>
                <label class="fld"><span>Densidad Estándar (esq/cama)</span><input name="cultivo_densidad_estandar" type="number" [(ngModel)]="cultivoEdit.densidad_estandar" /></label>
                <label class="fld"><span>Densidad Real Plantas</span><input name="cultivo_densidad_plantas" type="number" [(ngModel)]="cultivoEdit.densidad_ponderada_plantas" /></label>
                <label class="fld"><span>Densidad Real Esquejes</span><input name="cultivo_densidad_esquejes" type="number" [(ngModel)]="cultivoEdit.densidad_ponderada_esquejes" /></label>
                <label class="fld"><span>Cavidades / Bandeja</span><input name="cultivo_cavidades" type="number" [(ngModel)]="cultivoEdit.cavidades_por_bandeja" /></label>
                <label class="fld"><span>Bandejas / Cama</span><input name="cultivo_bandejas" type="number" [(ngModel)]="cultivoEdit.bandejas_por_cama" /></label>
                <label class="fld"><span>Días de Ciclo</span><input name="cultivo_dias_ciclo" type="number" [(ngModel)]="cultivoEdit.dias_ciclo" /></label>
                <label class="fld"><span>Semanas a Cosecha</span><input name="cultivo_semanas_cosecha" type="number" [(ngModel)]="cultivoEdit.semanas_a_cosecha" /></label>
                <label class="fld"><span>Día Pico</span><input name="cultivo_dia_pico" type="number" [(ngModel)]="cultivoEdit.dia_pico" /></label>
                <label class="fld"><span>Días al Desbotone</span><input name="cultivo_dias_desbotone" type="number" [(ngModel)]="cultivoEdit.dias_desbotone" /></label>
                <label class="fld"><span>Sem. Enraizamiento</span><input name="cultivo_sem_enraiz" type="number" [(ngModel)]="cultivoEdit.semanas_enraizamiento" /></label>
                <label class="fld"><span>Alpha Calibrado</span><input name="cultivo_alpha" type="number" step="0.01" [(ngModel)]="cultivoEdit.alpha_calibrado" /></label>
              </div>
              <label class="chk-inline"><input name="cultivo_activa" type="checkbox" [(ngModel)]="cultivoEdit.activa" /><span>Tipo Activo en Operaciones</span></label>
              </fieldset>
            </div>
          </div>
        </div>
      } @else if (tab() === 'infra') {
        <div class="param-flex">
          <div class="apex-card auto-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <div>
                <h3 class="card-title">Ubicación &amp; Sede</h3>
                <p class="card-sub u-mb-0">Selección de sede, alta de nuevas fincas y geolocalización satelital (Open-Meteo)</p>
              </div>
              <div class="head-tools">
                @if ((d.sedes || []).length) {
                  <select class="apex-select" [ngModel]="sedeSel()" (ngModelChange)="cambiarSede($event)" title="Sede / Finca activa">
                    @for (sd of d.sedes || []; track sd.codigo) {
                      <option [value]="sd.codigo">{{ sd.codigo }} · {{ sd.nombre }}</option>
                    }
                  </select>
                }
                @if (d.actor_is_super) {
                  <button type="button" class="apex-btn" (click)="showNewSede.set(!showNewSede())">+ Nueva Sede</button>
                }
                <a routerLink="/onboarding" class="apex-btn">Asistente 4 Pasos</a>
                @if (!editInfra()) {
                  <button type="button" class="apex-btn" (click)="toggleEdit('infra', true)">Editar</button>
                } @else {
                  <button type="button" class="apex-btn" (click)="toggleEdit('infra', false)">Cancelar</button>
                  <button type="button" class="apex-btn primary" [disabled]="saving() || !isDirty('infra')" (click)="guardarInfraestructura()">Guardar</button>
                }
              </div>
            </div>
            @if (d.actor_is_super && showNewSede()) {
              <div class="new-sede-row">
                <label class="fld">
                  <span>Código</span>
                  <input type="text" placeholder="Ej. S2" [(ngModel)]="newSede.codigo" />
                </label>
                <label class="fld">
                  <span>Nombre de la Sede</span>
                  <input type="text" placeholder="Ej. Finca Norte" [(ngModel)]="newSede.nombre" />
                </label>
                <label class="fld">
                  <span>Finca / Grupo</span>
                  <input type="text" placeholder="Ej. Finca Norte" [(ngModel)]="newSede.finca_grupo" />
                </label>
                <label class="fld">
                  <span>Tipo de cultivo</span>
                  <select [(ngModel)]="newSede.tipo_cultivo" aria-label="Tipo de cultivo">
                    <option value="ciclo_corto">Ciclo corto</option>
                    <option value="perenne">Perenne</option>
                    <option value="mixto">Mixto</option>
                  </select>
                </label>
                <label class="fld">
                  <span>País</span>
                  <select [ngModel]="newSede.pais" (ngModelChange)="onNewSedePaisChange($event)" aria-label="País">
                    @for (p of geoPaises(); track p) {
                      <option [value]="p">{{ p }}</option>
                    }
                  </select>
                </label>
                @if (newSede.pais === 'Colombia' && geoDepartamentos().length) {
                  <label class="fld">
                    <span>Departamento</span>
                    <select [ngModel]="newSede.departamento" (ngModelChange)="onNewSedeDptoChange($event)" aria-label="Departamento">
                      <option value="">Departamento...</option>
                      @for (dp of geoDepartamentos(); track dp.codigo) {
                        <option [value]="dp.nombre">{{ dp.nombre }}</option>
                      }
                    </select>
                  </label>
                  <label class="fld">
                    <span>Municipio</span>
                    <select [ngModel]="newSede.municipio_ciudad" (ngModelChange)="onNewSedeMpioChange($event)" [disabled]="!newSede.departamento" aria-label="Municipio">
                      <option value="">Municipio...</option>
                      @for (mp of municipiosParaDpto(newSede.departamento); track mp.codigo) {
                        <option [value]="mp.nombre">{{ mp.nombre }}</option>
                      }
                    </select>
                  </label>
                } @else {
                  <label class="fld">
                    <span>Departamento</span>
                    <input type="text" placeholder="Departamento" [(ngModel)]="newSede.departamento" />
                  </label>
                  <label class="fld">
                    <span>Municipio / Ciudad</span>
                    <input type="text" placeholder="Municipio" [(ngModel)]="newSede.municipio_ciudad" />
                  </label>
                }
                <label class="fld">
                  <span>Camas com.</span>
                  <input type="number" placeholder="Camas" [(ngModel)]="newSede.camas_comerciales_actual" />
                </label>
                <button type="button" class="apex-btn primary" style="height:32px;" [disabled]="saving()" (click)="crearSede()">Crear Sede</button>
                <button type="button" class="apex-btn" style="height:32px;" (click)="showNewSede.set(false)">Cancelar</button>
              </div>
            }
            <fieldset class="form-lock-fs" [disabled]="!editInfra()">
            <div class="geo-row">
              <label class="fld">
                <span>Finca / Grupo</span>
                <input type="text" [(ngModel)]="sede.finca_grupo" />
              </label>
              <label class="fld">
                <span>Perfil Cultivo</span>
                <select [(ngModel)]="sede.tipo_cultivo">
                  <option value="ciclo_corto">Ciclo corto</option>
                  <option value="perenne">Perenne</option>
                  <option value="mixto">Mixto</option>
                </select>
              </label>
              <label class="fld">
                <span>País</span>
                <select [ngModel]="sede.pais || 'Colombia'" (ngModelChange)="onSedePaisChange($event)">
                  @for (p of geoPaises(); track p) {
                    <option [value]="p">{{ p }}</option>
                  }
                </select>
              </label>
              @if ((sede.pais || 'Colombia') === 'Colombia' && geoDepartamentos().length) {
                <label class="fld">
                  <span>Departamento</span>
                  <select [ngModel]="sede.departamento || ''" (ngModelChange)="onSedeDptoChange($event)">
                    <option value="">Seleccionar departamento...</option>
                    @for (dp of geoDepartamentos(); track dp.codigo) {
                      <option [value]="dp.nombre">{{ dp.nombre }}</option>
                    }
                  </select>
                </label>
                <label class="fld">
                  <span>Municipio / Ciudad</span>
                  <select [ngModel]="sede.municipio_ciudad || ''" (ngModelChange)="onSedeMpioChange($event)" [disabled]="!sede.departamento">
                    <option value="">Seleccionar municipio...</option>
                    @for (mp of municipiosParaDpto(sede.departamento); track mp.codigo) {
                      <option [value]="mp.nombre">{{ mp.nombre }}</option>
                    }
                  </select>
                </label>
              } @else {
                <label class="fld"><span>Departamento / Estado</span><input type="text" [(ngModel)]="sede.departamento" /></label>
                <label class="fld"><span>Municipio / Ciudad</span><input type="text" [(ngModel)]="sede.municipio_ciudad" /></label>
              }
              <label class="fld"><span>Latitud</span><input type="number" step="any" [(ngModel)]="sede.latitud" /></label>
              <label class="fld"><span>Longitud</span><input type="number" step="any" [(ngModel)]="sede.longitud" /></label>
              <label class="fld"><span>Zona Horaria IANA</span><input type="text" [(ngModel)]="sede.timezone" /></label>
            </div>
            </fieldset>
          </div>

          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <div>
                <h3 class="card-title">Capacidad Física, Dimensiones &amp; Semáforos</h3>
                <p class="card-sub u-mb-0">Transición de camas, dimensiones estándar, metas presupuestales y umbrales de ocupación</p>
              </div>
            </div>
            <div class="scroll-body">
              <fieldset class="form-lock-fs" [disabled]="!editInfra()">
              <div class="form-grid-4">
                <label class="fld"><span>Camas Comerciales Vigentes</span><input name="sede_camas_act" type="number" [(ngModel)]="sede.camas_comerciales_actual" /></label>
                <label class="fld"><span>Camas Post-Reducción</span><input name="sede_camas_red" type="number" [(ngModel)]="sede.camas_comerciales_reducida" /></label>
                <label class="fld"><span>Camas Reservadas I+D</span><input name="sede_camas_inv" type="number" [(ngModel)]="sede.camas_inv" /></label>
                <label class="fld"><span>Semana Corte Reducción</span><input name="sede_sem_corte" type="number" [(ngModel)]="sede.semana_corte_reduccion" /></label>
                <label class="fld"><span>Camas Dadas de Baja</span><input name="sede_camas_baja" type="number" [(ngModel)]="sede.camas_reducidas" /></label>
                <label class="fld"><span>Naves Dadas de Baja</span><input name="sede_naves_baja" type="number" [(ngModel)]="sede.naves_reducidas" /></label>
                <label class="fld"><span>Área Productiva Vigente (m²)</span><input name="sede_area_act" type="number" [(ngModel)]="sede.area_productiva_actual_m2" /></label>
                <label class="fld"><span>Área Post-Reducción (m²)</span><input name="sede_area_red" type="number" [(ngModel)]="sede.area_productiva_reducida_m2" /></label>
                <label class="fld"><span>Ancho Cama (m)</span><input name="sede_ancho_cama" type="number" step="0.05" [(ngModel)]="sede.ancho_cama_m" /></label>
                <label class="fld"><span>Largo Cama (m)</span><input name="sede_largo_cama" type="number" step="0.5" [(ngModel)]="sede.largo_cama_m" /></label>
                <label class="fld"><span>Meta Productividad (t/m²/año)</span><input name="sede_meta_prod" type="number" step="0.5" [(ngModel)]="sede.meta_tallos_m2_anual" /></label>
                <label class="fld">
                  <span>Plan Corporativo Anual (tallos)</span>
                  <input name="sede_plan_anual" type="number" [(ngModel)]="sede.plan_tallos_anual_default" />
                  <small class="fld-hint">{{ fmtInt(sede.plan_tallos_anual_default || 0) }} tallos/año</small>
                </label>
                <label class="fld"><span>Rotación Promedio (ciclos/año)</span><input name="sede_rotacion" type="number" step="0.1" [(ngModel)]="sede.ciclos_anuales_promedio" /></label>
                <label class="fld"><span>Semáforo Mín. Óptimo (%)</span><input name="sede_occ_min" type="number" [(ngModel)]="sede.ocupacion_min_optima_pct" /></label>
                <label class="fld"><span>Semáforo Máx. Óptimo (%)</span><input name="sede_occ_max" type="number" [(ngModel)]="sede.ocupacion_max_optima_pct" /></label>
                <label class="fld"><span>Capacidad Techo Buffer (%)</span><input name="sede_cap_techo" type="number" [(ngModel)]="sede.capacidad_techo_pct" /></label>
              </div>
              </fieldset>
            </div>
          </div>

          <div class="apex-card auto-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <div>
                <h3 class="card-title">Eventos Programados de Capacidad (Altas / Bajas)</h3>
                <p class="card-sub u-mb-0">Ampliaciones o reducciones programadas por semana ISO y bloque para esta sede</p>
              </div>
            </div>
            <div class="geo-row" style="margin-bottom: 10px;">
              <label class="fld"><span>Semana (YYYYWW)</span><input type="number" placeholder="202710" [(ngModel)]="newEventoCap.semana_inicio" /></label>
              <label class="fld"><span>Bloque</span><input type="text" placeholder="03 / GENERAL" [(ngModel)]="newEventoCap.bloque" /></label>
              <label class="fld">
                <span>Tipo</span>
                <select [(ngModel)]="newEventoCap.tipo_evento">
                  <option value="alta">Alta (+ capacidad)</option>
                  <option value="baja">Baja (- capacidad)</option>
                </select>
              </label>
              <label class="fld"><span>Delta Camas</span><input type="number" min="0" step="1" [(ngModel)]="newEventoCap.delta_camas" /></label>
              <label class="fld"><span>Delta Área (m²)</span><input type="number" min="0" step="1" [(ngModel)]="newEventoCap.delta_area_m2" /></label>
              <label class="fld"><span>Motivo</span><input type="text" placeholder="Ampliación / Baja" [(ngModel)]="newEventoCap.motivo" /></label>
              <button type="button" class="apex-btn primary" style="height:32px; align-self:end;" [disabled]="saving()" (click)="agregarEventoCapacidad()">+ Agregar Evento</button>
            </div>
            <div class="apex-table-wrap">
              <table class="apex-table compact-tbl">
                <thead>
                  <tr>
                    <th>Semana</th>
                    <th>Bloque</th>
                    <th>Tipo</th>
                    <th class="num">Δ Camas</th>
                    <th class="num">Δ Área (m²)</th>
                    <th>Motivo</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  @for (ev of eventosCapacidad(); track ev.id) {
                    <tr>
                      <td class="apex-meta-cell">S{{ ev.semana_inicio }}</td>
                      <td>{{ ev.bloque }}</td>
                      <td><span class="badge" [class.ok]="ev.tipo_evento === 'alta'" [class.warn]="ev.tipo_evento === 'baja'">{{ ev.tipo_evento === 'alta' ? 'ALTA' : 'BAJA' }}</span></td>
                      <td class="num">{{ ev.tipo_evento === 'alta' ? '+' : '-' }}{{ fmtInt(ev.delta_camas) }}</td>
                      <td class="num">{{ ev.tipo_evento === 'alta' ? '+' : '-' }}{{ fmtInt(ev.delta_area_m2) }}</td>
                      <td>{{ ev.motivo || '-' }}</td>
                      <td class="num"><button type="button" class="apex-btn danger" (click)="eliminarEventoCapacidad(ev.id)">Eliminar</button></td>
                    </tr>
                  } @empty {
                    <tr class="empty-row"><td colspan="7" class="empty-tbl-cell">Sin eventos programados adicionales en esta sede.</td></tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'mano') {
        <div class="param-flex">
          <div class="apex-card auto-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <h3 class="card-title">Jornadas Laborales Semanales &amp; Rendimientos Nominales</h3>
              <div class="head-tools">
                @if (!editMano()) {
                  <button type="button" class="apex-btn" (click)="toggleEdit('mano', true)">Editar</button>
                } @else {
                  <button type="button" class="apex-btn" (click)="toggleEdit('mano', false)">Cancelar</button>
                  <button type="button" class="apex-btn primary" [disabled]="saving() || !isDirty('mano')" (click)="guardarManoObra()">Guardar</button>
                }
              </div>
            </div>
            <fieldset class="form-lock-fs" [disabled]="!editMano()">
            <div class="form-grid-4">
              <label class="fld"><span>Propagación Estándar (h/sem)</span><input name="gob_j_prop_est" type="number" step="0.5" [(ngModel)]="gob.jornada_prop_estandar_h" /></label>
              <label class="fld"><span>Propagación Temp. Alta (h/sem)</span><input name="gob_j_prop_temp" type="number" step="0.5" [(ngModel)]="gob.jornada_prop_temporada_h" /></label>
              <label class="fld"><span>Cosecha Estándar (h/sem)</span><input name="gob_j_corte_est" type="number" step="0.5" [(ngModel)]="gob.jornada_corte_estandar_h" /></label>
              <label class="fld"><span>Cosecha Temp. Alta (h/sem)</span><input name="gob_j_corte_temp" type="number" step="0.5" [(ngModel)]="gob.jornada_corte_temporada_h" /></label>
              <label class="fld"><span>Operario Estándar (esq/h)</span><input name="gob_rend_normal" type="number" [(ngModel)]="gob.rend_prop_normal" /></label>
              <label class="fld"><span>Operario Refuerzo (esq/h)</span><input name="gob_rend_refuerzo" type="number" [(ngModel)]="gob.rend_prop_refuerzo" /></label>
              <label class="fld"><span>Operario Aprendizaje (esq/h)</span><input name="gob_rend_aprendizaje" type="number" [(ngModel)]="gob.rend_prop_aprendizaje" /></label>
              <label class="fld"><span>Cuadrilla Siembra Campo</span><input name="gob_rend_siembra" type="number" [(ngModel)]="gob.rend_siembra_campo" /></label>
            </div>
            </fieldset>
          </div>

          <div class="grid-2">
            <div class="apex-card full-card">
              <h3 class="card-title" style="margin-bottom: 6px;">Calendario Oficial de Festivos ({{ festivosList().length }})</h3>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead><tr><th>Fecha</th><th>Festividad</th></tr></thead>
                  <tbody>
                    @for (f of festivosList(); track $index) {
                      <tr>
                        <td class="apex-meta-cell">{{ f.fecha || f.date || f }}</td>
                        <td><strong>{{ f.nombre || f.festividad || f.name || '-' }}</strong></td>
                      </tr>
                    } @empty {
                      <tr class="empty-row">
                        <td colspan="2" class="empty-tbl-cell">
                          <div class="empty-state-box">
                            <strong>Sin festivos registrados</strong>
                            <span>Carga el archivo Presupuesto Producción (Cp_Ingreso) en Gobernanza S&amp;OP para poblar el calendario.</span>
                          </div>
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>

            <div class="apex-card full-card">
              <h3 class="card-title" style="margin-bottom: 6px;">Distribución de Jornada Ordinaria por Día</h3>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead><tr><th>Día</th><th class="num">Horas</th><th>Laborable</th><th>Descripción</th></tr></thead>
                  <tbody>
                    @for (j of jornadasList(); track j.dia || $index) {
                      <tr>
                        <td><strong>{{ j.dia }}</strong></td>
                        <td class="num">{{ fmtDec1(j.horas_ordinarias) }} h</td>
                        <td><app-status-badge [label]="j.es_laborable ? 'Sí' : 'Descanso'" [status]="j.es_laborable ? 'optimal' : 'warning'" /></td>
                        <td class="apex-meta-cell">{{ j.descripcion }}</td>
                      </tr>
                    } @empty {
                      <tr class="empty-row">
                        <td colspan="4" class="empty-tbl-cell">
                          <div class="empty-state-box">
                            <strong>Sin distribución de jornada configurada</strong>
                            <span>Ajusta las jornadas semanales en el bloque superior y guarda los cambios.</span>
                          </div>
                        </td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      } @else {
        <div class="param-flex">
          <div class="apex-card auto-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <h3 class="card-title">Reglas de Gobernanza S&amp;OP</h3>
              <div class="head-tools">
                @if (!editGobernanza()) {
                  <button type="button" class="apex-btn" (click)="toggleEdit('gobernanza', true)">Editar</button>
                } @else {
                  <button type="button" class="apex-btn" (click)="toggleEdit('gobernanza', false)">Cancelar</button>
                  <button type="button" class="apex-btn primary" [disabled]="saving() || !isDirty('gobernanza')" (click)="guardarGobernanza()">Guardar</button>
                }
              </div>
            </div>
            <fieldset class="form-lock-fs" [disabled]="!editGobernanza()">
            <div class="form-grid-5">
              <label class="fld"><span>Corto Plazo (sem)</span><input name="gob_h_corto" type="number" [(ngModel)]="gob.horizonte_corto_plazo_semanas" /></label>
              <label class="fld"><span>Mediano Plazo (sem)</span><input name="gob_h_mediano" type="number" [(ngModel)]="gob.horizonte_mediano_plazo_semanas" /></label>
              <label class="fld"><span>Largo Plazo (sem)</span><input name="gob_h_largo" type="number" [(ngModel)]="gob.horizonte_largo_plazo_semanas" /></label>
              <label class="fld"><span>Ventana Congelada (sem)</span><input name="gob_sem_piedra" type="number" [(ngModel)]="gob.semanas_piedra" /></label>
              <label class="fld"><span>Techo Asignación (%)</span><input name="gob_buffer_cap" type="number" [(ngModel)]="gob.buffer_cap_pct" /></label>
              <label class="fld"><span>Tolerancia Canc. (%)</span><input name="gob_tol_canc" type="number" [(ngModel)]="gob.tolerancia_cancelacion_pct" /></label>
              <label class="fld"><span>Margen Exceso Plan (%)</span><input name="gob_tol_sobrecupo" type="number" step="1" min="0" max="50" [(ngModel)]="gob.tolerancia_sobrecupo_pct" /></label>
              <label class="fld"><span>Diferencia Mínima (unid.)</span><input name="gob_umbral_dif" type="number" [(ngModel)]="gob.umbral_diferencia_despreciable" /></label>
              <label class="fld"><span>Mín. Cama Completa</span><input name="gob_min_comp" type="number" [(ngModel)]="gob.minimo_compensacion_esquejes" /></label>
              <label class="fld"><span>Factor Calibración Base</span><input name="gob_alpha_def" type="number" step="0.01" [(ngModel)]="gob.alpha_global_default" /></label>
              <label class="fld"><span>Iteraciones ML</span><input name="gob_iter_ml" type="number" [(ngModel)]="gob.iteraciones_calibracion" /></label>
              <label class="fld"><span>Meta WAPE (%)</span><input name="gob_meta_wape" type="number" step="0.5" [(ngModel)]="gob.meta_wape_pct" /></label>
            </div>
            </fieldset>
          </div>

          <div class="grid-2">
            <div class="apex-card full-card">
              <h3 class="card-title u-mb-6">Temporadas Comerciales por Flor Padre</h3>
              <div style="display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px;">
                <select class="apex-select" [(ngModel)]="newTempFlor.especie_padre" aria-label="Flor padre">
                  <option value="*">Global (*)</option>
                  @for (c of d.cultivos || []; track c.id) { <option [value]="c.nombre">{{ c.nombre }}</option> }
                </select>
                <input type="text" placeholder="Temporada (ej. San Valentín)" [(ngModel)]="newTempFlor.temporada" style="height:30px; padding:0 8px; border-radius:6px; border:1px solid var(--apex-border);" />
                <input type="number" placeholder="Sem. Ini" [(ngModel)]="newTempFlor.semana_inicio" style="width:92px; height:30px; padding:0 8px; border-radius:6px; border:1px solid var(--apex-border);" />
                <input type="number" placeholder="Sem. Fin" [(ngModel)]="newTempFlor.semana_fin" style="width:92px; height:30px; padding:0 8px; border-radius:6px; border:1px solid var(--apex-border);" />
                <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarTempFlor()">+ Temporada</button>
              </div>
              <div class="apex-table-wrap scroll-body u-mb-12">
                <table class="apex-table compact-tbl">
                  <thead><tr><th>Flor Padre</th><th>Temporada</th><th>Inicio</th><th>Fin</th><th></th></tr></thead>
                  <tbody>
                    @for (tf of temporadasFlor(); track tf.id) {
                      <tr>
                        <td><strong>{{ tf.especie_padre }}</strong></td>
                        <td>{{ tf.temporada }}</td>
                        <td class="tabular-nums">S{{ tf.semana_inicio }}</td>
                        <td class="tabular-nums">S{{ tf.semana_fin }}</td>
                        <td><button type="button" class="apex-btn" (click)="eliminarTempFlor(tf.id)">×</button></td>
                      </tr>
                    } @empty {
                      <tr><td colspan="5" class="u-empty-cell">Sin temporadas configuradas para esta finca/especie.</td></tr>
                    }
                  </tbody>
                </table>
              </div>
              <h3 class="card-title u-mb-6">Estado de Carga de Archivos y Fuentes</h3>
              <div class="apex-table-wrap scroll-body u-mb-12">
                <table class="apex-table compact-tbl">
                  <thead><tr><th>Fuente</th><th>Archivo</th><th>Último Dato</th><th class="num">Registros</th><th>Fecha Carga</th><th>Módulo</th></tr></thead>
                  <tbody>
                    @for (f of fuentesIngesta(); track f.clave) {
                      <tr>
                        <td><strong>{{ f.fuente }}</strong></td>
                        <td class="apex-meta-cell">{{ f.archivo }}</td>
                        <td class="tabular-nums">{{ f.ultimo_dato }}</td>
                        <td class="num"><strong>{{ fmtInt(f.registros) }}</strong></td>
                        <td class="apex-meta-cell tabular-nums">{{ fmtFechaCarga(f.fecha_carga) }}</td>
                        <td><a [routerLink]="f.ruta_ui" class="u-link-primary">Ir →</a></td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
              <h3 class="card-title u-mb-6">Estado de Tablas Maestras</h3>
              <div class="apex-table-wrap scroll-body">
                <table class="apex-table compact-tbl">
                  <thead><tr><th>Entidad S&amp;OP</th><th>Tabla</th><th class="num">Registros</th><th>Descripción</th></tr></thead>
                  <tbody>
                    @for (t of tablasSsotList(); track t.tabla || $index) {
                      <tr>
                        <td><strong>{{ t.entidad }}</strong></td>
                        <td class="apex-meta-cell">{{ t.tabla }}</td>
                        <td class="num"><strong>{{ fmtInt(t.registros) }}</strong></td>
                        <td class="apex-meta-cell">{{ t.desc }}</td>
                      </tr>
                    }
                  </tbody>
                </table>
              </div>
            </div>

            <div class="apex-card full-card xlsx-dropzones" style="gap: 10px;">
              <h3 class="card-title u-mb-0">Carga de Archivos Maestros (.xlsx)</h3>
              <app-file-dropzone [compact]="true" [title]="'Catálogo de Variedades (' + fmtInt(d.maestros?.total_variedades) + ' reg.)'" subtitle="Actualiza maestro de variedades" (fileSelected)="onUploadVar($event)" />
              <app-file-dropzone [compact]="true" [title]="'Histórico de Siembras (' + fmtInt(d.maestros?.total_siembras) + ' lotes)'" subtitle="Integra lotes históricos de siembra" (fileSelected)="onUploadHist($event)" />
              <app-file-dropzone [compact]="true" [title]="'Pedido Consolidado (' + fmtInt(d.maestros?.total_pedidos) + ' reg.)'" subtitle="Sincroniza pedidos consolidados MVA" (fileSelected)="onUploadPedido($event)" />
              <app-file-dropzone [compact]="true" title="Presupuesto Producción (Cp_Ingreso)" subtitle="Carga presupuesto semanal y Holidays" (fileSelected)="onUploadPresupuesto($event)" />
              <div class="espejo-box">
                <span class="espejo-title">Maestros · Variedad Espejo (Cold-Start Proxy)</span>
                <div class="espejo-row">
                  <select aria-label="Variedad hija" [(ngModel)]="espejoForm.variedadId" (ngModelChange)="onSelectVariedadEspejo($event)">
                    @for (v of variedadesMaestro(); track v.id) {
                      <option [value]="v.id">{{ v.nombre }} ({{ v.flor }}){{ v.variedad_espejo ? ' → ' + v.variedad_espejo : '' }}</option>
                    }
                  </select>
                  <select aria-label="Variedad espejo" [(ngModel)]="espejoForm.variedadEspejo">
                    <option value="">Sin espejo (propia / flor)</option>
                    @for (v of variedadesMaestro(); track v.id) {
                      @if (v.id !== +espejoForm.variedadId) {
                        <option [value]="v.nombre">{{ v.nombre }} ({{ v.flor }})</option>
                      }
                    }
                  </select>
                  <button type="button" class="apex-btn primary" [disabled]="saving() || !espejoForm.variedadId" (click)="guardarVariedadEspejo()">Guardar Espejo</button>
                </div>
              </div>
              @if (canGestionarBackup()) {
                <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center; padding-top:6px; border-top:1px solid var(--apex-border);">
                  <button type="button" class="apex-btn" (click)="descargarRespaldoDb()">Descargar Respaldo (.db)</button>
                  <label class="apex-btn u-pointer">
                    Restaurar Respaldo (.db)
                    <input type="file" accept=".db" (change)="onRestaurarDb($event)" hidden />
                  </label>
                </div>
              }
              @if (uploadMsg()) {
                @if (uploadMsg().startsWith('Cargando') || uploadMsg().startsWith('Procesando') || uploadMsg().startsWith('Sincronizando')) {
                  <app-sprout-loader size="sm" [label]="uploadMsg()" />
                } @else {
                  <app-status-badge [label]="uploadMsg()" [status]="uploadErr() ? 'critical' : 'optimal'" [dot]="true" />
                }
              }
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p class="u-err-msg">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">
        <app-sprout-loader size="md" label="Cargando Configuración Finca..." />
      </div>
    }

  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; }
    .subtabs-bar { border-bottom: 1px solid var(--apex-border); margin-bottom: 10px; }
    .param-flex { display: flex; flex-direction: column; gap: 10px; flex: 1; min-height: 0; }
    .auto-card { flex: 0 0 auto; }
    .full-card { min-width: 0; }
    .grid-2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; flex: 1; min-height: 0; }
    .btn-backup {
      background: transparent; border-color: var(--apex-border); color: var(--apex-muted-fg);
      font-weight: 500; font-size: 12px;
      &:hover { color: var(--apex-fg); border-color: var(--border-strong); background: var(--apex-muted); }
    }
    .espejo-box {
      display: flex; flex-direction: column; gap: 6px; padding-top: 8px; border-top: 1px solid var(--apex-border);
    }
    .espejo-title { font-size: 11px; font-weight: 600; color: var(--apex-muted-fg); }
    .espejo-row {
      display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto; gap: 8px; align-items: center;
      select {
        height: 30px; padding: 0 8px; border-radius: 7px; border: 1px solid var(--apex-border);
        background: var(--apex-muted); color: var(--apex-fg); font-size: 12px; width: 100%;
      }
    }
    .form-grid-4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; }
    .form-grid-5 { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 10px; }
    .fld {
      display: flex; flex-direction: column; gap: 3px; font-size: 11px; color: var(--apex-muted-fg);
      input, select {
        height: 32px; padding: 0 10px; border-radius: 7px; border: 1px solid var(--apex-border);
        background: var(--apex-muted); color: var(--apex-fg); font-size: 12.5px; font-weight: 600;
        font-variant-numeric: tabular-nums lining-nums; width: 100%; box-sizing: border-box;
      }
      input {
        -webkit-appearance: textfield; appearance: textfield;
        &::-webkit-outer-spin-button, &::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
      }
    }
    .fld-hint { font-size: 11px; color: var(--apex-muted-fg); font-variant-numeric: tabular-nums; margin-top: 1px; }
    .chk-inline { display: flex; align-items: center; gap: 8px; margin-top: 10px; font-size: 12.5px; cursor: pointer; }
    .brand-preview {
      box-sizing: border-box; width: 100%; min-width: 0;
      display: flex; flex-direction: column; gap: 10px; padding: 12px 14px; margin-bottom: 0; border-radius: 8px;
      background: var(--apex-muted); border: 1px solid var(--apex-border);
    }
    .bp-top { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; min-width: 0; }
    .bp-units {
      display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; padding: 8px 0;
      border-top: 1px solid var(--apex-border); border-bottom: 1px solid var(--apex-border);
      span { display: block; font-size: 10.5px; color: var(--apex-muted-fg); }
      strong { font-size: 12.5px; }
    }
    .click-row { cursor: pointer; }
    .sel-row { background: color-mix(in srgb, var(--tp-series-secondary) 14%, transparent); }
    .confirm-backdrop {
      position: fixed; inset: 0; background: rgba(2, 6, 23, 0.72); z-index: 1200;
      display: flex; align-items: center; justify-content: center; padding: 20px;
    }
    .confirm-modal {
      background: var(--apex-card); border: 1px solid var(--apex-border); border-radius: 12px;
      width: min(440px, 94vw); padding: 18px 20px; box-shadow: 0 20px 50px rgba(0,0,0,.45);
      h3 { margin: 0 0 8px; font-size: 15px; font-weight: 700; }
      p { margin: 0 0 16px; font-size: 13px; color: var(--apex-muted-fg); line-height: 1.45; }
    }
    .confirm-actions { display: flex; justify-content: flex-end; gap: 8px; }
    .logo-up-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
    .logo-btn { cursor: pointer; display: inline-flex; align-items: center; font-size: 12px; padding: 5px 10px; flex-shrink: 0; }
    .logo-status { font-size: 11px; color: var(--apex-muted-fg); padding: 2px 8px; border-radius: 999px; background: var(--apex-muted); border: 1px solid var(--apex-border); }
    .empty-tbl-cell { border-bottom: 0 !important; text-align: center; padding: 28px 16px !important; color: var(--apex-muted-fg); }
    .empty-state-box {
      display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 4px;
      max-width: 340px; margin: 0 auto; padding: 14px 16px; border-radius: 8px;
      background: var(--apex-muted); border: 1px dashed var(--apex-border);
      strong { font-size: 12px; font-weight: 600; color: var(--apex-fg); }
      span { font-size: 11px; line-height: 1.4; color: var(--apex-muted-fg); }
    }
    .xlsx-dropzones ::ng-deep .dropzone {
      border-color: var(--border-strong);
      transition: border-color .16s, background-color .16s, box-shadow .16s;
    }
    .xlsx-dropzones ::ng-deep .dropzone:hover,
    .xlsx-dropzones ::ng-deep .dropzone.dragging {
      border-color: var(--apex-primary);
      background: color-mix(in srgb, var(--tp-brand-primary) 8%, transparent);
      box-shadow: 0 2px 8px rgba(15,23,42,.06);
    }
    .bp-brand-left { display: flex; align-items: center; gap: 10px; min-width: 0; flex: 1; }
    .bp-logo-img { height: 34px; max-width: 96px; object-fit: contain; border-radius: 6px; background: rgba(255,255,255,.06); padding: 2px; }
    .editorial-brand-strip {
      display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap;
      margin-top: 10px; padding: 8px 12px; border-radius: 8px;
      background: var(--tp-editorial-canvas, #F8FAFC); border: 1px solid var(--border-subtle);
    }
    .ebs-meta { display: flex; align-items: center; gap: 12px; font-size: 11px; color: var(--ingor-primary, #1E3A5F); }
  `]
})
export class ParametrizacionComponent implements OnInit {
  readonly api = inject(SopApiService);
  readonly auth = inject(AuthService);
  // UX-AUDIT-01: reacciona a la sede ACTIVA del request (api.sedeId); al cambiar de finca se reevalúa.
  readonly canGestionarBackup = computed(() => this.auth.puedeGestionarBackup(this.api.sedeId()));
  readonly data = signal<any>(null);
  readonly tab = signal<'identidad' | 'cultivos' | 'infra' | 'mano' | 'gobernanza'>('identidad');
  readonly msg = signal('');
  readonly msgErr = signal(false);
  readonly saving = signal(false);
  readonly editIdentidad = signal(false);
  readonly editInfra = signal(false);
  readonly editMano = signal(false);
  readonly editGobernanza = signal(false);
  private snapIdentidad = '';
  private snapInfra = '';
  private snapMano = '';
  private snapGob = '';
  private readonly modal = inject(ConfirmModalService);
  private readonly toastSvc = inject(ToastService);
  readonly cultivoEditMode = signal(false);
  readonly sedeSel = signal('');
  readonly showNewSede = signal(false);
  readonly geoPaises = signal<string[]>(['Colombia', 'Ecuador', 'México', 'Perú', 'Chile', 'Estados Unidos', 'Otro']);
  readonly geoDepartamentos = signal<Array<{ codigo: string; nombre: string; municipios: Array<{ codigo: string; nombre: string; latitud: number; longitud: number }> }>>([]);
  newSede: { codigo: string; nombre: string; finca_grupo: string; tipo_cultivo: string; pais: string; departamento: string; municipio_ciudad: string; camas_comerciales_actual: number; latitud?: number; longitud?: number } = {
    codigo: '', nombre: '', finca_grupo: '', tipo_cultivo: 'ciclo_corto', pais: 'Colombia', departamento: '', municipio_ciudad: '', camas_comerciales_actual: 500,
  };
  readonly errorMsg = signal<string | null>(null);
  private readonly load$ = new Subject<string | undefined>();
  readonly logoVer = signal(Date.now());
  readonly logoPreviewUrl = () => `/api/parametrizacion/logo?v=${this.logoVer()}`;
  readonly uploadMsg = signal('');
  readonly uploadErr = signal(false);
  readonly fuentesIngesta = signal<any[]>([]);
  readonly eventosCapacidad = signal<any[]>([]);
  newEventoCap: { semana_inicio: number; bloque: string; tipo_evento: 'alta' | 'baja'; delta_camas: number; delta_area_m2: number; motivo: string } = {
    semana_inicio: 202710, bloque: 'GENERAL', tipo_evento: 'alta', delta_camas: 0, delta_area_m2: 0, motivo: '',
  };

  brand: any = {};
  sede: any = {};
  gob: any = {};
  cultivoEdit: any = {};

  readonly fmtInt = fmtInt;
  readonly fmtSem = fmtSem;
  readonly fmtDec1 = fmtDec1;

  readonly cultivosActivos = computed(() => Number(this.data()?.cultivos_resumen?.activos || 0));
  readonly cultivosActivosNombres = computed(() => String(this.data()?.cultivos_resumen?.nombres || '-'));
  readonly temporadasFlor = computed<any[]>(() => this.data()?.temporadas_flor || []);
  readonly pendientesParam = computed<string[]>(() => this.data()?.pendientes_parametrizacion || []);
  newTempFlor = { especie_padre: '*', temporada: '', semana_inicio: 202703, semana_fin: 202705, domingo_activo: false };
  readonly festivosList = computed<any[]>(() => this.toArray(this.data()?.gobernanza?.festivos, true));
  readonly jornadasList = computed<any[]>(() => this.toArray(this.data()?.jornadas_laborales));
  readonly tablasSsotList = computed<any[]>(() => this.toArray(this.data()?.tablas_ssot));
  readonly variedadesMaestro = computed<any[]>(() => this.data()?.variedades_maestro || []);
  espejoForm = { variedadId: 0, variedadEspejo: '' };

  private toArray(val: any, mapEntries = false): any[] {
    if (Array.isArray(val)) return val;
    if (val && typeof val === 'object') {
      return mapEntries
        ? Object.entries(val).map(([fecha, nombre]) => ({ fecha, nombre }))
        : Object.values(val);
    }
    return [];
  }

  private cleanFloats(obj: Record<string, any>, keys: string[]): Record<string, any> {
    const out = { ...obj };
    for (const k of keys) {
      const n = Number(out[k]);
      if (out[k] !== null && out[k] !== undefined && out[k] !== '' && Number.isFinite(n)) {
        out[k] = Math.round(n * 1e4) / 1e4;
      }
    }
    return out;
  }

  fmtFechaCarga(val: unknown): string {
    const s = String(val || '-').trim();
    const m = s.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/);
    return m ? `${m[1]} ${m[2]}` : s;
  }

  constructor() {
    this.load$
      .pipe(
        switchMap((sedeCod) => {
          this.errorMsg.set(null);
          return this.api.getParametrizacion(sedeCod).pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Configuración Finca. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        this.brand = { ...(res.brand || {}) };
        this.sede = this.cleanFloats(res.sede || {}, [
          'ancho_cama_m', 'largo_cama_m', 'area_cama_m2', 'latitud', 'longitud',
        ]);
        if (!this.sede.pais) this.sede.pais = 'Colombia';
        this.resolverDepartamentoInicial();
        if (res.sede?.codigo) this.sedeSel.set(res.sede.codigo);
        this.gob = this.cleanFloats(res.gobernanza || {}, [
          'alpha_global_default', 'meta_wape_pct', 'jornada_prop_estandar_h',
          'jornada_prop_temporada_h', 'jornada_corte_estandar_h', 'jornada_corte_temporada_h',
          'buffer_cap_pct', 'tolerancia_cancelacion_pct', 'tolerancia_sobrecupo_pct',
        ]);
        if ((res.cultivos || []).length && !this.cultivoEdit.nombre) {
          this.seleccionarCultivo(res.cultivos[0]);
        }
        this.api.getEstadoIngestas().subscribe({
          next: (r) => this.fuentesIngesta.set(r?.fuentes || []),
          error: () => {},
        });
        this.cargarEventosCapacidad();
      });
  }

  ngOnInit(): void {
    this.api.getGeoUbicaciones().subscribe({
      next: (g) => {
        if (Array.isArray(g?.paises) && g.paises.length) this.geoPaises.set(g.paises);
        if (Array.isArray(g?.departamentos)) {
          this.geoDepartamentos.set(g.departamentos);
          this.resolverDepartamentoInicial();
        }
      },
      error: () => {},
    });
    this.cargar();
  }

  municipiosParaDpto(dptoNombre: string): Array<{ codigo: string; nombre: string; latitud: number; longitud: number }> {
    const key = (dptoNombre || '').trim().toLowerCase();
    if (!key) return [];
    const found = this.geoDepartamentos().find(d => d.nombre.trim().toLowerCase() === key);
    return found?.municipios || [];
  }

  private resolverDepartamentoInicial(): void {
    if (!this.sede || this.sede.departamento || (this.sede.pais || 'Colombia') !== 'Colombia') return;
    const mpio = String(this.sede.municipio_ciudad || '').trim().toLowerCase();
    if (!mpio) return;
    for (const d of this.geoDepartamentos()) {
      if (d.municipios.some(m => m.nombre.trim().toLowerCase() === mpio)) {
        this.sede.departamento = d.nombre;
        break;
      }
    }
  }

  onNewSedePaisChange(pais: string): void {
    this.newSede.pais = pais || 'Colombia';
    this.newSede.departamento = '';
    this.newSede.municipio_ciudad = '';
  }

  onNewSedeDptoChange(dpto: string): void {
    this.newSede.departamento = dpto || '';
    this.newSede.municipio_ciudad = '';
  }

  onNewSedeMpioChange(mpio: string): void {
    this.newSede.municipio_ciudad = mpio || '';
    const match = this.municipiosParaDpto(this.newSede.departamento).find(m => m.nombre === mpio);
    if (match) {
      this.newSede.latitud = match.latitud;
      this.newSede.longitud = match.longitud;
    }
  }

  onSedePaisChange(pais: string): void {
    this.sede.pais = pais || 'Colombia';
    this.sede.departamento = '';
    this.sede.municipio_ciudad = '';
  }

  onSedeDptoChange(dpto: string): void {
    this.sede.departamento = dpto || '';
    this.sede.municipio_ciudad = '';
  }

  onSedeMpioChange(mpio: string): void {
    this.sede.municipio_ciudad = mpio || '';
    const match = this.municipiosParaDpto(this.sede.departamento || '').find(m => m.nombre === mpio);
    if (match) {
      this.sede.latitud = match.latitud;
      this.sede.longitud = match.longitud;
    }
  }

  cargar(): void {
    this.load$.next(this.sedeSel() || undefined);
  }

  cambiarSede(cod: string): void {
    this.sedeSel.set(cod);
    this.load$.next(cod || undefined);
  }

  crearSede(): void {
    if (!this.newSede.codigo.trim() || !this.newSede.nombre.trim()) {
      this.toast('Código y nombre de sede son requeridos', true);
      return;
    }
    this.saving.set(true);
    this.api.crearSedeParam(this.newSede).subscribe({
      next: (r) => {
        this.saving.set(false);
        this.showNewSede.set(false);
        this.newSede = {
          codigo: '', nombre: '', finca_grupo: '', tipo_cultivo: 'ciclo_corto', pais: 'Colombia', departamento: '', municipio_ciudad: '', camas_comerciales_actual: 500,
        };
        this.sedeSel.set(r?.codigo || '');
        if (r?.codigo) {
          this.api.setSedeId(r.codigo, false);
        }
        this.api.cargarSedes();
        this.toast(`Sede ${r?.codigo} creada`);
        this.cargar();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast(err?.error?.detail || 'No se pudo crear la sede', true);
      },
    });
  }

  seleccionarCultivo(c: any): void {
    this.cultivoEdit = this.cleanFloats(c || {}, ['alpha_calibrado']);
  }

  nuevoCultivo(): void {
    this.cultivoEdit = {
      nombre: '', color_hex: '#2563EB', tipo_ciclo: 'ciclo_corto', unidad_produccion: 'tallos',
      granularidad_curva: 'diaria', dias_preparacion_cama: 3, temp_base_gdd: 10.0, pct_fase_vegetativa: 0.62,
      activa: true,
      densidad_estandar: 5200, densidad_ponderada_plantas: 4639, densidad_ponderada_esquejes: 4871,
      cavidades_por_bandeja: 112, bandejas_por_cama: 46, dias_ciclo: 84, semanas_a_cosecha: 11,
      dia_pico: 70, dias_desbotone: 35, semanas_enraizamiento: 3, alpha_calibrado: 1.0,
    };
  }

  cargarEventosCapacidad(): void {
    this.api.getEventosCapacidadParam().subscribe({
      next: (r) => this.eventosCapacidad.set(Array.isArray(r?.eventos) ? r.eventos : []),
      error: () => this.eventosCapacidad.set([]),
    });
  }

  agregarEventoCapacidad(): void {
    if (this.saving()) return;
    this.saving.set(true);
    this.api.guardarEventoCapacidadParam(this.newEventoCap).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast('Evento de capacidad guardado');
        this.newEventoCap = { semana_inicio: 202710, bloque: 'GENERAL', tipo_evento: 'alta', delta_camas: 0, delta_area_m2: 0, motivo: '' };
        this.cargarEventosCapacidad();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast(err?.error?.detail || 'Error guardando evento de capacidad', true);
      },
    });
  }

  eliminarEventoCapacidad(id: number): void {
    this.api.eliminarEventoCapacidadParam(id).subscribe({
      next: () => {
        this.toast('Evento eliminado');
        this.cargarEventosCapacidad();
      },
      error: () => this.toast('Error eliminando evento', true),
    });
  }

  isDirty(sec: 'identidad' | 'infra' | 'mano' | 'gobernanza'): boolean {
    if (sec === 'identidad') return JSON.stringify(this.brand) !== this.snapIdentidad;
    if (sec === 'infra') return JSON.stringify(this.sede) !== this.snapInfra;
    if (sec === 'mano') return JSON.stringify(this.gob) !== this.snapMano;
    return JSON.stringify(this.gob) !== this.snapGob;
  }

  toggleEdit(sec: 'identidad' | 'infra' | 'mano' | 'gobernanza', enable: boolean): void {
    if (sec === 'identidad') {
      if (enable) this.snapIdentidad = JSON.stringify(this.brand);
      else if (this.snapIdentidad) this.brand = JSON.parse(this.snapIdentidad);
      this.editIdentidad.set(enable);
    } else if (sec === 'infra') {
      if (enable) this.snapInfra = JSON.stringify(this.sede);
      else if (this.snapInfra) this.sede = JSON.parse(this.snapInfra);
      this.editInfra.set(enable);
    } else if (sec === 'mano') {
      if (enable) this.snapMano = JSON.stringify(this.gob);
      else if (this.snapMano) this.gob = JSON.parse(this.snapMano);
      this.editMano.set(enable);
    } else {
      if (enable) this.snapGob = JSON.stringify(this.gob);
      else if (this.snapGob) this.gob = JSON.parse(this.snapGob);
      this.editGobernanza.set(enable);
    }
  }

  guardarIdentidad(): void {
    if (this.saving() || !this.isDirty('identidad')) return;
    this.saving.set(true);
    this.api.guardarIdentidadParam(this.brand).subscribe({
      next: () => { this.saving.set(false); this.editIdentidad.set(false); this.toast('Identidad y marca guardadas'); this.api.loadBrand(); this.cargar(); },
      error: () => { this.saving.set(false); this.toast('Error guardando identidad', true); },
    });
  }

  onUploadLogo(ev: Event): void {
    const inp = ev.target as HTMLInputElement;
    const file = inp.files?.[0];
    if (!file) return;
    this.api.uploadLogoParam(file).subscribe({
      next: () => {
        this.logoVer.set(Date.now());
        this.toast(`Logotipo cargado: ${file.name}`);
        this.api.loadBrand();
        this.cargar();
      },
      error: () => this.toast('Error al subir logotipo (use PNG/JPG/SVG ≤ 2 MB)', true),
    });
    inp.value = '';
  }

  guardarCultivo(): void {
    if (this.saving()) return;
    this.saving.set(true);
    this.api.guardarCultivoParam(this.cultivoEdit).subscribe({
      next: () => { this.saving.set(false); this.toast('Parámetros de cultivo guardados'); this.cargar(); },
      error: err => { this.saving.set(false); this.toast(err?.error?.detail || 'Error guardando cultivo', true); },
    });
  }

  async confirmarBorrarCultivo(): Promise<void> {
    if (!this.cultivoEdit?.id || this.saving()) return;
    const ok = await this.modal.confirm({
      title: 'Confirmar eliminación',
      message: `¿Realmente deseas eliminar el cultivo "${this.cultivoEdit.nombre}"? Esta acción no se puede deshacer.`,
      confirmText: 'Sí, eliminar',
      danger: true,
    });
    if (ok) this.eliminarCultivo();
  }

  eliminarCultivo(): void {
    const cid = Number(this.cultivoEdit?.id);
    if (!cid || this.saving()) return;
    this.saving.set(true);
    this.api.eliminarCultivoParam(cid).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast(`Cultivo '${this.cultivoEdit.nombre}' eliminado`);
        this.cultivoEdit = {};
        this.cargar();
      },
      error: err => { this.saving.set(false); this.toast(err?.error?.detail || 'No se pudo eliminar el cultivo', true); },
    });
  }

  async guardarInfraestructura(): Promise<void> {
    if (this.saving() || !this.isDirty('infra')) return;
    const ok = await this.modal.confirm({
      title: 'Confirmar cambios de Infraestructura',
      message: `¿Guardar los cambios de capacidad, ubicación y semáforos para la sede ${this.sede.codigo || ''}?`,
      confirmText: 'Sí, guardar',
    });
    if (!ok) return;
    this.saving.set(true);
    this.api.guardarInfraestructuraParam(this.sede).subscribe({
      next: () => { this.saving.set(false); this.editInfra.set(false); this.toast('Infraestructura y capacidad guardadas'); this.cargar(); },
      error: (err) => { this.saving.set(false); this.toast(err?.error?.detail || 'Error guardando infraestructura', true); },
    });
  }

  guardarManoObra(): void {
    if (this.saving() || !this.isDirty('mano')) return;
    this.saving.set(true);
    this.api.guardarManoObraParam(this.gob).subscribe({
      next: () => { this.saving.set(false); this.editMano.set(false); this.toast('Jornadas y rendimientos guardados'); this.cargar(); },
      error: (err) => { this.saving.set(false); this.toast(err?.error?.detail || 'Error guardando mano de obra', true); },
    });
  }

  guardarTempFlor(): void {
    if (!this.newTempFlor.temporada.trim()) {
      this.toast('Ingresa el nombre de la temporada', true);
      return;
    }
    this.saving.set(true);
    this.api.guardarTemporadaFlor(this.newTempFlor).subscribe({
      next: () => {
        this.saving.set(false);
        this.newTempFlor.temporada = '';
        this.toast('Temporada por Flor Padre guardada');
        this.cargar();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast(err?.error?.detail || 'Error guardando temporada', true);
      },
    });
  }

  eliminarTempFlor(id: number): void {
    this.api.eliminarTemporadaFlor(id).subscribe({
      next: () => {
        this.toast('Temporada eliminada');
        this.cargar();
      },
      error: () => this.toast('No se pudo eliminar temporada', true),
    });
  }

  async guardarGobernanza(): Promise<void> {
    if (this.saving() || !this.isDirty('gobernanza')) return;
    const ok = await this.modal.confirm({
      title: 'Confirmar reglas S&OP',
      message: '¿Guardar los cambios en horizontes, tolerancias y parámetros de calibración S&OP?',
      confirmText: 'Sí, guardar',
    });
    if (!ok) return;
    this.saving.set(true);
    this.api.guardarGobernanzaParam(this.gob).subscribe({
      next: () => { this.saving.set(false); this.editGobernanza.set(false); this.toast('Reglas de gobernanza guardadas'); this.cargar(); },
      error: (err) => { this.saving.set(false); this.toast(err?.error?.detail || 'Error guardando gobernanza', true); },
    });
  }

  onSelectVariedadEspejo(idVal: any): void {
    const id = Number(idVal || 0);
    const found = this.variedadesMaestro().find((v) => Number(v.id) === id);
    this.espejoForm.variedadEspejo = String(found?.variedad_espejo || '');
  }

  guardarVariedadEspejo(): void {
    const id = Number(this.espejoForm.variedadId || 0);
    if (!id) return;
    this.saving.set(true);
    this.api.actualizarVariedadEspejo(id, this.espejoForm.variedadEspejo || null).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast('Variedad espejo actualizada');
        this.cargar();
      },
      error: (err) => {
        this.saving.set(false);
        this.toast(err?.error?.detail || 'Error actualizando variedad espejo', true);
      },
    });
  }

  onUploadVar(file: File): void {
    this.uploadErr.set(false);
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadVariedades(file).subscribe({
      next: () => { this.uploadErr.set(false); this.uploadMsg.set('Catálogo actualizado: ' + file.name); this.cargar(); },
      error: (err) => { this.uploadErr.set(true); this.uploadMsg.set(err?.error?.detail || 'Error procesando catálogo'); },
    });
  }

  onUploadHist(file: File): void {
    this.uploadErr.set(false);
    this.uploadMsg.set('Procesando ' + file.name + '...');
    this.api.uploadSiembrasHistoricas(file).subscribe({
      next: () => { this.uploadErr.set(false); this.uploadMsg.set('Histórico integrado: ' + file.name); this.cargar(); },
      error: (err) => { this.uploadErr.set(true); this.uploadMsg.set(err?.error?.detail || 'Error procesando histórico'); },
    });
  }

  onUploadPedido(file: File): void {
    this.uploadErr.set(false);
    this.uploadMsg.set('Sincronizando ' + file.name + '...');
    this.api.uploadPedidoMaster(file).subscribe({
      next: () => { this.uploadErr.set(false); this.uploadMsg.set('Pedido consolidado sincronizado: ' + file.name); this.cargar(); },
      error: (err) => { this.uploadErr.set(true); this.uploadMsg.set(err?.error?.detail || 'Error procesando pedido consolidado'); },
    });
  }

  onUploadPresupuesto(file: File): void {
    this.uploadErr.set(false);
    this.uploadMsg.set('Cargando presupuesto ' + file.name + '...');
    this.api.uploadPresupuesto(file).subscribe({
      next: (res: any) => {
        const r = res?.resultado || {};
        this.uploadErr.set(false);
        this.uploadMsg.set(`Presupuesto ${r.anio || ''} cargado (${r.semanas || 0} sem.)`);
        this.cargar();
      },
      error: (err) => { this.uploadErr.set(true); this.uploadMsg.set(err?.error?.detail || 'Error procesando presupuesto'); },
    });
  }

  descargarRespaldoDb(): void {
    this.uploadErr.set(false);
    this.uploadMsg.set('Generando respaldo SQLite...');
    this.api.downloadDbBackup().subscribe({
      next: (blob) => {
        const ts = new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '');
        downloadBlob(blob, `planeacion_backup_${ts}.db`);
        this.uploadErr.set(false);
        this.uploadMsg.set('Respaldo SQLite descargado.');
      },
      error: (err) => { this.uploadErr.set(true); this.uploadMsg.set(err?.error?.detail || 'Error generando respaldo SQLite'); },
    });
  }

  async onRestaurarDb(ev: Event): Promise<void> {
    const input = ev.target as HTMLInputElement;
    const file = input?.files?.[0];
    if (!file) return;
    input.value = '';
    const ok = await this.modal.confirm({
      title: 'Restaurar base de datos SQLite',
      message: `¿Restaurar la base de datos desde "${file.name}"? Se guardará una copia previa automática.`,
      confirmText: 'Restaurar',
      danger: true,
    });
    if (!ok) return;
    this.uploadErr.set(false);
    this.uploadMsg.set('Verificando y restaurando ' + file.name + '...');
    this.api.restoreDbBackup(file).subscribe({
      next: () => {
        this.uploadErr.set(false);
        this.uploadMsg.set('Base de datos restaurada correctamente.');
        this.cargar();
      },
      error: (err) => { this.uploadErr.set(true); this.uploadMsg.set(err?.error?.detail || 'Error restaurando respaldo SQLite'); },
    });
  }

  private toast(text: string, err = false): void {
    this.msg.set(text);
    this.msgErr.set(err);
    if (err) this.toastSvc.error(text);
    else this.toastSvc.success(text);
    setTimeout(() => this.msg.set(''), 3500);
  }
}

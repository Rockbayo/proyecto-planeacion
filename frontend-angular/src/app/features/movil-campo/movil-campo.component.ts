import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, OnDestroy, OnInit, ViewChild, computed, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { BarcodeScannerService } from '../../core/services/barcode-scanner.service';
import { OfflineCampoQueueService, OfflineQueueKind } from '../../core/services/offline-campo-queue.service';
import { SopApiService } from '../../core/services/sop-api.service';
import { fmtInt } from '../../core/utils/formatters';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { TerraPlanLogoComponent } from '../../shared/terraplan-logo/terraplan-logo.component';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-movil-campo',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, StatusBadgeComponent, TerraPlanLogoComponent],
  template: `
    <div class="mv-shell">
      <header class="mv-header">
        <div class="mv-brand-row">
          <app-terraplan-logo variant="icon" [size]="28" />
          <div class="mv-brand">
            <strong>TerraPlan Campo ({{ activeTabTitle() }})</strong>
            <span class="mv-sub">{{ sedeNombreCompleto() }} · {{ fechaContexto }}</span>
          </div>
        </div>
        <div class="mv-head-actions">
          <app-status-badge
            [label]="offlineQueue.online() ? 'En línea' : 'Offline'"
            [status]="offlineQueue.online() ? 'optimal' : 'warning'" />
          @if (!auth.isMovilOnly()) {
            <a routerLink="/mipe" class="apex-btn">Oficina</a>
          }
          <button
            type="button"
            class="apex-btn"
            [class.mv-locked]="salirBloqueado()"
            [disabled]="salirBloqueado()"
            [title]="salirBloqueado() ? 'Sincroniza tus capturas con internet antes de salir para no quedar bloqueado en campo' : 'Cerrar sesión'"
            (click)="intentarSalir()">
            @if (salirBloqueado()) {
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
            }
            Salir
          </button>
        </div>
      </header>

      @if (offlineQueue.pendingCount() > 0) {
        <div class="apex-card mv-sync-bar">
          <span><strong>{{ offlineQueue.pendingCount() }}</strong> captura(s) pendientes por sincronizar</span>
          <button
            type="button"
            class="apex-btn primary"
            [disabled]="!offlineQueue.online() || offlineQueue.syncing()"
            (click)="sincronizarPendientes()">
            {{ offlineQueue.syncing() ? 'Sincronizando...' : 'Sincronizar ahora' }}
          </button>
        </div>
      }

      @if (allowedTabs().length > 1) {
        <nav
          class="mv-tabs"
          [class.cols-2]="allowedTabs().length === 2"
          [class.cols-3]="allowedTabs().length === 3"
          role="tablist"
          aria-label="Flujos móviles de campo">
          @for (t of allowedTabs(); track t.id) {
            <button type="button" [class.active]="tab() === t.id" (click)="seleccionarTab(t.id)">{{ t.label }}</button>
          }
        </nav>
      }

      <main class="mv-body">
        @if (allowedTabs().length === 0) {
          <section class="apex-card mv-card">
            <p class="u-empty-cell">No tienes módulos móviles habilitados. Solicita permisos en Usuarios &amp; Roles.</p>
          </section>
        } @else if (tab() === 'piloto') {
          <section [class]="pilotoVista() === 'lista' ? 'mv-pane' : 'apex-card mv-card mv-card-fixed'">
            @if (pilotoVista() === 'lista') {
              <div class="mv-qr-row">
                <input
                  type="text"
                  aria-label="Buscar cama o pegar QR"
                  placeholder="Buscar Bloque, Cama o Variedad..."
                  [ngModel]="pilotoFiltroTexto()"
                  (ngModelChange)="onPilotoSearchOrQr($event)"
                  (keyup.enter)="aplicarQr(pilotoFiltroTexto())" />
                <button type="button" class="apex-btn" (click)="toggleCamara('qr')">
                  {{ scanningMode() === 'qr' ? 'Detener' : 'QR' }}
                </button>
                <button type="button" class="apex-btn primary" (click)="abrirCrearCiclo()">+ Nuevo</button>
              </div>
              @if (scanningMode()) {
                <video #camVideo autoplay playsinline muted class="mv-video"></video>
              }
              <div #pilotoCarousel class="mv-carousel" (scroll)="onCarouselScroll($event)">
                @for (pagina of ciclosPaginas6(); track $index) {
                  <div class="mv-page">
                    @for (c of pagina; track c.id) {
                      <div class="mv-order mv-ciclo-card">
                        <div class="mv-ciclo-info">
                          <div class="mv-ciclo-top">
                            <strong>B{{ c.bloque }} · C{{ c.cama }} · Lado {{ c.lado }} — {{ c.variedad }}</strong>
                            <div class="mv-head-actions">
                              @if (c.pendingSync) {
                                <app-status-badge label="Pendiente" status="warning" />
                              }
                              @if (borradorResumen(c.id); as br) {
                                <app-status-badge [label]="'Borrador C' + br.numero_corte + ' · ' + fmtInt(br.total) + ' tallos'" status="warning" />
                              }
                              @if (c.observaciones) {
                                <app-status-badge label="Con Observación" status="warning" />
                              }
                              <app-status-badge [label]="etapaCiclo(c).label" [status]="etapaCiclo(c).status" />
                              <app-status-badge [label]="c.estado === 'Terminado' ? 'Terminado' : (c.origen_captura === 'PLANO_OFICIAL' ? 'Asignada' : c.estado)" [status]="c.estado === 'Activo' ? 'optimal' : 'neutral'" />
                            </div>
                          </div>
                          <p>Siembra: {{ c.fecha_siembra }} · {{ fmtInt(c.numero_plantas) }} pl · Dens: {{ c.densidad_siembra }}</p>
                          <small>
                            Desb: {{ c.fecha_desbotone || '—' }} · Ini: {{ c.fecha_inicio_produccion || '—' }}
                            · Último corte: <b>{{ c.ultimo_corte > 0 ? ('C' + c.ultimo_corte) : '—' }}</b> ({{ fmtInt(c.total_cortado) }} tallos)
                          </small>
                        </div>
                        <div class="mv-ciclo-actions">
                          <button type="button" class="apex-btn mv-act-btn" [class.primary]="!c.fecha_desbotone" title="Registrar Desbotone" aria-label="Registrar Desbotone" (click)="abrirDesbotone(c)">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22v-9"/><path d="M12 13a5 5 0 0 1 5-5h2v2a5 5 0 0 1-5 5h-2"/><path d="M12 15a5 5 0 0 0-5-5H5v2a5 5 0 0 0 5 5h2"/><circle cx="12" cy="5" r="2"/></svg>
                            <span>Desbotone</span>
                          </button>
                          <button type="button" class="apex-btn mv-act-btn" [class.primary]="!!c.fecha_desbotone" [class.mv-locked]="!c.fecha_desbotone" [disabled]="!c.fecha_desbotone" [title]="c.fecha_desbotone ? 'Registrar Cortes' : 'Registra primero el Desbotone'" aria-label="Cortes" (click)="abrirCortesCiclo(c)">
                            @if (c.fecha_desbotone) {
                              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><line x1="20" y1="4" x2="8.12" y2="15.88"/><line x1="14.47" y1="14.48" x2="20" y2="20"/><line x1="8.12" y1="8.12" x2="12" y2="12"/></svg>
                            } @else {
                              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
                            }
                            <span>Cortes</span>
                          </button>
                          <button type="button" class="apex-btn mv-act-btn" title="Pérdidas" aria-label="Pérdidas" (click)="abrirPerdidasCiclo(c)">
                            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
                            <span>Pérdidas</span>
                          </button>
                          @if (c.estado === 'Activo') {
                            <button type="button" class="apex-btn mv-act-btn" [class.mv-locked]="!c.fecha_desbotone" [disabled]="!c.fecha_desbotone" [title]="c.fecha_desbotone ? 'Finalizar ciclo' : 'Registra primero el Desbotone'" aria-label="Finalizar ciclo" (click)="confirmarAccion.set({ tipo: 'finalizar', ciclo: c })">
                              @if (c.fecha_desbotone) {
                                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
                              } @else {
                                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
                              }
                              <span>Cerrar</span>
                            </button>
                          }
                          @if (puedeEditarCicloCard(c)) {
                            <button type="button" class="apex-btn mv-act-btn" title="Editar / Corregir" aria-label="Editar / Corregir" (click)="abrirEditarCiclo(c)">
                              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>
                              <span>Editar</span>
                            </button>
                            <button type="button" class="apex-btn mv-btn-danger mv-act-btn" title="Eliminar ciclo" aria-label="Eliminar ciclo" (click)="confirmarAccion.set({ tipo: 'eliminar', ciclo: c })">
                              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
                              <span>Borrar</span>
                            </button>
                          }
                        </div>
                      </div>
                    }
                  </div>
                } @empty {
                  <p class="u-empty-cell">No hay ciclos piloto registrados para este filtro.</p>
                }
              </div>
              @if (ciclosPilotoFiltrados().length > 0) {
                <div class="mv-dots">
                  @for (pg of ciclosPaginas6(); track $index) {
                    <button type="button" class="mv-dot" [class.active]="pilotoPage() === $index" [attr.aria-label]="'Página ' + ($index + 1)" (click)="irAPaginaPiloto($index)"></button>
                  }
                  <span class="mv-pg-info">{{ pilotoRangoLabel() }}</span>
                </div>
              }
            } @else if (pilotoVista() === 'crear' || pilotoVista() === 'editar') {
              <div class="mv-card-head">
                <h3>{{ pilotoVista() === 'crear' ? 'Crear Ciclo Piloto' : 'Editar Ciclo #' + cicloForm.id }}</h3>
                <button type="button" class="apex-btn" (click)="pilotoVista.set('lista')">Volver</button>
              </div>
              <div class="mv-list">
                <div class="mv-form-grid">
                  @if (puedeEditarMaestroPiloto()) {
                    @if (pilotoVista() === 'crear') {
                      <label class="mv-fld">
                        <span>Producto</span>
                        <select [(ngModel)]="cicloForm.producto">
                          @for (p of productos(); track p) { <option [value]="p">{{ p }}</option> }
                        </select>
                      </label>
                    }
                    <label class="mv-fld">
                      <span>Bloque *</span>
                      <select [(ngModel)]="cicloForm.bloque">
                        @for (b of bloques(); track b) { <option [value]="b">{{ b }}</option> }
                      </select>
                    </label>
                    <label class="mv-fld"><span>Cama *</span><input type="number" min="1" [(ngModel)]="cicloForm.cama" /></label>
                    <label class="mv-fld">
                      <span>Lado *</span>
                      <select [(ngModel)]="cicloForm.lado">
                        <option value="A">A</option>
                        <option value="B">B</option>
                      </select>
                    </label>
                    <label class="mv-fld mv-span2">
                      <span>Variedad *</span>
                      <input type="text" list="mv-vars" [(ngModel)]="cicloForm.variedad" placeholder="Variedad" />
                    </label>
                    <label class="mv-fld"><span>Fecha Siembra *</span><input type="date" [(ngModel)]="cicloForm.fecha_siembra" /></label>
                    <label class="mv-fld"><span>Núm. Plantas *</span><input type="number" min="1" [(ngModel)]="cicloForm.numero_plantas" (ngModelChange)="onPlantasChange()" /></label>
                    <label class="mv-fld"><span>Densidad *</span><input type="number" min="1" step="0.1" [(ngModel)]="cicloForm.densidad_siembra" (ngModelChange)="densidadEditadaManual = true" /></label>
                  } @else {
                    <div class="mv-ro-box mv-span2">
                      <strong>Datos Maestros (Plano Oficial · Solo lectura)</strong>
                      <span>B{{ cicloForm.bloque }} · C{{ cicloForm.cama }} · Lado {{ cicloForm.lado }} — {{ cicloForm.variedad }}</span>
                      <small>Siembra: {{ cicloForm.fecha_siembra }} · {{ fmtInt(cicloForm.numero_plantas) }} pl · Dens: {{ cicloForm.densidad_siembra }}</small>
                    </div>
                  }
                  @if (pilotoVista() === 'editar') {
                    <label class="mv-fld"><span>Fecha Desbotone</span><input type="date" [(ngModel)]="cicloForm.fecha_desbotone" /></label>
                    <label class="mv-fld"><span>Fecha Inicio Prod.</span><input type="date" [(ngModel)]="cicloForm.fecha_inicio_produccion" /></label>
                  }
                  <div class="mv-fld mv-span2">
                    <span>Observaciones / Novedades de Campo</span>
                    <div class="mv-chips">
                      @for (nov of novedadesRapidas; track nov) {
                        <button type="button" class="mv-chip" (click)="aplicarNovedadRapida(nov)">{{ nov }}</button>
                      }
                    </div>
                    <input type="text" [(ngModel)]="cicloForm.observaciones" placeholder="Ej. Variedad no coincide, resiembra parcial..." />
                  </div>
                </div>
                <button type="button" class="apex-btn primary mv-submit" [disabled]="saving()" (click)="guardarCicloPiloto()">
                  {{ saving() ? 'Guardando...' : (pilotoVista() === 'crear' ? 'Crear Ciclo Piloto' : 'Guardar Cambios') }}
                </button>
              </div>
            } @else if (pilotoVista() === 'cortes') {
              @if (cicloActivo(); as ca) {
              <div class="mv-card-head">
                <div>
                  <h3>Registro de Cortes · B{{ ca.bloque }}-C{{ ca.cama }}-{{ ca.lado }}</h3>
                  <small class="mv-sub">{{ ca.variedad }} · Último Corte: <b>{{ ca.ultimo_corte > 0 ? ('Corte ' + ca.ultimo_corte) : 'Ninguno' }}</b></small>
                </div>
                <button type="button" class="apex-btn" (click)="pilotoVista.set('lista')">Volver</button>
              </div>
              <div class="mv-list">
                <div class="mv-form-grid">
                  <label class="mv-fld">
                    <span>Núm. Corte (1–15)</span>
                    <select [(ngModel)]="corteNumero" [disabled]="colConteosCama().length > 0">
                      @for (n of cortesDisponibles(); track n) { <option [value]="n">Corte {{ n }}</option> }
                    </select>
                  </label>
                  <label class="mv-fld">
                    <span>Fecha del Corte</span>
                    <input type="date" [(ngModel)]="corteFecha" (ngModelChange)="onCorteFechaChange()" [min]="ca.fecha_siembra || ''" [max]="hoyIso" />
                  </label>
                  <label class="mv-fld"><span>Baldes</span><input type="number" min="1" [(ngModel)]="conteoInput.valdes" /></label>
                  <label class="mv-fld"><span>Ramos / Balde</span><input type="number" min="1" [(ngModel)]="conteoInput.ramos" /></label>
                  <label class="mv-fld"><span>Tallos / Ramo</span><input type="number" min="1" [(ngModel)]="conteoInput.tallos" /></label>
                  <div class="mv-fld mv-add-row">
                    <span>&nbsp;</span>
                    <button type="button" class="apex-btn primary" (click)="agregarConteoCorte()">+ Agregar Conteo</button>
                  </div>
                </div>
                @for (row of colConteosCama(); track $index) {
                  <div class="mv-order">
                    <span>{{ row.valdes }} baldes × {{ row.ramos }} ramos × {{ row.tallos }} tallos = <b>{{ fmtInt(row.subtotal) }}</b></span>
                    <button type="button" class="apex-btn mv-btn-danger" (click)="quitarConteoCorte($index)">Quitar</button>
                  </div>
                }
                @if (totalConteos() > 0) {
                  <button type="button" class="apex-btn primary mv-submit" [disabled]="saving()" (click)="guardarCorteCiclo()">
                    Guardar Corte {{ corteNumero }} ({{ fmtInt(totalConteos()) }} tallos)
                  </button>
                }
                @if (ca.cortes?.length) {
                  <div class="mv-sub-hist">
                    <strong>Cortes guardados:</strong>
                    @for (ct of ca.cortes; track ct.numero_corte) {
                      <span class="mv-pill">C{{ ct.numero_corte }}: {{ fmtInt(ct.tallos_comerciales) }}@if (ct.pendingSync) { · Pendiente}</span>
                    }
                  </div>
                }
              </div>
              }
            } @else if (pilotoVista() === 'perdidas') {
              @if (cicloActivo(); as ca) {
              <div class="mv-card-head">
                <div>
                  <h3>Pérdidas por Causa · B{{ ca.bloque }}-C{{ ca.cama }}-{{ ca.lado }}</h3>
                  <small class="mv-sub">{{ ca.variedad }} · Total perdido: <b>{{ fmtInt(ca.total_perdido) }}</b></small>
                </div>
                <button type="button" class="apex-btn" (click)="pilotoVista.set('lista')">Volver</button>
              </div>
              <div class="mv-list">
                <div class="mv-form-grid">
                  <label class="mv-fld mv-span2">
                    <span>Causal Oficial *</span>
                    <select [(ngModel)]="perdidaForm.causal">
                      @for (cs of causales(); track cs) { <option [value]="cs">{{ cs }}</option> }
                    </select>
                  </label>
                  <label class="mv-fld"><span>Tallos perdidos *</span><input type="number" min="1" [(ngModel)]="perdidaForm.cantidad" /></label>
                  <div class="mv-fld mv-add-row">
                    <span>&nbsp;</span>
                    <button type="button" class="apex-btn primary" [disabled]="saving() || !perdidaForm.causal || !(perdidaForm.cantidad > 0)" (click)="guardarPerdidaCiclo()">+ Registrar Pérdida</button>
                  </div>
                </div>
                @for (p of ca.perdidas || []; track p.causal) {
                  <div class="mv-order">
                    <span>
                      <strong>{{ p.causal }}</strong> · {{ fmtInt(p.tallos_perdidos) }} tallos
                      @if (p.pendingSync) { <span class="mv-pill">Pendiente</span> }
                    </span>
                    <button type="button" class="apex-btn mv-btn-danger" (click)="eliminarPerdidaCiclo(p.causal)">Eliminar</button>
                  </div>
                } @empty {
                  <p class="u-empty-cell">Sin pérdidas registradas en este ciclo.</p>
                }
              </div>
              }
            }
          </section>
        } @else if (tab() === 'mipe') {
          <section class="apex-card mv-card mv-card-fixed">
            <div class="mv-card-head">
              <h3>Órdenes MIPE Programadas ({{ ordenesMipeFiltradas().length }})</h3>
              <button type="button" class="apex-btn" (click)="cargarMipe()">Actualizar</button>
            </div>
            <div class="mv-mipe-filters">
              <select
                aria-label="Filtrar por bloque"
                [ngModel]="mipeFiltroBloque()"
                (ngModelChange)="mipeFiltroBloque.set($event)"
              >
                <option value="">Todos los bloques</option>
                @for (b of mipeBloquesDisponibles(); track b) {
                  <option [value]="b">Bloque {{ b }}</option>
                }
              </select>
              <input
                type="date"
                aria-label="Filtrar por fecha"
                [ngModel]="mipeFiltroFecha()"
                (ngModelChange)="mipeFiltroFecha.set($event)"
              />
              <input
                type="text"
                aria-label="Buscar orden MIPE"
                placeholder="Buscar producto, plaga o bloque..."
                [ngModel]="mipeFiltroTexto()"
                (ngModelChange)="mipeFiltroTexto.set($event)"
              />
              @if (mipeFiltroBloque() || mipeFiltroFecha() || mipeFiltroTexto()) {
                <button type="button" class="apex-btn" (click)="limpiarFiltrosMipe()">Limpiar</button>
              }
            </div>
            <div class="mv-list">
              @for (o of ordenesMipeFiltradas(); track o.id) {
                <div class="mv-order">
                  <div>
                    <strong>Bloque {{ o.bloque }} · {{ tituloOrdenMipe(o) }}</strong>
                    <p>{{ o.fecha_programada }} {{ o.hora_programada || '' }} · {{ plagaOrdenMipe(o) }}</p>
                    <small>Reentrada segura: <b>{{ o.periodo_reentrada_h || 0 }}h</b> · FRAC/IRAC: {{ fracOrdenMipe(o) }}</small>
                  </div>
                  <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="marcarAplicada(o.id)">
                    Marcar APLICADA
                  </button>
                </div>
              } @empty {
                <p class="u-empty-cell">
                  {{ ordenesProgramadas().length ? 'Ninguna orden MIPE coincide con el filtro.' : 'No hay órdenes MIPE en estado PROGRAMADA.' }}
                </p>
              }
            </div>
          </section>
        } @else if (tab() === 'poscosecha') {
          <section class="apex-card mv-card">
            <div class="mv-card-head">
              <h3>Lectura Poscosecha (Código Barras / QR Webflowers)</h3>
              <button type="button" class="apex-btn" (click)="toggleCamara('barcode')">
                {{ scanningMode() === 'barcode' ? 'Detener' : 'Escanear' }}
              </button>
            </div>
            <div class="mv-qr-row">
              <input
                type="text"
                placeholder="Escanear etiqueta WF (ej. BLOQUE|VARIEDAD|TALLOS o QR)"
                [(ngModel)]="barcodeInput"
                (keyup.enter)="aplicarBarcode()" />
              <button type="button" class="apex-btn" (click)="aplicarBarcode()">Cargar</button>
            </div>
            @if (scanningMode()) {
              <video #camVideo autoplay playsinline muted class="mv-video"></video>
            }
            <div class="mv-form-grid">
              <label class="mv-fld"><span>Fecha</span><input type="date" [(ngModel)]="posForm.fecha" /></label>
              <label class="mv-fld">
                <span>Bloque</span>
                <select [(ngModel)]="posForm.bloque">
                  @for (b of bloques(); track b) { <option [value]="b">{{ b }}</option> }
                </select>
              </label>
              <label class="mv-fld">
                <span>Variedad</span>
                <input type="text" list="mv-vars" [(ngModel)]="posForm.variedad" placeholder="Variedad" />
              </label>
              <label class="mv-fld"><span>Tallos Recepción</span><input type="number" min="0" [(ngModel)]="posForm.tallos_recepcion" /></label>
              <label class="mv-fld"><span>Tallos Exportables</span><input type="number" min="0" [(ngModel)]="posForm.tallos_exportables" /></label>
            </div>
            <button type="button" class="apex-btn primary mv-submit" [disabled]="saving()" (click)="guardarPoscosecha()">
              {{ saving() ? 'Registrando...' : 'Registrar Recepción Poscosecha' }}
            </button>
          </section>
        } @else if (tab() === 'alerta') {
          <section class="apex-card mv-card">
            <div class="mv-card-head">
              <h3>Alerta Fitosanitaria Rápida</h3>
            </div>
            <div class="mv-form-grid">
              <label class="mv-fld"><span>Fecha</span><input type="date" [(ngModel)]="alertaForm.fecha" /></label>
              <label class="mv-fld">
                <span>Bloque</span>
                <select [(ngModel)]="alertaForm.bloque">
                  @for (b of bloques(); track b) { <option [value]="b">{{ b }}</option> }
                </select>
              </label>
              <label class="mv-fld"><span>Cama (opcional)</span><input type="text" [(ngModel)]="alertaForm.cama" placeholder="Ej. 012" /></label>
              <label class="mv-fld"><span>% Trips</span><input type="number" min="0" max="100" step="0.5" [(ngModel)]="alertaForm.pct_trips" /></label>
              <label class="mv-fld"><span>% Roya Blanca (RB)</span><input type="number" min="0" max="100" step="0.5" [(ngModel)]="alertaForm.pct_rb" /></label>
              <label class="mv-fld"><span>% Botrytis (BOT)</span><input type="number" min="0" max="100" step="0.5" [(ngModel)]="alertaForm.pct_bot" /></label>
              <label class="mv-fld mv-span2">
                <span>Observaciones</span>
                <input type="text" [(ngModel)]="alertaForm.observaciones" placeholder="Foco detectado en campo..." />
              </label>
            </div>
            <button type="button" class="apex-btn primary mv-submit" [disabled]="saving()" (click)="guardarAlerta()">
              {{ saving() ? 'Enviando...' : 'Enviar a Monitoreo Semanal' }}
            </button>
          </section>
        }
      </main>

      <footer class="mv-footer">
        <span>TerraPlan S&amp;OP · Campo</span>
        <span class="mv-footer-ingor">
          <img src="/assets/brand/ingor/mark-precision.svg" alt="INGOR" width="13" height="13" />
          Powered by <strong>INGOR</strong>
        </span>
      </footer>

      <datalist id="mv-vars">
        @for (v of variedades(); track v) { <option [value]="v"></option> }
      </datalist>

      @if (desbotoneModal(); as dc) {
        <div class="mv-modal-bg" (click)="desbotoneModal.set(null)">
          <div class="apex-card mv-modal-card" (click)="$event.stopPropagation()">
            <h3>Registrar Desbotone · B{{ dc.bloque }}-C{{ dc.cama }}-{{ dc.lado }}</h3>
            <p>{{ dc.variedad }} · Siembra: {{ dc.fecha_siembra }}</p>
            <label class="mv-fld">
              <span>Fecha de Desbotone *</span>
              <input type="date" [(ngModel)]="desbotoneForm.fecha_desbotone" [min]="dc.fecha_siembra || ''" [max]="hoyIso" />
            </label>
            <div class="mv-fld">
              <span>Observaciones / Novedades (opcional)</span>
              <div class="mv-chips">
                @for (nov of novedadesRapidas; track nov) {
                  <button type="button" class="mv-chip" (click)="aplicarNovedadDesbotone(nov)">{{ nov }}</button>
                }
              </div>
              <input type="text" [(ngModel)]="desbotoneForm.observaciones" placeholder="Ej. Variedad no coincide..." />
            </div>
            <div class="mv-head-actions" style="justify-content: flex-end;">
              <button type="button" class="apex-btn" (click)="desbotoneModal.set(null)">Cancelar</button>
              <button type="button" class="apex-btn primary" [disabled]="saving()" (click)="guardarDesbotone()">
                {{ saving() ? 'Guardando...' : 'Guardar Desbotone' }}
              </button>
            </div>
          </div>
        </div>
      }

      @if (confirmarAccion(); as conf) {
        <div class="mv-modal-bg" (click)="confirmarAccion.set(null)">
          <div class="apex-card mv-modal-card" (click)="$event.stopPropagation()">
            <h3>{{ conf.tipo === 'finalizar' ? 'Finalizar Ciclo Piloto' : 'Eliminar Ciclo en Cascada' }}</h3>
            <p>
              {{ conf.tipo === 'finalizar'
                ? '¿Marcar como Terminado el ciclo B' + conf.ciclo.bloque + '-C' + conf.ciclo.cama + ' (' + conf.ciclo.variedad + ') e integrarlo a Curvas Históricas?'
                : '¿Eliminar el ciclo B' + conf.ciclo.bloque + '-C' + conf.ciclo.cama + ' junto con todos sus cortes y pérdidas?' }}
            </p>
            @if (conf.tipo === 'finalizar' && borradorResumen(conf.ciclo.id); as br) {
              <p class="mv-warn-txt">
                Advertencia: esta cama tiene un borrador pendiente (Corte {{ br.numero_corte }} · {{ fmtInt(br.total) }} tallos) sin guardar. Si finalizas ahora, ese borrador no se incluirá.
              </p>
            }
            <div class="mv-head-actions" style="justify-content: flex-end;">
              <button type="button" class="apex-btn" (click)="confirmarAccion.set(null)">Cancelar</button>
              <button type="button" class="apex-btn" [class.primary]="conf.tipo === 'finalizar'" [class.mv-btn-danger]="conf.tipo === 'eliminar'" [disabled]="saving()" (click)="ejecutarConfirmacionCiclo()">
                Confirmar
              </button>
            </div>
          </div>
        </div>
      }

      @if (confirmarExtremo(); as ext) {
        <div class="mv-modal-bg" (click)="confirmarExtremo.set(null)">
          <div class="apex-card mv-modal-card" (click)="$event.stopPropagation()">
            <h3>Confirmar valor atípico</h3>
            <p>{{ ext.mensaje }}</p>
            <div class="mv-head-actions" style="justify-content: flex-end;">
              <button type="button" class="apex-btn" (click)="confirmarExtremo.set(null)">Revisar</button>
              <button type="button" class="apex-btn primary" (click)="ejecutarConfirmacionExtrema()">Sí, continuar</button>
            </div>
          </div>
        </div>
      }
    </div>
  `,
  styles: [`
    :host { display: block; min-height: 100dvh; background: var(--bg-app); color: var(--text-main); }
    .mv-shell, .mv-brand, .mv-body, .mv-card, .mv-fld, .mv-list, .mv-ciclo-info, .mv-ro-box, .mv-modal-card { display: flex; flex-direction: column; }
    .mv-shell { width: 100%; max-width: 960px; margin: 0 auto; padding: 0 10px 8px; box-sizing: border-box; gap: 8px; min-height: 100dvh; }
    .mv-shell > * { min-width: 0; max-width: 100%; box-sizing: border-box; }
    .mv-header, .mv-head-actions, .mv-sync-bar, .mv-card-head, .mv-qr-row, .mv-ciclo-top, .mv-sub-hist, .mv-chips, .mv-order { display: flex; flex-wrap: wrap; }
    .mv-header, .mv-sync-bar, .mv-tabs, .mv-card-head, .mv-mipe-filters, .mv-ciclo-card { flex-shrink: 0; }
    .mv-header, .mv-sync-bar, .mv-card-head, .mv-ciclo-top, .mv-order { align-items: center; justify-content: space-between; }
    .mv-tabs button, .mv-pill, .mv-chip, .mv-ro-box, .mv-order { border: 1px solid var(--border-subtle); }
    .mv-tabs button, .mv-video, .mv-qr-row input, .mv-fld input, .mv-fld select, .mv-ro-box, .mv-order { border-radius: 8px; }
    .mv-tabs button, .mv-submit { font-weight: 700; }
    .mv-sync-bar, .mv-mipe-filters select, .mv-mipe-filters input, .mv-ro-box, .mv-fld, .mv-order small { font-size: 12px; }
    .mv-video, .mv-qr-row input, .mv-fld input, .mv-fld select, .mv-mipe-filters select, .mv-mipe-filters input, .mv-pill, .mv-chip, .mv-ro-box { background: var(--bg-subtle); }
    .mv-header { gap: 8px; padding: max(10px, env(safe-area-inset-top)) 12px 10px; margin: 0 -10px; background: var(--bg-card); border-bottom: 1px solid var(--border-subtle); }
    .mv-brand-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .mv-brand { gap: 2px; min-width: 0; strong { font-size: 14.5px; } }
    .mv-sub { font-size: 11px; color: var(--text-muted); }
    .mv-head-actions, .mv-qr-row { align-items: center; gap: 6px; }
    .mv-sync-bar { gap: 10px; padding: 10px 12px; }
    .mv-tabs { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
    .mv-tabs.cols-1 { grid-template-columns: 1fr; }
    .mv-tabs.cols-2, .mv-form-grid, .mv-mipe-filters, .mv-ciclo-actions { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .mv-tabs.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .mv-tabs button { background: var(--bg-card); color: var(--text-muted); padding: 8px 6px; font-size: 11.5px; cursor: pointer; min-width: 0; line-height: 1.2; text-align: center; }
    .mv-tabs button.active { background: var(--btn-primary-bg, var(--tp-brand-primary)); color: var(--btn-primary-fg, #fff); border-color: var(--btn-primary-border, var(--tp-brand-primary)); }
    .mv-body { flex: 1 1 auto; min-height: 0; gap: 8px; }
    .mv-card { gap: 10px; padding: 12px; flex: 1 1 auto; min-height: 0; }
    .mv-card.mv-card-fixed { overflow: hidden; }
    .mv-card-head { gap: 8px; h3 { margin: 0; font-size: 14px; } }
    .mv-qr-row input { flex: 1 1 140px; font-size: 12.5px; }
    .mv-video { max-height: 220px; object-fit: cover; }
    .mv-form-grid, .mv-ciclo-card { gap: 10px; }
    .mv-span2, .mv-qr-inline, .mv-mipe-filters input[type="text"] { grid-column: 1 / -1; }
    .mv-fld { gap: 4px; min-width: 0; color: var(--text-secondary); input, select { font-size: 13px; } }
    .mv-qr-row input, .mv-fld input, .mv-fld select, .mv-mipe-filters select, .mv-mipe-filters input { width: 100%; min-width: 0; box-sizing: border-box; border: 1px solid var(--border-strong); color: var(--text-primary); }
    .mv-qr-row input, .mv-fld input, .mv-fld select { height: 38px; padding: 0 10px; }
    .mv-submit { height: 42px; font-size: 13.5px; width: 100%; }
    .mv-mipe-filters { gap: 6px; select, input { height: 34px; padding: 0 8px; border-radius: 7px; } }
    .mv-list { flex: 1 1 0%; min-height: 0; overflow-y: auto; gap: 6px; }
    .mv-ciclo-info { gap: 2px; }
    .mv-ciclo-top { gap: 6px; strong { font-size: 14.5px; line-height: 1.2; } }
    .mv-btn-danger { color: var(--tp-state-crit, #dc2626); border-color: color-mix(in srgb, var(--tp-state-crit, #dc2626) 40%, transparent); }
    .mv-add-row { justify-content: flex-end; }
    .mv-sub-hist { gap: 6px; align-items: center; font-size: 11.5px; padding-top: 6px; }
    .mv-pill, .mv-chip { padding: 2px 7px; border-radius: 999px; font-size: 11px; color: var(--text-primary); }
    .mv-chips { gap: 5px; }
    .mv-chip { cursor: pointer; }
    .mv-ro-box { gap: 2px; padding: 9px 10px; small { color: var(--text-muted); } }
    .mv-modal-bg { display: grid; place-items: center; position: fixed; inset: 0; z-index: 120; background: var(--modal-backdrop, rgba(0,0,0,.45)); padding: 16px; }
    .mv-warn-txt { color: var(--tp-state-warn, #d97706); font-weight: 600; }
    .mv-modal-card { width: min(420px, 94vw); gap: 10px; padding: 16px; h3, p { margin: 0; } p { font-size: 12.5px; color: var(--text-secondary); } }
    .mv-order { gap: 5px; padding: 7px 10px; background: var(--bg-surface); p { margin: 1px 0; font-size: 11.5px; color: var(--text-muted); } small { color: var(--text-secondary); } }
    .mv-ciclo-card { flex-direction: column; align-items: stretch; min-height: 102px; scroll-snap-align: start; }
    .mv-ciclo-actions { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
    @media (min-width: 720px) { .mv-form-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
    @media (min-width: 900px) { .mv-ciclo-card { flex-direction: row; align-items: center; justify-content: space-between; min-height: 0; } .mv-ciclo-info { flex: 1 1 auto; min-width: 0; } .mv-ciclo-actions { display: flex; flex-wrap: wrap; flex-shrink: 0; justify-content: flex-end; } }
    @media (max-width: 460px) { .mv-tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
    @media (max-width: 360px) { .mv-form-grid { grid-template-columns: 1fr; } }
  `],
})
export class MovilCampoComponent implements OnInit, OnDestroy {
  readonly api = inject(SopApiService);
  readonly auth = inject(AuthService);
  readonly offlineQueue = inject(OfflineCampoQueueService);
  private readonly toast = inject(ToastService);
  private readonly scanner = inject(BarcodeScannerService);
  private readonly destroyRef = inject(DestroyRef);

  @ViewChild('camVideo') camVideo?: ElementRef<HTMLVideoElement>;
  @ViewChild('pilotoCarousel') pilotoCarousel?: ElementRef<HTMLElement>;
  private qrStream: MediaStream | null = null;
  private qrTimer: any = null;

  readonly Math = Math;
  readonly fmtInt = fmtInt;
  readonly allowedTabs = computed(() => {
    const all: Array<{ id: 'piloto' | 'mipe' | 'poscosecha' | 'alerta'; label: string; mod: string }> = [
      { id: 'piloto', label: 'Camas Piloto', mod: 'App Móvil: Camas Piloto' },
      { id: 'mipe', label: 'Órdenes MIPE', mod: 'App Móvil: Órdenes MIPE' },
      { id: 'poscosecha', label: 'Poscosecha WF', mod: 'App Móvil: Poscosecha WF' },
      { id: 'alerta', label: 'Alerta Fito', mod: 'App Móvil: Alerta Fito' },
    ];
    return all.filter(t => this.auth.hasMovilTab(t.mod));
  });
  readonly tab = signal<'piloto' | 'mipe' | 'poscosecha' | 'alerta'>('piloto');
  readonly saving = signal(false);
  readonly scanningMode = signal<'qr' | 'barcode' | null>(null);
  readonly bloques = signal<string[]>(['01']);
  readonly variedades = signal<string[]>([]);
  readonly productos = signal<string[]>(['Pompón']);
  readonly causales = signal<string[]>([]);
  readonly ciclosPiloto = signal<any[]>([]);
  readonly pilotoVista = signal<'lista' | 'crear' | 'editar' | 'cortes' | 'perdidas'>('lista');
  readonly pilotoFiltroTexto = signal('');
  readonly pilotoFiltroEstado = signal<'Activo' | 'Terminado' | 'Todos'>('Activo');
  readonly pilotoFiltroOrigen = signal<'PLANO_OFICIAL' | ''>('PLANO_OFICIAL');
  readonly cicloActivo = signal<any | null>(null);
  readonly confirmarAccion = signal<{ tipo: 'finalizar' | 'eliminar'; ciclo: any } | null>(null);
  readonly confirmarExtremo = signal<{ mensaje: string; accion: () => void } | null>(null);
  readonly desbotoneModal = signal<any | null>(null);
  desbotoneForm = { fecha_desbotone: new Date().toISOString().slice(0, 10), observaciones: '' };
  readonly colConteosCama = signal<{ valdes: number; ramos: number; tallos: number; subtotal: number }[]>([]);
  readonly borradoresCorte = signal<Record<number, { numero_corte: number; fecha_registro?: string; conteos: { valdes: number; ramos: number; tallos: number; subtotal: number }[] }>>(this.readBorradores());
  readonly ordenesProgramadas = signal<any[]>([]);

  readonly activeTabTitle = computed(() => {
    const t = this.tab();
    if (t === 'piloto') return 'Camas piloto';
    if (t === 'mipe') return 'Órdenes MIPE';
    if (t === 'poscosecha') return 'Poscosecha WF';
    return 'Alerta Fito';
  });
  readonly fechaContexto = this.computeFechaContexto();
  readonly sedeNombreCompleto = computed(() => {
    const cod = this.api.sedeId();
    const found = this.api.sedesDisponibles().find((s) => s.codigo === cod)?.nombre;
    if (found) {
      try { localStorage.setItem(`mv_sede_name_${cod}`, found); } catch {}
      return `${found} (${cod})`;
    }
    try {
      const cached = localStorage.getItem(`mv_sede_name_${cod}`);
      if (cached) return `${cached} (${cod})`;
    } catch {}
    return cod;
  });
  readonly pilotoPage = signal(0);
  readonly salirBloqueado = computed(() => !this.offlineQueue.online() || this.offlineQueue.pendingCount() > 0);
  readonly ciclosPilotoFiltrados = computed(() => {
    const q = this.pilotoFiltroTexto().trim().toLowerCase();
    return this.ciclosPiloto().filter((c) => {
      if (!q) return true;
      return `${c.bloque} ${c.cama} ${c.variedad} ${c.lado}`.toLowerCase().includes(q);
    });
  });
  readonly ciclosPaginas6 = computed(() => {
    const list = this.ciclosPilotoFiltrados();
    const pages: any[][] = [];
    for (let i = 0; i < list.length; i += 6) {
      pages.push(list.slice(i, i + 6));
    }
    return pages;
  });

  onCarouselScroll(ev: Event): void {
    const el = ev.target as HTMLElement | null;
    if (!el || !el.clientWidth) return;
    const idx = Math.round(el.scrollLeft / el.clientWidth);
    if (idx !== this.pilotoPage()) this.pilotoPage.set(idx);
  }

  irAPaginaPiloto(idx: number): void {
    this.pilotoPage.set(idx);
    const el = this.pilotoCarousel?.nativeElement;
    if (el) el.scrollTo({ left: idx * el.clientWidth, behavior: 'smooth' });
  }
  readonly pilotoRangoLabel = computed(() => {
    const tot = this.ciclosPilotoFiltrados().length;
    if (!tot) return '0 de 0';
    const page = Math.min(this.pilotoPage(), Math.max(0, Math.ceil(tot / 6) - 1));
    const a = page * 6 + 1;
    const b = Math.min(tot, a + 5);
    return `${a}–${b} de ${tot}`;
  });

  readonly cortesDisponibles = computed(() => {
    const ca = this.cicloActivo();
    const usados = new Set<number>((ca?.cortes || []).map((ct: any) => Number(ct.numero_corte)));
    const out: number[] = [];
    for (let i = 1; i <= 15; i++) {
      if (!usados.has(i)) out.push(i);
    }
    return out;
  });

  readonly totalConteos = computed(() =>
    this.colConteosCama().reduce((acc, r) => acc + Number(r.subtotal || 0), 0),
  );

  cicloForm = {
    id: 0,
    producto: 'Pompón',
    bloque: '01',
    cama: 1,
    lado: 'A',
    variedad: '',
    fecha_siembra: new Date().toISOString().slice(0, 10),
    numero_plantas: 1000,
    densidad_siembra: 87,
    fecha_desbotone: '',
    fecha_inicio_produccion: '',
    origen_captura: 'MOVIL_PILOTO',
    observaciones: '',
  };
  readonly novedadesRapidas = ['Variedad no coincide', 'Fecha siembra no coincide', 'Plantas incompletas / resiembra', 'Otra novedad'];

  readonly hoyIso = new Date().toISOString().slice(0, 10);
  densidadEditadaManual = false;
  corteNumero = 1;
  corteFecha = this.hoyIso;
  conteoInput = { valdes: 1, ramos: 10, tallos: 10 };
  perdidaForm = { causal: '', cantidad: 10 };
  readonly mipeFiltroBloque = signal('');
  readonly mipeFiltroFecha = signal('');
  readonly mipeFiltroTexto = signal('');

  readonly mipeBloquesDisponibles = computed(() => {
    const set = new Set<string>();
    for (const o of this.ordenesProgramadas()) {
      const b = String(o?.bloque || '').trim();
      if (b) set.add(b);
    }
    return Array.from(set).sort();
  });

  readonly ordenesMipeFiltradas = computed(() => {
    const b = this.mipeFiltroBloque().trim().toLowerCase();
    const f = this.mipeFiltroFecha().trim();
    const q = this.mipeFiltroTexto().trim().toLowerCase();
    return this.ordenesProgramadas().filter((o) => {
      if (b && String(o?.bloque || '').trim().toLowerCase() !== b) return false;
      if (f && String(o?.fecha_programada || '').trim() !== f) return false;
      if (q) {
        const hay = [
          o?.bloque,
          this.tituloOrdenMipe(o),
          o?.objetivo_plaga,
          o?.fecha_programada,
          o?.frac_irac,
        ].map((v) => String(v || '').toLowerCase()).join(' ');
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  });

  tituloOrdenMipe(o: any): string {
    const candidates = [
      o?.producto_ingrediente,
      o?.producto,
      o?.nombre_comercial,
      o?.ingrediente_activo,
    ];
    for (const c of candidates) {
      const txt = String(c || '').trim();
      if (txt && txt.toUpperCase() !== 'DESCONOCIDO') return txt;
    }
    const obj = String(o?.objetivo_plaga || '').trim();
    if (obj && obj.toUpperCase() !== 'DESCONOCIDO') return `Control ${obj}`;
    return o?.mezcla_id ? `Mezcla #${o.mezcla_id}` : 'Aplicación MIPE';
  }

  plagaOrdenMipe(o: any): string {
    const txt = String(o?.objetivo_plaga || '').trim();
    if (!txt || txt.toUpperCase() === 'DESCONOCIDO') return 'Preventivo / General';
    return txt;
  }

  fracOrdenMipe(o: any): string {
    const txt = String(o?.frac_irac || '').trim();
    if (!txt || txt.toUpperCase() === 'DESCONOCIDO') return '—';
    return txt;
  }

  limpiarFiltrosMipe(): void {
    this.mipeFiltroBloque.set('');
    this.mipeFiltroFecha.set('');
    this.mipeFiltroTexto.set('');
  }

  qrInput = '';
  barcodeInput = '';

  pilotoForm = {
    tipo: 'PILOTO_CORTE',
    fecha: new Date().toISOString().slice(0, 10),
    bloque: '01',
    nave: '01',
    lado: 'A',
    cama: '',
    variedad: '',
    tallos_cosechados: 0,
    tallos_descarte: 0,
  };

  posForm = {
    fecha: new Date().toISOString().slice(0, 10),
    bloque: '01',
    variedad: '',
    tallos_recepcion: 0,
    tallos_exportables: 0,
  };

  alertaForm = {
    fecha: new Date().toISOString().slice(0, 10),
    bloque: '01',
    cama: '',
    pct_trips: 0,
    pct_rb: 0,
    pct_bot: 0,
    observaciones: '',
  };

  constructor() {
    effect(() => {
      if (this.offlineQueue.online() && this.offlineQueue.pendingCount() > 0) {
        this.sincronizarPendientes();
      }
    });
    effect(() => {
      if (this.offlineQueue.lastSyncedAt() > 0 && this.offlineQueue.online()) {
        this.cargarCiclosPiloto();
        this.cargarMipe();
      }
    });
  }

  ngOnInit(): void {
    this.offlineQueue.startReachabilityMonitor();
    if (!this.api.sedesDisponibles().length && this.offlineQueue.online()) {
      this.api.cargarSedes();
    }
    const cached = this.offlineQueue.readCatalogCache();
    if (cached.bloques.length) this.bloques.set(cached.bloques);
    if (cached.variedades.length) this.variedades.set(cached.variedades);
    if (cached.ordenesMipe.length) this.ordenesProgramadas.set(cached.ordenesMipe);
    if (cached.pilotoCiclos?.length) this.ciclosPiloto.set(cached.pilotoCiclos);
    if (cached.causales?.length) this.causales.set(cached.causales);
    if (cached.productos?.length) this.productos.set(cached.productos);
    const first = this.allowedTabs()[0]?.id;
    if (first) {
      this.tab.set(first);
      if (first === 'mipe') this.cargarMipe();
      if (first === 'piloto') this.cargarCiclosPiloto();
    }
    this.cargarCatalogos();
  }

  cargarCatalogos(): void {
    if (!this.offlineQueue.online()) return;
    this.api.getCampoCapturaMovil().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        if (r?.bloques?.length) {
          this.bloques.set(r.bloques);
          this.pilotoForm.bloque = r.bloques[0];
          this.posForm.bloque = r.bloques[0];
          this.alertaForm.bloque = r.bloques[0];
        }
        if (r?.variedades?.length) this.variedades.set(r.variedades);
        if (r?.causales?.length) {
          this.causales.set(r.causales);
          if (!this.perdidaForm.causal) this.perdidaForm.causal = r.causales[0];
        }
        this.offlineQueue.saveCatalogCache({
          bloques: r?.bloques || this.bloques(),
          variedades: r?.variedades || this.variedades(),
          causales: r?.causales || this.causales(),
        });
      },
      error: () => {},
    });
    this.cargarCiclosPiloto();
  }

  cargarCiclosPiloto(): void {
    if (!this.offlineQueue.online()) return;
    this.api.getPilotoCiclos(this.pilotoFiltroEstado(), '', this.pilotoFiltroOrigen()).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        if (r?.ciclos) {
          this.ciclosPiloto.set(r.ciclos);
          if (this.cicloActivo()) {
            const updated = r.ciclos.find((x: any) => x.id === this.cicloActivo().id);
            if (updated) this.cicloActivo.set(updated);
          }
        }
        if (r?.productos?.length) this.productos.set(r.productos);
        if (r?.causales?.length) {
          this.causales.set(r.causales);
          if (!this.perdidaForm.causal) this.perdidaForm.causal = r.causales[0];
        }
        this.offlineQueue.saveCatalogCache({
          pilotoCiclos: r?.ciclos || this.ciclosPiloto(),
          productos: r?.productos || this.productos(),
          causales: r?.causales || this.causales(),
        });
      },
      error: () => {},
    });
  }

  onPilotoSearchOrQr(val: string): void {
    this.pilotoFiltroTexto.set(val);
    this.pilotoPage.set(0);
    const t = (val || '').trim();
    if (t.includes('://cama?') || (t.includes('|') && t.split('|').length >= 2)) {
      this.aplicarQr(t);
      this.pilotoFiltroTexto.set('');
    }
  }

  cambiarOrigenPiloto(orig: 'PLANO_OFICIAL' | ''): void {
    this.pilotoFiltroOrigen.set(orig);
    this.cargarCiclosPiloto();
  }

  cambiarEstadoPiloto(est: 'Activo' | 'Terminado' | 'Todos'): void {
    this.pilotoFiltroEstado.set(est);
    this.cargarCiclosPiloto();
  }

  abrirCrearCiclo(): void {
    this.densidadEditadaManual = false;
    this.cicloForm = {
      id: 0,
      producto: this.productos()[0] || 'Pompón',
      bloque: this.bloques()[0] || '01',
      cama: 1,
      lado: 'A',
      variedad: '',
      fecha_siembra: new Date().toISOString().slice(0, 10),
      numero_plantas: 1000,
      densidad_siembra: 87,
      fecha_desbotone: '',
      fecha_inicio_produccion: '',
      origen_captura: 'MOVIL_PILOTO',
      observaciones: '',
    };
    this.pilotoVista.set('crear');
  }

  abrirEditarCiclo(c: any): void {
    this.densidadEditadaManual = false;
    this.cicloForm = {
      id: c.id,
      producto: this.productos()[0] || 'Pompón',
      bloque: c.bloque,
      cama: Number(c.cama) || 1,
      lado: c.lado || 'A',
      variedad: c.variedad || '',
      fecha_siembra: c.fecha_siembra || new Date().toISOString().slice(0, 10),
      numero_plantas: Number(c.numero_plantas) || 1000,
      densidad_siembra: Number(c.densidad_siembra) || 87,
      fecha_desbotone: c.fecha_desbotone || '',
      fecha_inicio_produccion: c.fecha_inicio_produccion || '',
      origen_captura: c.origen_captura || 'MOVIL_PILOTO',
      observaciones: c.observaciones || '',
    };
    this.pilotoVista.set('editar');
  }

  esAdminOPlanner(): boolean {
    const rol = (this.auth.user()?.rol || '').toLowerCase().trim();
    return ['super admin', 'superadmin', 'super administrador', 'planner', 'planeador', 'admin', 'administrador', 'administrator', 'root'].includes(rol);
  }

  puedeEditarCicloCard(c: any): boolean {
    return c?.origen_captura !== 'PLANO_OFICIAL' || this.esAdminOPlanner();
  }

  puedeEditarMaestroPiloto(): boolean {
    if (this.pilotoVista() === 'crear') return true;
    if (this.cicloForm.origen_captura !== 'PLANO_OFICIAL') return true;
    return this.esAdminOPlanner();
  }

  abrirDesbotone(c: any): void {
    this.desbotoneForm = {
      fecha_desbotone: c.fecha_desbotone || this.hoyIso,
      observaciones: c.observaciones || '',
    };
    this.desbotoneModal.set(c);
  }

  aplicarNovedadDesbotone(nov: string): void {
    const cur = (this.desbotoneForm.observaciones || '').trim();
    if (!cur) {
      this.desbotoneForm.observaciones = nov;
    } else if (!cur.includes(nov)) {
      this.desbotoneForm.observaciones = `${cur} · ${nov}`;
    }
  }

  guardarDesbotone(): void {
    const dc = this.desbotoneModal();
    const fd = (this.desbotoneForm.fecha_desbotone || '').trim();
    if (!dc || !fd) {
      this.toast.error('Selecciona la Fecha de Desbotone.');
      return;
    }
    if (dc.fecha_siembra && fd < dc.fecha_siembra) {
      this.toast.error('La fecha de desbotone no puede ser anterior a la fecha de siembra.');
      return;
    }
    if (fd > this.hoyIso) {
      this.toast.error('La fecha de desbotone no puede ser futura.');
      return;
    }
    const payload = { ciclo_id: dc.id, id: dc.id, fecha_desbotone: fd, observaciones: this.desbotoneForm.observaciones };
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue(payload, 'piloto_ciclo_editar');
      this.applyOptimisticMutation('piloto_ciclo_editar', payload);
      this.desbotoneModal.set(null);
      this.toast.success('Sin red: desbotone encolado offline.');
      return;
    }
    this.saving.set(true);
    this.api.editarPilotoCiclo(dc.id, payload).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.desbotoneModal.set(null);
        this.toast.success('Desbotone registrado');
        this.cargarCiclosPiloto();
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
          this.offlineQueue.enqueue(payload, 'piloto_ciclo_editar');
          this.applyOptimisticMutation('piloto_ciclo_editar', payload);
          this.desbotoneModal.set(null);
          this.toast.success('Servidor inalcanzable: desbotone guardado offline para sincronizar.');
          return;
        }
        this.toast.error(err?.error?.detail || 'No se pudo guardar el desbotone');
      },
    });
  }

  onPlantasChange(): void {
    if (this.densidadEditadaManual) return;
    const pl = Number(this.cicloForm.numero_plantas || 0);
    if (pl > 0) {
      this.cicloForm.densidad_siembra = Math.round((pl / 36.0) * 10) / 10;
    }
  }

  aplicarNovedadRapida(nov: string): void {
    const cur = (this.cicloForm.observaciones || '').trim();
    if (!cur) {
      this.cicloForm.observaciones = nov;
    } else if (!cur.includes(nov)) {
      this.cicloForm.observaciones = `${cur} · ${nov}`;
    }
  }

  private readBorradores(): Record<number, { numero_corte: number; fecha_registro?: string; conteos: { valdes: number; ramos: number; tallos: number; subtotal: number }[] }> {
    try {
      const raw = localStorage.getItem('terraplan_piloto_borradores_corte');
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  }

  private saveBorrador(cicloId: number, numeroCorte: number, conteos: { valdes: number; ramos: number; tallos: number; subtotal: number }[], fechaRegistro?: string): void {
    const next = { ...this.borradoresCorte() };
    if (!conteos.length) {
      delete next[cicloId];
    } else {
      next[cicloId] = { numero_corte: numeroCorte, fecha_registro: fechaRegistro || this.corteFecha || this.hoyIso, conteos };
    }
    this.borradoresCorte.set(next);
    try {
      localStorage.setItem('terraplan_piloto_borradores_corte', JSON.stringify(next));
    } catch {}
  }

  onCorteFechaChange(): void {
    const ca = this.cicloActivo();
    if (ca && this.colConteosCama().length) {
      this.saveBorrador(ca.id, Number(this.corteNumero), this.colConteosCama(), this.corteFecha);
    }
  }

  borradorResumen(cicloId: number): { numero_corte: number; total: number } | null {
    const b = this.borradoresCorte()[cicloId];
    if (!b || !b.conteos?.length) return null;
    const total = b.conteos.reduce((acc, r) => acc + Number(r.subtotal || 0), 0);
    return { numero_corte: b.numero_corte, total };
  }

  ejecutarConfirmacionExtrema(): void {
    const ext = this.confirmarExtremo();
    this.confirmarExtremo.set(null);
    if (ext) ext.accion();
  }

  intentarSalir(): void {
    if (this.salirBloqueado()) {
      this.toast.error('Sincroniza tus capturas con internet antes de salir para no quedar bloqueado en campo');
      return;
    }
    this.auth.logout();
  }

  abrirCortesCiclo(c: any): void {
    if (!c?.fecha_desbotone) {
      this.toast.error('Registra primero el Desbotone para habilitar Cortes.');
      return;
    }
    this.cicloActivo.set(c);
    const saved = this.borradoresCorte()[c.id];
    const disp = this.cortesDisponibles();
    if (saved && saved.conteos?.length) {
      this.colConteosCama.set([...saved.conteos]);
      this.corteNumero = disp.includes(saved.numero_corte) ? saved.numero_corte : (disp[0] || saved.numero_corte || 1);
      this.corteFecha = saved.fecha_registro || this.hoyIso;
    } else {
      this.colConteosCama.set([]);
      this.corteNumero = disp[0] || 1;
      this.corteFecha = this.hoyIso;
    }
    this.pilotoVista.set('cortes');
  }

  abrirPerdidasCiclo(c: any): void {
    this.cicloActivo.set(c);
    if (!this.perdidaForm.causal && this.causales().length) {
      this.perdidaForm.causal = this.causales()[0];
    }
    this.perdidaForm.cantidad = 0;
    this.pilotoVista.set('perdidas');
  }

  guardarCicloPiloto(): void {
    if (!this.cicloForm.variedad.trim() || !this.cicloForm.cama || !this.cicloForm.numero_plantas) {
      this.toast.error('Completa Bloque, Cama, Variedad y Plantas');
      return;
    }
    const fs = this.cicloForm.fecha_siembra;
    const fd = this.cicloForm.fecha_desbotone;
    const fi = this.cicloForm.fecha_inicio_produccion;
    if (fd && fs && fd < fs) {
      this.toast.error('La fecha de desbotone no puede ser anterior a la fecha de siembra.');
      return;
    }
    if (fi && fs && fi < fs) {
      this.toast.error('La fecha de inicio de producción no puede ser anterior a la fecha de siembra.');
      return;
    }
    if (fi && fd && fi < fd) {
      this.toast.error('La fecha de inicio de producción no puede ser anterior a la fecha de desbotone.');
      return;
    }
    const isCreate = this.pilotoVista() === 'crear';
    const payload: Record<string, any> = { ...this.cicloForm };
    if (!this.offlineQueue.online()) {
      if (isCreate) {
        const localId = -Date.now();
        const createPayload = { ...payload, local_ciclo_id: localId };
        this.offlineQueue.enqueue(createPayload, 'piloto_ciclo_crear');
        this.applyOptimisticMutation('piloto_ciclo_crear', createPayload);
      } else {
        const editPayload = { ...payload, ciclo_id: this.cicloForm.id };
        this.offlineQueue.enqueue(editPayload, 'piloto_ciclo_editar');
        this.applyOptimisticMutation('piloto_ciclo_editar', editPayload);
      }
      this.toast.success('Sin red: ciclo piloto encolado offline.');
      this.pilotoVista.set('lista');
      return;
    }
    this.saving.set(true);
    const req$ = isCreate
      ? this.api.crearPilotoCiclo(payload)
      : this.api.editarPilotoCiclo(this.cicloForm.id, payload);
    req$.pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success(isCreate ? 'Ciclo piloto creado' : 'Ciclo piloto actualizado');
        this.pilotoVista.set('lista');
        this.cargarCiclosPiloto();
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
          if (isCreate) {
            const localId = -Date.now();
            const createPayload = { ...payload, local_ciclo_id: localId };
            this.offlineQueue.enqueue(createPayload, 'piloto_ciclo_crear');
            this.applyOptimisticMutation('piloto_ciclo_crear', createPayload);
          } else {
            const editPayload = { ...payload, ciclo_id: this.cicloForm.id };
            this.offlineQueue.enqueue(editPayload, 'piloto_ciclo_editar');
            this.applyOptimisticMutation('piloto_ciclo_editar', editPayload);
          }
          this.pilotoVista.set('lista');
          this.toast.success('Servidor inalcanzable: ciclo guardado offline para sincronizar.');
          return;
        }
        this.toast.error(err?.error?.detail || 'No se pudo guardar el ciclo');
      },
    });
  }

  ejecutarConfirmacionCiclo(): void {
    const conf = this.confirmarAccion();
    if (!conf) return;
    const id = Number(conf.ciclo.id);
    if (conf.tipo === 'finalizar' && !this.offlineQueue.online()) {
      this.offlineQueue.enqueue({ ciclo_id: id }, 'piloto_ciclo_finalizar');
      this.applyOptimisticMutation('piloto_ciclo_finalizar', { ciclo_id: id });
      this.confirmarAccion.set(null);
      this.toast.success('Sin red: finalización encolada offline.');
      return;
    }
    this.saving.set(true);
    const req$ = conf.tipo === 'finalizar'
      ? this.api.finalizarPilotoCiclo(id)
      : this.api.eliminarPilotoCiclo(id);
    req$.pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.confirmarAccion.set(null);
        this.toast.success(conf.tipo === 'finalizar' ? 'Ciclo finalizado e integrado a curvas' : 'Ciclo eliminado en cascada');
        this.cargarCiclosPiloto();
      },
      error: (err) => {
        this.saving.set(false);
        if (conf.tipo === 'finalizar' && this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
          this.offlineQueue.enqueue({ ciclo_id: id }, 'piloto_ciclo_finalizar');
          this.applyOptimisticMutation('piloto_ciclo_finalizar', { ciclo_id: id });
          this.confirmarAccion.set(null);
          this.toast.success('Servidor inalcanzable: cierre guardado offline para sincronizar.');
          return;
        }
        this.toast.error(err?.error?.detail || 'Error al procesar acción');
      },
    });
  }

  agregarConteoCorte(): void {
    const v = Number(this.conteoInput.valdes);
    const r = Number(this.conteoInput.ramos);
    const t = Number(this.conteoInput.tallos);
    if (!Number.isInteger(v) || !Number.isInteger(r) || !Number.isInteger(t) || v <= 0 || r <= 0 || t <= 0) {
      this.toast.error('Baldes, ramos y tallos deben ser enteros positivos (> 0)');
      return;
    }
    const addRow = () => {
      const next = [...this.colConteosCama(), { valdes: v, ramos: r, tallos: t, subtotal: v * r * t }];
      this.colConteosCama.set(next);
      const ca = this.cicloActivo();
      if (ca) this.saveBorrador(ca.id, Number(this.corteNumero), next);
    };
    if (v > 50 || r > 50 || t > 100) {
      this.confirmarExtremo.set({
        mensaje: `Conteo inusual (${v} baldes × ${r} ramos × ${t} tallos = ${this.fmtInt(v * r * t)} tallos). ¿Confirmas que es correcto?`,
        accion: addRow,
      });
      return;
    }
    addRow();
  }

  quitarConteoCorte(idx: number): void {
    const next = this.colConteosCama().filter((_, i) => i !== idx);
    this.colConteosCama.set(next);
    const ca = this.cicloActivo();
    if (ca) this.saveBorrador(ca.id, Number(this.corteNumero), next);
  }

  guardarCorteCiclo(confirmado = false): void {
    const ca = this.cicloActivo();
    if (!ca || this.totalConteos() <= 0) return;
    const fCorte = (this.corteFecha || '').trim();
    if (!fCorte) {
      this.toast.error('Selecciona la Fecha del Corte.');
      return;
    }
    if (ca.fecha_siembra && fCorte < ca.fecha_siembra) {
      this.toast.error('La fecha del corte no puede ser anterior a la fecha de siembra.');
      return;
    }
    if (fCorte > this.hoyIso) {
      this.toast.error('La fecha del corte no puede ser futura.');
      return;
    }
    const plantas = Number(ca.numero_plantas || 0);
    if (!confirmado && plantas > 0 && this.totalConteos() > 2 * plantas) {
      this.confirmarExtremo.set({
        mensaje: `El corte (${this.fmtInt(this.totalConteos())} tallos) supera 2× las plantas de la cama (${this.fmtInt(plantas)}). ¿Deseas guardarlo?`,
        accion: () => this.guardarCorteCiclo(true),
      });
      return;
    }
    const payload = {
      ciclo_id: ca.id,
      numero_corte: Number(this.corteNumero),
      fecha_registro: fCorte,
      conteos: this.colConteosCama(),
      total_corte: this.totalConteos(),
    };
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue(payload, 'piloto_corte');
      this.applyOptimisticMutation('piloto_corte', payload);
      this.colConteosCama.set([]);
      this.saveBorrador(ca.id, Number(this.corteNumero), []);
      this.corteNumero = this.cortesDisponibles()[0] || 1;
      this.toast.success('Sin red: corte encolado offline.');
      this.pilotoVista.set('lista');
      return;
    }
    this.saving.set(true);
    this.api.registrarPilotoCorte(ca.id, payload).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.saving.set(false);
        this.colConteosCama.set([]);
        this.saveBorrador(ca.id, Number(this.corteNumero), []);
        if (r?.ciclo) this.cicloActivo.set(r.ciclo);
        this.toast.success(`Corte ${this.corteNumero} guardado`);
        const disp = this.cortesDisponibles();
        this.corteNumero = disp[0] || 1;
        this.cargarCiclosPiloto();
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
          this.offlineQueue.enqueue(payload, 'piloto_corte');
          this.applyOptimisticMutation('piloto_corte', payload);
          this.colConteosCama.set([]);
          this.saveBorrador(ca.id, Number(this.corteNumero), []);
          this.corteNumero = this.cortesDisponibles()[0] || 1;
          this.pilotoVista.set('lista');
          this.toast.success('Servidor inalcanzable: corte guardado offline para sincronizar.');
          return;
        }
        this.toast.error(err?.error?.detail || 'No se pudo guardar el corte');
      },
    });
  }

  guardarPerdidaCiclo(confirmado = false): void {
    const ca = this.cicloActivo();
    const cant = Number(this.perdidaForm.cantidad);
    if (!ca || !this.perdidaForm.causal || !Number.isInteger(cant) || cant <= 0) {
      this.toast.error('Selecciona causa y cantidad entera positiva (> 0)');
      return;
    }
    const plantas = Number(ca.numero_plantas || 0);
    if (!confirmado && plantas > 0 && cant > plantas) {
      this.confirmarExtremo.set({
        mensaje: `La pérdida (${this.fmtInt(cant)} tallos) supera las plantas de la cama (${this.fmtInt(plantas)}). ¿Confirmas?`,
        accion: () => this.guardarPerdidaCiclo(true),
      });
      return;
    }
    const payload = {
      ciclo_id: ca.id,
      causal: this.perdidaForm.causal,
      cantidad: cant,
    };
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue(payload, 'piloto_perdida');
      this.applyOptimisticMutation('piloto_perdida', payload);
      this.perdidaForm.cantidad = 0;
      this.toast.success('Sin red: pérdida encolada offline.');
      return;
    }
    this.saving.set(true);
    this.api.registrarPilotoPerdida(ca.id, payload).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.saving.set(false);
        if (r?.ciclo) this.cicloActivo.set(r.ciclo);
        this.perdidaForm.cantidad = 0;
        this.toast.success('Pérdida registrada');
        this.cargarCiclosPiloto();
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
          this.offlineQueue.enqueue(payload, 'piloto_perdida');
          this.applyOptimisticMutation('piloto_perdida', payload);
          this.perdidaForm.cantidad = 0;
          this.toast.success('Servidor inalcanzable: pérdida guardada offline para sincronizar.');
          return;
        }
        this.toast.error(err?.error?.detail || 'No se pudo registrar pérdida');
      },
    });
  }

  eliminarPerdidaCiclo(causal: string): void {
    const ca = this.cicloActivo();
    if (!ca) return;
    this.saving.set(true);
    this.api.eliminarPilotoPerdida(ca.id, causal).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        this.saving.set(false);
        if (r?.ciclo) this.cicloActivo.set(r.ciclo);
        this.toast.success('Pérdida eliminada');
        this.cargarCiclosPiloto();
      },
      error: () => this.saving.set(false),
    });
  }

  private computeFechaContexto(): string {
    const d = new Date();
    const days = ['Dom', 'Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb'];
    const months = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic'];
    const utc = new Date(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()));
    const dayNum = utc.getUTCDay() || 7;
    utc.setUTCDate(utc.getUTCDate() + 4 - dayNum);
    const yearStart = new Date(Date.UTC(utc.getUTCFullYear(), 0, 1));
    const wk = Math.ceil(((utc.getTime() - yearStart.getTime()) / 86400000 + 1) / 7);
    return `S${utc.getUTCFullYear()}${String(wk).padStart(2, '0')} · ${days[d.getDay()]} ${d.getDate()} ${months[d.getMonth()]}`;
  }

  seleccionarTab(t: 'piloto' | 'mipe' | 'poscosecha' | 'alerta'): void {
    if (!this.allowedTabs().some(x => x.id === t)) return;
    this.stopCamera();
    this.tab.set(t);
    if (t === 'mipe') this.cargarMipe();
  }

  cargarMipe(): void {
    if (!this.offlineQueue.online()) return;
    this.api.getCampoMipe().pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (r) => {
        const items = (r?.items || []).filter((x: any) => String(x.estado || '').toUpperCase() === 'PROGRAMADA');
        this.ordenesProgramadas.set(items);
        this.offlineQueue.saveCatalogCache({ ordenesMipe: items });
      },
      error: () => this.toast.error('Sin red: mostrando órdenes cacheadas'),
    });
  }

  marcarAplicada(id: number): void {
    const removerLocal = () => {
      const next = this.ordenesProgramadas().filter(o => o.id !== id);
      this.ordenesProgramadas.set(next);
      this.offlineQueue.saveCatalogCache({ ordenesMipe: next });
    };
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue({ id }, 'mipe_aplicada');
      removerLocal();
      this.toast.success('Sin red: orden MIPE encolada para sincronizar.');
      return;
    }
    this.saving.set(true);
    this.api.actualizarEstadoMipe(id, 'APLICADA').pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Orden MIPE marcada como APLICADA');
        this.cargarMipe();
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
        }
        this.offlineQueue.enqueue({ id }, 'mipe_aplicada');
        removerLocal();
        this.toast.success('Servidor inalcanzable: orden MIPE guardada offline para sincronizar.');
      },
    });
  }

  etapaCiclo(c: any): { label: string; status: 'optimal' | 'warning' | 'neutral' } {
    if (c?.fecha_inicio_produccion) return { label: 'En Cosecha', status: 'optimal' };
    if (c?.fecha_desbotone || c?.etapa === 'PRE_COSECHA') return { label: 'Lista para Corte', status: 'warning' };
    if (c?.etapa === 'POR_DESBOTONAR') return { label: 'Por Desbotonar', status: 'warning' };
    const fs = String(c?.fecha_siembra || '').slice(0, 10);
    if (fs) {
      const dias = Math.floor((Date.now() - new Date(fs + 'T00:00:00').getTime()) / 86400000);
      if (dias >= 70) return { label: 'Lista para Corte', status: 'warning' };
      if (dias >= 35) return { label: 'Por Desbotonar', status: 'warning' };
    }
    return { label: 'Crecimiento', status: 'neutral' };
  }

  aplicarQr(raw?: string): void {
    const txt = (raw ?? this.qrInput).trim();
    if (!txt) return;
    let parsed = this.offlineQueue.parseQrCama(txt);
    if (!parsed && txt.includes('|')) {
      const parts = txt.split('|').map(x => x.trim());
      if (parts.length >= 2) {
        parsed = {
          bloque: parts[0].replace(/^B/i, '').padStart(2, '0'),
          nave: '',
          lado: parts[2] || 'A',
          cama: parts[1].replace(/^C/i, ''),
          variedad: parts[3] || '',
        };
      }
    }
    if (!parsed) {
      this.toast.error('Formato QR inválido');
      return;
    }
    this.qrInput = '';
    if (parsed.bloque) {
      this.pilotoForm.bloque = parsed.bloque;
      this.cicloForm.bloque = parsed.bloque;
    }
    if (parsed.nave) this.pilotoForm.nave = parsed.nave;
    if (parsed.lado) {
      this.pilotoForm.lado = parsed.lado;
      this.cicloForm.lado = parsed.lado;
    }
    if (parsed.cama) {
      this.pilotoForm.cama = parsed.cama;
      this.cicloForm.cama = Number(parsed.cama) || 1;
    }
    if (parsed.variedad) {
      this.pilotoForm.variedad = parsed.variedad;
      this.cicloForm.variedad = parsed.variedad;
    }
    if (this.pilotoVista() === 'lista' && parsed.cama) {
      const match = this.ciclosPiloto().find(
        (x) => String(x.bloque) === String(parsed!.bloque) && Number(x.cama) === Number(parsed!.cama),
      );
      if (match) {
        if (match.fecha_inicio_produccion) {
          this.abrirCortesCiclo(match);
        } else {
          this.abrirEditarCiclo(match);
        }
        this.toast.success(`Cama B${match.bloque}-C${match.cama} abierta desde QR`);
        return;
      }
      this.pilotoFiltroTexto.set(`${parsed.cama}`);
    }
    this.toast.success('Cama piloto autocompletada desde QR');
  }

  aplicarBarcode(raw?: string): void {
    const txt = (raw ?? this.barcodeInput).trim();
    if (!txt) return;
    this.barcodeInput = txt;
    const parts = txt.split('|');
    if (parts.length >= 2) {
      this.posForm.bloque = parts[0].trim();
      this.posForm.variedad = parts[1].trim();
      if (parts[2]) this.posForm.tallos_recepcion = Number(parts[2]) || 0;
      if (parts[3]) this.posForm.tallos_exportables = Number(parts[3]) || 0;
      this.toast.success('Etiqueta WF cargada');
    } else {
      this.posForm.variedad = txt;
    }
  }

  async toggleCamara(mode: 'qr' | 'barcode'): Promise<void> {
    if (this.scanningMode() === mode) {
      this.stopCamera();
      return;
    }
    if (this.scanner.isNative()) {
      try {
        const code = await this.scanner.scanNative(mode);
        if (code) {
          if (mode === 'qr') this.aplicarQr(code);
          else this.aplicarBarcode(code);
        }
      } catch (err: any) {
        this.toast.error(err?.message || 'No se pudo abrir la cámara nativa.');
      }
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      this.toast.error('Cámara no disponible; ingresa el código manualmente.');
      return;
    }
    try {
      this.qrStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      this.scanningMode.set(mode);
      setTimeout(() => {
        const videoEl = this.camVideo?.nativeElement;
        if (videoEl && this.qrStream) {
          videoEl.srcObject = this.qrStream;
          this.iniciarDetector(videoEl, mode);
        }
      }, 50);
    } catch {
      this.toast.error('No se pudo acceder a la cámara.');
    }
  }

  private iniciarDetector(videoEl: HTMLVideoElement, mode: 'qr' | 'barcode'): void {
    const Detector = (window as any).BarcodeDetector;
    if (!Detector) return;
    const formats = mode === 'qr' ? ['qr_code'] : ['qr_code', 'code_128', 'ean_13'];
    const detector = new Detector({ formats });
    this.qrTimer = setInterval(async () => {
      if (!this.scanningMode() || videoEl.readyState < 2) return;
      try {
        const codes = await detector.detect(videoEl);
        if (codes?.length && codes[0]?.rawValue) {
          this.stopCamera();
          if (mode === 'qr') this.aplicarQr(codes[0].rawValue);
          else this.aplicarBarcode(codes[0].rawValue);
        }
      } catch {}
    }, 350);
  }

  private stopCamera(): void {
    clearInterval(this.qrTimer);
    this.qrTimer = null;
    if (this.qrStream) {
      this.qrStream.getTracks().forEach((t) => t.stop());
      this.qrStream = null;
    }
    this.scanningMode.set(null);
  }

  guardarPiloto(): void {
    if (!this.pilotoForm.variedad.trim()) {
      this.toast.error('La variedad es requerida');
      return;
    }
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue({ ...this.pilotoForm });
      this.toast.success('Sin conexión: captura guardada en cola offline.');
      return;
    }
    this.saving.set(true);
    this.api.registrarCapturaMovil(this.pilotoForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Captura de cama piloto registrada');
        this.pilotoForm.tallos_cosechados = 0;
        this.pilotoForm.tallos_descarte = 0;
      },
      error: () => {
        this.saving.set(false);
        this.offlineQueue.enqueue({ ...this.pilotoForm });
        this.toast.success('Error de red: captura enviada a cola offline.');
      },
    });
  }

  guardarPoscosecha(): void {
    if (!this.posForm.variedad.trim()) {
      this.toast.error('La variedad es requerida');
      return;
    }
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue({ ...this.posForm }, 'poscosecha');
      this.posForm.tallos_recepcion = 0;
      this.posForm.tallos_exportables = 0;
      this.toast.success('Sin red: recepción poscosecha encolada offline.');
      return;
    }
    this.saving.set(true);
    this.api.registrarPoscosechaDiaria(this.posForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Recepción de poscosecha registrada');
        this.posForm.tallos_recepcion = 0;
        this.posForm.tallos_exportables = 0;
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
        }
        this.offlineQueue.enqueue({ ...this.posForm }, 'poscosecha');
        this.posForm.tallos_recepcion = 0;
        this.posForm.tallos_exportables = 0;
        this.toast.success('Servidor inalcanzable: poscosecha guardada offline para sincronizar.');
      },
    });
  }

  guardarAlerta(): void {
    if (!this.offlineQueue.online()) {
      this.offlineQueue.enqueue({ ...this.alertaForm }, 'alerta');
      this.alertaForm.observaciones = '';
      this.toast.success('Sin red: alerta fitosanitaria encolada offline.');
      return;
    }
    this.saving.set(true);
    this.api.registrarMipeMonitoreo(this.alertaForm).pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: () => {
        this.saving.set(false);
        this.toast.success('Alerta enviada a Monitoreo Semanal');
        this.alertaForm.observaciones = '';
      },
      error: (err) => {
        this.saving.set(false);
        if (this.isNetworkFailure(err)) {
          this.offlineQueue.markOffline();
        }
        this.offlineQueue.enqueue({ ...this.alertaForm }, 'alerta');
        this.alertaForm.observaciones = '';
        this.toast.success('Servidor inalcanzable: alerta guardada offline para sincronizar.');
      },
    });
  }

  async sincronizarPendientes(): Promise<void> {
    const res = await this.offlineQueue.syncAll();
    if (res.synced > 0) {
      this.toast.success(`${res.synced} captura(s) sincronizadas`);
      this.cargarCiclosPiloto();
      this.cargarMipe();
    }
  }

  private applyOptimisticMutation(kind: OfflineQueueKind, payload: Record<string, any>): void {
    const list = [...this.ciclosPiloto()];
    let updatedList = list;
    const cid = Number(payload['ciclo_id'] || payload['id'] || 0);

    if (kind === 'piloto_ciclo_crear') {
      const nuevo = {
        id: Number(payload['local_ciclo_id'] || -Date.now()),
        bloque: String(payload['bloque'] || ''),
        lado: String(payload['lado'] || 'A'),
        cama: Number(payload['cama'] || 0),
        variedad: String(payload['variedad'] || ''),
        fecha_siembra: payload['fecha_siembra'] || this.hoyIso,
        numero_plantas: Number(payload['numero_plantas'] || 0),
        densidad_siembra: Number(payload['densidad_siembra'] || 87),
        fecha_desbotone: payload['fecha_desbotone'] || null,
        fecha_inicio_produccion: payload['fecha_inicio_produccion'] || null,
        observaciones: payload['observaciones'] || null,
        estado: 'Activo',
        origen_captura: 'MOVIL_APP',
        ultimo_corte: 0,
        total_cortado: 0,
        total_perdido: 0,
        cortes: [],
        perdidas: [],
        pendingSync: true,
      };
      updatedList = [nuevo, ...list];
    } else if (cid) {
      updatedList = list.map((c) => {
        if (Number(c.id) !== cid) return c;
        if (kind === 'piloto_ciclo_editar') {
          return {
            ...c,
            bloque: payload['bloque'] ?? c.bloque,
            lado: payload['lado'] ?? c.lado,
            cama: payload['cama'] !== undefined ? Number(payload['cama']) : c.cama,
            variedad: payload['variedad'] ?? c.variedad,
            fecha_siembra: payload['fecha_siembra'] ?? c.fecha_siembra,
            numero_plantas: payload['numero_plantas'] !== undefined ? Number(payload['numero_plantas']) : c.numero_plantas,
            densidad_siembra: payload['densidad_siembra'] !== undefined ? Number(payload['densidad_siembra']) : c.densidad_siembra,
            fecha_desbotone: payload['fecha_desbotone'] !== undefined ? payload['fecha_desbotone'] : c.fecha_desbotone,
            fecha_inicio_produccion: payload['fecha_inicio_produccion'] !== undefined ? payload['fecha_inicio_produccion'] : c.fecha_inicio_produccion,
            observaciones: payload['observaciones'] !== undefined ? payload['observaciones'] : c.observaciones,
            pendingSync: true,
          };
        }
        if (kind === 'piloto_ciclo_finalizar') {
          return { ...c, estado: 'Terminado', pendingSync: true };
        }
        if (kind === 'piloto_corte') {
          const numCorte = Number(payload['numero_corte'] || 0);
          const tot = Number(payload['total_corte'] || 0);
          const cortes = [...(c.cortes || [])];
          if (numCorte > 0 && !cortes.some((ct: any) => Number(ct.numero_corte) === numCorte)) {
            cortes.push({
              numero_corte: numCorte,
              tallos_comerciales: tot,
              fecha_registro: payload['fecha_registro'] || this.hoyIso,
              pendingSync: true,
            });
            cortes.sort((a: any, b: any) => Number(a.numero_corte) - Number(b.numero_corte));
          }
          return {
            ...c,
            cortes,
            ultimo_corte: Math.max(Number(c.ultimo_corte || 0), numCorte),
            total_cortado: cortes.reduce((s: number, ct: any) => s + Number(ct.tallos_comerciales || 0), 0),
            fecha_inicio_produccion:
              numCorte === 1 && !c.fecha_inicio_produccion && payload['fecha_registro']
                ? payload['fecha_registro']
                : c.fecha_inicio_produccion,
            pendingSync: true,
          };
        }
        if (kind === 'piloto_perdida') {
          const causal = String(payload['causal'] || '').trim();
          const cant = Number(payload['cantidad'] || 0);
          const perdidas = [...(c.perdidas || [])];
          const idx = perdidas.findIndex((p: any) => String(p.causal || '').trim().toLowerCase() === causal.toLowerCase());
          if (idx >= 0) {
            perdidas[idx] = {
              ...perdidas[idx],
              tallos_perdidos: Number(perdidas[idx].tallos_perdidos || 0) + cant,
              pendingSync: true,
            };
          } else if (causal) {
            perdidas.push({ causal, tallos_perdidos: cant, pendingSync: true });
          }
          return {
            ...c,
            perdidas,
            total_perdido: perdidas.reduce((s: number, p: any) => s + Number(p.tallos_perdidos || 0), 0),
            pendingSync: true,
          };
        }
        return c;
      });
    }

    this.ciclosPiloto.set(updatedList);
    if (this.cicloActivo()) {
      const caId = Number(this.cicloActivo().id);
      const match = updatedList.find((x) => Number(x.id) === caId);
      if (match) this.cicloActivo.set(match);
    }
    this.offlineQueue.saveCatalogCache({ pilotoCiclos: updatedList });
  }

  ngOnDestroy(): void {
    this.stopCamera();
    this.offlineQueue.stopReachabilityMonitor();
  }

  private isNetworkFailure(err: any): boolean {
    const st = Number(err?.status ?? -1);
    return st === 0 || (st >= 502 && st <= 504) || err?.name === 'TimeoutError';
  }
}

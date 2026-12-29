import { ChangeDetectionStrategy, Component, DestroyRef, ElementRef, OnDestroy, OnInit, ViewChild, computed, effect, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { OfflineCampoQueueService } from '../../core/services/offline-campo-queue.service';
import { SopApiService } from '../../core/services/sop-api.service';
import { fmtInt } from '../../core/utils/formatters';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';
import { ToastService } from '../../shared/toast/toast.service';

@Component({
  selector: 'app-movil-campo',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, RouterLink, StatusBadgeComponent],
  template: `
    <div class="mv-shell">
      <header class="mv-header">
        <div class="mv-brand">
          <strong>Regional Planning Móvil</strong>
          <span class="mv-sub">Finca: <b>{{ api.sedeId() }}</b> · {{ auth.user()?.nombre || auth.user()?.username }}</span>
        </div>
        <div class="mv-head-actions">
          <app-status-badge
            [label]="offlineQueue.online() ? 'En línea' : 'Offline'"
            [status]="offlineQueue.online() ? 'optimal' : 'warning'" />
          @if (!auth.isMovilOnly()) {
            <a routerLink="/mipe" class="apex-btn">Oficina</a>
          }
          <button type="button" class="apex-btn" (click)="auth.logout()">Salir</button>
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
            {{ offlineQueue.syncing() ? 'Sincronizando...' : 'Sincronizar' }}
          </button>
        </div>
      }

      <nav
        class="mv-tabs"
        [class.cols-1]="allowedTabs().length <= 1"
        [class.cols-2]="allowedTabs().length === 2"
        [class.cols-3]="allowedTabs().length === 3"
        role="tablist"
        aria-label="Flujos móviles de campo">
        @for (t of allowedTabs(); track t.id) {
          <button type="button" [class.active]="tab() === t.id" (click)="seleccionarTab(t.id)">{{ t.label }}</button>
        }
      </nav>

      <main class="mv-body">
        @if (allowedTabs().length === 0) {
          <section class="apex-card mv-card">
            <p class="u-empty-cell">No tienes módulos móviles habilitados. Solicita permisos en Usuarios &amp; Roles.</p>
          </section>
        } @else if (tab() === 'piloto') {
          <section class="apex-card mv-card">
            <div class="mv-card-head">
              <h3>Captura de Cama Piloto (QR + Offline)</h3>
              <button type="button" class="apex-btn" (click)="toggleCamara('qr')">
                {{ scanningMode() === 'qr' ? 'Detener' : 'Cámara QR' }}
              </button>
            </div>
            <div class="mv-qr-row">
              <input
                type="text"
                placeholder="QR: terraplan://cama?b=01&n=01&l=A&c=001&v=..."
                [(ngModel)]="qrInput"
                (keyup.enter)="aplicarQr()" />
              <button type="button" class="apex-btn" (click)="aplicarQr()">Aplicar</button>
            </div>
            @if (scanningMode()) {
              <video #camVideo autoplay playsinline muted class="mv-video"></video>
            }
            <div class="mv-form-grid">
              <label class="mv-fld"><span>Fecha</span><input type="date" [(ngModel)]="pilotoForm.fecha" /></label>
              <label class="mv-fld">
                <span>Bloque</span>
                <select [(ngModel)]="pilotoForm.bloque">
                  @for (b of bloques(); track b) { <option [value]="b">{{ b }}</option> }
                </select>
              </label>
              <label class="mv-fld"><span>Nave</span><input type="text" [(ngModel)]="pilotoForm.nave" placeholder="01" /></label>
              <label class="mv-fld">
                <span>Lado</span>
                <select [(ngModel)]="pilotoForm.lado">
                  <option value="A">A</option>
                  <option value="B">B</option>
                </select>
              </label>
              <label class="mv-fld"><span>Cama</span><input type="text" [(ngModel)]="pilotoForm.cama" placeholder="001" /></label>
              <label class="mv-fld">
                <span>Variedad</span>
                <input type="text" list="mv-vars" [(ngModel)]="pilotoForm.variedad" placeholder="Variedad" />
              </label>
              <label class="mv-fld"><span>Tallos / Botones</span><input type="number" min="0" [(ngModel)]="pilotoForm.tallos_cosechados" /></label>
              <label class="mv-fld"><span>Descarte</span><input type="number" min="0" [(ngModel)]="pilotoForm.tallos_descarte" /></label>
            </div>
            <button type="button" class="apex-btn primary mv-submit" [disabled]="saving()" (click)="guardarPiloto()">
              {{ saving() ? 'Guardando...' : (offlineQueue.online() ? 'Guardar Cama Piloto' : 'Encolar Offline') }}
            </button>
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
              <h3>Lectura Poscosecha (Código Barras / QR WF)</h3>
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

      <datalist id="mv-vars">
        @for (v of variedades(); track v) { <option [value]="v"></option> }
      </datalist>
    </div>
  `,
  styles: [`
    :host { display: block; height: 100dvh; overflow: hidden; background: var(--bg-app); color: var(--text-main); }
    .mv-shell { width: 100%; max-width: 960px; margin: 0 auto; padding: 12px; box-sizing: border-box; display: flex; flex-direction: column; gap: 10px; height: 100dvh; overflow: hidden; }
    .mv-shell > * { min-width: 0; max-width: 100%; box-sizing: border-box; }
    .mv-header {
      flex-shrink: 0;
      display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;
      padding: 10px 12px; border-radius: 10px; background: var(--bg-card); border: 1px solid var(--border-subtle); box-sizing: border-box;
    }
    .mv-brand { display: flex; flex-direction: column; gap: 2px; min-width: 0; strong { font-size: 15px; } }
    .mv-sub { font-size: 11px; color: var(--text-muted); word-break: break-word; }
    .mv-head-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
    .mv-sync-bar { flex-shrink: 0; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; padding: 10px 12px; font-size: 12px; }
    .mv-tabs { flex-shrink: 0; display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; }
    .mv-tabs.cols-1 { grid-template-columns: 1fr; }
    .mv-tabs.cols-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .mv-tabs.cols-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .mv-tabs button {
      border: 1px solid var(--border-subtle); background: var(--bg-card); color: var(--text-muted);
      border-radius: 8px; padding: 8px 6px; font-size: 11.5px; font-weight: 700; cursor: pointer;
      min-width: 0; line-height: 1.2; text-align: center; white-space: normal;
    }
    .mv-tabs button.active {
      background: var(--btn-primary-bg, var(--tp-brand-primary));
      color: var(--btn-primary-fg, #ffffff);
      border-color: var(--btn-primary-border, var(--tp-brand-primary));
    }
    .mv-body { flex: 1 1 0%; min-height: 0; display: flex; flex-direction: column; gap: 10px; min-width: 0; overflow: hidden; }
    .mv-card { display: flex; flex-direction: column; gap: 12px; padding: 14px; min-width: 0; width: 100%; box-sizing: border-box; flex: 1 1 0%; min-height: 0; overflow-y: auto; }
    .mv-card.mv-card-fixed { overflow: hidden; }
    .mv-card-head { flex-shrink: 0; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; h3 { margin: 0; font-size: 14px; min-width: 0; overflow-wrap: anywhere; } }
    .mv-qr-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; input { flex: 1 1 140px; min-width: 0; width: 100%; height: 38px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12.5px; box-sizing: border-box; } }
    .mv-video { width: 100%; max-height: 220px; border-radius: 8px; background: var(--bg-subtle); object-fit: cover; }
    .mv-form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
    .mv-span2 { grid-column: 1 / -1; }
    .mv-fld {
      display: flex; flex-direction: column; gap: 4px; min-width: 0; font-size: 12px; color: var(--text-secondary);
      input, select { width: 100%; min-width: 0; box-sizing: border-box; height: 38px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 13px; }
    }
    .mv-submit { height: 42px; font-size: 13.5px; font-weight: 700; width: 100%; }
    .mv-mipe-filters {
      flex-shrink: 0;
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px;
      select, input {
        width: 100%; min-width: 0; box-sizing: border-box; height: 34px; padding: 0 8px;
        border-radius: 7px; border: 1px solid var(--border-strong); background: var(--bg-subtle); color: var(--text-primary); font-size: 12px;
      }
      input[type="text"] { grid-column: 1 / -1; }
    }
    .mv-list { flex: 1 1 0%; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; padding-right: 2px; }
    .mv-order {
      display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;
      padding: 10px; border-radius: 8px; border: 1px solid var(--border-subtle); background: var(--bg-surface);
      p { margin: 2px 0; font-size: 12px; color: var(--text-muted); }
      small { font-size: 11px; color: var(--text-secondary); }
    }
    @media (min-width: 720px) {
      .mv-form-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    }
    @media (max-width: 460px) {
      .mv-tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 360px) {
      .mv-form-grid { grid-template-columns: 1fr; }
    }
  `],
})
export class MovilCampoComponent implements OnInit, OnDestroy {
  readonly api = inject(SopApiService);
  readonly auth = inject(AuthService);
  readonly offlineQueue = inject(OfflineCampoQueueService);
  private readonly toast = inject(ToastService);
  private readonly destroyRef = inject(DestroyRef);

  @ViewChild('camVideo') camVideo?: ElementRef<HTMLVideoElement>;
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
  readonly ordenesProgramadas = signal<any[]>([]);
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
  }

  ngOnInit(): void {
    const cached = this.offlineQueue.readCatalogCache();
    if (cached.bloques.length) this.bloques.set(cached.bloques);
    if (cached.variedades.length) this.variedades.set(cached.variedades);
    if (cached.ordenesMipe.length) this.ordenesProgramadas.set(cached.ordenesMipe);
    const first = this.allowedTabs()[0]?.id;
    if (first) {
      this.tab.set(first);
      if (first === 'mipe') this.cargarMipe();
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
        this.offlineQueue.saveCatalogCache({
          bloques: r?.bloques || this.bloques(),
          variedades: r?.variedades || this.variedades(),
        });
      },
      error: () => {},
    });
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
      error: () => {
        this.saving.set(false);
        this.offlineQueue.enqueue({ id }, 'mipe_aplicada');
        removerLocal();
        this.toast.success('Error de red: orden MIPE encolada offline.');
      },
    });
  }

  aplicarQr(raw?: string): void {
    const txt = (raw ?? this.qrInput).trim();
    if (!txt) return;
    const parsed = this.offlineQueue.parseQrCama(txt);
    if (!parsed) {
      this.toast.error('Formato QR inválido');
      return;
    }
    this.qrInput = '';
    if (parsed.bloque) this.pilotoForm.bloque = parsed.bloque;
    if (parsed.nave) this.pilotoForm.nave = parsed.nave;
    if (parsed.lado) this.pilotoForm.lado = parsed.lado;
    if (parsed.cama) this.pilotoForm.cama = parsed.cama;
    if (parsed.variedad) this.pilotoForm.variedad = parsed.variedad;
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
      error: () => {
        this.saving.set(false);
        this.offlineQueue.enqueue({ ...this.posForm }, 'poscosecha');
        this.posForm.tallos_recepcion = 0;
        this.posForm.tallos_exportables = 0;
        this.toast.success('Error de red: poscosecha encolada offline.');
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
      error: () => {
        this.saving.set(false);
        this.offlineQueue.enqueue({ ...this.alertaForm }, 'alerta');
        this.alertaForm.observaciones = '';
        this.toast.success('Error de red: alerta encolada offline.');
      },
    });
  }

  async sincronizarPendientes(): Promise<void> {
    const res = await this.offlineQueue.syncAll();
    if (res.synced > 0) this.toast.success(`${res.synced} captura(s) sincronizadas`);
  }

  ngOnDestroy(): void {
    this.stopCamera();
  }
}

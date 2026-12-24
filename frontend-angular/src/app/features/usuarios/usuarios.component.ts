import { ChangeDetectionStrategy, Component, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { FormsModule } from '@angular/forms';
import { Subject, catchError, of, switchMap } from 'rxjs';
import { SopApiService } from '../../core/services/sop-api.service';
import { AuthService } from '../../core/services/auth.service';
import { ConfirmModalService } from '../../shared/confirm-modal/confirm-modal.service';
import { downloadCsv, fmtInt, fmtPct, toCsvRow } from '../../core/utils/formatters';
import { KpiCardComponent } from '../../shared/kpi-card/kpi-card.component';
import { StatusBadgeComponent } from '../../shared/status-badge/status-badge.component';

@Component({
  selector: 'app-usuarios',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule, KpiCardComponent, StatusBadgeComponent],
  template: `
    @if (msg()) {
      <div style="display:flex; justify-content:flex-end; margin-bottom:8px;">
        <app-status-badge [label]="msg()" [status]="msgErr() ? 'critical' : 'optimal'" [dot]="true" />
      </div>
    }

    @if (data(); as d) {
      <div class="apex-kpi-grid">
        <app-kpi-card label="Total de Cuentas" [value]="fmtInt(d.kpis?.total_cuentas ?? d.usuarios.length)" [subtitle]="'Inactivas: ' + fmtInt((d.kpis?.total_cuentas ?? d.usuarios.length) - (d.kpis?.cuentas_activas ?? 0))" icon="users" accent="var(--tp-series-cap)" status="optimal" />
        <app-kpi-card label="Cuentas Activas" [value]="fmtInt(d.kpis?.cuentas_activas ?? 0) + ' / ' + fmtInt(d.kpis?.total_cuentas ?? d.usuarios.length)" [delta]="fmtPct(d.kpis?.pct_activas ?? 100) + ' operativas'" icon="check" accent="var(--tp-brand-primary)" status="optimal" />
        <app-kpi-card label="Administradores" [value]="fmtInt(d.kpis?.admins_count ?? 0)" [subtitle]="fmtPct((d.kpis?.total_cuentas || d.usuarios.length) > 0 ? ((d.kpis?.admins_count ?? 0) * 100 / (d.kpis?.total_cuentas || d.usuarios.length)) : 0) + ' del total'" icon="shield" accent="var(--tp-state-warn)" status="optimal" />
        <app-kpi-card label="Roles RBAC" [value]="fmtInt(d.kpis?.roles_count ?? d.roles.length)" icon="layers" accent="var(--tp-series-secondary)" status="optimal" />
      </div>

      <div class="subtabs-bar">
        <button type="button" [class.active]="tab() === 'directorio'" (click)="tab.set('directorio'); cargar()">Directorio &amp; Auditoría</button>
        <button type="button" [class.active]="tab() === 'crear'" (click)="tab.set('crear')">Registrar Nuevo Usuario</button>
        <button type="button" [class.active]="tab() === 'editar'" (click)="tab.set('editar')">Modificar Rol y Credenciales</button>
        <button type="button" [class.active]="tab() === 'roles'" (click)="tab.set('roles')">Roles y Permisos RBAC</button>
      </div>

      @if (tab() === 'directorio') {
        <div class="grid-2">
          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <h3 class="card-title">Directorio de Usuarios ({{ d.usuarios.length }})</h3>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead><tr><th>Usuario</th><th>Nombre</th><th>Email</th><th>Rol</th><th>Estado</th></tr></thead>
                <tbody>
                  @for (u of d.usuarios; track u.id) {
                    <tr>
                      <td><strong>{{ u.username }}</strong></td>
                      <td>{{ u.nombre }}</td>
                      <td class="apex-meta-cell">{{ u.email || '-' }}</td>
                      <td class="apex-meta-cell">{{ u.rol }} · {{ u.sede_codigo === 'ALL' ? 'Global' : u.sede_codigo }}</td>
                      <td><app-status-badge [label]="u.activo ? 'Activo' : 'Inactivo'" [status]="u.activo ? 'optimal' : 'critical'" /></td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="5" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">Sin usuarios registrados.</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>

          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <h3 class="card-title">Bitácora de Auditoría ({{ auditoriaFiltrada().length }})</h3>
              <div class="head-tools">
                <input type="text" class="apex-filter-inp" placeholder="Filtrar usuario, evento..." [ngModel]="audQuery()" (ngModelChange)="audQuery.set($event)" />
                <button type="button" class="apex-btn" (click)="cargar()">Actualizar</button>
                <button type="button" class="apex-btn" [disabled]="!auditoriaFiltrada().length" (click)="exportAuditoriaCsv()">Exportar CSV</button>
              </div>
            </div>
            <div class="apex-table-wrap scroll-body">
              <table class="apex-table compact-tbl">
                <thead><tr><th class="aud-ts">Fecha y Hora</th><th>Usuario</th><th>Rol</th><th class="aud-ev">Evento</th><th>Origen</th></tr></thead>
                <tbody>
                  @for (a of auditoriaFiltrada(); track a.id || $index) {
                    <tr>
                      <td class="apex-meta-cell aud-ts">{{ a.fecha_hora }}</td>
                      <td><strong>{{ a.usuario }}</strong></td>
                      <td class="apex-meta-cell">{{ a.rol }}</td>
                      <td class="aud-ev">{{ a.evento }}</td>
                      <td class="apex-meta-cell">{{ a.origen }}</td>
                    </tr>
                  } @empty {
                    <tr>
                      <td colspan="5" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">Sin eventos de auditoría que coincidan con el filtro.</td>
                    </tr>
                  }
                </tbody>
              </table>
            </div>
          </div>
        </div>
      } @else if (tab() === 'crear') {
        <div class="apex-card full-card">
          <h3 class="card-title">Registrar Nuevo Usuario</h3>
          <p class="card-sub">Crea una cuenta nueva con hash bcrypt y rol asignado en SQLite SSOT</p>
          <div class="form-grid-3">
            <label class="fld">
              <span>Usuario (login)</span>
              <input type="text" placeholder="ej. planeador2" [(ngModel)]="nuUsername" />
            </label>
            <label class="fld">
              <span>Nombre Completo</span>
              <input type="text" placeholder="Nombre y apellido" [(ngModel)]="nuNombre" />
            </label>
            <label class="fld">
              <span>Correo Electrónico</span>
              <input type="text" placeholder="usuario@empresa.com" [(ngModel)]="nuEmail" />
            </label>
            <label class="fld">
              <span>Rol RBAC</span>
              <select class="apex-select" [(ngModel)]="nuRol">
                @for (r of rolesAsignables(); track r.id) { <option [value]="r.nombre">{{ r.nombre }}</option> }
              </select>
            </label>
            @if (auth.isSuperAdmin()) {
              <label class="fld">
                <span>Finca / Sede</span>
                <select class="apex-select" [(ngModel)]="nuSede" [disabled]="nuRol.toLowerCase().includes('super')">
                  <option value="ALL">Todas las fincas (Global)</option>
                  @for (s of d.sedes || []; track s.codigo) {
                    <option [value]="s.codigo">{{ s.codigo }} — {{ s.nombre }}</option>
                  }
                </select>
              </label>
            }
            <label class="fld">
              <span>Contraseña (mín. 4 caracteres)</span>
              <input type="password" placeholder="••••••••" [(ngModel)]="nuPassword" />
            </label>
          </div>
          <div style="margin-top: 14px;">
            <button type="button" class="apex-btn primary" (click)="crearUsuario()">Crear Usuario</button>
          </div>
        </div>
      } @else if (tab() === 'editar') {
        <div class="apex-card full-card">
          <div class="cat-head" style="margin-bottom: 8px;">
            <div>
              <h3 class="card-title">Modificar Rol, Estado y Credenciales</h3>
              <p class="card-sub" style="margin-bottom: 0;">Cambia el rol asignado, activa/desactiva cuentas o restablece contraseñas</p>
            </div>
          </div>
          <div class="apex-table-wrap scroll-body">
            <table class="apex-table compact-tbl">
              <thead>
                <tr>
                  <th>Usuario</th><th>Nombre</th><th>Rol Asignado</th>
                  @if (auth.isSuperAdmin()) { <th>Finca / Sede</th> }
                  <th>Estado</th><th>Nueva Contraseña</th>
                </tr>
              </thead>
              <tbody>
                @for (u of d.usuarios; track u.id) {
                  <tr>
                    <td><strong>{{ u.username }}</strong></td>
                    <td>{{ u.nombre }}</td>
                    <td>
                      <select class="apex-select" [ngModel]="u.rol" (ngModelChange)="actualizarUsuario(u.id, { rol: $event })">
                        @for (r of rolesAsignables(); track r.id) { <option [value]="r.nombre">{{ r.nombre }}</option> }
                      </select>
                    </td>
                    @if (auth.isSuperAdmin()) {
                      <td>
                        <select class="apex-select" [ngModel]="u.sede_codigo || 'ALL'" [disabled]="(u.rol || '').toLowerCase().includes('super')" (ngModelChange)="actualizarUsuario(u.id, { sede_codigo: $event })">
                          <option value="ALL">ALL (Global)</option>
                          @for (s of d.sedes || []; track s.codigo) {
                            <option [value]="s.codigo">{{ s.codigo }} — {{ s.nombre }}</option>
                          }
                        </select>
                      </td>
                    }
                    <td>
                      <button type="button" class="mini-toggle" (click)="actualizarUsuario(u.id, { activo: !u.activo })">
                        <app-status-badge [label]="u.activo ? 'Activo' : 'Inactivo'" [status]="u.activo ? 'optimal' : 'critical'" />
                      </button>
                    </td>
                    <td>
                      @if (resetUserId() === u.id) {
                        <div class="head-tools">
                          <input type="password" class="apex-filter-inp" style="width: 120px;" placeholder="Nueva clave" [(ngModel)]="resetPassword" />
                          <button type="button" class="mini-btn" (click)="guardarClave(u.id)">Guardar</button>
                          <button type="button" class="mini-btn" (click)="resetUserId.set(null)">×</button>
                        </div>
                      } @else {
                        <button type="button" class="mini-btn" (click)="resetUserId.set(u.id); resetPassword = ''">Resetear Clave</button>
                      }
                    </td>
                  </tr>
                } @empty {
                  <tr>
                    <td colspan="6" style="text-align:center;padding:24px;color:var(--apex-muted-fg);">Sin usuarios disponibles para administrar.</td>
                  </tr>
                }
              </tbody>
            </table>
          </div>
        </div>
      } @else {
        <div class="grid-roles">
          <div class="apex-card full-card">
            <h3 class="card-title">Crear Nuevo Rol</h3>
            <p class="card-sub">Define un perfil personalizado y los módulos que puede abrir</p>
            <div class="fld" style="margin-bottom: 10px;">
              <span>Nombre del Rol</span>
              <input type="text" placeholder="ej. Supervisor Poscosecha" [(ngModel)]="newRoleName" />
            </div>
            <div class="fld" style="margin-bottom: 10px;">
              <span>Descripción breve</span>
              <input type="text" placeholder="ej. Consulta de corte diario y curvas" [(ngModel)]="newRoleDesc" />
            </div>
            <div class="fld" style="flex: 1; min-height: 0;">
              <span>Módulos Permitidos ({{ visibleModCount(d.modulos_disponibles, newRoleModules()) }} de {{ d.modulos_disponibles.length }})</span>
              <div class="mod-grid">
                @for (m of d.modulos_disponibles; track m) {
                  <label class="mod-chk">
                    <input type="checkbox" [checked]="newRoleModules().includes(m)" (change)="toggleNewMod(m)" />
                    <span>{{ moduleLabel(m) }}</span>
                  </label>
                }
              </div>
            </div>
            <div style="margin-top: 12px;">
              <button type="button" class="apex-btn primary" (click)="crearRol()">Crear Rol RBAC</button>
            </div>
          </div>

          <div class="apex-card full-card">
            <div class="cat-head" style="margin-bottom: 8px;">
              <div>
                <h3 class="card-title">Modificar Accesos de Rol Existente</h3>
                <p class="card-sub" style="margin-bottom: 0;">Selecciona un rol y ajusta sus permisos por módulo</p>
              </div>
              <select class="apex-select" [ngModel]="editRoleName()" (ngModelChange)="seleccionarRol($event)">
                @for (r of d.roles; track r.id) { <option [value]="r.nombre">{{ r.nombre }}</option> }
              </select>
            </div>
            <div class="fld" style="margin-bottom: 10px;">
              <span>Descripción del Rol</span>
              <input type="text" [(ngModel)]="editRoleDesc" />
            </div>
            <div class="fld" style="flex: 1; min-height: 0;">
              <span>Módulos Habilitados ({{ visibleModCount(d.modulos_disponibles, editRoleModules()) }} de {{ d.modulos_disponibles.length }})</span>
              <div class="mod-grid">
                @for (m of d.modulos_disponibles; track m) {
                  <label class="mod-chk">
                    <input type="checkbox" [checked]="editRoleModules().includes(m)" (change)="toggleEditMod(m)" />
                    <span>{{ moduleLabel(m) }}</span>
                  </label>
                }
              </div>
            </div>
            <div class="head-tools role-footer">
              <button type="button" class="apex-btn primary" (click)="guardarPermisosRol()">Guardar Permisos del Rol</button>
              @if (!editRoleIsSystem()) {
                <button type="button" class="apex-btn" (click)="eliminarRol()">Eliminar Rol</button>
              } @else {
                <span class="apex-meta-cell">Rol base del sistema (protegido contra eliminación)</span>
              }
            </div>
          </div>
        </div>
      }
    } @else if (errorMsg()) {
      <div class="apex-card loading-box">
        <p style="margin:0 0 10px;">{{ errorMsg() }}</p>
        <button type="button" class="apex-btn" (click)="cargar()">Reintentar</button>
      </div>
    } @else {
      <div class="apex-card loading-box">Cargando Usuarios &amp; Roles...</div>
    }
  `,
  styles: [`
    :host { display: flex; flex-direction: column; flex: 1; min-height: 0; min-width: 0; }
    .subtabs-bar { border-bottom: 1px solid var(--apex-border); margin-bottom: 12px; }
    .full-card { padding: 12px 16px; flex: 1; min-height: 0; min-width: 0; display: flex; flex-direction: column; }
    .scroll-body {
      flex: 1; min-height: 0; overflow: auto;
      thead th { position: sticky; top: 0; background: var(--apex-card); z-index: 2; }
    }
    .compact-tbl th, .compact-tbl td { padding: 6px 8px; font-size: 12px; }
    .aud-ts { white-space: nowrap; min-width: 132px; font-variant-numeric: tabular-nums lining-nums; }
    .aud-ev { min-width: 185px; line-height: 1.35; }
    :host ::ng-deep .ibcs-badge.ibcs-optimal {
      color: var(--state-ok-fg);
      background: var(--state-ok-bg);
      border-color: var(--state-ok-border);
      font-weight: 700;
    }
    .grid-2 { display: grid; grid-template-columns: 0.92fr 1.35fr; gap: 16px; flex: 1; min-height: 0; }
    .grid-roles { display: grid; grid-template-columns: 0.9fr 1.2fr; gap: 14px; flex: 1; min-height: 0; }
    .role-footer { margin-top: 14px; padding-top: 10px; border-top: 1px solid var(--apex-border); justify-content: space-between; }
    .form-grid-3 { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
    .fld {
      display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; color: var(--apex-muted-fg);
      input, select {
        height: 34px; padding: 0 10px; border-radius: 8px; border: 1px solid var(--apex-border);
        background: var(--apex-muted); color: var(--apex-fg); font-size: 13px;
      }
    }
    .mod-grid {
      display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px;
      overflow-y: auto; padding: 8px; border-radius: 8px; background: var(--apex-muted); border: 1px solid var(--apex-border);
    }
    .mod-chk {
      display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--apex-fg); cursor: pointer;
      padding: 4px 6px; border-radius: 6px;
      &:hover { background: color-mix(in srgb, var(--tp-brand-primary) 8%, transparent); }
    }
    .cat-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; }
    .head-tools { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .apex-select {
      background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
      border-radius: 6px; padding: 4px 8px; font-size: 12px;
    }
    .mini-toggle { background: transparent; border: 0; padding: 0; cursor: pointer; }
    .mini-btn {
      padding: 3px 8px; font-size: 11px; font-weight: 600; border-radius: 6px;
      border: 1px solid var(--apex-border); background: var(--apex-muted); color: var(--apex-fg); cursor: pointer;
    }
    .card-title { margin: 0; font-size: 14px; font-weight: 600; }
    .card-sub { margin: 2px 0 10px; font-size: 12px; color: var(--apex-muted-fg); }
  `]
})
export class UsuariosComponent implements OnInit {
  private readonly api = inject(SopApiService);
  readonly auth = inject(AuthService);
  private readonly modal = inject(ConfirmModalService);
  readonly data = signal<any>(null);
  readonly tab = signal<'directorio' | 'crear' | 'editar' | 'roles'>('directorio');
  readonly msg = signal('');
  readonly msgErr = signal(false);
  readonly audQuery = signal('');
  readonly resetUserId = signal<number | null>(null);

  nuUsername = '';
  nuNombre = '';
  nuEmail = '';
  nuRol = 'Operador';
  nuSede = 'CH';
  nuPassword = '';
  resetPassword = '';

  newRoleName = '';
  newRoleDesc = '';
  readonly newRoleModules = signal<string[]>(['Inicio / Dashboard S&OP']);

  readonly editRoleName = signal('');
  editRoleDesc = '';
  readonly editRoleModules = signal<string[]>([]);
  readonly editRoleIsSystem = signal(true);
  readonly saving = signal(false);
  readonly errorMsg = signal<string | null>(null);
  private readonly load$ = new Subject<void>();

  readonly fmtInt = fmtInt;
  readonly fmtPct = fmtPct;

  readonly rolesAsignables = computed(() => this.data()?.roles_asignables || []);

  readonly auditoriaFiltrada = computed(() => {
    const rows = this.data()?.auditoria || [];
    const q = this.audQuery().trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((a: any) =>
      String(a.usuario || '').toLowerCase().includes(q) ||
      String(a.evento || '').toLowerCase().includes(q) ||
      String(a.rol || '').toLowerCase().includes(q)
    );
  });

  constructor() {
    this.load$
      .pipe(
        switchMap(() => {
          this.errorMsg.set(null);
          return this.api.getUsuariosRbac().pipe(
            catchError(() => {
              this.errorMsg.set('No se pudo cargar Usuarios & Roles. Verifica la conexión con el servidor.');
              return of(null);
            }),
          );
        }),
        takeUntilDestroyed(),
      )
      .subscribe((res) => {
        if (!res) return;
        this.data.set(res);
        const roles = res?.roles || [];
        if (roles.length && (!this.editRoleName() || !roles.some((r: any) => r.nombre === this.editRoleName()))) {
          this.seleccionarRol(roles[0].nombre);
        } else if (this.editRoleName()) {
          this.seleccionarRol(this.editRoleName());
        }
      });
  }

  ngOnInit(): void {
    this.cargar();
  }

  cargar(): void {
    this.load$.next();
  }

  seleccionarRol(nombre: string): void {
    this.editRoleName.set(nombre);
    const found = (this.data()?.roles || []).find((r: any) => r.nombre === nombre);
    if (found) {
      this.editRoleDesc = found.descripcion || '';
      this.editRoleModules.set([...(found.modulos || [])]);
      this.editRoleIsSystem.set(!!found.es_sistema);
    }
  }

  private readonly moduleLabels: Record<string, string> = {
    'Inicio / Dashboard S&OP': 'Resumen Ejecutivo',
    'Balance de Oferta y Demanda S&OP': 'Balance Oferta vs Plan de Producción',
    'Precisión y Calibración S&OP': 'Calibración & Precisión',
    'Capacidad y Ocupación': 'Capacidad & Ocupación',
    'Programación de Enraizamiento': 'Enraizamiento',
    'Abastecimiento de Esquejes': 'Abastecimiento MVA',
    'Programación y Corte Diario': 'Cosecha & Corte Diario',
    'Curvas e Índices (Campo)': 'Curvas Fenológicas',
    'Plan Maestro y Distribución MVA': 'Plan Maestro & MVA',
    'Parametrización y Gobernanza': 'Configuración Finca',
    'Gestión de Usuarios': 'Usuarios & Roles',
  };

  moduleLabel(modKey: string): string {
    return this.moduleLabels[modKey] || modKey;
  }

  visibleModCount(avail: string[] | undefined, selected: string[]): number {
    if (!avail?.length) return 0;
    return avail.filter(m => selected.includes(m)).length;
  }

  toggleNewMod(m: string): void {
    const cur = this.newRoleModules();
    this.newRoleModules.set(cur.includes(m) ? cur.filter(x => x !== m) : [...cur, m]);
  }

  toggleEditMod(m: string): void {
    const cur = this.editRoleModules();
    this.editRoleModules.set(cur.includes(m) ? cur.filter(x => x !== m) : [...cur, m]);
  }

  crearUsuario(): void {
    if (!this.nuUsername.trim() || !this.nuPassword.trim()) {
      this.toast('Usuario y contraseña requeridos', true);
      return;
    }
    if (this.saving()) return;
    this.saving.set(true);
    this.api.crearUsuarioParametrizacion({
      username: this.nuUsername.trim(),
      nombre_completo: this.nuNombre.trim() || this.nuUsername.trim(),
      email: this.nuEmail.trim(),
      rol: this.nuRol,
      sede_codigo: this.nuRol.toLowerCase().includes('super') ? 'ALL' : this.nuSede,
      password: this.nuPassword.trim(),
    }).subscribe({
      next: () => {
        this.saving.set(false);
        this.nuUsername = '';
        this.nuNombre = '';
        this.nuEmail = '';
        this.nuPassword = '';
        this.toast('Usuario creado correctamente');
        this.cargar();
      },
      error: err => { this.saving.set(false); this.toast(err?.error?.detail || 'Error creando usuario', true); },
    });
  }

  actualizarUsuario(userId: number, patch: { rol?: string; sede_codigo?: string; activo?: boolean; password?: string }): void {
    if (this.saving()) return;
    this.saving.set(true);
    this.api.actualizarUsuarioParametrizacion(userId, patch).subscribe({
      next: () => {
        this.saving.set(false);
        this.resetUserId.set(null);
        this.resetPassword = '';
        this.toast('Usuario actualizado');
        this.cargar();
      },
      error: (err) => { this.saving.set(false); this.toast(err?.error?.detail || 'Error actualizando usuario', true); },
    });
  }

  guardarClave(userId: number): void {
    if (this.resetPassword.trim().length < 4) {
      this.toast('Mínimo 4 caracteres', true);
      return;
    }
    this.actualizarUsuario(userId, { password: this.resetPassword.trim() });
  }

  crearRol(): void {
    if (!this.newRoleName.trim() || this.saving()) return;
    this.saving.set(true);
    this.api.guardarRolRbac({
      nombre: this.newRoleName.trim(),
      descripcion: this.newRoleDesc.trim(),
      modulos: this.newRoleModules(),
      es_nuevo: true,
    }).subscribe({
      next: res => {
        this.saving.set(false);
        this.newRoleName = '';
        this.newRoleDesc = '';
        this.toast(res?.mensaje || 'Rol creado');
        this.cargar();
      },
      error: err => { this.saving.set(false); this.toast(err?.error?.detail || 'Error creando rol', true); },
    });
  }

  guardarPermisosRol(): void {
    if (this.saving()) return;
    this.saving.set(true);
    this.api.guardarRolRbac({
      nombre: this.editRoleName(),
      descripcion: this.editRoleDesc.trim(),
      modulos: this.editRoleModules(),
      es_nuevo: false,
    }).subscribe({
      next: res => {
        this.saving.set(false);
        this.toast(res?.mensaje || 'Permisos guardados');
        this.cargar();
      },
      error: err => { this.saving.set(false); this.toast(err?.error?.detail || 'Error guardando permisos', true); },
    });
  }

  async eliminarRol(): Promise<void> {
    const rol = this.editRoleName();
    if (!rol || this.saving()) return;
    const ok = await this.modal.confirm({
      title: `Eliminar rol "${rol}"`,
      message: 'Esta acción eliminará definitivamente el rol y sus permisos asociados. ¿Deseas continuar?',
      confirmText: 'Eliminar Rol',
      danger: true,
    });
    if (!ok) return;
    this.saving.set(true);
    this.api.eliminarRolRbac(rol).subscribe({
      next: res => {
        this.saving.set(false);
        this.editRoleName.set('');
        this.toast(res?.mensaje || 'Rol eliminado');
        this.cargar();
      },
      error: err => { this.saving.set(false); this.toast(err?.error?.detail || 'Error eliminando rol', true); },
    });
  }

  exportAuditoriaCsv(): void {
    const rows = this.auditoriaFiltrada();
    if (!rows.length) return;
    const hdr = toCsvRow(['Fecha_Hora', 'Usuario', 'Rol', 'Evento', 'Origen']);
    const body = rows.map((a: any) => toCsvRow([a.fecha_hora, a.usuario, a.rol, a.evento, a.origen]));
    downloadCsv([hdr, ...body].join('\n'), 'bitacora_auditoria_sop.csv', true);
  }

  private toast(text: string, err = false): void {
    this.msg.set(text);
    this.msgErr.set(err);
    setTimeout(() => this.msg.set(''), 3500);
  }
}

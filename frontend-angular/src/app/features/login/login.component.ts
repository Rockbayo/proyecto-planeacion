import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { SopApiService } from '../../core/services/sop-api.service';
import { RpLogoComponent } from '../../shared/rp-logo/rp-logo.component';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [FormsModule, RpLogoComponent],
  template: `
    <div class="rp-login-shell">
      <header class="rp-login-topbar">
        <app-rp-logo variant="compact" [size]="28" />
        <span class="rp-cluster-badge">
          Clúster {{ api.brand()?.cluster_fincas_total || 6 }} Fincas · S&amp;OP Multi-Cultivo
        </span>
      </header>

      <main class="rp-login-center">
        <div class="login-card">
          <div class="rp-card-accent"></div>
          <div class="card-brand-row">
            <app-rp-logo variant="stacked" [size]="48" [subtitle]="api.brand()?.app_subtitle || 'PLANEACIÓN S&OP · CLÚSTER MULTI-CULTIVO'" />
            @if (api.brand()?.nombre_comercial || api.brand()?.razon_social) {
              <span class="tenant-pill" [title]="api.brand()?.razon_social || api.brand()?.nombre_comercial || ''">
                Entorno: {{ api.brand()?.razon_social || api.brand()?.nombre_comercial }}
              </span>
            }
          </div>

          <div class="form-head">
            <h2>Acceso Operativo S&amp;OP</h2>
            <p>Ingresa tus credenciales del clúster para consultar proyección, capacidad y balance.</p>
          </div>

          <form (ngSubmit)="submit()" class="login-form">
            <label class="fld">
              <span>Usuario</span>
              <div class="inp-wrap">
                <svg class="inp-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
                  <circle cx="12" cy="7" r="4" />
                </svg>
                <input
                  type="text"
                  name="username"
                  [(ngModel)]="username"
                  autocomplete="username"
                  placeholder="Ingresa tu usuario"
                  required />
              </div>
            </label>

            <label class="fld">
              <span>Contraseña</span>
              <div class="inp-wrap">
                <svg class="inp-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                  <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                </svg>
                <input
                  [type]="showPwd() ? 'text' : 'password'"
                  name="password"
                  [(ngModel)]="password"
                  autocomplete="current-password"
                  placeholder="••••••••"
                  required />
                <button
                  type="button"
                  class="pwd-toggle"
                  (click)="showPwd.set(!showPwd())"
                  [attr.aria-label]="showPwd() ? 'Ocultar contraseña' : 'Mostrar contraseña'"
                  [title]="showPwd() ? 'Ocultar contraseña' : 'Mostrar contraseña'">
                  @if (showPwd()) {
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94" />
                      <path d="M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19" />
                      <line x1="1" y1="1" x2="23" y2="23" />
                    </svg>
                  } @else {
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                      <circle cx="12" cy="12" r="3" />
                    </svg>
                  }
                </button>
              </div>
            </label>

            <div class="form-opts">
              <label class="remember-chk">
                <input type="checkbox" name="remember" [(ngModel)]="rememberSession" />
                <span>Recordar sesión en este equipo</span>
              </label>
              <button type="button" class="forgot-link" (click)="forgotOpen.set(!forgotOpen())">
                ¿Olvidaste tu contraseña?
              </button>
            </div>

            @if (forgotOpen()) {
              <div class="info-box">
                Solicita el restablecimiento de tu credencial al Administrador S&amp;OP de tu organización en <strong>Usuarios &amp; Roles</strong>.
              </div>
            }

            @if (errorMsg()) {
              <div class="err-box" role="alert">{{ errorMsg() }}</div>
            }

            <button type="submit" class="apex-btn apex-btn-primary login-btn" [disabled]="loading()">
              {{ loading() ? 'Validando acceso...' : 'Ingresar al Sistema S&OP' }}
            </button>
          </form>

          <div class="login-credit">
            Acceso corporativo cifrado SSL · {{ api.brand()?.app_title || 'Regional Planning' }}
          </div>
        </div>

        <div class="rp-pillars-bar" aria-label="Capacidades del Clúster">
          <span>Balance 3 Tramos</span>
          <span>Calibración Fenológica</span>
          <span>Enraizamiento &amp; MVA</span>
          <span>Gobernanza RBAC</span>
        </div>
      </main>
    </div>
  `,
  styles: [`
    :host { display: block; min-height: 100vh; }
    .rp-login-shell {
      min-height: 100vh; display: flex; flex-direction: column;
      background-color: var(--surface-canvas);
      background-image:
        radial-gradient(circle at 18% 12%, rgba(29, 78, 216, 0.10) 0%, transparent 42%),
        radial-gradient(circle at 82% 88%, rgba(2, 132, 199, 0.10) 0%, transparent 42%),
        linear-gradient(to right, rgba(148, 163, 184, 0.08) 1px, transparent 1px),
        linear-gradient(to bottom, rgba(148, 163, 184, 0.08) 1px, transparent 1px);
      background-size: 100% 100%, 100% 100%, 36px 36px, 36px 36px;
    }
    .rp-login-topbar {
      display: flex; align-items: center; justify-content: space-between; gap: 12px;
      padding: 14px clamp(20px, 4vw, 48px);
      background: rgba(15, 23, 42, 0.96); color: #f8fafc;
      border-bottom: 2px solid #1d4ed8;
    }
    .rp-cluster-badge {
      font-size: 11.5px; font-weight: 600; letter-spacing: 0.02em; color: #bae6fd;
      padding: 4px 12px; border-radius: 9999px;
      background: rgba(56, 189, 248, 0.14); border: 1px solid rgba(56, 189, 248, 0.32);
    }
    .rp-login-center {
      flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center;
      gap: 18px; padding: clamp(20px, 4vw, 44px);
    }
    .login-card {
      position: relative; overflow: hidden;
      width: 100%; max-width: 440px; background: var(--surface-card);
      border: 1px solid var(--border-subtle); border-radius: 14px; padding: 30px 30px 26px; box-shadow: var(--shadow-popover);
    }
    .rp-card-accent {
      position: absolute; top: 0; left: 0; right: 0; height: 4px;
      background: linear-gradient(90deg, #1d4ed8 0%, #0284c7 55%, #38bdf8 100%);
    }
    .rp-pillars-bar {
      display: flex; flex-wrap: wrap; justify-content: center; gap: 8px;
      span {
        font-size: 11px; font-weight: 600; padding: 4px 10px; border-radius: 9999px;
        background: var(--surface-card); border: 1px solid var(--border-subtle); color: var(--text-secondary);
      }
    }
    .card-brand-row {
      display: flex; flex-direction: column; align-items: center; gap: 10px;
      padding-bottom: 18px; margin-bottom: 18px; border-bottom: 1px solid var(--border-hairline);
    }
    .tenant-pill {
      font-size: 11.5px; font-weight: 600; color: var(--text-secondary);
      background: var(--surface-subtle); border: 1px solid var(--border-subtle);
      border-radius: 9999px; padding: 3px 10px; max-width: 100%;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }
    .form-head {
      margin-bottom: 16px;
      h2 { margin: 0; font-size: 19px; font-weight: 700; color: var(--text-primary); letter-spacing: -0.015em; }
      p { margin: 4px 0 0; font-size: 12px; line-height: 1.45; color: var(--text-secondary); }
    }
    .login-form { display: flex; flex-direction: column; gap: 13px; }
    .fld { display: flex; flex-direction: column; gap: 5px; font-size: 12px; font-weight: 600; color: var(--text-secondary); }
    .inp-wrap {
      position: relative; display: flex; align-items: center;
      input {
        width: 100%; height: 38px; background: var(--surface-subtle); border: 1px solid var(--border-strong);
        color: var(--text-primary); border-radius: 8px; padding: 0 36px; font-size: 13.5px; outline: none;
        &:focus { border-color: var(--apex-primary); box-shadow: 0 0 0 3px rgba(14, 159, 110, 0.14); }
      }
    }
    .inp-ico { position: absolute; left: 11px; width: 16px; height: 16px; color: var(--text-muted); pointer-events: none; }
    .pwd-toggle {
      position: absolute; right: 8px; background: transparent; border: 0; padding: 4px; color: var(--text-muted);
      cursor: pointer; display: inline-flex; align-items: center; justify-content: center; border-radius: 6px;
      svg { width: 16px; height: 16px; }
      &:hover { color: var(--text-primary); background: rgba(148, 163, 184, 0.14); }
    }
    .form-opts { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 12px; }
    .remember-chk {
      display: inline-flex; align-items: center; gap: 6px; color: var(--text-secondary); cursor: pointer; user-select: none;
      input { accent-color: var(--apex-primary); cursor: pointer; }
    }
    .forgot-link {
      background: transparent; border: 0; padding: 0; font-size: 12px; font-weight: 600; color: var(--apex-primary); cursor: pointer;
      white-space: nowrap; flex-shrink: 0;
      &:hover { text-decoration: underline; }
    }
    .info-box {
      padding: 9px 11px; border-radius: 8px; font-size: 12px; line-height: 1.45;
      background: var(--surface-subtle); border: 1px solid var(--border-subtle); color: var(--text-secondary);
    }
    .err-box {
      padding: 9px 11px; border-radius: 8px; font-size: 12px; font-weight: 500;
      background: var(--danger-bg); border: 1px solid var(--danger-border); color: var(--danger-text);
    }
    .login-btn { width: 100%; height: 40px; font-size: 13.5px; margin-top: 2px; justify-content: center; }
    .login-credit {
      text-align: center; font-size: 11.5px; color: var(--text-muted);
      margin-top: 16px; padding-top: 13px; border-top: 1px solid var(--border-hairline);
      strong { color: var(--text-secondary); font-weight: 600; }
    }

    @media (max-width: 960px) {
      .login-split { grid-template-columns: 1fr; }
      .login-hero { min-height: 240px; padding: 24px; }
      .hero-pillars { display: none; }
    }
    .wl-card-brand { display: flex; align-items: center; gap: 10px; }
    .wl-card-title { font-size: 15px; font-weight: 700; color: var(--text-primary, #0f172a); }
    .wl-card-sub { font-size: 11px; color: var(--text-secondary, #64748b); }
  `]
})
export class LoginComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  readonly api = inject(SopApiService);

  username = '';
  password = '';
  rememberSession = false;
  readonly showPwd = signal(false);
  readonly forgotOpen = signal(false);
  readonly loading = signal(false);
  readonly errorMsg = signal('');

  ngOnInit(): void {
    this.api.loadBrand();
    try {
      const saved = localStorage.getItem('terraplan_remember_user');
      if (saved) {
        this.username = saved;
        this.rememberSession = true;
      }
    } catch { /* ignore storage errors */ }
  }

  submit(): void {
    if (!this.username.trim() || !this.password.trim()) {
      this.errorMsg.set('Ingresa usuario y contraseña');
      return;
    }
    this.loading.set(true);
    this.errorMsg.set('');
    try {
      if (this.rememberSession) {
        localStorage.setItem('terraplan_remember_user', this.username.trim());
      } else {
        localStorage.removeItem('terraplan_remember_user');
      }
    } catch { /* ignore storage errors */ }
    this.auth.login(this.username.trim(), this.password.trim()).subscribe({
      next: () => {
        this.loading.set(false);
        this.router.navigateByUrl('/dashboard-sop');
      },
      error: err => {
        this.loading.set(false);
        this.errorMsg.set(err?.error?.detail || 'Credenciales incorrectas');
      },
    });
  }
}

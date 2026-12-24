import { Component, OnInit, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { SopApiService } from '../../core/services/sop-api.service';
import { TerraPlanLogoComponent } from '../../shared/terraplan-logo/terraplan-logo.component';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [FormsModule, TerraPlanLogoComponent],
  template: `
    <div class="login-split">
      <!-- Panel Izquierdo: Editorial / Agroindustrial Multi-Cultivo -->
      <aside class="login-hero" [class.whitelabel-hero]="api.isWhiteLabelCluster()" [attr.aria-label]="api.isWhiteLabelCluster() ? 'Presentación Regional Planning' : 'Presentación TerraPlan S&OP'">
        <div class="hero-overlay"></div>
        <div class="hero-content">
          <div class="hero-top">
            <span class="version-pill">
              {{ api.isWhiteLabelCluster() ? ((api.brand()?.app_title || 'Regional Planning') + ' · Clúster ' + (api.brand()?.cluster_fincas_total || 6) + ' Fincas') : 'TerraPlan S&OP · White-Label' }}
            </span>
          </div>

          <div class="hero-main">
            <div class="hero-brand-mark">
              @if (api.isWhiteLabelCluster()) {
                <span style="display:inline-flex; align-items:center; justify-content:center; width:44px; height:44px; border-radius:10px; background:var(--tp-brand-primary, #1f6f8b); color:#fff; font-weight:800; font-size:17px; flex-shrink:0;">
                  {{ api.brand()?.monogram || 'RP' }}
                </span>
                <div>
                  <h1 class="hero-title">{{ api.brand()?.app_title || 'Regional Planning' }}</h1>
                  <p class="hero-subtitle">{{ api.brand()?.app_subtitle || 'Planeación S&OP · Clúster 6 Fincas (Rosa, Clavel, Statice)' }}</p>
                </div>
              } @else {
                <img src="/assets/brand/terraplan/mark-square.png" alt="TerraPlan" width="44" height="44" style="border-radius: 10px; flex-shrink: 0;" />
                <div>
                  <h1 class="hero-title">TerraPlan S&amp;OP</h1>
                  <p class="hero-subtitle">Plataforma de Agro-Ingeniería y Planeación de Ventas y Operaciones</p>
                </div>
              }
            </div>
            <p class="hero-desc">
              Arquitectura unificada para conectar demanda comercial, capacidad biológica e infraestructura agrícola en operaciones multi-sede y multi-cultivo.
            </p>
            <div class="hero-pillars">
              <span>Balance Oferta vs. Plan</span>
              <span>Calibración Fenológica</span>
              <span>Operación &amp; MVA</span>
              <span>Gobernanza RBAC</span>
            </div>
          </div>

          <div class="hero-foot">
            <span>v2.6 · White-Label Enterprise Architecture · Multi-Sede &amp; Multi-Cultivo</span>
          </div>
        </div>
      </aside>

      <!-- Panel Derecho: Formulario de Acceso -->
      <main class="login-panel">
        <div class="login-card">
          <div class="card-brand-row">
            @if (api.isWhiteLabelCluster()) {
              <div style="display:flex; align-items:center; gap:10px;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:38px; height:38px; border-radius:9px; background:var(--tp-brand-primary, #1f6f8b); color:#fff; font-weight:800; font-size:15px; flex-shrink:0;">
                  {{ api.brand()?.monogram || 'RP' }}
                </span>
                <div>
                  <div style="font-size:15px; font-weight:700; color:var(--text-primary, #0f172a);">{{ api.brand()?.app_title || 'Regional Planning' }}</div>
                  <div style="font-size:11px; color:var(--text-secondary, #64748b);">{{ api.brand()?.app_subtitle || 'Planeación S&OP · Multi-Cultivo' }}</div>
                </div>
              </div>
            } @else {
              <app-terraplan-logo variant="stacked" [size]="40" />
            }
            @if (api.brand()?.nombre_comercial || api.brand()?.razon_social) {
              <span class="tenant-pill" [title]="api.brand()?.razon_social || api.brand()?.nombre_comercial || ''">
                Entorno: {{ api.brand()?.razon_social || api.brand()?.nombre_comercial }}
              </span>
            }
          </div>

          <div class="form-head">
            <h2>Iniciar Sesión</h2>
            <p>Ingresa tus credenciales corporativas para acceder al tablero S&amp;OP.</p>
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

          @if (api.isWhiteLabelCluster()) {
            <div class="login-credit">
              Acceso corporativo cifrado SSL · {{ api.brand()?.app_title || 'Regional Planning' }}
            </div>
          } @else {
            <div class="login-credit">
              <img src="/assets/brand/ingor/mark-precision.svg" alt="INGOR" width="16" height="16" style="vertical-align: -3px; margin-right: 5px;" />
              Acceso corporativo cifrado SSL · Powered by <strong>INGOR</strong>
            </div>
          }
        </div>
      </main>
    </div>
  `,
  styles: [`
    :host { display: block; min-height: 100vh; }
    .login-split {
      min-height: 100vh; display: grid; grid-template-columns: 1.08fr 0.92fr; background: var(--surface-canvas);
    }
    .login-hero {
      position: relative; background-image: url('/assets/brand/terraplan/banner-hero.jpg'); background-size: cover;
      background-position: center; display: flex; padding: clamp(28px, 4vw, 52px); color: #f8fafc; overflow: hidden;
    }
    .login-hero.whitelabel-hero {
      background-image: linear-gradient(135deg, #123c4d 0%, #1f6f8b 55%, #2f5e73 100%);
    }
    .hero-overlay {
      position: absolute; inset: 0; z-index: 1;
      background: linear-gradient(155deg, rgba(6, 28, 22, 0.88) 0%, rgba(11, 41, 34, 0.72) 52%, rgba(7, 19, 16, 0.92) 100%);
    }
    .hero-content {
      position: relative; z-index: 2; display: flex; flex-direction: column; justify-content: space-between; width: 100%; max-width: 560px;
    }
    .version-pill {
      display: inline-flex; align-items: center; padding: 5px 12px; border-radius: 9999px;
      font-size: 11.5px; font-weight: 600; letter-spacing: 0.02em; color: #a7f3d0;
      background: rgba(16, 185, 129, 0.16); border: 1px solid rgba(16, 185, 129, 0.38);
    }
    .hero-main { display: flex; flex-direction: column; gap: 18px; }
    .hero-brand-mark { display: flex; align-items: center; gap: 14px; }
    .hero-title { margin: 0; font-size: clamp(26px, 2.4vw, 34px); font-weight: 700; letter-spacing: -0.02em; color: #fff; line-height: 1.15; }
    .hero-subtitle { margin: 4px 0 0; font-size: 13px; font-weight: 500; color: #cbd5e1; }
    .hero-desc { margin: 0; font-size: 14.5px; line-height: 1.6; color: #e2e8f0; max-width: 490px; }
    .hero-pillars {
      display: flex; flex-wrap: wrap; gap: 8px;
      span {
        font-size: 11.5px; font-weight: 600; padding: 4px 10px; border-radius: 6px;
        background: rgba(255, 255, 255, 0.10); border: 1px solid rgba(255, 255, 255, 0.16); color: #f1f5f9;
      }
    }
    .hero-foot { font-size: 12px; color: #94a3b8; }
    .login-panel {
      display: flex; align-items: center; justify-content: center;
      padding: clamp(24px, 4vw, 48px); background: var(--surface-canvas);
    }
    .login-card {
      width: 100%; max-width: 460px; background: var(--surface-card);
      border: 1px solid var(--border-subtle); border-radius: 14px; padding: 28px 30px; box-shadow: var(--shadow-popover);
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

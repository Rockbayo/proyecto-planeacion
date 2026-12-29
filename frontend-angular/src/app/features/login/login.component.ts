import { Component, ElementRef, OnDestroy, OnInit, ViewChild, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';
import { SopApiService } from '../../core/services/sop-api.service';
import { BarcodeScannerService } from '../../core/services/barcode-scanner.service';
import { getApiBaseUrl, setApiBaseUrl } from '../../core/interceptors/api-base.interceptor';
import { TerraPlanLogoComponent } from '../../shared/terraplan-logo/terraplan-logo.component';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [FormsModule, TerraPlanLogoComponent],
  template: `
    <div class="login-split">
      <!-- Panel Izquierdo: Posicionamiento Comercial SaaS (Botanical Precision) -->
      <aside
        class="login-hero"
        [class.whitelabel-hero]="api.isWhiteLabelCluster()"
        [attr.aria-label]="api.isWhiteLabelCluster() ? 'Presentación Regional Planning' : 'Presentación TerraPlan'">
        <div class="hero-overlay"></div>
        <div class="hero-grid-pattern" aria-hidden="true"></div>
        <div class="hero-content">
          <div class="hero-top">
            <span class="version-pill">
              {{
                api.isWhiteLabelCluster()
                  ? ((api.brand()?.app_title || 'Regional Planning') + ' · Clúster ' + (api.brand()?.cluster_fincas_total || 6) + ' Fincas')
                  : 'TerraPlan · Agro S&OP & Execution Cloud'
              }}
            </span>
          </div>

          <div class="hero-main">
            <div class="hero-brand-mark">
              @if (api.isWhiteLabelCluster()) {
                <span class="wl-badge wl-badge-lg">
                  {{ api.brand()?.monogram || 'RP' }}
                </span>
                <div>
                  <h1 class="hero-title">{{ api.brand()?.app_title || 'Regional Planning' }}</h1>
                  <p class="hero-subtitle">{{ api.brand()?.app_subtitle || 'Planeación S&OP · Clúster 6 Fincas' }}</p>
                </div>
              } @else {
                <img src="/assets/brand/terraplan/mark-square.png" alt="TerraPlan" width="46" height="46" class="hero-mark-img" />
                <div>
                  <h1 class="hero-title">TerraPlan</h1>
                  <p class="hero-subtitle">Agro S&amp;OP &amp; Execution Cloud · Multi-Finca &amp; Multi-Cultivo</p>
                </div>
              }
            </div>

            <p class="hero-desc">
              @if (api.isWhiteLabelCluster()) {
                Arquitectura unificada para conectar demanda comercial, capacidad biológica e infraestructura agrícola en operaciones multi-sede y multi-cultivo.
              } @else {
                El cerebro S&amp;OP que convierte datos de campo y clima satelital en oferta exportable precisa — listo para conectarse a tu ERP actual o para operar 100% autónomo.
              }
            </p>

            <!-- Vista previa limpia de capacidades (sin prometer módulos no implementados) -->
            <div class="hero-preview-grid">
              <div class="preview-card">
                <span class="pc-kicker">Planeación S&amp;OP</span>
                <strong class="pc-title">Balance en 3 Tramos</strong>
                <span class="pc-sub">Campo vivo, pedidos firmes y plan maestro</span>
              </div>
              <div class="preview-card">
                <span class="pc-kicker">Inteligencia Agronómica</span>
                <strong class="pc-title">Calibración &amp; Clima GDD</strong>
                <span class="pc-sub">Curvas fenológicas ajustadas por sede</span>
              </div>
              <div class="preview-card">
                <span class="pc-kicker">Operación &amp; Campo</span>
                <strong class="pc-title">Capacidad &amp; Enraizamiento</strong>
                <span class="pc-sub">Control por bloque, nave y cama física</span>
              </div>
              <div class="preview-card">
                <span class="pc-kicker">Gobernanza</span>
                <strong class="pc-title">Clúster Multi-Finca</strong>
                <span class="pc-sub">Aislamiento por sede y control RBAC</span>
              </div>
            </div>
          </div>

          <div class="hero-foot">
            <span>Botanical Precision UI · Multi-Sede &amp; Multi-Cultivo</span>
          </div>
        </div>
      </aside>

      <!-- Panel Derecho: Formulario de Acceso -->
      <main class="login-panel">
        <div class="login-card">
          <div class="card-brand-row">
            @if (api.isWhiteLabelCluster()) {
              <div class="wl-card-brand">
                <span class="wl-badge">
                  {{ api.brand()?.monogram || 'RP' }}
                </span>
                <div>
                  <div class="wl-card-title">{{ api.brand()?.app_title || 'Regional Planning' }}</div>
                  <div class="wl-card-sub">{{ api.brand()?.app_subtitle || 'Planeación S&OP · Multi-Cultivo' }}</div>
                </div>
              </div>
            } @else {
              <app-terraplan-logo variant="stacked" [size]="42" />
            }
            @if (api.brand()?.nombre_comercial || api.brand()?.razon_social) {
              <span class="tenant-pill" [title]="api.brand()?.razon_social || api.brand()?.nombre_comercial || ''">
                Entorno: {{ api.brand()?.razon_social || api.brand()?.nombre_comercial }}
              </span>
            }
          </div>

          <div class="form-head">
            <h2>Iniciar Sesión</h2>
            <p>Ingresa tus credenciales para acceder a la nube S&amp;OP.</p>
          </div>

          <div class="auth-mode-tabs" role="tablist" aria-label="Método de ingreso">
            <button type="button" class="apex-btn" [class.primary]="authMode() === 'password'" (click)="authMode.set('password')">Contraseña</button>
            <button type="button" class="apex-btn" [class.primary]="authMode() === 'pin'" (click)="authMode.set('pin')">Ingreso Operario (PIN)</button>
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
              <span>{{ authMode() === 'pin' ? 'PIN Numérico (Campo)' : 'Contraseña' }}</span>
              <div class="inp-wrap">
                <svg class="inp-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                  <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                </svg>
                <input
                  [type]="showPwd() ? 'text' : 'password'"
                  [attr.inputmode]="authMode() === 'pin' ? 'numeric' : null"
                  name="password"
                  [(ngModel)]="password"
                  autocomplete="current-password"
                  [placeholder]="authMode() === 'pin' ? 'Ej. 1234' : '••••••••'"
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
                <span>Recordar usuario</span>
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
              {{ loading() ? 'Validando acceso...' : 'Ingresar a TerraPlan S&OP' }}
            </button>
          </form>

          <details class="srv-details" [open]="auth.isNativeApk()">
            <summary>Vincular Servidor (QR / Móvil)</summary>
            <div class="srv-row">
              <button type="button" class="apex-btn primary" (click)="toggleQrCam()">
                {{ qrScanning() ? 'Detener Cámara' : 'Escanear QR del Servidor' }}
              </button>
              <input
                type="url"
                name="apiServerUrl"
                [(ngModel)]="apiServerUrl"
                placeholder="Pega el QR o URL del servidor" />
              <button type="button" class="apex-btn" (click)="aplicarServidor()">Aplicar</button>
            </div>
            @if (qrScanning()) {
              <video #qrVideo autoplay playsinline muted class="srv-qr-video"></video>
            }
            @if (srvSavedMsg()) { <small class="srv-ok">{{ srvSavedMsg() }}</small> }
          </details>

          @if (api.isWhiteLabelCluster()) {
            <div class="login-credit">
              Acceso corporativo cifrado SSL · {{ api.brand()?.app_title || 'Regional Planning' }}
            </div>
          } @else {
            <div class="login-credit">
              <img src="/assets/brand/ingor/mark-precision.svg" alt="INGOR" width="16" height="16" class="credit-ico" />
              Acceso cifrado SSL · Powered by <strong>INGOR</strong>
            </div>
          }
        </div>
      </main>
    </div>
  `,
  styles: [`
    :host { display: block; min-height: 100vh; }
    .login-split { min-height: 100vh; display: grid; grid-template-columns: 1.12fr 0.88fr; background: var(--surface-canvas); }
    .login-hero {
      position: relative; background: url('/assets/brand/terraplan/banner-hero.jpg') center/cover;
      display: flex; padding: clamp(28px, 4vw, 52px); color: #f8fafc; overflow: hidden;
      &.whitelabel-hero { background: linear-gradient(135deg, #123c4d, #1f6f8b 55%, #2f5e73); }
    }
    .hero-overlay, .hero-grid-pattern { position: absolute; inset: 0; z-index: 1; }
    .hero-overlay { background: linear-gradient(150deg, rgba(11,18,16,.90), rgba(17,66,50,.82) 55%, rgba(11,18,16,.94)); }
    .hero-grid-pattern { opacity: .14; background-image: radial-gradient(rgba(255,255,255,.45) 1px, transparent 1px); background-size: 24px 24px; }
    .hero-content { position: relative; z-index: 2; display: flex; flex-direction: column; justify-content: space-between; width: 100%; max-width: 600px; gap: 24px; }
    .version-pill { display: inline-flex; padding: 5px 12px; border-radius: 99px; font-size: 11.5px; font-weight: 600; color: #a7f3d0; background: rgba(29,111,82,.28); border: 1px solid rgba(52,211,153,.35); }
    .hero-main { display: flex; flex-direction: column; gap: 20px; }
    .hero-brand-mark, .wl-card-brand { display: flex; align-items: center; gap: 12px; }
    .hero-mark-img { border-radius: 11px; flex-shrink: 0; box-shadow: 0 6px 18px rgba(0,0,0,.35); }
    .hero-title { margin: 0; font-size: clamp(28px, 2.5vw, 36px); font-weight: 800; letter-spacing: -.025em; color: #fff; line-height: 1.1; }
    .hero-subtitle { margin: 4px 0 0; font-size: 13px; color: #cbd5e1; }
    .hero-desc { margin: 0; font-size: 14.5px; line-height: 1.6; color: #e2e8f0; max-width: 520px; }
    .hero-preview-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
    .preview-card { display: flex; flex-direction: column; gap: 2px; padding: 10px 12px; border-radius: 10px; background: rgba(255,255,255,.07); border: 1px solid rgba(255,255,255,.14); }
    .pc-kicker { font-size: 10px; font-weight: 700; text-transform: uppercase; color: #6ee7b7; }
    .pc-title { font-size: 13px; font-weight: 700; color: #fff; }
    .pc-sub { font-size: 11px; color: #cbd5e1; }
    .hero-foot { font-size: 11.5px; color: #94a3b8; }
    .login-panel { display: flex; align-items: center; justify-content: center; padding: clamp(20px, 3.5vw, 44px); background: var(--surface-canvas); }
    .login-card { width: 100%; max-width: 430px; background: var(--surface-card); border: 1px solid var(--border-subtle); border-radius: 16px; padding: 26px 28px; box-shadow: var(--shadow-popover); }
    .card-brand-row { display: flex; flex-direction: column; align-items: center; gap: 10px; padding-bottom: 14px; margin-bottom: 14px; border-bottom: 1px solid var(--border-hairline); }
    .tenant-pill { font-size: 11.5px; font-weight: 600; color: var(--text-secondary); background: var(--surface-subtle); border: 1px solid var(--border-subtle); border-radius: 99px; padding: 3px 10px; max-width: 100%; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .form-head { margin-bottom: 10px; h2 { margin: 0; font-size: 20px; font-weight: 700; color: var(--text-primary); } p { margin: 4px 0 0; font-size: 12.5px; color: var(--text-secondary); } }
    .auth-mode-tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 12px; button { justify-content: center; } }
    .login-form { display: flex; flex-direction: column; gap: 12px; }
    .fld { display: flex; flex-direction: column; gap: 5px; font-size: 12px; font-weight: 600; color: var(--text-secondary); }
    .inp-wrap { position: relative; display: flex; align-items: center; input { width: 100%; height: 40px; background: var(--surface-subtle); border: 1px solid var(--border-strong); color: var(--text-primary); border-radius: 9px; padding: 0 36px; font-size: 13.5px; outline: none; &:focus { border-color: var(--apex-primary); box-shadow: 0 0 0 3px color-mix(in srgb, var(--apex-primary) 18%, transparent); } } }
    .inp-ico { position: absolute; left: 11px; width: 16px; height: 16px; color: var(--text-muted); pointer-events: none; }
    .pwd-toggle { position: absolute; right: 8px; background: none; border: 0; padding: 4px; color: var(--text-muted); cursor: pointer; display: inline-flex; border-radius: 6px; svg { width: 16px; height: 16px; } &:hover { color: var(--text-primary); } }
    .form-opts { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 12px; }
    .remember-chk { display: inline-flex; align-items: center; gap: 6px; color: var(--text-secondary); cursor: pointer; input { accent-color: var(--apex-primary); } }
    .forgot-link { background: none; border: 0; padding: 0; font-size: 12px; font-weight: 600; color: var(--apex-primary); cursor: pointer; &:hover { text-decoration: underline; } }
    .info-box, .err-box { padding: 8px 10px; border-radius: 8px; font-size: 12px; }
    .info-box { background: var(--surface-subtle); border: 1px solid var(--border-subtle); color: var(--text-secondary); }
    .err-box { font-weight: 500; background: var(--danger-bg); border: 1px solid var(--danger-border); color: var(--danger-text); }
    .login-btn { width: 100%; height: 42px; font-size: 13.5px; justify-content: center; }
    .login-credit { text-align: center; font-size: 11.5px; color: var(--text-muted); margin-top: 12px; padding-top: 10px; border-top: 1px solid var(--border-hairline); }
    .credit-ico { vertical-align: -3px; margin-right: 5px; }
    .wl-card-title { font-size: 15px; font-weight: 700; color: var(--text-primary); }
    .wl-card-sub { font-size: 11px; color: var(--text-secondary); }
    @media (max-width: 960px) { .login-split { grid-template-columns: 1fr; } .login-hero { min-height: 220px; padding: 20px; } .hero-preview-grid { display: none; } }
  `]
})
export class LoginComponent implements OnInit, OnDestroy {
  readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  readonly api = inject(SopApiService);
  private readonly scanner = inject(BarcodeScannerService);

  @ViewChild('qrVideo') qrVideo?: ElementRef<HTMLVideoElement>;
  private qrStream: MediaStream | null = null;
  private qrTimer: any = null;

  username = '';
  password = '';
  rememberSession = false;
  apiServerUrl = getApiBaseUrl();
  readonly showPwd = signal(false);
  readonly authMode = signal<'password' | 'pin'>('password');
  readonly forgotOpen = signal(false);
  readonly loading = signal(false);
  readonly errorMsg = signal('');
  readonly srvSavedMsg = signal('');
  readonly qrScanning = signal(false);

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
    const req$ = this.authMode() === 'pin'
      ? this.auth.loginPin(this.username.trim(), this.password.trim())
      : this.auth.login(this.username.trim(), this.password.trim());
    req$.subscribe({
      next: () => {
        this.loading.set(false);
        this.router.navigateByUrl(this.auth.isMovilOnly() ? '/movil' : '/dashboard-sop');
      },
      error: err => {
        this.loading.set(false);
        this.errorMsg.set(err?.error?.detail || 'Credenciales incorrectas');
      },
    });
  }

  aplicarServidor(): void {
    const clean = setApiBaseUrl(this.apiServerUrl);
    this.apiServerUrl = clean;
    this.srvSavedMsg.set(clean ? `Conectado a ${clean}` : 'Usando origen local por defecto');
    this.api.loadBrand();
  }

  async toggleQrCam(): Promise<void> {
    if (this.qrScanning()) {
      this.stopQrCam();
      return;
    }
    if (this.scanner.isNative()) {
      try {
        const code = await this.scanner.scanNative('qr');
        if (code) {
          this.apiServerUrl = code;
          this.aplicarServidor();
        }
      } catch (err: any) {
        this.srvSavedMsg.set(err?.message || 'No se pudo abrir la cámara nativa.');
      }
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      this.srvSavedMsg.set('Cámara no disponible; pega el enlace QR arriba.');
      return;
    }
    try {
      this.qrStream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } });
      this.qrScanning.set(true);
      setTimeout(() => {
        const videoEl = this.qrVideo?.nativeElement;
        if (videoEl && this.qrStream) {
          videoEl.srcObject = this.qrStream;
          const Detector = (window as any).BarcodeDetector;
          if (!Detector) return;
          const detector = new Detector({ formats: ['qr_code'] });
          this.qrTimer = setInterval(async () => {
            if (!this.qrScanning() || videoEl.readyState < 2) return;
            try {
              const codes = await detector.detect(videoEl);
              if (codes?.length && codes[0]?.rawValue) {
                this.stopQrCam();
                this.apiServerUrl = codes[0].rawValue;
                this.aplicarServidor();
              }
            } catch {}
          }, 350);
        }
      }, 50);
    } catch {
      this.srvSavedMsg.set('No se pudo acceder a la cámara.');
    }
  }

  private stopQrCam(): void {
    clearInterval(this.qrTimer);
    this.qrTimer = null;
    if (this.qrStream) {
      this.qrStream.getTracks().forEach(t => t.stop());
      this.qrStream = null;
    }
    this.qrScanning.set(false);
  }

  ngOnDestroy(): void {
    this.stopQrCam();
  }
}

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
    <div class="login-wrap">
      <div class="login-card">
        <div class="login-brand">
          @if (api.brand()?.logo_disponible) {
            <div class="brand-logo-hero">
              <img [src]="api.brand()!.logo_url" alt="Logo Empresa" />
            </div>
            <p class="brand-sub-only">{{ api.brand()?.app_title || 'Agro-S&OP Intelligence' }}</p>
          } @else {
            <div class="hex-box" style="background:transparent; padding:0;">
              <app-terraplan-logo [size]="60" />
            </div>
            <div>
              <h1>{{ api.brand()?.nombre_comercial || 'TerraPlan' }}</h1>
              <p>{{ api.brand()?.app_title || 'Agro-S&OP Intelligence' }}</p>
            </div>
          }
        </div>

        <form (ngSubmit)="submit()" class="login-form">
          <label class="fld">
            <span>Usuario</span>
            <input type="text" name="username" [(ngModel)]="username" autocomplete="username" placeholder="Ingresa tu usuario" required />
          </label>
          <label class="fld">
            <span>Contraseña</span>
            <input type="password" name="password" [(ngModel)]="password" autocomplete="current-password" placeholder="••••••••" required />
          </label>

          @if (errorMsg()) {
            <div class="err-box">{{ errorMsg() }}</div>
          }

          <button type="submit" class="apex-btn apex-btn-primary login-btn" [disabled]="loading()">
            {{ loading() ? 'Validando acceso...' : 'Ingresar al Sistema S&OP' }}
          </button>
          <div class="login-credit" style="opacity:0.72;">Powered by <strong>INGOR</strong> · Data Science &amp; Demand Planning</div>
        </form>
      </div>
    </div>
  `,
  styles: [`
    .login-wrap {
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: radial-gradient(circle at 20% 20%, rgba(249, 115, 22, 0.12), transparent 45%), var(--apex-bg);
      padding: 20px;
    }
    .login-card {
      width: 100%;
      max-width: 400px;
      background: var(--apex-card);
      border: 1px solid var(--apex-border);
      border-radius: 14px;
      padding: 28px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
    }
    .login-brand {
      display: flex;
      flex-direction: column;
      align-items: center;
      text-align: center;
      gap: 8px;
      margin-bottom: 22px;
      h1 { margin: 0; font-size: 18px; font-weight: 700; color: var(--apex-fg); }
      p { margin: 2px 0 0; font-size: 11.5px; color: var(--apex-muted-fg); letter-spacing: 0.03em; }
    }
    .brand-logo-hero {
      width: 100%;
      max-width: 240px;
      height: 82px;
      border-radius: 12px;
      background: #ffffff;
      padding: 6px 12px;
      display: flex;
      align-items: center;
      justify-content: center;
      img { max-width: 100%; max-height: 100%; object-fit: contain; display: block; }
    }
    .brand-sub-only { font-size: 11.5px; font-weight: 500; color: var(--apex-muted-fg); letter-spacing: 0.04em; }
    .hex-box {
      width: 64px; height: 64px; border-radius: 14px; background: #fff;
      display: grid; place-items: center; flex-shrink: 0;
    }
    .login-form { display: flex; flex-direction: column; gap: 14px; }
    .fld {
      display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--apex-muted-fg);
      input {
        background: var(--apex-muted); border: 1px solid var(--apex-border); color: var(--apex-fg);
        border-radius: 8px; padding: 9px 12px; font-size: 13.5px; outline: none;
        &:focus { border-color: var(--apex-primary); }
      }
    }
    .err-box {
      padding: 8px 10px; border-radius: 7px; font-size: 12px;
      background: rgba(239, 68, 68, 0.14); border: 1px solid rgba(239, 68, 68, 0.4); color: #fca5a5;
    }
    .login-btn { width: 100%; padding: 10px; font-size: 13.5px; margin-top: 4px; justify-content: center; }
    .login-credit { text-align: center; font-size: 11px; color: var(--apex-muted-fg); margin-top: 8px; strong { color: var(--apex-fg); font-weight: 600; } }
  `]
})
export class LoginComponent implements OnInit {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  readonly api = inject(SopApiService);

  ngOnInit(): void {
    this.api.loadBrand();
  }

  username = '';
  password = '';
  readonly loading = signal(false);
  readonly errorMsg = signal('');

  submit(): void {
    if (!this.username.trim() || !this.password.trim()) {
      this.errorMsg.set('Ingresa usuario y contraseña');
      return;
    }
    this.loading.set(true);
    this.errorMsg.set('');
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

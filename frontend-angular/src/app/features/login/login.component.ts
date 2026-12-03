import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../../core/services/auth.service';

@Component({
  selector: 'app-login',
  standalone: true,
  imports: [FormsModule],
  template: `
    <div class="login-wrap">
      <div class="login-card">
        <div class="login-brand">
          <div class="hex-box">
            <svg viewBox="0 0 36 36" width="32" height="32" fill="none">
              <polygon points="18,2 32,10 32,26 18,34 4,26 4,10" stroke="#0b132b" stroke-width="2.4" fill="#ffffff"/>
              <path d="M10 23C14 23 18 19 25 11" stroke="#f97316" stroke-width="2.4" stroke-linecap="round"/>
              <line x1="12" y1="12" x2="12" y2="23" stroke="#0b132b" stroke-width="1.6"/>
              <line x1="12" y1="12" x2="19" y2="9" stroke="#0b132b" stroke-width="1.6"/>
              <line x1="12" y1="18" x2="19" y2="16" stroke="#0b132b" stroke-width="1.6"/>
              <circle cx="12" cy="12" r="2.2" fill="#f97316" stroke="#0b132b" stroke-width="1.2"/>
              <circle cx="12" cy="23" r="2.2" fill="#f97316" stroke="#0b132b" stroke-width="1.2"/>
              <circle cx="19" cy="9" r="2.2" fill="#f97316" stroke="#0b132b" stroke-width="1.2"/>
              <circle cx="20" cy="17" r="2.2" fill="#f97316" stroke="#0b132b" stroke-width="1.2"/>
            </svg>
          </div>
          <div>
            <h1>INGOR Planning S&amp;OP</h1>
            <p>Data Science · Demand Planning · Enterprise</p>
          </div>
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
      align-items: center;
      gap: 12px;
      margin-bottom: 22px;
      h1 { margin: 0; font-size: 18px; font-weight: 700; color: var(--apex-fg); }
      p { margin: 2px 0 0; font-size: 11px; color: var(--apex-muted-fg); }
    }
    .hex-box {
      width: 44px; height: 44px; border-radius: 10px; background: #fff;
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
  `]
})
export class LoginComponent {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);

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

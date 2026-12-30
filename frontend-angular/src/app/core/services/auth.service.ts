import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';

export interface AuthUser {
  id: number;
  username: string;
  nombre: string;
  rol: string;
  sede_codigo?: string;
  modulos: string[];
}

const TOKEN_KEY = 'ingor_sop_token';
const USER_KEY = 'ingor_sop_user';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly http = inject(HttpClient);
  private readonly router = inject(Router);

  readonly token = signal<string | null>(this.readToken());
  readonly user = signal<AuthUser | null>(this.readUser());
  readonly isAuthenticated = computed(() => !!this.token() && !!this.user());
  readonly isSuperAdmin = computed(() =>
    ['super admin', 'superadmin', 'super administrador'].includes((this.user()?.rol || '').toLowerCase().trim())
  );
  readonly isAdmin = computed(() => {
    const rol = (this.user()?.rol || '').toLowerCase().trim();
    return ['super admin', 'superadmin', 'super administrador', 'admin', 'administrador', 'administrator', 'root'].includes(rol);
  });
  readonly isNativeApk = computed(() =>
    typeof window !== 'undefined' && !!(window as any).Capacitor?.isNativePlatform?.()
  );
  readonly isMovilOnly = computed(() => {
    if (this.isNativeApk()) return true;
    if (this.isAdmin()) return false;
    const mods = this.user()?.modulos || [];
    return mods.length > 0 && mods.every(m => m === 'App Móvil / Captura en Campo (APK)' || m.startsWith('App Móvil:'));
  });
  readonly initials = computed(() => {
    const n = (this.user()?.nombre || this.user()?.username || 'OR').trim();
    const parts = n.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
    return n.slice(0, 2).toUpperCase();
  });

  private readToken(): string | null {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  }

  private readUser(): AuthUser | null {
    try {
      const raw = localStorage.getItem(USER_KEY);
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  hasModule(moduleName: string): boolean {
    const u = this.user();
    if (!u) return false;
    const rol = (u.rol || '').toLowerCase().trim();
    if (['super admin', 'superadmin', 'super administrador', 'admin', 'administrador', 'administrator', 'root'].includes(rol)) return true;
    const mods = u.modulos || [];
    if (moduleName === 'App Móvil / Captura en Campo (APK)') {
      return mods.includes(moduleName) || mods.some(m => m.startsWith('App Móvil:'));
    }
    return mods.includes(moduleName);
  }

  hasMovilTab(subModule: string): boolean {
    const u = this.user();
    if (!u) return false;
    if (this.isAdmin()) return true;
    const mods = u.modulos || [];
    const hasGranular = mods.some(m => m.startsWith('App Móvil:'));
    if (hasGranular) return mods.includes(subModule);
    return mods.includes('App Móvil / Captura en Campo (APK)');
  }

  login(username: string, password: string, rememberMe = false): Observable<{ access_token: string; user: AuthUser }> {
    const canal = this.isNativeApk() ? 'apk' : 'web';
    return this.http.post<{ access_token: string; user: AuthUser }>('/api/auth/login', { username, password, canal, remember_me: rememberMe }).pipe(
      tap(res => {
        this.token.set(res.access_token);
        this.user.set(res.user);
        try {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          localStorage.setItem(USER_KEY, JSON.stringify(res.user));
        } catch {}
      })
    );
  }

  loginPin(username: string, pin: string): Observable<{ access_token: string; user: AuthUser }> {
    return this.http.post<{ access_token: string; user: AuthUser }>('/api/campo/movil-pin', { username, pin }).pipe(
      tap(res => {
        this.token.set(res.access_token);
        this.user.set(res.user);
        try {
          localStorage.setItem(TOKEN_KEY, res.access_token);
          localStorage.setItem(USER_KEY, JSON.stringify(res.user));
        } catch {}
      })
    );
  }

  logout(callApi = true): void {
    const tok = this.token();
    if (callApi && tok) {
      this.http.post('/api/auth/logout', {}).subscribe({ error: () => {} });
    }
    this.token.set(null);
    this.user.set(null);
    try {
      localStorage.removeItem(TOKEN_KEY);
      localStorage.removeItem(USER_KEY);
    } catch {}
    this.router.navigateByUrl('/login');
  }

  checkSession(): void {
    if (!this.token()) return;
    this.http.get('/api/auth/me').subscribe({ error: () => {} });
  }
}

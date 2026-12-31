import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, shareReplay, tap } from 'rxjs';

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
  // UX-AUDIT-01: quién puede descargar/restaurar el respaldo de la BD, evaluado sobre la
  // sede ACTIVA (la que viaja en el request), espejo exacto del middleware (api/main.py:195-209):
  //  - /parametrizacion/backup con sede CH o ALL => solo Super Admin.
  //  - otra sede => Super Admin, o Administrador cuya sede sea ALL o coincida con la activa.
  // No es un computed sin argumentos porque depende de la sede activa del momento; el componente
  // lo envuelve en un computed que lee la señal de sede activa para que reaccione al cambiar de finca.
  puedeGestionarBackup(sedeActiva: string | null | undefined): boolean {
    const u = this.user();
    if (!u) return false;
    if (this.isSuperAdmin()) return true;
    if (!this.isAdmin()) return false;
    const activa = (sedeActiva || '').toUpperCase().trim();
    if (activa === '' || activa === 'CH' || activa === 'ALL') return false;
    const su = (u.sede_codigo || '').toUpperCase().trim();
    return su === 'ALL' || su === activa;
  }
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

  private meInFlight$: Observable<any> | null = null;
  private meLastCheckedAt = 0;

  checkSession(): void {
    if (!this.token()) return;
    const now = Date.now();
    if (this.meInFlight$ && now - this.meLastCheckedAt < 15000) {
      this.meInFlight$.subscribe({ error: () => {} });
      return;
    }
    this.meLastCheckedAt = now;
    this.meInFlight$ = this.http.get('/api/auth/me').pipe(
      shareReplay(1),
    );
    this.meInFlight$.subscribe({ error: () => { this.meInFlight$ = null; } });
  }
}

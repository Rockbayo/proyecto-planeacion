import { HttpInterceptorFn, HttpResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, tap, throwError, timeout } from 'rxjs';
import { AuthService } from '../services/auth.service';
import { ApiCacheService } from '../services/api-cache.service';

const READONLY_POST_PATHS = ['/api/auth/login', '/api/pedido-mva/mensual'];

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const cache = inject(ApiCacheService);
  const tok = auth.token();
  const isAuthLogin = req.url.includes('/api/auth/login');
  let sedeHdr = 'CH';
  try {
    sedeHdr = (localStorage.getItem('tp_sede_id') || 'CH').trim().toUpperCase() || 'CH';
  } catch { /* ignore */ }
  const isApi = req.url.includes('/api');
  const headers: Record<string, string> = {};
  if (isApi && !isAuthLogin) {
    headers['X-Sede-Id'] = sedeHdr;
    if (tok) headers['Authorization'] = `Bearer ${tok}`;
  }
  const cloned = Object.keys(headers).length ? req.clone({ setHeaders: headers }) : req;

  const isMutation = ['POST', 'PUT', 'PATCH', 'DELETE'].includes(req.method) &&
    !READONLY_POST_PATHS.some((p) => req.url.includes(p));

  return next(cloned).pipe(
    timeout(120000),
    tap((ev) => {
      if (isMutation && ev instanceof HttpResponse) {
        cache.invalidateAll();
      }
    }),
    catchError((err) => {
      if (err?.name === 'TimeoutError') {
        cache.notifyError('Tiempo de espera agotado (120s) al comunicarse con el servidor S&OP.');
      } else if (err?.status === 401 && !isAuthLogin) {
        cache.invalidateAll();
        auth.logout(false);
      } else if (err?.status === 0 || (err?.status >= 500 && err?.status < 600)) {
        cache.notifyError(err?.error?.detail || 'Error de conexión con el servidor S&OP. Reintenta en unos segundos.');
      }
      return throwError(() => err);
    }),
  );
};

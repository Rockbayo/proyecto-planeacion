import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, throwError } from 'rxjs';
import { AuthService } from '../services/auth.service';

export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const tok = auth.token();
  const isAuthLogin = req.url.includes('/api/auth/login');
  const cloned = tok && req.url.includes('/api') && !isAuthLogin
    ? req.clone({ setHeaders: { Authorization: `Bearer ${tok}` } })
    : req;

  return next(cloned).pipe(
    catchError(err => {
      if (err?.status === 401 && !isAuthLogin) {
        auth.logout(false);
      }
      return throwError(() => err);
    })
  );
};

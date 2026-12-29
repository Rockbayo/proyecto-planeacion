import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

export const authGuard: CanActivateFn = (route) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.isAuthenticated()) {
    return router.createUrlTree(['/login']);
  }
  const targetPath = route.routeConfig?.path || '';
  if ((auth.isNativeApk() || auth.isMovilOnly()) && targetPath !== 'movil') {
    return router.createUrlTree(['/movil']);
  }
  const mod = route.data?.['module'] as string | undefined;
  if (mod && !auth.hasModule(mod)) {
    return router.createUrlTree([auth.isMovilOnly() ? '/movil' : '/dashboard-sop']);
  }
  return true;
};

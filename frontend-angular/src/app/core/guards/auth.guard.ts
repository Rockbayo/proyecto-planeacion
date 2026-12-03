import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

export const authGuard: CanActivateFn = (route) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (!auth.isAuthenticated()) {
    return router.createUrlTree(['/login']);
  }
  const mod = route.data?.['module'] as string | undefined;
  if (mod && !auth.hasModule(mod)) {
    return router.createUrlTree(['/dashboard-sop']);
  }
  return true;
};

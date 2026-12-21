import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';

import { AuthService } from './auth.service';

export const ownerGuard: CanActivateFn = () => {
  const auth = inject(AuthService);
  const router = inject(Router);

  if (auth.isHotelOwner()) {
    return true;
  }

  return router.createUrlTree(['/login'], {
    queryParams: { returnUrl: '/owner/dashboard' },
  });
};

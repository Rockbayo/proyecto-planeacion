import { HttpInterceptorFn } from '@angular/common/http';

const API_BASE_KEY = 'terraplan_api_base_url';

export function getApiBaseUrl(): string {
  try {
    return String(localStorage.getItem(API_BASE_KEY) || '').trim().replace(/\/+$/, '');
  } catch {
    return '';
  }
}

export function setApiBaseUrl(url: string): string {
  const clean = String(url || '').trim().replace(/\/+$/, '');
  try {
    if (clean) {
      localStorage.setItem(API_BASE_KEY, clean);
    } else {
      localStorage.removeItem(API_BASE_KEY);
    }
  } catch { /* ignore storage errors */ }
  return clean;
}

export const apiBaseInterceptor: HttpInterceptorFn = (req, next) => {
  const base = getApiBaseUrl();
  if (base && req.url.startsWith('/api')) {
    return next(req.clone({ url: `${base}${req.url}` }));
  }
  return next(req);
};

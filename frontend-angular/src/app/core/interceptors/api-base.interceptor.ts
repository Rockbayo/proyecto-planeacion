import { HttpInterceptorFn } from '@angular/common/http';

const API_BASE_KEY = 'terraplan_api_base_url';

export function getApiBaseUrl(): string {
  try {
    return String(localStorage.getItem(API_BASE_KEY) || '').trim().replace(/\/+$/, '');
  } catch {
    return '';
  }
}

export function parseServerQrPayload(raw: string): string {
  const txt = String(raw || '').trim();
  if (!txt) return '';
  if (txt.toLowerCase().startsWith('terraplan://')) {
    try {
      const qIdx = txt.indexOf('?');
      if (qIdx >= 0) {
        const params = new URLSearchParams(txt.slice(qIdx + 1));
        const api = (params.get('api') || params.get('url') || '').trim();
        if (api) return api.replace(/\/+$/, '');
      }
    } catch { /* fallback below */ }
  }
  return txt.replace(/\/+$/, '');
}

export function setApiBaseUrl(url: string): string {
  const clean = parseServerQrPayload(url);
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

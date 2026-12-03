import { Injectable, signal } from '@angular/core';
import { Observable, catchError, shareReplay, throwError } from 'rxjs';

@Injectable({ providedIn: 'root' })
export class ApiCacheService {
  private readonly store = new Map<string, Observable<unknown>>();
  readonly globalError = signal<string | null>(null);
  private errTimer: ReturnType<typeof setTimeout> | null = null;

  getOrSet<T>(key: string, loader: () => Observable<T>): Observable<T> {
    const hit = this.store.get(key) as Observable<T> | undefined;
    if (hit) return hit;

    const obs$ = loader().pipe(
      catchError((err) => {
        this.store.delete(key);
        return throwError(() => err);
      }),
      shareReplay(1),
    );
    this.store.set(key, obs$);
    return obs$;
  }

  invalidateAll(): void {
    this.store.clear();
  }

  notifyError(message: string): void {
    this.globalError.set(message);
    if (this.errTimer) clearTimeout(this.errTimer);
    this.errTimer = setTimeout(() => this.globalError.set(null), 5000);
  }

  clearError(): void {
    this.globalError.set(null);
  }
}

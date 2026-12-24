import { Injectable, signal } from '@angular/core';

export type ToastKind = 'success' | 'warning' | 'error' | 'info';

export interface ToastItem {
  id: number;
  message: string;
  kind: ToastKind;
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  private nextId = 1;
  readonly items = signal<ToastItem[]>([]);

  show(message: string, kind: ToastKind = 'info', durationMs?: number): void {
    const clean = String(message || '').trim();
    if (!clean) return;
    const id = this.nextId++;
    this.items.update((list) => [...list.slice(-3), { id, message: clean, kind }]);
    const ttl = durationMs ?? (kind === 'error' ? 6000 : 4200);
    if (ttl > 0 && typeof setTimeout !== 'undefined') {
      setTimeout(() => this.dismiss(id), ttl);
    }
  }

  success(message: string): void {
    this.show(message, 'success');
  }

  warning(message: string): void {
    this.show(message, 'warning');
  }

  error(message: string): void {
    this.show(message, 'error');
  }

  dismiss(id: number): void {
    this.items.update((list) => list.filter((t) => t.id !== id));
  }
}

import { Injectable, signal } from '@angular/core';

export interface ConfirmModalState {
  mode: 'confirm' | 'prompt';
  title: string;
  message: string;
  confirmText: string;
  cancelText: string;
  danger: boolean;
  placeholder: string;
  minLength: number;
  resolve: (val: any) => void;
}

@Injectable({ providedIn: 'root' })
export class ConfirmModalService {
  readonly state = signal<ConfirmModalState | null>(null);

  confirm(opts: {
    title: string;
    message: string;
    confirmText?: string;
    cancelText?: string;
    danger?: boolean;
  }): Promise<boolean> {
    return new Promise<boolean>((resolve) => {
      this.state.set({
        mode: 'confirm',
        title: opts.title,
        message: opts.message,
        confirmText: opts.confirmText ?? 'Confirmar',
        cancelText: opts.cancelText ?? 'Cancelar',
        danger: !!opts.danger,
        placeholder: '',
        minLength: 0,
        resolve,
      });
    });
  }

  prompt(opts: {
    title: string;
    message: string;
    placeholder?: string;
    minLength?: number;
    confirmText?: string;
    cancelText?: string;
  }): Promise<string | null> {
    return new Promise<string | null>((resolve) => {
      this.state.set({
        mode: 'prompt',
        title: opts.title,
        message: opts.message,
        confirmText: opts.confirmText ?? 'Continuar',
        cancelText: opts.cancelText ?? 'Cancelar',
        danger: false,
        placeholder: opts.placeholder ?? 'Escribe aquí...',
        minLength: opts.minLength ?? 0,
        resolve,
      });
    });
  }

  close(result: boolean | string | null): void {
    const cur = this.state();
    this.state.set(null);
    if (cur) cur.resolve(result);
  }
}

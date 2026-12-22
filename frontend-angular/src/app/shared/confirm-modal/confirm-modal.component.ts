import { Component, HostListener, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ConfirmModalService } from './confirm-modal.service';

@Component({
  selector: 'app-confirm-modal',
  standalone: true,
  imports: [FormsModule],
  template: `
    @if (svc.state(); as s) {
      <div class="cm-backdrop" (click)="cancel()">
        <div class="cm-dialog apex-card" role="dialog" aria-modal="true" (click)="$event.stopPropagation()">
          <h4 class="cm-title">{{ s.title }}</h4>
          <p class="cm-msg">{{ s.message }}</p>

          @if (s.mode === 'prompt') {
            <textarea
              class="cm-input"
              rows="3"
              [ngModel]="inputVal()"
              (ngModelChange)="onInput($event)"
              [placeholder]="s.placeholder"
              autofocus></textarea>
            @if (errMsg()) {
              <div class="cm-err">{{ errMsg() }}</div>
            }
          }

          <div class="cm-actions">
            <button type="button" class="apex-btn" (click)="cancel()">{{ s.cancelText }}</button>
            <button
              type="button"
              class="apex-btn"
              [class.primary]="!s.danger"
              [class.cm-danger]="s.danger"
              (click)="accept()">
              {{ s.confirmText }}
            </button>
          </div>
        </div>
      </div>
    }
  `,
  styles: [`
    .cm-backdrop {
      position: fixed;
      inset: 0;
      z-index: 9999;
      background: var(--modal-backdrop);
      backdrop-filter: blur(2px);
      display: grid;
      place-items: center;
      padding: 16px;
    }
    .cm-dialog {
      width: 100%;
      max-width: 440px;
      padding: 20px;
      display: flex;
      flex-direction: column;
      gap: 12px;
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.35);
    }
    .cm-title {
      margin: 0;
      font-size: 15px;
      font-weight: 700;
      color: var(--apex-fg);
    }
    .cm-msg {
      margin: 0;
      font-size: 12.5px;
      line-height: 1.45;
      color: var(--apex-muted-fg);
      white-space: pre-line;
    }
    .cm-input {
      width: 100%;
      box-sizing: border-box;
      border-radius: 8px;
      border: 1px solid var(--apex-border);
      background: var(--apex-muted);
      color: var(--apex-fg);
      padding: 9px 11px;
      font-family: inherit;
      font-size: 12.5px;
      resize: vertical;
      outline: none;
      &:focus { border-color: var(--apex-primary); }
    }
    .cm-err {
      font-size: 11.5px;
      color: var(--state-danger-fg);
      font-weight: 500;
    }
    .cm-actions {
      display: flex;
      justify-content: flex-end;
      gap: 8px;
      margin-top: 4px;
    }
    .cm-danger {
      background: var(--tp-state-danger) !important;
      border-color: var(--tp-state-danger) !important;
      color: var(--btn-primary-fg) !important;
    }
  `],
})
export class ConfirmModalComponent {
  readonly svc = inject(ConfirmModalService);
  readonly inputVal = signal('');
  readonly errMsg = signal('');

  @HostListener('document:keydown.escape')
  onEsc(): void {
    if (this.svc.state()) this.cancel();
  }

  onInput(val: string): void {
    this.inputVal.set(val);
    if (this.errMsg()) this.errMsg.set('');
  }

  cancel(): void {
    const s = this.svc.state();
    this.inputVal.set('');
    this.errMsg.set('');
    this.svc.close(s?.mode === 'prompt' ? null : false);
  }

  accept(): void {
    const s = this.svc.state();
    if (!s) return;
    if (s.mode === 'prompt') {
      const txt = this.inputVal().trim();
      if (s.minLength > 0 && txt.length < s.minLength) {
        this.errMsg.set(`Ingresa al menos ${s.minLength} caracteres.`);
        return;
      }
      this.inputVal.set('');
      this.errMsg.set('');
      this.svc.close(txt);
      return;
    }
    this.svc.close(true);
  }
}

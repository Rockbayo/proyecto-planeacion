import { ChangeDetectionStrategy, Component, ElementRef, EventEmitter, HostListener, Input, Output, ViewChild, computed, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

export interface PaletteCommand {
  id: string;
  group: 'Módulos' | 'Fincas' | 'Acciones';
  label: string;
  hint: string;
  action: () => void;
}

@Component({
  selector: 'app-command-palette',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [FormsModule],
  template: `
    @if (open()) {
      <div class="cmd-backdrop" (click)="close()" role="dialog" aria-modal="true" aria-label="Paleta de comandos">
        <div class="cmd-modal" (click)="$event.stopPropagation()">
          <div class="cmd-search-row">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>
            </svg>
            <input
              #cmdInput
              type="text"
              class="cmd-input"
              placeholder="Buscar módulo, finca o acción rápida..."
              [ngModel]="query()"
              (ngModelChange)="onQuery($event)"
              (keydown)="onKeydown($event)" />
            <kbd class="cmd-esc" (click)="close()">ESC</kbd>
          </div>

          <div class="cmd-results">
            @if (filtered().length === 0) {
              <div class="cmd-empty">Sin coincidencias para "{{ query() }}"</div>
            } @else {
              @for (cmd of filtered(); track cmd.id; let idx = $index) {
                <button
                  type="button"
                  class="cmd-item"
                  [class.selected]="idx === selectedIndex()"
                  (mouseenter)="selectedIndex.set(idx)"
                  (click)="run(cmd)">
                  <div class="cmd-item-main">
                    <span class="cmd-badge">{{ cmd.group }}</span>
                    <span class="cmd-label">{{ cmd.label }}</span>
                  </div>
                  <span class="cmd-hint">{{ cmd.hint }}</span>
                </button>
              }
            }
          </div>
        </div>
      </div>
    }
  `,
  styles: [`
    .cmd-backdrop {
      position: fixed; inset: 0; z-index: 120; background: var(--modal-backdrop);
      backdrop-filter: blur(4px); display: flex; align-items: flex-start;
      justify-content: center; padding-top: min(14vh, 110px);
    }
    .cmd-modal {
      width: min(580px, 92vw); background: var(--bg-surface); color: var(--text-primary);
      border: 1px solid var(--border-subtle); border-radius: 14px;
      box-shadow: var(--shadow-popover); overflow: hidden;
    }
    .cmd-search-row {
      display: flex; align-items: center; gap: 10px; padding: 12px 14px;
      border-bottom: 1px solid var(--border-subtle); color: var(--text-muted);
    }
    .cmd-input {
      flex: 1; border: 0; background: transparent; color: var(--text-primary);
      font-size: 14px; font-family: var(--apex-font-sans); outline: none;
    }
    .cmd-esc {
      font-family: var(--apex-font-mono); font-size: 10px; padding: 3px 6px;
      border-radius: 5px; background: var(--bg-subtle);
      border: 1px solid var(--border-subtle); color: var(--text-muted); cursor: pointer;
    }
    .cmd-results {
      max-height: 360px; overflow-y: auto; padding: 6px;
      display: flex; flex-direction: column; gap: 2px;
    }
    .cmd-empty { padding: 24px; text-align: center; font-size: 13px; color: var(--text-muted); }
    .cmd-item {
      width: 100%; display: flex; align-items: center; justify-content: space-between;
      gap: 12px; padding: 9px 11px; border: 0; border-radius: 9px;
      background: transparent; color: var(--text-primary); text-align: left; cursor: pointer;
      &.selected, &:hover { background: var(--surface-nav-active); }
    }
    .cmd-item-main { display: flex; align-items: center; gap: 9px; min-width: 0; }
    .cmd-badge {
      font-size: 10px; font-weight: 700; padding: 2px 6px; border-radius: 5px;
      background: var(--bg-subtle); color: var(--tp-brand-primary);
      border: 1px solid var(--border-subtle); flex-shrink: 0;
    }
    .cmd-label { font-size: 13px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .cmd-hint { font-size: 11px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 210px; }
  `],
})
export class CommandPaletteComponent {
  @Input() commands: PaletteCommand[] = [];
  @Output() closed = new EventEmitter<void>();

  @ViewChild('cmdInput') cmdInput?: ElementRef<HTMLInputElement>;

  readonly open = signal(false);
  readonly query = signal('');
  readonly selectedIndex = signal(0);

  readonly filtered = computed(() => {
    const q = this.query().trim().toLowerCase();
    if (!q) return this.commands;
    return this.commands.filter(
      c => c.label.toLowerCase().includes(q) || c.hint.toLowerCase().includes(q) || c.group.toLowerCase().includes(q),
    );
  });

  @HostListener('window:keydown', ['$event'])
  onGlobalKeydown(ev: KeyboardEvent): void {
    if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === 'k') {
      ev.preventDefault();
      if (this.open()) this.close();
      else this.show();
    } else if (ev.key === 'Escape' && this.open()) {
      ev.preventDefault();
      this.close();
    }
  }

  show(): void {
    this.query.set('');
    this.selectedIndex.set(0);
    this.open.set(true);
    setTimeout(() => this.cmdInput?.nativeElement?.focus(), 10);
  }

  close(): void {
    this.open.set(false);
    this.closed.emit();
  }

  onQuery(val: string): void {
    this.query.set(val);
    this.selectedIndex.set(0);
  }

  onKeydown(ev: KeyboardEvent): void {
    const items = this.filtered();
    if (!items.length) return;
    if (ev.key === 'ArrowDown') {
      ev.preventDefault();
      this.selectedIndex.set((this.selectedIndex() + 1) % items.length);
    } else if (ev.key === 'ArrowUp') {
      ev.preventDefault();
      this.selectedIndex.set((this.selectedIndex() - 1 + items.length) % items.length);
    } else if (ev.key === 'Enter') {
      ev.preventDefault();
      const target = items[this.selectedIndex()] || items[0];
      if (target) this.run(target);
    }
  }

  run(cmd: PaletteCommand): void {
    this.close();
    cmd.action();
  }
}

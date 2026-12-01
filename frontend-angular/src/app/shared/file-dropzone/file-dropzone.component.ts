import { Component, EventEmitter, Input, Output, signal } from '@angular/core';

@Component({
  selector: 'app-file-dropzone',
  standalone: true,
  template: `
    <label
      class="dropzone"
      [class.compact]="compact"
      [class.dragging]="dragging()"
      (dragover)="onDragOver($event)"
      (dragleave)="dragging.set(false)"
      (drop)="onDrop($event)">
      <input type="file" [accept]="accept" (change)="onSelect($event)" hidden />
      <div class="dz-icon">↑</div>
      <div class="dz-text">
        <div class="dz-title">{{ title }}</div>
        <div class="dz-sub">{{ subtitle }}</div>
      </div>
    </label>
  `,
  styles: [`
    .dropzone {
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 24px;
      border: 1.5px dashed var(--apex-input);
      border-radius: var(--apex-radius);
      background: var(--apex-muted);
      cursor: pointer;
      text-align: center;
      transition: border-color 0.15s ease, background-color 0.15s ease;
      &:hover, &.dragging {
        border-color: var(--apex-primary);
        background: var(--ibcs-optimal-bg);
      }
      &.compact {
        flex-direction: row;
        justify-content: flex-start;
        text-align: left;
        padding: 7px 12px;
        gap: 10px;
        .dz-icon { width: 28px; height: 28px; font-size: 12px; }
        .dz-title { font-size: 12.5px; }
        .dz-sub { font-size: 11px; }
      }
    }
    .dz-text { display: flex; flex-direction: column; gap: 2px; }
    .dz-icon {
      width: 36px;
      height: 36px;
      border-radius: 8px;
      display: grid;
      place-items: center;
      background: var(--apex-card);
      border: 1px solid var(--apex-border);
      font-weight: 700;
      color: var(--apex-primary);
    }
    .dz-title { font-size: 13.5px; font-weight: 600; color: var(--apex-fg); }
    .dz-sub { font-size: 12px; color: var(--apex-muted-fg); }
  `]
})
export class FileDropzoneComponent {
  @Input() title = 'Cargar reporte de recepción diaria / histórica';
  @Input() subtitle = 'Arrastra un archivo .xls o .xlsx por cama (A/B) o haz clic para seleccionar';
  @Input() accept = '.xls,.xlsx';
  @Input() compact = false;
  @Output() fileSelected = new EventEmitter<File>();

  readonly dragging = signal(false);

  onDragOver(ev: DragEvent): void {
    ev.preventDefault();
    this.dragging.set(true);
  }

  onDrop(ev: DragEvent): void {
    ev.preventDefault();
    this.dragging.set(false);
    const file = ev.dataTransfer?.files?.[0];
    if (file) this.fileSelected.emit(file);
  }

  onSelect(ev: Event): void {
    const input = ev.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) {
      this.fileSelected.emit(file);
      input.value = '';
    }
  }
}

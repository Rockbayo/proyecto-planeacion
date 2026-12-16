import { Component, HostListener } from '@angular/core';
import { RouterOutlet } from '@angular/router';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [RouterOutlet],
  template: `<router-outlet></router-outlet>`,
})
export class AppComponent {
  @HostListener('document:keydown.enter', ['$event'])
  onTableEnter(event: Event): void {
    const target = event.target as HTMLElement | null;
    if (!(target instanceof HTMLInputElement || target instanceof HTMLSelectElement)) return;
    const tbl = target.closest('table.apex-table');
    if (!tbl) return;

    event.preventDefault();
    const fields = Array.from(
      tbl.querySelectorAll<HTMLInputElement | HTMLSelectElement>(
        'input:not([disabled]):not([readonly]):not([type="hidden"]), select:not([disabled])'
      )
    ).filter((el) => el.offsetParent !== null);

    const idx = fields.indexOf(target);
    if (idx >= 0 && idx + 1 < fields.length) {
      const next = fields[idx + 1];
      next.focus();
      if (next instanceof HTMLInputElement) {
        next.select();
      }
    }
  }
}

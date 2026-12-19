import { Component, Input } from '@angular/core';

@Component({
  selector: 'app-terraplan-logo',
  standalone: true,
  template: `
    <svg viewBox="0 0 64 64" [attr.width]="size" [attr.height]="size" aria-hidden="true" style="display:block; flex-shrink:0;">
      <rect x="2" y="2" width="60" height="60" rx="14" fill="#0B221C" />
      <!-- Surcos de cultivo esmeralda -->
      <path d="M10 42 Q20 38 26 48" fill="none" stroke="#10B981" stroke-width="3.2" stroke-linecap="round" />
      <path d="M10 49 Q22 45 29 54" fill="none" stroke="#10B981" stroke-width="3.2" stroke-linecap="round" />
      <path d="M35 53 Q44 43 54 43" fill="none" stroke="#10B981" stroke-width="3.2" stroke-linecap="round" />
      <path d="M40 55 Q47 49 54 49" fill="none" stroke="#10B981" stroke-width="3.2" stroke-linecap="round" />
      <!-- Marco exterior redondeado -->
      <path d="M10 30 L10 18 Q10 10 18 10 L36 10" fill="none" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" />
      <path d="M42 10 L46 10 Q54 10 54 18 L54 34 Q54 42 46 42 L35 42" fill="none" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" />
      <path d="M10 36 L10 46 Q10 54 18 54 L35 54 L35 32 Q35 19 46 19" fill="none" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" stroke-linejoin="round" />
      <!-- T monograma -->
      <path d="M16 17 L34 17 M25 17 L25 48" fill="none" stroke="#FFFFFF" stroke-width="4" stroke-linecap="round" />
      <!-- P bucle + hoja terracota -->
      <path d="M35 33 L42 33 Q48 33 48 25 Q48 18 41 18 L35 18" fill="none" stroke="#FFFFFF" stroke-width="3.4" stroke-linecap="round" />
      <path d="M37 29 Q37 21 45 21 Q45 29 37 29 Z" fill="#E07A38" />
    </svg>
  `,
})
export class TerraPlanLogoComponent {
  @Input() size = 28;
}

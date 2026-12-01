import { Routes } from '@angular/router';
import { ApexShellComponent } from './core/layout/apex-shell.component';

export const routes: Routes = [
  {
    path: '',
    component: ApexShellComponent,
    children: [
      { path: '', redirectTo: 'dashboard-sop', pathMatch: 'full' },
      {
        path: 'dashboard-sop',
        loadComponent: () => import('./features/dashboard-sop/dashboard-sop.component').then(m => m.DashboardSopComponent),
      },
      {
        path: 'balance-sop',
        loadComponent: () => import('./features/balance-sop/balance-sop.component').then(m => m.BalanceSopComponent),
      },
      {
        path: 'precision-calibracion',
        loadComponent: () => import('./features/precision-calibracion/precision-calibracion.component').then(m => m.PrecisionCalibracionComponent),
      },
      {
        path: 'capacidad-ocupacion',
        loadComponent: () => import('./features/capacidad-ocupacion/capacidad-ocupacion.component').then(m => m.CapacidadOcupacionComponent),
      },
      {
        path: 'enraizamiento',
        loadComponent: () => import('./features/enraizamiento/enraizamiento.component').then(m => m.EnraizamientoComponent),
      },
      {
        path: 'pedido-mva',
        loadComponent: () => import('./features/pedido-mva/pedido-mva.component').then(m => m.PedidoMvaComponent),
      },
      {
        path: 'corte-diario',
        loadComponent: () => import('./features/corte-diario/corte-diario.component').then(m => m.CorteDiarioComponent),
      },
      {
        path: 'curvas',
        loadComponent: () => import('./features/curvas/curvas.component').then(m => m.CurvasComponent),
      },
      {
        path: 'actas',
        loadComponent: () => import('./features/actas/actas.component').then(m => m.ActasComponent),
      },
      {
        path: 'parametrizacion',
        loadComponent: () => import('./features/parametrizacion/parametrizacion.component').then(m => m.ParametrizacionComponent),
      },
      {
        path: 'usuarios',
        loadComponent: () => import('./features/usuarios/usuarios.component').then(m => m.UsuariosComponent),
      },
    ],
  },
  { path: '**', redirectTo: 'dashboard-sop' },
];

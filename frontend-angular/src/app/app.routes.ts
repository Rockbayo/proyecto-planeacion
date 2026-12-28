import { Component } from '@angular/core';
import { Routes } from '@angular/router';
import { ApexShellComponent } from './core/layout/apex-shell.component';
import { authGuard } from './core/guards/auth.guard';

@Component({ standalone: true, template: '' })
export class EmptyRefreshComponent {}

export const routes: Routes = [
  {
    path: 'login',
    loadComponent: () => import('./features/login/login.component').then(m => m.LoginComponent),
  },
  {
    path: 'movil',
    canActivate: [authGuard],
    data: { module: 'App Móvil / Captura en Campo (APK)' },
    loadComponent: () => import('./features/movil-campo/movil-campo.component').then(m => m.MovilCampoComponent),
  },
  {
    path: '',
    component: ApexShellComponent,
    canActivate: [authGuard],
    children: [
      { path: '', redirectTo: 'dashboard-sop', pathMatch: 'full' },
      { path: '_refresh', component: EmptyRefreshComponent },
      {
        path: 'cluster-regional',
        canActivate: [authGuard],
        data: { module: 'Inicio / Dashboard S&OP' },
        loadComponent: () => import('./features/cluster-regional/cluster-regional.component').then(m => m.ClusterRegionalComponent),
      },
      {
        path: 'dashboard-sop',
        canActivate: [authGuard],
        data: { module: 'Inicio / Dashboard S&OP' },
        loadComponent: () => import('./features/dashboard-sop/dashboard-sop.component').then(m => m.DashboardSopComponent),
      },
      {
        path: 'balance-sop',
        canActivate: [authGuard],
        data: { module: 'Balance de Oferta y Demanda S&OP' },
        loadComponent: () => import('./features/balance-sop/balance-sop.component').then(m => m.BalanceSopComponent),
      },
      {
        path: 'simulador-whatif',
        canActivate: [authGuard],
        data: { module: 'Balance de Oferta y Demanda S&OP' },
        loadComponent: () => import('./features/simulador-whatif/simulador-whatif.component').then(m => m.SimuladorWhatIfComponent),
      },
      {
        path: 'precision-calibracion',
        canActivate: [authGuard],
        data: { module: 'Precisión y Calibración S&OP' },
        loadComponent: () => import('./features/precision-calibracion/precision-calibracion.component').then(m => m.PrecisionCalibracionComponent),
      },
      {
        path: 'capacidad-ocupacion',
        canActivate: [authGuard],
        data: { module: 'Capacidad y Ocupación' },
        loadComponent: () => import('./features/capacidad-ocupacion/capacidad-ocupacion.component').then(m => m.CapacidadOcupacionComponent),
      },
      {
        path: 'mipe',
        canActivate: [authGuard],
        data: { module: 'Capacidad y Ocupación' },
        loadComponent: () => import('./features/campo-suite/campo-suite.component').then(m => m.CampoSuiteComponent),
      },
      {
        path: 'mano-obra',
        canActivate: [authGuard],
        data: { module: 'Capacidad y Ocupación' },
        loadComponent: () => import('./features/mano-obra/mano-obra.component').then(m => m.ManoObraComponent),
      },
      { path: 'campo', redirectTo: 'mipe', pathMatch: 'full' },
      { path: 'campo-suite', redirectTo: 'mipe', pathMatch: 'full' },
      {
        path: 'plano-poscosecha',
        canActivate: [authGuard],
        data: { module: 'Capacidad y Ocupación' },
        loadComponent: () => import('./features/plano-poscosecha/plano-poscosecha.component').then(m => m.PlanoPoscosechaComponent),
      },
      {
        path: 'enraizamiento',
        canActivate: [authGuard],
        data: { module: 'Programación de Enraizamiento' },
        loadComponent: () => import('./features/enraizamiento/enraizamiento.component').then(m => m.EnraizamientoComponent),
      },
      {
        path: 'pedido-mva',
        canActivate: [authGuard],
        data: { module: 'Abastecimiento de Esquejes' },
        loadComponent: () => import('./features/pedido-mva/pedido-mva.component').then(m => m.PedidoMvaComponent),
      },
      {
        path: 'corte-diario',
        canActivate: [authGuard],
        data: { module: 'Programación y Corte Diario' },
        loadComponent: () => import('./features/corte-diario/corte-diario.component').then(m => m.CorteDiarioComponent),
      },
      {
        path: 'curvas',
        canActivate: [authGuard],
        data: { module: 'Curvas e Índices (Campo)' },
        loadComponent: () => import('./features/curvas/curvas.component').then(m => m.CurvasComponent),
      },
      {
        path: 'actas',
        canActivate: [authGuard],
        data: { module: 'Plan Maestro y Distribución MVA' },
        loadComponent: () => import('./features/actas/actas.component').then(m => m.ActasComponent),
      },
      {
        path: 'parametrizacion',
        canActivate: [authGuard],
        data: { module: 'Parametrización y Gobernanza' },
        loadComponent: () => import('./features/parametrizacion/parametrizacion.component').then(m => m.ParametrizacionComponent),
      },
      {
        path: 'onboarding',
        canActivate: [authGuard],
        data: { module: 'Parametrización y Gobernanza' },
        loadComponent: () => import('./features/onboarding/onboarding-wizard.component').then(m => m.OnboardingWizardComponent),
      },
      {
        path: 'usuarios',
        canActivate: [authGuard],
        data: { module: 'Gestión de Usuarios' },
        loadComponent: () => import('./features/usuarios/usuarios.component').then(m => m.UsuariosComponent),
      },
    ],
  },
  { path: '**', redirectTo: 'dashboard-sop' },
];

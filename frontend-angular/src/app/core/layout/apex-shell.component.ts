import { ChangeDetectionStrategy, Component, OnDestroy, OnInit, ViewChild, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { SopApiService } from '../services/sop-api.service';
import { AuthService } from '../services/auth.service';
import { ApiCacheService } from '../services/api-cache.service';
import { TerraPlanLogoComponent } from '../../shared/terraplan-logo/terraplan-logo.component';
import { ConfirmModalComponent } from '../../shared/confirm-modal/confirm-modal.component';
import { ToastHostComponent } from '../../shared/toast/toast-host.component';
import { CommandPaletteComponent, PaletteCommand } from './command-palette.component';

interface NavModuleItem {
  path: string;
  route: string;
  label: string;
  moduleKey: string;
  subtitle: string;
  hideOnPerenne?: boolean;
}

interface NavDomain {
  id: string;
  label: string;
  items: NavModuleItem[];
}

const NAV_DOMAINS: NavDomain[] = [
  {
    id: 'cluster',
    label: 'Clúster & Dirección',
    items: [
      {
        path: 'dashboard-sop',
        route: '/dashboard-sop',
        label: 'Resumen Ejecutivo',
        moduleKey: 'Inicio / Dashboard S&OP',
        subtitle: 'Balance S&OP, ocupación y temporadas',
      },
    ],
  },
  {
    id: 'planning',
    label: 'Planeación S&OP',
    items: [
      {
        path: 'balance-sop',
        route: '/balance-sop',
        label: 'Balance Oferta vs. Plan',
        moduleKey: 'Balance de Oferta y Demanda S&OP',
        subtitle: 'Proyección en 3 tramos, matriz por variedad y brechas semanales',
      },
      {
        path: 'simulador-whatif',
        route: '/simulador-whatif',
        label: 'Simulador What-If & PER',
        moduleKey: 'Balance de Oferta y Demanda S&OP',
        subtitle: 'Escenarios ±°C / % camas / mezcla y auditoría PER 4 / PER 1 (95–110%)',
      },
      {
        path: 'actas',
        route: '/actas',
        label: 'Plan Maestro & MVA',
        moduleKey: 'Plan Maestro y Distribución MVA',
        subtitle: 'Gobernanza de Plan Maestro y mezclas varietales (MVA)',
      },
      {
        path: 'pedido-mva',
        route: '/pedido-mva',
        label: 'Abastecimiento MVA',
        moduleKey: 'Abastecimiento de Esquejes',
        subtitle: 'Gestión de pedidos firmes (+24 sem), ajustes reactivos y conciliación S&OP',
      },
    ],
  },
  {
    id: 'field',
    label: 'Operación & Campo',
    items: [
      {
        path: 'capacidad-ocupacion',
        route: '/capacidad-ocupacion',
        label: 'Capacidad & Ocupación',
        moduleKey: 'Capacidad y Ocupación',
        subtitle: 'Censo por bloque, proyección semanal 52w, catálogo maestro e integración de Siembra Actual',
      },
      {
        path: 'campo-suite',
        route: '/campo-suite',
        label: 'Suite de Campo (MO & MIPE)',
        moduleKey: 'Capacidad y Ocupación',
        subtitle: 'Mano de Obra, planes de aspersión MIPE y captura móvil en invernadero',
      },
      {
        path: 'corte-diario',
        route: '/corte-diario',
        label: 'Cosecha & Corte Diario',
        moduleKey: 'Programación y Corte Diario',
        subtitle: 'Programación diaria de cosecha y balance estacional (52 semanas)',
      },
      {
        path: 'enraizamiento',
        route: '/enraizamiento',
        label: 'Enraizamiento',
        moduleKey: 'Programación de Enraizamiento',
        subtitle: 'Control semanal de recepción, plano operativo, clavado real y trasplante',
        hideOnPerenne: true,
      },
    ],
  },
  {
    id: 'intelligence',
    label: 'Inteligencia & Maestros',
    items: [
      {
        path: 'precision-calibracion',
        route: '/precision-calibracion',
        label: 'Calibración & Precisión',
        moduleKey: 'Precisión y Calibración S&OP',
        subtitle: 'WAPE vigente por producto / cultivo (meta S&OP ≤ 20,0%), telemetría GDD e ingesta por cama',
      },
      {
        path: 'curvas',
        route: '/curvas',
        label: 'Curvas Fenológicas',
        moduleKey: 'Curvas e Índices (Campo)',
        subtitle: 'Curvas calibradas, ficha fenológica y auditoría piloto',
      },
      {
        path: 'parametrizacion',
        route: '/parametrizacion',
        label: 'Configuración Finca',
        moduleKey: 'Parametrización y Gobernanza',
        subtitle: 'Parámetros, sedes y gobernanza S&OP',
      },
      {
        path: 'onboarding',
        route: '/onboarding',
        label: 'Asistente de Finca',
        moduleKey: 'Parametrización y Gobernanza',
        subtitle: 'Alta guiada en 4 pasos y plantillas oficiales',
      },
      {
        path: 'usuarios',
        route: '/usuarios',
        label: 'Usuarios & Roles',
        moduleKey: 'Gestión de Usuarios',
        subtitle: 'Cuentas, roles, permisos y bitácora de actividad',
      },
    ],
  },
];

const MODULE_META: Record<string, { title: string; subtitle: string }> = Object.fromEntries(
  NAV_DOMAINS.flatMap(d => d.items.map(i => [i.path, { title: i.label, subtitle: i.subtitle }])),
);

@Component({
  selector: 'app-apex-shell',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, TerraPlanLogoComponent, ConfirmModalComponent, ToastHostComponent, CommandPaletteComponent],
  template: `
    <div class="tp-shell">
      <app-confirm-modal />

      @if (api.brand()?.logo_disponible && api.brand()?.logo_url) {
        <div class="brand-watermark" [class.dark]="api.darkMode()" aria-hidden="true">
          <img [src]="api.brand().logo_url" alt="" />
        </div>
      }

      <!-- Topbar Principal Unificado (Dominios de Decisión + Command Palette) -->
      <header class="tp-topbar">
        <div class="tp-topbar-inner">
          <div class="tp-left">
            <a routerLink="/dashboard-sop" class="tp-brand-link" title="Ir a Resumen Ejecutivo">
              @if (api.isWhiteLabelCluster()) {
                <span class="wl-monogram">{{ api.brand()?.monogram || 'RP' }}</span>
                <div class="wl-brand-txt">
                  <span class="wl-title">{{ api.brand()?.app_title || 'Regional Planning' }}</span>
                  <span class="wl-sub">Clúster {{ api.brand()?.cluster_fincas_total || 6 }} Fincas</span>
                </div>
              } @else {
                <app-terraplan-logo variant="compact" [size]="28" />
              }
            </a>

            <nav class="tp-domain-nav" aria-label="Dominios de decisión">
              @for (dom of visibleDomains(); track dom.id) {
                <div class="tp-domain-wrap" [class.force-closed]="closedDomainId() === dom.id" (mouseleave)="closedDomainId.set(null)">
                  <button
                    type="button"
                    class="tp-domain-btn"
                    [class.active]="activeDomainId() === dom.id"
                    (click)="onDomainClick(dom, $event)">
                    <span>{{ dom.label }}</span>
                    @if (dom.items.length > 1) {
                      <svg class="chev" viewBox="0 0 16 16" width="11" height="11" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                        <polyline points="4 6 8 10 12 6"/>
                      </svg>
                    }
                  </button>
                  @if (dom.items.length > 1) {
                    <div class="tp-domain-dropdown" role="menu">
                      @for (item of dom.items; track item.path) {
                        <a
                          [routerLink]="item.route"
                          routerLinkActive="active"
                          class="tp-drop-item"
                          role="menuitem"
                          (click)="blurActive($event, dom.id)">
                          <span class="di-title">{{ item.label }}</span>
                          <span class="di-sub">{{ item.subtitle }}</span>
                        </a>
                      }
                    </div>
                  }
                </div>
              }
            </nav>
          </div>

          <div class="tp-right">
            <button
              type="button"
              class="tp-cmd-trigger"
              (click)="palette?.show()"
              title="Abrir Command Palette (Ctrl+K)">
              <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>
              </svg>
              <span class="cmd-placeholder">Ir a módulo o finca...</span>
              <kbd class="cmd-kbd">Ctrl K</kbd>
            </button>

            @if (api.sedesDisponibles().length > 1) {
              <select
                class="topbar-sede-sel"
                aria-label="Finca activa"
                title="Cambiar finca activa"
                [value]="api.sedeId()"
                (change)="onCambiarSede($any($event.target).value)">
                @for (s of api.sedesDisponibles(); track s.codigo) {
                  <option [value]="s.codigo" [selected]="s.codigo === api.sedeId()">{{ s.codigo }} · {{ s.nombre }}</option>
                }
              </select>
            } @else if (api.sedesDisponibles().length === 1) {
              <span class="topbar-sede-chip" [title]="'Finca activa: ' + api.sedesDisponibles()[0].nombre">
                <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 14s5-4.4 5-8A5 5 0 1 0 3 6c0 3.6 5 8 5 8z"/><circle cx="8" cy="6" r="1.6"/></svg>
                <span>{{ api.sedesDisponibles()[0].codigo }} · {{ api.sedesDisponibles()[0].nombre }}</span>
              </span>
            }

            <button
              type="button"
              class="topbar-theme-btn"
              (click)="api.toggleTheme()"
              [attr.aria-label]="api.darkMode() ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'"
              [title]="api.darkMode() ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro'">
              @if (api.darkMode()) {
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><circle cx="8" cy="8" r="3"/><path d="M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1.1 1.1M11.5 11.5l1.1 1.1M12.6 3.4l-1.1 1.1M4.5 11.5l-1.1 1.1"/></svg>
              } @else {
                <svg viewBox="0 0 16 16" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><path d="M13.5 9.8A5.5 5.5 0 0 1 6.2 2.5a5.5 5.5 0 1 0 7.3 7.3Z"/></svg>
              }
            </button>

            <div class="topbar-user">
              <div class="avatar">{{ auth.initials() }}</div>
              <span class="u-name">{{ auth.user()?.nombre || 'Planeación S&OP' }}</span>
              @if (!auth.isSuperAdmin()) {
                <span class="u-role" [title]="auth.user()?.rol || 'Sesión Activa'">{{ shortRole(auth.user()?.rol) }}</span>
              }
              <button type="button" class="logout-btn" (click)="auth.logout()" aria-label="Cerrar sesión" title="Cerrar sesión">
                <svg viewBox="0 0 16 16" width="11" height="11" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><path d="M8 1.5v5.5"/><path d="M4.5 3.6a5.5 5.5 0 1 0 7 0"/></svg>
              </button>
            </div>

            <button
              type="button"
              class="tp-mobile-toggle"
              (click)="mobileNavOpen.set(!mobileNavOpen())"
              aria-label="Abrir menú de navegación">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                <line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/>
              </svg>
            </button>
          </div>
        </div>

        <!-- Sub-barra Contextual de Dominio & Título -->
        <div class="tp-context-bar">
          <div class="tp-context-inner">
            <div class="topbar-title-wrap">
              <h1 class="topbar-title">{{ activeMeta().title }}</h1>
              @if (activeMeta().subtitle) {
                <span class="topbar-sep" aria-hidden="true">·</span>
                <p class="topbar-sub">{{ activeMeta().subtitle }}</p>
              }
            </div>
            @if (activeDomainItems().length > 1) {
              <nav class="tp-subnav" aria-label="Módulos del dominio activo">
                @for (sub of activeDomainItems(); track sub.path) {
                  <a [routerLink]="sub.route" routerLinkActive="active" class="tp-subnav-link">
                    {{ sub.label }}
                  </a>
                }
              </nav>
            }
          </div>
        </div>

        @if (mobileNavOpen()) {
          <div class="tp-mobile-drawer">
            @for (dom of visibleDomains(); track dom.id) {
              <div class="mob-group">
                <div class="mob-group-title">{{ dom.label }}</div>
                <div class="mob-links">
                  @for (item of dom.items; track item.path) {
                    <a
                      [routerLink]="item.route"
                      routerLinkActive="active"
                      class="mob-link"
                      (click)="mobileNavOpen.set(false)">
                      {{ item.label }}
                    </a>
                  }
                </div>
              </div>
            }
          </div>
        }
      </header>

      <!-- Canvas Principal -->
      <main class="apex-canvas">
        @if (apiCache.globalError(); as gErr) {
          <div class="global-err-banner" role="alert">
            <span>{{ gErr }}</span>
            <button type="button" (click)="apiCache.clearError()" aria-label="Cerrar aviso de error" title="Cerrar">×</button>
          </div>
        }
        <router-outlet></router-outlet>
      </main>

      <!-- Footer Discreto de Marca -->
      @if (!api.isWhiteLabelCluster()) {
        <footer class="tp-footer">
          <span>TerraPlan S&amp;OP · Agro S&amp;OP &amp; Execution Cloud</span>
          <span class="tp-footer-ingor">
            <img src="/assets/brand/ingor/mark-precision.svg" alt="INGOR" width="13" height="13" />
            Powered by <strong>INGOR</strong>
          </span>
        </footer>
      }
    </div>

    <app-command-palette [commands]="allCommands()" />
    <app-toast-host />
  `,
  styles: [`
    .tp-shell {
      display: flex;
      flex-direction: column;
      min-height: 100dvh;
      background: var(--bg-app);
      color: var(--text-primary);
    }

    .tp-topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      background: var(--apex-sidebar);
      color: var(--apex-sidebar-fg);
      border-bottom: 1px solid var(--apex-sidebar-border);
      box-shadow: 0 2px 10px rgba(11, 18, 16, 0.14);
    }

    .tp-topbar-inner {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      padding: 0 18px;
      height: 52px;
    }

    .tp-left {
      display: flex;
      align-items: center;
      gap: 18px;
      min-width: 0;
    }

    .tp-brand-link {
      display: inline-flex;
      align-items: center;
      gap: 9px;
      text-decoration: none;
      color: #f8fafc;
      flex-shrink: 0;
    }

    .wl-monogram {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      width: 28px;
      height: 28px;
      border-radius: 7px;
      background: var(--tp-brand-primary);
      color: #fff;
      font-weight: 800;
      font-size: 11px;
    }

    .wl-brand-txt {
      display: flex;
      flex-direction: column;
      line-height: 1.15;
    }

    .wl-title { font-size: 13px; font-weight: 700; color: #f8fafc; }
    .wl-sub { font-size: 9.5px; color: rgba(248, 250, 252, 0.72); }

    .tp-domain-nav {
      display: flex;
      align-items: center;
      gap: 4px;
    }

    .tp-domain-wrap {
      position: relative;

      &:not(.force-closed):hover .tp-domain-dropdown,
      &:not(.force-closed):focus-within .tp-domain-dropdown {
        opacity: 1;
        pointer-events: auto;
        transform: translateY(0);
      }
    }

    .tp-domain-btn {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 6px 11px;
      border-radius: 8px;
      border: 1px solid transparent;
      background: transparent;
      color: var(--apex-sidebar-fg);
      font-size: 12.5px;
      font-weight: 600;
      cursor: pointer;
      white-space: nowrap;
      transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;

      .chev { opacity: 0.7; }

      &:hover {
        background: rgba(255, 255, 255, 0.08);
        color: #ffffff;
      }

      &.active {
        background: rgba(29, 111, 82, 0.34);
        border-color: rgba(52, 211, 153, 0.35);
        color: #ffffff;
      }
    }

    .tp-domain-dropdown {
      position: absolute;
      top: calc(100% + 6px);
      left: 0;
      min-width: 280px;
      background: var(--bg-surface);
      color: var(--text-primary);
      border: 1px solid var(--border-subtle);
      border-radius: 11px;
      box-shadow: var(--shadow-popover);
      padding: 6px;
      opacity: 0;
      pointer-events: none;
      transform: translateY(-4px);
      transition: opacity 0.15s ease, transform 0.15s ease;
      z-index: 60;
    }

    .tp-drop-item {
      display: flex;
      flex-direction: column;
      gap: 2px;
      padding: 8px 10px;
      border-radius: 8px;
      text-decoration: none;
      color: var(--text-primary);
      transition: background-color 0.12s ease;

      &:hover { background: var(--bg-subtle); }
      &.active {
        background: var(--surface-nav-active);
        .di-title { color: var(--tp-brand-primary); }
      }
    }

    .di-title { font-size: 12.5px; font-weight: 600; }
    .di-sub { font-size: 11px; color: var(--text-muted); line-height: 1.3; }

    .tp-right {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }

    .tp-cmd-trigger {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      height: 30px;
      padding: 0 10px;
      border-radius: 8px;
      border: 1px solid rgba(255, 255, 255, 0.16);
      background: rgba(255, 255, 255, 0.08);
      color: var(--apex-sidebar-fg);
      font-size: 12px;
      cursor: pointer;
      transition: background-color 0.15s ease, border-color 0.15s ease;

      &:hover {
        background: rgba(255, 255, 255, 0.14);
        border-color: rgba(255, 255, 255, 0.28);
      }
    }

    .cmd-placeholder { color: rgba(241, 245, 243, 0.78); font-weight: 500; }
    .cmd-kbd {
      font-family: var(--apex-font-mono);
      font-size: 10px;
      font-weight: 600;
      padding: 2px 5px;
      border-radius: 4px;
      background: rgba(0, 0, 0, 0.28);
      color: #e2e8f0;
      border: 1px solid rgba(255, 255, 255, 0.14);
    }

    .tp-topbar .topbar-sede-sel,
    .tp-topbar .topbar-sede-chip,
    .tp-topbar .topbar-theme-btn,
    .tp-topbar .topbar-user {
      background: rgba(255, 255, 255, 0.09);
      border-color: rgba(255, 255, 255, 0.16);
      color: #f8fafc;
    }

    .tp-topbar .topbar-sede-sel option {
      background: var(--bg-surface);
      color: var(--text-primary);
    }

    .tp-topbar .u-name { color: #f8fafc; }
    .tp-topbar .u-role { color: rgba(241, 245, 243, 0.74); }
    .tp-topbar .logout-btn {
      width: 24px;
      height: 24px;
      border-radius: 50%;
      border: 1px solid rgba(255, 255, 255, 0.24);
      background: rgba(255, 255, 255, 0.14);
      color: #ffffff;
      display: grid;
      place-items: center;
      cursor: pointer;
      flex-shrink: 0;
      transition: background 0.14s ease, border-color 0.14s ease;
      &:hover {
        background: rgba(220, 38, 38, 0.85);
        border-color: rgba(254, 202, 202, 0.65);
      }
    }

    .avatar {
      width: 24px;
      height: 24px;
      border-radius: 50%;
      background: var(--apex-sidebar-primary);
      color: #ffffff;
      font-weight: 700;
      font-size: 10px;
      display: grid;
      place-items: center;
      flex-shrink: 0;
    }

    .u-name {
      font-size: 11.5px;
      font-weight: 600;
      white-space: nowrap;
      max-width: 150px;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .u-role {
      font-size: 10.5px;
      white-space: nowrap;
      max-width: 95px;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .tp-context-bar {
      background: var(--bg-surface);
      color: var(--text-primary);
      border-bottom: 1px solid var(--border-subtle);
      padding: 6px 18px;
    }

    .tp-context-inner {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 14px;
      flex-wrap: wrap;
    }

    .topbar-title-wrap {
      display: flex;
      align-items: baseline;
      gap: 8px;
      min-width: 0;
      flex-wrap: wrap;
    }

    .topbar-title {
      margin: 0;
      font-size: 14px;
      font-weight: 700;
      letter-spacing: -0.015em;
      color: var(--text-primary);
    }

    .topbar-sep { color: var(--text-muted); font-size: 12px; }
    .topbar-sub {
      margin: 0;
      font-size: 11.5px;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 560px;
    }

    .tp-subnav {
      display: flex;
      align-items: center;
      gap: 4px;
      flex-wrap: wrap;
    }

    .tp-subnav-link {
      padding: 4px 10px;
      border-radius: 7px;
      font-size: 12px;
      font-weight: 600;
      text-decoration: none;
      color: var(--text-secondary);
      border: 1px solid transparent;
      transition: background-color 0.14s ease, color 0.14s ease, border-color 0.14s ease;

      &:hover {
        background: var(--bg-subtle);
        color: var(--text-primary);
      }

      &.active {
        background: var(--surface-nav-active);
        color: var(--tp-brand-primary);
        border-color: color-mix(in srgb, var(--tp-brand-primary) 28%, transparent);
      }
    }

    .apex-canvas {
      padding: var(--apex-canvas-padding);
      min-width: 0;
      flex: 1 1 auto;
      display: flex;
      flex-direction: column;
    }

    .tp-footer {
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 8px 18px;
      border-top: 1px solid var(--border-subtle);
      background: var(--bg-surface);
      font-size: 11px;
      color: var(--text-muted);
    }

    .tp-footer-ingor {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      strong { color: var(--text-secondary); font-weight: 600; }
    }

    .brand-watermark {
      display: none;
      position: fixed;
      inset: 52px 0 0 0;
      pointer-events: none;
      user-select: none;
      place-items: center;
      z-index: 5;
      img { width: clamp(220px, 24vw, 360px); opacity: 0; filter: grayscale(100%); }
    }

    .tp-mobile-toggle {
      display: none;
      background: rgba(255, 255, 255, 0.1);
      border: 1px solid rgba(255, 255, 255, 0.2);
      color: #fff;
      border-radius: 7px;
      padding: 4px 6px;
      cursor: pointer;
    }

    .tp-mobile-drawer {
      display: none;
      background: var(--bg-surface);
      color: var(--text-primary);
      border-top: 1px solid var(--border-subtle);
      padding: 12px 16px;
      gap: 12px;
      flex-direction: column;
    }

    .mob-group-title {
      font-size: 10.5px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-muted);
      margin-bottom: 4px;
    }

    .mob-links { display: flex; flex-wrap: wrap; gap: 6px; }
    .mob-link {
      padding: 5px 10px;
      border-radius: 7px;
      font-size: 12px;
      font-weight: 600;
      text-decoration: none;
      color: var(--text-secondary);
      background: var(--bg-subtle);
      &.active {
        background: var(--surface-nav-active);
        color: var(--tp-brand-primary);
      }
    }

    @media (max-width: 1180px) {
      .cmd-placeholder, .cmd-kbd { display: none; }
      .topbar-sub, .topbar-sep { display: none; }
      .tp-domain-nav, .u-role { display: none; }
      .tp-mobile-toggle { display: inline-flex; }
      .tp-mobile-drawer { display: flex; }
      .u-name { max-width: 100px; }
    }

    @media (max-width: 640px) {
      .tp-topbar-inner { padding: 0 10px; }
      .tp-context-bar { padding: 6px 10px; }
      .u-name { display: none; }
    }
  `]
})
export class ApexShellComponent implements OnInit, OnDestroy {
  readonly api = inject(SopApiService);
  readonly auth = inject(AuthService);
  readonly apiCache = inject(ApiCacheService);
  private readonly router = inject(Router);

  @ViewChild(CommandPaletteComponent) palette?: CommandPaletteComponent;

  readonly currentPath = signal(this.extractPath(this.router.url));
  readonly mobileNavOpen = signal(false);
  readonly closedDomainId = signal<string | null>(null);

  readonly visibleDomains = computed(() => {
    const isPerenne = this.api.tipoCultivoActivo() === 'perenne';
    return NAV_DOMAINS
      .map(dom => ({
        ...dom,
        items: dom.items.filter(
          item => this.auth.hasModule(item.moduleKey) && !(item.hideOnPerenne && isPerenne),
        ),
      }))
      .filter(dom => dom.items.length > 0);
  });

  readonly activeDomainId = computed(() => {
    const path = this.currentPath();
    const dom = this.visibleDomains().find(d => d.items.some(i => i.path === path));
    return dom?.id ?? 'cluster';
  });

  readonly activeDomainItems = computed(() => {
    const id = this.activeDomainId();
    return this.visibleDomains().find(d => d.id === id)?.items ?? [];
  });

  readonly activeMeta = computed(() => MODULE_META[this.currentPath()] ?? { title: 'Planeación S&OP', subtitle: '' });

  readonly allCommands = computed<PaletteCommand[]>(() => {
    const cmds: PaletteCommand[] = [];
    for (const dom of this.visibleDomains()) {
      for (const item of dom.items) {
        cmds.push({
          id: `mod-${item.path}`,
          group: 'Módulos',
          label: item.label,
          hint: dom.label,
          action: () => {
            this.router.navigateByUrl(item.route);
          },
        });
      }
    }
    for (const s of this.api.sedesDisponibles()) {
      cmds.push({
        id: `sede-${s.codigo}`,
        group: 'Fincas',
        label: `Cambiar a ${s.codigo} · ${s.nombre}`,
        hint: s.municipio_ciudad || s.tipo_cultivo || 'Finca',
        action: () => {
          this.onCambiarSede(s.codigo);
        },
      });
    }
    cmds.push(
      {
        id: 'act-theme',
        group: 'Acciones',
        label: this.api.darkMode() ? 'Cambiar a tema claro (Warm Alabaster)' : 'Cambiar a tema oscuro (Executive Night)',
        hint: 'Apariencia',
        action: () => {
          this.api.toggleTheme();
        },
      },
      {
        id: 'act-logout',
        group: 'Acciones',
        label: 'Cerrar sesión',
        hint: 'Seguridad',
        action: () => {
          this.auth.logout();
        },
      },
    );
    return cmds;
  });

  private idleTimer: any = null;
  private heartbeatTimer: any = null;

  private readonly resetIdle = () => {
    clearTimeout(this.idleTimer);
    this.idleTimer = setTimeout(() => this.auth.logout(), 1_800_000);
  };

  constructor() {
    this.router.events
      .pipe(filter((e): e is NavigationEnd => e instanceof NavigationEnd), takeUntilDestroyed())
      .subscribe((e) => {
        this.currentPath.set(this.extractPath(e.urlAfterRedirects));
        this.mobileNavOpen.set(false);
        this.auth.checkSession();
      });
  }

  onDomainClick(dom: NavDomain, ev?: Event): void {
    (ev?.currentTarget as HTMLElement | undefined)?.blur();
    this.closedDomainId.set(dom.id);
    if (dom.items.length > 0) {
      this.router.navigateByUrl(dom.items[0].route);
    }
  }

  blurActive(ev?: Event, domId?: string): void {
    if (domId) this.closedDomainId.set(domId);
    (ev?.currentTarget as HTMLElement | undefined)?.blur();
    (document.activeElement as HTMLElement | undefined)?.blur();
  }

  private extractPath(url: string): string {
    return (url || '').split('?')[0].split('/').filter(Boolean)[0] || 'dashboard-sop';
  }

  shortRole(rol?: string | null): string {
    const raw = (rol || '').trim();
    if (!raw) return 'Sesión Activa';
    if (raw.toLowerCase().includes('super')) return 'Super Admin';
    return raw;
  }

  ngOnInit(): void {
    this.api.loadBrand();
    this.api.cargarSedes();
    this.auth.checkSession();
    this.heartbeatTimer = setInterval(() => this.auth.checkSession(), 10_000);
    this.resetIdle();
    for (const ev of ['mousemove', 'keydown', 'click', 'scroll']) {
      window.addEventListener(ev, this.resetIdle, { passive: true });
    }
  }

  onCambiarSede(cod: string): void {
    if (!cod || cod === this.api.sedeId()) return;
    this.api.setSedeId(cod);
    this.api.loadBrand();
    const cur = this.router.url;
    this.router.navigateByUrl('/', { skipLocationChange: true }).then(() => {
      this.router.navigateByUrl(cur);
    });
  }

  ngOnDestroy(): void {
    clearTimeout(this.idleTimer);
    clearInterval(this.heartbeatTimer);
    for (const ev of ['mousemove', 'keydown', 'click', 'scroll']) {
      window.removeEventListener(ev, this.resetIdle);
    }
  }
}

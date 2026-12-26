import { ChangeDetectionStrategy, Component, OnDestroy, OnInit, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { filter } from 'rxjs';
import { SopApiService } from '../services/sop-api.service';
import { AuthService } from '../services/auth.service';
import { ApiCacheService } from '../services/api-cache.service';
import { TerraPlanLogoComponent } from '../../shared/terraplan-logo/terraplan-logo.component';
import { ConfirmModalComponent } from '../../shared/confirm-modal/confirm-modal.component';
import { ToastHostComponent } from '../../shared/toast/toast-host.component';

const MODULE_META: Record<string, { title: string; subtitle: string }> = {
  'dashboard-sop': { title: 'Resumen Ejecutivo', subtitle: 'Balance S&OP, ocupación y temporadas' },
  'balance-sop': { title: 'Balance Oferta vs Plan de Producción', subtitle: 'Proyección biológica en 3 tramos, matriz por variedad, brechas (SKU) y plantillas PER13 / PER52' },
  'precision-calibracion': { title: 'Calibración & Precisión', subtitle: 'WAPE vigente por tipo de flor (meta S&OP ≤ 20,0%), telemetría GDD e ingesta por cama' },
  'capacidad-ocupacion': { title: 'Capacidad & Ocupación', subtitle: 'Censo por bloque, proyección semanal 52w, catálogo maestro e integración de Siembra Actual' },
  'enraizamiento': { title: 'Enraizamiento', subtitle: 'Control semanal de recepción, plano operativo, clavado real y trasplante' },
  'pedido-mva': { title: 'Abastecimiento MVA', subtitle: 'Gestión de pedidos firmes (+24 sem), ajustes reactivos y conciliación S&OP' },
  'corte-diario': { title: 'Cosecha & Corte Diario', subtitle: 'Programación diaria de cosecha y balance estacional (52 semanas)' },
  'curvas': { title: 'Curvas Fenológicas', subtitle: 'Curvas calibradas, ficha fenológica y auditoría piloto' },
  'actas': { title: 'Plan Maestro & MVA', subtitle: 'Gobernanza de Plan Maestro y mezclas varietales (MVA)' },
  'parametrizacion': { title: 'Configuración Finca', subtitle: 'Identidad corporativa, cultivos y fenología, infraestructura, mano de obra y reglas S&OP' },
  'usuarios': { title: 'Usuarios & Roles', subtitle: 'Cuentas, roles, permisos y bitácora de actividad' },
};

@Component({
  selector: 'app-apex-shell',
  standalone: true,
  changeDetection: ChangeDetectionStrategy.OnPush,
  imports: [RouterOutlet, RouterLink, RouterLinkActive, TerraPlanLogoComponent, ConfirmModalComponent, ToastHostComponent],
  template: `
    <div class="apex-shell" [class.collapsed]="collapsed()">
      <!-- Sidebar oscuro Apex (260px -> 72px) -->
      <aside class="apex-sidebar">
        <div class="brand-row">
          <div class="brand-mark brand-terraplan">
            @if (api.isWhiteLabelCluster()) {
              <div style="display:flex; align-items:center; gap:9px; min-width:0;">
                <span style="display:inline-flex; align-items:center; justify-content:center; width:30px; height:30px; border-radius:7px; background:var(--tp-brand-primary, #1f6f8b); color:#fff; font-weight:800; font-size:12px; letter-spacing:0.5px; flex-shrink:0;">
                  {{ api.brand()?.monogram || 'RP' }}
                </span>
                @if (!collapsed()) {
                  <div style="display:flex; flex-direction:column; min-width:0; line-height:1.15;">
                    <span style="font-size:13px; font-weight:700; color:#f8fafc; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">{{ api.brand()?.app_title || 'Regional Planning' }}</span>
                    <span style="font-size:9.5px; color:rgba(248,250,252,0.7); white-space:nowrap;">Clúster Multi-Cultivo</span>
                  </div>
                }
              </div>
            } @else {
              <app-terraplan-logo [variant]="collapsed() ? 'icon' : 'compact'" [size]="collapsed() ? 34 : 28" />
            }
          </div>
          <button
            type="button"
            class="collapse-pill"
            (click)="collapsed.set(!collapsed())"
            [attr.aria-label]="collapsed() ? 'Expandir menú lateral' : 'Colapsar menú lateral'"
            [title]="collapsed() ? 'Expandir menú' : 'Colapsar menú'">
            @if (collapsed()) {
              <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><polyline points="6 3 11 8 6 13"/></svg>
            } @else {
              <svg viewBox="0 0 16 16" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><polyline points="10 3 5 8 10 13"/></svg>
            }
          </button>
        </div>

        <nav class="sidebar-nav">
          @if (!collapsed()) { <div class="nav-group-label">PLANEACIÓN S&amp;OP</div> }
          @if (auth.hasModule('Inicio / Dashboard S&OP')) {
            <a routerLink="/dashboard-sop" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Resumen Ejecutivo' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>
              </span>
              @if (!collapsed()) { <span>Resumen Ejecutivo</span> }
            </a>
          }
          @if (auth.hasModule('Balance de Oferta y Demanda S&OP')) {
            <a routerLink="/balance-sop" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Balance Oferta vs. Plan' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16 16l3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M2 16l3-8 3 8c-.87.65-1.92 1-3 1s-2.13-.35-3-1Z"/><path d="M7 21h10"/><path d="M12 3v18"/><path d="M3 7h2c2 0 5-1 7-2 2 1 5 2 7 2h2"/></svg>
              </span>
              @if (!collapsed()) { <span>Balance Oferta vs. Plan</span> }
            </a>
          }

          @if (!collapsed()) { <div class="nav-group-label">OPERACIÓN &amp; PRECISIÓN</div> }
          @if (auth.hasModule('Abastecimiento de Esquejes')) {
            <a routerLink="/pedido-mva" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Abastecimiento MVA' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M16.5 9.4 7.55 4.24"/><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/><polyline points="3.29 7 12 12 20.71 7"/><line x1="12" y1="22" x2="12" y2="12"/></svg>
              </span>
              @if (!collapsed()) { <span>Abastecimiento MVA</span> }
            </a>
          }
          @if (auth.hasModule('Programación de Enraizamiento')) {
            <a routerLink="/enraizamiento" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Enraizamiento' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M7 20h10"/><path d="M10 20c5.5-2.5.8-6.4 3-10"/><path d="M9.5 9.4c1.1.8 1.8 2.2 2.3 3.7-2 .4-3.5.4-4.8-.3-1.2-.6-2.3-1.9-3-4.2 2.8-.5 4.4 0 5.5.8Z"/><path d="M14.1 6a7 7 0 0 0-1.1 4c1.9-.1 3.3-.6 4.3-1.4 1-1 1.6-2.3 1.7-4.6-2.7.1-4 1-4.9 2Z"/></svg>
              </span>
              @if (!collapsed()) { <span>Enraizamiento</span> }
            </a>
          }
          @if (auth.hasModule('Capacidad y Ocupación')) {
            <a routerLink="/capacidad-ocupacion" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Capacidad & Ocupación' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18"/><path d="M3 15h18"/><path d="M9 4v16"/><path d="M15 4v16"/></svg>
              </span>
              @if (!collapsed()) { <span>Capacidad &amp; Ocupación</span> }
            </a>
          }
          @if (auth.hasModule('Programación y Corte Diario')) {
            <a routerLink="/corte-diario" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Cosecha & Corte Diario' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/><path d="m9 16 2 2 4-4"/></svg>
              </span>
              @if (!collapsed()) { <span>Cosecha &amp; Corte Diario</span> }
            </a>
          }
          @if (auth.hasModule('Precisión y Calibración S&OP')) {
            <a routerLink="/precision-calibracion" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Calibración & Precisión' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.5"/></svg>
              </span>
              @if (!collapsed()) { <span>Calibración &amp; Precisión</span> }
            </a>
          }

          @if (!collapsed()) { <div class="nav-group-label">GOBERNANZA &amp; MAESTROS</div> }
          @if (auth.hasModule('Curvas e Índices (Campo)')) {
            <a routerLink="/curvas" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Curvas Fenológicas' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 20h18"/><path d="M4 16c3-8 5-11 8-11s4 6 8 9"/></svg>
              </span>
              @if (!collapsed()) { <span>Curvas Fenológicas</span> }
            </a>
          }
          @if (auth.hasModule('Plan Maestro y Distribución MVA')) {
            <a routerLink="/actas" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Plan Maestro & MVA' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><path d="m9 15 2 2 4-4"/></svg>
              </span>
              @if (!collapsed()) { <span>Plan Maestro &amp; MVA</span> }
            </a>
          }
          @if (auth.hasModule('Parametrización y Gobernanza')) {
            <a routerLink="/parametrizacion" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Configuración Finca' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="2" y1="14" x2="6" y2="14"/><line x1="10" y1="8" x2="14" y2="8"/><line x1="18" y1="16" x2="22" y2="16"/></svg>
              </span>
              @if (!collapsed()) { <span>Configuración Finca</span> }
            </a>
          }
          @if (auth.hasModule('Gestión de Usuarios')) {
            <a routerLink="/usuarios" routerLinkActive="active" class="nav-item" [title]="collapsed() ? 'Usuarios & Roles' : ''">
              <span class="nav-ico">
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><circle cx="12" cy="10" r="2.5"/><path d="M8.5 16.5a4.5 4.5 0 0 1 7 0"/></svg>
              </span>
              @if (!collapsed()) { <span>Usuarios &amp; Roles</span> }
            </a>
          }
        </nav>

        @if (api.isWhiteLabelCluster()) {
          <div class="sidebar-brand-footer" [class.collapsed]="collapsed()" [title]="api.brand()?.app_subtitle || 'Planeación S&amp;OP Multi-Cultivo'">
            <span style="display:inline-flex; align-items:center; justify-content:center; width:18px; height:18px; border-radius:4px; background:var(--tp-brand-primary, #1f6f8b); color:#fff; font-size:9px; font-weight:800; flex-shrink:0;">{{ api.brand()?.monogram || 'RP' }}</span>
            @if (!collapsed()) {
              <div class="sbf-text" style="opacity:0.82;">
                <span class="sbf-title" style="font-size:10px; font-weight:600;">{{ api.brand()?.app_title || 'Regional Planning' }}</span>
                <span class="sbf-sub" style="font-size:9px; opacity:0.78;">Clúster {{ api.brand()?.cluster_fincas_total || 6 }} Fincas · S&amp;OP</span>
              </div>
            }
          </div>
        } @else {
          <div class="sidebar-brand-footer" [class.collapsed]="collapsed()" title="Motor S&amp;OP desarrollado por INGOR · Data Science &amp; Demand Planning">
            <img src="/assets/brand/ingor/mark-precision.svg" alt="INGOR" width="16" height="16" style="flex-shrink:0; border-radius:3px;" />
            @if (!collapsed()) {
              <div class="sbf-text" style="opacity:0.78;">
                <span class="sbf-title" style="font-size:10px; font-weight:500;">Powered by <strong style="font-weight:600;">INGOR</strong></span>
                <span class="sbf-sub" style="font-size:9px; opacity:0.78;">Data Science · S&amp;OP</span>
              </div>
            }
          </div>
        }
      </aside>

      <!-- Área derecha: Topbar compacta + Canvas -->
      <div class="apex-main-wrap">
        <app-confirm-modal />
        @if (api.brand()?.logo_disponible && api.brand()?.logo_url) {
          <div class="brand-watermark" [class.dark]="api.darkMode()" aria-hidden="true">
            <img [src]="api.brand().logo_url" alt="" />
          </div>
        }
        <header class="apex-topbar">
          <div class="topbar-left">
            <div class="topbar-title-wrap">
              <h1 class="topbar-title">{{ activeMeta().title }}</h1>
              @if (activeMeta().subtitle) {
                <p class="topbar-sub">{{ activeMeta().subtitle }}</p>
              }
            </div>
          </div>

          <div class="topbar-right">
            @if (api.sedesDisponibles().length > 1) {
              <select
                class="topbar-sede-sel"
                aria-label="Finca activa"
                title="Cambiar finca activa"
                [value]="api.sedeId()"
                (change)="onCambiarSede($any($event.target).value)">
                @for (s of api.sedesDisponibles(); track s.codigo) {
                  <option [value]="s.codigo">{{ s.codigo }} · {{ s.nombre }}</option>
                }
              </select>
            } @else if (api.sedesDisponibles().length === 1) {
              <span class="u-role" [title]="api.sedesDisponibles()[0].nombre">{{ api.sedesDisponibles()[0].codigo }}</span>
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
              <div class="avatar">
                {{ auth.initials() }}
                @if (isChristmasSeason) {
                  <svg class="santa-hat" viewBox="0 0 32 24" aria-hidden="true">
                    <path d="M5 17 C7 6, 17 2, 26 7 C22 10, 20 13, 21 17 Z" fill="#d62828" stroke="#9b1c1c" stroke-width="0.9" stroke-linejoin="round"/>
                    <rect x="3" y="15.5" width="20" height="4.5" rx="2.25" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.9"/>
                    <circle cx="27" cy="7.5" r="2.8" fill="#ffffff" stroke="#cbd5e1" stroke-width="0.9"/>
                  </svg>
                }
              </div>
              <span class="u-name">{{ auth.user()?.nombre || 'Planeación S&OP' }}</span>
              @if (!auth.isSuperAdmin()) {
                <span class="u-role" [title]="auth.user()?.rol || 'Sesión Activa'">{{ shortRole(auth.user()?.rol) }}</span>
              }
              <button type="button" class="logout-btn" (click)="auth.logout()" aria-label="Cerrar sesión" title="Cerrar sesión">
                <svg viewBox="0 0 16 16" width="11" height="11" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" style="display:block;"><path d="M8 1.5v5.5"/><path d="M4.5 3.6a5.5 5.5 0 1 0 7 0"/></svg>
              </button>
            </div>
          </div>
        </header>

        <main class="apex-canvas">
          @if (apiCache.globalError(); as gErr) {
            <div class="global-err-banner" role="alert">
              <span>{{ gErr }}</span>
              <button type="button" (click)="apiCache.clearError()" aria-label="Cerrar aviso de error" title="Cerrar">×</button>
            </div>
          }
          <router-outlet></router-outlet>
        </main>
      </div>
    </div>
    <app-toast-host />
  `,
  styles: [`
    .apex-shell {
      display: grid;
      grid-template-columns: var(--apex-sidebar-width) minmax(0, 1fr);
      min-height: 100vh;
      transition: grid-template-columns 0.2s ease;

      &.collapsed {
        grid-template-columns: var(--apex-sidebar-collapsed-width) minmax(0, 1fr);
      }
    }

    .apex-sidebar {
      position: sticky;
      top: 0;
      height: 100vh;
      background: var(--apex-sidebar);
      color: var(--apex-sidebar-fg);
      border-right: 1px solid var(--apex-sidebar-border);
      display: flex;
      flex-direction: column;
      padding: 10px 10px;
      z-index: 20;
    }

    .brand-row {
      position: relative;
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 2px 6px 10px;
      border-bottom: 1px solid var(--apex-sidebar-border);
    }

    .brand-mark {
      width: 34px;
      height: 34px;
      border-radius: 9px;
      background: transparent;
      display: grid;
      place-items: center;
      flex-shrink: 0;
    }

    .collapse-pill {
      position: absolute;
      right: -12px;
      top: 8px;
      width: 24px;
      height: 24px;
      padding: 0;
      line-height: 0;
      border-radius: 50%;
      background: var(--apex-card);
      color: var(--apex-fg);
      border: 1px solid var(--apex-border);
      box-shadow: 0 2px 8px rgba(0, 0, 0, 0.45);
      z-index: 30;
      cursor: pointer;
      display: inline-flex;
      align-items: center;
      justify-content: center;
    }

    .sidebar-nav {
      flex: 1;
      min-height: 0;
      overflow-y: auto;
      overflow-x: hidden;
      padding: 6px 0;
      display: flex;
      flex-direction: column;
      gap: 1px;
    }

    .nav-group-label {
      font-size: 10px;
      font-weight: 700;
      letter-spacing: 0.04em;
      color: #e2e8f0;
      padding: 8px 10px 3px;
    }

    .nav-item {
      display: flex;
      align-items: center;
      gap: 10px;
      padding: 6px 10px;
      border-radius: 8px;
      border-left: 3px solid transparent;
      color: #cbd5e1;
      text-decoration: none;
      font-size: 12.5px;
      font-weight: 500;
      transition: background-color 0.15s ease, color 0.15s ease, border-color 0.15s ease;

      .nav-ico {
        width: 20px;
        height: 20px;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        flex-shrink: 0;
        color: #94a3b8;
        transition: color 0.15s ease;
        svg { width: 18px; height: 18px; display: block; }
      }

      &:hover {
        background: rgba(255, 255, 255, 0.06);
        color: #ffffff;
        .nav-ico { color: #e2e8f0; }
      }

      &.active {
        background: var(--surface-nav-active);
        border-left: 3px solid var(--apex-sidebar-primary);
        color: #f8fafc;
        font-weight: 600;
        .nav-ico { color: var(--apex-sidebar-primary); }
      }
    }

    .sidebar-brand-footer {
      padding: 8px 10px;
      margin-top: 4px;
      gap: 10px;
    }

    .apex-shell.collapsed {
      .brand-row { justify-content: center; padding: 4px 0 18px; }
      .collapse-pill { right: -14px; top: 14px; }
      .nav-group-label, .sbf-text { display: none !important; }
      .sidebar-brand-footer { justify-content: center; flex-direction: column; gap: 8px; padding: 8px 4px; }
      .nav-item {
        justify-content: center;
        padding: 10px 0;
        .nav-ico {
          width: 24px;
          height: 24px;
          svg { width: 22px; height: 22px; }
        }
      }
    }

    .avatar {
      position: relative;
      overflow: visible;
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

    .santa-hat {
      position: absolute;
      top: -10px;
      left: -5px;
      width: 22px;
      height: 17px;
      transform: rotate(-14deg);
      pointer-events: none;
      filter: drop-shadow(0 1px 1.5px rgba(15, 23, 42, 0.22));
    }

    .u-name {
      font-size: 11.5px;
      font-weight: 600;
      color: var(--apex-fg);
      white-space: nowrap;
      max-width: 170px;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .u-role {
      font-size: 10.5px;
      color: var(--apex-muted-fg);
      white-space: nowrap;
      max-width: 105px;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    .apex-main-wrap {
      position: relative;
      display: flex;
      flex-direction: column;
      min-width: 0;
      height: 100dvh;
      overflow: hidden;
    }

    .brand-watermark {
      display: none;
      position: fixed;
      top: 38px;
      left: var(--apex-sidebar-width);
      right: 0;
      bottom: 0;
      pointer-events: none;
      user-select: none;
      place-items: center;
      z-index: 30;
      overflow: hidden;
      transition: left 0.2s ease;

      img {
        width: clamp(220px, 24vw, 360px);
        max-width: 60%;
        height: auto;
        object-fit: contain;
        opacity: 0;
        filter: grayscale(100%);
        mix-blend-mode: multiply;
      }

      &.dark img {
        opacity: 0;
        filter: invert(1) grayscale(100%);
        mix-blend-mode: screen;
      }
    }

    .apex-shell.collapsed .brand-watermark {
      left: var(--apex-sidebar-collapsed-width);
    }

    .apex-topbar {
      position: sticky;
      top: 0;
      z-index: 10;
      min-height: 44px;
      background: var(--apex-card);
      border-bottom: 1px solid var(--apex-border);
      padding: 6px 16px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }

    .topbar-left {
      display: flex;
      align-items: center;
      gap: 8px;
      flex: 1;
      min-width: 0;
      overflow: hidden;
    }

    .topbar-right {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-shrink: 0;
    }

    .topbar-title-wrap {
      display: flex;
      flex-direction: column;
      align-items: flex-start;
      gap: 1px;
      min-width: 0;
      max-width: 100%;
    }
    .topbar-title {
      margin: 0;
      font-size: 14px;
      font-weight: 700;
      line-height: 1.2;
      color: var(--text-primary);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 100%;
    }
    .topbar-sub {
      margin: 0;
      font-size: 11px;
      line-height: 1.25;
      color: var(--text-muted);
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
      max-width: 100%;
    }

    @media (max-width: 960px) {
      .u-role { display: none; }
      .u-name { max-width: 110px; }
    }

    @media (max-width: 640px) {
      .apex-topbar { padding: 6px 10px; gap: 8px; }
      .topbar-sub, .u-name { display: none; }
      .topbar-title { font-size: 13px; }
    }

    .apex-canvas {
      padding: var(--apex-canvas-padding);
      min-width: 0;
      min-height: 0;
      flex: 1 1 0%;
      overflow-y: auto;
      display: flex;
      flex-direction: column;
    }
  `]
})
export class ApexShellComponent implements OnInit, OnDestroy {
  readonly api = inject(SopApiService);
  readonly auth = inject(AuthService);
  readonly apiCache = inject(ApiCacheService);
  private readonly router = inject(Router);
  readonly collapsed = signal(typeof window !== 'undefined' && window.innerWidth <= 1180);
  readonly isChristmasSeason = (() => {
    const d = new Date();
    return d.getMonth() === 11 || (d.getMonth() === 0 && d.getDate() <= 6);
  })();
  readonly currentPath = signal(this.extractPath(this.router.url));
  readonly activeMeta = computed(() => MODULE_META[this.currentPath()] ?? { title: 'Planeación S&OP', subtitle: '' });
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
        this.auth.checkSession();
      });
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

const INT_FMT = new Intl.NumberFormat('es-CO', {
  maximumFractionDigits: 0,
});

const DEC1_FMT = new Intl.NumberFormat('es-CO', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function toFiniteNumber(value: number | null | undefined): number | null {
  if (value === null || value === undefined || (value as unknown) === '') return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}

export function fmtInt(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0';
  return INT_FMT.format(Math.round(n));
}

export function fmtSignedInt(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0';
  const rounded = Math.round(n);
  const formatted = INT_FMT.format(Math.abs(rounded));
  if (rounded > 0) return `+${formatted}`;
  if (rounded < 0) return `-${formatted}`;
  return '0';
}

export function roundDec1(n: number): number {
  const r = Math.round(n * 10) / 10;
  return r === 0 ? 0 : r;
}

export function fmtPct(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0,0%';
  return `${DEC1_FMT.format(roundDec1(n))}%`;
}

export function fmtDec1(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0,0';
  return DEC1_FMT.format(roundDec1(n));
}

export function fmtSem(value: unknown): string {
  const raw = String(value ?? '').trim();
  if (!raw || raw === '-') return raw;
  const clean = raw.replace(/^[sS]/, '').replace(/\.0$/, '');
  if (/^\d{6}$/.test(clean)) return clean.slice(-4);
  if (/^\d{4}$/.test(clean)) return clean;
  if (/^\d{1,2}$/.test(clean)) {
    const yy = String(new Date().getFullYear()).slice(-2);
    return `${yy}${clean.padStart(2, '0')}`;
  }
  return clean;
}

export function currentIsoWeek(): string {
  const now = new Date();
  const d = new Date(Date.UTC(now.getFullYear(), now.getMonth(), now.getDate()));
  const dayNum = d.getUTCDay() || 7;
  d.setUTCDate(d.getUTCDate() + 4 - dayNum);
  const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
  const weekNo = Math.ceil((((d.getTime() - yearStart.getTime()) / 86400000) + 1) / 7);
  return `S${d.getUTCFullYear()}${String(weekNo).padStart(2, '0')}`;
}

export function isActualIsoWeek(sem: unknown, referenceWeek?: string): boolean {
  const target = (referenceWeek || currentIsoWeek()).replace(/^s/i, 'S').trim();
  const norm = String(sem || '').trim();
  return norm === target || `S${norm}` === target;
}

export function isNum(v: unknown): boolean {
  return typeof v === 'number' && Number.isFinite(v);
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function csvCell(v: unknown): string {
  const raw = v === null || v === undefined ? '' : String(v);
  const isNumericNeg = /^-\d+(?:[.,]\d+)?$/.test(raw.trim());
  const safe =
    raw.length > 0 && (/^[=+@\t\r]/.test(raw) || (raw.startsWith('-') && !isNumericNeg))
      ? `'${raw}`
      : raw;
  return `"${safe.replace(/"/g, '""')}"`;
}

export function toCsvRow(values: unknown[]): string {
  return values.map(csvCell).join(',');
}

export function normalizeColorLabel(raw: unknown): string {
  return String(raw ?? '')
    .trim()
    .replace(/\s+/g, ' ')
    .replace(/\b\p{L}/gu, ch => ch.toUpperCase());
}

export function downloadCsv(content: string, filename: string, bom = true): void {
  const stamp = new Date().toISOString().slice(0, 10).replace(/-/g, '');
  const stampedName =
    /\.csv$/i.test(filename) && !/_20\d{6}\.csv$/i.test(filename)
      ? filename.replace(/\.csv$/i, `_${stamp}.csv`)
      : filename;
  const body = content.startsWith('sep=,') ? content : `sep=,\r\n${content}`;
  const payload = bom ? '\uFEFF' + body : body;
  downloadBlob(new Blob([payload], { type: 'text/csv;charset=utf-8;' }), stampedName);
}

export function chartTheme(dark: boolean): {
  axisClr: string;
  gridClr: string;
  labelClr: string;
  pillBg: string;
  primary: string;
  dataBlue: string;
  amber: string;
  terracota: string;
  actual: string;
  plan: string;
  target: string;
  positive: string;
  warn: string;
  negative: string;
  grid: string;
  axis: string;
  zeroLine: string;
  tpPrimary: string;
  tpSecondary: string;
  tpCap: string;
  tpSlack: string;
  tpWarn: string;
  tpDanger: string;
  budget: string;
  palette: string[];
  mixPalette: string[];
  yAxisFormatCompact: (v: number) => string;
  ySplitLine: { lineStyle: { color: string; type: 'dashed' } };
  xSplitLine: { show: false };
  zeroAxisLine: { onZero: true; lineStyle: { color: string; width: number } };
} {
  const cssVar = (name: string, fallback: string): string => {
    if (typeof document === 'undefined') return fallback;
    const v = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return v || fallback;
  };
  const axis = cssVar('--chart-axis', dark ? '#94a3b8' : '#334155');
  const grid = cssVar('--chart-grid', 'rgba(148, 163, 184, 0.14)');
  const zeroLine = cssVar('--chart-zero-line', dark ? 'rgba(255,255,255,0.25)' : 'rgba(15,23,42,0.32)');
  const actual = dark ? '#f8fafc' : '#0f172a';
  const tpPrimary = cssVar('--tp-brand-primary', dark ? '#5cb89e' : '#3b7a68');
  const tpSecondary = cssVar('--tp-series-secondary', dark ? '#9cb4bf' : '#7a96a3');
  const tpCap = cssVar('--tp-series-cap', dark ? '#cbd5e1' : '#8c969e');
  const tpSlack = cssVar('--tp-series-slack', dark ? '#2a3330' : '#e2e8e5');
  const tpWarn = cssVar('--tp-state-warn', dark ? '#ebb359' : '#d99026');
  const tpDanger = cssVar('--tp-state-danger', dark ? '#e68967' : '#cf6743');
  return {
    axisClr: axis,
    gridClr: grid,
    labelClr: dark ? '#e2e8f0' : '#0f172a',
    pillBg: dark ? 'rgba(10, 26, 22, 0.92)' : 'rgba(255, 255, 255, 0.94)',
    primary: tpPrimary,
    dataBlue: tpCap,
    amber: tpWarn,
    terracota: tpDanger,
    actual,
    plan: tpSecondary,
    target: tpCap,
    positive: tpPrimary,
    warn: tpWarn,
    negative: tpDanger,
    grid,
    axis,
    zeroLine,
    tpPrimary,
    tpSecondary,
    tpCap,
    tpSlack,
    tpWarn,
    tpDanger,
    budget: tpWarn,
    palette: [tpPrimary, tpSecondary, tpCap, tpSlack, '#475569'],
    mixPalette: [tpPrimary, tpSecondary, tpCap, '#475569', '#64748b'],
    yAxisFormatCompact: (v: number) =>
      v === 0 ? '0' : Math.abs(v) >= 1000 ? `${Math.round(v / 1000)}k` : `${Math.round(v)}`,
    ySplitLine: { lineStyle: { color: grid, type: 'dashed' } },
    xSplitLine: { show: false },
    zeroAxisLine: { onZero: true, lineStyle: { color: zeroLine, width: 1.5 } },
  };
}

/**
 * UX-AUDIT-01 (4): mapa ÚNICO de color por tipo de flor, para que todas las vistas usen el
 * mismo (antes /curvas invertía Daisy/Novelty y /dashboard pintaba Novelty gris verdoso).
 * Canónico = el de /balance-sop: Daisy verde, Novelty naranja, Cushion gris.
 */
export function colorPorFlor(flor: string, dark: boolean): string {
  const f = String(flor || '').toLowerCase();
  const t = chartTheme(dark);
  if (f.includes('daisy')) return t.tpPrimary;      // verde
  if (f.includes('novelty')) return t.tpWarn;       // naranja
  if (f.includes('cushion')) return t.tpCap;        // gris
  return t.tpSecondary;
}

export function withAlpha(hexOrColor: string, alpha: number): string {
  const c = String(hexOrColor || '').trim();
  if (c.startsWith('#')) {
    const raw = c.slice(1);
    const full = raw.length === 3 ? raw.split('').map(ch => ch + ch).join('') : raw.slice(0, 6);
    if (full.length === 6) {
      const r = parseInt(full.slice(0, 2), 16);
      const g = parseInt(full.slice(2, 4), 16);
      const b = parseInt(full.slice(4, 6), 16);
      if (Number.isFinite(r) && Number.isFinite(g) && Number.isFinite(b)) {
        return `rgba(${r}, ${g}, ${b}, ${alpha})`;
      }
    }
  }
  return c;
}

export const GOAL_LINE_STYLES = {
  base: (color: string) => ({ color, width: 2.5, type: 'solid' as const }),
  min: (color: string) => ({ color, width: 1.75, type: [8, 4] as number[] }),
  cap: (color: string) => ({ color, width: 1.5, type: [6, 3, 2, 3] as number[] }),
  stretch: (color: string) => ({ color, width: 1.25, type: [3, 3] as number[] }),
  inv: (color: string) => ({ color, width: 1.5, type: [4, 4] as number[] }),
};

export function goalLineStyleForKind(kind: string | undefined, color: string) {
  if (kind === 'min') return GOAL_LINE_STYLES.min(color);
  if (kind === 'cap') return GOAL_LINE_STYLES.cap(color);
  if (kind === 'stretch') return GOAL_LINE_STYLES.stretch(color);
  if (kind === 'inv') return GOAL_LINE_STYLES.inv(color);
  return GOAL_LINE_STYLES.base(color);
}

export function resolveIbcsColor(
  item: { ibcs_tier?: string; semantic_role?: string; color_ibcs?: string; cobertura_pct?: number },
  theme: { tpPrimary: string; tpSecondary: string; tpWarn: string; tpDanger: string; tpCap?: string },
): string {
  const role = String(item.semantic_role || '').toLowerCase();
  const tier = String(item.ibcs_tier || '').toLowerCase();
  if (role === 'deficit' || tier === 'danger') return theme.tpDanger;
  if (role === 'tight' || tier === 'warn') return theme.tpWarn;
  if (role === 'surplus') return theme.tpSecondary;
  if (role === 'target' || tier === 'ok') return theme.tpPrimary;
  if (tier === 'inv' || tier === 'neutral') return theme.tpCap || theme.tpSecondary;

  const cob = Number(item.cobertura_pct ?? 100);
  const legacy = String(item.color_ibcs || '').toLowerCase();
  if (legacy === '#ef4444' || cob < 90) return theme.tpDanger;
  if (legacy === '#f59e0b' || cob < 95) return theme.tpWarn;
  if (legacy === '#3b82f6' || cob > 110) return theme.tpSecondary;
  return theme.tpPrimary;
}

export function crispLabelPill(dark: boolean, color?: string): Record<string, any> {
  return {
    color: color || (dark ? '#e2e8f0' : '#0f172a'),
    backgroundColor: dark ? 'rgba(18, 19, 22, 0.92)' : 'rgba(255, 255, 255, 0.94)',
    borderColor: dark ? '#3f3f46' : '#cbd5e1',
    borderWidth: 1,
    borderRadius: 4,
    padding: [3, 6],
    shadowBlur: 6,
    shadowColor: dark ? 'rgba(0, 0, 0, 0.4)' : 'rgba(15, 23, 42, 0.08)',
  };
}

export function crispTooltip(dark: boolean, trigger: 'axis' | 'item' = 'axis'): Record<string, any> {
  return {
    trigger,
    confine: true,
    transitionDuration: 0,
    position: (pos: number[], _p: any, _dom: any, _rect: any, size: any) => {
      const [x, y] = pos;
      const viewW = size?.viewSize?.[0] || 800;
      const viewH = size?.viewSize?.[1] || 300;
      const boxW = size?.contentSize?.[0] || 180;
      const boxH = size?.contentSize?.[1] || 80;
      const rawLeft = x + boxW + 24 > viewW ? x - boxW - 18 : x + 18;
      const left = Math.max(8, Math.min(rawLeft, viewW - boxW - 8));
      const top = y < viewH * 0.55
        ? Math.min(viewH - boxH - 8, Math.max(viewH * 0.55, y + 18))
        : Math.max(8, y - boxH - 18);
      return [left, top];
    },
    backgroundColor: dark ? 'rgba(18, 19, 22, 0.94)' : 'rgba(15, 23, 42, 0.92)',
    borderColor: dark ? 'rgba(63, 63, 70, 0.85)' : 'rgba(51, 65, 85, 0.85)',
    borderWidth: 1,
    padding: [8, 12],
    textStyle: {
      color: '#f8fafc',
      fontFamily: 'Geist, Inter, system-ui, -apple-system, sans-serif',
      fontSize: 12,
      fontWeight: 500,
    },
    extraCssText:
      'backdrop-filter: blur(8px); font-variant-numeric: tabular-nums lining-nums; box-shadow: 0 8px 24px -4px rgba(2, 6, 23, 0.38); border-radius: 8px; -webkit-font-smoothing: subpixel-antialiased; text-rendering: optimizeLegibility; will-change: auto;',
  };
}

export async function copyTextToClipboard(text: string): Promise<boolean> {
  try {
    if (typeof navigator !== 'undefined' && navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fallback para contextos HTTP LAN sin permisos de Clipboard API
  }
  try {
    if (typeof document === 'undefined') return false;
    const ta = document.createElement('textarea');
    ta.value = text;
    ta.setAttribute('readonly', '');
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
}

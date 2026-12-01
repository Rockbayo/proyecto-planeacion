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

export function fmtPct(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0,0%';
  return `${DEC1_FMT.format(n)}%`;
}

export function fmtDec1(value: number | null | undefined): string {
  const n = toFiniteNumber(value);
  if (n === null) return '0,0';
  return DEC1_FMT.format(n);
}

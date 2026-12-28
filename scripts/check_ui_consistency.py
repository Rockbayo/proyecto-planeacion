"""Candado CI de consistencia UI (Paso 5): evita duplicar clases base de styles.scss en features/."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent / "frontend-angular" / "src" / "app" / "features"

FORBIDDEN_CSS_RULES = re.compile(
    r"^\s*\.(subtabs-wrap|cat-head|card-title|card-sub|head-tools|loading-box)\s*\{",
    re.MULTILINE,
)

FORBIDDEN_INLINE_PATTERNS = [
    re.compile(r'style="text-align:\s*center;\s*padding:\s*24px'),
    re.compile(r'style="margin:\s*0\s+0\s+10px;?"'),
]

TOOLBAR_FLEX_LINE = re.compile(
    r"\.(?:act-btns|mode-row|btn-row|toolbar|tools|actions)[^{]*\{[^}]*display:\s*flex[^}]*\}"
)


def main() -> int:
    violations: list[str] = []
    for ts_file in sorted(ROOT.rglob("*.component.ts")):
        rel = ts_file.relative_to(ROOT.parent.parent.parent.parent)
        text = ts_file.read_text(encoding="utf-8")
        for m in FORBIDDEN_CSS_RULES.finditer(text):
            violations.append(f"{rel}: clase CSS base duplicada '.{m.group(1)} {{' (usar styles.scss)")
        for pat in FORBIDDEN_INLINE_PATTERNS:
            if pat.search(text):
                violations.append(f"{rel}: estilo inline estático prohibido ({pat.pattern}); usar .u-empty-cell / .u-err-msg")
        for m in TOOLBAR_FLEX_LINE.finditer(text):
            if "align-items" not in m.group(0):
                violations.append(f"{rel}: barra flex '{m.group(0)[:55]}...' sin align-items: center")
    if violations:
        print("UI Consistency Check FAILED:")
        for v in violations:
            print("  -", v)
        return 1
    print("UI Consistency Check OK (0 duplicados base ni estilos inline prohibidos).")
    return 0


if __name__ == "__main__":
    sys.exit(main())

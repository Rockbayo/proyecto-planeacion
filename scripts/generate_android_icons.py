"""Genera los íconos oficiales de TerraPlan Campo para Android (mdpi..xxxhdpi)."""
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC_ICON = ROOT / "frontend-angular" / "src" / "assets" / "brand" / "terraplan" / "mark-square.png"
ANDROID_RES = ROOT / "frontend-angular" / "android" / "app" / "src" / "main" / "res"
BG_COLOR = (248, 250, 249, 255)


def main() -> None:
    if not SRC_ICON.exists() or not ANDROID_RES.exists():
        raise SystemExit(f"Faltan rutas requeridas: {SRC_ICON} / {ANDROID_RES}")

    src = Image.open(SRC_ICON).convert("RGBA")
    legacy_sizes = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}
    fg_sizes = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}

    for dpi, sz in legacy_sizes.items():
        d = ANDROID_RES / f"mipmap-{dpi}"
        d.mkdir(parents=True, exist_ok=True)

        canvas = Image.new("RGBA", (sz, sz), BG_COLOR)
        pad = int(sz * 0.14)
        inner = src.resize((sz - 2 * pad, sz - 2 * pad), Image.Resampling.LANCZOS)
        canvas.alpha_composite(inner, (pad, pad))

        mask = Image.new("L", (sz, sz), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, sz - 1, sz - 1], radius=int(sz * 0.22), fill=255)
        out = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        out.paste(canvas, (0, 0), mask)
        out.save(d / "ic_launcher.png")

        rmask = Image.new("L", (sz, sz), 0)
        ImageDraw.Draw(rmask).ellipse([0, 0, sz - 1, sz - 1], fill=255)
        rout = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        rout.paste(canvas, (0, 0), rmask)
        rout.save(d / "ic_launcher_round.png")

    for dpi, sz in fg_sizes.items():
        d = ANDROID_RES / f"mipmap-{dpi}"
        d.mkdir(parents=True, exist_ok=True)
        fg = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        icon_sz = int(sz * 0.58)
        offset = (sz - icon_sz) // 2
        inner = src.resize((icon_sz, icon_sz), Image.Resampling.LANCZOS)
        fg.alpha_composite(inner, (offset, offset))
        fg.save(d / "ic_launcher_foreground.png")

    print("Android launcher icons generated OK.")


if __name__ == "__main__":
    main()

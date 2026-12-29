"""Genera los íconos de Regional Planning Campo para Android (mdpi..xxxhdpi)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
RP_ICON = ROOT / "frontend-angular" / "src" / "assets" / "brand" / "regional-planning" / "mark-square.png"
TP_ICON = ROOT / "frontend-angular" / "src" / "assets" / "brand" / "terraplan" / "mark-square.png"
ANDROID_RES = ROOT / "frontend-angular" / "android" / "app" / "src" / "main" / "res"
BG_COLOR = (248, 250, 252, 255)
RP_NAVY = (30, 64, 175, 255)
RP_CYAN = (14, 165, 233, 255)


def _build_rp_fallback_icon(size: int = 512) -> Image.Image:
    """Genera un ícono vectorial Navy-Cobalto RP si no existe mark-square.png."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    pad = int(size * 0.06)
    draw.rounded_rectangle([pad, pad, size - pad, size - pad], radius=int(size * 0.22), fill=RP_NAVY)
    ring = int(size * 0.14)
    draw.arc([ring, ring, size - ring, size - ring], start=210, end=30, fill=RP_CYAN, width=max(6, size // 24))
    font = ImageFont.load_default()
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", int(size * 0.36))
    except Exception:
        pass
    bbox = draw.textbbox((0, 0), "RP", font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2 - bbox[0], (size - th) / 2 - bbox[1]), "RP", fill=(255, 255, 255, 255), font=font)
    return img


def main() -> None:
    if not ANDROID_RES.exists():
        raise SystemExit(f"Falta ruta Android res: {ANDROID_RES}")

    src_path = RP_ICON if RP_ICON.exists() else (TP_ICON if TP_ICON.exists() else None)
    src = Image.open(src_path).convert("RGBA") if src_path is not None else _build_rp_fallback_icon(512)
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

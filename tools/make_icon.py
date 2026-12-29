"""Generate assets/app.ico and assets/app.png (run with Pillow installed)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

S = 1024  # working resolution


def lerp_color(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))  # type: ignore[return-value]


def horizontal_gradient(size: tuple[int, int], stops: list[tuple[float, tuple[int, int, int]]]) -> Image.Image:
    w, h = size
    img = Image.new("RGBA", size)
    pixels = img.load()
    for x in range(w):
        t = x / max(1, w - 1)
        for i in range(len(stops) - 1):
            t0, c0 = stops[i]
            t1, c1 = stops[i + 1]
            if t0 <= t <= t1:
                k = (t - t0) / max(1e-9, t1 - t0)
                color = lerp_color(c0, c1, k)
                break
        else:
            color = stops[-1][1]
        for y in range(h):
            pixels[x, y] = (*color, 255)
    return img


def radial_glow(size: int, color: tuple[int, int, int], max_alpha: int) -> Image.Image:
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pixels = glow.load()
    half = size / 2.0
    for y in range(size):
        for x in range(size):
            d = ((x - half) ** 2 + (y - half) ** 2) ** 0.5 / half
            if d < 1.0:
                pixels[x, y] = (*color, int(max_alpha * (1.0 - d) ** 2))
    return glow


def build_master() -> Image.Image:
    # Base rounded square with vertical gradient.
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(base)
    top, bottom = (29, 40, 34), (9, 13, 11)
    for y in range(S):
        color = lerp_color(top, bottom, y / (S - 1))
        draw.line([(0, y), (S, y)], fill=(*color, 255))

    # Ambient glows.
    base.alpha_composite(radial_glow(900, (62, 221, 150), 46), dest=(-260, -300))
    base.alpha_composite(radial_glow(800, (255, 180, 70), 28), dest=(420, 420))

    bar_top, bar_h = 454, 116
    track_left, track_right = 142, 882
    track = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    td = ImageDraw.Draw(track)
    td.rounded_rectangle((track_left, bar_top, track_right, bar_top + bar_h), radius=bar_h // 2, fill=(37, 50, 43, 255))
    td.rounded_rectangle((track_left, bar_top, track_right, bar_top + bar_h), radius=bar_h // 2, outline=(255, 255, 255, 30), width=5)
    base.alpha_composite(track)

    # Filled part: green -> yellow -> red.
    fill_right = 704
    fill_w = fill_right - track_left
    fill = horizontal_gradient(
        (fill_w, bar_h),
        [(0.0, (46, 213, 115)), (0.52, (255, 212, 59)), (1.0, (255, 77, 79))],
    )
    # Vertical shading for a slight 3D feel.
    shade = Image.new("RGBA", (fill_w, bar_h), (0, 0, 0, 0))
    sp = shade.load()
    for y in range(bar_h):
        t = y / (bar_h - 1)
        alpha = int(40 * abs(t - 0.42)) if t < 0.42 else int(48 * (t - 0.42))
        value = (255, 255, 255, alpha) if t < 0.42 else (0, 0, 0, alpha)
        for x in range(fill_w):
            sp[x, y] = value
    fill.alpha_composite(shade)
    fill_mask = Image.new("L", (fill_w, bar_h), 0)
    ImageDraw.Draw(fill_mask).rounded_rectangle((0, 0, fill_w - 1, bar_h - 1), radius=bar_h // 2, fill=255)
    base.paste(fill, (track_left, bar_top), fill_mask)

    # Soft white glow at the leading edge.
    glow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.rounded_rectangle((fill_right - 70, bar_top + 12, fill_right - 4, bar_top + bar_h - 12), radius=40, fill=(255, 255, 255, 92))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    # Clip the glow to the filled pill.
    glow_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(glow_mask).rounded_rectangle((track_left, bar_top, fill_right, bar_top + bar_h), radius=bar_h // 2, fill=255)
    glow.putalpha(Image.composite(glow.getchannel("A"), Image.new("L", (S, S), 0), glow_mask))
    base.alpha_composite(glow)

    # Crisp leading edge highlight.
    edge = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ed = ImageDraw.Draw(edge)
    ed.rounded_rectangle((fill_right - 26, bar_top + 30, fill_right - 12, bar_top + bar_h - 30), radius=7, fill=(255, 255, 255, 190))
    base.alpha_composite(edge)

    # Quarter ticks across the whole bar.
    ticks = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(ticks)
    for frac in (0.25, 0.5, 0.75):
        x = int(track_left + (track_right - track_left) * frac)
        color = (0, 0, 0, 58) if x < fill_right else (255, 255, 255, 24)
        tdraw.rectangle((x - 4, bar_top + 4, x + 4, bar_top + bar_h - 4), fill=color)
    tick_mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(tick_mask).rounded_rectangle((track_left, bar_top, track_right, bar_top + bar_h), radius=bar_h // 2, fill=255)
    ticks.putalpha(Image.composite(ticks.getchannel("A"), Image.new("L", (S, S), 0), tick_mask))
    base.alpha_composite(ticks)

    # Top sheen inside the tracks.
    sheen = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.rounded_rectangle((track_left + 24, bar_top + 6, track_right - 24, bar_top + 16), radius=5, fill=(255, 255, 255, 38))
    base.alpha_composite(sheen)

    # Rounded-square mask clips all decorations.
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((54, 54, S - 54, S - 54), radius=232, fill=255)
    out = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    out.paste(base, (0, 0), mask)

    border = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle((58, 58, S - 58, S - 58), radius=228, outline=(255, 255, 255, 44), width=7)
    out.alpha_composite(border)
    return out


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master = build_master()
    icon_256 = master.resize((256, 256), Image.Resampling.LANCZOS)
    icon_256.save(ASSETS / "app.png")
    icon_256.save(
        ASSETS / "app.ico",
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)],
    )
    print(f"Wrote {ASSETS / 'app.ico'} and {ASSETS / 'app.png'}")


if __name__ == "__main__":
    main()

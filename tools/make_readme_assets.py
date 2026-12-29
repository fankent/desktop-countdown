"""Compose documentation images from the widget-captured top strips.

Run tools/capture_readme_assets.py first: it produces the bar_*.png strips
from the application's own overlay/pill widgets (no desktop content).

Outputs:
* screenshots/overlay_states.png — green -> yellow -> red -> flash progression
* screenshots/height_states.png   — default 10 px bar vs. adjusted 18 px bar
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "screenshots"
W = 1800
PAD = 16
HEADER = 40
STRIP_H = 84
GAP = 14

OVERLAY_ROWS = [
    ("bar_green.png", "开始 · 绿色", "进度条从满宽起步，随剩余时间从右向左缩短", (111, 231, 172)),
    ("bar_yellow.png", "过半 · 黄色", "约 50% · 颜色与宽度同步变化", (255, 213, 77)),
    ("bar_red.png", "接近结束 · 红色", "约 10% 剩余 · 颜色收束为红色", (255, 112, 112)),
    ("bar_flash.png", "时间到 · 红色闪烁", "全宽脉冲约 2.4 秒后自动隐藏", (255, 112, 112)),
]

HEIGHT_ROWS = [
    ("bar_green.png", "默认 10 px", "细条贴顶，几乎不占视觉空间", (111, 231, 172)),
    ("bar_green_thick.png", "调高至 18 px", "计时中实时加粗，面板预览条与剩余时间胶囊同步让位", (160, 240, 130)),
]


def compose(rows: list[tuple[str, str, str, tuple[int, int, int]]], filename: str) -> None:
    title_font = ImageFont.truetype("C:/Windows/Fonts/msyhbd.ttc", 22)
    desc_font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 17)
    total_h = PAD * 2 + len(rows) * (HEADER + STRIP_H) + (len(rows) - 1) * GAP
    canvas = Image.new("RGB", (W, total_h), (12, 16, 14))
    draw = ImageDraw.Draw(canvas)

    y = PAD
    for filename_in, title, desc, color in rows:
        row_h = HEADER + STRIP_H
        draw.rounded_rectangle((PAD, y, PAD + W - 2 * PAD, y + row_h), radius=14, fill=(23, 32, 28))

        strip = Image.open(SHOTS / filename_in).convert("RGB").crop((0, 0, W - 2 * PAD, STRIP_H))
        mask = Image.new("L", strip.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, -16, strip.width - 1, strip.height - 1), radius=14, fill=255)
        canvas.paste(strip, (PAD, y + HEADER), mask)

        draw.text((PAD + 22, y + 7), title, font=title_font, fill=color)
        tw = draw.textlength(title, font=title_font)
        draw.text((PAD + 22 + tw + 16, y + 11), desc, font=desc_font, fill=(150, 164, 155))
        draw.line((PAD + 1, y + HEADER - 1, PAD + W - 2 * PAD - 1, y + HEADER - 1), fill=(255, 255, 255, 20), width=1)
        y += row_h + GAP

    SHOTS.mkdir(exist_ok=True)
    out = SHOTS / filename
    canvas.save(out)
    print("wrote", out, canvas.size)


def main() -> None:
    compose(OVERLAY_ROWS, "overlay_states.png")
    compose(HEIGHT_ROWS, "height_states.png")


if __name__ == "__main__":
    main()

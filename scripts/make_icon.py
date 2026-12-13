"""Generate multi-size Windows .ico icon for NotchFlow."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def generate_ico(out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    size = 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Outer squircle dark badge
    draw.rounded_rectangle((12, 12, 244, 244), radius=58, fill=(13, 16, 23, 255), outline=(48, 56, 74, 255), width=4)

    # Top notch silhouette
    draw.rounded_rectangle((54, 42, 202, 84), radius=21, fill=(59, 130, 246, 255))

    # Expanded Dynamic Island pill below
    draw.rounded_rectangle((46, 114, 210, 198), radius=34, fill=(244, 246, 250, 255))

    # Mini equalizer bars inside the pill
    bar_specs = [(84, 146, 98, 168), (110, 134, 124, 180), (136, 140, 150, 174), (162, 148, 176, 166)]
    for x0, y0, x1, y1 in bar_specs:
        draw.rounded_rectangle((x0, y0, x1, y1), radius=6, fill=(13, 16, 23, 255))

    img.save(
        out_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )


if __name__ == "__main__":
    generate_ico(Path(__file__).resolve().parent.parent / "assets" / "notchflow.ico")

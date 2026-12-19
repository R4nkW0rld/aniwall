#!/usr/bin/env python3
"""Generate PNG/ICO application icon assets from a consistent vector-like design."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def make_icon(size: int = 512) -> Image.Image:
    scale = 4
    canvas_size = size * scale
    image = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Background panel with vertical blue-purple gradient.
    top = (24, 36, 74)
    bottom = (75, 44, 128)
    for y in range(canvas_size):
        t = y / max(1, canvas_size - 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3)) + (255,)
        draw.line([(0, y), (canvas_size, y)], fill=color)

    # Rounded mask.
    mask = Image.new("L", (canvas_size, canvas_size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, canvas_size - 1, canvas_size - 1], radius=canvas_size // 5, fill=255
    )
    image.putalpha(mask)

    def p(x: float, y: float) -> tuple[int, int]:
        return (round(x * canvas_size), round(y * canvas_size))

    # Sun / moon with glow rings.
    sun_center = p(0.69, 0.31)
    for radius, color in [(0.155, (255, 196, 120)), (0.12, (255, 222, 160)), (0.085, (255, 247, 230))]:
        r = radius * canvas_size
        draw.ellipse(
            [
                sun_center[0] - r,
                sun_center[1] - r,
                sun_center[0] + r,
                sun_center[1] + r,
            ],
            fill=color,
        )

    # Mountain layers.
    draw.polygon(
        [p(0.0, 0.82), p(0.23, 0.48), p(0.40, 0.68), p(0.58, 0.38), p(0.83, 0.70), p(1.0, 0.55), p(1.0, 1.0), p(0.0, 1.0)],
        fill=(38, 48, 98),
    )
    draw.polygon(
        [p(0.0, 0.91), p(0.20, 0.64), p(0.37, 0.80), p(0.52, 0.60), p(0.73, 0.84), p(0.90, 0.68), p(1.0, 0.78), p(1.0, 1.0), p(0.0, 1.0)],
        fill=(22, 28, 60),
    )
    # Snow caps.
    draw.polygon([p(0.455, 0.56), p(0.52, 0.60), p(0.565, 0.52), p(0.585, 0.635), p(0.52, 0.60)], fill=(188, 214, 255))
    draw.polygon([p(0.17, 0.635), p(0.20, 0.64), p(0.225, 0.66), p(0.20, 0.68)], fill=(150, 180, 240))

    # Subtle border.
    draw.rounded_rectangle(
        [2 * scale, 2 * scale, canvas_size - 2 * scale, canvas_size - 2 * scale],
        radius=canvas_size // 5,
        outline=(120, 162, 255, 190),
        width=6 * scale,
    )
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    common = ROOT / "packaging" / "common"
    common.mkdir(parents=True, exist_ok=True)
    icon = make_icon(512)
    icon.save(common / "icon.png")
    # Multi-resolution Windows icon.
    icon.save(
        common / "icon.ico",
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    # 256px PNG is convenient for macOS iconset generation and package metadata.
    icon.resize((256, 256), Image.Resampling.LANCZOS).save(common / "icon-256.png")
    print(f"Wrote icons to {common}")


if __name__ == "__main__":
    main()

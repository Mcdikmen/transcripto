"""Render the Transcripto app icon (PNG + multi-size ICO) into transcripto/assets/.

Run once after changing the design:  .venv\\Scripts\\python scripts\\make_icon.py
Requires Pillow (requirements-build.txt).
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "transcripto" / "assets"
S = 1024  # master canvas; scaled down for every ICO size

TOP = (99, 102, 241)      # indigo
BOTTOM = (124, 58, 237)   # violet
REC = (244, 63, 94)       # rose "recording" dot


def _gradient(size: int) -> Image.Image:
    grad = Image.new("RGB", (1, size))
    for y in range(size):
        k = y / (size - 1)
        grad.putpixel((0, y), tuple(round(a + (b - a) * k) for a, b in zip(TOP, BOTTOM)))
    return grad.resize((size, size))


def render() -> Image.Image:
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))

    # Rounded-square tile with a soft shadow.
    margin, radius = 56, 220
    shadow = Image.new("L", (S, S), 0)
    ImageDraw.Draw(shadow).rounded_rectangle((margin, margin + 24, S - margin, S - margin + 24), radius, fill=110)
    img.paste((20, 10, 60, 255), (0, 0), shadow.filter(ImageFilter.GaussianBlur(28)))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle((margin, margin, S - margin, S - margin), radius, fill=255)
    img.paste(_gradient(S), (0, 0), mask)

    d = ImageDraw.Draw(img)
    # Waveform: five rounded bars, symmetric, white.
    heights = [230, 420, 600, 420, 230]
    bar_w, gap = 92, 54
    total = len(heights) * bar_w + (len(heights) - 1) * gap
    x = (S - total) // 2
    cy = S // 2 + 10
    for h in heights:
        d.rounded_rectangle((x, cy - h // 2, x + bar_w, cy + h // 2), bar_w // 2, fill=(255, 255, 255, 255))
        x += bar_w + gap

    # Recording dot with a white ring, top-right.
    r, cx, cyd = 92, S - margin - 150, margin + 150
    d.ellipse((cx - r - 22, cyd - r - 22, cx + r + 22, cyd + r + 22), fill=(255, 255, 255, 255))
    d.ellipse((cx - r, cyd - r, cx + r, cyd + r), fill=REC + (255,))
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    master = render()
    master.resize((256, 256), Image.LANCZOS).save(OUT / "icon.png")
    sizes = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(OUT / "icon.ico", sizes=sizes)
    print(f"Wrote {OUT / 'icon.png'} and {OUT / 'icon.ico'}")


if __name__ == "__main__":
    main()

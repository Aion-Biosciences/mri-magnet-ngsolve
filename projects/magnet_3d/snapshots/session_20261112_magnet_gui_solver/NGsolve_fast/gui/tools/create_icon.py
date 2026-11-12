"""Rebuild the local, font-independent Magnet Studio launcher icon."""
from pathlib import Path

from PIL import Image, ImageDraw


ASSETS = Path(__file__).resolve().parents[1] / "web" / "assets"
SIZES = (16, 24, 32, 48, 64, 128, 256)
M_POINTS = [(48, 191), (48, 89), (73, 89), (113, 139), (153, 89),
            (178, 89), (178, 191), (151, 191), (151, 130), (113, 178),
            (75, 130), (75, 191)]
ARROW = [(176, 78), (213, 41)]
HEAD = [(188, 41), (213, 41), (213, 66)]


def render(size=256):
    scale = 4
    image = Image.new("RGBA", (256 * scale, 256 * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8 * scale, 8 * scale, 248 * scale, 248 * scale),
                           radius=48 * scale, fill="#18212e",
                           outline="#546171", width=2 * scale)
    draw.polygon([(x * scale, y * scale) for x, y in M_POINTS], fill="#f49a39")
    for points in (ARROW, HEAD):
        draw.line([(x * scale, y * scale) for x, y in points],
                  fill="#f6bc6b", width=10 * scale, joint="curve")
        for x, y in points:
            draw.ellipse(((x - 5) * scale, (y - 5) * scale,
                          (x + 5) * scale, (y + 5) * scale), fill="#f6bc6b")
    return image.resize((size, size), Image.Resampling.LANCZOS)


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    points = " ".join(f"{x},{y}" for x, y in M_POINTS)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" role="img" aria-label="Magnet Studio">
  <rect x="8" y="8" width="240" height="240" rx="48" fill="#18212e" stroke="#546171" stroke-width="2"/>
  <polygon points="{points}" fill="#f49a39"/>
  <g fill="none" stroke="#f6bc6b" stroke-width="10" stroke-linecap="round" stroke-linejoin="round">
    <path d="M176 78 L213 41"/>
    <path d="M188 41 H213 V66"/>
  </g>
</svg>
'''
    (ASSETS / "magnet-studio.svg").write_text(svg, encoding="utf-8")
    icon = render()
    icon.save(ASSETS / "magnet-studio.png")
    icon.save(ASSETS / "magnet-studio.ico", sizes=[(s, s) for s in SIZES])
    with Image.open(ASSETS / "magnet-studio.ico") as loaded:
        actual = loaded.ico.sizes()
        assert actual == {(s, s) for s in SIZES}, actual
        for size in sorted(actual):
            frame = loaded.ico.getimage(size)
            frame.load()
            assert frame.size == size and frame.mode == "RGBA"
    print("Created SVG, 256px PNG, and ICO sizes: " + ", ".join(map(str, SIZES)))


if __name__ == "__main__":
    main()

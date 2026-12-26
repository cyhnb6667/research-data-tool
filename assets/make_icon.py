"""Generate assets/app.ico for the Windows build.

The .ico is a binary file, so it is generated during CI packaging instead of
being committed to the repository. Run locally with:

    pip install pillow
    python assets/make_icon.py
"""

from pathlib import Path

from PIL import Image, ImageDraw

SIZE = 256
BLUE = (37, 99, 235, 255)
AMBER = (251, 191, 36, 255)
WHITE = (255, 255, 255, 255)


def main() -> None:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle([8, 8, SIZE - 8, SIZE - 8], radius=44, fill=BLUE)
    # Axes
    draw.line([(52, 204), (52, 52)], fill=WHITE, width=10)
    draw.line([(52, 204), (212, 204)], fill=WHITE, width=10)
    # Data line with markers
    points = [(66, 178), (108, 128), (146, 148), (196, 72)]
    draw.line(points, fill=AMBER, width=13, joint="curve")
    for x, y in points:
        draw.ellipse([x - 11, y - 11, x + 11, y + 11], fill=WHITE)
    out = Path(__file__).resolve().parent / "app.ico"
    image.save(
        out,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"Wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()

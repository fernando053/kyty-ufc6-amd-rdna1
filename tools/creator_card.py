#!/usr/bin/env python3
"""Build a side-by-side comparison card (PNG) from two gameplay screenshots.

Examples
--------
    python tools/creator_card.py left.png right.png \
        --left-label "0.5 - softer / faster" --right-label "0.7 + FORCE - default" \
        --left-fps "faster, softer" --right-fps "59.5 median / 60 mean" \
        --title "UFC 6 on RX 5700 XT: 0.5 vs 0.7 + FORCE" \
        --footer "RX 5700 XT / amdvlk 26.12.1 / 1920x1080 - BYO game dump" \
        --output ufc6-comparison.png

    python tools/creator_card.py a.png b.png \
        --left-label "0.7 without FORCE" --right-label "0.7 + FORCE" \
        --left-fps "~43.8 fps median" --right-fps "~59.5 fps median / 60 mean" \
        -o 0.7-vs-force.png

    python tools/creator_card.py --selftest

Requires Pillow (PIL).  If Pillow is missing, the script prints a short install
hint and exits with code 2 instead of a traceback.  The output is a static PNG
built from the two images plus the supplied labels/title/footer; no personal
paths or input folder paths are drawn into the card (when a label is omitted,
only the file name without its folder is used).
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except Exception as exc:  # Pillow missing or broken: stay importable for --help
    Image = None
    ImageDraw = None
    ImageFont = None
    ImageOps = None
    PIL_IMPORT_ERROR = exc
else:
    PIL_IMPORT_ERROR = None

PIL_HELP = (
    "Pillow (PIL) is required to build comparison cards.\n"
    "Install it with: python -m pip install Pillow\n"
    "Then run this tool again."
)

# Dark emulator theme (mirrors docs/site/style.css).
BG = (8, 10, 13)
PANEL_BG = (4, 6, 9)
BORDER = (38, 48, 64)
TEXT = (232, 237, 244)
MUTED = (154, 167, 184)
AMBER = (255, 176, 0)
PILL_TEXT = (20, 15, 4)

FONT_CANDIDATES = {
    False: (
        "segoeui.ttf",
        "arial.ttf",
        "DejaVuSans.ttf",
        "LiberationSans-Regular.ttf",
    ),
    True: (
        "segoeuib.ttf",
        "arialbd.ttf",
        "DejaVuSans-Bold.ttf",
        "LiberationSans-Bold.ttf",
    ),
}

_FONT_DIR_CACHE = None


def _font_dirs():
    """Return common system font folders (from environment only, no user paths)."""
    global _FONT_DIR_CACHE
    if _FONT_DIR_CACHE is not None:
        return _FONT_DIR_CACHE
    dirs = []
    for env_name in ("WINDIR", "SystemRoot"):
        base = os.environ.get(env_name)
        if base:
            candidate = os.path.join(base, "Fonts")
            if os.path.isdir(candidate) and candidate not in dirs:
                dirs.append(candidate)
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidate = os.path.join(local, "Microsoft", "Windows", "Fonts")
        if os.path.isdir(candidate) and candidate not in dirs:
            dirs.append(candidate)
    for candidate in (
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/truetype/liberation",
        "/usr/share/fonts",
        "/usr/local/share/fonts",
        "/Library/Fonts",
        "/System/Library/Fonts",
    ):
        if os.path.isdir(candidate) and candidate not in dirs:
            dirs.append(candidate)
    _FONT_DIR_CACHE = dirs
    return dirs


def load_font(size, bold=False):
    """Load a system TrueType font, falling back to Pillow's built-in font."""
    if ImageFont is None:
        raise RuntimeError(PIL_HELP)
    size = max(8, int(round(size)))
    candidates = []
    for name in FONT_CANDIDATES[bool(bold)]:
        candidates.append(name)
        for folder in _font_dirs():
            candidates.append(os.path.join(folder, name))
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()


def clean_text(value):
    """Collapse user-supplied text to a single safe line."""
    if value is None:
        return ""
    return " ".join(str(value).replace("\r", " ").replace("\n", " ").split())


def text_metrics(draw, text, font):
    """Return (width, height, offset_x, offset_y) for drawing text at (0, 0)."""
    try:
        box = draw.textbbox((0, 0), text, font=font)
        return box[2] - box[0], box[3] - box[1], box[0], box[1]
    except Exception:
        try:
            width, height = draw.textsize(text, font=font)
            return width, height, 0, 0
        except Exception:
            return max(0, len(text) * 8), 12, 0, 0


def fit_text(draw, text, font, max_width):
    """Clean text and truncate with an ellipsis so it fits max_width pixels."""
    text = clean_text(text)
    if not text or max_width <= 0:
        return ""
    width, _, _, _ = text_metrics(draw, text, font)
    if width <= max_width:
        return text
    ellipsis = "..."
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        candidate = text[:mid].rstrip() + ellipsis
        cw, _, _, _ = text_metrics(draw, candidate, font)
        if cw <= max_width:
            lo = mid
        else:
            hi = mid - 1
    return (text[:lo].rstrip() + ellipsis) if lo > 0 else ellipsis


def load_image_contain(path, box_w, box_h):
    """Open an image, keep its aspect ratio and centre it inside box_w x box_h."""
    with Image.open(path) as src:
        try:
            src = ImageOps.exif_transpose(src)
        except Exception:
            pass
        img = src.convert("RGB")
    scale = min(float(box_w) / max(1, img.width), float(box_h) / max(1, img.height))
    new_w = max(1, int(round(img.width * scale)))
    new_h = max(1, int(round(img.height * scale)))
    resampling = getattr(Image, "Resampling", None)
    resample = resampling.LANCZOS if resampling is not None else getattr(Image, "LANCZOS", 1)
    if (new_w, new_h) != img.size:
        img = img.resize((new_w, new_h), resample)
    canvas = Image.new("RGB", (box_w, box_h), PANEL_BG)
    canvas.paste(img, ((box_w - new_w) // 2, (box_h - new_h) // 2))
    return canvas


def build_card(
    left_path,
    right_path,
    output_path,
    *,
    left_label="",
    right_label="",
    left_fps="",
    right_fps="",
    title="",
    subtitle="",
    footer="",
    card_width=1920,
    panel_height=0,
):
    """Build the card and return {'path', 'width', 'height', 'panels'}."""
    if Image is None or ImageDraw is None or ImageFont is None or ImageOps is None:
        raise RuntimeError(PIL_HELP)

    left_path = Path(left_path)
    right_path = Path(right_path)
    output_path = Path(output_path)

    width = max(640, int(card_width))
    scale = width / 1920.0
    pad = max(20, int(round(48 * scale)))
    gap = max(14, int(round(36 * scale)))
    panel_w = max(100, (width - 2 * pad - gap) // 2)
    if panel_height and int(panel_height) > 0:
        image_h = int(panel_height)
    else:
        image_h = max(60, int(round(panel_w * 9.0 / 16.0)))
    radius = max(6, int(round(16 * scale)))

    title_size = max(18, int(round(44 * scale)))
    subtitle_size = max(13, int(round(22 * scale)))
    label_size = max(14, int(round(29 * scale)))
    fps_size = max(12, int(round(23 * scale)))
    footer_size = max(12, int(round(22 * scale)))
    title_font = load_font(title_size, True)
    subtitle_font = load_font(subtitle_size, False)
    label_font = load_font(label_size, True)
    fps_font = load_font(fps_size, True)
    footer_font = load_font(footer_size, False)

    title_text = clean_text(title)
    subtitle_text = clean_text(subtitle)
    footer_text = clean_text(footer)

    title_line_h = int(round(title_size * 1.28)) if title_text else 0
    subtitle_line_h = int(round(subtitle_size * 1.35)) if subtitle_text else 0
    header_h = int(round(label_size * 2.0))
    header_gap = int(round(14 * scale)) if (title_text or subtitle_text) else 0
    footer_gap = int(round(22 * scale)) if footer_text else 0
    footer_divider_h = max(1, int(round(2 * scale))) if footer_text else 0
    footer_text_gap = int(round(12 * scale)) if footer_text else 0
    footer_line_h = int(round(footer_size * 1.4)) if footer_text else 0

    title_y = pad
    y = pad
    if title_text:
        y += title_line_h
    if subtitle_text:
        y += subtitle_line_h
    if title_text or subtitle_text:
        y += header_gap
    header_y = y
    img_y = header_y + header_h
    after_images = img_y + image_h
    footer_divider_y = after_images + footer_gap
    if footer_text:
        height = footer_divider_y + footer_divider_h + footer_text_gap + footer_line_h + pad
    else:
        height = after_images + pad
    height = max(140, int(round(height)))

    img = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(img)

    # Subtle AMD red -> amber accent bar at the very top.
    bar_h = max(3, int(round(6 * scale)))
    for x in range(width):
        t = x / max(1, width - 1)
        r = 255
        g = int(round(59 + (176 - 59) * t))
        b = int(round(48 + (0 - 48) * t))
        draw.line([(x, 0), (x, bar_h - 1)], fill=(r, g, b))

    def draw_centered(text, y_pos, font, fill, max_w):
        fitted = fit_text(draw, text, font, max_w)
        tw, _, _, _ = text_metrics(draw, fitted, font)
        draw.text(((width - tw) // 2, y_pos), fitted, font=font, fill=fill)
        return fitted

    if title_text:
        draw_centered(title_text, title_y, title_font, TEXT, width - 2 * pad)
    if subtitle_text:
        draw_centered(subtitle_text, title_y + title_line_h, subtitle_font, MUTED, width - 2 * pad)

    panels = []
    items = (
        (left_path, left_label, left_fps),
        (right_path, right_label, right_fps),
    )
    for index, (path, label, fps_text) in enumerate(items):
        x = pad + index * (panel_w + gap)
        label_value = clean_text(label) or path.stem
        fps_value = clean_text(fps_text)

        label_max_w = panel_w
        if fps_value:
            fw, fh, fx, fy = text_metrics(draw, fps_value, fps_font)
            pill_pad_x = max(8, int(round(12 * scale)))
            pill_h = max(int(round(26 * scale)), fh + max(8, int(round(10 * scale))))
            pill_w = min(panel_w, fw + 2 * pill_pad_x)
            pill_x = x + panel_w - pill_w
            pill_y = header_y + max(0, (header_h - pill_h) // 2)
            draw.rounded_rectangle(
                (pill_x, pill_y, pill_x + pill_w - 1, pill_y + pill_h - 1),
                radius=pill_h // 2,
                fill=AMBER,
            )
            text_x = pill_x + max(0, (pill_w - fw) // 2) - fx
            text_y = pill_y + max(0, (pill_h - fh) // 2) - fy
            draw.text((text_x, text_y), fps_value, font=fps_font, fill=PILL_TEXT)
            label_max_w = max(20, panel_w - pill_w - max(8, int(round(12 * scale))))

        fitted_label = fit_text(draw, label_value, label_font, label_max_w)
        _, lh, _, ly = text_metrics(draw, fitted_label, label_font)
        label_y = header_y + max(0, (header_h - lh) // 2) - ly
        draw.text((x, label_y), fitted_label, font=label_font, fill=TEXT)

        panel_img = load_image_contain(path, panel_w, image_h)
        mask = Image.new("L", (panel_w, image_h), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, panel_w - 1, image_h - 1), radius=radius, fill=255
        )
        img.paste(panel_img, (x, img_y), mask)
        draw.rounded_rectangle(
            (x, img_y, x + panel_w - 1, img_y + image_h - 1),
            radius=radius,
            outline=BORDER,
            width=max(1, int(round(2 * scale))),
        )
        panels.append((x, img_y, panel_w, image_h))

    if footer_text:
        draw.line(
            (pad, footer_divider_y, width - pad, footer_divider_y),
            fill=BORDER,
            width=footer_divider_h,
        )
        footer_y = footer_divider_y + footer_divider_h + footer_text_gap
        draw_centered(footer_text, footer_y, footer_font, MUTED, width - 2 * pad)

    parent = output_path.parent
    if str(parent) not in ("", "."):
        parent.mkdir(parents=True, exist_ok=True)
    try:
        img.save(output_path, format="PNG")
    except Exception as exc:
        raise RuntimeError("Could not write PNG %s: %s" % (output_path, exc)) from exc

    return {
        "path": str(output_path),
        "width": width,
        "height": height,
        "panels": panels,
    }


def make_synthetic(path, size, base, accent, caption):
    """Create a deterministic synthetic screenshot for --selftest."""
    width, height = size
    img = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(img)
    for row in range(height):
        t = row / max(1, height - 1)
        r = int(round(base[0] + (accent[0] - base[0]) * 0.2 * t))
        g = int(round(base[1] + (accent[1] - base[1]) * 0.2 * t))
        b = int(round(base[2] + (accent[2] - base[2]) * 0.2 * t))
        draw.line([(0, row), (width, row)], fill=(r, g, b))
    draw.ellipse(
        (int(width * 0.08), int(height * 0.16), int(width * 0.42), int(height * 0.84)),
        fill=accent,
    )
    draw.rectangle(
        (int(width * 0.48), int(height * 0.22), int(width * 0.9), int(height * 0.48)),
        fill=(238, 240, 246),
    )
    draw.rectangle(
        (int(width * 0.48), int(height * 0.54), int(width * 0.84), int(height * 0.78)),
        fill=(70, 80, 95),
    )
    font = load_font(max(18, height // 9), True)
    tw, th, _, _ = text_metrics(draw, caption, font)
    draw.rectangle((0, 0, tw + 24, th + 20), fill=(0, 0, 0))
    draw.text((12, 10), caption, font=font, fill=(255, 255, 255))
    img.save(path, format="PNG")


def selftest():
    """Build synthetic images in a temp folder and verify the output PNGs."""
    if Image is None:
        print(PIL_HELP, file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="creator_card_selftest_") as tmp:
        tmpdir = Path(tmp)
        left = tmpdir / "synthetic_05.png"
        right = tmpdir / "synthetic_07_force.png"
        make_synthetic(left, (640, 360), (14, 24, 40), (255, 59, 48), "0.5")
        make_synthetic(right, (640, 360), (34, 16, 14), (255, 176, 0), "0.7")

        minimal = tmpdir / "minimal.png"
        info1 = build_card(left, right, minimal, card_width=1280)
        assert minimal.is_file() and minimal.stat().st_size > 1000, "minimal PNG missing/empty"
        with Image.open(minimal) as im1:
            assert im1.format == "PNG", "minimal output is not PNG"
            assert im1.size == (info1["width"], info1["height"]), "unexpected minimal size"
            rgb1 = im1.convert("RGB")
            px_left = rgb1.getpixel(
                (
                    info1["panels"][0][0] + info1["panels"][0][2] // 2,
                    info1["panels"][0][1] + info1["panels"][0][3] // 2,
                )
            )
            px_right = rgb1.getpixel(
                (
                    info1["panels"][1][0] + info1["panels"][1][2] // 2,
                    info1["panels"][1][1] + info1["panels"][1][3] // 2,
                )
            )
            assert px_left != px_right, "left and right panels look identical"

        full = tmpdir / "full.png"
        info2 = build_card(
            left,
            right,
            full,
            left_label="0.5 - softer, faster",
            right_label="0.7 + FORCE - default",
            left_fps="faster / softer",
            right_fps="59.5 median / 60 mean",
            title="UFC 6 on RX 5700 XT - 0.5 vs 0.7 + FORCE",
            subtitle="1920x1080 output - FSR 3.1.6 - " + "long subtitle text " * 24,
            footer=(
                "RX 5700 XT / amdvlk 26.12.1 / 1920x1080 - BYO legal game dump "
                "- no game files included - GPL-2.0 project"
            ),
            card_width=1280,
        )
        assert full.is_file(), "full PNG missing"
        assert info2["height"] > info1["height"], "title/footer should make the card taller"
        with Image.open(full) as im2:
            assert im2.format == "PNG", "full output is not PNG"
            assert im2.size == (info2["width"], info2["height"]), "unexpected full size"

        # Different aspect ratio (letterboxed) must still produce a valid card.
        wide = tmpdir / "wide.png"
        make_synthetic(wide, (800, 300), (10, 30, 24), (61, 220, 151), "wide")
        letterbox = tmpdir / "letterbox.png"
        info3 = build_card(wide, right, letterbox, title="aspect test", card_width=960)
        assert letterbox.is_file() and info3["width"] == 960, "letterbox card failed"

        # Missing input must fail cleanly without leaving an output file.
        missing_out = tmpdir / "never.png"
        try:
            build_card(tmpdir / "missing_left.png", right, missing_out)
        except Exception:
            pass
        else:
            raise AssertionError("missing input should raise an error")
        assert not missing_out.exists(), "failed build must not write an output file"

        print(
            "selftest ok (minimal %dx%d, full %dx%d, letterbox %dx%d)"
            % (
                info1["width"],
                info1["height"],
                info2["width"],
                info2["height"],
                info3["width"],
                info3["height"],
            )
        )
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="creator_card.py",
        description="Build a side-by-side comparison card (PNG) from two screenshots.",
        epilog=(
            "Examples:\n"
            "  python tools/creator_card.py 05.png 07_force.png \\\n"
            "    --left-label \"0.5 - softer / faster\" --right-label \"0.7 + FORCE - default\" \\\n"
            "    --left-fps \"faster, softer\" --right-fps \"59.5 median / 60 mean\" \\\n"
            "    --title \"UFC 6 on RX 5700 XT: 0.5 vs 0.7 + FORCE\" \\\n"
            "    --footer \"RX 5700 XT / amdvlk 26.12.1 / 1920x1080 - BYO game dump\" \\\n"
            "    -o ufc6-comparison.png\n"
            "  python tools/creator_card.py a.png b.png --left-label \"0.7 without FORCE\" \\\n"
            "    --right-label \"0.7 + FORCE\" --left-fps \"43.8 median\" \\\n"
            "    --right-fps \"59.5 median / 60 mean\" -o 0.7-vs-force.png\n"
            "  python tools/creator_card.py --selftest"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("left", nargs="?", default=None, help="left screenshot path")
    parser.add_argument("right", nargs="?", default=None, help="right screenshot path")
    parser.add_argument(
        "-o",
        "--output",
        default="ufc6-comparison.png",
        help="output PNG path (default: %(default)s)",
    )
    parser.add_argument(
        "--left-label",
        default="",
        help="label above the left image (default: left file name without extension)",
    )
    parser.add_argument(
        "--right-label",
        default="",
        help="label above the right image (default: right file name without extension)",
    )
    parser.add_argument("--left-fps", default="", help="optional FPS badge for the left panel")
    parser.add_argument("--right-fps", default="", help="optional FPS badge for the right panel")
    parser.add_argument("--title", default="", help="optional card title")
    parser.add_argument("--subtitle", default="", help="optional subtitle below the title")
    parser.add_argument(
        "--footer",
        "--attribution",
        dest="footer",
        default="",
        help="optional footer / attribution line (e.g. GPU, driver, resolution, BYO dump note)",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=1920,
        help="card width in pixels, minimum 640 (default: %(default)s)",
    )
    parser.add_argument(
        "--panel-height",
        type=int,
        default=0,
        help="image panel height in pixels (default: 16:9 of the panel width)",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="build synthetic images in a temp folder and verify the output",
    )
    parser.add_argument("--version", action="version", version="%(prog)s 1.0")
    return parser


def _configure_stdio():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass


def main(argv=None):
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    if Image is None:
        print(PIL_HELP, file=sys.stderr)
        return 2

    if not args.left or not args.right:
        parser.error("two screenshot paths are required: LEFT RIGHT (or use --selftest)")

    left = Path(args.left)
    right = Path(args.right)
    for side, path in (("left", left), ("right", right)):
        if not path.is_file():
            print("error: %s screenshot not found: %s" % (side, path), file=sys.stderr)
            return 2

    if args.width < 640:
        print("error: --width must be at least 640", file=sys.stderr)
        return 2
    if args.panel_height < 0:
        print("error: --panel-height must be 0 (auto) or positive", file=sys.stderr)
        return 2

    output = Path(args.output)
    if not output.suffix:
        output = output.with_suffix(".png")
    elif output.suffix.lower() != ".png":
        print("error: output must be a .png file: %s" % output, file=sys.stderr)
        return 2

    try:
        info = build_card(
            left,
            right,
            output,
            left_label=args.left_label,
            right_label=args.right_label,
            left_fps=args.left_fps,
            right_fps=args.right_fps,
            title=args.title,
            subtitle=args.subtitle,
            footer=args.footer,
            card_width=args.width,
            panel_height=args.panel_height,
        )
    except Exception as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1

    print("wrote %s (%dx%d)" % (info["path"], info["width"], info["height"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

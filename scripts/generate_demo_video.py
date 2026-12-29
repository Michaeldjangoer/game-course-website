"""Render original Levelcraft demo lesson clips (MP4, H.264) with Pillow and ffmpeg.

The clips are drawn procedurally: a small studio-style motion card with a
spinning shaded cube, a stage caption, and a progress bar. Three variants
(``blockout``, ``lighting``, ``packaging``) are committed to ``demo_assets/``
at about 120 KB each, and ``python manage.py seed_demo`` copies them into
private lesson storage.

The rendered files ship with the repository, so this script is only needed to
regenerate or tweak them:

    python scripts/generate_demo_video.py
    python scripts/generate_demo_video.py --only blockout --force

The script needs Pillow (already a project requirement) and an ffmpeg binary:
either ``imageio-ffmpeg`` (``python -m pip install imageio-ffmpeg``) or a
system ``ffmpeg`` on the PATH. ``seed_demo`` calls :func:`ensure_demo_videos`
and only reaches for ffmpeg when a committed clip is missing.
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT, FPS, SECONDS = 960, 540, 30, 8
FRAMES = FPS * SECONDS
CLIP_DURATION_SECONDS = SECONDS
REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_DIR = REPO_ROOT / "demo_assets"


class DemoVideoError(RuntimeError):
    """Raised when a demo clip cannot be rendered."""


@dataclass(frozen=True)
class ClipStyle:
    """Palette and stage order for one demo clip."""

    key: str
    filename: str
    label: str
    stages: tuple[str, str, str]
    bg_start: tuple[int, int, int]
    bg_end: tuple[int, int, int]
    glow: tuple[int, int, int]
    top: tuple[int, int, int]
    side_left: tuple[int, int, int]
    side_right: tuple[int, int, int]
    accent: tuple[int, int, int]
    ring: tuple[int, int, int]
    orbit_dot: tuple[int, int, int]
    text_muted: tuple[int, int, int]


PAPER = (247, 245, 239)

CLIP_STYLES: tuple[ClipStyle, ...] = (
    ClipStyle(
        key="blockout",
        filename="levelcraft-blockout.mp4",
        label="Blockout",
        stages=("Blockout", "Lighting", "Packaging"),
        bg_start=(16, 62, 56),
        bg_end=(7, 29, 26),
        glow=(84, 158, 137),
        top=(240, 120, 69),
        side_left=(10, 41, 37),
        side_right=(15, 68, 61),
        accent=(240, 120, 69),
        ring=(242, 184, 75),
        orbit_dot=(242, 184, 75),
        text_muted=(185, 204, 197),
    ),
    ClipStyle(
        key="lighting",
        filename="levelcraft-lighting.mp4",
        label="Lighting",
        stages=("Lighting", "Blockout", "Packaging"),
        bg_start=(54, 40, 82),
        bg_end=(20, 16, 42),
        glow=(214, 150, 96),
        top=(244, 168, 92),
        side_left=(38, 29, 64),
        side_right=(52, 40, 86),
        accent=(244, 168, 92),
        ring=(120, 196, 190),
        orbit_dot=(120, 196, 190),
        text_muted=(206, 200, 229),
    ),
    ClipStyle(
        key="packaging",
        filename="levelcraft-packaging.mp4",
        label="Packaging",
        stages=("Packaging", "Blockout", "Lighting"),
        bg_start=(12, 58, 70),
        bg_end=(5, 24, 32),
        glow=(96, 178, 190),
        top=(104, 196, 196),
        side_left=(10, 44, 54),
        side_right=(14, 62, 74),
        accent=(104, 196, 196),
        ring=(242, 196, 110),
        orbit_dot=(242, 196, 110),
        text_muted=(178, 210, 214),
    ),
)

STYLES_BY_KEY = {style.key: style for style in CLIP_STYLES}

_FONT_CANDIDATES = {
    "bold": (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ),
    "regular": (
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
    ),
}


def _font(weight: str, size: int) -> ImageFont.ImageFont:
    for candidate in _FONT_CANDIDATES[weight]:
        if os.path.exists(candidate):
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def resolve_ffmpeg() -> str:
    """Return an ffmpeg executable, preferring the bundled imageio-ffmpeg build."""
    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.exists(bundled):
            return bundled
    except Exception:  # pragma: no cover - depends on the local environment
        pass

    system = shutil.which("ffmpeg")
    if system:
        return system

    raise DemoVideoError(
        "ffmpeg was not found. Install the bundled build with "
        "`python -m pip install imageio-ffmpeg`, or install ffmpeg on your PATH."
    )


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _ease_out(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def _make_background(style: ClipStyle) -> Image.Image:
    image = Image.new("RGB", (WIDTH, HEIGHT), style.bg_end)
    pixels = image.load()
    for y in range(HEIGHT):
        for x in range(WIDTH):
            t = (x / WIDTH) * 0.6 + (y / HEIGHT) * 0.4
            pixels[x, y] = (
                int(_lerp(style.bg_start[0], style.bg_end[0], t)),
                int(_lerp(style.bg_start[1], style.bg_end[1], t)),
                int(_lerp(style.bg_start[2], style.bg_end[2], t)),
            )
    d = ImageDraw.Draw(image, "RGBA")
    for y in range(30, HEIGHT, 30):
        for x in range(30, WIDTH, 30):
            d.ellipse((x - 1.4, y - 1.4, x + 1.4, y + 1.4), fill=(255, 255, 255, 18))
    # Soft glow behind the cube.
    glow_r, glow_g, glow_b = style.glow
    for radius in range(320, 0, -8):
        alpha = int(46 * (1 - radius / 320) ** 2)
        d.ellipse(
            (690 - radius, 255 - radius, 690 + radius, 255 + radius),
            fill=(glow_r, glow_g, glow_b, alpha),
        )
    # Faint ground plane lines.
    muted = style.text_muted
    for i in range(6):
        y = 408 + i * 22
        d.line((420 - i * 40, y, 930, y), fill=(muted[0], muted[1], muted[2], 46), width=1)
    return image


def _rotate(point, yaw: float, tilt: float):
    x, y, z = point
    x1 = x * math.cos(yaw) + z * math.sin(yaw)
    z1 = -x * math.sin(yaw) + z * math.cos(yaw)
    y2 = y * math.cos(tilt) - z1 * math.sin(tilt)
    z2 = y * math.sin(tilt) + z1 * math.cos(tilt)
    return x1, y2, z2


def _draw_cube(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    yaw: float,
    size: float,
    style: ClipStyle,
) -> None:
    """Draw a shaded cube seen from slightly above, rotating around its vertical axis."""
    s = size
    tilt = 0.55
    scale = 1.02
    corners = [(x, y, z) for x in (-s, s) for y in (-s, s) for z in (-s, s)]
    rotated = {corner: _rotate(corner, yaw, tilt) for corner in corners}

    def project(corner):
        x, y, _ = rotated[corner]
        return (cx + x * scale, cy - y * scale)

    faces = []
    for axis in range(3):
        for sign in (-1, 1):
            others = [i for i in range(3) if i != axis]
            normal = [0, 0, 0]
            normal[axis] = sign
            _, _, nz = _rotate(normal, yaw, tilt)
            if nz <= 0:
                continue  # facing away from the camera
            corners_of_face = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                point = [0, 0, 0]
                point[axis] = sign * s
                point[others[0]] = a * s
                point[others[1]] = b * s
                corners_of_face.append(tuple(point))
            depth = sum(rotated[c][2] for c in corners_of_face) / 4
            if axis == 1 and sign == 1:
                color = style.top
            elif axis == 0:
                color = style.side_left
            elif axis == 2:
                color = style.side_right
            else:
                color = style.bg_end
            faces.append((depth, [project(c) for c in corners_of_face], color))
    outline = style.text_muted
    for _, poly, color in sorted(faces, key=lambda item: item[0]):
        draw.polygon(poly, fill=color, outline=(outline[0], outline[1], outline[2], 110))


def _draw_frame(index: int, style: ClipStyle, background: Image.Image, fonts: dict) -> Image.Image:
    t = index / FRAMES
    seconds = index / FPS
    phase_index = min(int(t * 3), 2)
    muted = style.text_muted

    frame = background.copy()
    d = ImageDraw.Draw(frame, "RGBA")

    # Stage caption fades between phases.
    phase_t = (t * 3) % 1.0
    phase_alpha = int(255 * min(1.0, _ease_out(phase_t * 3), _ease_out((1 - phase_t) * 3) + 0.25))
    d.text((72, 122), f"Stage {phase_index + 1} of 3", font=fonts["small"], fill=(muted[0], muted[1], muted[2], phase_alpha))
    accent = style.accent
    d.text((72, 146), style.stages[phase_index], font=fonts["phase"], fill=(accent[0], accent[1], accent[2], phase_alpha))

    # Brand mark.
    d.text((72, 54), "LEVELCRAFT", font=fonts["brand"], fill=muted)
    d.rectangle((72, 88, 106, 92), fill=accent)

    # Headline.
    d.text((72, 224), "From empty viewport", font=fonts["headline"], fill=PAPER)
    d.text((72, 290), "to finished game.", font=fonts["headline"], fill=PAPER)

    # Sub copy fades in.
    sub_alpha = int(255 * _ease_out(seconds / 0.9))
    d.text(
        (72, 372),
        "Unreal Engine 5  /  Lesson preview",
        font=fonts["sub"],
        fill=(muted[0], muted[1], muted[2], sub_alpha),
    )

    # Progress bar and stage labels.
    bar_x, bar_y, bar_w, bar_h = 72, 452, 430, 8
    d.rounded_rectangle((bar_x, bar_y, bar_x + bar_w, bar_y + bar_h), radius=4, fill=(255, 255, 255, 38))
    filled = max(16, int(bar_w * t))
    d.rounded_rectangle((bar_x, bar_y, bar_x + filled, bar_y + bar_h), radius=4, fill=accent)
    dot_x = bar_x + filled
    d.ellipse((dot_x - 7, bar_y - 3, dot_x + 7, bar_y + 11), fill=style.orbit_dot)
    for i, label in enumerate(style.stages):
        lx = bar_x + i * (bar_w - 70) // 2
        active = i == phase_index
        d.text((lx, 478), label, font=fonts["stage"], fill=PAPER if active else muted)

    # Cube animation: gentle bob plus a slow turn over the clip.
    bob = math.sin(t * math.pi * 2 * 2) * 9
    yaw = 0.4 + seconds * 0.45
    cx, cy, size = 700, 248 + bob, 58
    _draw_cube(d, cx, cy, yaw, size, style)

    # Orbit ring and travelling dot.
    ring = style.ring
    d.ellipse((cx - 150, cy + 128, cx + 150, cy + 196), outline=(ring[0], ring[1], ring[2], 140), width=2)
    orbit = seconds * 1.9
    ox = cx + math.cos(orbit) * 150
    oy = cy + 162 + math.sin(orbit) * 34
    orbit_dot = style.orbit_dot
    d.ellipse((ox - 7, oy - 7, ox + 7, oy + 7), fill=orbit_dot)

    return frame


def _usable_clip(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 0
    except OSError:  # pragma: no cover - defensive
        return False


def render_clip(style: ClipStyle, out_path: Path, *, force: bool = False, quiet: bool = False) -> bool:
    """Render one clip to ``out_path``. Returns True when a file was written."""
    out_path = Path(out_path)
    if not force and _usable_clip(out_path):
        if not quiet:
            print(f"exists  {out_path}")
        return False

    ffmpeg = resolve_ffmpeg()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fonts = {
        "brand": _font("bold", 22),
        "headline": _font("bold", 54),
        "sub": _font("regular", 23),
        "stage": _font("bold", 16),
        "phase": _font("bold", 28),
        "small": _font("regular", 15),
    }
    background = _make_background(style)

    command = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{WIDTH}x{HEIGHT}",
        "-r",
        str(FPS),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-preset",
        "slow",
        "-crf",
        "26",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-an",
        str(out_path),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdin is not None and process.stderr is not None
    try:
        for index in range(FRAMES):
            process.stdin.write(_draw_frame(index, style, background, fonts).tobytes())
    except BrokenPipeError:
        pass
    finally:
        try:
            process.stdin.close()
        except OSError:
            pass
    error_output = process.stderr.read().decode("utf-8", errors="replace").strip()
    process.stderr.close()
    code = process.wait()
    if code != 0 or not out_path.exists() or out_path.stat().st_size == 0:
        if out_path.exists() and out_path.stat().st_size == 0:
            out_path.unlink()
        raise DemoVideoError(
            f"ffmpeg could not render {out_path.name}"
            + (f": {error_output}" if error_output else f" (exit code {code})")
        )

    if not quiet:
        size_kb = out_path.stat().st_size / 1024
        print(f"wrote   {out_path} ({size_kb:.1f} KB, {SECONDS}s, {WIDTH}x{HEIGHT}@{FPS})")
    return True


def ensure_demo_videos(
    output_dir: Path | str = DEFAULT_OUTPUT_DIR,
    *,
    force: bool = False,
    only: list[str] | tuple[str, ...] | None = None,
    quiet: bool = False,
) -> list[Path]:
    """Make sure every demo clip exists in ``output_dir``, rendering missing ones.

    Returns the clip paths in the canonical order. Raises ``DemoVideoError`` if
    a clip is missing and cannot be rendered.
    """
    output_dir = Path(output_dir)
    if only:
        unknown = [key for key in only if key not in STYLES_BY_KEY]
        if unknown:
            raise DemoVideoError(
                f"Unknown demo clip: {', '.join(unknown)}. "
                f"Choose from: {', '.join(STYLES_BY_KEY)}."
            )
        styles = tuple(STYLES_BY_KEY[key] for key in only)
    else:
        styles = CLIP_STYLES

    paths = []
    for style in styles:
        path = output_dir / style.filename
        if force or not _usable_clip(path):
            render_clip(style, path, force=force, quiet=quiet)
        elif not quiet:
            print(f"exists  {path}")
        paths.append(path)
    return paths


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Where to write the clips (default: demo_assets/ in the repository).",
    )
    parser.add_argument(
        "--only",
        action="append",
        choices=sorted(STYLES_BY_KEY),
        help="Render only this clip (repeatable).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-render clips that already exist.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        ensure_demo_videos(args.output_dir, force=args.force, only=args.only)
    except DemoVideoError as exc:
        print(f"error: {exc}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

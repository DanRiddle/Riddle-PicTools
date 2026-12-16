"""Loading, transforming and saving single images.

Everything is processed in RGBA (8 bits per channel) and converted to what the
target format can hold when saving.
"""

from __future__ import annotations

import io
import os
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageOps, ImageSequence

from .formats import RAW_EXTENSIONS, SVG_EXTENSIONS, OutputFormat, load_plugins

Image.MAX_IMAGE_PIXELS = 400_000_000  # allow big scans, still stop decompression bombs

RESAMPLE = {
    "lanczos": Image.Resampling.LANCZOS,
    "bicubic": Image.Resampling.BICUBIC,
    "bilinear": Image.Resampling.BILINEAR,
    "nearest": Image.Resampling.NEAREST,  # pixel art
}


# ------------------------------------------------------------------ loading
@dataclass
class Loaded:
    frames: list[Image.Image]          # RGBA frames
    durations: list[int] = field(default_factory=list)
    loop: int = 0
    info: dict = field(default_factory=dict)   # exif / icc_profile / dpi
    source_format: str = ""
    grayscale: bool = False

    @property
    def size(self) -> tuple[int, int]:
        return self.frames[0].size

    @property
    def animated(self) -> bool:
        return len(self.frames) > 1


def _qt_app():
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    if QCoreApplication.instance() is None:
        # command line use: render SVGs without opening a window
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _qt_app.app = QApplication([])  # keep a reference
    return QCoreApplication.instance()


def svg_native_size(path: str) -> tuple[int, int]:
    from PySide6.QtSvg import QSvgRenderer

    _qt_app()
    r = QSvgRenderer(path)
    if not r.isValid():
        raise ValueError("invalid SVG")
    s = r.defaultSize()
    return max(1, s.width()), max(1, s.height())


def render_svg(path: str, size: tuple[int, int] | None = None) -> Image.Image:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    _qt_app()
    r = QSvgRenderer(path)
    if not r.isValid():
        raise ValueError("invalid SVG")
    w, h = size or svg_native_size(path)
    qimg = QImage(w, h, QImage.Format.Format_RGBA8888)
    qimg.fill(Qt.GlobalColor.transparent)
    p = QPainter(qimg)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    r.render(p)
    p.end()
    buf = bytes(qimg.constBits())
    return Image.frombuffer("RGBA", (w, h), buf, "raw", "RGBA", qimg.bytesPerLine(), 1).copy()


def _load_raw(path: str) -> Image.Image:
    import rawpy

    with rawpy.imread(path) as raw:
        rgb = raw.postprocess(use_camera_wb=True, output_bps=8)
    return Image.fromarray(rgb, "RGB")


def to_rgba(img: Image.Image) -> Image.Image:
    """Convert any Pillow mode to RGBA without losing transparency or clipping 16-bit data."""
    mode = img.mode
    if mode == "RGBA":
        return img
    if mode in ("I;16", "I;16L", "I;16B", "I;16N", "I"):
        arr = np.asarray(img.convert("I"), dtype=np.int64)
        top = 65535 if mode.startswith("I;16") or arr.max() > 255 else 255
        arr = np.clip(arr * 255 // max(top, 1), 0, 255).astype(np.uint8)
        return Image.fromarray(arr, "L").convert("RGBA")
    if mode == "F":
        arr = np.asarray(img, dtype=np.float32)
        hi = float(arr.max()) if arr.size else 1.0
        scale = 255.0 if hi <= 1.0 else 255.0 / hi
        arr = np.clip(arr * scale, 0, 255).astype(np.uint8)
        return Image.fromarray(arr, "L").convert("RGBA")
    if mode in ("P", "PA", "1", "L", "LA", "RGB", "RGBX", "RGBa", "La"):
        return img.convert("RGBA")
    if mode == "CMYK":
        return img.convert("RGB").convert("RGBA")
    return img.convert("RGB").convert("RGBA")


def open_image(path: str, svg_size: tuple[int, int] | None = None,
               first_frame_only: bool = False) -> Loaded:
    load_plugins()
    ext = os.path.splitext(path)[1].lower()
    if ext in SVG_EXTENSIONS:
        return Loaded([render_svg(path, svg_size)], source_format="SVG")
    if ext in RAW_EXTENSIONS:
        try:
            return Loaded([_load_raw(path).convert("RGBA")], source_format="RAW")
        except ImportError:
            pass  # fall through: Pillow can read some DNG/TIFF-based raws
        except Exception:
            pass

    with Image.open(path) as im:
        fmt = im.format or ""
        info = {k: im.info[k] for k in ("icc_profile", "dpi") if im.info.get(k)}
        try:
            exif = im.getexif()
        except Exception:
            exif = None
        gray = im.mode in ("1", "L", "LA", "I", "I;16", "I;16L", "I;16B", "F", "La")
        n = getattr(im, "n_frames", 1) if not first_frame_only else 1
        frames, durations = [], []
        if n > 1 and fmt in ("GIF", "PNG", "WEBP", "AVIF", "FLI", "JXL"):
            for frame in ImageSequence.Iterator(im):
                frames.append(to_rgba(frame.copy()))
                durations.append(int(frame.info.get("duration", im.info.get("duration", 100)) or 100))
            loop = int(im.info.get("loop", 0) or 0)
        else:
            im.load()
            frame = ImageOps.exif_transpose(im) or im
            frames = [to_rgba(frame)]
            loop = 0
        if exif:
            try:
                exif[0x0112] = 1  # orientation already applied
                info["exif"] = exif.tobytes()
            except Exception:
                pass
    return Loaded(frames, durations, loop, info, fmt, gray)


def image_size(path: str) -> tuple[int, int] | None:
    """Cheap size lookup (reads the header only)."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in SVG_EXTENSIONS:
            return svg_native_size(path)
        if ext in RAW_EXTENSIONS:
            import rawpy

            with rawpy.imread(path) as raw:
                s = raw.sizes
                return (s.width, s.height) if s.flip in (0, 3) else (s.height, s.width)
        with Image.open(path) as im:
            w, h = im.size
            try:
                if im.getexif().get(0x0112) in (5, 6, 7, 8):
                    w, h = h, w
            except Exception:
                pass
            return w, h
    except Exception:
        return None


# ------------------------------------------------------------------- resize
def compute_new_size(width: int, height: int, mode: str, a: float = 0, b: float = 0,
                     no_upscale: bool = True) -> tuple[int, int]:
    """Target size for the given resize mode.

    percent: a = percent
    fit:     a = max width, b = max height (0 = no limit), keeps aspect ratio
    long:    a = length of the longest side
    short:   a = length of the shortest side
    width:   a = width, height follows the ratio
    height:  a = height, width follows the ratio
    exact / fill / pad: a x b (0 on one side keeps the ratio)
    """
    if width <= 0 or height <= 0:
        return width, height
    if mode == "percent":
        nw, nh = width * a / 100.0, height * a / 100.0
    elif mode == "fit":
        limits = [x for x in ((a / width) if a > 0 else 0, (b / height) if b > 0 else 0) if x]
        f = min(limits) if limits else 1.0
        nw, nh = width * f, height * f
    elif mode == "long":
        f = a / max(width, height) if a > 0 else 1.0
        nw, nh = width * f, height * f
    elif mode == "short":
        f = a / min(width, height) if a > 0 else 1.0
        nw, nh = width * f, height * f
    elif mode == "width":
        nw, nh = a, height * a / width
    elif mode == "height":
        nw, nh = width * a / height, a
    else:  # exact, fill, pad
        if a > 0 and b > 0:
            nw, nh = a, b
        elif a > 0:
            nw, nh = a, height * a / width
        elif b > 0:
            nw, nh = width * b / height, b
        else:
            nw, nh = width, height
    nw, nh = max(1, int(round(nw))), max(1, int(round(nh)))
    if no_upscale and mode in ("percent", "fit", "long", "short", "width", "height", "exact"):
        if nw > width or nh > height:
            return width, height
    return nw, nh


def _resize_premultiplied(img: Image.Image, size: tuple[int, int], resample) -> Image.Image:
    """Resize RGBA without dark/colored halos around transparent edges."""
    if img.size == size:
        return img
    if img.getextrema()[3] == (255, 255):
        return img.convert("RGB").resize(size, resample).convert("RGBA")
    return img.convert("RGBa").resize(size, resample).convert("RGBA")


def resize_frame(img: Image.Image, mode: str, a: float, b: float, no_upscale: bool,
                 resample: str = "lanczos", pad_color=(0, 0, 0, 0)) -> Image.Image:
    rs = RESAMPLE.get(resample, Image.Resampling.LANCZOS)
    w, h = img.size
    if mode == "fill":  # cover the box, crop the overflow (center)
        tw, th = compute_new_size(w, h, "exact", a, b, False)
        f = max(tw / w, th / h)
        if no_upscale and f > 1:
            f = 1.0
        sw, sh = max(1, round(w * f)), max(1, round(h * f))
        scaled = _resize_premultiplied(img, (sw, sh), rs)
        cw, ch = min(tw, sw), min(th, sh)
        left, top = (sw - cw) // 2, (sh - ch) // 2
        return scaled.crop((left, top, left + cw, top + ch))
    if mode == "pad":  # fit inside the box, fill the rest with pad_color
        tw, th = compute_new_size(w, h, "exact", a, b, False)
        f = min(tw / w, th / h)
        if no_upscale and f > 1:
            f = 1.0
        sw, sh = max(1, round(w * f)), max(1, round(h * f))
        scaled = _resize_premultiplied(img, (sw, sh), rs)
        canvas = Image.new("RGBA", (tw, th), tuple(pad_color))
        canvas.alpha_composite(scaled, ((tw - sw) // 2, (th - sh) // 2))
        return canvas
    return _resize_premultiplied(img, compute_new_size(w, h, mode, a, b, no_upscale), rs)


# ------------------------------------------------------------- transparency
def detect_background(img: Image.Image) -> tuple[int, int, int]:
    """Most common color along the image border (quantized), as RGB."""
    arr = np.asarray(img.convert("RGBA"))
    border = np.concatenate([arr[0], arr[-1], arr[:, 0], arr[:, -1]])
    border = border[border[:, 3] > 0][:, :3]
    if not len(border):
        return (255, 255, 255)
    q = (border // 8).astype(np.int32)
    keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    best = np.bincount(keys).argmax()
    sel = border[keys == best]
    return tuple(int(x) for x in np.median(sel, axis=0))


def _edge_connected(mask: np.ndarray) -> np.ndarray:
    """Keep only the parts of mask that touch the image border."""
    try:
        from scipy import ndimage

        labels, _ = ndimage.label(mask, structure=np.ones((3, 3), bool))
        edge = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
        edge = edge[edge > 0]
        return np.isin(labels, edge)
    except ImportError:  # slow pure-numpy fallback
        reached = np.zeros_like(mask)
        reached[0], reached[-1], reached[:, 0], reached[:, -1] = mask[0], mask[-1], mask[:, 0], mask[:, -1]
        while True:
            grown = reached.copy()
            grown[1:] |= reached[:-1]
            grown[:-1] |= reached[1:]
            grown[:, 1:] |= reached[:, :-1]
            grown[:, :-1] |= reached[:, 1:]
            grown &= mask
            if (grown == reached).all():
                return reached
            reached = grown


def fit_background(img: Image.Image) -> tuple[np.ndarray, float]:
    """Model the background from the image border as a smooth surface.

    Handles flat colors, gradients and vignettes. Border pixels that belong to
    the subject (where it touches the edge) are ignored. Returns an HxWx3
    float array with the expected background color per pixel, and the noise
    level of the background in percent of the full RGB distance.
    """
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    ys = np.concatenate([np.zeros(w), np.full(w, h - 1), np.arange(h), np.arange(h)]).astype(np.int64)
    xs = np.concatenate([np.arange(w), np.arange(w), np.zeros(h), np.full(h, w - 1)]).astype(np.int64)
    step = max(1, len(xs) // 6000)
    ys, xs = ys[::step], xs[::step]
    col = arr[ys, xs]
    u, v = xs / max(w - 1, 1) - 0.5, ys / max(h - 1, 1) - 0.5
    basis = np.stack([np.ones_like(u), u, v, u * u, v * v, u * v], axis=1)

    keep = np.ones(len(col), bool)
    mode = np.array(detect_background(img), dtype=np.float32)
    keep = np.sqrt(((col - mode) ** 2).sum(1)) < 60  # start from the dominant edge color
    if keep.sum() < 12:
        keep[:] = True
    coef = None
    for _ in range(3):
        coef, *_ = np.linalg.lstsq(basis[keep], col[keep], rcond=None)
        res = np.sqrt(((basis @ coef - col) ** 2).sum(1))
        mad = float(np.median(res[keep])) + 1e-3
        keep = res < max(6.0, 4.0 * mad)
        if keep.sum() < 12:
            break
    if coef is None or keep.mean() < 0.25:  # edges are mostly subject: use a flat color
        flat = np.broadcast_to(mode, arr.shape).copy()
        return flat, 2.0
    # evaluate the smooth surface on a small grid, then scale it up
    sw, sh = min(w, 256), min(h, 256)
    gu, gv = np.meshgrid(np.linspace(-0.5, 0.5, sw, dtype=np.float32), np.linspace(-0.5, 0.5, sh, dtype=np.float32))
    small = (coef[0] + coef[1] * gu[..., None] + coef[2] * gv[..., None] + coef[3] * (gu * gu)[..., None]
             + coef[4] * (gv * gv)[..., None] + coef[5] * (gu * gv)[..., None])
    small_img = Image.fromarray(np.clip(small, 0, 255).round().astype(np.uint8), "RGB")
    surf = np.asarray(small_img.resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32)
    noise = float(np.percentile(res[keep], 90)) / 441.673 * 100.0
    return surf, noise


def _unmatte(rgb: np.ndarray, keep: np.ndarray, key: np.ndarray) -> None:
    """Remove background color bleeding into semi-transparent edge pixels (in place)."""
    partial = (keep > 0.02) & (keep < 0.98)
    if not partial.any():
        return
    k = keep[partial][:, None]
    kk = key[partial] if key.ndim == 3 else key
    rgb[partial] = np.clip((rgb[partial] - (1 - k) * kk) / k, 0, 255)


def strength_to_tolerance(strength: float) -> tuple[float, float]:
    """One 0..100 strength slider -> (tolerance %, soft edge %)."""
    s = min(max(strength, 0.0), 100.0)
    return 2.0 + 0.32 * s, 3.0 + 0.06 * s


def remove_color(img: Image.Image, color=None, tolerance: float = 10.0, softness: float = 5.0,
                 contiguous: bool = True, unmatte: bool = True) -> Image.Image:
    """Make the background color transparent.

    color: (r, g, b), or None to detect the background from the image edges
    (gradients and uneven lighting are handled).
    tolerance / softness: percent of the full RGB distance. Pixels within
    tolerance become fully transparent, pixels in the soft band partly.
    contiguous: only remove background connected to the image edge, so the
    same color inside the subject is kept.
    unmatte: remove the background color that bleeds into soft edges.
    """
    rgba = img.convert("RGBA")
    arr = np.asarray(rgba).astype(np.float32)
    rgb, alpha = arr[..., :3], arr[..., 3]
    if color is None:
        key, noise = fit_background(rgba)
        tolerance = max(tolerance, min(noise * 2.5, 30.0))  # noisy photos need more room
    else:
        key = np.array(color[:3], dtype=np.float32)
    dist = np.sqrt(((rgb - key) ** 2).sum(axis=-1)) / 441.673 * 100.0  # 0..100 %
    tol, soft = max(0.0, tolerance), max(0.0, softness)
    if soft > 0:
        keep = np.clip((dist - tol) / soft, 0.0, 1.0)
    else:
        keep = (dist > tol).astype(np.float32)
    if contiguous:
        region = _edge_connected(keep < 1.0)
        keep = np.where(region, keep, 1.0)
    new_alpha = np.minimum(alpha, keep * 255.0)
    if unmatte:
        _unmatte(rgb, keep, key)
    rgb[new_alpha < 0.5] = 0  # fully transparent pixels compress better as black
    out = np.dstack([rgb, new_alpha]).round().astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def remove_background_ai(img: Image.Image, strength: float = 50.0, unmatte: bool = True) -> Image.Image:
    """Cut out the main subject with the AI model (photos, people, products, animals)."""
    from . import ai

    rgba = img.convert("RGBA")
    mask = ai.apply_strength(ai.predict_mask(rgba), strength)
    arr = np.asarray(rgba).astype(np.float32)
    rgb, alpha = arr[..., :3], arr[..., 3]
    keep = np.asarray(mask, dtype=np.float32) / 255.0
    if unmatte:
        key, _ = fit_background(rgba)
        _unmatte(rgb, keep, key)
    new_alpha = np.minimum(alpha, keep * 255.0)
    rgb[new_alpha < 0.5] = 0
    return Image.fromarray(np.dstack([rgb, new_alpha]).round().astype(np.uint8), "RGBA")


def clean_alpha(img: Image.Image, low: int = 0, high: int = 255) -> Image.Image:
    """Alpha below `low` becomes 0, above `high` becomes 255."""
    if low <= 0 and high >= 255:
        return img
    r, g, b, a = img.split()
    a = a.point(lambda v: 0 if v < low else (255 if v > high else v))
    return Image.merge("RGBA", (r, g, b, a))


def set_opacity(img: Image.Image, percent: float) -> Image.Image:
    if percent >= 100:
        return img
    r, g, b, a = img.split()
    f = max(0.0, percent) / 100.0
    a = a.point(lambda v: int(round(v * f)))
    return Image.merge("RGBA", (r, g, b, a))


def invert_alpha(img: Image.Image) -> Image.Image:
    r, g, b, a = img.split()
    return Image.merge("RGBA", (r, g, b, a.point(lambda v: 255 - v)))


def trim_transparent(img: Image.Image, padding: int = 0, threshold: int = 0) -> Image.Image:
    """Crop away fully (or nearly) transparent borders, then add `padding` px."""
    alpha = img.getchannel("A")
    if threshold > 0:
        alpha = alpha.point(lambda v: 255 if v > threshold else 0)
    box = alpha.getbbox()
    if box is None:
        return img
    cropped = img.crop(box)
    if padding > 0:
        canvas = Image.new("RGBA", (cropped.width + 2 * padding, cropped.height + 2 * padding), (0, 0, 0, 0))
        canvas.paste(cropped, (padding, padding))
        return canvas
    return cropped


def flatten(img: Image.Image, color=(255, 255, 255)) -> Image.Image:
    """Put the image on a solid background (removes transparency)."""
    bg = Image.new("RGBA", img.size, tuple(color[:3]) + (255,))
    bg.alpha_composite(img)
    return bg


def has_transparency(img: Image.Image) -> bool:
    return img.mode == "RGBA" and img.getextrema()[3][0] < 255


# ------------------------------------------------------------------- saving
@dataclass
class SaveOptions:
    quality: int = 90
    lossless: bool = False
    keep_metadata: bool = True
    png_optimize: bool = False
    background: tuple = (255, 255, 255)
    ico_sizes: tuple = (16, 24, 32, 48, 64, 128, 256)


def _final_mode(frame: Image.Image, fmt: OutputFormat, opts: SaveOptions, gray: bool) -> Image.Image:
    if not fmt.alpha and has_transparency(frame):
        frame = flatten(frame, opts.background)
    keep_alpha = fmt.alpha and has_transparency(frame)
    if keep_alpha:
        return frame
    rgb = frame.convert("RGB")
    if gray and fmt.pil in ("PNG", "JPEG", "TIFF", "WEBP", "PPM", "BMP"):
        return rgb.convert("L")
    return rgb


def encode(loaded: Loaded, fmt: OutputFormat, opts: SaveOptions, fp) -> None:
    """Write `loaded` to the file object / path `fp` in format `fmt`."""
    frames = [_final_mode(f, fmt, opts, loaded.grayscale) for f in loaded.frames]
    if len(frames) > 1 and not fmt.animated:
        frames = frames[:1]
    first = frames[0]
    kw: dict = {}
    meta = loaded.info if opts.keep_metadata else {}
    if meta.get("icc_profile") and fmt.pil in ("JPEG", "PNG", "WEBP", "AVIF", "HEIF", "TIFF", "JXL", "JPEG2000"):
        kw["icc_profile"] = meta["icc_profile"]
    if meta.get("exif") and fmt.pil in ("JPEG", "PNG", "WEBP", "AVIF", "HEIF", "TIFF", "JXL"):
        kw["exif"] = meta["exif"]
    if meta.get("dpi") and fmt.pil in ("JPEG", "PNG", "TIFF", "BMP", "PDF"):
        kw["dpi"] = meta["dpi"]
    q = max(1, min(100, int(opts.quality)))

    p = fmt.pil
    if p == "JPEG":
        kw.update(quality=q, optimize=True, progressive=True,
                  subsampling=0 if q >= 90 else 2)
    elif p == "PNG":
        kw.update(optimize=opts.png_optimize, compress_level=9 if opts.png_optimize else 6)
    elif p == "WEBP":
        kw.update(quality=q, lossless=opts.lossless, method=6 if opts.png_optimize else 4, exact=False)
    elif p == "AVIF":
        kw.update(quality=100 if opts.lossless else q, speed=6)
        if opts.lossless:
            kw.update(subsampling="4:4:4")
    elif p == "HEIF":
        kw.update(quality=-1 if opts.lossless else q)
    elif p == "JXL":
        kw.update(quality=q, lossless=opts.lossless)
    elif p == "TIFF":
        kw.update(compression="tiff_lzw")
    elif p == "JPEG2000":
        if not opts.lossless:
            kw.update(quality_mode="dB", quality_layers=[20 + q * 0.3])
        kw.update(irreversible=not opts.lossless)
    elif p == "ICO":
        side = max(first.size)
        sizes = [(s, s) for s in opts.ico_sizes if s <= max(side, 16)] or [(16, 16)]
        if first.width != first.height:  # icons are square: pad
            canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            src = first.convert("RGBA")
            canvas.paste(src, ((side - first.width) // 2, (side - first.height) // 2))
            first = canvas
        kw.update(sizes=sizes)
    elif p == "ICNS":
        side = max(first.size)
        if first.width != first.height:
            canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
            canvas.paste(first.convert("RGBA"), ((side - first.width) // 2, (side - first.height) // 2))
            first = canvas
    elif p == "GIF":
        frames = [_to_gif_frame(f) for f in frames]
        first = frames[0]
        kw.update(optimize=True, disposal=2)
    elif p == "TGA":
        kw.update(compression="tga_rle")
    elif p == "PDF":
        kw.update(resolution=float(meta.get("dpi", (72, 72))[0]) if meta.get("dpi") else 72.0)
        kw.pop("dpi", None)

    if len(frames) > 1:
        durations = loaded.durations or [100] * len(frames)
        kw.update(save_all=True, append_images=frames[1:], duration=durations[: len(frames)],
                  loop=loaded.loop)
    first.save(fp, format=p, **kw)


def _to_gif_frame(img: Image.Image) -> Image.Image:
    if img.mode != "RGBA":
        return img.convert("RGB").quantize(256, dither=Image.Dither.FLOYDSTEINBERG)
    alpha = img.getchannel("A")
    rgb = img.convert("RGB")
    p = rgb.quantize(255, dither=Image.Dither.FLOYDSTEINBERG)
    mask = alpha.point(lambda v: 255 if v < 128 else 0)
    p.paste(255, mask=mask)
    p.info["transparency"] = 255
    return p


def save_atomic(loaded: Loaded, path: str, fmt: OutputFormat, opts: SaveOptions) -> int:
    """Encode to memory, then write in one go. Returns the file size."""
    buf = io.BytesIO()
    encode(loaded, fmt, opts, buf)
    data = buf.getvalue()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".riddle-tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)
    return len(data)

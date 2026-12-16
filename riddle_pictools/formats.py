"""Image format support: what can be opened, what can be saved, and how.

Pillow covers most formats. Optional plugins add more when installed:
  pillow-heif         HEIC / HEIF (read + write)
  pillow-jxl-plugin   JPEG XL (read + write)
  rawpy               camera RAW files (read only)
  PySide6 (QtSvg)     SVG / SVGZ (read only, rendered at any size)
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from PIL import Image

# Pillow plugins that only identify a file and cannot decode pixels on their own.
_STUB_FORMATS = {"BUFR", "GRIB", "HDF5", "MPEG", "IPTC"}

RAW_EXTENSIONS = {
    ".3fr", ".ari", ".arw", ".bay", ".cr2", ".cr3", ".crw", ".dcr", ".dng",
    ".erf", ".fff", ".iiq", ".k25", ".kdc", ".mef", ".mos", ".mrw", ".nef",
    ".nrw", ".orf", ".pef", ".raf", ".raw", ".rw2", ".rwl", ".sr2", ".srf",
    ".srw", ".x3f",
}
SVG_EXTENSIONS = {".svg", ".svgz"}

_plugins: dict[str, bool] = {}


def load_plugins() -> dict[str, bool]:
    """Register optional format plugins once. Returns which ones are active."""
    if _plugins:
        return _plugins
    try:
        import pillow_heif

        pillow_heif.register_heif_opener()
        _plugins["heif"] = True
    except Exception:
        _plugins["heif"] = False
    try:
        import pillow_jxl  # noqa: F401  (registers itself on import)

        _plugins["jxl"] = True
    except Exception:
        _plugins["jxl"] = "JXL" in Image.registered_extensions().values()
    try:
        import rawpy  # noqa: F401

        _plugins["raw"] = True
    except Exception:
        _plugins["raw"] = False
    try:
        from PySide6 import QtSvg  # noqa: F401

        _plugins["svg"] = True
    except Exception:
        _plugins["svg"] = False
    Image.init()
    _plugins["avif"] = "AVIF" in Image.SAVE
    return _plugins


def readable_extensions() -> set[str]:
    load_plugins()
    exts = {
        ext.lower()
        for ext, fmt in Image.registered_extensions().items()
        if fmt in Image.OPEN and fmt not in _STUB_FORMATS
    }
    if _plugins.get("raw"):
        exts |= RAW_EXTENSIONS
    if _plugins.get("svg"):
        exts |= SVG_EXTENSIONS
    return exts


def is_image(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in readable_extensions()


# ------------------------------------------------------------------ outputs
@dataclass(frozen=True)
class OutputFormat:
    key: str            # id used in settings and the CLI
    label: str          # shown in the UI
    ext: str            # file extension written
    pil: str            # Pillow format name
    alpha: bool         # keeps transparency
    animated: bool = False
    lossy: bool = False  # has a quality setting
    lossless_option: bool = False
    plugin: str = ""    # optional plugin it needs
    note: str = ""
    extra_exts: tuple = field(default_factory=tuple)


OUTPUT_FORMATS: list[OutputFormat] = [
    OutputFormat("png", "PNG", ".png", "PNG", True, animated=True,
                 note="Lossless, full transparency. Animated PNG supported."),
    OutputFormat("jpg", "JPEG", ".jpg", "JPEG", False, lossy=True,
                 note="Photos. No transparency: it is flattened onto the background color.",
                 extra_exts=(".jpeg", ".jpe", ".jfif")),
    OutputFormat("webp", "WebP", ".webp", "WEBP", True, animated=True, lossy=True,
                 lossless_option=True, note="Small files, transparency and animation."),
    OutputFormat("avif", "AVIF", ".avif", "AVIF", True, animated=True, lossy=True,
                 lossless_option=True, plugin="avif",
                 note="Very small files, transparency. Slower to encode."),
    OutputFormat("heic", "HEIC", ".heic", "HEIF", True, lossy=True, lossless_option=True,
                 plugin="heif", note="Apple photo format.", extra_exts=(".heif",)),
    OutputFormat("jxl", "JPEG XL", ".jxl", "JXL", True, lossy=True, lossless_option=True,
                 plugin="jxl", note="Next-gen format, lossless or lossy."),
    OutputFormat("gif", "GIF", ".gif", "GIF", True, animated=True,
                 note="256 colors, 1-bit transparency, animation."),
    OutputFormat("tiff", "TIFF", ".tiff", "TIFF", True,
                 note="Print and archive. LZW compressed.", extra_exts=(".tif",)),
    OutputFormat("bmp", "BMP", ".bmp", "BMP", False, note="Uncompressed bitmap. Transparency is flattened."),
    OutputFormat("ico", "ICO", ".ico", "ICO", True,
                 note="Windows icon with 16 to 256 px sizes inside."),
    OutputFormat("icns", "ICNS", ".icns", "ICNS", True, note="macOS icon."),
    OutputFormat("tga", "TGA", ".tga", "TGA", True, note="Game textures."),
    OutputFormat("dds", "DDS", ".dds", "DDS", True, note="DirectX textures (games, FiveM/RedM)."),
    OutputFormat("qoi", "QOI", ".qoi", "QOI", True, note="Fast lossless format."),
    OutputFormat("jp2", "JPEG 2000", ".jp2", "JPEG2000", True, lossy=True,
                 note="Lossy or lossless, transparency."),
    OutputFormat("pdf", "PDF", ".pdf", "PDF", False, note="One page per image."),
    OutputFormat("ppm", "PPM", ".ppm", "PPM", False, note="Netpbm."),
    OutputFormat("pcx", "PCX", ".pcx", "PCX", False, note="Legacy paint format."),
    OutputFormat("sgi", "SGI", ".sgi", "SGI", True, note="Silicon Graphics image.", extra_exts=(".rgb",)),
    OutputFormat("eps", "EPS", ".eps", "EPS", False, note="Encapsulated PostScript."),
]

_BY_KEY = {f.key: f for f in OUTPUT_FORMATS}


def available_output_formats() -> list[OutputFormat]:
    plugins = load_plugins()
    Image.init()
    out = []
    for fmt in OUTPUT_FORMATS:
        if fmt.plugin and not plugins.get(fmt.plugin):
            continue
        if fmt.pil not in Image.SAVE:
            continue
        out.append(fmt)
    return out


def get_output_format(key: str) -> OutputFormat:
    try:
        return _BY_KEY[key.lower().lstrip(".")]
    except KeyError:
        for fmt in OUTPUT_FORMATS:
            if "." + key.lower().lstrip(".") in (fmt.ext, *fmt.extra_exts):
                return fmt
        raise ValueError(f"Unknown output format: {key}") from None


def format_for_extension(ext: str) -> OutputFormat | None:
    ext = ext.lower()
    for fmt in OUTPUT_FORMATS:
        if ext == fmt.ext or ext in fmt.extra_exts:
            return fmt
    return None


def read_format_table() -> list[tuple[str, str]]:
    """(format name, extensions) for every readable format, for the Formats page."""
    load_plugins()
    groups: dict[str, set[str]] = {}
    for ext, fmt in Image.registered_extensions().items():
        if fmt in Image.OPEN and fmt not in _STUB_FORMATS:
            groups.setdefault(fmt, set()).add(ext.lower())
    if _plugins.get("raw"):
        groups["Camera RAW"] = set(RAW_EXTENSIONS)
    if _plugins.get("svg"):
        groups["SVG"] = set(SVG_EXTENSIONS)
    return sorted((name, " ".join(sorted(exts))) for name, exts in groups.items())

"""Batch processing: settings, planning (no files touched) and running."""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from typing import Callable

from . import imaging
from .formats import SVG_EXTENSIONS, OutputFormat, format_for_extension, get_output_format, is_image


@dataclass
class ResizeSettings:
    enabled: bool = False
    mode: str = "fit"            # percent fit long short width height exact fill pad
    percent: float = 50.0
    width: int = 1920
    height: int = 1080
    side: int = 1024             # for "long" / "short"
    no_upscale: bool = True
    resample: str = "lanczos"
    pad_color: tuple = (0, 0, 0, 0)


@dataclass
class TransparencySettings:
    enabled: bool = False
    remove_bg: bool = True
    method: str = "ai"           # "ai" (smart, finds the subject) or "color"
    strength: float = 50.0       # 0..100, higher removes more
    auto_color: bool = True
    color: tuple = (255, 255, 255)
    tolerance: float = -1.0      # -1 = derived from strength
    softness: float = -1.0
    contiguous: bool = True
    unmatte: bool = True
    clean_low: int = 0
    clean_high: int = 255
    opacity: float = 100.0
    invert: bool = False
    trim: bool = False
    trim_padding: int = 0
    flatten: bool = False
    flatten_color: tuple = (255, 255, 255)


@dataclass
class OutputSettings:
    format: str = "same"         # "same" or an OutputFormat key
    quality: int = 90
    lossless: bool = False
    keep_metadata: bool = True
    optimize: bool = False
    background: tuple = (255, 255, 255)   # used when the target has no transparency
    location: str = "suffix"     # suffix subfolder folder overwrite
    suffix: str = "_edited"
    subfolder: str = "edited"
    folder: str = ""
    replace_existing: bool = False
    workers: int = 0             # 0 = automatic


@dataclass
class JobSettings:
    resize: ResizeSettings = field(default_factory=ResizeSettings)
    transparency: TransparencySettings = field(default_factory=TransparencySettings)
    output: OutputSettings = field(default_factory=OutputSettings)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "JobSettings":
        def build(kind, values):
            known = {k: v for k, v in (values or {}).items() if k in kind.__dataclass_fields__}
            for k, v in known.items():
                if isinstance(v, list):
                    known[k] = tuple(v)
            return kind(**known)

        data = data or {}
        return cls(build(ResizeSettings, data.get("resize")),
                   build(TransparencySettings, data.get("transparency")),
                   build(OutputSettings, data.get("output")))


# ------------------------------------------------------------- per image
def process(loaded: imaging.Loaded, s: JobSettings, preview: bool = False) -> imaging.Loaded:
    """Apply the transparency and resize steps to every frame."""
    t, r = s.transparency, s.resize
    key = None
    if t.enabled and t.remove_bg and t.method != "ai" and not t.auto_color:
        key = tuple(t.color[:3])
    tol, soft = imaging.strength_to_tolerance(t.strength)
    if t.tolerance >= 0:
        tol = t.tolerance
    if t.softness >= 0:
        soft = t.softness

    out = []
    for frame in loaded.frames:
        if t.enabled:
            if t.remove_bg and t.method == "ai":
                frame = imaging.remove_background_ai(frame, t.strength, t.unmatte)
            elif t.remove_bg:
                frame = imaging.remove_color(frame, key, tol, soft, t.contiguous, t.unmatte)
            if t.invert:
                frame = imaging.invert_alpha(frame)
            frame = imaging.clean_alpha(frame, t.clean_low, t.clean_high)
            frame = imaging.set_opacity(frame, t.opacity)
        out.append(frame)

    if t.enabled and t.trim:
        # same crop box for every frame so animations stay aligned
        box = None
        for f in out:
            b = f.getchannel("A").getbbox()
            if b:
                box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]),
                                             max(box[2], b[2]), max(box[3], b[3]))
        if box:
            out = [imaging.trim_transparent(f.crop(box), t.trim_padding) for f in out]

    if r.enabled and not preview:
        out = [imaging.resize_frame(f, r.mode, *_resize_args(r), r.no_upscale, r.resample, r.pad_color)
               for f in out]

    if t.enabled and t.flatten:
        out = [imaging.flatten(f, t.flatten_color) for f in out]

    return imaging.Loaded(out, loaded.durations, loaded.loop, loaded.info,
                          loaded.source_format, loaded.grayscale)


def _resize_args(r: ResizeSettings) -> tuple[float, float]:
    if r.mode == "percent":
        return r.percent, 0
    if r.mode in ("long", "short"):
        return r.side, 0
    if r.mode == "width":
        return r.width, 0
    if r.mode == "height":
        return r.height, 0
    return r.width, r.height


# --------------------------------------------------------------- planning
@dataclass
class Task:
    src: str
    dst: str
    fmt: OutputFormat | None
    status: str = "ok"        # "ok" or the reason it is skipped
    result: str = ""          # filled in after running
    old_size: tuple | None = None
    new_size: tuple | None = None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def collect_files(paths: list[str], recursive: bool = False,
                  skip_dirs: set[str] | None = None) -> list[tuple[str, str]]:
    """Expand files and folders into (file, base folder) pairs, images only, no duplicates."""
    seen, out = set(), []
    skip = {d.lower() for d in (skip_dirs or set())}
    for p in paths:
        p = os.path.abspath(p)
        if os.path.isdir(p):
            if recursive:
                for root, dirs, files in os.walk(p):
                    dirs[:] = sorted(d for d in dirs if d.lower() not in skip and not d.startswith("."))
                    for name in sorted(files, key=str.lower):
                        _add(os.path.join(root, name), p, seen, out)
            else:
                try:
                    names = sorted(os.listdir(p), key=str.lower)
                except OSError:
                    continue
                for name in names:
                    _add(os.path.join(p, name), p, seen, out)
        elif os.path.isfile(p):
            _add(p, os.path.dirname(p), seen, out)
    return out


def _add(path, base, seen, out):
    key = os.path.normcase(path)
    if key in seen or not os.path.isfile(path) or not is_image(path):
        return
    seen.add(key)
    out.append((path, base))


def target_format(src: str, s: OutputSettings) -> OutputFormat | None:
    if s.format and s.format != "same":
        return get_output_format(s.format)
    fmt = format_for_extension(os.path.splitext(src)[1])
    if fmt is None:
        return get_output_format("png")  # e.g. SVG, RAW, PSD: save as PNG
    return fmt


def output_path(src: str, base: str, fmt: OutputFormat, s: OutputSettings) -> str:
    folder, name = os.path.split(src)
    stem, ext = os.path.splitext(name)
    same_ext = format_for_extension(ext) is fmt
    new_ext = ext if same_ext else fmt.ext
    if s.location == "overwrite":
        return os.path.join(folder, stem + new_ext)
    if s.location == "subfolder":
        return os.path.join(folder, s.subfolder or "edited", stem + new_ext)
    if s.location == "folder" and s.folder:
        rel = os.path.relpath(folder, base) if base else "."
        return os.path.normpath(os.path.join(s.folder, rel, stem + new_ext))
    return os.path.join(folder, stem + (s.suffix or "") + new_ext)


def plan(files: list[tuple[str, str]], s: JobSettings) -> list[Task]:
    """Work out every output path and conflict without touching any file."""
    tasks, targets = [], set()
    o = s.output
    t = s.transparency
    if t.enabled and t.remove_bg and t.method == "ai":
        from . import ai
        if not ai.ready():
            return [Task(src, "", None, "skipped: download the AI model first (Remove background card)")
                    for src, _ in files]
    for src, base in files:
        try:
            fmt = target_format(src, o)
        except ValueError as exc:
            tasks.append(Task(src, "", None, f"skipped: {exc}"))
            continue
        dst = output_path(src, base, fmt, o)
        key = os.path.normcase(os.path.abspath(dst))
        stem = os.path.splitext(os.path.basename(src))[0]
        status = "ok"
        if o.location == "suffix" and o.suffix and stem.endswith(o.suffix):
            status = "skipped: already an output file"
        elif key in targets:
            status = "skipped: another file has the same output name"
        elif (os.path.exists(dst) and not o.replace_existing
              and os.path.normcase(os.path.abspath(src)) != key):
            status = "skipped: " + os.path.basename(dst) + " already exists"
        if status == "ok":
            targets.add(key)
        tasks.append(Task(src, dst, fmt, status))
    return tasks


# ---------------------------------------------------------------- running
def save_options(o: OutputSettings) -> imaging.SaveOptions:
    return imaging.SaveOptions(quality=o.quality, lossless=o.lossless,
                               keep_metadata=o.keep_metadata, png_optimize=o.optimize,
                               background=tuple(o.background))


def run_task(task: Task, s: JobSettings) -> Task:
    src_ext = os.path.splitext(task.src)[1].lower()
    svg_size = None
    if src_ext in SVG_EXTENSIONS and s.resize.enabled:
        # render vector art directly at the target size: sharp at any scale
        w, h = imaging.svg_native_size(task.src)
        if s.resize.mode not in ("fill", "pad"):
            svg_size = imaging.compute_new_size(w, h, s.resize.mode, *_resize_args(s.resize), False)
    loaded = imaging.open_image(task.src, svg_size=svg_size,
                                first_frame_only=not task.fmt.animated)
    task.old_size = loaded.size
    if svg_size:
        s = JobSettings.from_dict(s.to_dict())
        s.resize.enabled = s.resize.mode in ("fill", "pad")
    result = process(loaded, s)
    task.new_size = result.size
    size = imaging.save_atomic(result, task.dst, task.fmt, save_options(s.output))
    task.result = "done " + _human(size)
    return task


def run(tasks: list[Task], s: JobSettings,
        progress: Callable[[int, int, Task], None] | None = None,
        cancel: threading.Event | None = None) -> tuple[int, list[str]]:
    """Process all ok tasks in parallel. Returns (done, errors)."""
    todo = [t for t in tasks if t.ok]
    if any(os.path.splitext(t.src)[1].lower() in SVG_EXTENSIONS for t in todo):
        imaging._qt_app()  # Qt must be started on this thread, not inside a worker
    workers = s.output.workers or max(1, min(8, (os.cpu_count() or 2)))
    done, errors, finished = 0, [], 0
    lock = threading.Lock()

    def work(t: Task):
        if cancel is not None and cancel.is_set():
            t.result = "cancelled"
            return t, None
        try:
            return run_task(t, s), None
        except Exception as exc:  # report and continue with the rest
            t.result = "error: " + str(exc)
            try:
                os.remove(t.dst + ".riddle-tmp")
            except OSError:
                pass
            return t, f"{os.path.basename(t.src)}: {exc}"

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(work, t) for t in todo]
        for fut in as_completed(futures):
            t, err = fut.result()
            with lock:
                finished += 1
                if err:
                    errors.append(err)
                elif t.result.startswith("done"):
                    done += 1
            if progress:
                progress(finished, len(todo), t)
    return done, errors


def _human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)

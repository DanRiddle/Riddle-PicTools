"""Command line interface.

Examples:
  riddle-pictools process photos/ --to webp --quality 85 --fit 1920x1080
  riddle-pictools process logo.jpg --remove-bg auto --trim 8 --to png
  riddle-pictools process icons/ -r --pad 256x256 --to ico --out-dir build/icons
  riddle-pictools rename shots/ --remove _resized --case lower --dry-run
  riddle-pictools formats
"""

from __future__ import annotations

import argparse
import sys

from . import APP_NAME, __version__, pipeline
from .formats import available_output_formats, read_format_table
from .rename import RenameRules, apply_renames, plan_renames


def _color(text: str) -> tuple:
    text = text.strip().lstrip("#")
    if "," in text:
        return tuple(int(x) for x in text.split(","))[:4]
    if len(text) in (6, 8):
        return tuple(int(text[i:i + 2], 16) for i in range(0, len(text), 2))
    raise argparse.ArgumentTypeError("use #RRGGBB or r,g,b")


def _box(text: str) -> tuple[int, int]:
    w, _, h = text.lower().partition("x")
    return int(w or 0), int(h or 0)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="riddle-pictools", description=f"{APP_NAME} {__version__}")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("process", help="resize, edit transparency and convert images")
    p.add_argument("paths", nargs="+", help="image files and/or folders")
    p.add_argument("-r", "--recursive", action="store_true", help="include subfolders")
    g = p.add_argument_group("resize (pick one)").add_mutually_exclusive_group()
    g.add_argument("--percent", type=float)
    g.add_argument("--fit", type=_box, metavar="WxH", help="fit inside, keep ratio (0 = no limit)")
    g.add_argument("--long", type=int, metavar="PX", help="longest side")
    g.add_argument("--short", type=int, metavar="PX", help="shortest side")
    g.add_argument("--width", type=int)
    g.add_argument("--height", type=int)
    g.add_argument("--exact", type=_box, metavar="WxH", help="stretch to exact size")
    g.add_argument("--fill", type=_box, metavar="WxH", help="cover and crop to exact size")
    g.add_argument("--pad", type=_box, metavar="WxH", help="fit and pad to exact size")
    p.add_argument("--allow-upscale", action="store_true")
    p.add_argument("--resample", choices=["lanczos", "bicubic", "bilinear", "nearest"], default="lanczos")
    p.add_argument("--pad-color", type=_color, default=(0, 0, 0, 0))

    t = p.add_argument_group("transparency")
    t.add_argument("--remove-bg", metavar="ai|auto|#RRGGBB",
                   help="ai: cut out the subject with the AI model (photos); auto: remove the color around "
                        "the edges (logos, icons); #RRGGBB: remove that color")
    t.add_argument("--strength", type=float, default=50.0, help="0-100, higher removes more (default 50)")
    t.add_argument("--tolerance", type=float, default=-1.0, help="color mode: exact tolerance in %%")
    t.add_argument("--softness", type=float, default=-1.0, help="color mode: soft edge in %%")
    t.add_argument("--download-model", action="store_true", help="download the AI model if missing")
    t.add_argument("--global", dest="global_key", action="store_true",
                   help="remove the color everywhere, not only where it touches the edge")
    t.add_argument("--no-unmatte", action="store_true")
    t.add_argument("--opacity", type=float, default=100.0)
    t.add_argument("--invert-alpha", action="store_true")
    t.add_argument("--trim", type=int, metavar="PADDING", nargs="?", const=0,
                   help="crop transparent borders, keep PADDING px")
    t.add_argument("--flatten", type=_color, metavar="#RRGGBB", help="remove transparency onto a color")

    o = p.add_argument_group("output")
    o.add_argument("--to", default="same", help="output format: " +
                   " ".join(f.key for f in available_output_formats()) + " (default: same)")
    o.add_argument("--quality", type=int, default=90)
    o.add_argument("--lossless", action="store_true")
    o.add_argument("--strip-metadata", action="store_true")
    o.add_argument("--optimize", action="store_true", help="smaller PNG/WebP, slower")
    o.add_argument("--background", type=_color, default=(255, 255, 255),
                   help="for formats without transparency (JPEG, PDF...)")
    loc = o.add_mutually_exclusive_group()
    loc.add_argument("--suffix", default=None, help='add to the file name (default "_edited")')
    loc.add_argument("--subfolder")
    loc.add_argument("--out-dir")
    loc.add_argument("--overwrite", action="store_true", help="replace the original files")
    o.add_argument("--replace-existing", action="store_true")
    o.add_argument("--dry-run", action="store_true")
    o.add_argument("-j", "--jobs", type=int, default=0)

    rn = sub.add_parser("rename", help="batch rename images")
    rn.add_argument("paths", nargs="+")
    rn.add_argument("-r", "--recursive", action="store_true")
    rn.add_argument("--remove", default="", help="text to remove")
    rn.add_argument("--find", default="")
    rn.add_argument("--replace", default="")
    rn.add_argument("--regex", action="store_true")
    rn.add_argument("--ignore-case", action="store_true")
    rn.add_argument("--prefix", default="")
    rn.add_argument("--add-suffix", default="")
    rn.add_argument("--spaces", choices=["keep", "_", "-", "remove"], default="keep")
    rn.add_argument("--case", choices=["keep", "lower", "upper", "title"], default="keep")
    rn.add_argument("--number", metavar="TEMPLATE", help='e.g. "{name}_{n}" or "photo_{n}"')
    rn.add_argument("--start", type=int, default=1)
    rn.add_argument("--pad-digits", type=int, default=3)
    rn.add_argument("--ext-case", choices=["keep", "lower", "upper"], default="keep")
    rn.add_argument("--dry-run", action="store_true")

    sub.add_parser("formats", help="list supported formats")
    return ap


def _settings(a) -> pipeline.JobSettings:
    s = pipeline.JobSettings()
    r = s.resize
    for mode in ("percent", "fit", "long", "short", "width", "height", "exact", "fill", "pad"):
        val = getattr(a, mode)
        if val is None:
            continue
        r.enabled, r.mode = True, mode
        if mode == "percent":
            r.percent = val
        elif mode in ("long", "short"):
            r.side = val
        elif mode == "width":
            r.width = val
        elif mode == "height":
            r.height = val
        else:
            r.width, r.height = val
    r.no_upscale = not a.allow_upscale
    r.resample = a.resample
    r.pad_color = a.pad_color if len(a.pad_color) == 4 else tuple(a.pad_color) + (255,)

    t = s.transparency
    t.remove_bg = bool(a.remove_bg)
    t.method = "ai" if a.remove_bg == "ai" else "color"
    t.strength = a.strength
    if a.remove_bg and a.remove_bg not in ("auto", "ai"):
        t.auto_color, t.color = False, _color(a.remove_bg)[:3]
    t.tolerance, t.softness = a.tolerance, a.softness
    t.contiguous, t.unmatte = not a.global_key, not a.no_unmatte
    t.opacity, t.invert = a.opacity, a.invert_alpha
    t.trim, t.trim_padding = a.trim is not None, a.trim or 0
    t.flatten = a.flatten is not None
    if a.flatten:
        t.flatten_color = a.flatten[:3]
    t.enabled = t.remove_bg or t.trim or t.flatten or t.invert or t.opacity < 100

    o = s.output
    o.format, o.quality, o.lossless = a.to, a.quality, a.lossless
    o.keep_metadata, o.optimize = not a.strip_metadata, a.optimize
    o.background = a.background[:3]
    o.replace_existing, o.workers = a.replace_existing, a.jobs
    if a.overwrite:
        o.location = "overwrite"
    elif a.subfolder:
        o.location, o.subfolder = "subfolder", a.subfolder
    elif a.out_dir:
        o.location, o.folder = "folder", a.out_dir
    else:
        o.location, o.suffix = "suffix", a.suffix if a.suffix is not None else "_edited"
    return s


def main(argv=None) -> int:
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.cmd == "formats":
        print("Read:")
        for name, exts in read_format_table():
            print(f"  {name:<12} {exts}")
        print("\nWrite:")
        for f in available_output_formats():
            print(f"  {f.key:<6} {f.label:<10} alpha={'yes' if f.alpha else 'no ':<3}  {f.note}")
        return 0

    if a.cmd == "process":
        s = _settings(a)
        if s.transparency.enabled and s.transparency.method == "ai":
            from . import ai
            if not ai.model_available():
                if not a.download_model:
                    print(f"The AI model ({ai.MODEL_MB} MB) is not downloaded yet. Add --download-model.",
                          file=sys.stderr)
                    return 2
                print(f"Downloading the AI model ({ai.MODEL_MB} MB) to {ai.model_path()} ...")
                ai.download(lambda d, t_: print(f"\r  {d * 100 // max(t_, 1)}%", end="", flush=True))
                print()
        skip = {s.output.subfolder} if s.output.location == "subfolder" else set()
        files = pipeline.collect_files(a.paths, a.recursive, skip)
        tasks = pipeline.plan(files, s)
        for t in tasks:
            print(f"{'->' if t.ok else '  '} {t.src}  =>  {t.dst or '-'}  [{t.status}]")
        ok = sum(t.ok for t in tasks)
        if a.dry_run or not ok:
            print(f"\n{ok} to process, {len(tasks) - ok} skipped.")
            return 0

        def progress(i, total, t):
            print(f"[{i}/{total}] {t.dst}  {t.result}", flush=True)

        done, errors = pipeline.run(tasks, s, progress)
        print(f"\nProcessed {done} image(s).")
        for e in errors:
            print("  error:", e, file=sys.stderr)
        return 1 if errors else 0

    if a.cmd == "rename":
        rules = RenameRules(remove_text=a.remove, find=a.find, replace=a.replace, regex=a.regex,
                            case_sensitive=not a.ignore_case, prefix=a.prefix, suffix=a.add_suffix,
                            spaces=a.spaces, case=a.case, numbering=bool(a.number),
                            template=a.number or "{name}_{n}", start=a.start, pad=a.pad_digits,
                            ext_case=a.ext_case)
        files = [f for f, _ in pipeline.collect_files(a.paths, a.recursive)]
        plans = plan_renames(files, rules)
        shown = [p for p in plans if p.status != "unchanged"]
        for p in shown:
            print(f"{'->' if p.ok else '  '} {p.old}  =>  {p.new}  [{p.status}]")
        ok = sum(p.ok for p in plans)
        if a.dry_run or not ok:
            print(f"\n{ok} to rename.")
            return 0
        journal, errors = apply_renames(plans)
        print(f"\nRenamed {len(journal)} file(s).")
        for e in errors:
            print("  error:", e, file=sys.stderr)
        return 1 if errors else 0

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())

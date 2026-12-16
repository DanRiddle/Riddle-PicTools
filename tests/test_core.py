import os

import numpy as np
import pytest
from PIL import Image

from riddle_pictools import imaging, pipeline
from riddle_pictools.formats import available_output_formats, get_output_format, is_image
from riddle_pictools.rename import RenameRules, apply_renames, plan_renames, undo


def sprite(path, bg=(255, 255, 255), size=(80, 60)):
    """A red square on a solid background, with a background-colored hole inside."""
    im = Image.new("RGB", size, bg)
    for x in range(20, 60):
        for y in range(10, 50):
            im.putpixel((x, y), (200, 30, 30))
    for x in range(35, 45):
        for y in range(25, 35):
            im.putpixel((x, y), bg)
    im.save(path)
    return path


# ------------------------------------------------------------------ resize
@pytest.mark.parametrize("mode,a,b,expected", [
    ("percent", 50, 0, (400, 300)),
    ("fit", 200, 200, (200, 150)),
    ("fit", 0, 150, (200, 150)),
    ("long", 100, 0, (100, 75)),
    ("short", 300, 0, (400, 300)),
    ("width", 400, 0, (400, 300)),
    ("height", 30, 0, (40, 30)),
    ("exact", 100, 100, (100, 100)),
    ("exact", 100, 0, (100, 75)),
])
def test_compute_new_size(mode, a, b, expected):
    assert imaging.compute_new_size(800, 600, mode, a, b) == expected


def test_no_upscale():
    assert imaging.compute_new_size(100, 50, "percent", 200, 0, no_upscale=True) == (100, 50)
    assert imaging.compute_new_size(100, 50, "percent", 200, 0, no_upscale=False) == (200, 100)


def test_fill_and_pad_hit_exact_box():
    im = Image.new("RGBA", (400, 200), (10, 20, 30, 255))
    assert imaging.resize_frame(im, "fill", 100, 100, True).size == (100, 100)
    padded = imaging.resize_frame(im, "pad", 100, 100, True)
    assert padded.size == (100, 100)
    assert padded.getpixel((0, 0))[3] == 0          # transparent padding
    assert padded.getpixel((50, 50))[3] == 255


def test_resize_has_no_dark_halo():
    im = Image.new("RGBA", (100, 100), (255, 255, 255, 0))
    im.paste((255, 255, 255, 255), (25, 25, 75, 75))
    small = imaging.resize_frame(im, "percent", 33, 0, False)
    arr = np.asarray(small)
    edge = arr[(arr[..., 3] > 0) & (arr[..., 3] < 255)]
    assert len(edge) and edge[..., :3].min() > 240  # premultiplied: white stays white


# ------------------------------------------------------------ transparency
def test_remove_background_contiguous_keeps_inner_hole(tmp_path):
    im = Image.open(sprite(tmp_path / "s.png")).convert("RGBA")
    out = imaging.remove_color(im, None, tolerance=5, softness=0, contiguous=True)
    assert out.getpixel((0, 0))[3] == 0          # outside removed
    assert out.getpixel((30, 20))[3] == 255      # subject kept
    assert out.getpixel((40, 30))[3] == 255      # inner white hole kept (not connected)
    out2 = imaging.remove_color(im, (255, 255, 255), 5, 0, contiguous=False)
    assert out2.getpixel((40, 30))[3] == 0       # global mode removes it


def test_detect_background():
    im = Image.new("RGB", (50, 50), (0, 255, 0))
    im.paste((0, 0, 0), (10, 10, 40, 40))
    assert imaging.detect_background(im) == (0, 255, 0)


def test_trim_and_flatten():
    im = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    im.paste((255, 0, 0, 255), (40, 30, 60, 50))
    t = imaging.trim_transparent(im, padding=5)
    assert t.size == (30, 30)
    f = imaging.flatten(t, (0, 0, 255))
    assert f.getpixel((0, 0)) == (0, 0, 255, 255)


def test_opacity_and_clean():
    im = Image.new("RGBA", (4, 4), (1, 2, 3, 200))
    assert imaging.set_opacity(im, 50).getpixel((0, 0))[3] == 100
    assert imaging.clean_alpha(im, 0, 150).getpixel((0, 0))[3] == 255


def test_16bit_gray_not_clipped(tmp_path):
    arr = (np.arange(256, dtype=np.uint16).reshape(16, 16) * 257)
    p = tmp_path / "g16.png"
    Image.fromarray(arr).save(p)
    loaded = imaging.open_image(str(p))
    vals = np.asarray(loaded.frames[0])[..., 0]
    assert vals.min() == 0 and vals.max() == 255 and len(np.unique(vals)) > 200


# ------------------------------------------------------- formats round trip
def test_every_output_format_writes_and_reads(tmp_path):
    src = sprite(tmp_path / "src.png")
    s = pipeline.JobSettings()
    s.transparency.enabled, s.transparency.method = True, "color"
    for fmt in available_output_formats():
        s.output.format = fmt.key
        s.output.location = "subfolder"
        s.output.subfolder = "out"
        tasks = pipeline.plan(pipeline.collect_files([str(src)]), s)
        assert tasks[0].ok, (fmt.key, tasks[0].status)
        done, errors = pipeline.run(tasks, s)
        assert done == 1 and not errors, (fmt.key, errors)
        out = tasks[0].dst
        assert out.endswith(fmt.ext) and os.path.getsize(out) > 0
        if fmt.key in ("eps", "pdf"):
            continue  # Pillow can write these but needs Ghostscript to read them back
        with Image.open(out) as im:
            im.load()
            if fmt.alpha and fmt.key not in ("jp2",):
                assert "A" in im.mode or "transparency" in im.info or im.mode == "P", fmt.key


def test_animated_gif_stays_animated(tmp_path):
    frames = [Image.new("RGBA", (40, 40), (255, 0, 0, 255)), Image.new("RGBA", (40, 40), (0, 0, 255, 255))]
    p = tmp_path / "anim.gif"
    frames[0].save(p, save_all=True, append_images=frames[1:], duration=[100, 200], loop=0)
    s = pipeline.JobSettings()
    s.resize.enabled, s.resize.mode, s.resize.percent = True, "percent", 50
    s.output.format = "webp"
    tasks = pipeline.plan(pipeline.collect_files([str(p)]), s)
    pipeline.run(tasks, s)
    with Image.open(tasks[0].dst) as im:
        assert im.n_frames == 2 and im.size == (20, 20)


def test_jpeg_output_flattens_transparency(tmp_path):
    p = tmp_path / "t.png"
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(p)
    s = pipeline.JobSettings()
    s.output.format, s.output.background = "jpg", (0, 255, 0)
    tasks = pipeline.plan(pipeline.collect_files([str(p)]), s)
    pipeline.run(tasks, s)
    with Image.open(tasks[0].dst) as im:
        r, g, b = im.getpixel((5, 5))
        assert g > 240 and r < 15 and b < 15


def test_svg_renders_at_target_size(tmp_path):
    p = tmp_path / "v.svg"
    p.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="20">'
                 '<rect width="10" height="20" fill="red"/></svg>')
    assert is_image(str(p))
    s = pipeline.JobSettings()
    s.resize.enabled, s.resize.mode, s.resize.height = True, "height", 400
    s.resize.no_upscale = True  # vector art is still allowed to grow
    tasks = pipeline.plan(pipeline.collect_files([str(p)]), s)
    assert tasks[0].dst.endswith(".png")
    pipeline.run(tasks, s)
    with Image.open(tasks[0].dst) as im:
        assert im.size == (200, 400)


def test_plan_conflicts(tmp_path):
    a = sprite(tmp_path / "a.png")
    Image.new("RGB", (5, 5)).save(tmp_path / "a.jpg")
    Image.new("RGB", (5, 5)).save(tmp_path / "a_edited.png")
    s = pipeline.JobSettings()
    s.output.format = "webp"
    tasks = pipeline.plan(pipeline.collect_files([str(tmp_path)]), s)
    by = {os.path.basename(t.src): t.status for t in tasks}
    assert by["a_edited.png"].startswith("skipped: already an output")
    assert by["a.jpg"] == "ok" and by["a.png"].startswith("skipped: another file")
    s.output.format = "same"
    tasks = pipeline.plan(pipeline.collect_files([str(a)]), s)
    assert tasks[0].status.startswith("skipped: a_edited.png already exists")


def test_settings_round_trip():
    s = pipeline.JobSettings()
    s.transparency.color = (1, 2, 3)
    again = pipeline.JobSettings.from_dict(s.to_dict() | {"junk": 1})
    assert again == s


def test_get_output_format_aliases():
    assert get_output_format("jpeg").key == "jpg"
    assert get_output_format(".tif").key == "tiff"


# ------------------------------------------------------------------ rename
def touch(folder, *names):
    for n in names:
        (folder / n).write_bytes(b"x")
    return [str(folder / n) for n in names]


def test_rename_remove_text(tmp_path):
    files = touch(tmp_path, "acids_resized.png", "b_resized.jpg", "c.png")
    plans = plan_renames(files, RenameRules())
    assert [os.path.basename(p.new) for p in plans] == ["acids.png", "b.jpg", "c.png"]
    assert plans[2].status == "unchanged"
    journal, errors = apply_renames(plans)
    assert not errors and len(journal) == 2
    assert sorted(os.listdir(tmp_path)) == ["acids.png", "b.jpg", "c.png"]
    n, errors = undo(journal)
    assert n == 2 and sorted(os.listdir(tmp_path)) == ["acids_resized.png", "b_resized.jpg", "c.png"]


def test_rename_existing_target_is_skipped(tmp_path):
    files = touch(tmp_path, "a_resized.png", "a.png")
    plans = plan_renames(files[:1], RenameRules())
    assert plans[0].status.startswith("skipped: a.png already exists")


def test_rename_duplicate_targets_and_case_only(tmp_path):
    files = touch(tmp_path, "x.png", "y.png")
    plans = plan_renames(files, RenameRules(remove_text="", find="x|y", regex=True, replace="z"))
    assert plans[0].ok and plans[1].status.startswith("skipped: two files")
    files = touch(tmp_path, "Photo.PNG")
    plans = plan_renames(files, RenameRules(remove_text="", case="lower", ext_case="lower"))
    assert plans[0].ok
    apply_renames(plans)
    assert "photo.png" in os.listdir(tmp_path)


def test_rename_chain(tmp_path):
    # a -> b while b -> c: allowed because b moves out of the way
    files = touch(tmp_path, "img_1.png", "img_2.png")
    rules = RenameRules(remove_text="", numbering=True, template="img_{n}", start=2, pad=0)
    plans = plan_renames(files, rules)
    assert [p.status for p in plans] == ["ok", "ok"]
    _, errors = apply_renames(plans)
    assert not errors and sorted(os.listdir(tmp_path)) == ["img_2.png", "img_3.png"]


def test_rename_invalid_names(tmp_path):
    files = touch(tmp_path, "a.png", "b.png")
    assert plan_renames(files[:1], RenameRules(remove_text="a"))[0].status == "skipped: name would be empty"
    assert "Windows" in plan_renames(files[1:], RenameRules(remove_text="", suffix="?"))[0].status

"""Background removal: color mode on gradients, AI mode when the model is present."""

import os

import numpy as np
import pytest
from PIL import Image, ImageDraw

from riddle_pictools import ai, imaging, pipeline


def gradient_logo(noise=3.0):
    w, h = 400, 300
    gy, gx = np.mgrid[0:h, 0:w]
    bg = np.dstack([190 + 50 * gx / w, 205 + 35 * gy / h, 235 - 25 * gx / w])
    im = Image.fromarray(np.clip(bg + np.random.default_rng(1).normal(0, noise, (h, w, 3)), 0, 255).astype(np.uint8))
    ImageDraw.Draw(im).ellipse((120, 70, 280, 230), fill=(30, 30, 40))
    return im


def test_color_mode_handles_gradient_backgrounds():
    tol, soft = imaging.strength_to_tolerance(50)
    out = np.asarray(imaging.remove_color(gradient_logo(), None, tol, soft))[..., 3]
    assert (out[:40] == 0).mean() > 0.99          # whole top band (gradient) removed
    assert (out[130:170, 180:220] == 255).all()   # subject kept


def test_strength_mapping_is_monotonic():
    lows = [imaging.strength_to_tolerance(s)[0] for s in (0, 25, 50, 75, 100)]
    assert lows == sorted(lows)
    m = Image.fromarray(np.full((4, 4), 120, np.uint8), "L")
    assert ai.apply_strength(m, 0).getpixel((0, 0)) > ai.apply_strength(m, 100).getpixel((0, 0))


def test_ai_missing_model_is_reported(tmp_path, monkeypatch):
    monkeypatch.setenv("RIDDLE_PICTOOLS_MODEL", str(tmp_path / "missing.onnx"))
    Image.new("RGB", (10, 10)).save(tmp_path / "a.png")
    s = pipeline.JobSettings()
    s.transparency.enabled, s.transparency.method = True, "ai"
    tasks = pipeline.plan(pipeline.collect_files([str(tmp_path)]), s)
    assert tasks[0].status.startswith("skipped: download the AI model")


@pytest.mark.skipif(not ai.ready(), reason="AI model not downloaded")
def test_ai_cuts_out_subject():
    im = Image.new("RGB", (512, 384), (235, 235, 230))
    ImageDraw.Draw(im).ellipse((156, 92, 356, 292), fill=(200, 40, 40))
    out = np.asarray(imaging.remove_background_ai(im, 50))[..., 3]
    assert out[5, 5] < 30 and out[192, 256] > 220

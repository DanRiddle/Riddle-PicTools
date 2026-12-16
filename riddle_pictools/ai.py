"""Smart (AI) background removal.

Uses the IS-Net "general use" model (Apache 2.0, by Xuebin Qin et al.), in the
ONNX build published by the rembg project. The model (about 170 MB) is
downloaded once on first use and kept in the user's app data folder.
"""

from __future__ import annotations

import hashlib
import os
import sys
import threading
import urllib.request

import numpy as np
from PIL import Image

MODEL_NAME = "isnet-general-use.onnx"
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
MODEL_SHA256 = "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a"
MODEL_MB = 170
INPUT_SIZE = 1024

_session = None
_lock = threading.Lock()


class ModelMissing(RuntimeError):
    pass


def models_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return os.path.join(base, "RiddleCoding", "Riddle-PicTools", "models")
    return os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
                        "riddle-pictools", "models")


def model_path() -> str:
    return os.environ.get("RIDDLE_PICTOOLS_MODEL") or os.path.join(models_dir(), MODEL_NAME)


def runtime_available() -> bool:
    try:
        import onnxruntime  # noqa: F401
        return True
    except Exception:
        return False


def model_available() -> bool:
    return os.path.isfile(model_path())


def ready() -> bool:
    return runtime_available() and model_available()


def download(progress=None, cancel: threading.Event | None = None) -> str:
    """Download the model. progress(done_bytes, total_bytes) is called as it goes."""
    path = model_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    sha = hashlib.sha256()
    req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "Riddle-PicTools"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as fh:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancel is not None and cancel.is_set():
                raise RuntimeError("download cancelled")
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            sha.update(chunk)
            done += len(chunk)
            if progress:
                progress(done, total)
    if sha.hexdigest() != MODEL_SHA256:
        os.remove(tmp)
        raise RuntimeError("the downloaded model is damaged, please try again")
    os.replace(tmp, path)
    return path


def _get_session():
    global _session
    with _lock:
        if _session is None:
            if not runtime_available():
                raise ModelMissing("Smart removal needs the onnxruntime library (pip install onnxruntime)")
            if not model_available():
                raise ModelMissing("Smart removal needs a one-time download of the AI model")
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = max(1, min(8, os.cpu_count() or 2))
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            _session = ort.InferenceSession(model_path(), opts, providers=["CPUExecutionProvider"])
        return _session


_cache: dict = {}


def predict_mask(img: Image.Image) -> Image.Image:
    """Foreground probability (L mode, 0..255) at the image's size.
    The last few results are cached, so moving the strength slider is instant."""
    key = (img.size, hashlib.blake2b(img.tobytes(), digest_size=16).digest())
    hit = _cache.get(key)
    if hit is not None:
        return hit
    mask = _predict(img)
    if len(_cache) >= 4:
        _cache.pop(next(iter(_cache)))
    _cache[key] = mask
    return mask


def _predict(img: Image.Image) -> Image.Image:
    sess = _get_session()
    rgb = img.convert("RGB").resize((INPUT_SIZE, INPUT_SIZE), Image.Resampling.BILINEAR)
    arr = np.asarray(rgb, dtype=np.float32)
    arr = arr / max(float(arr.max()), 1e-6) - 0.5
    x = arr.transpose(2, 0, 1)[None]
    with _lock:  # one inference at a time: it already uses every core
        out = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    lo, hi = float(out.min()), float(out.max())
    pred = (out - lo) / max(hi - lo, 1e-6)
    mask = Image.fromarray((pred * 255).astype(np.uint8), "L")
    return mask.resize(img.size, Image.Resampling.BILINEAR)


def apply_strength(mask: Image.Image, strength: float) -> Image.Image:
    """strength 0..100: higher removes more (borderline areas become transparent)."""
    t = min(max(strength, 0.0), 100.0) / 100.0
    lo = 255 * 0.45 * t
    hi = 255 * (1 - 0.45 * (1 - t))
    scale = 255.0 / max(hi - lo, 1.0)
    return mask.point(lambda v: 0 if v <= lo else (255 if v >= hi else int((v - lo) * scale)))

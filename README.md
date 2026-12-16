<p align="center">
  <img src="riddle_pictools/assets/logo.png" width="96" alt="Riddle Coding logo">
</p>

<h1 align="center">Riddle-PicTools</h1>

<p align="center">
  <b>Batch rename, resize, convert and edit transparency for whole folders of images.</b><br>
  Free, offline and open source. Made by <a href="https://riddlecoding.com">Riddle Coding</a>.
</p>

<p align="center">
  <a href="https://github.com/DanRiddle/Riddle-PicTools/releases/latest"><img alt="Download" src="https://img.shields.io/github/v/release/DanRiddle/Riddle-PicTools?label=download&color=D8B478&style=flat-square"></a>
  <a href="https://github.com/DanRiddle/Riddle-PicTools/actions/workflows/ci.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/DanRiddle/Riddle-PicTools/ci.yml?label=tests&style=flat-square"></a>
  <img alt="Windows" src="https://img.shields.io/badge/Windows-10%20%7C%2011-1F1F20?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-1F1F20?style=flat-square">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-1F1F20?style=flat-square"></a>
  <a href="https://riddlecoding.com"><img alt="Portfolio" src="https://img.shields.io/badge/portfolio-riddlecoding.com-D8B478?style=flat-square"></a>
</p>

![Riddle-PicTools](docs/screenshots/transparency.png)

## What it does

Drop a folder of images on the window, pick what should happen, check the before/after preview, and click **Process**. Your originals stay untouched unless you choose to overwrite them.

- **Convert** between 20 output formats: PNG, JPEG, WebP, AVIF, HEIC, JPEG XL, GIF, TIFF, BMP, ICO, ICNS, TGA, DDS, QOI, JPEG 2000, PDF and more.
- **Open** 38 formats (97 file extensions), including HEIC from iPhones, camera RAW (CR2, CR3, NEF, ARW, DNG...), SVG, PSD and game textures (DDS, TGA, BLP).
- **Resize** 9 ways: fit inside a box, percent, longest or shortest side, width, height, exact, fill and crop, or fit and pad to a canvas. Sizes presets for 4K, Full HD, squares and icons.
- **Remove backgrounds in one click.** Switch on *Remove background* and you're done:
  - **Smart (AI)** finds the subject by itself: people, products, animals, cars, food. It uses the IS-Net model, downloaded once (170 MB) on first use, then runs offline on your PC.
  - **By color** removes the color around the edges, for logos, icons, screenshots and green screens. It detects the background on its own, including gradients and uneven lighting, or you click the color in the preview.
  - One **Strength** slider: raise it if some background is left, lower it if parts of the subject disappear.
  - **Crop to the subject** with an optional margin.
  - Under *More options*: keep the same color inside the subject, clean color fringes, put the cutout on a solid color, opacity, alpha cleanup and invert.
  - Formats without transparency (JPEG, BMP, PDF) get a background color you choose instead of black.
- **Rename** in bulk: remove text (like `_resized`), find and replace (with regex), prefix and suffix, spaces to `_` or `-`, lower/upper/title case, numbering with a pattern like `photo_{n}`, and extension case. Preview first, then one-click **Undo**.
- Keeps EXIF and color profiles (optional), fixes phone photo rotation, keeps animated GIF/WebP/PNG animated, and resizes transparent images without dark halos.
- Uses all CPU cores, and the window never freezes while it works.
- A [portfolio](https://riddlecoding.com) button in the sidebar, because the author would like to say hi.

| Process | Rename | Formats |
|---|---|---|
| ![Process](docs/screenshots/process.png) | ![Rename](docs/screenshots/rename.png) | ![Formats](docs/screenshots/formats.png) |

## Download

**Windows:** grab `Riddle-PicTools.exe` from the [latest release](https://github.com/DanRiddle/Riddle-PicTools/releases/latest). It is a single file, no install, no Python needed. Windows SmartScreen may warn the first time because the exe isn't code-signed; click *More info → Run anyway*.

**From source (Windows):** download the code, double-click `Start.bat`. The first run installs Python 3.12 with winget if you don't have it, creates a private `.venv` folder and installs the libraries. After that it opens in a second. It also creates a **Riddle-PicTools** shortcut with the app icon next to it; use that from then on, pin it to the taskbar or copy it to your desktop.

**From source (any OS):**

```bash
git clone https://github.com/DanRiddle/Riddle-PicTools
cd Riddle-PicTools
python -m pip install -r requirements.txt
python run_app.py
```

On Linux, Qt needs `libegl1` and `libxkbcommon0` if they aren't installed already.

## Command line

The same engine works from a terminal, handy for scripts and build pipelines (run from source or after `pip install .`):

```bash
# every image in photos/ (and subfolders) to WebP, max 1920x1080, into photos/web/
python run_app.py process photos -r --fit 1920x1080 --to webp --quality 85 --subfolder web

# photos: cut out the subject with the AI model, crop to it with a 16 px margin
python run_app.py process photos --remove-bg ai --download-model --trim 16 --to png --subfolder cutout

# logo on a white or gradient background: remove the color around the edges
python run_app.py process logo.jpg --remove-bg auto --strength 60 --trim --to png

# green screen with a set color
python run_app.py process clip_frames --remove-bg "#00BE46" --to png --out-dir cutouts

# app icons: square canvas with transparent padding, saved as .ico
python run_app.py process logos --pad 256x256 --to ico --suffix ""

# drop "_resized" from names, lowercase, spaces to underscores (dry run first)
python run_app.py rename shots --remove _resized --case lower --spaces _ --dry-run

python run_app.py formats      # list everything it can open and save
python run_app.py process -h   # all options
```

## Build the exe yourself

Run `Start.bat` once, then `Build_EXE.bat`. You get `Riddle-PicTools.exe` in the same folder. Pushing a tag like `v2.0.1` to GitHub builds it automatically and attaches it to a release (see `.github/workflows/release.yml`).

## Project layout

```
riddle_pictools/
  ai.py          smart background removal (IS-Net, ONNX Runtime)
  formats.py     what can be opened and saved, optional plugins
  imaging.py     load, resize, transparency, save (one image)
  pipeline.py    batch planning and parallel processing
  rename.py      rename rules, safe two-step renames, undo
  cli.py         command line
  gui/           PySide6 app (Riddle Coding gunmetal and gold theme)
tests/           pytest suite (core + an offscreen GUI smoke test)
```

Run the tests with `python -m pytest`.

## Changes from the old Image Renamer

Riddle-PicTools 2.0 replaces the small Tkinter "Image Renamer" script.

- Resizing worked on PNG files only; it now works on every readable format and can convert at the same time.
- Every keystroke re-opened every image in the folder to build the preview, which got slow on big folders. Planning now only reads file names; sizes load in the background.
- The window froze while resizing. Work runs on background threads with a Cancel button.
- 16-bit PNGs were clipped to white when converted. They are now scaled properly.
- Phone photos could come out sideways; EXIF rotation is applied.
- Renames that pass a name along between files (`a → b` while `b → c`) or only change letter case were skipped. Renames now run in two steps, and there is Undo.
- Names that Windows doesn't allow (`?`, `:`, trailing dots, `CON`...) are caught in the preview instead of failing halfway.

## License

MIT. See [LICENSE](LICENSE). The bundled Inter font is under the SIL Open Font License. The IS-Net background removal model (Apache 2.0) is by Xuebin Qin et al. and is downloaded from the [rembg](https://github.com/danielgatis/rembg) project's releases.

Made by **Riddle Coding** · [riddlecoding.com](https://riddlecoding.com)

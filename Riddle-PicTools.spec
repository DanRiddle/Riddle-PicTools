# PyInstaller build: one self-contained Riddle-PicTools.exe
# Build with Build_EXE.bat or:  pyinstaller --clean --noconfirm Riddle-PicTools.spec
from PyInstaller.utils.hooks import collect_all

datas = [("riddle_pictools/assets", "riddle_pictools/assets")]
binaries, hiddenimports = [], ["scipy.ndimage"]
for pkg in ("pillow_heif", "pillow_jxl", "rawpy", "onnxruntime"):
    try:
        d, b, h = collect_all(pkg)
        datas += d; binaries += b; hiddenimports += h
    except Exception:
        pass

a = Analysis(
    ["run_app.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "pytest",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf", "PySide6.QtCharts"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="Riddle-PicTools",
    icon="riddle_pictools/assets/icon.ico",
    console=False,
    upx=False,
    version="version_info.txt",
)

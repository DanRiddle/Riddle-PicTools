"""Reusable themed widgets."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QIcon, QImage, QPainter, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDoubleSpinBox, QFrame, QHBoxLayout, QLabel,
                               QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget)

from . import theme

# --------------------------------------------------------------- icons
_ICONS = {
    "process": '<path d="M12 3l1.9 4.6L18.5 9.5 13.9 11.4 12 16l-1.9-4.6L5.5 9.5l4.6-1.9z"/><path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z"/><path d="M5 16l.6 1.4L7 18l-1.4.6L5 20l-.6-1.4L3 18l1.4-.6z"/>',
    "rename": '<path d="M4 7V5h11v2"/><path d="M9.5 5v14"/><path d="M7 19h5"/><path d="M15 13h6"/><path d="M18 10v9"/>',
    "formats": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
    "about": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5v.01"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3c2.5 2.7 3.8 5.7 3.8 9s-1.3 6.3-3.8 9c-2.5-2.7-3.8-5.7-3.8-9S9.5 5.7 12 3z"/>',
    "code": '<path d="M16 18l6-6-6-6"/><path d="M8 6l-6 6 6 6"/>',
    "folder": '<path d="M3 7a2 2 0 012-2h4l2 2h8a2 2 0 012 2v8a2 2 0 01-2 2H5a2 2 0 01-2-2z"/>',
    "file": '<path d="M14 3H7a2 2 0 00-2 2v14a2 2 0 002 2h10a2 2 0 002-2V8z"/><path d="M14 3v5h5"/><path d="M12 12v6"/><path d="M9 15h6"/>',
    "clear": '<path d="M4 7h16"/><path d="M10 11v6"/><path d="M14 11v6"/><path d="M6 7l1 12a2 2 0 002 2h6a2 2 0 002-2l1-12"/><path d="M9 7V4h6v3"/>',
    "undo": '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 010 11H11"/>',
    "pick": '<path d="M14.5 4.5l5 5"/><path d="M17 7l-9.5 9.5L4 20l3.5-3.5"/><path d="M13 5.5l5.5 5.5"/>',
    "image": '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="M21 15l-5-5L5 21"/>',
    "drop": '<path d="M12 3v12"/><path d="M7 10l5 5 5-5"/><path d="M5 21h14"/>',
}


def icon(name: str, color: str = theme.TEXT_MUTED, size: int = 20) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{_ICONS[name]}</svg>')
    r = QSvgRenderer(QByteArray(svg.encode()))
    ico = QIcon()
    for scale in (1, 2):
        pm = QPixmap(size * scale, size * scale)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        r.render(p)
        p.end()
        pm.setDevicePixelRatio(scale)
        ico.addPixmap(pm)
    return ico


def dual_icon(name: str) -> QIcon:
    """Muted when off, gold when checked: for nav buttons."""
    ico = QIcon()
    off, on = icon(name, theme.TEXT_MUTED), icon(name, theme.GOLD_BRIGHT)
    for size in (QSize(20, 20), QSize(40, 40)):
        ico.addPixmap(off.pixmap(size), QIcon.Mode.Normal, QIcon.State.Off)
        ico.addPixmap(on.pixmap(size), QIcon.Mode.Normal, QIcon.State.On)
        ico.addPixmap(icon(name, theme.TEXT).pixmap(size), QIcon.Mode.Active, QIcon.State.Off)
    return ico


def label(text: str, obj: str = "", wrap: bool = False) -> QLabel:
    lb = QLabel(text)
    if obj:
        lb.setObjectName(obj)
    lb.setWordWrap(wrap)
    return lb


def divider() -> QFrame:
    f = QFrame()
    f.setObjectName("Divider")
    return f


class Panel(QFrame):
    def __init__(self, parent=None, margins=(16, 16, 16, 16), spacing=12):
        super().__init__(parent)
        self.setObjectName("Panel")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(*margins)
        self.lay.setSpacing(spacing)


class Toggle(QCheckBox):
    """iOS-like switch, gold track when on."""

    def __init__(self, checked=False, parent=None):
        super().__init__(parent)
        self.setChecked(checked)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 22)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        track = QColor(theme.GOLD if on else "#2E2E32")
        if not self.isEnabled():
            track = QColor("#262628")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 3, 38, 16), 8, 8)
        p.setBrush(QColor("#120D05" if on else "#9A9AA0"))
        x = 22 if on else 4
        p.drawEllipse(QRectF(x, 5, 12, 12))


class Card(QFrame):
    """A titled card. With `toggle`, the header has a switch that enables the body."""

    toggled = Signal(bool)

    def __init__(self, title: str, subtitle: str = "", toggle: bool = False, checked: bool = True):
        super().__init__()
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 14)
        outer.setSpacing(10)
        head = QHBoxLayout()
        head.setSpacing(10)
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self.title = label(title, "CardTitle")
        titles.addWidget(self.title)
        if subtitle:
            titles.addWidget(label(subtitle, "Hint", wrap=True))
        head.addLayout(titles, 1)
        self.switch = None
        if toggle:
            self.switch = Toggle(checked)
            self.switch.toggled.connect(self._on_toggle)
            head.addWidget(self.switch, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(head)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 0, 0)
        self.body_lay.setSpacing(10)
        outer.addWidget(self.body)
        self._on_toggle(checked if toggle else True, emit=False)

    def _on_toggle(self, on: bool, emit: bool = True):
        self.body.setVisible(on)
        for w in (self, self.title):
            w.setProperty("active", "true" if (on and self.switch) else "false")
            w.style().unpolish(w)
            w.style().polish(w)
        if emit:
            self.toggled.emit(on)

    def is_on(self) -> bool:
        return self.switch.isChecked() if self.switch else True

    def set_on(self, on: bool):
        if self.switch:
            self.switch.setChecked(on)
            self._on_toggle(on, emit=False)

    def add(self, w):
        if isinstance(w, QWidget):
            self.body_lay.addWidget(w)
        else:
            self.body_lay.addLayout(w)
        return w


def row(*items, stretch_last=False, spacing=8) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(spacing)
    h.setContentsMargins(0, 0, 0, 0)
    for it in items:
        if it is None:
            h.addStretch(1)
        elif isinstance(it, QWidget):
            h.addWidget(it)
        else:
            h.addLayout(it)
    if stretch_last:
        h.addStretch(1)
    return h


class SliderSpin(QWidget):
    """Slider plus a number box, kept in sync."""

    valueChanged = Signal(float)

    def __init__(self, lo: float, hi: float, value: float, suffix: str = "", decimals: int = 0, step: float = 1):
        super().__init__()
        self._scale = 10 ** decimals
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(int(lo * self._scale), int(hi * self._scale))
        self.spin = QDoubleSpinBox()
        self.spin.setRange(lo, hi)
        self.spin.setDecimals(decimals)
        self.spin.setSingleStep(step)
        self.spin.setSuffix(suffix)
        self.spin.setFixedWidth(78)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        h.addWidget(self.slider, 1)
        h.addWidget(self.spin)
        self.slider.valueChanged.connect(lambda v: self.spin.setValue(v / self._scale))
        self.spin.valueChanged.connect(self._spin_changed)
        self.setValue(value)

    def _spin_changed(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(v * self._scale)))
        self.slider.blockSignals(False)
        self.valueChanged.emit(v)

    def value(self) -> float:
        return self.spin.value()

    def setValue(self, v: float):
        self.spin.setValue(v)
        self._spin_changed(self.spin.value())


class ColorButton(QPushButton):
    colorChanged = Signal(tuple)

    def __init__(self, color=(255, 255, 255), alpha: bool = False, title: str = "Pick a color"):
        super().__init__()
        self.setObjectName("Swatch")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._alpha, self._title = alpha, title
        self.clicked.connect(self._pick)
        self.set_color(color)

    def set_color(self, color):
        c = tuple(int(x) for x in color)
        if self._alpha and len(c) == 3:
            c = c + (255,)
        if not self._alpha:
            c = c[:3]
        self._color = c
        a = c[3] / 255 if len(c) == 4 else 1
        hexa = "#%02X%02X%02X" % c[:3]
        self.setToolTip(f"{hexa}" + (f"  alpha {c[3]}" if len(c) == 4 else ""))
        bg = f"rgba({c[0]},{c[1]},{c[2]},{a:.3f})"
        check = ("qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 #3A3A3E, stop:0.49 #3A3A3E, stop:0.5 #222225, stop:1 #222225)"
                 if a < 1 else bg)
        self.setStyleSheet(f"QPushButton#Swatch {{ background: {bg if a == 1 else check}; border: 1px solid #4A4A50; }}"
                           f"QPushButton#Swatch:hover {{ border: 1px solid {theme.GOLD}; }}")
        self.colorChanged.emit(self._color)

    def color(self) -> tuple:
        return self._color

    def _pick(self):
        opts = QColorDialog.ColorDialogOption.ShowAlphaChannel if self._alpha else QColorDialog.ColorDialogOption(0)
        c = QColorDialog.getColor(QColor(*self._color), self, self._title, opts)
        if c.isValid():
            self.set_color((c.red(), c.green(), c.blue(), c.alpha()) if self._alpha else (c.red(), c.green(), c.blue()))


# ------------------------------------------------------------- preview
def checker_brush(cell: int = 8) -> QBrush:
    pm = QPixmap(cell * 2, cell * 2)
    pm.fill(QColor("#2A2A2D"))
    p = QPainter(pm)
    p.fillRect(0, 0, cell, cell, QColor("#1C1C1E"))
    p.fillRect(cell, cell, cell, cell, QColor("#1C1C1E"))
    p.end()
    return QBrush(pm)


def pil_to_qimage(img) -> QImage:
    img = img.convert("RGBA")
    data = img.tobytes("raw", "RGBA")
    q = QImage(data, img.width, img.height, img.width * 4, QImage.Format.Format_RGBA8888)
    return q.copy()


class PreviewView(QWidget):
    """Shows an image on a checkerboard (so transparency is visible), scaled to fit.
    Emits picked(x, y) in image pixels when clicked while picking is on."""

    picked = Signal(int, int)

    def __init__(self, caption: str):
        super().__init__()
        self.caption = caption
        self.info = ""
        self._img: QImage | None = None
        self._pm: QPixmap | None = None
        self._busy = False
        self._message = "No image selected"
        self.picking = False
        self.setMinimumSize(180, 160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._brush = checker_brush()

    def set_image(self, qimg: QImage | None, info: str = ""):
        self._img = qimg
        self._pm = QPixmap.fromImage(qimg) if qimg is not None else None
        self.info = info
        self._busy = False
        self.update()

    def set_message(self, text: str):
        self._img, self._pm, self._message, self._busy = None, None, text, False
        self.info = ""
        self.update()

    def set_busy(self, busy: bool = True):
        self._busy = busy
        self.update()

    def set_picking(self, on: bool):
        self.picking = on
        self.setCursor(Qt.CursorShape.CrossCursor if on else Qt.CursorShape.ArrowCursor)

    def _image_rect(self) -> QRectF:
        area = QRectF(self.rect()).adjusted(10, 34, -10, -10)
        if not self._pm:
            return area
        w, h = self._img.width(), self._img.height()
        f = min(area.width() / w, area.height() / h)
        if f > 1:  # don't blow up tiny images more than 8x, keep pixels crisp
            f = min(f, 8.0)
        dw, dh = w * f, h * f
        return QRectF(area.center().x() - dw / 2, area.center().y() - dh / 2, dw, dh)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        p.setPen(QPen(QColor("#2C2C30"), 1))
        p.setBrush(QColor(22, 22, 22, 235))
        p.drawRoundedRect(r, 10, 10)
        p.setPen(QColor(theme.GOLD))
        f = p.font()
        f.setPointSizeF(8.5)
        f.setBold(True)
        f.setLetterSpacing(f.SpacingType.AbsoluteSpacing, 1.2)
        p.setFont(f)
        p.drawText(QRectF(14, 8, r.width() - 28, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   self.caption.upper())
        f.setBold(False)
        f.setLetterSpacing(f.SpacingType.AbsoluteSpacing, 0)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT_MUTED))
        p.drawText(QRectF(14, 8, r.width() - 28, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   "Working..." if self._busy else self.info)
        if self._pm:
            ir = self._image_rect()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._brush)
            p.drawRect(ir)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,
                            ir.width() < self._img.width())
            p.drawPixmap(ir, self._pm, QRectF(self._pm.rect()))
        else:
            p.setPen(QColor("#5A5A60"))
            p.drawText(QRectF(self.rect()).adjusted(10, 30, -10, -10), Qt.AlignmentFlag.AlignCenter, self._message)

    def mousePressEvent(self, e):
        if not (self.picking and self._img is not None):
            return super().mousePressEvent(e)
        ir = self._image_rect()
        pos = QPointF(e.position())
        if not ir.contains(pos):
            return
        x = int((pos.x() - ir.x()) / ir.width() * self._img.width())
        y = int((pos.y() - ir.y()) / ir.height() * self._img.height())
        self.picked.emit(min(x, self._img.width() - 1), min(y, self._img.height() - 1))

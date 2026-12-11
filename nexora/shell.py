"""Window shell widgets for Nexora: icon rail, section list, top bar and status bar.

Everything here is presentation only. The main window (ui.GamepadApp) owns the
navigation state and simply tells these widgets what to show.
"""
from __future__ import annotations

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QLabel, QLineEdit, QSizePolicy, QVBoxLayout, QWidget


# ---------------------------------------------------------------------------
# Palette (matches the charcoal shell already used by the rest of the app)
# ---------------------------------------------------------------------------
BG = "#080808"
BG_BAR = "#0b0b0b"
BG_HOVER = "#141414"
BG_ACTIVE = "#1b1b1b"
LINE = "#232323"
TEXT = "#f2f2f2"
TEXT_DIM = "#b4b4b4"
TEXT_MUTED = "#7c7c7c"

SERIF_FAMILIES = ["Georgia", "Cambria", "Palatino Linotype", "Book Antiqua", "DejaVu Serif", "serif"]


def serif_font(pixels: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont()
    font.setFamilies(SERIF_FAMILIES)
    font.setPixelSize(pixels)
    font.setWeight(weight)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


# ---------------------------------------------------------------------------
# Line icons drawn on a 24 x 24 grid
# ---------------------------------------------------------------------------
def draw_icon(p: QPainter, name: str, rect: QRectF, color, stroke: float = 1.6) -> None:
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(rect.topLeft())
    p.scale(rect.width() / 24.0, rect.height() / 24.0)
    pen = QPen(QColor(color), stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    P = QPointF

    if name == "home":
        path = QPainterPath()
        path.moveTo(3.5, 11.2); path.lineTo(12, 3.8); path.lineTo(20.5, 11.2)
        path.moveTo(5.6, 9.6); path.lineTo(5.6, 20.2); path.lineTo(18.4, 20.2); path.lineTo(18.4, 9.6)
        path.moveTo(9.8, 20.2); path.lineTo(9.8, 14); path.lineTo(14.2, 14); path.lineTo(14.2, 20.2)
        p.drawPath(path)
    elif name == "layers":
        for dy, fill in ((0.0, True), (4.2, False), (8.4, False)):
            path = QPainterPath()
            top = 4.2 + dy
            if dy == 0:
                path.moveTo(12, top); path.lineTo(21, top + 4.2); path.lineTo(12, top + 8.4); path.lineTo(3, top + 4.2)
                path.closeSubpath()
            else:
                path.moveTo(3, top + 0.0); path.lineTo(12, top + 4.2); path.lineTo(21, top + 0.0)
            p.drawPath(path)
    elif name == "play":
        p.drawEllipse(QRectF(3, 3, 18, 18))
        path = QPainterPath()
        path.moveTo(10.2, 8.4); path.lineTo(15.6, 12); path.lineTo(10.2, 15.6); path.closeSubpath()
        p.drawPath(path)
    elif name == "image":
        p.drawRoundedRect(QRectF(3.5, 3.5, 17, 17), 2, 2)
        p.drawEllipse(QRectF(7, 7.2, 3, 3))
        path = QPainterPath()
        path.moveTo(3.8, 17.5); path.lineTo(9.2, 12.6); path.lineTo(13, 16); path.lineTo(15.6, 13.6); path.lineTo(20.2, 17.8)
        p.drawPath(path)
    elif name == "target":
        p.drawEllipse(QRectF(4.2, 4.2, 15.6, 15.6))
        p.drawEllipse(QRectF(10.3, 10.3, 3.4, 3.4))
        for a, b in (((12, 1.6), (12, 5.2)), ((12, 18.8), (12, 22.4)), ((1.6, 12), (5.2, 12)), ((18.8, 12), (22.4, 12))):
            p.drawLine(P(*a), P(*b))
    elif name == "gear":
        p.drawEllipse(QRectF(9, 9, 6, 6))
        import math
        path = QPainterPath()
        steps = 8
        r_in, r_out = 6.9, 9.4
        for i in range(steps):
            a0 = 2 * math.pi * i / steps
            for ang, r in ((a0 - 0.20, r_in), (a0 - 0.13, r_out), (a0 + 0.13, r_out), (a0 + 0.20, r_in)):
                pt = P(12 + r * math.cos(ang), 12 + r * math.sin(ang))
                if path.elementCount() == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
    elif name == "sliders":
        for y, knob in ((6.2, 15.0), (12, 8.2), (17.8, 14.2)):
            p.drawLine(P(3.5, y), P(20.5, y))
            p.setBrush(QColor(BG))
            p.drawEllipse(QRectF(knob - 2.1, y - 2.1, 4.2, 4.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
    elif name == "search":
        p.drawEllipse(QRectF(3.8, 3.8, 12.4, 12.4))
        p.drawLine(P(14.4, 14.4), P(20.4, 20.4))
    elif name == "monitor":
        p.drawRoundedRect(QRectF(2.8, 3.8, 18.4, 12.4), 1.6, 1.6)
        p.drawLine(P(12, 16.2), P(12, 20))
        p.drawLine(P(7.6, 20.2), P(16.4, 20.2))
    elif name == "chevron":
        path = QPainterPath()
        path.moveTo(9, 5.5); path.lineTo(15.5, 12); path.lineTo(9, 18.5)
        p.drawPath(path)
    elif name == "min":
        p.drawLine(P(4, 12), P(20, 12))
    elif name == "max":
        p.drawRect(QRectF(5, 5, 14, 14))
    elif name == "restore":
        p.drawRect(QRectF(4.5, 8.5, 11, 11))
        path = QPainterPath()
        path.moveTo(8.5, 8.5); path.lineTo(8.5, 4.5); path.lineTo(19.5, 4.5); path.lineTo(19.5, 15.5); path.lineTo(15.5, 15.5)
        p.drawPath(path)
    elif name == "close":
        p.drawLine(P(5, 5), P(19, 19))
        p.drawLine(P(19, 5), P(5, 19))
    p.restore()


# ---------------------------------------------------------------------------
# Buttons
# ---------------------------------------------------------------------------
class IconButton(QAbstractButton):
    """Square icon-only button. Used for the rail, the top bar and window controls."""

    def __init__(self, icon: str, size: int = 40, icon_size: int = 22, radius: int = 8,
                 checkable: bool = False, danger: bool = False, stroke: float = 1.6, parent=None):
        super().__init__(parent)
        self.icon_name = icon
        self._icon_size = icon_size
        self._radius = radius
        self._danger = danger
        self._stroke = stroke
        self._hover = False
        self.setCheckable(checkable)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedSize(size, size)

    def set_icon_name(self, name: str) -> None:
        self.icon_name = name
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = self.isChecked()
        bg = None
        fg = QColor(TEXT_DIM)
        if selected:
            bg, fg = QColor(BG_ACTIVE), QColor(TEXT)
        elif self._hover:
            bg, fg = QColor("#c42b1c" if self._danger else BG_HOVER), QColor(TEXT)
        if self.isDown():
            bg = QColor("#a52317" if self._danger else "#202020")
        if not self.isEnabled():
            fg = QColor(TEXT_MUTED)
        if bg is not None:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        s = self._icon_size
        draw_icon(p, self.icon_name, QRectF((self.width() - s) / 2, (self.height() - s) / 2, s, s), fg, self._stroke)
        if self.hasFocus() and self.focusPolicy() != Qt.FocusPolicy.NoFocus:
            p.setPen(QPen(QColor("#5a5a5a"), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self._radius, self._radius)
        p.end()


class CaptionButton(IconButton):
    def __init__(self, icon: str, danger: bool = False, parent=None):
        super().__init__(icon, size=36, icon_size=14, radius=0, danger=danger, stroke=1.3, parent=parent)
        self.setFixedSize(42, 36)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)


# ---------------------------------------------------------------------------
# Rail + section list
# ---------------------------------------------------------------------------
class RailItem(QAbstractButton):
    """Rail entry: the icon is always visible; the label shows once the rail has slid out."""

    ICON_COLUMN = 38

    def __init__(self, icon: str, label: str, parent=None):
        super().__init__(parent)
        self.icon_name = icon
        self.setText(label)
        self.setCheckable(True)
        self._hover = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFont(serif_font(15))

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        selected = self.isChecked()
        fg = QColor(TEXT if (selected or self._hover) else TEXT_DIM)
        if not self.isEnabled():
            fg = QColor(TEXT_MUTED)
        if selected or self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(BG_ACTIVE if selected else BG_HOVER))
            p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        icon = 19
        p.setPen(Qt.PenStyle.NoPen)
        draw_icon(p, self.icon_name, QRectF((self.ICON_COLUMN - icon) / 2, (self.height() - icon) / 2, icon, icon), fg, 1.6)
        p.setPen(fg)
        p.setFont(self.font())
        p.drawText(QRectF(self.ICON_COLUMN + 4, 0, max(0, self.width() - self.ICON_COLUMN - 10), self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())
        if self.hasFocus():
            p.setPen(QPen(QColor("#5a5a5a"), 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 7, 7)
        p.end()


class NavRail(QFrame):
    """Icon column that widens on hover to show the names.

    It sits in the normal layout, so the page is pushed aside while it is open
    instead of being covered by it.
    """

    activated = pyqtSignal(str)
    COLLAPSED = 52
    EXPANDED = 196

    def __init__(self, entries, parent=None):
        super().__init__(parent)
        self.setObjectName("nxRail")
        self.setFixedWidth(self.COLLAPSED)
        col = QVBoxLayout(self)
        col.setContentsMargins(7, 9, 7, 9)
        col.setSpacing(5)
        self._buttons: dict[str, RailItem] = {}
        for key, icon, tip in entries:
            label = tip.split("  (")[0]
            b = RailItem(icon, label)
            b.setToolTip("")
            b.clicked.connect(lambda _c=False, k=key: self.activated.emit(k))
            col.addWidget(b)
            self._buttons[key] = b
        col.addStretch(1)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(130)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda v: self.setFixedWidth(int(v)))

    def _slide(self, target: int) -> None:
        self._anim.stop()
        self._anim.setStartValue(self.width())
        self._anim.setEndValue(target)
        self._anim.start()

    def enterEvent(self, event):
        self._slide(self.EXPANDED)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._slide(self.COLLAPSED)
        super().leaveEvent(event)

    def select(self, key: str | None) -> None:
        for k, b in self._buttons.items():
            b.setChecked(k == key)


# ---------------------------------------------------------------------------
# Top bar and status bar
# ---------------------------------------------------------------------------
class _SearchField(QLineEdit):
    """Slim search box with a magnifier icon; Esc is reported so the results list can close."""

    escaped = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("nxTopSearch")
        self.setPlaceholderText("Search")
        self.setFixedSize(300, 32)
        self.setClearButtonEnabled(True)
        self.setTextMargins(24, 0, 0, 0)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw_icon(p, "search", QRectF(9, 8, 16, 16), QColor(TEXT_MUTED), 1.3)
        p.end()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.escaped.emit()
            return
        super().keyPressEvent(event)


class TopBar(QFrame):
    """Breadcrumb on the left, launch-ARK and settings shortcuts on the right."""

    play_clicked = pyqtSignal()
    settings_clicked = pyqtSignal()
    search_changed = pyqtSignal(str)
    search_submitted = pyqtSignal()
    search_escaped = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("nxTopBar")
        self.setFixedHeight(52)
        row = QHBoxLayout(self)
        row.setContentsMargins(30, 0, 14, 0)
        row.setSpacing(10)
        self.crumb = QLabel("Home")
        self.crumb.setObjectName("nxCrumb")
        self.crumb.setFont(serif_font(15))
        row.addWidget(self.crumb)
        row.addStretch(1)
        self.search = _SearchField()
        self.search.textChanged.connect(self.search_changed)
        self.search.returnPressed.connect(self.search_submitted)
        self.search.escaped.connect(self.search_escaped)
        row.addWidget(self.search)
        row.addSpacing(8)
        self.play_button = IconButton("play", size=34, icon_size=20, radius=7, stroke=1.4)
        self.play_button.setToolTip("Launch ARK")
        self.play_button.clicked.connect(self.play_clicked)
        divider = QFrame()
        divider.setObjectName("nxVDivider")
        divider.setFixedSize(1, 20)
        self.settings_button = IconButton("sliders", size=34, icon_size=20, radius=7, stroke=1.4)
        self.settings_button.setToolTip("Settings")
        self.settings_button.clicked.connect(self.settings_clicked)
        row.addWidget(self.play_button)
        row.addWidget(divider)
        row.addWidget(self.settings_button)

    def set_crumb(self, text: str) -> None:
        self.crumb.setText(text)


class _StatusIcon(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(24, 18)
        self.running = False

    def paintEvent(self, _event):
        p = QPainter(self)
        draw_icon(p, "monitor", QRectF(3, 0, 18, 18), QColor("#72e6a5" if self.running else TEXT_MUTED), 1.3)
        p.end()


class StatusBar(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("nxStatusBar")
        self.setFixedHeight(40)
        row = QHBoxLayout(self)
        row.setContentsMargins(22, 0, 14, 0)
        row.setSpacing(8)
        self.icon = _StatusIcon()
        self.label = QLabel("ARK not running")
        self.label.setObjectName("nxStatusText")
        self.label.setFont(serif_font(13))
        row.addWidget(self.icon)
        row.addWidget(self.label)
        row.addStretch(1)
        self.hint = QLabel("")
        self.hint.setObjectName("nxStatusHint")
        self.hint.setFont(serif_font(12))
        row.addWidget(self.hint)

    def set_running(self, running: bool, hint: str = "") -> None:
        self.icon.running = running
        self.icon.update()
        self.label.setText("ARK running" if running else "ARK not running")
        self.hint.setText(hint)


# ---------------------------------------------------------------------------
# Home hero (logo + wordmark + tagline)
# ---------------------------------------------------------------------------
class Hero(QWidget):
    def __init__(self, logo_provider, tagline: str = "", parent=None):
        super().__init__(parent)
        self._logo_provider = logo_provider
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        self.mark = _HeroMark(logo_provider)
        row.addWidget(self.mark)
        rule = QFrame()
        rule.setObjectName("nxVDivider")
        rule.setFixedSize(1, 80)
        row.addSpacing(24)
        row.addWidget(rule)
        row.addSpacing(28)
        col = QVBoxLayout()
        col.setSpacing(0)
        name = QLabel("Nexora")
        name.setObjectName("nxHeroName")
        name.setFont(serif_font(54))
        tag = QLabel(tagline)
        tag.setObjectName("nxHeroTag")
        tag.setFont(serif_font(18))
        col.addWidget(name)
        col.addWidget(tag)
        row.addLayout(col)
        row.addStretch(1)


class _HeroMark(QWidget):
    def __init__(self, logo_provider, parent=None):
        super().__init__(parent)
        self._logo_provider = logo_provider
        self.setFixedSize(130, 90)

    def paintEvent(self, _event):
        logo = self._logo_provider()
        if logo is None or logo.isNull():
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        s = logo.scaled(self.width(), self.height(), Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)
        p.drawPixmap((self.width() - s.width()) // 2, (self.height() - s.height()) // 2, s)
        p.end()


STYLE = f"""
QWidget#app_root QFrame#nxRail {{ background: {BG_BAR}; border: none; border-right: 1px solid {LINE}; border-radius: 0; }}
QWidget#app_root QFrame#nxSections {{ background: {BG_BAR}; border: none; border-right: 1px solid {LINE}; border-radius: 0; }}
QWidget#app_root QLineEdit#nxTopSearch {{ background: #0f0f0f; color: #f2f2f2; border: 1px solid #2a2a2a; border-radius: 8px; padding: 0 8px; font-size: 12px; selection-background-color: #3a3a3a; }}
QWidget#app_root QLineEdit#nxTopSearch:focus {{ border: 1px solid #5a5a5a; }}
QWidget#app_root QFrame#nxTopBar {{ background: {BG}; border: none; border-bottom: 1px solid {LINE}; border-radius: 0; }}
QWidget#app_root QLabel#nxCrumb {{ color: {TEXT}; background: transparent; }}
QWidget#app_root QFrame#nxVDivider {{ background: #2e2e2e; border: none; border-radius: 0; }}
QWidget#app_root QFrame#nxStatusBar {{ background: {BG_BAR}; border: none; border-top: 1px solid {LINE}; border-radius: 0; }}
QWidget#app_root QLabel#nxStatusText {{ color: {TEXT_DIM}; background: transparent; }}
QWidget#app_root QLabel#nxStatusHint {{ color: {TEXT_MUTED}; background: transparent; }}
QWidget#app_root QLabel#nxHeroName {{ color: {TEXT}; background: transparent; }}
QWidget#app_root QLabel#nxHeroTag {{ color: {TEXT_MUTED}; background: transparent; }}
QWidget#app_root QFrame#windowTitleBar {{ background: {BG_BAR}; border: none; border-bottom: 1px solid {LINE}; border-radius: 0; }}
QWidget#app_root QLabel#nxTitle {{ color: {TEXT}; background: transparent; }}
"""


# Flat, ARK-Tool style look for every page that opens from the hubs. Appended last so it wins.
_P = "QWidget#app_root "
PAGE_STYLE = f"""
{_P}QStackedWidget, {_P}QStackedWidget#pages {{ border: none; background: transparent; }}
{_P}QScrollArea {{ border: none; background: transparent; }}
{_P}QWidget[appPage="true"], {_P}QWidget[detailPage="true"] {{ border: none; border-radius: 0; background: transparent; }}
{_P}QLabel {{ background: transparent; }}
{_P}QLabel#pill, {_P}QLabel#unitbadge {{ background: #0f0f0f; border: 1px solid #262626; }}
{_P}QLabel#preview, {_P}QLabel#mediaAttachmentImage {{ background: #0c0c0c; border: 1px solid #1f1f1f; }}

{_P}QFrame#toolHero {{ background: transparent; border: none; border-bottom: 1px solid #1f1f1f; border-radius: 0; }}
{_P}QFrame#toolHero QLabel#title {{ font-size: 26px; font-weight: 600; }}
{_P}QFrame#toolHero QLabel#sub {{ color: {TEXT_MUTED}; font-size: 13px; }}

{_P}QFrame#card, {_P}QFrame#row, {_P}QFrame#supportCard, {_P}QFrame#arkStatusCard {{
    background: #0e0e0e; border: 1px solid #1f1f1f; border-radius: 6px; }}
{_P}QFrame#card QFrame#row {{ background: #0b0b0b; border: 1px solid #1b1b1b; border-radius: 5px; }}
{_P}QFrame#directoryRow {{ background: #0b0b0b; border: none; border-radius: 0; }}
{_P}QFrame#directoryRow:hover {{ background: #141414; }}
{_P}QFrame#directoryRow QLabel {{ background: transparent; }}

{_P}QPushButton, {_P}QToolButton {{ background: #151515; color: {TEXT}; border: 1px solid #2a2a2a; border-radius: 6px; }}
{_P}QPushButton:hover, {_P}QToolButton:hover {{ background: #1d1d1d; border-color: #4a4a4a; }}
{_P}QPushButton:pressed, {_P}QToolButton:pressed {{ background: #0c0c0c; }}
{_P}QPushButton:disabled {{ color: #5a5a5a; background: #101010; border-color: #1d1d1d; }}

{_P}QLineEdit, {_P}QTextEdit, {_P}QPlainTextEdit, {_P}QComboBox, {_P}QSpinBox, {_P}QDoubleSpinBox {{
    background: #090909; color: {TEXT}; border: 1px solid #262626; border-radius: 5px; selection-background-color: #3a3a3a; }}
{_P}QLineEdit:focus, {_P}QTextEdit:focus, {_P}QPlainTextEdit:focus, {_P}QComboBox:focus,
{_P}QSpinBox:focus, {_P}QDoubleSpinBox:focus {{ border-color: #6a6a6a; }}
{_P}QComboBox QAbstractItemView {{ background: #0e0e0e; border: 1px solid #262626; selection-background-color: #1f1f1f; outline: none; }}
{_P}QScrollBar:vertical {{ background: transparent; width: 16px; margin: 2px; }}
{_P}QScrollBar::handle:vertical {{ background: #3a3a3a; border-radius: 6px; min-height: 60px; margin: 0 2px; }}
{_P}QScrollBar::handle:vertical:hover {{ background: #5a5a5a; }}
{_P}QScrollBar::add-line, {_P}QScrollBar::sub-line {{ height: 0; width: 0; }}
{_P}QToolTip {{ background: #111111; color: {TEXT}; border: 1px solid #2a2a2a; }}
"""

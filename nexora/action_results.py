"""Keep action results visible outside scrolling feature pages."""
import re

from PyQt6.QtCore import QEvent, QObject, QTimer, Qt
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QApplication, QLabel, QMessageBox


class ActionResults(QObject):
    _success = re.compile(r'^(?:applied\b|restored\b|removed\b|enabled\b|disabled\b|saved\b|success(?:fully)?\b|completed\b|installed\b)', re.I)
    _failure = re.compile(r'^(?:could not\b|couldn.t\b|failed\b|error\b|no .* (?:changed|restored)\b|unsupported\b)', re.I)
    _completed = re.compile(r'\b(?:applied|restored|saved|completed|failed|checked)\s*[.!]?(?:\s+Restart ARK.*)?$', re.I)
    _instructions = re.compile(r'^(?:choose|select|click|press|use|close|switch|turn|only|each|nexora will)\b', re.I)

    def __init__(self, owner, bar):
        super().__init__(owner)
        self.owner = owner
        self.previous = {}
        self.message = ''
        self.result = QLabel('')
        self.result.setMinimumWidth(0)
        self.result.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.result.setTextFormat(Qt.TextFormat.PlainText)
        bar.layout().addWidget(self.result, 1)
        self.dismiss_timer = QTimer(self)
        self.dismiss_timer.setSingleShot(True)
        self.dismiss_timer.setInterval(10000)
        self.dismiss_timer.timeout.connect(self.clear)
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.scan)
        QTimer.singleShot(0, self.start)

    def start(self):
        self.scan(initial=True)
        self.owner.pages.currentChanged.connect(self.clear)
        QApplication.instance().installEventFilter(self)
        for name in ('ini_result', 'sky_done', 'inventory_bg_done', 'paints_install_done'):
            signal = getattr(self.owner.bridge, name, None)
            if signal is not None:
                signal.connect(self.publish)
        self.owner.bridge.glitch_done.connect(lambda key, ok, text: self.publish(ok, text))
        self.owner.visual_modifier_finished.connect(lambda key, ok, text: self.publish(ok, text))
        self.owner.deleted_map_landscape_finished.connect(self.publish)
        self.timer.start()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QMessageBox):
            if obj.icon() in (QMessageBox.Icon.Critical, QMessageBox.Icon.Warning):
                self.publish(False, obj.text() + '\n' + obj.informativeText())
        return False

    def publish(self, ok, message):
        self.message = re.sub(
            r'\s*Restart ARK\b[^.!\n]*(?:[.!]|$)', '', str(message), flags=re.I).strip()
        self.result.setToolTip(self.message)
        colour = '#4ade80' if ok else '#ff5a5a'
        self.result.setStyleSheet(f'color: {colour}; background: transparent; font-weight: 600;')
        self.render()
        self.dismiss_timer.start()

    def feedback(self, label, message):
        """Receive the action's status directly, including arbitrary error text."""
        text = str(message).strip()
        label.setText(text)
        label.hide()
        if not text or text.casefold() == 'ark files checked.':
            return
        failure = bool(self._failure.match(text)) or bool(re.search(
            r'\b(?:mismatch|missing|not found|not available|not installed|no backup|cannot|unable|invalid|permission denied)\b', text, re.I))
        success = not failure and bool(self._success.match(text) or self._completed.search(text))
        self.publish(not failure, text)
        if not failure and not success:
            self.result.setStyleSheet('color: #e0b050; background: transparent; font-weight: 600;')

    def clear(self, *_args):
        self.dismiss_timer.stop()
        self.message = ''
        self.result.clear()
        self.result.setToolTip('')

    def render(self):
        short = ' '.join(self.message.split())
        self.result.setText(QFontMetrics(self.result.font()).elidedText(
            short, Qt.TextElideMode.ElideRight, max(100, self.result.width() - 8)))

    def scan(self, initial=False):
        # Watch existing result labels so synchronous colour actions and background
        # jobs both reach the footer without changing their apply/restore logic.
        current = {}
        for label in self.owner.findChildren(QLabel):
            if label is self.result:
                continue
            text = label.text().strip()
            current[label] = text
            old = self.previous.get(label)
            failure = bool(self._failure.match(text))
            completed = (failure or bool(self._success.match(text))
                         or bool(self._completed.search(text))) and not self._instructions.match(text)
            # Existing completion messages (including file checks) should never
            # remain on a page, even when observed during the initial scan.
            if completed:
                label.hide()
            if initial or old == text or not text:
                continue
            # Ignore static instructions newly created while rebuilding a page.
            if old is None:
                continue
            if completed:
                # Keep completed action feedback out of the scrolling page.
                # Continue observing the hidden label for future actions.
                label.hide()
        self.previous = current
        self.render()

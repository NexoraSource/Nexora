"""Turns Apply / Restore button pairs into a single on/off switch.

ON  = modded (runs the page's own Apply action)
OFF = default (runs the page's own Restore action)

The original buttons stay on the page, hidden, so every existing code path that enables, disables,
renames or clicks them keeps working. The switch only forwards clicks to them and mirrors their state.
"""
from __future__ import annotations

import re


def _t(key, default):
    try:
        from . import labels
        return labels.text(key, default)
    except Exception:
        return default


from PyQt6.QtCore import QEvent, QObject, QTimer, Qt
from PyQt6.QtWidgets import (QAbstractButton, QScrollArea, QBoxLayout, QGridLayout, QHBoxLayout, QLabel, QLayout, QWidget)

APPLY_RE = re.compile(r"^\s*(Apply\b|Applied\b|Download & Install\b)", re.I)
RESTORE_RE = re.compile(r"^\s*(Restore\b|Remove paints\b|Reset(?!\s*(all|names)\b)\b)", re.I)
# Actions that are not a modded/default toggle (launching ARK, profile manager, bulk server apply, ...).
BULK_RE = re.compile(r"^\s*Restore\s*(/\s*Restore\s*)?all\b", re.I)
SKIP_RE = re.compile(r"launch|profile|\(\d|previous save|command list", re.I)

_CHANGED_WORDS = re.compile(r"already changed|do not match|does not match|no verified restore|different from", re.I)
_ON_WORDS = re.compile(r"^\s*(applied|modified|changed|installed|enabled|custom)\b|\bis (?:already )?applied\b", re.I)
_OFF_WORDS = re.compile(r"^\s*(original|restored|default|not applied|not installed|ready|ark not found)\b", re.I)


def _find_in_layout(layout: QLayout, widget: QWidget):
    for i in range(layout.count()):
        item = layout.itemAt(i)
        if item is None:
            continue
        if item.widget() is widget:
            return layout, i
        child = item.layout()
        if child is not None:
            found = _find_in_layout(child, widget)
            if found:
                return found
    return None


class _Keep(QObject):
    """Keeps a converted button hidden even if the page's own code calls show()/setVisible(True)."""

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show:
            QTimer.singleShot(0, obj.hide)
        return False


class _Watch(QObject):
    def __init__(self, adapter):
        super().__init__(adapter.owner)
        self.adapter = adapter
        self._pending = False

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Show and isinstance(obj, QAbstractButton) \
                and not obj.property("nx_converted"):
            text = obj.text()
            if text and (APPLY_RE.match(text) or RESTORE_RE.match(text)) and not self._pending:
                self._pending = True
                QTimer.singleShot(0, self._run)
        return False

    def _run(self):
        self._pending = False
        try:
            self.adapter.tick()
        except RuntimeError:
            pass


class ModSwitch(QWidget):
    """Optional caption plus a switch that drives an (Apply, Restore) button pair."""

    def __init__(self, apply_btn, restore_btn, caption, switch_cls, parent=None):
        super().__init__(parent)
        self._apply = apply_btn
        self._restore = restore_btn
        self._syncing = False
        self._user_on = False
        self._keep = _Keep(self)
        for b in (apply_btn, restore_btn):
            b.installEventFilter(self._keep)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)
        if caption:
            label = QLabel(caption)
            label.setStyleSheet("background: transparent;")
            row.addWidget(label)
        self.state_label = QLabel("")
        self.state_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.state_label.setMinimumWidth(110)
        row.addWidget(self.state_label)
        self.switch = switch_cls(False)
        self.switch.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.switch.setToolTip("On = modded. Off = restores the default.")
        self.switch.toggled.connect(self._toggled)
        row.addWidget(self.switch)
        self.sync()

    def _state_from_siblings(self):
        parent = self._apply.parentWidget()
        if parent is None:
            return None
        for label in parent.findChildren(QLabel):
            if label.parentWidget() is not parent:
                continue
            text = label.text()
            if _OFF_WORDS.match(text):
                return False
            if _ON_WORDS.match(text):
                return True
        return None

    def _is_changed(self):
        """True when the files differ from the original and Nexora has no restore for it."""
        parent = self._apply.parentWidget()
        if parent is None:
            return False
        for label in parent.findChildren(QLabel):
            if _CHANGED_WORDS.search(label.text() or ""):
                return True
        return False

    def sync(self):
        try:
            for b in (self._apply, self._restore):
                if b.isVisibleTo(b.window()) or not b.isHidden():
                    b.hide()
            enabled = self._apply.isEnabled() or self._restore.isEnabled()
            self._changed = (not enabled) and self._is_changed()
            tip = ("These game files differ from the original and Nexora has no backup of them. "
                   "Verify ARK's files in Steam (Properties > Installed Files > Verify integrity) "
                   "to get the originals back. Nexora stays locked until then.")
            self.state_label.setToolTip(tip if self._changed else "")
            self.switch.setToolTip(tip if self._changed else "On = modded. Off = restores the default.")
            state = self._state_from_siblings()
            if state is None and re.match(r"^\s*Reset", self._restore.text() or "", re.I):
                state = self._user_on      # Reset buttons are always enabled, so remember the switch
            # Ancestor locking prevents clicks, but must not erase the actual file state.
            parent = self._restore.parentWidget()
            on = self._restore.isEnabledTo(parent) if state is None else state
        except RuntimeError:        # the buttons were deleted (page rebuilt)
            return False
        self._syncing = True
        self.switch.setEnabled(enabled)
        self.switch.setChecked(bool(on))
        self.switch._anim.stop()
        self.switch._set_pos(1.0 if on else 0.0)
        self._syncing = False
        self._paint_state(bool(on))
        return True

    def _paint_state(self, on=None):
        if on is None:
            on = self.switch.isChecked()
        try:
            locked = bool(self.switch.isVisible() and not self.switch.isEnabled()
                          and getattr(self.window(), "_game_lock", None) is not None
                          and self.window()._game_lock.running)
        except Exception:
            locked = False
        if getattr(self, "_changed", False) and not locked:
            self.state_label.setText(_t("switch_restore", "Restore original"))
            self.state_label.setStyleSheet(
                "background: transparent; color: #ff5a5a; font-weight: 700; font-size: 11px;")
            return
        if locked:
            state = _t("switch_on", "On") if on else _t("switch_off", "Off")
            colour = "#4ade80" if on else "#ff5a5a"
            self.state_label.setText(
                f'<span style="color:{colour}">{state}</span> · ' + _t("switch_close_ark", "Close ARK!"))
            self.state_label.setStyleSheet(
                "background: transparent; color: #e0b050; font-weight: 700; font-size: 11px;")
            return
        if on:
            self.state_label.setText(_t("switch_on", "On"))
            self.state_label.setStyleSheet(
                "background: transparent; color: #4ade80; font-weight: 700; font-size: 11px;")
        else:
            self.state_label.setText(_t("switch_off", "Off"))
            self.state_label.setStyleSheet(
                "background: transparent; color: #ff5a5a; font-weight: 700; font-size: 11px;")

    def _toggled(self, on):
        if self._syncing:
            return
        self._user_on = bool(on)
        self._paint_state(bool(on))
        try:
            button = self._apply if on else self._restore
            if button.isEnabled():
                button.click()
        except RuntimeError:
            return
        QTimer.singleShot(350, self.sync)
        QTimer.singleShot(1500, self.sync)


class SwitchAdapter:
    """Scans the visible page and swaps Apply/Restore pairs for switches."""

    def __init__(self, owner, switch_cls):
        self.owner = owner
        self.switch_cls = switch_cls
        self._switches: list[ModSwitch] = []
        self._timer = QTimer(owner)
        self._timer.setInterval(400)
        self._timer.timeout.connect(self.tick)
        self._timer.start()
        # Convert buttons the moment they are shown, so the old Apply/Restore pair never flashes.
        from PyQt6.QtWidgets import QApplication
        self._watch = _Watch(self)
        QApplication.instance().installEventFilter(self._watch)

    def tick(self):
        pages = getattr(self.owner, "pages", None)
        page = pages.currentWidget() if pages is not None else None
        if page is None:
            return
        self.convert(page)
        alive = []
        for sw in self._switches:
            if sw.sync():
                alive.append(sw)
        self._switches = alive

    def convert(self, page: QWidget):
        # Colour editors need repeatable Apply actions after each new selection.
        # Their Restore buttons are explicit actions rather than toggle states.
        content = page.widget() if isinstance(page, QScrollArea) else page
        if content is not None and (content.property("nx_keep_colour_buttons")
                                    or content.property("nx_keep_action_buttons")):
            return
        groups: dict[QWidget, list] = {}
        for button in page.findChildren(QAbstractButton):
            if button.property("nx_converted") or button.isHidden():
                continue
            text = button.text()
            if not text or SKIP_RE.search(text):
                continue
            if APPLY_RE.match(text) or RESTORE_RE.match(text):
                parent = button.parentWidget()
                if parent is not None:
                    groups.setdefault(parent, []).append(button)
        for parent, buttons in groups.items():
            applies = [b for b in buttons if APPLY_RE.match(b.text())]
            restores = [b for b in buttons if RESTORE_RE.match(b.text())]
            for apply_btn, restore_btn in zip(applies, restores):
                self._swap(apply_btn, restore_btn)

    def _swap(self, apply_btn, restore_btn):
        parent = apply_btn.parentWidget()
        layout = parent.layout() if parent is not None else None
        found = _find_in_layout(layout, apply_btn) if layout is not None else None
        if found is None:
            return
        host, index = found
        caption = ""
        sw = ModSwitch(apply_btn, restore_btn, caption, self.switch_cls)
        if isinstance(host, QGridLayout):
            r, c, rs, cs = host.getItemPosition(index)
            host.addWidget(sw, r, c, rs, cs, Qt.AlignmentFlag.AlignVCenter)
        elif isinstance(host, QBoxLayout):
            host.insertWidget(index, sw, 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            return
        for button in (apply_btn, restore_btn):
            button.setProperty("nx_converted", True)
            button.hide()
        self._switches.append(sw)


# Lock file-changing actions, never the page, its preview or its scroll area.
# Commands (page 55) deliberately remain available while ARK is running.
FILE_PAGES = (2, 73, 25, 70, 51, 71, 28, 3, 4, 5, 8, 29, 6, 40, 20, 67,
              33, 34, 7, 30, 54, 56, 57, 59, 58, 60, 61, 62, 63, 64, 65, 66, 32, 72)
LOCK_NOTE = "ARK is open. Close ARK to change game files."


class GameLock(QObject):
    """Keep browsing usable while preventing changes to running ARK's files."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self._updating = False
        self._running = False
        self._locked: dict = {}          # widget -> enabled state before the lock
        self._notes: dict = {}           # page -> banner label
        self._poll = QTimer(owner)
        self._poll.setInterval(1000)
        self._poll.timeout.connect(self._check)
        self._poll.start()
        self._check()

    def _check(self):
        try:
            from . import ark
            running = bool(ark.ark_running_processes())
        except Exception:
            running = self._running
        self._running = running
        self.apply()

    @staticmethod
    def _targets(page):
        # A converted switch keeps its hidden source buttons enabled so its
        # On/Off display continues to reflect the real file state.
        converted = page.findChildren(ModSwitch)
        sources = {button for switch in converted for button in (switch._apply, switch._restore)}
        out = list(converted)
        for button in page.findChildren(QAbstractButton):
            if button in sources or any(switch.isAncestorOf(button) for switch in converted):
                continue
            override = button.property('requiresClosedArk')
            if override is False:
                continue
            text = button.text() or ''
            # Restores editable command text, without changing ARK's files.
            if text.strip().casefold() == 'restore my command list':
                continue
            mutation = bool(re.match(r'^\s*(apply\b|applied\b|restore\b|reset\s+all\b|download\s*&\s*install\b|install\b|remove\s+paints\b)', text, re.I))
            if override is True or mutation or type(button).__name__ == 'Switch':
                out.append(button)
        return out

    def eventFilter(self, widget, event):
        # Page refresh timers may enable their actions again. Re-lock the
        # action immediately, without touching any of its surrounding UI.
        if event.type() == QEvent.Type.EnabledChange and not self._updating and widget in self._locked:
            if widget.isEnabled():
                self._locked[widget] = True
                self._updating = True
                try:
                    widget.setEnabled(False)
                finally:
                    self._updating = False
        return False

    def apply(self):
        pages = getattr(self.owner, "pages", None)
        if pages is None:
            return
        for index in (*FILE_PAGES, *range(74, pages.count())):
            try:
                page = pages.widget(index)
            except Exception:
                page = None
            if page is None:
                continue
            if self._running:
                self._lock(page)
            else:
                self._unlock(page)
        # Persistent Apply/Restore buttons live outside the page itself.
        for button in self.owner.findChildren(QAbstractButton):
            source = button.property('sourceControl')
            if source is None:
                continue
            try:
                needs_lock = any(self._belongs(source, pages.widget(i))
                                 for i in (*FILE_PAGES, *range(74, pages.count())))
                if self._running and needs_lock:
                    self._lock_widget(button)
                elif button in self._locked:
                    self._unlock_widget(button)
            except RuntimeError:
                continue

    def _lock_widget(self, widget):
        if widget not in self._locked:
            self._locked[widget] = widget.isEnabled()
            widget.installEventFilter(self)
        self._updating = True
        try:
            widget.setEnabled(False)
        finally:
            self._updating = False

    def _unlock_widget(self, widget):
        enabled = self._locked.pop(widget)
        try:
            widget.removeEventFilter(self)
            widget.setEnabled(enabled)
        except RuntimeError:
            # A rebuilt colour page can delete a button while ARK is running.
            pass

    def _lock(self, page):
        for w in self._targets(page):
            self._lock_widget(w)
        note = self._notes.get(page)
        if note is None:
            layout = page.layout()
            if isinstance(layout, QBoxLayout):
                note = QLabel(LOCK_NOTE)
                note.setStyleSheet("background: transparent; color: #e0b050; font-weight: 600; "
                                   "font-size: 12px; padding: 6px 2px;")
                layout.insertWidget(0, note)
                self._notes[page] = note
        if note is not None:
            note.show()

    def _unlock(self, page):
        note = self._notes.get(page)
        if note is not None:
            note.hide()
        for w in list(self._locked):
            try:
                if w.parentWidget() is page or (w.parentWidget() is not None and w.parentWidget().parentWidget() is not None
                                                and w.window() is page.window() and self._belongs(w, page)):
                    self._unlock_widget(w)
            except RuntimeError:
                self._locked.pop(w, None)

    @staticmethod
    def _belongs(widget, page):
        p = widget
        while p is not None:
            if p is page:
                return True
            p = p.parentWidget()
        return False

    @property
    def running(self):
        return self._running

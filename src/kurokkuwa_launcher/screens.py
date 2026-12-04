"""The launcher's lists (recents, hidden apps, gamepad setup) as toolkit layers. They hold no logic of their own."""
from __future__ import annotations

from collections.abc import Callable

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.layers import CLOSE, ActionListLayer
from kurokkuwa_ui.views import MenuRow

from .desktop import AppEntry
from .home import HomeState
from .pad_editor import PadEditor
from .running import Running


def recents_layer(running: Running, on_resume: Callable[[object], None], shown: Callable[[], list]) -> ActionListLayer:
    """Apps kept in the background; Enter resumes, Tab closes, the last row closes all."""
    def rows() -> list[MenuRow]:
        out = []
        entries = shown()
        for e in entries:
            sub = tr("closing…") if e.closing else (tr("terminal") if e.title == "launcher:" + e.name else e.title or tr("opening…"))
            out.append(MenuRow(e.name, sub))
        if entries:
            out.append(MenuRow(tr("Close all")))
        return out

    def on_action(action: str, cursor: int) -> str | None:
        entries = shown()
        n = len(entries)
        if action in ("nav.cancel", "recents.back"):
            return CLOSE
        if action == "recents.resume" and n:
            if cursor < n:
                on_resume(entries[cursor])
            else:
                for e in list(entries):
                    running.close(e)
        elif action == "recents.close" and cursor < n:
            running.close(entries[cursor])
        return None

    return ActionListLayer(tr("Recent apps"), "recents", rows, on_action)


def hidden_layer(home: HomeState, on_open: Callable[[AppEntry], None]) -> ActionListLayer:
    """Apps hidden by default, by the user or because their command is missing; Enter opens, Tab restores."""
    def rows() -> list[MenuRow]:
        return [MenuRow(a.name, home.state.hide_reason(a.name, home.default_hidden)) for a in home.hidden_apps]

    def on_action(action: str, cursor: int) -> str | None:
        if action == "nav.cancel":
            return CLOSE
        if not home.hidden_apps:
            return CLOSE
        cursor = min(cursor, len(home.hidden_apps) - 1)
        if action == "hidden.open":
            on_open(home.hidden_apps[cursor])
            return CLOSE
        if action == "hidden.restore":
            home.set_hidden(home.hidden_apps[cursor].name, False)
            return None if home.hidden_apps else CLOSE
        return None

    return ActionListLayer(tr("Hidden apps"), "hidden", rows, on_action)


def pad_layer(editor: PadEditor) -> ActionListLayer:
    """Gamepad profiles: the editor's rows, or its list of presets while one is being picked."""
    saved = {"cursor": 0}
    box: dict[str, ActionListLayer] = {}

    def rows() -> list[MenuRow]:
        layer = box["layer"]
        if editor.mode == "pick":
            return [MenuRow(text, checked=current) for text, _, current in editor.choices()]
        if editor.mode == "browse":  # while capturing, the editor keeps the row being edited
            editor.cursor = min(layer.cursor, len(editor.rows()) - 1)
        return [MenuRow(r.label, r.value) for r in editor.rows()]

    def on_action(action: str, cursor: int) -> str | None:
        layer = box["layer"]
        if action == "nav.cancel":
            was = editor.mode
            if editor.cancel():
                return CLOSE
            if was == "pick":
                layer.cursor = saved["cursor"]
            return None
        if action == "pad.edit":
            if editor.mode == "browse":
                editor.cursor = cursor
                editor.activate()
                if editor.mode == "pick":
                    saved["cursor"], layer.cursor = cursor, editor.pick
            elif editor.mode == "pick":
                editor.pick = cursor
                editor.activate()
                if editor.mode in ("browse", "capture"):
                    layer.cursor = saved["cursor"]
        elif action in ("nav.left", "nav.right") and editor.mode == "browse":
            editor.cursor = cursor
            editor.change(-1 if action == "nav.left" else 1)
        elif action == "pad.clear" and editor.mode == "browse":
            editor.cursor = cursor
            editor.clear()
        return None

    def banner() -> str:
        if editor.mode == "type":
            return editor.message or tr("Type the command, then Enter  ·  Esc cancels")
        if editor.mode == "capture":
            return tr("Press the new key (a modifier alone works too)  ·  Esc cancels")
        return editor.message

    layer = ActionListLayer(tr("Gamepad"), "pad", rows, on_action, banner, raw=(lambda: editor.wants_raw_keys, editor.raw_chord),
                            menu=lambda: [(tr("Gamepad"), ["pad.edit", "pad.clear"] if editor.mode == "browse" else [])])
    box["layer"] = layer
    return layer

"""The stack of modal layers every app keeps: what the user sees on top, which shortcuts apply, how a layer closes.

A layer is any object with `context` (str, which shortcuts apply while it is open), `handle(action) -> "close" | None` and
`draw(painter)`. It may also have, all optional:
  wants_raw_keys / raw_chord(chord)  the layer reads keys itself (the shortcut editor while capturing)
  accepts_text / type_text(text)     the layer edits text (typed characters reach it)
  closed                             set by the layer when it ends itself (a dialog answered by a raw key)
  after_close()                      run once the layer is gone, so its action reaches the layer below
  menu_sections()                    [(title, action ids)] the Actions menu offers while it is on top, those possible now;
                                     without it the menu button does nothing there
  live                               the layer animates: keep redrawing
  unavailable_actions                actions of its context that the help does not list over it

`LayerStack` is a `list` (apps and tests index it, append to it), plus the behaviour the apps used to copy each.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

CLOSE = "close"


class LayerStack(list):
    @property
    def top(self) -> Any | None:
        return self[-1] if self else None

    def context(self, default: str) -> str:
        """The shortcut context of the layer on top, or `default` (the screen below) when there is none."""
        return self.top.context if self else default

    def push(self, layer: Any) -> Any:
        self.append(layer)
        return layer

    # --- what the top layer asks for
    def wants_raw_keys(self) -> bool:
        return bool(self) and bool(getattr(self.top, "wants_raw_keys", False))

    def raw_chord(self, chord: str) -> None:
        self.top.raw_chord(chord)

    def accepts_text(self) -> bool:
        return bool(self) and bool(getattr(self.top, "accepts_text", False))

    def type_text(self, text: str) -> None:
        self.top.type_text(text)

    def is_live(self) -> bool:
        return bool(self) and bool(getattr(self.top, "live", False))

    # --- closing
    def dispatch(self, action: str, on_closed: Callable[[Any], None] | None = None) -> bool:
        """Give `action` to the layer on top. When it answers `close` (or marks itself closed) it is removed and its
        `after_close` runs. Layers below that closed themselves meanwhile go too. False when there is no layer."""
        top = self.top
        if top is None:
            return False
        if top.handle(action) == CLOSE or getattr(top, "closed", False):
            self._close(top, on_closed)
        self.reap(on_closed)
        return True

    def reap(self, on_closed: Callable[[Any], None] | None = None) -> bool:
        """Remove the layers that ended themselves and run their follow-up. True when at least one went."""
        gone = [layer for layer in self if getattr(layer, "closed", False)]
        for layer in gone:
            self._close(layer, on_closed)
        return bool(gone)

    def _close(self, layer: Any, on_closed: Callable[[Any], None] | None) -> None:
        if layer in self:
            self.remove(layer)
        if on_closed is not None:
            on_closed(layer)
        after = getattr(layer, "after_close", None)
        if after:
            after()

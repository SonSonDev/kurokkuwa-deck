"""The passphrase dialog: a text input that never shows what is typed."""
from __future__ import annotations

import pygame

from kurokkuwa_core.i18n import tr
from kurokkuwa_ui.dialogs import TextInputLayer
from kurokkuwa_ui.layers import _dialog_frame
from kurokkuwa_ui.painter import Painter


class SecretInputLayer(TextInputLayer):
    """Same editing as `TextInputLayer`, drawn as stars (the field keeps the real text)."""

    def draw(self, p: Painter) -> None:
        skin, m = p.skin, p.m
        content, row_h = _dialog_frame(p, self.title, 3)
        skin.paint_banner(p, pygame.Rect(content.x, content.y, content.w, row_h), self.prompt, False)
        box = pygame.Rect(content.x, content.y + row_h, content.w, round(row_h * 1.25))
        sel = self.field.selection
        skin.paint_text_field(p, box, "*" * len(self.field.value), self.field.cursor, sel, bool(self.error))
        if self.error:
            p.text(self.error, "small", skin.palette.danger, (content.x + m.px(skin.margin_u), box.bottom + m.px(5)), max_w=content.w)
        else:
            skin.paint_banner(p, pygame.Rect(content.x, box.bottom, content.w, row_h), self.hint or tr("Enter confirms, Esc cancels"), False)

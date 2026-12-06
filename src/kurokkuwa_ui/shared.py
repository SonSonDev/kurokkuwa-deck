"""What the apps built on the Kurokkuwa toolbox may use from `kurokkuwa_ui`. Everything else in the package is internal.

A name leaves this list only with the apps that use it updated (`tests/test_shared.py` guards the list)."""
from __future__ import annotations

from .actionmenu import actions_menu, place_in_groups
from .dialogs import TextInputLayer, choice_layer
from .display import detect_ppi, open_window
from .framerate import frame_rate
from .input import held_modifiers
from .itemview import NO_FLAG, columns_for_width, draw_pane_items, pane_viewport
from .layers import CLOSE, ActionListLayer, MenuItem, MenuLayer, _dialog_frame as dialog_frame
from .layerstack import LayerStack
from .metrics import Metrics, Viewport, scroll_to
from .painter import Painter
from .panes import PaneSpec, plan as plan_panes, split_widths
from .shell import AppShell
from .skin import Skin
from .typeahead import TypeAheadLayer, TypeAheadModel
from .trackball_input import TrackballInput, trackball_test_layer
from .views import ChartSeries, ChartView, ChipsView, Columns, FooterView, HeaderView, MenuRow, PreviewView, RowView, StatView
from . import skins  # importing registers the built-in skins and the user's JSON ones

__all__ = [
    "ActionListLayer",
    "AppShell",
    "CLOSE",
    "ChartSeries",
    "ChartView",
    "ChipsView",
    "Columns",
    "FooterView",
    "HeaderView",
    "LayerStack",
    "MenuItem",
    "MenuLayer",
    "MenuRow",
    "Metrics",
    "NO_FLAG",
    "Painter",
    "PaneSpec",
    "PreviewView",
    "RowView",
    "Skin",
    "StatView",
    "TextInputLayer",
    "TrackballInput",
    "TypeAheadLayer",
    "TypeAheadModel",
    "Viewport",
    "actions_menu",
    "choice_layer",
    "columns_for_width",
    "detect_ppi",
    "dialog_frame",
    "draw_pane_items",
    "frame_rate",
    "held_modifiers",
    "open_window",
    "pane_viewport",
    "place_in_groups",
    "plan_panes",
    "scroll_to",
    "skins",
    "split_widths",
    "trackball_test_layer",
]

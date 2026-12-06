"""What a screen tells a skin to draw. Plain data: screens build these, skins turn them into pixels."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class HeaderView:
    app: str                  # "Files"
    trail: str                # right side of the top strip: "14:27 · 82 %"
    crumbs: tuple[str, ...]   # where we are: ("~", "Images", "Holidays"), the last one is the current place
    meta: str                 # one line of facts: "9 items · 2 selected · sort: name ↑"
    highlight: bool = False   # something is selected: the skin may emphasise `meta`


@dataclass(frozen=True)
class FooterView:
    hint_key: str             # the key that lists every shortcut, as shown: "?"
    hint_label: str           # "shortcuts"
    status: str               # right side: sort, size of the selection…
    toast: str = ""           # temporary message, replaces `status`


@dataclass(frozen=True)
class Columns:
    """Which columns a row shows at the current window size (decided by size class, not by the skin)."""
    size: bool = True
    date: bool = True
    kind: bool = True
    compact: bool = False     # two-line rows: name, then details
    marking: bool = False     # something is selected: every row shows whether it is (a badge on its icon, else a mark column)
    icons: bool = False       # the rows carry an icon: the first column grows to hold it


@dataclass(frozen=True)
class RowView:
    index: int                # position in the list, 0-based
    name: str                 # complete name
    stem: str                 # name without its extension
    ext: str                  # ".jpg" or ""
    kind: str                 # "dir", "image", "video", … : what to call it in a column
    is_dir: bool
    size: str                 # "3.4 MB", "" for a folder
    date: str
    meta: str                 # details for compact rows: "3.4 MB · 2026-08-12"
    focused: bool = False
    selected: bool = False
    cut: bool = False         # waiting in the clipboard to be moved: shown dimmed
    icon_id: str = ""         # which icon to draw (kurokkuwa_core.file_icons ids); "" : none
    link: bool = False        # a symbolic link: its icon wears a small arrow
    hidden: bool = False      # a name starting with a dot: its icon is faded
    flag: str = ""            # a country code ("jp") drawn as a small flag at the end of the row; a code with no flag ("he"): a label;
                              # "-": nothing drawn but the room kept, so the columns of a list stay aligned when only some rows have one


@dataclass(frozen=True)
class MenuRow:
    label: str
    hint: str = ""
    checked: bool | None = None  # None: no check mark
    focused: bool = False
    mark: str = "tick"           # how `checked` is drawn: "tick" (a tick, no box), "box" (a box with a tick: a state that changes the
                                 # data), "sign" (a box with a plus, or a minus when `excluded`: a criterion of a search)
    excluded: bool = False       # with mark "sign": the criterion is excluded
    dim: bool = False            # a row that leads nowhere (a choice that would find nothing): its text is faded


@dataclass(frozen=True)
class ChipsView:
    """A strip of chips (the namespaces of a tag list), one of them active; Left and Right move the active one."""
    labels: tuple[str, ...]
    active: int = 0
    slots: tuple[int | None, ...] = ()   # the palette slot of each chip's namespace (Skin.tag_colour); () or None: the accent


@dataclass(frozen=True)
class HelpRow:
    kind: str                 # "header" (group title) or "action"
    label: str
    keys: str = ""            # already formatted: "Ctrl+C   ·   Ins"
    customized: bool = False
    focused: bool = False


@dataclass(frozen=True)
class HomeHeaderView:
    app: str                  # "Kurokkuwa · Home"
    title: str                # "Applications"
    clock: str                # "14:27"
    date: str                 # "Sat 28 Nov"
    status: str               # "83 %  ·  2 running"
    running: tuple[str, ...] = ()  # names of the apps kept in the background


@dataclass(frozen=True)
class AppView:
    index: int
    name: str
    icon: object | None       # a Surface (any size, the skin scales it) or None
    special: str = ""         # "quit" or "hidden" for the launcher's own entries
    running: bool = False     # kept in the background
    starting: bool = False    # launched, window not shown yet
    spin: float = 0.0         # degrees, for the loading indicator
    focused: bool = False
    moving: bool = False      # the icon is being moved (custom order)


@dataclass(frozen=True)
class HomeLayout:
    """Cells of the home grid, decided by the skin from the window size."""
    cols: int
    rows: int                 # rows visible at once
    x: int
    y: int
    cell_w: int
    cell_h: int

    def cell(self, row: int, col: int) -> tuple[int, int, int, int]:
        """(x, y, w, h) of the cell at visible row `row`, column `col`."""
        return self.x + col * self.cell_w, self.y + row * self.cell_h, self.cell_w, self.cell_h


@dataclass(frozen=True)
class ChartSeries:
    label: str
    points: tuple[tuple[float, float], ...]   # (x, y) already thinned to the screen's resolution
    slot: int = 0                              # which of the skin's series colours
    unit: str = ""


@dataclass(frozen=True)
class ChartView:
    title: str
    series: tuple[ChartSeries, ...]
    x_range: tuple[float, float]
    y_range: tuple[float, float]
    x_ticks: tuple[tuple[float, str], ...] = ()    # (position, label)
    y_ticks: tuple[tuple[float, str], ...] = ()
    cursor_x: float | None = None                  # vertical cursor, in x units
    readout: tuple[str, ...] = ()                  # lines shown next to the cursor ("3 912 mV", "15:26:01")
    markers: tuple[tuple[float, str], ...] = ()    # labelled vertical lines (an event)
    references: tuple[tuple[float, str], ...] = () # labelled horizontal lines (a limit)
    empty_text: str = "No data"


@dataclass(frozen=True)
class StatView:
    label: str          # "Battery"
    value: str          # "3.91"
    unit: str = ""      # "V"
    sub: str = ""       # secondary line: "75 %  ·  charging"
    level: str = ""     # "", "warn" or "alert": colours the value
    focused: bool = False


@dataclass(frozen=True)
class PreviewView:
    """What the preview pane shows for the item under the cursor. Plain data; the skin decides how it looks."""
    kind: str                       # "empty", "loading", "text", "image", "folder", "info", "error"
    title: str = ""                 # the item's name
    subtitle: str = ""              # "3.4 MB  ·  2026-08-12" or the dimensions of a picture
    info: tuple = ()                # ((label, value), …): facts
    text: tuple = ()                # lines of text, or the names inside a folder
    image: object | None = None     # a Surface (any size, the skin scales it)
    note: str = ""                  # "Showing the first 60 lines", an error message…
    title_lines: int = 1            # the title may use this many lines (1: one line, shortened in the middle)
    text_lines: int = 1             # each line of `text` may use this many lines (tags, a description)
    subtitle_lines: int = 1         # the subtitle may use this many lines
    text_all: bool = False          # `text` is shown whole or not at all (when it does not fit, `text_hint` stands in)
    text_tail: str = ""             # a last line under `text`, always kept ("+ 12 more tags · press T")
    text_hint: str = ""             # a short line shown instead of `text` when it is hidden ("12 tags · press T")
    icon_id: str = ""               # the icon drawn before the title ("" : none)
    fill: bool = False              # the picture takes the free room; facts and text sit at the bottom of the pane

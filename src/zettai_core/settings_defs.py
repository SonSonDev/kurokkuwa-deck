"""The settings shared by every Zettai app (stored in `~/.config/zettai/settings.json`).

Conventions are in settings_schema.py and docs/SETTINGS.md. Each setting says what it does and when to change it; the
defaults are the choice I would make blind, the other options exist because the feel cannot be judged without the device.
"""
from .i18n import N_
from .settings_schema import REGISTRY, Choice as C, Group, Setting as S

REGISTRY.group(Group("trackball", N_("Trackball"),
                     N_("The ball can move the focus, scroll or turn pages in lists and grids of the Zettai apps."), order=10))

_T = "trackball."
REGISTRY.add(S(_T + "enabled", "toggle", N_("Use the trackball"),
               N_("Lets the ball drive lists and grids in the Zettai apps; other programs are not affected."), True))
REGISTRY.add(S(_T + "activation", "choice", N_("Active"),
               N_("Always, or only while a key is held: holding a key prevents accidental moves."), "always", (
                   C("always", N_("Always"), N_("The ball always acts.")),
                   C("shift", N_("While Shift is held"), N_("Hold Shift and roll the ball.")),
                   C("ctrl", N_("While Ctrl is held"), N_("Hold Ctrl and roll the ball.")),
                   C("alt", N_("While Alt is held"), N_("Hold Alt and roll the ball.")))))
REGISTRY.add(S(_T + "vertical", "choice", N_("Rolling up and down"),
               N_("What vertical rolling does in a list or grid."), "focus", (
                   C("focus", N_("Move the focus"), N_("Like the arrow keys: one step moves the selection one item.")),
                   C("scroll", N_("Scroll the view"), N_("Like a mouse wheel: the view scrolls, the selection follows.")),
                   C("page", N_("Turn pages"), N_("Each step moves by a whole page: fast for very long lists.")),
                   C("off", N_("Nothing"), N_("Vertical rolling is ignored.")))))
REGISTRY.add(S(_T + "horizontal", "choice", N_("Rolling left and right"),
               N_("What horizontal rolling does; in a list, left and right go to the parent folder and into folders."), "off", (
                   C("off", N_("Nothing"), N_("Horizontal rolling is ignored: safest in lists.")),
                   C("focus", N_("Move the focus"), N_("Like the Left and Right keys: useful in grids.")))))
REGISTRY.add(S(_T + "sensitivity", "choice", N_("Sensitivity"),
               N_("How far the ball must roll for one step; the test screen shows what each level feels like."), "medium", (
                   C("very_low", N_("Very low"), N_("A long roll for each step.")),
                   C("low", N_("Low"), N_("A rather long roll for each step.")),
                   C("medium", N_("Medium"), N_("A balanced start.")),
                   C("high", N_("High"), N_("A short roll for each step.")),
                   C("very_high", N_("Very high"), N_("A tiny roll for each step: easy to overshoot.")))))
REGISTRY.add(S(_T + "acceleration", "choice", N_("Speed boost"),
               N_("Rolling faster makes bigger jumps, so slow rolling stays precise and fast rolling covers distance."), "mild", (
                   C("off", N_("None"), N_("Every roll counts the same, whatever its speed.")),
                   C("mild", N_("Mild"), N_("A fast flick moves up to two or three times further.")),
                   C("strong", N_("Strong"), N_("A fast flick moves much further: good for long lists.")))))
REGISTRY.add(S(_T + "invert", "toggle", N_("Reverse the direction"),
               N_("Roll up to move down, like dragging a page on a touchscreen."), False))
REGISTRY.add(S(_T + "axis_lock", "toggle", N_("Follow one direction at a time"),
               N_("During one roll only the main direction counts, so a slightly diagonal roll stays straight."), True))
REGISTRY.add(S(_T + "test", "action", N_("Test the trackball…"),
               N_("Shows what the ball reports and which steps it produces, to tune the settings above."), action="trackball.test"))
REGISTRY.add(S(_T + "dead_zone", "number", N_("Dead zone"),
               N_("Movement ignored at the start of a roll, so a light touch or a bump does nothing."), 6, minimum=0, maximum=40,
               step=2, unit=N_("counts"), advanced=True))
REGISTRY.add(S(_T + "typing_guard", "number", N_("Pause after typing"),
               N_("The ball is ignored for this long after a key press, in case a thumb brushes it while typing."), 300, minimum=0,
               maximum=1000, step=50, unit=N_("ms"), advanced=True))
REGISTRY.add(S(_T + "idle_reset", "number", N_("End of a roll"),
               N_("A pause this long ends a roll: the dead zone and the direction lock start again."), 250, minimum=100,
               maximum=1000, step=50, unit=N_("ms"), advanced=True))

REGISTRY.group(Group("files", N_("Files"), N_("How the explorer copies, moves and deletes, and what it asks first."), order=20))

_F = "files."
REGISTRY.add(S(_F + "confirm_trash", "choice", N_("Ask before the trash"),
               N_("Moving to the trash can be undone from the trash, so asking is optional."), "always", (
                   C("always", N_("Always"), N_("A question before every move to the trash.")),
                   C("several", N_("Only for several items"), N_("No question for one item, one for a selection.")),
                   C("never", N_("Never"), N_("Straight to the trash; deleting for good is still always asked.")))))
REGISTRY.add(S(_F + "on_conflict", "choice", N_("When a name is taken"),
               N_("What a copy or move does when the destination already has an item with that name."), "ask", (
                   C("ask", N_("Ask each time"), N_("A dialog shows both items and lets you choose.")),
                   C("keep_both", N_("Keep both"), N_("The new item gets a free name such as “photo (1).jpg”.")),
                   C("skip", N_("Skip"), N_("The existing item is left alone and the new one is not copied.")))))
REGISTRY.add(S(_F + "progress", "choice", N_("Show the progress"),
               N_("When the progress window appears; a short operation then ends with a message only."), "when_slow", (
                   C("always", N_("Always"), N_("The progress window opens for every operation.")),
                   C("when_slow", N_("Only when it takes time"), N_("It appears after about a second, so quick work stays quiet.")),
                   C("never", N_("Never"), N_("Only a message at the end; Esc cannot cancel.")))))
REGISTRY.add(S(_F + "verify", "choice", N_("Check moves between disks"),
               N_("Before the original is removed, the copy is compared with it; a full check reads both files again."), "size", (
                   C("size", N_("Size only"), N_("Fast: the copy must have the same size.")),
                   C("full", N_("Full comparison"), N_("Slow on an SD card: a checksum of both files.")))))

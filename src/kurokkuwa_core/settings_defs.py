"""The settings shared by every Kurokkuwa app (stored in `~/.config/kurokkuwa/settings.json`).

Conventions are in settings_schema.py and docs/SETTINGS.md. Each setting says what it does and when to change it; the
defaults are the choice I would make blind, the other options exist because the feel cannot be judged without the device.
"""
from .i18n import N_
from .settings_schema import REGISTRY, Choice as C, Group, Setting as S

REGISTRY.group(Group("general", N_("Interface"), N_("Settings shared by every Kurokkuwa app."), order=10, category="general"))
REGISTRY.add(S("general.language", "choice", N_("Language"),
               N_("The language of the Kurokkuwa apps; Automatic follows the system."), "auto", (
                   C("auto", N_("Automatic"), N_("The system's language when there is a translation, else English.")),
                   C("en", N_("English"), N_("Shown in English.")),
                   C("fr", N_("Français"), N_("Affiché en français."))), section=N_("Everywhere")))

REGISTRY.add(S("general.turn_side", "choice", N_("Top of a turned view"),
               N_("Where the top goes when a view is turned for the device held sideways (O in the comic reader)."), "left", (
                   C("left", N_("On the left"), N_("The left edge of the device is held upward.")),
                   C("right", N_("On the right"), N_("The right edge of the device is held upward."))), section=N_("Turned view")))

REGISTRY.add(S("general.turn_smooth", "toggle", N_("Smooth motion when turned"),
               N_("In the turned reading view, pages slide into place; off changes them at once."), True, section=N_("Turned view")))

REGISTRY.add(S("general.menu_side", "choice", N_("Side of the menus"),
               N_("Where the Actions menu and its lists slide in; the rest of the screen stays visible."), "right", (
                   C("right", N_("Right"), N_("The menus are on the right.")),
                   C("left", N_("Left"), N_("The menus are on the left."))), section=N_("Everywhere")))

REGISTRY.add(S("general.look", "action", N_("Appearance…"),
               N_("The theme and its colours, shared by every Kurokkuwa app."), action="app.look", section=N_("Everywhere")))
REGISTRY.add(S("general.size", "action", N_("Interface size…"),
               N_("How big text and controls are drawn; Ctrl with + and - changes it too."), action="app.size", section=N_("Everywhere")))
REGISTRY.add(S("general.shortcuts", "action", N_("Customize shortcuts…"),
               N_("Which keys do what in this app."), action="app.keymap", section=N_("Everywhere")))

REGISTRY.group(Group("trackball", N_("Trackball"),
                     N_("The ball can move the focus, scroll or turn pages in lists and grids of the Kurokkuwa apps."), order=10, category="controls"))

_Trackball = "trackball."
REGISTRY.add(S(_Trackball + "enabled", "toggle", N_("Use the trackball"),
               N_("Lets the ball drive lists and grids in the Kurokkuwa apps; other programs are not affected."), True, section=N_("Use")))
REGISTRY.add(S(_Trackball + "activation", "choice", N_("Active"),
               N_("Always, or only while a key is held: holding a key prevents accidental moves."), "always", (
                   C("always", N_("Always"), N_("The ball always acts.")),
                   C("shift", N_("While Shift is held"), N_("Hold Shift and roll the ball.")),
                   C("ctrl", N_("While Ctrl is held"), N_("Hold Ctrl and roll the ball.")),
                   C("alt", N_("While Alt is held"), N_("Hold Alt and roll the ball."))), section=N_("Use")))
REGISTRY.add(S(_Trackball + "vertical", "choice", N_("Rolling up and down"),
               N_("What vertical rolling does in a list or grid."), "focus", (
                   C("focus", N_("Move the focus"), N_("Like the arrow keys: one step moves the selection one item.")),
                   C("scroll", N_("Scroll the view"), N_("Like a mouse wheel: the view scrolls, the selection follows.")),
                   C("page", N_("Turn pages"), N_("Each step moves by a whole page: fast for very long lists.")),
                   C("off", N_("Nothing"), N_("Vertical rolling is ignored."))), section=N_("Direction")))
REGISTRY.add(S(_Trackball + "horizontal", "choice", N_("Rolling left and right"),
               N_("What horizontal rolling does; in a list, left and right go to the parent folder and into folders."), "off", (
                   C("off", N_("Nothing"), N_("Horizontal rolling is ignored: safest in lists.")),
                   C("focus", N_("Move the focus"), N_("Like the Left and Right keys: useful in grids."))), section=N_("Direction")))
REGISTRY.add(S(_Trackball + "invert", "toggle", N_("Reverse the direction"),
               N_("Roll up to move down, like dragging a page on a touchscreen."), False, section=N_("Direction")))
REGISTRY.add(S(_Trackball + "axis_lock", "toggle", N_("Follow one direction at a time"),
               N_("During one roll only the main direction counts, so a slightly diagonal roll stays straight."), True, section=N_("Direction")))
REGISTRY.add(S(_Trackball + "sensitivity", "choice", N_("Sensitivity"),
               N_("How far the ball must roll for one step; the test screen shows what each level feels like."), "medium", (
                   C("very_low", N_("Very low"), N_("A long roll for each step.")),
                   C("low", N_("Low"), N_("A rather long roll for each step.")),
                   C("medium", N_("Medium"), N_("A balanced start.")),
                   C("high", N_("High"), N_("A short roll for each step.")),
                   C("very_high", N_("Very high"), N_("A tiny roll for each step: easy to overshoot."))), section=N_("Feel")))
REGISTRY.add(S(_Trackball + "acceleration", "choice", N_("Speed boost"),
               N_("Rolling faster makes bigger jumps, so slow rolling stays precise and fast rolling covers distance."), "mild", (
                   C("off", N_("None"), N_("Every roll counts the same, whatever its speed.")),
                   C("mild", N_("Mild"), N_("A fast flick moves up to two or three times further.")),
                   C("strong", N_("Strong"), N_("A fast flick moves much further: good for long lists."))), section=N_("Feel")))
REGISTRY.add(S(_Trackball + "test", "action", N_("Test the trackball…"),
               N_("Shows what the ball reports and which steps it produces, to tune the settings above."), action="trackball.test", section=N_("Feel")))
REGISTRY.add(S(_Trackball + "dead_zone", "number", N_("Dead zone"),
               N_("Movement ignored at the start of a roll, so a light touch or a bump does nothing."), 6, minimum=0, maximum=40,
               step=2, unit=N_("counts"), advanced=True, section=N_("Feel")))
REGISTRY.add(S(_Trackball + "typing_guard", "number", N_("Pause after typing"),
               N_("The ball is ignored for this long after a key press, in case a thumb brushes it while typing."), 300, minimum=0,
               maximum=1000, step=50, unit=N_("ms"), advanced=True, section=N_("Feel")))
REGISTRY.add(S(_Trackball + "idle_reset", "number", N_("End of a roll"),
               N_("A pause this long ends a roll: the dead zone and the direction lock start again."), 250, minimum=100,
               maximum=1000, step=50, unit=N_("ms"), advanced=True, section=N_("Feel")))

REGISTRY.group(Group("explorer", N_("Browsing"),
                     N_("How Files lists, sorts, opens and previews files."), order=10, category="files"))

_Explorer = "explorer."
REGISTRY.add(S(_Explorer + "view", "choice", N_("Show files as"),
               N_("How the files of a folder are drawn; V switches in Files."), "list", (
                   C("list", N_("List"), N_("One row per item with its size and date.")),
                   C("grid", N_("Grid"), N_("Icons in rows, as many as the width allows."))), section=N_("Display")))
REGISTRY.add(S(_Explorer + "layout", "choice", N_("Panes"),
               N_("How many panes Files shows side by side; Auto chooses from the width of the window."), "auto", (
                   C("auto", N_("Automatic"), N_("One pane when narrow, two when wide, three when very wide.")),
                   C("single", N_("Single list"), N_("Just the folder, as on a small screen.")),
                   C("preview", N_("List and preview"), N_("The folder on the left, the selected item's preview on the right.")),
                   C("columns", N_("Three columns"), N_("Parent, current folder and preview: Left goes up, Right goes in.")),
                   C("dual", N_("Two lists"), N_("Two folders side by side; a key copies or moves to the other."))), section=N_("Display")))
REGISTRY.add(S(_Explorer + "proportions", "choice", N_("Pane widths"),
               N_("Which pane gets the most room when there are several."), "balanced", (
                   C("balanced", N_("Balanced"), N_("The list and the preview share the width fairly.")),
                   C("wide_list", N_("Wide list"), N_("More room for names, sizes and dates.")),
                   C("wide_preview", N_("Wide preview"), N_("More room for pictures and text."))), section=N_("Display")))
REGISTRY.add(S(_Explorer + "show_hidden", "toggle", N_("Show hidden files"),
               N_("Files whose name starts with a dot are listed; Ctrl+H switches in Files."), False, section=N_("Display")))
REGISTRY.add(S(_Explorer + "sort_key", "choice", N_("Sort by"),
               N_("What the files of a folder are ordered by."), "name", (
                   C("name", N_("Name"), N_("Alphabetical, numbers in their natural order: img2 before img10.")),
                   C("size", N_("Size"), N_("Smallest first.")),
                   C("date", N_("Date"), N_("Oldest first.")),
                   C("kind", N_("Type"), N_("Grouped by kind of file: pictures, videos, documents…"))), section=N_("Sorting")))
REGISTRY.add(S(_Explorer + "sort_reverse", "toggle", N_("Reverse the order"),
               N_("Turns the sort the other way round: largest or newest first, Z before A."), False, section=N_("Sorting")))
REGISTRY.add(S(_Explorer + "dirs_first", "toggle", N_("Folders first"),
               N_("Folders are listed before files, whatever the sort."), True, section=N_("Sorting")))
REGISTRY.add(S(_Explorer + "builtin_viewers", "toggle", N_("Use the built-in viewers"),
               N_("Files open in the built-in viewers and player; turn off to hand every file to the system's applications."), True, section=N_("Opening")))
REGISTRY.add(S(_Explorer + "archives", "choice", N_("Open archives"),
               N_("What Enter does on a zip, tar or 7z file."), "browse", (
                   C("browse", N_("Look inside"), N_("The archive opens like a read-only folder; Ctrl+E extracts it.")),
                   C("system", N_("Use another program"), N_("The system's application opens it, as for any file."))), section=N_("Opening")))
REGISTRY.add(S(_Explorer + "archive_limit", "number", N_("Largest archive unpacked"),
               N_("An archive that would unpack to more than this is refused, a protection against decompression bombs."), 4,
               minimum=2, maximum=64, step=2, unit=N_("GB"), advanced=True, section=N_("Opening")))
REGISTRY.add(S(_Explorer + "preview_images", "toggle", N_("Preview pictures"),
               N_("Shows a thumbnail of the selected picture; turn it off if scrolling feels slow with big photos."), True, section=N_("Preview")))
REGISTRY.add(S(_Explorer + "preview_delay", "number", N_("Preview delay"),
               N_("The preview waits this long after the selection stops moving, so rolling through a list stays smooth."), 150,
               minimum=0, maximum=1000, step=50, unit=N_("ms"), advanced=True, section=N_("Preview")))
REGISTRY.add(S(_Explorer + "preview_max_image", "number", N_("Largest picture previewed"),
               N_("Picture files bigger than this are not decoded for the preview, to keep Files quick."), 30,
               minimum=5, maximum=100, step=5, unit=N_("MB"), advanced=True, section=N_("Preview")))

REGISTRY.group(Group("search", N_("Search"),
                     N_("How Files finds names, in the search and the filter."), order=15, category="files"))

_Search = "search."
REGISTRY.add(S(_Search + "scope", "choice", N_("Search where at first"),
               N_("What the search window proposes; Up and Down change it there."), "below", (
                   C("here", N_("This folder only"), N_("The folders inside are not searched.")),
                   C("below", N_("This folder and below"), N_("The folder shown and everything under it.")),
                   C("home", N_("Home folder"), N_("All your own files, wherever you are."))), section=N_("Where")))
REGISTRY.add(S(_Search + "accents", "toggle", N_("Ignore accents"),
               N_("Typing e also finds é, è and ê, in the search and the filter."), True, section=N_("Matching")))
REGISTRY.add(S(_Search + "case", "choice", N_("Capital letters"),
               N_("Whether the search and the filter tell capitals from small letters."), "ignore", (
                   C("ignore", N_("Ignored"), N_("Report and report are the same.")),
                   C("smart", N_("When typed"), N_("They count only if what you type has a capital.")),
                   C("match", N_("Always count"), N_("The names must be written as you type them."))), section=N_("Matching")))
REGISTRY.add(S(_Search + "hidden", "choice", N_("Search hidden files"),
               N_("Whether files whose name starts with a dot are searched."), "view", (
                   C("view", N_("As shown"), N_("Searched when the list shows them.")),
                   C("always", N_("Always"), N_("Searched even when the list hides them.")),
                   C("never", N_("Never"), N_("Left out even when the list shows them."))), section=N_("Where")))
REGISTRY.add(S(_Search + "limit", "choice", N_("Most results"),
               N_("The search stops there; the nearest folders are searched first."), "3000", (
                   C("500", N_("500 results"), N_("Short lists, quick to read.")),
                   C("3000", N_("3000 results"), N_("Enough for most searches.")),
                   C("10000", N_("10000 results"), N_("Long lists; slower on big folders."))), section=N_("Where")))

REGISTRY.group(Group("files", N_("File operations"),
                     N_("How Files copies, moves and deletes, and what it asks first."), order=20, category="files"))

_Files = "files."
REGISTRY.add(S(_Files + "on_conflict", "choice", N_("When a name is taken"),
               N_("What a copy or move does when the destination already has an item with that name."), "ask", (
                   C("ask", N_("Ask each time"), N_("A dialog shows both items and lets you choose.")),
                   C("keep_both", N_("Keep both"), N_("The new item gets a free name such as “photo (1).jpg”.")),
                   C("skip", N_("Skip"), N_("The existing item is left alone and the new one is not copied."))), section=N_("Copy and move")))
REGISTRY.add(S(_Files + "progress", "choice", N_("Show the progress"),
               N_("When the progress window appears; a short operation then ends with a message only."), "when_slow", (
                   C("always", N_("Always"), N_("The progress window opens for every operation.")),
                   C("when_slow", N_("Only when it takes time"), N_("It appears after about a second, so quick work stays quiet.")),
                   C("never", N_("Never"), N_("Only a message at the end; Esc cannot cancel."))), section=N_("Copy and move")))
REGISTRY.add(S(_Files + "verify", "choice", N_("Check moves between disks"),
               N_("Before the original is removed, the copy is compared with it; a full check reads both files again."), "size", (
                   C("size", N_("Size only"), N_("Fast: the copy must have the same size.")),
                   C("full", N_("Full comparison"), N_("Slow on an SD card: a checksum of both files."))), section=N_("Copy and move")))
REGISTRY.add(S(_Files + "undo_depth", "number", N_("Steps that can be undone"),
               N_("How many moves, renames and trashings Ctrl+Z can take back, most recent first."), 20,
               minimum=5, maximum=100, step=5, unit=N_("steps"), advanced=True, section=N_("Copy and move")))
REGISTRY.add(S(_Files + "confirm_trash", "choice", N_("Ask before the trash"),
               N_("Moving to the trash can be undone from the trash, so asking is optional."), "always", (
                   C("always", N_("Always"), N_("A question before every move to the trash.")),
                   C("several", N_("Only for several items"), N_("No question for one item, one for a selection.")),
                   C("never", N_("Never"), N_("Straight to the trash; deleting for good is still always asked."))), section=N_("Trash")))
REGISTRY.add(S(_Files + "confirm_empty", "toggle", N_("Ask before emptying the trash"),
               N_("Emptying the trash deletes its content for good, so a question comes first."), True, section=N_("Trash")))
REGISTRY.add(S(_Files + "trash_retention", "choice", N_("Clean the trash by itself"),
               N_("Old items are deleted for good, only when the trash screen opens, never in the background."), "never", (
                   C("never", N_("Never"), N_("Nothing is deleted unless you empty the trash.")),
                   C("month", N_("After 30 days"), N_("Items older than a month are deleted when you open the trash.")),
                   C("quarter", N_("After 90 days"), N_("Items older than three months are deleted when you open the trash."))), section=N_("Trash")))

REGISTRY.group(Group("organisation", N_("Organisation"),
                     N_("Favourites, tags and the search for duplicate files."), order=30, category="files"))

_Organisation = "organisation."
REGISTRY.add(S(_Organisation + "tags_show", "choice", N_("Show tags"),
               N_("Where a file's tags and favourite star appear."), "everywhere", (
                   C("everywhere", N_("List and preview"), N_("After the size and date of two-line rows, and in the preview.")),
                   C("preview", N_("Preview only"), N_("The list stays plain.")),
                   C("never", N_("Nowhere"), N_("Tags are kept but not shown.")))))
REGISTRY.add(S(_Organisation + "duplicates", "choice", N_("Duplicates are"),
               N_("How two files are judged identical when looking for duplicates."), "content", (
                   C("content", N_("Same content"), N_("Compares what is inside: slower on a card, but reliable.")),
                   C("name_size", N_("Same name and size"), N_("Fast, but different files could be taken for copies.")))))

REGISTRY.group(Group("pictures", N_("Pictures"),
                     N_("How pictures open and move in the built-in viewer."), order=10, category="media"))

_Pictures = "pictures."
REGISTRY.add(S(_Pictures + "zoom", "choice", N_("Picture size at first"),
               N_("How a picture is shown when it opens; PDF pages always start fitted to the width."), "fit", (
                   C("fit", N_("Whole picture"), N_("Shrunk or enlarged to fit the screen.")),
                   C("width", N_("Fit the width"), N_("As wide as the screen; move down to see the rest.")),
                   C("actual", N_("Actual size"), N_("One picture pixel for one screen pixel.")))))
REGISTRY.add(S(_Pictures + "enlarge", "toggle", N_("Enlarge small pictures"),
               N_("A picture smaller than the screen is scaled up to fill it; off keeps it at its own size."), True))
REGISTRY.add(S(_Pictures + "ball", "choice", N_("Arrows and ball at full size"),
               N_("What they do when the whole picture is already on screen and there is nothing to move."), "auto", (
                   C("auto", N_("Flip pictures"), N_("Right or down shows the next picture, left or up the previous one.")),
                   C("pan", N_("Nothing"), N_("They never change picture; use Page Down and Page Up for that.")))))
REGISTRY.add(S(_Pictures + "smooth", "toggle", N_("Smooth scaling"),
               N_("Better looking, a little slower while moving a zoomed picture on the Raspberry Pi."), True))
REGISTRY.add(S(_Pictures + "preload", "number", N_("Pictures loaded ahead"),
               N_("Neighbouring pictures prepared in the background so the next one appears at once."), 1,
               minimum=0, maximum=4, step=1, unit=N_("pictures"), advanced=True))

REGISTRY.group(Group("gallery", N_("Gallery"),
                     N_("The picture wall: thumbnails of every picture below a folder, by date or folder."), order=20, category="media"))

_Gallery = "gallery."
REGISTRY.add(S(_Gallery + "size", "choice", N_("Thumbnail size"),
               N_("How big the pictures are on the wall; + and - change it while looking."), "medium", (
                   C("small", N_("Small"), N_("Many pictures at once, little detail.")),
                   C("medium", N_("Medium"), N_("A balance for the 5-inch screen.")),
                   C("large", N_("Large"), N_("Fewer, bigger pictures.")))))
REGISTRY.add(S(_Gallery + "grouping", "choice", N_("Group by"),
               N_("How the wall is divided into sections; G changes it while looking."), "day", (
                   C("day", N_("Day"), N_("One section per day, newest first.")),
                   C("month", N_("Month"), N_("One section per month, newest first.")),
                   C("folder", N_("Folder"), N_("One section per folder, by name.")),
                   C("none", N_("No sections"), N_("One continuous wall, newest first.")))))
REGISTRY.add(S(_Gallery + "shape", "choice", N_("Thumbnail shape"),
               N_("Whether a thumbnail is cropped to a square or shows the whole picture."), "square", (
                   C("square", N_("Square"), N_("Tidy rows; the edges of a picture may be cut.")),
                   C("whole", N_("Whole picture"), N_("Nothing is cut; the tile keeps the picture's proportions.")))))
REGISTRY.add(S(_Gallery + "clear_cache", "action", N_("Clear the thumbnail cache"),
               N_("Deletes the saved thumbnails; they are made again when needed."), action="gallery.clear_cache"))
REGISTRY.add(S(_Gallery + "cache_size", "number", N_("Cache size limit"),
               N_("The oldest thumbnails are deleted when the cache grows beyond this."), 200,
               minimum=50, maximum=2000, step=50, unit=N_("MB"), advanced=True))

from . import settings_defs_comics  # noqa: E402,F401  (the comic reader and comic editing, in their own file)
from . import settings_defs_vault   # noqa: E402,F401

REGISTRY.group(Group("playback", N_("Playback"),
                     N_("How sounds and videos play inside Files."), order=40, category="media"))

_Playback = "playback."
REGISTRY.add(S(_Playback + "enabled", "toggle", N_("Play audio and video here"),
               N_("Sounds and videos play inside Files; turn off to hand them to the system's player."), True, section=N_("Playing")))
REGISTRY.add(S(_Playback + "seek_step", "choice", N_("Jump of the arrows"),
               N_("How far Left and Right move in a sound or video; Page Up and Down jump six times as far."), "10", (
                   C("5", N_("5 seconds"), N_("Fine steps.")),
                   C("10", N_("10 seconds"), N_("A balanced step.")),
                   C("30", N_("30 seconds"), N_("Long steps, for long recordings."))), section=N_("Playing")))
REGISTRY.add(S(_Playback + "autoplay_next", "toggle", N_("Play the next file"),
               N_("When a sound or video ends, the next one of the folder starts."), True, section=N_("Playing")))
REGISTRY.add(S(_Playback + "resume", "toggle", N_("Resume where you stopped"),
               N_("A sound or video of 2 minutes or more starts again a few seconds before where you left it."), True,
               section=N_("Playing")))
REGISTRY.add(S(_Playback + "bars", "choice", N_("Player bars"),
               N_("The title and progress bars of the player; the bars key hides or shows them at any time."), "auto", (
                   C("auto", N_("When needed"), N_("Shown after a key and while paused, hidden otherwise.")),
                   C("always", N_("Always"), N_("Always on screen.")),
                   C("never", N_("Never"), N_("Only the picture; the bars key brings them back."))), section=N_("Playing")))
REGISTRY.add(S(_Playback + "video_size", "choice", N_("Video picture size"),
               N_("The largest picture decoded; smaller is smoother on the Raspberry Pi, larger is sharper."), "640", (
                   C("480", N_("Small"), N_("Smoothest; the picture is enlarged to fit the screen.")),
                   C("640", N_("Medium"), N_("A balance for the 5-inch screen.")),
                   C("854", N_("Large"), N_("Sharper; may stutter with big videos.")),
                   C("1280", N_("Full"), N_("As sharp as the screen allows; for light videos or an HDMI screen."))), section=N_("Quality")))
REGISTRY.add(S(_Playback + "video_fps", "choice", N_("Video frame rate"),
               N_("The most pictures per second drawn; fewer is smoother when the processor is busy."), "24", (
                   C("15", N_("15 per second"), N_("Lightest for the processor.")),
                   C("24", N_("24 per second"), N_("Like a film.")),
                   C("30", N_("30 per second"), N_("Smoothest motion; needs more power."))), advanced=True, section=N_("Quality")))
REGISTRY.add(S(_Playback + "audio_buffer", "choice", N_("Sound buffer"),
               N_("Sound held ready by the sound card: larger removes crackling, smaller reacts faster (applies to the next file)."), "4096", (
                   C("1024", N_("Short"), N_("Quickest reaction; may crackle when the processor is busy.")),
                   C("2048", N_("Medium"), N_("A light safety margin.")),
                   C("4096", N_("Long"), N_("Recommended: steady sound on the Raspberry Pi.")),
                   C("8192", N_("Very long"), N_("Safest against crackling; sound lags a little behind the buttons."))), advanced=True, section=N_("Quality")))

REGISTRY.group(Group("text", N_("Text"),
                     N_("How text files are shown in the built-in viewer."), order=50, category="media"))

_Text = "text."
REGISTRY.add(S(_Text + "wrap", "toggle", N_("Wrap long lines"),
               N_("Text lines wider than the screen continue on the next line instead of being cut."), True))

REGISTRY.group(Group("videoedit", N_("Video editor"),
                     N_("Making a changed copy of a video (trim, sound, size, speed, GIF); needs ffmpeg."), order=60, category="media"))

_Videoedit = "videoedit."
REGISTRY.add(S(_Videoedit + "trim", "choice", N_("Trimming"),
               N_("How a video is cut when nothing else about it changes."), "fast", (
                   C("fast", N_("Fast"), N_("Copies the picture: instant, but cuts at the nearest keyframe.")),
                   C("precise", N_("Exact"), N_("Re-encodes so the cut is exact; slow on the Pi.")))))
REGISTRY.add(S(_Videoedit + "encoder", "choice", N_("Video encoder"),
               N_("What makes the new video when it is re-encoded."), "software", (
                   C("software", N_("Software"), N_("Works everywhere, looks best, but is slow on the Pi.")),
                   C("hardware", N_("Pi hardware"), N_("Much faster, a little coarser; needs the Pi's encoder.")))))

REGISTRY.add(S("organisation.excluded", "action", N_("Folders left out…"),
               N_("The folders that searches and the search for duplicates skip."), action="browser.excluded"))
REGISTRY.add(S("organisation.export", "action", N_("Export favourites and tags"),
               N_("Writes them to a file, to keep or to move to another device."), action="library.export"))
REGISTRY.add(S("organisation.import", "action", N_("Import favourites and tags"),
               N_("Reads back the file written by the export."), action="library.import"))
REGISTRY.add(S("organisation.tidy", "action", N_("Forget missing items"),
               N_("Drops the favourites and tags of files that are gone."), action="library.tidy"))

REGISTRY.group(Group("launcher", N_("Launcher"),
                     N_("The home screen that starts the other apps."), order=10, category="apps"))

_Launcher = "launcher."
REGISTRY.add(S(_Launcher + "background", "choice", N_("Apps kept in the background"),
               N_("How many apps stay running after you leave them, so that opening them again is instant."), "4", (
                   C("2", N_("2 apps"), N_("Saves the most memory.")),
                   C("3", N_("3 apps"), N_("A little more room.")),
                   C("4", N_("4 apps"), N_("A balanced start.")),
                   C("6", N_("6 apps"), N_("For switching between many apps; uses more memory.")),
                   C("8", N_("8 apps"), N_("The most; the device may slow down.")))))

REGISTRY.add(S(_Launcher + "confirm_quit", "toggle", N_("Ask before quitting"),
               N_("Leaving the home screen ends the whole session, so a question comes first (Ctrl+Q, Alt+F4 or the Quit entry)."), True))

REGISTRY.add(S("launcher.gamepad", "action", N_("Gamepad…"),
               N_("What the buttons of the gamepad do, on the home screen and in each app."), action="home.pad"))
REGISTRY.add(S("launcher.reset_order", "action", N_("Reset the order"),
               N_("Puts the icons back in alphabetical order and forgets which were used most."), action="home.reset_order"))

REGISTRY.group(Group("silentfill", N_("Silent Fill"),
                     N_("The client of your Silent Fill drive: how it lays out the list and keeps it fresh."), order=20, category="apps"))

_Silentfill = "silentfill."
REGISTRY.add(S(_Silentfill + "layout", "choice", N_("Layout"),
               N_("Whether the selected item's preview is shown beside the list; Auto chooses from the width of the window."), "auto", (
                   C("auto", N_("Automatic"), N_("List and preview when the window is wide, the list alone otherwise.")),
                   C("single", N_("Single list"), N_("Just the list, with the details of the item in a line.")),
                   C("preview", N_("List and preview"), N_("The list on the left, the selected item on the right.")))))
REGISTRY.add(S(_Silentfill + "refresh", "choice", N_("Refresh by itself"),
               N_("How often the list is fetched again, so what you add on another device appears here."), "minute", (
                   C("off", N_("Never"), N_("Only when you press the refresh key.")),
                   C("half", N_("Every 30 seconds"), N_("Quick, a little more network use.")),
                   C("minute", N_("Every minute"), N_("A balanced start.")),
                   C("five", N_("Every 5 minutes"), N_("Gentle on the battery and the network.")))))
REGISTRY.add(S(_Silentfill + "confirm_delete", "toggle", N_("Ask before deleting"),
               N_("Deleting removes the item and its file from the server for good, so a question comes first."), True))
REGISTRY.add(S(_Silentfill + "preview_images", "toggle", N_("Preview pictures"),
               N_("Downloads the thumbnail of the selected picture to show it; turn it off to save data."), True))

REGISTRY.add(S("silentfill.server", "action", N_("Server…"),
               N_("The address of your Silent Fill."), action="items.server"))
REGISTRY.add(S("silentfill.logout", "action", N_("Sign out"),
               N_("Forgets the session; the passphrase is asked again."), action="items.logout"))

# Keys of earlier versions: the store carries a stored value over to the new key (``viewer.preload`` was shared by
# pictures and comics and is now one setting in each).
REGISTRY.rename("files.archive_limit", "explorer.archive_limit")
REGISTRY.rename("video.encoder", "videoedit.encoder")
REGISTRY.rename("video.trim", "videoedit.trim")
REGISTRY.rename("viewer.audio_buffer", "playback.audio_buffer")
REGISTRY.rename("viewer.autoplay_next", "playback.autoplay_next")
REGISTRY.rename("viewer.ball", "pictures.ball")
REGISTRY.rename("viewer.builtin", "explorer.builtin_viewers")
REGISTRY.rename("viewer.comic_cover", "comics.cover")
REGISTRY.rename("viewer.comic_direction", "comics.direction")
REGISTRY.rename("viewer.comic_layout", "comics.layout")
REGISTRY.rename("viewer.comic_resume", "comics.resume")
REGISTRY.rename("viewer.comic_screen", "comics.screen")
REGISTRY.rename("viewer.comic_step", "comics.step")
REGISTRY.rename("viewer.comic_step_base", "comics.step_base")
REGISTRY.rename("viewer.comic_zoom", "comics.zoom")
REGISTRY.rename("viewer.enlarge", "pictures.enlarge")
REGISTRY.rename("viewer.player", "playback.enabled")
REGISTRY.rename("viewer.player_bars", "playback.bars")
REGISTRY.rename("viewer.preload", "pictures.preload", "comics.preload")
REGISTRY.rename("viewer.seek_step", "playback.seek_step")
REGISTRY.rename("viewer.smooth", "pictures.smooth")
REGISTRY.rename("viewer.video_fps", "playback.video_fps")
REGISTRY.rename("viewer.video_size", "playback.video_size")
REGISTRY.rename("viewer.wrap", "text.wrap")
REGISTRY.rename("viewer.zoom", "pictures.zoom")

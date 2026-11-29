"""The settings shared by every Zettai app (stored in `~/.config/zettai/settings.json`).

Conventions are in settings_schema.py and docs/SETTINGS.md. Each setting says what it does and when to change it; the
defaults are the choice I would make blind, the other options exist because the feel cannot be judged without the device.
"""
from .i18n import N_
from .settings_schema import REGISTRY, Choice as C, Group, Setting as S

REGISTRY.group(Group("general", N_("General"), N_("Settings shared by every Zettai app."), order=12))
REGISTRY.add(S("general.language", "choice", N_("Language"),
               N_("The language of the Zettai apps; Automatic follows the system."), "auto", (
                   C("auto", N_("Automatic"), N_("The system's language when there is a translation, else English.")),
                   C("en", N_("English"), N_("Shown in English.")),
                   C("fr", N_("Français"), N_("Affiché en français.")))))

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

REGISTRY.group(Group("viewer", N_("Viewer"), N_("How pictures, PDF files, comics, text, sounds and videos open inside the explorer."), order=17))

_V = "viewer."
REGISTRY.add(S(_V + "builtin", "toggle", N_("Use the built-in viewers"),
               N_("Pictures, PDF files and text open here; turn off to hand them to the system's applications."), True))
REGISTRY.add(S(_V + "zoom", "choice", N_("Picture size at first"),
               N_("How a picture is shown when it opens; PDF pages always start fitted to the width."), "fit", (
                   C("fit", N_("Whole picture"), N_("Shrunk or enlarged to fit the screen.")),
                   C("width", N_("Fit the width"), N_("As wide as the screen; move down to see the rest.")),
                   C("actual", N_("Actual size"), N_("One picture pixel for one screen pixel.")))))
REGISTRY.add(S(_V + "enlarge", "toggle", N_("Enlarge small pictures"),
               N_("A picture smaller than the screen is scaled up to fill it; off keeps it at its own size."), True))
REGISTRY.add(S(_V + "smooth", "toggle", N_("Smooth scaling"),
               N_("Better looking, a little slower while moving a zoomed picture on the Raspberry Pi."), True))
REGISTRY.add(S(_V + "ball", "choice", N_("Arrows and ball at full size"),
               N_("What they do when the whole picture is already on screen and there is nothing to move."), "auto", (
                   C("auto", N_("Flip pictures"), N_("Right or down shows the next picture, left or up the previous one.")),
                   C("pan", N_("Nothing"), N_("They never change picture; use Page Down and Page Up for that.")))))
REGISTRY.add(S(_V + "comic_zoom", "choice", N_("Comic page size"),
               N_("How a comic page is shown when it opens; the arrows and the ball scroll down the page, then go to the next one."), "width", (
                   C("width", N_("Fit the width"), N_("As wide as the screen, read from top to bottom like a PDF.")),
                   C("fit", N_("Whole page"), N_("The whole page on screen; zoom in to read the text.")))))
REGISTRY.add(S(_V + "comic_layout", "choice", N_("Comic page layout"),
               N_("How the pages of a comic are laid out; the L key changes it while reading."), "single", (
                   C("single", N_("One page"), N_("One page at a time, with the size chosen above.")),
                   C("double", N_("Two pages"), N_("Two pages side by side, as in an open book.")),
                   C("scroll", N_("Scroll down"), N_("All the pages in one long strip, from top to bottom.")),
                   C("strip", N_("Scroll sideways"), N_("All the pages in one strip, side by side.")))))
REGISTRY.add(S(_V + "comic_step_base", "choice", N_("Strip step based on"),
               N_("What the steps below are a share of: the window, or the length of a page along the strip."), "window", (
                   C("window", N_("The window"), N_("The same distance on screen whatever the pages.")),
                   C("first", N_("First page shown"), N_("100 % is that page exactly: each press moves by one page.")),
                   C("page", N_("Middle page"), N_("The page in the middle of the window.")))))
REGISTRY.add(S(_V + "comic_cover", "toggle", N_("First page alone"),
               N_("In two-page layout the first page is shown alone, as a cover; the C key changes it while reading."), True))
REGISTRY.add(S(_V + "comic_direction", "choice", N_("Comic reading direction"),
               N_("Which side comes next: arrows, pair order and strips; the D key changes it."), "ltr", (
                   C("ltr", N_("Left to right"), N_("Right shows the next page, like a western comic.")),
                   C("rtl", N_("Right to left"), N_("Left shows the next page, like a manga.")))))
REGISTRY.add(S(_V + "comic_resume", "toggle", N_("Resume comics"),
               N_("A comic opens on the page where you stopped; off always starts on the first page."), True))
REGISTRY.add(S(_V + "wrap", "toggle", N_("Wrap long lines"),
               N_("Text lines wider than the screen continue on the next line instead of being cut."), True))
REGISTRY.add(S(_V + "player", "toggle", N_("Play audio and video here"),
               N_("Sounds and videos play inside the explorer; turn off to hand them to the system's player."), True))
REGISTRY.add(S(_V + "seek_step", "choice", N_("Jump of the arrows"),
               N_("How far Left and Right move in a sound or video; Page Up and Down jump six times as far."), "10", (
                   C("5", N_("5 seconds"), N_("Fine steps.")),
                   C("10", N_("10 seconds"), N_("A balanced step.")),
                   C("30", N_("30 seconds"), N_("Long steps, for long recordings.")))))
REGISTRY.add(S(_V + "autoplay_next", "toggle", N_("Play the next file"),
               N_("When a sound or video ends, the next one of the folder starts."), True))
REGISTRY.add(S(_V + "player_bars", "choice", N_("Player bars"),
               N_("The title and progress bars of the player; the bars key hides or shows them at any time."), "auto", (
                   C("auto", N_("When needed"), N_("Shown after a key and while paused, hidden otherwise.")),
                   C("always", N_("Always"), N_("Always on screen.")),
                   C("never", N_("Never"), N_("Only the picture; the bars key brings them back.")))))
REGISTRY.add(S(_V + "video_size", "choice", N_("Video picture size"),
               N_("The largest picture decoded; smaller is smoother on the Raspberry Pi, larger is sharper."), "640", (
                   C("480", N_("Small"), N_("Smoothest; the picture is enlarged to fit the screen.")),
                   C("640", N_("Medium"), N_("A balance for the 5-inch screen.")),
                   C("854", N_("Large"), N_("Sharper; may stutter with big videos.")),
                   C("1280", N_("Full"), N_("As sharp as the screen allows; for light videos or an HDMI screen.")))))
REGISTRY.add(S(_V + "comic_step", "number", N_("Strip scroll step"),
               N_("How far an arrow, the ball or the wheel moves a strip, as a share of the base chosen above."), 20,
               minimum=5, maximum=100, step=5, unit=N_("%"), advanced=True))
REGISTRY.add(S(_V + "comic_screen", "number", N_("Strip Page Down step"),
               N_("How far Page Down and Page Up move a strip, as a share of the base; under 100 keeps a little of the last view."), 90,
               minimum=50, maximum=100, step=5, unit=N_("%"), advanced=True))
REGISTRY.add(S(_V + "video_fps", "choice", N_("Video frame rate"),
               N_("The most pictures per second drawn; fewer is smoother when the processor is busy."), "24", (
                   C("15", N_("15 per second"), N_("Lightest for the processor.")),
                   C("24", N_("24 per second"), N_("Like a film.")),
                   C("30", N_("30 per second"), N_("Smoothest motion; needs more power."))), advanced=True))
REGISTRY.add(S(_V + "audio_buffer", "choice", N_("Sound buffer"),
               N_("Sound held ready by the sound card: larger removes crackling, smaller reacts faster (applies to the next file)."), "4096", (
                   C("1024", N_("Short"), N_("Quickest reaction; may crackle when the processor is busy.")),
                   C("2048", N_("Medium"), N_("A light safety margin.")),
                   C("4096", N_("Long"), N_("Recommended: steady sound on the Raspberry Pi.")),
                   C("8192", N_("Very long"), N_("Safest against crackling; sound lags a little behind the buttons."))), advanced=True))
REGISTRY.add(S(_V + "preload", "number", N_("Pictures loaded ahead"),
               N_("Neighbouring pictures prepared in the background so the next one appears at once."), 1,
               minimum=0, maximum=4, step=1, unit=N_("pictures"), advanced=True))

REGISTRY.group(Group("gallery", N_("Gallery"), N_("The picture wall: thumbnails of every picture below a folder, by date or folder."), order=19))

_G = "gallery."
REGISTRY.add(S(_G + "size", "choice", N_("Thumbnail size"),
               N_("How big the pictures are on the wall; + and - change it while looking."), "medium", (
                   C("small", N_("Small"), N_("Many pictures at once, little detail.")),
                   C("medium", N_("Medium"), N_("A balance for the 5-inch screen.")),
                   C("large", N_("Large"), N_("Fewer, bigger pictures.")))))
REGISTRY.add(S(_G + "grouping", "choice", N_("Group by"),
               N_("How the wall is divided into sections; G changes it while looking."), "day", (
                   C("day", N_("Day"), N_("One section per day, newest first.")),
                   C("month", N_("Month"), N_("One section per month, newest first.")),
                   C("folder", N_("Folder"), N_("One section per folder, by name.")),
                   C("none", N_("No sections"), N_("One continuous wall, newest first.")))))
REGISTRY.add(S(_G + "shape", "choice", N_("Thumbnail shape"),
               N_("Whether a thumbnail is cropped to a square or shows the whole picture."), "square", (
                   C("square", N_("Square"), N_("Tidy rows; the edges of a picture may be cut.")),
                   C("whole", N_("Whole picture"), N_("Nothing is cut; the tile keeps the picture's proportions.")))))
REGISTRY.add(S(_G + "clear_cache", "action", N_("Clear the thumbnail cache"),
               N_("Deletes the saved thumbnails; they are made again when needed."), action="gallery.clear_cache"))
REGISTRY.add(S(_G + "cache_size", "number", N_("Cache size limit"),
               N_("The oldest thumbnails are deleted when the cache grows beyond this."), 200,
               minimum=50, maximum=2000, step=50, unit=N_("MB"), advanced=True))

REGISTRY.group(Group("video", N_("Video"), N_("Making a changed copy of a video (trim, sound, size, speed, GIF); needs ffmpeg."), order=21))

_Vd = "video."
REGISTRY.add(S(_Vd + "trim", "choice", N_("Trimming"),
               N_("How a video is cut when nothing else about it changes."), "fast", (
                   C("fast", N_("Fast"), N_("Copies the picture: instant, but cuts at the nearest keyframe.")),
                   C("precise", N_("Exact"), N_("Re-encodes so the cut is exact; slow on the Pi.")))))
REGISTRY.add(S(_Vd + "encoder", "choice", N_("Video encoder"),
               N_("What makes the new video when it is re-encoded."), "software", (
                   C("software", N_("Software"), N_("Works everywhere, looks best, but is slow on the Pi.")),
                   C("hardware", N_("Pi hardware"), N_("Much faster, a little coarser; needs the Pi's encoder.")))))

REGISTRY.group(Group("organisation", N_("Organisation"), N_("Favourites, tags and the search for duplicate files."), order=18))

_O = "organisation."
REGISTRY.add(S(_O + "tags_show", "choice", N_("Show tags"),
               N_("Where a file's tags and favourite star appear."), "everywhere", (
                   C("everywhere", N_("List and preview"), N_("After the size and date of two-line rows, and in the preview.")),
                   C("preview", N_("Preview only"), N_("The list stays plain.")),
                   C("never", N_("Nowhere"), N_("Tags are kept but not shown.")))))
REGISTRY.add(S(_O + "duplicates", "choice", N_("Duplicates are"),
               N_("How two files are judged identical when looking for duplicates."), "content", (
                   C("content", N_("Same content"), N_("Compares what is inside: slower on a card, but reliable.")),
                   C("name_size", N_("Same name and size"), N_("Fast, but different files could be taken for copies.")))))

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

REGISTRY.group(Group("explorer", N_("Explorer"), N_("How the file explorer uses the width of the screen and what its preview shows."), order=15))

_E = "explorer."
REGISTRY.add(S(_E + "view", "choice", N_("Folder view"),
               N_("How the files of a folder are drawn; V switches in the explorer."), "list", (
                   C("list", N_("List"), N_("One row per item with its size and date.")),
                   C("grid", N_("Grid"), N_("Icons in rows, as many as the width allows.")))))
REGISTRY.add(S(_E + "show_hidden", "toggle", N_("Show hidden files"),
               N_("Files whose name starts with a dot are listed; Ctrl+H switches in the explorer."), False))
REGISTRY.add(S(_E + "sort_key", "choice", N_("Sort by"),
               N_("What the files of a folder are ordered by."), "name", (
                   C("name", N_("Name"), N_("Alphabetical, numbers in their natural order: img2 before img10.")),
                   C("size", N_("Size"), N_("Smallest first.")),
                   C("date", N_("Date"), N_("Oldest first.")),
                   C("kind", N_("Type"), N_("Grouped by kind of file: pictures, videos, documents…")))))
REGISTRY.add(S(_E + "sort_reverse", "toggle", N_("Reverse the order"),
               N_("Turns the sort the other way round: largest or newest first, Z before A."), False))
REGISTRY.add(S(_E + "dirs_first", "toggle", N_("Folders first"),
               N_("Folders are listed before files, whatever the sort."), True))
REGISTRY.add(S(_E + "layout", "choice", N_("Layout"),
               N_("How many panes the explorer shows side by side; Auto chooses from the width of the window."), "auto", (
                   C("auto", N_("Automatic"), N_("One pane when narrow, two when wide, three when very wide.")),
                   C("single", N_("Single list"), N_("Just the folder, as on a small screen.")),
                   C("preview", N_("List and preview"), N_("The folder on the left, the selected item's preview on the right.")),
                   C("columns", N_("Three columns"), N_("Parent, current folder and preview: Left goes up, Right goes in.")),
                   C("dual", N_("Two lists"), N_("Two folders side by side; a key copies or moves to the other.")))))
REGISTRY.add(S(_E + "proportions", "choice", N_("Pane widths"),
               N_("Which pane gets the most room when there are several."), "balanced", (
                   C("balanced", N_("Balanced"), N_("The list and the preview share the width fairly.")),
                   C("wide_list", N_("Wide list"), N_("More room for names, sizes and dates.")),
                   C("wide_preview", N_("Wide preview"), N_("More room for pictures and text.")))))
REGISTRY.add(S(_E + "archives", "choice", N_("Open archives"),
               N_("What Enter does on a zip, tar or 7z file."), "browse", (
                   C("browse", N_("Look inside"), N_("The archive opens like a read-only folder; Ctrl+E extracts it.")),
                   C("system", N_("Use another program"), N_("The system's application opens it, as for any file.")))))
REGISTRY.add(S(_E + "preview_images", "toggle", N_("Preview pictures"),
               N_("Shows a thumbnail of the selected picture; turn it off if scrolling feels slow with big photos."), True))
REGISTRY.add(S(_E + "preview_delay", "number", N_("Preview delay"),
               N_("The preview waits this long after the selection stops moving, so rolling through a list stays smooth."), 150,
               minimum=0, maximum=1000, step=50, unit=N_("ms"), advanced=True))
REGISTRY.add(S(_E + "preview_max_image", "number", N_("Largest picture previewed"),
               N_("Picture files bigger than this are not decoded for the preview, to keep the explorer quick."), 30,
               minimum=5, maximum=100, step=5, unit=N_("MB"), advanced=True))

REGISTRY.add(S(_F + "confirm_empty", "toggle", N_("Ask before emptying the trash"),
               N_("Emptying the trash deletes its content for good, so a question comes first."), True))
REGISTRY.add(S(_F + "trash_retention", "choice", N_("Clean the trash by itself"),
               N_("Old items are deleted for good, only when the trash screen opens, never in the background."), "never", (
                   C("never", N_("Never"), N_("Nothing is deleted unless you empty the trash.")),
                   C("month", N_("After 30 days"), N_("Items older than a month are deleted when you open the trash.")),
                   C("quarter", N_("After 90 days"), N_("Items older than three months are deleted when you open the trash.")))))
REGISTRY.add(S(_F + "undo_depth", "number", N_("Steps that can be undone"),
               N_("How many moves, renames and trashings Ctrl+Z can take back, most recent first."), 20,
               minimum=5, maximum=100, step=5, unit=N_("steps"), advanced=True))
REGISTRY.add(S(_F + "archive_limit", "number", N_("Largest archive unpacked"),
               N_("An archive that would unpack to more than this is refused, a protection against decompression bombs."), 4,
               minimum=2, maximum=64, step=2, unit=N_("GB"), advanced=True))

REGISTRY.group(Group("silentfill", N_("Silent Fill"), N_("The client of your Silent Fill drive: how it lays out the list and keeps it fresh."), order=14))

_SF = "silentfill."
REGISTRY.add(S(_SF + "layout", "choice", N_("Layout"),
               N_("Whether the selected item's preview is shown beside the list; Auto chooses from the width of the window."), "auto", (
                   C("auto", N_("Automatic"), N_("List and preview when the window is wide, the list alone otherwise.")),
                   C("single", N_("Single list"), N_("Just the list, with the details of the item in a line.")),
                   C("preview", N_("List and preview"), N_("The list on the left, the selected item on the right.")))))
REGISTRY.add(S(_SF + "refresh", "choice", N_("Refresh by itself"),
               N_("How often the list is fetched again, so what you add on another device appears here."), "minute", (
                   C("off", N_("Never"), N_("Only when you press the refresh key.")),
                   C("half", N_("Every 30 seconds"), N_("Quick, a little more network use.")),
                   C("minute", N_("Every minute"), N_("A balanced start.")),
                   C("five", N_("Every 5 minutes"), N_("Gentle on the battery and the network.")))))
REGISTRY.add(S(_SF + "confirm_delete", "toggle", N_("Ask before deleting"),
               N_("Deleting removes the item and its file from the server for good, so a question comes first."), True))
REGISTRY.add(S(_SF + "preview_images", "toggle", N_("Preview pictures"),
               N_("Downloads the thumbnail of the selected picture to show it; turn it off to save data."), True))

REGISTRY.group(Group("launcher", N_("Launcher"), N_("The home screen that starts the other apps."), order=13))

REGISTRY.add(S("launcher.background", "choice", N_("Apps kept in the background"),
               N_("How many apps stay running after you leave them, so that opening them again is instant."), "4", (
                   C("2", N_("2 apps"), N_("Saves the most memory.")),
                   C("3", N_("3 apps"), N_("A little more room.")),
                   C("4", N_("4 apps"), N_("A balanced start.")),
                   C("6", N_("6 apps"), N_("For switching between many apps; uses more memory.")),
                   C("8", N_("8 apps"), N_("The most; the device may slow down.")))))

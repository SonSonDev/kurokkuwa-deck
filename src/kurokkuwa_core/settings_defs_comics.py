"""The settings of the comic reader and of comic editing (registered when `settings_defs` is imported)."""
from .i18n import N_
from .settings_schema import REGISTRY, Choice as C, Group, Setting as S

REGISTRY.group(Group("comics", N_("Comics"),
                     N_("How comics (CBZ, CBR, CB7) are laid out and read."), order=30, category="media"))

_Comics = "comics."
REGISTRY.add(S(_Comics + "layout", "choice", N_("Page layout"),
               N_("How the pages are laid out; the L key changes it while reading."), "single", (
                   C("single", N_("One page"), N_("One page at a time, fitted as set by Page fit.")),
                   C("double", N_("Two pages"), N_("Two pages side by side, as in an open book.")),
                   C("scroll", N_("Scroll down"), N_("All the pages in one long strip, from top to bottom.")),
                   C("strip", N_("Scroll sideways"), N_("All the pages in one strip, side by side."))), section=N_("Pages")))
REGISTRY.add(S(_Comics + "direction", "choice", N_("Reading direction"),
               N_("Which side comes next: arrows, pair order and strips; the D key changes it."), "ltr", (
                   C("ltr", N_("Left to right"), N_("Right shows the next page, like a western comic.")),
                   C("rtl", N_("Right to left"), N_("Left shows the next page, like a manga."))), section=N_("Pages")))
REGISTRY.add(S(_Comics + "cover", "toggle", N_("First page alone"),
               N_("In two-page layout the first page is shown alone, as a cover; the C key changes it while reading."), True, section=N_("Pages")))
REGISTRY.add(S(_Comics + "zoom", "choice", N_("Page fit"),
               N_("How a page is shown when it opens; the arrows and the ball scroll down the page, then go to the next one."), "width", (
                   C("width", N_("Fit the width"), N_("As wide as the screen, read from top to bottom like a PDF.")),
                   C("fit", N_("Whole page"), N_("The whole page on screen; zoom in to read the text."))), section=N_("Pages")))
REGISTRY.add(S(_Comics + "fullscreen", "toggle", N_("Hide the bars while reading"),
               N_("A comic opens with the title and help bars hidden, so the page fills the screen; F shows them again."), True,
               section=N_("Pages")))
REGISTRY.add(S(_Comics + "resume", "toggle", N_("Resume where you stopped"),
               N_("A comic opens on the page where you stopped; off always starts on the first page."), True, section=N_("Pages")))
REGISTRY.add(S(_Comics + "grid_size", "choice", N_("Size of the page grid"),
               N_("How big the thumbnails are in the grid of all the pages (P while reading); + and - change it there."), "medium", (
                   C("small", N_("Small"), N_("The most pages on screen at once.")),
                   C("medium", N_("Medium"), N_("A little larger than small: easier to tell the pages apart.")),
                   C("large", N_("Large"), N_("Big thumbnails, fewer pages on screen."))), section=N_("Pages")))
REGISTRY.add(S(_Comics + "step_base", "choice", N_("Strip step based on"),
               N_("What the strip steps are a share of: the window, or the length of a page along the strip."), "window", (
                   C("window", N_("The window"), N_("The same distance on screen whatever the pages.")),
                   C("first", N_("First page shown"), N_("100 % is that page exactly: each press moves by one page.")),
                   C("page", N_("Middle page"), N_("The page in the middle of the window."))), section=N_("Strips")))
REGISTRY.add(S(_Comics + "step", "number", N_("Strip scroll step"),
               N_("How far an arrow, the ball or the wheel moves a strip, as a share of the base set by Strip step based on."), 20,
               minimum=5, maximum=100, step=5, unit=N_("%"), advanced=True, section=N_("Strips")))
REGISTRY.add(S(_Comics + "screen", "number", N_("Strip Page Down step"),
               N_("How far Page Down and Page Up move a strip, as a share of the same base; under 100 keeps some of the last view."), 90,
               minimum=50, maximum=100, step=5, unit=N_("%"), advanced=True, section=N_("Strips")))
REGISTRY.add(S(_Comics + "smooth_turn", "toggle", N_("Smooth page turns"),
               N_("In one-page and two-page layouts, pages slide into place instead of changing at once."), True, section=N_("Motion")))
REGISTRY.add(S(_Comics + "smooth_scroll", "toggle", N_("Smooth strip scrolling"),
               N_("In the strips, the picture glides to its new place instead of jumping there."), True, section=N_("Motion")))
REGISTRY.add(S(_Comics + "smooth_speed", "choice", N_("Speed of the motion"),
               N_("How long a page turn or a scroll takes to settle; fast key presses carry on the motion without jumping."), "normal", (
                   C("quick", N_("Quick"), N_("Nearly instant: a short glide only.")),
                   C("normal", N_("Normal"), N_("A calm glide, easy to follow.")),
                   C("slow", N_("Slow"), N_("A long, soft glide."))), section=N_("Motion")))
REGISTRY.add(S(_Comics + "preload", "number", N_("Pages loaded ahead"),
               N_("Neighbouring pages prepared in the background so the next one appears at once."), 1,
               minimum=0, maximum=4, step=1, unit=N_("pages"), advanced=True, section=N_("Pages")))


REGISTRY.group(Group("comics_library", N_("Comics library"),
                     N_("The Comics app: its shelf, and removing pages from a comic (CBZ only) with the copies kept before."), order=34, category="media"))

_Library = "comics_library."
REGISTRY.add(S(_Library + "cover_size", "choice", N_("Size of the covers"),
               N_("How big the covers are on the shelf; + and - change it there."), "medium", (
                   C("small", N_("Small"), N_("The most covers on screen at once.")),
                   C("medium", N_("Medium"), N_("A balance between the number of covers and their detail.")),
                   C("large", N_("Large"), N_("Big covers, easy to recognise at arm's length."))), section=N_("Shelf")))
REGISTRY.add(S(_Library + "sheet", "toggle", N_("Show the comic's sheet first"),
               N_("Enter on a comic opens its sheet (cover, facts, actions); off reads it at once, and Space always does."), True,
               section=N_("Shelf")))
REGISTRY.add(S(_Library + "archives", "toggle", N_("Also list .zip, .rar and .7z"),
               N_("Plain archives that hold pages are listed and read like CBZ files, the others stay out; the sheet can convert them."), False,
               section=N_("Shelf")))
REGISTRY.add(S(_Library + "sort", "choice", N_("Order of the shelf"),
               N_("How the Library view is ordered; O changes it on the shelf."), "title", (
                   C("title", N_("Title"), N_("Alphabetical, numbers compared as numbers.")),
                   C("added", N_("Recently added"), N_("The newest in the library first.")),
                   C("read", N_("Recently read"), N_("What you read last first; unopened ones come after."))), section=N_("Shelf")))
REGISTRY.add(S(_Library + "tag_match", "choice", N_("Comics found by several tags"),
               N_("In the Tags view, what a comic must carry to be found; tags left out with X always apply."), "all", (
                   C("all", N_("All the chosen tags"), N_("A comic must carry every tag chosen: each one narrows the search.")),
                   C("any", N_("Any of the chosen tags"), N_("One of the tags is enough: each one widens the search."))), section=N_("Shelf")))
REGISTRY.add(S(_Library + "rescan_on_focus", "toggle", N_("Look for new comics on return"),
               N_("When the window comes back to the front, new comics are looked for: one made by another app appears at once."), True,
               section=N_("Shelf")))
REGISTRY.add(S(_Library + "folders", "action", N_("Comics folders…"),
               N_("The folders whose comics make up the shelf."), action="shelf.folders", section=N_("Shelf")))
REGISTRY.add(S(_Library + "confirm", "toggle", N_("Confirm before removing pages"),
               N_("Asks first when pages are removed from a comic; off removes them at once."), True, section=N_("Removing pages")))
REGISTRY.add(S(_Library + "backup", "toggle", N_("Keep a copy before removing"),
               N_("The comic is copied to the backup folder before pages are removed from it, so they can be restored."), True,
               section=N_("Removing pages")))
REGISTRY.add(S(_Library + "backup_keep", "choice", N_("Keep the copies for"),
               N_("Older copies are deleted when the app starts; the folder is comic-backups in the shared data folder."), "month", (
                   C("week", N_("One week"), N_("Copies older than seven days are deleted.")),
                   C("month", N_("One month"), N_("Copies older than thirty days are deleted.")),
                   C("quarter", N_("Three months"), N_("Copies older than ninety days are deleted.")),
                   C("never", N_("Forever"), N_("Nothing is deleted: the folder grows with every removal."))), section=N_("Removing pages")))

REGISTRY.rename("comic_edit.confirm", "comics_library.confirm")
REGISTRY.rename("comic_edit.backup", "comics_library.backup")
REGISTRY.rename("comic_edit.backup_keep", "comics_library.backup_keep")

# the turned reading view (its other settings are with the interface ones)
REGISTRY.add(S("general.turn_layout", "choice", N_("Layout when turned"),
               N_("How pages are laid out in the turned reading view; a double page does not fit a narrow screen."), "same", (
                   C("same", N_("As upright"), N_("The upright layout, a double page showing one page.")),
                   C("single", N_("One page"), N_("One page at a time.")),
                   C("scroll", N_("Vertical strip"), N_("Pages one under another, scrolled with the ball or the arrows."))),
               section=N_("Turned view")))
REGISTRY.add(S("general.turn_fit", "choice", N_("Page fit when turned"),
               N_("How a page fills the screen in the turned reading view."), "same", (
                   C("same", N_("As upright"), N_("The page fit chosen for reading upright.")),
                   C("fit", N_("Whole page"), N_("The whole page is on screen.")),
                   C("width", N_("Width"), N_("The page fills the width and is scrolled down."))), section=N_("Turned view")))
REGISTRY.add(S("general.turn_direction", "choice", N_("Reading direction when turned"),
               N_("Which way pages follow each other in the turned reading view."), "same", (
                   C("same", N_("As upright"), N_("The reading direction of the book upright.")),
                   C("ltr", N_("Left to right"), N_("Western books.")),
                   C("rtl", N_("Right to left"), N_("Manga."))), section=N_("Turned view")))

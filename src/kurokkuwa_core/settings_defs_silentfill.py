"""The settings of the Silent Fill client (registered when `settings_defs` is imported)."""
from .i18n import N_
from .settings_schema import REGISTRY, Choice as C, Group, Setting as S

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

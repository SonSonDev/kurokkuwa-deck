"""The settings of the vault (registered when `settings_defs` is imported)."""
from .i18n import N_
from .settings_schema import REGISTRY, Choice as C, Group, Setting as S

REGISTRY.group(Group("vault", N_("Vault"), N_("One code for the device, to hide things from someone who borrows it."),
                     order=20, category="general"))
REGISTRY.add(S("vault.code", "action", N_("Set or change the code…"),
               N_("A sequence of 6 keys or gamepad buttons or more; Ctrl+Alt+V then opens and locks the vault."), action="vault.code"))
REGISTRY.add(S("vault.idle", "choice", N_("Lock after inactivity"),
               N_("How long the vault stays open with no key or button pressed; the device going to sleep always locks it."), "10", (
                   C("1", N_("1 minute"), N_("Closes very soon.")),
                   C("5", N_("5 minutes"), N_("Closes after a short pause.")),
                   C("10", N_("10 minutes"), N_("A balanced start.")),
                   C("30", N_("30 minutes"), N_("Stays open through long pauses.")),
                   C("never", N_("Never"), N_("Only you, sleep or a restart close it.")))))
REGISTRY.add(S("vault.lock_on_close", "toggle", N_("Lock when an app closes"),
               N_("Closing any Kurokkuwa app closes the vault too, for all of them."), False))
REGISTRY.add(S("vault.visibility", "choice", N_("While locked, the vault is"),
               N_("Whether the Actions menu and the list of shortcuts still show that a vault exists."), "hidden", (
                   C("hidden", N_("Invisible"), N_("Nothing mentions it; only the shortcut opens it.")),
                   C("listed", N_("Listed in menus"), N_("The Actions menu offers to open it.")))))
REGISTRY.add(S("vault.reading", "choice", N_("Reading when it locks"),
               N_("What happens to a comic of the vault being read when it locks by itself; your shortcut always closes it."), "finish", (
                   C("finish", N_("Finish reading"), N_("It stays on screen; it is gone once you leave it.")),
                   C("close", N_("Close at once"), N_("The reader closes as the vault locks.")))))
REGISTRY.add(S("vault.mark", "toggle", N_("Mark what is in the vault"),
               N_("While open, what the vault holds says so: under the cover of a comic, beside a file or folder."), True))

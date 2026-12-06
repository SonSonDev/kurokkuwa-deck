"""Which icon a file or folder gets: an id from `ICON_IDS` (see docs/ICONS.md). Pure: names in, ids out; drawing is the skins' job.

`kind_of` (filekinds) says what a viewer opens; this says what to draw, and is finer (a log is not a config, a raw photo is not
a picture to open). A missing or unknown extension is `unknown`, never an error."""
from __future__ import annotations

PLACES = ("dir", "open", "music", "pictures", "videos", "docs", "down", "comics", "git", "vault", "hidden", "trash", "disk", "net")
FILES = ("image", "raw", "vector", "video", "subtitle", "audio", "playlist", "midi", "pdf", "ebook", "doc", "sheet", "slides",
         "cal", "contact", "comic", "archive", "disk2", "pkg", "torrent", "backup", "text", "markdown", "html", "code", "shell",
         "data", "config", "log", "diff", "db", "font", "model", "exe", "key", "cert", "unknown")
ICON_IDS = PLACES + FILES

_EXT = {
    "image": "jpg jpeg jpe png gif webp bmp tif tiff heic heif avif ico jxl apng",
    "raw": "cr2 cr3 nef arw dng raw orf rw2 raf srw pef",
    "vector": "svg svgz ai eps xcf psd kra sketch fig cdr emf wmf",
    "video": "mp4 mkv webm avi mov m4v mpg mpeg 3gp 3g2 flv ogv wmv ts mts m2ts vob asf rm rmvb divx",
    "subtitle": "srt ass ssa vtt sub sbv",
    "audio": "mp3 flac ogg oga opus wav m4a m4b aac wma aiff aif ape wv mka amr ac3 dts",
    "playlist": "m3u m3u8 pls cue xspf asx",
    "midi": "mid midi kar mod xm it s3m",
    "pdf": "pdf",
    "ebook": "epub mobi azw azw3 kfx fb2 djvu djv lit",
    "doc": "doc docx odt rtf pages wpd dot dotx",
    "sheet": "xls xlsx xlsm ods csv tsv numbers",
    "slides": "ppt pptx pps ppsx odp key",
    "cal": "ics ical ifb",
    "contact": "vcf vcard",
    "comic": "cbz cbr cb7 cbt",
    "archive": "zip 7z rar tar gz tgz bz2 tbz2 xz txz zst lz lz4 lzma cab z arj",
    "disk2": "iso img dmg vhd vhdx vmdk qcow2 bin",
    "pkg": "deb rpm apk appimage flatpak snap jar war whl egg gem nupkg msi pkg xpi crx",
    "torrent": "torrent magnet",
    "backup": "bak old orig tmp temp swp swo rej sav",
    "text": "txt text nfo asc",
    "markdown": "md markdown mkd rst adoc org",
    "html": "html htm xhtml mhtml shtml",
    "code": "py pyw js mjs cjs ts tsx jsx c h cc cpp cxx hpp hh rs go java kt kts swift cs rb php pl pm lua r scala hs ml clj dart vue svelte css scss sass less sql asm s nim zig",
    "shell": "sh bash zsh fish csh ksh bat cmd ps1 awk sed",
    "data": "json jsonl ndjson yaml yml toml xml ini plist proto graphql geojson",
    "config": "conf cfg config service desktop rules env properties editorconfig gitignore gitattributes lock mk make cmake",
    "log": "log out err trace",
    "diff": "diff patch",
    "db": "db sqlite sqlite3 mdb accdb db3 sdb",
    "font": "ttf otf woff woff2 pfb pfm fon",
    "model": "stl obj fbx blend gltf glb 3mf dae ply step stp",
    "exe": "exe elf run so dll dylib out",
    "key": "pem key gpg pgp pub kdbx",
    "cert": "crt cer p12 pfx der csr",
}
_BY_EXT: dict[str, str] = {}
for _icon, _exts in _EXT.items():
    for _ext in _exts.split():
        _BY_EXT.setdefault(_ext, _icon)                 # the first listing wins ("out": a log, not a program)
_DOUBLE = (".tar.gz", ".tar.bz2", ".tar.xz", ".tar.zst")
_FOLDERS = {
    "music": "music musique", "pictures": "pictures images photos", "videos": "videos vidéos", "docs": "documents",
    "down": "downloads téléchargements", "comics": "comics bd", "git": ".git", "trash": "trash corbeille .trash",
}
_FOLDER_BY_NAME = {name: icon for icon, names in _FOLDERS.items() for name in names.split()}


def icon_of(name: str, is_dir: bool = False) -> str:
    """The icon id of a file or folder by its name."""
    low = name.lower()
    if is_dir:
        return _FOLDER_BY_NAME.get(low) or ("hidden" if low.startswith(".") and low not in (".", "..") else "dir")
    if low.endswith(_DOUBLE):
        return "archive"
    stem, dot, ext = low.rpartition(".")
    return _BY_EXT.get(ext, "unknown") if dot and stem else "unknown"       # ".bashrc" and "README" have no extension

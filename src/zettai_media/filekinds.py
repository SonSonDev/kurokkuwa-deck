"""Classify files by extension (type shortcuts, icons, which viewer to open)."""
_EXT = {
    "image": {"jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff", "heic", "avif", "svg", "ico"},
    "video": {"mp4", "mkv", "webm", "avi", "mov", "m4v", "mpg", "mpeg", "3gp", "flv", "ogv"},
    "audio": {"mp3", "flac", "ogg", "oga", "opus", "wav", "m4a", "aac", "wma", "mid", "midi"},
    "pdf": {"pdf"},
    "comic": {"cbz", "cbr", "cb7"},
    "archive": {"zip", "7z", "tar", "gz", "tgz", "bz2", "tbz2", "xz", "txz", "rar", "deb", "iso"},
    "markdown": {"md", "markdown"},
    "html": {"html", "htm"},
    "text": {"txt", "log", "conf", "cfg", "ini", "json", "yaml", "yml", "toml", "xml", "csv", "py", "sh", "js",
             "ts", "c", "h", "cpp", "rs", "go", "java", "css", "sql", "service", "desktop"},
}
_BY_EXT = {ext: kind for kind, exts in _EXT.items() for ext in exts}
_DOUBLE = (".tar.gz", ".tar.bz2", ".tar.xz")
KINDS = tuple(_EXT) + ("other",)


def kind_of(name: str) -> str:
    """'image', 'video', 'audio', 'pdf', 'comic', 'archive', 'markdown', 'html', 'text' or 'other' (folders are not classified here)."""
    low = name.lower()
    if low.endswith(_DOUBLE):
        return "archive"
    stem, dot, ext = low.rpartition(".")  # ".bashrc" has no extension, "noext" has none either
    return _BY_EXT.get(ext, "other") if dot and stem else "other"

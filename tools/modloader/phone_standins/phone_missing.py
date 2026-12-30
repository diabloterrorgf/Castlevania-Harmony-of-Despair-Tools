"""What the stand-ins for numpy and Pillow say when they are used."""
TEXT = "it needs picture tools this app doesn't have yet"
USED = []   # (what was asked for, for the log)


class PictureTools(RuntimeError):
    pass


def refuse(library, name):
    if name.startswith("__"):   # (Python itself looks for these on an import)
        raise AttributeError(name)
    USED.append("%s.%s" % (library, name))
    raise PictureTools(TEXT)

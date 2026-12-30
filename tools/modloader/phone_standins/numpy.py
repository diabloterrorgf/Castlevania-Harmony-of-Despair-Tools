"""In numpy's place in the Android app, which doesn't have it yet (phone.py puts this folder on the path only when the
real one is missing). Importing works, using it refuses: script and item mods never get that far."""
from phone_missing import refuse


def __getattr__(name):
    return refuse("numpy", name)

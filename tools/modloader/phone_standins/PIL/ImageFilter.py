"""See ../numpy.py."""
from phone_missing import refuse


def __getattr__(name):
    return refuse("PIL.ImageFilter", name)

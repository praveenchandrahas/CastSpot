"""CastSpot: name the actors in a film frame by matching faces only against that film's own billed cast."""
__version__ = "0.1.0"

from .naming import CLOSE, FOLLOW_AT, NAME_AT, caption, is_person, name_faces  # noqa: F401,E402

__all__ = ["CastSpot", "name_faces", "is_person", "caption", "NAME_AT", "CLOSE", "FOLLOW_AT", "__version__"]


def __getattr__(name):              # the core needs numpy; the naming rules don't
    if name in ("CastSpot", "Castspot"):          # the class was Castspot in 0.1.0
        from .core import CastSpot
        return CastSpot
    raise AttributeError(name)

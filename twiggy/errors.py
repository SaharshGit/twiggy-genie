"""Errors that mean "we can't do what you asked". The API and the MCP tools each turn them into their own reply."""


class TwiggyError(Exception):
    """The message is safe to show to a user."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(TwiggyError):
    pass


class NotAllowed(TwiggyError):
    """A rule forbids it: safety, a closed restaurant, a cart limit."""


class ProfileIncomplete(TwiggyError):
    pass


class EmailTaken(TwiggyError):
    pass


class WrongLogin(TwiggyError):
    pass


class LimitReached(TwiggyError):
    """Says what ran out and when it's back, so nobody has to guess whether something is broken."""

    def __init__(self, reached: str, seconds: float, note: str = ""):
        super().__init__(f"{reached} The limit resets in {_in_words(seconds)}. {note}".strip())
        self.seconds = int(seconds) + 1


def _in_words(seconds: float) -> str:
    """Rounded up, so that trying again at that time works."""
    hours, minutes = divmod(int(seconds // 60) + 1, 60)
    parts = [f"{number} {word}{'' if number == 1 else 's'}" for number, word in ((hours, "hour"), (minutes, "minute"))
             if number]
    return " ".join(parts)

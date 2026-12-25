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

"""Errors the commerce layer raises. The API and the MCP tools each turn them into their own kind of reply."""


class CommerceError(Exception):
    """Something the caller asked for can't be done. The message is safe to show to a user."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFound(CommerceError):
    pass

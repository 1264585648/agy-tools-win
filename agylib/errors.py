"""Failures that are worded for the person using the app."""

from __future__ import annotations


def with_detail(message: str, detail: str) -> str:
    """The message followed by its technical cause, for the journal and the terminal tools."""
    return f"{message}（{detail}）" if detail else message


class UserFacingError(RuntimeError):
    """`str(error)` says what happened and what to do, in plain words.

    `detail` keeps the technical cause for the journal; the app never shows it.
    """

    def __init__(self, message: str, detail: str = "") -> None:
        super().__init__(message)
        self.detail = detail

    def for_journal(self) -> str:
        return with_detail(str(self), self.detail)

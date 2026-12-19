"""Typed errors used across the core, platform, CLI, and GUI layers."""

from __future__ import annotations


class UWIError(Exception):
    """Base class for expected, user-actionable failures."""


class ScanError(UWIError):
    """The source collection could not be scanned."""


class ManifestError(UWIError):
    """The installation manifest is missing, corrupt, or unsafe."""


class UnsupportedPlatformError(UWIError):
    """The current operating system has no supported backend."""


class PermissionDenied(UWIError):
    """A privileged operation was required but not available."""

    def __init__(self, message: str, *, needs_elevation: bool = True) -> None:
        super().__init__(message)
        self.needs_elevation = needs_elevation


class InstallConflict(UWIError):
    """A destination path is occupied by a file the app does not own."""


class ElevationError(UWIError):
    """The administrator helper could not be started or cancelled."""


class RegistrationError(UWIError):
    """A desktop-environment registration step failed."""

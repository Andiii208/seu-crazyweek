"""Project-specific exceptions."""


class KitError(RuntimeError):
    """Base error with a user-facing message."""


class AuthError(KitError):
    """CVS or ASR authentication failed."""


class ApiError(KitError):
    """A school or provider API returned an unusable response."""


class MediaError(KitError):
    """Audio extraction or probing failed."""


class ASRError(KitError):
    """Cloud ASR failed."""

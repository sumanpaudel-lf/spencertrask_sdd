class MakerError(Exception):
    status_code = 500
    code = "internal_error"


class ValidationError(MakerError):
    status_code = 400
    code = "validation_error"


class DecompositionError(MakerError):
    """The agent swarm failed to produce a usable venture graph (e.g. no Majors). Fail loud."""

    status_code = 502
    code = "decomposition_failed"

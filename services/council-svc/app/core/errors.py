class CouncilError(Exception):
    status_code = 500
    code = "internal_error"


class DiversityError(CouncilError):
    """Roster fails the diversity invariant (<min members / <min vendors). Fail closed."""

    status_code = 503
    code = "council_not_diverse"


class ValidationError(CouncilError):
    status_code = 400
    code = "validation_error"

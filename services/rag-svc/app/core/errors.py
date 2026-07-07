class RagError(Exception):
    status_code = 500
    code = "internal_error"


class GuardrailError(RagError):
    status_code = 400
    code = "guardrail_violation"


class ValidationError(RagError):
    status_code = 400
    code = "validation_error"

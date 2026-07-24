class OrchestratorError(Exception):
    """Base error for the orchestrator. Carries an HTTP status + stable machine code."""

    status_code = 500
    code = "orchestrator_error"

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class UpstreamError(OrchestratorError):
    """A downstream service returned an error or was unreachable."""

    status_code = 502
    code = "upstream_error"

    def __init__(self, service: str, detail: str):
        super().__init__(f"{service}: {detail}")
        self.service = service


class BadRequestError(OrchestratorError):
    status_code = 400
    code = "bad_request"

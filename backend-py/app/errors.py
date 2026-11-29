"""API errors: { error: { code, message, details? } } with the codes from docs/API.md."""

CODES = {
    "invalid_argument": (400, "The request is invalid."),
    "unauthenticated": (401, "Sign-in required."),
    "app_check_failed": (401, "App verification failed."),
    "tier_required": (403, "Sign in with Google to use this."),
    "not_found": (404, "Not found."),
    "not_generated": (404, "The explainer hasn't been generated yet."),
    "conflict": (409, "Already exists."),
    "quota_exceeded": (429, "Daily limit reached."),
    "rate_limited": (429, "Too many requests. Try again in a minute."),
    "upstream_error": (502, "The AI service failed. Try again."),
    "budget_exhausted": (503, "High demand. On-device features still work."),
    "maintenance": (503, "ThreadNews is being updated."),
}


class ApiError(Exception):
    def __init__(self, code: str, details: dict | None = None, message: str | None = None):
        self.code = code
        self.status, default = CODES[code]
        self.message = message or default
        self.details = details
        super().__init__(self.message)

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, **({"details": self.details} if self.details else {})}}

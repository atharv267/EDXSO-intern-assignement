"""Strict job status transition rules matching the Postgres trigger."""

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "queued": frozenset({"running", "failed", "abandoned"}),
    "running": frozenset({"succeeded", "failed", "abandoned"}),
    "succeeded": frozenset(),
    "failed": frozenset(),
    "abandoned": frozenset(),
}

TERMINAL_STATUSES: frozenset[str] = frozenset({"succeeded", "failed", "abandoned"})


class IllegalStateTransitionError(ValueError):
    def __init__(self, current: str, target: str, job_id: str) -> None:
        super().__init__(f"Illegal job transition {current} -> {target} for job {job_id}")
        self.current = current
        self.target = target
        self.job_id = job_id


def assert_legal_transition(current: str, target: str, job_id: str) -> None:
    if current == target:
        return
    if target not in ALLOWED_TRANSITIONS.get(current, frozenset()):
        raise IllegalStateTransitionError(current, target, job_id)

"""Server-side ONLY credit pricing logic.

Clients never supply credit cost; the server computes it from trusted settings.
"""

from app.config import Settings

DEFAULT_JOB_TIER = "standard_15s_fictional"

_INTERNAL_MULTIPLIERS: dict[str, int] = {
    "standard_15s_fictional": 1,
}


def compute_job_credit_cost(settings: Settings, tier: str = DEFAULT_JOB_TIER) -> int:
    multiplier = _INTERNAL_MULTIPLIERS.get(tier, 1)
    return settings.job_credit_cost * multiplier

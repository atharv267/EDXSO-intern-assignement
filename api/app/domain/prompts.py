"""Server-side ONLY proprietary prompt templates.

NEVER import this module in responses, error messages, logs, or frontend code.
"""

_SYSTEM_PROMPT_TEMPLATE = (
    "INTERNAL_PROMPT_V1::EDXSO_AD_DIRECTOR | "
    "Generate a crisp 15-second vertical product advertisement suitable for K-12 educators. "
    "Tone: clear, trustworthy, classroom-ready. Safe visuals only. "
    "Product context: {description}"
)


def build_generation_prompt(description: str) -> str:
    """Assemble the internal generation prompt exclusively on the server/worker."""
    sanitized = " ".join(description.strip().split())[:500]
    return _SYSTEM_PROMPT_TEMPLATE.format(description=sanitized)

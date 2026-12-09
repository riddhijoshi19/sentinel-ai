from sentinel_ai.evaluation.schemas import TokenUsage


def aggregate_token_usage(usages: list[TokenUsage]) -> TokenUsage:
    """Aggregate token usage; missing usage metadata stays unavailable, not zero."""
    available_usages = [u for u in usages if u.available]
    if not available_usages:
        return TokenUsage(available=False)

    return TokenUsage(
        prompt_tokens=sum(u.prompt_tokens for u in available_usages),
        completion_tokens=sum(u.completion_tokens for u in available_usages),
        total_tokens=sum(u.total_tokens for u in available_usages),
        available=True,
    )


def calculate_cost_usd(
    usage: TokenUsage,
    input_cost_per_1k: float,
    output_cost_per_1k: float,
) -> float | None:
    """Calculate USD cost from token usage, returning None if usage is unavailable."""
    if not usage.available:
        return None
    return (
        (usage.prompt_tokens / 1000.0) * input_cost_per_1k
        + (usage.completion_tokens / 1000.0) * output_cost_per_1k
    )

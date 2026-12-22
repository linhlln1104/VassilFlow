"""Pick the model of a run from what the operator declared about each model.

A strategy only ranks models the run may already use: the data policy and
``model:use`` remove a model before anything is ranked. The ranking reads
declared facts (``pricing``, ``routing.quality``, ``locality``) and nothing
measured, because the pass rates the harness records depend on which tasks a
model happened to get. The full result is kept as the reason for the choice.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

from vassilflow.models.data_policy import model_allowed

MANUAL = "manual"
STRATEGIES = ("auto", "economy", "balanced", "performance", "local_only", "custom")
# Auto steps up this ladder after a run that failed its checks.
_LADDER = ("economy", "balanced", "performance")
_MAX_CONSIDERED = 20


class ModelRoutingError(ValueError):
    """No configured model satisfies the requested strategy."""


@dataclass(frozen=True)
class ModelChoice:
    """Why a run uses its model. Names only models the caller may use."""

    strategy: str
    # The rule that ranked the models; differs from ``strategy`` for auto.
    applied: str
    model: str
    reason: str
    notes: tuple[str, ...] = ()
    considered: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def payload(self) -> dict[str, Any]:
        return {**asdict(self), "notes": list(self.notes), "considered": list(self.considered)}


def available_strategies(app_config: Any, models: Sequence[Any] | None = None) -> list[str]:
    """The strategies a chat can pick among ``models``, or none while routing is off."""
    routing = getattr(getattr(app_config, "model_policy", None), "routing", None)
    if routing is None or routing.enabled is not True:
        return []
    models = app_config.models if models is None else models
    local = any(m.locality == "local" for m in models)
    custom = any(m.name in routing.custom_order for m in models)
    return [s for s in STRATEGIES if (s != "local_only" or local) and (s != "custom" or custom)]


def default_strategy(app_config: Any) -> str:
    """The strategy for a run that names neither a model nor a strategy."""
    routing = getattr(getattr(app_config, "model_policy", None), "routing", None)
    return routing.strategy if routing is not None and routing.enabled is True else MANUAL


def model_price(model: Any) -> tuple[str, float] | None:
    """Currency and price per million tokens at three input tokens to one output token.

    A model declared local without a price costs nothing per token. ``None``
    means that the price is unknown, which is not the same as free.
    """
    raw = getattr(model, "pricing", None)
    if isinstance(raw, Mapping):
        try:
            price_in, price_out = float(raw["input_per_million"]), float(raw["output_per_million"])
        except (KeyError, TypeError, ValueError):
            return None
        if not (0 <= price_in < float("inf") and 0 <= price_out < float("inf")):
            return None
        return str(raw.get("currency") or "USD"), round((3 * price_in + price_out) / 4, 6)
    return ("", 0.0) if raw is None and getattr(model, "locality", None) == "local" else None


def _auto(signals: Mapping[str, Any]) -> tuple[str, str]:
    """The rule for one run, from the chat mode and how the last run ended."""
    if signals.get("is_plan_mode"):
        rule, reason = "performance", "auto_plan"
    elif signals.get("thinking_enabled", True):
        rule, reason = "balanced", "auto_thinking"
    else:
        rule, reason = "economy", "auto_direct"
    if signals.get("previous_verdict") == "failed" and rule != _LADDER[-1]:
        return _LADDER[_LADDER.index(rule) + 1], "auto_after_failure"
    return rule, reason


def choose_model(
    app_config: Any,
    strategy: str,
    *,
    authorized: Callable[[Sequence[str]], Sequence[str]],
    preferred: str | None = None,
    signals: Mapping[str, Any] | None = None,
) -> ModelChoice:
    """Rank the models the run may use and return the first with its reason.

    ``preferred`` wins whenever the run may use it; the strategy decides only
    when it may not. ``authorized`` filters names by the caller's permissions.
    Models it drops are left out of the explanation, so it never tells users
    about a model that is hidden from them.
    """
    if strategy not in STRATEGIES:
        raise ModelRoutingError(f"Unknown model strategy {strategy!r}.")
    signals = signals or {}
    routing = app_config.model_policy.routing
    rule, reason = _auto(signals) if strategy == "auto" else (strategy, strategy)
    names = set(authorized([m.name for m in app_config.models]))
    visible = [m for m in app_config.models if m.name in names]

    def excluded(model: Any) -> str | None:
        if not model_allowed(model, app_config) or (rule == "local_only" and model.locality != "local"):
            return "not_local"
        if model.routing is not None and not model.routing.tool_calling:
            return "no_tool_calling"
        return None

    barred = {m.name: excluded(m) for m in visible}
    usable = [m for m in visible if barred[m.name] is None]
    notes: list[str] = []
    if signals.get("needs_vision") and usable:
        seeing = [m for m in usable if m.supports_vision]
        if seeing:
            barred.update({m.name: "no_vision" for m in usable if not m.supports_vision})
            usable = seeing
        else:
            notes.append("no_vision_model")
    if not usable:
        wanted = " on local infrastructure" if "not_local" in barred.values() else ""
        raise ModelRoutingError(f"No configured model that you may use can run this{wanted} with the {strategy!r} strategy.")

    quality = {m.name: m.routing.quality if m.routing is not None else None for m in visible}
    prices = {m.name: model_price(m) for m in visible}
    currencies = {p[0] for m in usable if (p := prices[m.name]) is not None and p[1] > 0}
    comparable = len(currencies) <= 1
    order = {m.name: i for i, m in enumerate(app_config.models)}

    def cost(model: Any) -> float:
        price = prices[model.name]
        return price[1] if comparable and price is not None else float("inf")

    def strongest_first(model: Any) -> tuple:
        return (-(quality[model.name] or 0), cost(model), order[model.name])

    def cheapest_first(model: Any) -> tuple:
        return (cost(model), -(quality[model.name] or 0), order[model.name])

    pool, key = usable, strongest_first
    if rule == "economy":
        key = cheapest_first
    elif rule == "balanced":
        good = [m for m in usable if (quality[m.name] or 0) >= routing.balanced_min_quality]
        if good:
            pool, key = good, cheapest_first
        else:
            notes.append("below_balanced_quality")
    elif rule == "custom":
        rank = {name: i for i, name in enumerate(routing.custom_order)}
        pool = [m for m in usable if m.name in rank]
        if not pool:
            raise ModelRoutingError("No model in model_policy.routing.custom_order can be used for this run.")
        barred.update({m.name: "not_in_custom_order" for m in usable if m.name not in rank})
        key = lambda m: rank[m.name]  # noqa: E731
    if key is cheapest_first and len(pool) > 1:
        if not comparable:
            notes.append("prices_not_comparable")
        elif all(prices[m.name] is None for m in pool):
            notes.append("no_prices")
    if key is strongest_first and len(pool) > 1 and all(quality[m.name] is None for m in pool):
        notes.append("no_quality")

    chosen = min(pool, key=key)
    if preferred:
        pinned = next((m for m in usable if m.name == preferred), None)
        if pinned is not None:
            chosen, reason, notes = pinned, "preferred", []
        else:
            notes.append("preferred_unavailable")
    ranked = sorted(visible, key=lambda m: (m.name != chosen.name, barred[m.name] is not None, order[m.name]))
    considered = tuple(
        {
            "model": m.name,
            "quality": quality[m.name],
            "price": prices[m.name][1] if prices[m.name] is not None else None,
            "currency": (prices[m.name][0] or None) if prices[m.name] is not None else None,
            "local": m.locality == "local",
            "excluded": barred[m.name],
        }
        for m in ranked[:_MAX_CONSIDERED]
    )
    return ModelChoice(strategy=strategy, applied=rule, model=chosen.name, reason=reason, notes=tuple(notes), considered=considered)

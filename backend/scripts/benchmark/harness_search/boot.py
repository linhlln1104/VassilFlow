"""The Gateway of one benchmark arm: the product's own app, on a port of its own.

``H2_BENCH_ARM=best_of_n`` replaces the experiment loop by plain runs and one
anonymous choice. Copies, evidence, selector, checks, caps and cost records stay
those of the product, so both sides are measured by the same code.
"""

from __future__ import annotations

import os
from typing import Any

import app.gateway.harness_search as service
from app.gateway.app import app as application

N = int(os.environ.get("H2_BENCH_N", "4"))


def best_of(base: type, n: int = N) -> type:
    class BestOfN(base):
        """n runs of the unmodified agent, then the product's blind selector over what they left."""

        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.lens = ""
            self.base_labels = [f"base{i}" for i in range(1, n + 1)]
            self.result["best_of"] = n

        async def _focused(self) -> list[str]:
            return []

    return BestOfN


if os.environ.get("H2_BENCH_ARM") == "best_of_n":
    service.Experiment = best_of(service.Experiment)

__all__ = ["application", "best_of"]

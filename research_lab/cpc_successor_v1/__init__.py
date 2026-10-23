"""CPC successor decision core.

This package is deliberately separate from ``alpha_program_v1``.  It has no
exchange, queue, V4, filesystem or network imports; promotion is a later,
explicit phase.
"""

from .decision import DECISION_VERSION, evaluate_setup

__all__ = ["DECISION_VERSION", "evaluate_setup"]

"""Grounded or not: check which parts of an AI answer a reference document supports."""
from .core import check, missing_facts, overall
from .gate import assert_grounded

__all__ = ["assert_grounded", "check", "missing_facts", "overall"]

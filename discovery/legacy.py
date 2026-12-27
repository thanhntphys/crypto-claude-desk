"""Use the repository's original indicator and paper rules without opening its ledger."""

import sys
from .store import ROOT

sys.path.insert(0, str(ROOT / "mcp-servers"))
from indicators import wilder_rsi, wilder_smooth
from paper_engine import POLICIES, barrier

__all__ = ["wilder_rsi", "wilder_smooth", "POLICIES", "barrier"]

"""Headlines on the live page of 26 December 2026 that PRAMAAN wrongly warned about, and real contradictions beside them."""
import numpy as np

from pramaan.claims import shared_names
from pramaan.stance import _guard

CONTRADICTS = np.array([0.0, 0.1, 0.9])


def test_two_backed_companies_share_no_name():
    straive = "EQT-backed AI services firm Straive files for ₹3,000 crore IPO in India"
    assert shared_names(straive, "Carlyle-backed Quest Global files for $1.2 billion IPO.") == 0
    assert shared_names(straive, "Straive, backed by EQT, seeks ₹3,000 crore.") == 1


def test_a_direction_word_alone_is_no_contradiction():
    review = "Trump's offshoring review puts India's fast-growing GCC industry in focus"
    agrees = "US President Donald Trump's latest move has put India's nearly $100 billion Global Capability Centre industry under scrutiny."
    assert _guard(review, agrees, CONTRADICTS, np.array([0.04, 0.66, 0.30]), 0.62)[0] == "neutral"


def test_real_contradictions_stay():
    assert _guard("Nifty rises after RBI decision", "Nifty falls after RBI decision", CONTRADICTS, np.array([0.02, 0.08, 0.90]), 0.9)[0] == "contradicts"
    assert _guard("SEBI approves the merger", "SEBI rejected the merger", CONTRADICTS, np.array([0.2, 0.4, 0.4]), 0.9)[0] == "contradicts"
    assert _guard("Infosys profit rose 5%", "Infosys profit rose 2%", CONTRADICTS, np.array([0.2, 0.4, 0.4]), 0.9)[0] == "contradicts"

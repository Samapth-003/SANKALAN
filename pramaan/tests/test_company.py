"""Company headlines against the company's own announcements."""
import pytest

from pramaan import company, models
from pramaan.claims import rule_kind
from pramaan.sankalan import with_announcement

NEEDS_MODELS = pytest.mark.skipif(not (models.FOLDER / "nli" / "model.onnx").is_file(), reason="the model files are not here: see training/get_models.py")
GRASIM = {"company": "Grasim Industries Limited", "exchange": "NSE", "url": "https://nsearchives.nseindia.in/1.pdf", "published": "2026-12-25T00:16:00+05:30",
          "text": "Grasim Industries Limited announces that its Finance Committee approved the proposed issuance of Non-Convertible Debentures "
                  "aggregating up to Rs. 1,380 crores on a private placement basis to Asian Development Bank."}
CHALET = GRASIM | {"company": "Chalet Hotels Limited", "text": "Chalet Hotels Limited has executed binding documents for the proposed acquisition of Six Senses Vana "
                                                               "in Dehradun for Rs. 479 crore."}


def test_only_the_same_amount_of_money_counts():
    text = "The contract value is Rs. 5,600.99 Crores, to be completed in 24 months at 8.18%."
    assert company.same_figure("Shares jump 17% on ₹5,600 crore project win", text, 0.7) == "₹5,600 crore"
    assert company.same_figure("Shares jump on ₹5,900 crore project win", text, 0.7) is None
    assert company.same_figure("Bonds pay 8.18% for 24 months", text, 0.9) is None  # rates and times are too often the same by chance
    assert company.same_figure("Yard bags ₹750 crore order", "The value is between Rs. 751 crore and Rs. 1,500 crore.", 0.9) is None
    assert company.same_figure("Firm wins $5,600 crore project", text, 0.7) is None


@pytest.mark.parametrize("text", ["Rs.1035 Crore", "Rs. 1,035 crore", "Rs1035 crore", "INR 1035 crore", "INR1,035 crore", "₹1,035 crore"])
def test_rupees_are_read_with_and_without_a_space(text):
    assert company.same_figure("BEL bags fresh orders worth ₹1,035 crore", f"Received orders worth {text} since the last disclosure.", 0.45) == "₹1,035 crore"


def test_a_round_figure_needs_a_closer_subject():
    text = "The company issued commercial papers worth Rs. 100 Crores."
    assert company.same_figure("Company to build a ₹100 crore plant", text, 0.5) is None
    assert company.same_figure("Company issues commercial paper of ₹100 crore", text, 0.8)


def test_the_sentence_names_the_day_in_india_and_keeps_other_websites():
    own = ("figure", GRASIM, "₹1,380 crore")
    assert (with_announcement("Partially Verified. Supported by NDTV Profit.", own)
            == "Partially Verified. The company's own NSE announcement of 25 December gives the same figure, ₹1,380 crore. Supported by NDTV Profit.")
    assert with_announcement("Unverified. No other website on the list confirms or contradicts this headline.", ("confirms", GRASIM, None)) \
        == "Verified. The company's own NSE announcement of 25 December confirms it."
    assert with_announcement("Verified. Supported by CNBC, BBC.", own).startswith("Verified. The company's own")


def test_the_month_of_may_is_no_prediction():
    assert rule_kind("Govt extends full-capacity mandate for Tata Power's Mundra plant till May") is None
    assert rule_kind("RBI may cut rates") == "prediction"


@NEEDS_MODELS
def test_headlines_against_announcements():
    assert company.check("Chalet Hotels to acquire Six Senses Vana in Dehradun for ₹479 crore", [CHALET])[0] == "confirms"
    assert company.check("Grasim Industries plans to raise up to ₹1,380 crore from ADB via NCD issue", [GRASIM])[0] == "figure"
    assert company.check("Chalet Hotels to acquire Six Senses Vana in Dehradun for ₹579 crore", [CHALET]) is None
    assert company.check("Chalet Hotels shares fall 4%", [CHALET]) is None
    assert company.check("Chalet Hotels shares fall 4%", []) is None

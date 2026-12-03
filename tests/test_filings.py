"""Publication dates are feed metadata, not dates inferred from PDF tables."""
import os
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from sankalan.common import IST
from sankalan.extract import collect
from sankalan.filings import parse_pages, parse_pdf

OFFICIAL = ("https://www.ril.com/sites/default/files/2026-10/"
            "30102026_Media%20Release_RIL_Q2_FY2026-27_Financial_and_Operational_Performance.pdf")
EXCHANGE_URL = "https://nsearchives.nseindia.com/corporate/RELIANCE_results.pdf"
REVENUE = "revenue_from_operations"
PROFIT = "profit_after_tax_including_share_of_associates"
OWNERS = "profit_attributable_to_owners"
HEADER = "                                                   Quarter Ended                             Half Year Ended                          Year Ended"
DATES = "                                            30th Sep’26     30th Jun’26     30th Sep’25     30th Sep’26     30th Sep’25     31st Mar’26"

def line(label, *numbers):
    return f"{label:<44}" + "".join(f"{str(n):^11}" + " "*5 for n in numbers)

def fixtures():
    return ["\n".join([
        "Reliance Industries Limited",
        "UNAUDITED CONSOLIDATED FINANCIAL RESULTS FOR THE QUARTER / HALF YEAR ENDED 30TH SEPTEMBER, 2026",
        "(₹ in crore, except per share data and ratios)",
        HEADER, "Particulars", DATES, "Income",
        line("Value of Sales & Services (Revenue)","362,268","340,257","283,548","702,525","556,800","1,175,919"),
        line("Less: GST Recovered","29,407","28,407","24,650","57,814","49,242","100,244"),
        line("Revenue from Operations","332,861","311,850","258,898","644,711","507,558","1,075,675"),
        line("Other Income","5,793","6,550","4,482","12,343","8,767","56,965"),
        line("Total Income","338,654","318,400","263,380","657,054","516,325","1,132,640"),
        "Profit After Tax and Share of Profit / (Loss) of",
        line("","29,550","23,196","22,092","52,746","52,875","95,754"),
        "Associates and Joint Ventures",
        "Other Comprehensive Income",
        "Net Profit attributable to:",
        line("a) Owners of the Company","25,548","20,946","18,165","46,494","45,159","80,775"),
        line("b) Non-Controlling Interest","4,002","2,250","3,927","6,252","7,716","14,979"),
    ]),"\n".join([
        HEADER,"Particulars", DATES,
        "Earnings per equity share (Face Value of ₹ 10/-)",
        "(Not Annualised for the quarter/half year)",
        line("a) Basic (in ₹)","18.88","15.48","13.42","34.36","33.37","59.69"),
    ])]

class StructuredFilings(unittest.TestCase):
    def test_correct_period_scope_and_metric_citations(self):
        result = parse_pages(["Cover page: headline gross revenue ₹362268 crore", *fixtures()], OFFICIAL+"#page=2")
        self.assertEqual(result["period_end"], "2026-09-30")
        self.assertEqual(result["scope"], "consolidated")
        self.assertEqual(result["currency"], "INR")
        self.assertEqual(result["metrics"][REVENUE],
                         dict(value="332861",unit="crore",page=2,source_url=OFFICIAL+"#page=2"))
        self.assertEqual(result["metrics"][PROFIT]["value"], "29550")
        self.assertEqual(result["metrics"][OWNERS]["value"], "25548")
        self.assertEqual(result["metrics"]["basic_eps"],
                         dict(value="18.88",unit="per_share",page=3,source_url=OFFICIAL+"#page=3"))
        self.assertNotIn("published_at",result)
        self.assertNotIn("impact_hypothesis",result)

    def test_rejects_wrong_scope_wrong_period_and_wrong_issuer(self):
        a,b = fixtures()
        for bad in [a.replace("CONSOLIDATED","STANDALONE"), a.replace("30TH SEPTEMBER","30TH JUNE"),
                    a.replace("Reliance Industries Limited","Reliance Infrastructure Limited"),
                    a.replace("in crore","in lakh"), a.replace("332,861","332,862"),
                    a.replace("332,861","       ")]:
            with self.subTest(bad=bad[:120]):
                self.assertIsNone(parse_pages([bad,b],OFFICIAL))

    def test_rejects_duplicate_table_untrusted_source_and_non_pdf(self):
        a,b = fixtures()
        self.assertIsNone(parse_pages([a,b,a,b],OFFICIAL))
        self.assertIsNone(parse_pages([a,b],"https://ril.com.example.org/cover.pdf"))
        self.assertIsNone(parse_pdf(b"<html>Not a PDF</html>",OFFICIAL))
        self.assertIsNone(parse_pdf(b"%PDF-malformed",OFFICIAL))

    def test_does_not_take_eps_from_another_reporting_period(self):
        a,b = fixtures()
        bad = b.replace("Sep’26","Dec’26")
        result = parse_pages([a,bad],OFFICIAL)
        self.assertEqual(result["metrics"][REVENUE]["value"],"332861")
        self.assertNotIn("basic_eps",result["metrics"])

    @unittest.skipUnless(os.getenv("SANKALAN_RELIANCE_TEST_PDF"), "original PDF not provided")
    def test_verified_pdf_and_timed_exchange_pipeline(self):
        pdf=Path(os.environ["SANKALAN_RELIANCE_TEST_PDF"]).read_bytes()
        result=parse_pdf(pdf,OFFICIAL)
        self.assertEqual(result["metrics"][REVENUE]["value"],"332861")
        self.assertEqual(result["metrics"][REVENUE]["page"],23)
        self.assertEqual(result["metrics"][PROFIT]["value"],"29550")
        self.assertEqual(result["metrics"][OWNERS]["value"],"25548")
        self.assertEqual(result["metrics"]["basic_eps"]["page"],24)
        now=datetime(2026,10,30,21,45,tzinfo=IST)
        job=dict(kind="nse",label="NSE",url="https://www.nseindia.com/api/corporate-announcements",
                 region="India",role="primary")
        payload=b'''[{"attchmntFile":"https://nsearchives.nseindia.com/corporate/RELIANCE_results.pdf",
                     "symbol":"RELIANCE","exchdisstime":"30-Oct-2026 21:32:55",
                     "desc":"Financial results","attchmntText":"Consolidated financial results for the quarter."}]'''
        with patch("sankalan.extract.fetch",side_effect=[(payload,job["url"]),(pdf,EXCHANGE_URL)]), \
             patch("sankalan.extract.page_allowed",return_value=True):
            item,=collect(job,now)
        self.assertEqual(item.results["metrics"][REVENUE]["source_url"],EXCHANGE_URL+"#page=23")
        self.assertEqual(item.raw_time,"30-Oct-2026 21:32:55")

"""Which tier an outlet belongs to, and which outlets count toward coverage."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from outlets import OutletTiers  # noqa: E402

TIERS = OutletTiers({"outlet_tiers": [
    {"name": "Official", "counts": True, "outlets": ["Federal Register, federalregister.gov", "stb.gov"]},
    {"name": "Trade press", "counts": True, "outlets": ["FreightWaves, freightwaves.com", "Trains, trains.com"]},
    {"name": "Local", "outlets": ["WTMJ, wtmj.com"]},
    {"name": "Republisher", "outlets": ["MSN, msn.com", "Yahoo Finance, finance.yahoo.com"]},
]})
GN = "https://news.google.com/x"


def test_outlet_is_found_by_name_without_its_section():
    assert TIERS.tier("FreightWaves – Intermodal", GN) == "Trade press"
    assert TIERS.tier("freightwaves", GN) == "Trade press"


def test_outlet_is_found_by_web_address():
    assert TIERS.tier("www.trains.com", GN) == "Trade press"
    assert TIERS.tier("Some new name", "https://www.freightwaves.com/news/a") == "Trade press"
    assert TIERS.tier("Some new name", "https://prod.stb.gov/a") == "Official"


def test_similar_address_is_not_a_match():
    assert TIERS.tier("x", "https://notfreightwaves.com/a") is None


def test_named_publisher_beats_the_site_that_carries_it():
    assert TIERS.tier("FreightWaves", "https://www.msn.com/a") == "Trade press"


def test_unlisted_outlet_has_no_tier():
    assert TIERS.tier("Morning Something", GN) is None


def test_one_outlet_under_two_names_is_the_same_outlet():
    assert TIERS.key("FreightWaves", GN) == TIERS.key("freightwaves.com", GN)
    assert TIERS.key("Unknown A", GN) != TIERS.key("Unknown B", GN)


def test_coverage_counts_each_outlet_once_and_only_in_counting_tiers():
    outlets = [("FreightWaves", GN), ("freightwaves.com", GN), ("Trains", GN), ("WTMJ", GN), ("MSN", GN), ("Unknown", GN)]
    assert TIERS.coverage(outlets) == 2


def test_best_tier_of_several_outlets():
    assert TIERS.best([("MSN", GN), ("Trains", GN), ("Unknown", GN)]) == ("Trade press", "Trains")
    assert TIERS.best([("Unknown", GN)]) == (None, "Unknown")


def test_feeds_yaml_lists_no_outlet_in_two_places():
    config = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))
    names = [n.strip().lower() for t in config["outlet_tiers"] for line in t["outlets"] for n in line.split(",")]
    assert sorted(names) == sorted(set(names))
    assert [t["name"] for t in config["outlet_tiers"] if t.get("counts")] == ["Official", "Trade press", "Major news"]

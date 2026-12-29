"""Runs the whole collector on small feeds written for each test."""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import collect  # noqa: E402

CONFIG = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))
NOW = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)


@pytest.fixture
def run(tmp_path, monkeypatch):
    """run(items, **source options) -> the review page's data.
    Google News links are used because the collector never opens those pages."""
    monkeypatch.setattr(collect, "ROOT", tmp_path)

    def _run(items, **source):
        rows = "".join(
            f"<item><title>{escape(title)}</title><link>https://news.google.com/{i}</link>"
            f"<pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate><description>{escape(summary)}</description></item>"
            for i, (title, summary) in enumerate(items)
        )
        (tmp_path / "test.xml").write_text(
            f'<rss version="2.0"><channel><title>t</title>{rows}</channel></rss>', encoding="utf-8")
        config = {**CONFIG, "sources": [{"name": "Test", "url": "unused", **source}]}
        (tmp_path / "feeds.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
        return collect.run(NOW, tmp_path)

    return _run


def titles(output):
    """What the page shows with its North America switch on."""
    return [s["title"] for s in output["stories"] if not s["outside_na"]]


def held_back(output):
    """What switching North America off adds, and why each was held back."""
    return [(s["title"], s["outside_na"]) for s in output["stories"] if s["outside_na"]]


RATES = "Domestic intermodal rates to rise further despite flat demand forecast"
MUSEUM = "Hanson will be new Lake Superior Railroad Museum director"
EU = "New EU rules would allow larger trucks on cross-border routes"


def test_high_impact_story_without_a_summary_leads(run):
    out = run([(MUSEUM, "The museum in Duluth has a new leader."), (RATES, "")])
    assert titles(out) == [RATES, MUSEUM]


def test_stories_carry_impact_labels(run):
    story = run([(RATES, "")])["stories"][0]
    assert "Rates & capacity" in story["impact"]
    assert "IMCs & 3PLs" in story["affects"]
    assert story["rank_score"] == 2 * story["impact_score"] + story["topic_score"]


def test_overseas_story_is_held_back_for_the_switch(run):
    out = run([(EU, ""), (RATES, "")])
    assert titles(out) == [RATES]
    assert held_back(out) == [(EU, "Overseas")]


def test_other_noise_is_filtered_whatever_the_switch_says(run):
    title = "2 injured in multi-vehicle crash near Melbourne intermodal terminal"
    out = run([(title, "")])
    assert out["stories"] == []
    assert out["filtered"][0]["reason"] == "Police & traffic"


def test_held_back_story_never_joins_a_north_american_group(run):
    out = run([("New rail terminal opens near Chicago yard", ""), ("New rail terminal opens near Hamburg Germany yard", "")])
    assert titles(out) == ["New rail terminal opens near Chicago yard"]
    assert len(held_back(out)) == 1


def test_story_mentioning_iana_is_never_filtered(run):
    title = "Intermodal Association of North America speaker joins Rotterdam police panel"
    assert titles(run([(title, "")])) == [title]


def test_trusted_source_skips_noise_and_exclude_keywords(run):
    title = "Passenger carrier rule amended after China crash"
    assert titles(run([(title, "")])) == []
    assert titles(run([(title, "")], trusted=True)) == [title]


def test_source_exclude_any_drops_its_own_boilerplate(run):
    items = [("Agency Information Collection Activities; Extension", ""), ("Rail Rate Rule", "")]
    assert titles(run(items, trusted=True, exclude_any=["information collection"])) == ["Rail Rate Rule"]


def test_page_gets_member_groups_for_its_filter(run):
    assert run([(RATES, "")])["member_groups"] == [g["name"] for g in CONFIG["member_groups"]]


KNIFE = "Kitchen knife found in restroom trash can, Louisville Kentucky"


def test_every_source_needs_a_north_american_angle_unless_it_opts_out(run):
    title = "Port yard occupancy reaches 80%, congestion threatens surcharges"
    out = run([(title, "")])
    assert titles(out) == []
    assert held_back(out) == [(title, "No North American angle")]
    assert titles(run([(title, "")], north_america_only=False)) == [title]


def test_story_without_a_freight_signal_is_set_aside_not_dropped(run):
    out = run([(KNIFE, "A business near Intermodal Drive in the US."), (RATES, "")])
    assert {s["title"]: s["unlikely"] for s in out["stories"]} == {KNIFE: True, RATES: False}


def test_trusted_and_iana_stories_are_never_set_aside(run):
    assert run([("Fees for Licensing Services", "")], trusted=True)["stories"][0]["unlikely"] is False
    assert run([("Intermodal Association of North America names board", "")])["stories"][0]["unlikely"] is False


def test_group_with_one_freight_story_is_not_set_aside(run):
    out = run([("Kentucky Louisville riverfront yard expansion approved", ""),
               ("Kentucky Louisville riverfront rail yard expansion approved", "")])
    assert [s["unlikely"] for s in out["stories"]] == [False]


# ---------- a blocked source keeps its earlier stories ----------

def test_blocked_source_keeps_its_earlier_stories(run, monkeypatch):
    run([(RATES, "")])
    monkeypatch.setattr(collect, "fetch_feed", lambda source, fixtures: (None, "HTTP 503"))
    out = run([])
    assert titles(out) == [RATES]
    assert out["feeds"][0]["ok"] is False
    assert out["feeds"][0]["kept"] == 1


def test_kept_stories_still_expire(run, monkeypatch):
    run([(RATES, "")])
    monkeypatch.setattr(collect, "fetch_feed", lambda source, fixtures: (None, "HTTP 503"))
    monkeypatch.setattr(sys.modules[__name__], "NOW", NOW + timedelta(days=6))
    assert titles(run([])) == []


def test_two_blocked_runs_in_a_row_still_keep_stories(run, monkeypatch):
    run([(RATES, "")])
    monkeypatch.setattr(collect, "fetch_feed", lambda source, fixtures: (None, "HTTP 503"))
    run([])
    assert titles(run([])) == [RATES]


def test_story_a_working_source_no_longer_lists_is_not_kept(run):
    run([(RATES, "")])
    assert titles(run([(MUSEUM, "")])) == [MUSEUM]


def _with_publishers(run, tmp_path, monkeypatch, rows):
    """Like run(), for stories whose feed names each publisher."""
    real = collect.read_entry
    names = iter(rows)
    monkeypatch.setattr(collect, "read_entry", lambda e, s: {**real(e, s), "publisher": next(names)[1]})
    return run([(title, "") for title, _ in rows])


def test_story_carries_its_tier_and_coverage(run, tmp_path, monkeypatch):
    title = "BNSF opens new intermodal ramp near Chicago"
    out = _with_publishers(run, tmp_path, monkeypatch,
                           [(title, "MSN"), (title, "FreightWaves"), (title, "freightwaves.com"), (title, "Reuters")])
    [story] = out["stories"]
    assert (story["tier"], story["tier_from"]) == ("Trade press", "FreightWaves")
    assert story["coverage"] == 2
    assert len(story["also"]) == 2  # FreightWaves under its web address isn't another outlet
    assert [t["name"] for t in out["outlet_tiers"]][:2] == ["Official", "Trade press"]


def test_authority_does_not_change_the_default_order(run, tmp_path, monkeypatch):
    out = _with_publishers(run, tmp_path, monkeypatch, [(MUSEUM, "FreightWaves"), (RATES, "MSN")])
    assert titles(out) == [RATES, MUSEUM]


def test_story_carries_link_labels_without_changing_its_score(run):
    [story] = run([("BNSF adds drayage service near Chicago", "")])["stories"]
    assert {"BNSF", "Drayage", "Chicago"} <= set(story["link_labels"])
    assert story["rank_score"] == 2 * story["impact_score"] + story["topic_score"]

"""Headlines here are real ones the feed collected in December 2026."""
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from impact import FreightSignal, ImpactScorer, NoiseFilter, words_pattern  # noqa: E402

CONFIG = yaml.safe_load((ROOT / "feeds.yaml").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def scorer():
    return ImpactScorer(CONFIG)


@pytest.fixture(scope="module")
def noise():
    return NoiseFilter(CONFIG)


# ---------- word matching ----------

def test_all_caps_words_match_exact_case_only():
    pattern = words_pattern(["US"])
    assert pattern.search("New US rule")
    assert not pattern.search("tell us more")


def test_words_ending_in_punctuation_match():
    assert words_pattern(["U.S."]).search("in the U.S. market")


def test_plurals_match():
    assert words_pattern(["tariff"]).search("Tariffs return")


def test_no_words_means_no_pattern():
    assert words_pattern([]) is None


# ---------- impact ----------

@pytest.mark.parametrize("title, category", [
    ("Domestic intermodal rates to rise further despite flat demand forecast", "Rates & capacity"),
    ("Norfolk Southern to roll out new intermodal services in January", "Service changes"),
    ("FRA finalizes crew rule targeting Mexico border rail delays, cargo theft", "Rules & deadlines"),
    ("Intermodal: Tariffs and port fees return to focus as shipping enters 2027", "Tariffs & customs"),
    ("West Coast import surge strains Chicago intermodal terminals", "Disruptions & labor"),
    ("Qualification and Certification of Locomotive Engineers and Conductors; English Language Proficiency", "Rules & deadlines"),
    ("Oregon Allows 12-Hour Driving Limits for Qualifying Intrastate Truckers", "Rules & deadlines"),
    ("Teamsters Canada Rail Conference says it is at impasse in negotiations with CN", "Disruptions & labor"),
    ("Hub Group stock sinks 20% as auditor EY exits amid accounting turmoil", "Big moves at major carriers"),
    ("November intermodal volumes post strong annual gains, reports IANA", "Demand & volumes"),
])
def test_headline_gets_its_impact_category(scorer, title, category):
    assert category in scorer.score(title, "").categories


@pytest.mark.parametrize("title", [
    "US strikes on Havana put Caribbean shipping and Cuban supply chains on alert",
    "Coast Guard conducts a Multi-Agency Strike Force container inspection",
    "US Forces Strike, Disable Panama-Flagged Cargo Ship in Gulf of Oman",
    "Logistics Property Company closes 431,000-square-foot industrial lease in Oak Forest",
    "CSX unveils 200th anniversary locomotive",
    "Hanson will be new Lake Superior Railroad Museum director",
    "Fed holds interest rates steady",
    "How Much Fuel A Freight Train Burns Crossing America",
])
def test_stories_without_member_impact_score_zero(scorer, title):
    assert scorer.score(title, "").score == 0


def test_summary_match_counts_half_of_a_headline_match(scorer):
    text = "Truckload spot rates climb"
    assert scorer.score("Weekly freight recap", text).score == scorer.score(text, "").score / 2


def test_member_groups_are_labeled(scorer):
    assert "Truckers & drayage" in scorer.score("Truckload carriers racing toward more rate hikes", "").groups


def test_member_groups_start_out_equal():
    assert {g["weight"] for g in CONFIG["member_groups"]} == {1}


def test_raising_a_group_weight_raises_its_stories():
    config = {**CONFIG, "member_groups": [
        {**g, "weight": 2 if g["name"] == "Truckers & drayage" else 1} for g in CONFIG["member_groups"]]}
    title = "Truckload carriers racing toward more rate hikes"
    assert ImpactScorer(config).score(title, "").score == 2 * ImpactScorer(CONFIG).score(title, "").score


def test_config_without_impact_block_scores_zero():
    assert ImpactScorer({}).score("Intermodal rates rise", "").score == 0


# ---------- noise ----------

@pytest.mark.parametrize("title, reason", [
    ("Landstar System, Inc. (LSTR.ZY) | Stock Price & Latest News | Reuters", "Stock pages"),
    ("Log-In Logistica Intermodal SA Market Cap – BMFBOVESPA:LOGN3", "Stock pages"),
    ("Knight-Swift Transportation Holdings Inc. Class A Common Stock Stock, KNX", "Stock pages"),
    ("3 Trucking Dividend Stocks That Could Benefit From Higher Freight Rates in 2027", "Stock pages"),
    ("Road closures, heavy police presence near WPB Intermodal, West Palm Beach FL", "Police & traffic"),
    ("2 injured in multi-vehicle crash in Brampton", "Police & traffic"),
    ("Body found at the Intermodal Station in downtown Milwaukee", "Police & traffic"),
    ("34-year-old discovered dead at Milwaukee Intermodal Station on Christmas Day", "Police & traffic"),
    ("Officer assists disabled truck on I-88 eastbound, Aurora IL", "Police & traffic"),
    ("Freight Trucking Market Growth, Share and Trends", "Ads & market reports"),
    ("Road closures disrupt bus routes near intermodal hub, Belle Glade FL", "Police & traffic"),
    ("New EU rules would allow larger trucks on cross-border routes", "Overseas"),
    ("Port congestion seen to ease after launch of Parañaque Container Exchange", "Overseas"),
    ("Durban port vessel backlog falls to eight, but recovery may take until March 2027", "Overseas"),
    ("Paradip Port Opens New Terminal To Tackle Rake Shortage, Ease Congestion", "Overseas"),
    ("Maersk lowers intermodal fuel fees in the UK and Ireland", "Overseas"),
    ("Melbourne intermodal terminal gets biosecurity approval", "Overseas"),
    ("China's Xi'an operates over 6,000 China-Europe freight trains this year", "Overseas"),
])
def test_noise_is_filtered_with_a_reason(noise, title, reason):
    assert noise.reason(title, "") == reason


@pytest.mark.parametrize("title", [
    "Hub Group stock sinks 20% as auditor EY exits amid accounting turmoil",
    "Norfolk Southern stock: STB accepts merger applications",
    "Hub Group (HUBG) Resets Credit Terms As Restatement Risks Test Its Undervalued Narrative",
    "FRA finalizes crew rule targeting Mexico border rail delays, cargo theft",
    "Union Pacific derailment closes main line, police say",
    "Truck driver shortage: police enforcement of English rule sidelines drivers, FMCSA says",
    "Freight Right warns of potential year-end surge in China–US freight rates",
    "12-week Trigon strike at Prince Rupert port ends",
    "Red Sea diversions keep Asia container rates high",
    "China tariffs to rise on January 1",
    "Domestic intermodal rates to rise further despite flat demand forecast",
    "Wabtec, Mexican freight provider sign $370M agreement",
])
def test_useful_stories_are_kept(noise, title):
    assert noise.reason(title, "") is None


def test_north_american_angle_in_the_summary_keeps_an_overseas_headline(noise):
    title = "Tianjin port strike enters second week"
    assert noise.reason(title, "") == "Overseas"
    assert noise.reason(title, "Sailings to Los Angeles are delayed.") is None


def test_overseas_outlet_counts_as_overseas(noise):
    title = "New terminal operator named"
    assert noise.reason(title, "", outlet="RailFreight.com") == "Overseas"
    assert noise.reason(title, "") is None


# ---------- broad searches must show a North American angle ----------

@pytest.mark.parametrize("title, outlet", [
    ("Ctg Port yard occupancy reaches 80%, congestion threatens vessel surcharges", "The Business Standard"),
    ("Essar Ports signs 30-year deal to build cargo terminal at Kandla", "CNBC TV18"),
    ("Protesters call off Chattogram Port strike", "New Age BD"),
    ("Agencies review port congestion, cargo handling rules", "Manila Standard"),
])
def test_broad_search_drops_stories_with_no_north_american_angle(noise, title, outlet):
    assert noise.reason(title, "", outlet, north_america_only=True) == "No North American angle"


@pytest.mark.parametrize("title, outlet", [
    ("US, China again agree to extend tariff, port fee truce to July 2027", "BigGo Finance"),
    ("12-week Trigon strike at Prince Rupert port ends", "Anywhere News"),
    ("Punjabi Truckers Face Hardship After California CDL Crackdown", "India Currents"),
    ("$13M cargo theft case reveals how crews targeted trucks", "FreightWaves"),
    ("Senator warns of rail and port strikes in 2027 as cabinet gains new powers", "Western Standard"),
])
def test_broad_search_keeps_north_american_stories(noise, title, outlet):
    assert noise.reason(title, "", outlet, north_america_only=True) is None


# ---------- "intermodal" alone isn't enough ----------

@pytest.fixture(scope="module")
def signal():
    return FreightSignal(CONFIG)


@pytest.mark.parametrize("title, summary", [
    ("Kitchen knife found in restroom trash can, Louisville KY",
     "Officers responded to a business near Intermodal Drive."),
    ("WTMJ Conversations: Barry Levenson, Founder of the National Mustard Museum",
     "The museum houses the largest collection of mustard and related memorabilia"),
    ("Christmas tree collection begins today", ""),
    ("Gov.-elect David Crowley lists record as he leaves Milwaukee County executive post",
     "34-year-old discovered dead at Milwaukee Intermodal Station on Christmas Day"),
    ("Spokane Giving Machines not on pace to match last year's donations",
     "Spokane Intermodal Center · Spokane, Washington"),
    ("Intermodal Parking Garage set to become automated", ""),
])
def test_intermodal_alone_is_not_a_freight_signal(signal, title, summary):
    assert not signal.present(title, summary)


@pytest.mark.parametrize("title, outlet", [
    ("Record US West Coast imports test the limits of inland rail networks", ""),
    ("Intermodal sets another US record in November", "Trains Magazine"),
    ("Intermodal sets another US record in November", "FreightWaves – Intermodal"),
    ("Hapag-Lloyd selects TRAC Intermodal in the Denver/Salt Lake City and Oakland markets", ""),
    ("EMP/UMAX Empty Ingate Suspension: Englewood, TX", ""),
    ("Schneider touts first-year success of Fast Track", ""),
    ("Northwest Seaport Alliance resets fuel surcharges from 26 December", ""),
    ("Feds continue crackdown on non-domiciled CDL holders", ""),
])
def test_freight_stories_have_a_signal(signal, title, outlet):
    assert signal.present(title, "", outlet)


def test_without_a_signal_list_everything_passes():
    assert FreightSignal({}).present("Christmas tree collection begins today", "")


def test_section_name_after_a_dash_is_ignored_for_outlets(noise):
    assert noise.reason("Volumes climb", "", "FreightWaves – Intermodal", north_america_only=True) is None


def test_domestic_intermodal_counts_as_north_american(noise):
    title = "Domestic intermodal rates to rise further despite flat demand forecast"
    assert noise.reason(title, "", "Some Site", north_america_only=True) is None


@pytest.mark.parametrize("title", [
    "LA Import Surge in December Could Stretch Peak Into Q1",
    "Cold Chain offers a measured response to UP-NS merger",
    "NS: Intermodal Network Improvements Coming in January",
    "How many truckers have failed the English test? More than 36,000, Duffy says",
    "Shippers Panic as Tender Rejections Jump Before Christmas",
])
def test_north_american_freight_terms_count_without_a_place(noise, title):
    assert noise.reason(title, "", "Some Site", north_america_only=True) is None


# ---------- original link labels ----------

from impact import LinkLabels  # noqa: E402

LABELS = LinkLabels(CONFIG)


@pytest.mark.parametrize("text,expected", [
    ("Port of New York and New Jersey sets a volume record", {"PANYNJ", "Marine_Port"}),
    ("Hapag-Lloyd and Maersk adjust Gemini network", {"Hapag_Lloyd", "Maersk", "Marine_SSL"}),
    ("Union Pacific, Norfolk Southern refile merger application", {"Union_Pacific", "Norfolk_Southern", "M_A"}),
    ("FMC to probe truck appointments, gate fees at SoCal ports", {"FMC", "Apointments", "SoCal", "Marine_Port"}),
    ("Truckload spot rates climb as imports surge", {"Truckload", "Imports"}),
])
def test_link_labels_match_what_a_story_is_about(text, expected):
    assert expected <= set(LABELS.found(text))


@pytest.mark.parametrize("text,label", [
    ("Rail volumes rise, China.org.cn reports", "CN"),
    ("Railroad reports data on people movement", "Report"),
    ("Railroad reports data on people movement", "People"),
    ("Railroad reports data on people movement", "data"),
    ("Story found through Google News", "Google"),
    ("Terminal one adds ads to its website", "ADS"),
])
def test_generic_link_labels_do_not_match_ordinary_words(text, label):
    assert label not in LABELS.found(text)


def test_a_label_can_need_a_second_word():
    labels = LinkLabels({"link_labels": {"Gulf": {"phrases": ["gulf"], "needs": ["port"]}, "CSX": ["CSX"]}})
    assert labels.found("Gulf port reopens") == ["Gulf"]
    assert labels.found("Gulf widens between CSX and union") == ["CSX"]

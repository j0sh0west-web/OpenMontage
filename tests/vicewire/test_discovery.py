"""Offline tests for the VICEWIRE discovery engine (no network)."""
import pytest

from vicewire.discovery import concepts, report, rights, scoring
from vicewire.discovery.dedupe import dedupe
from vicewire.discovery.models import Candidate, RightsClass
from vicewire.discovery.sources import manual, scrapecreators, youtube

YT_RAW = {
    "query": "Dodge Charger police Florida", "category": "cars",
    "data": {"items": [
        {"id": {"videoId": "aaa"}, "snippet": {"title": "Florida Highway Patrol Charger chase at sunset", "channelTitle": "DashFL", "channelId": "C1"}},
        {"id": {"videoId": "bbb"}, "snippet": {"title": "Miami Beach Art Deco walk 4K", "channelTitle": "Walker", "channelId": "C2"}},
    ]},
    "details": [{"id": "aaa", "status": {"license": "youtube"}, "contentDetails": {"duration": "PT4M2S"}},
                {"id": "bbb", "status": {"license": "creativeCommon"}, "contentDetails": {"duration": "PT1H"}}],
}


def test_youtube_rights_and_parse():
    a, b = youtube.from_raw(YT_RAW)
    assert a.rights.rights_class == RightsClass.E_NEEDS_PERMISSION and a.duration_s == 242
    assert b.rights.rights_class == RightsClass.C_CREATIVE_COMMONS and b.rights.licence == "CC BY 3.0"
    assert not rights.gate(b)[0]          # CC must be verified first
    b.rights.verified = True
    assert rights.gate(b)[0]
    assert not rights.gate(a)[0]


def test_cc_restrictions_block():
    c = Candidate(source="wikimedia", source_id="1", url="u", title="t")
    c.rights = rights.classify(c, "CC BY-NC-SA 4.0")
    c.rights.verified = True
    assert "noncommercial" in c.rights.conditions and not rights.gate(c)[0]


def test_permission_and_reference():
    c = manual.from_raw({"links": ["https://www.instagram.com/p/xyz/"]})[0]
    assert c.source == "instagram" and not rights.gate(c)[0]
    with pytest.raises(ValueError):
        rights.grant_permission(c, "")
    rights.grant_permission(c, "dm-screenshot-2026-12-07.png")
    assert rights.gate(c)[0]
    rights.mark_reference_only(c)
    assert not rights.gate(c)[0]


def test_tiktok_reference_default():
    raw = {"platform": "tiktok", "data": {"search_item_list": [{"aweme_info": {"aweme_id": "9", "desc": "Miami Lambo", "author": {"unique_id": "u"}}}]}}
    (c,) = scrapecreators.from_raw(raw)
    assert c.rights.rights_class == RightsClass.E_NEEDS_PERMISSION and "tiktok.com/@u/video/9" in c.url


def test_dedupe_and_ledger():
    a, b = youtube.from_raw(YT_RAW)
    dup = youtube.from_raw(YT_RAW)[0]
    assert len(dedupe([a, b, dup])) == 2
    assert len(dedupe([a, b], seen_keys={a.key})) == 1


def test_only_vision_scores_shortlist_and_concepts_safe():
    a, b = youtube.from_raw(YT_RAW)
    top = scoring.select_for_vision([a, b], 2)
    assert top[0].score.method == "keyword_prescore" and not top[0].shortlisted
    scoring.apply_vision_scores([a, b], {a.uid: {"vehicle": 9, "environment": 8, "architecture": 4, "character": 5,
                                                 "lighting": 9, "overall": 8.5, "timestamps": ["1:10-1:24 chase"]},
                                         b.uid: {"overall": 6}})
    assert a.shortlisted and not b.shortlisted
    concepts.generate(a)
    assert len(a.hooks) == 3 and "Charger" in a.hooks[0] and "vehicle comparison" in a.formats
    md = report.markdown([a, b], "2026-12-07")
    assert a.uid in md and b.uid not in md
    assert "approve " + a.uid in report.page([a, b], "2026-12-07", inline_images=False)


def test_claims_linter():
    assert concepts.lint_claim("This gas station is actually in GTA 6")
    assert concepts.lint_claim("Confirmed GTA 6 location")
    assert not concepts.lint_claim("Tell me this isn't a GTA 6 location.")
    assert not concepts.lint_claim("This car wouldn't look out of place in Leonida.")


def test_score_validation():
    a = youtube.from_raw(YT_RAW)[0]
    with pytest.raises(ValueError):
        scoring.apply_vision_scores([a], {a.uid: {"overall": 11}})


def test_handoff_refuses_uncleared():
    from vicewire.discovery.handoff import handoff
    a = youtube.from_raw(YT_RAW)[0]
    with pytest.raises(PermissionError):
        handoff(a)

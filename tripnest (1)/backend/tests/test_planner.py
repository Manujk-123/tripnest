from datetime import date, timedelta

import httpx
import pytest

from app.config import settings
from app.services import planner
from app.services.planner import intent_from_llm_text, parse_rules

TODAY = date(2026, 12, 24)  # a Thursday
CITIES = ["Bengaluru", "Goa", "Jaipur", "Kochi", "Mumbai"]


def rules(text):
    return parse_rules(text, TODAY, CITIES)


def test_city_nights_budget_guests_amenity():
    i = rules("3 nights in Goa under 15000 for 2 people with a pool")
    assert (i.city, i.nights, i.guests) == ("Goa", 3, 2)
    assert i.max_total == 15000 and i.max_per_night == 5000
    assert i.amenities == ["pool"]
    assert (i.check_out - i.check_in).days == 3


def test_budget_per_night_vs_whole_trip():
    assert rules("goa budget 4000 per night").max_per_night == 4000
    assert rules("goa budget 4000 per night").max_total is None
    i = rules("2 nights goa under 12k")
    assert i.max_total == 12000 and i.max_per_night == 6000


def test_weekend_dates_and_default_nights():
    i = rules("weekend in jaipur")
    assert i.check_in == date(2026, 12, 25) and i.nights == 2  # the coming Friday
    assert rules("next weekend jaipur").check_in == date(2027, 1, 1)


def test_explicit_dates_and_rollover_into_next_year():
    assert rules("goa on 2027-02-10").check_in == date(2027, 2, 10)
    assert rules("goa from 12 jan").check_in == date(2027, 1, 12)  # Jan has passed this year, so next year
    assert rules("goa 30 dec").check_in == date(2026, 12, 30)


def test_days_mean_nights_minus_one_and_word_numbers():
    assert rules("4 days in goa").nights == 3
    assert rules("three nights in goa").nights == 3


def test_guests_and_family_and_solo():
    assert rules("family of 5 in kochi").guests == 5
    assert rules("family trip to kochi").guests == 4
    assert rules("solo trip to goa").guests == 1
    assert rules("honeymoon in jaipur").guests == 2


def test_tags_stars_aliases():
    i = rules("luxury beach stay in bangalore with spa")
    assert i.city == "Bengaluru" and i.min_stars == 4
    assert set(i.tags) == {"luxury", "beach"} and i.amenities == ["spa"]
    assert rules("5 star hotel in mumbai").min_stars == 5


def test_unknown_city_is_none():
    assert rules("somewhere nice and cheap").city is None


# ---- LLM output validation ----
GOOD = '{"city":"Goa","check_in":"2027-01-08","nights":3,"guests":2,"max_per_night":5000,"max_total":null,"min_stars":null,"amenities":["pool","jacuzzi"],"tags":["beach"]}'


def test_llm_reply_is_validated_and_cleaned():
    i = intent_from_llm_text("here you go:\n" + GOOD, TODAY, CITIES)
    assert i.city == "Goa" and i.nights == 3 and i.check_out == date(2027, 1, 11)
    assert i.amenities == ["pool"]  # "jacuzzi" is not something we support, so it's dropped


@pytest.mark.parametrize("raw", [
    "sorry I can't",                                   # no JSON
    '{"city":"Goa"}',                                  # missing check_in
    '{"city":"Goa","check_in":"2020-01-01"}',          # in the past
    '{"city":"Goa","check_in":"not-a-date"}',
])
def test_bad_llm_replies_are_rejected(raw):
    with pytest.raises((ValueError, KeyError)):
        intent_from_llm_text(raw, TODAY, CITIES)


def test_llm_unknown_city_becomes_none():
    raw = GOOD.replace('"Goa"', '"Atlantis"')
    assert intent_from_llm_text(raw, TODAY, CITIES).city is None


def test_plan_uses_llm_when_key_is_set(client, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")
    future = (date.today() + timedelta(days=14)).isoformat()
    monkeypatch.setattr(planner, "_call_llm", lambda *a, **k: (
        '{"city":"Testville","check_in":"%s","nights":2,"guests":2,"amenities":["spa"],"tags":["luxury"]}' % future))
    out = client.post("/api/ai/plan", json={"query": "anything"}).json()
    assert out["source"] == "llm" and out["intent"]["city"] == "Testville"
    assert out["results"][0]["hotel"]["name"] == "Beta Palace"  # has the spa + luxury tag


@pytest.mark.parametrize("failure", [
    httpx.ConnectError("down"), httpx.ReadTimeout("slow"), ValueError("bad"),
])
def test_plan_falls_back_to_rules_when_llm_fails(client, monkeypatch, failure):
    monkeypatch.setattr(settings, "anthropic_api_key", "test-key")

    def boom(*a, **k):
        raise failure

    monkeypatch.setattr(planner, "_call_llm", boom)
    out = client.post("/api/ai/plan", json={"query": "2 nights in Testville"}).json()
    assert out["source"] == "rules" and out["results"]


def test_plan_without_key_uses_rules(client, monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    out = client.post("/api/ai/plan", json={"query": "2 nights in Testville with a pool"}).json()
    assert out["source"] == "rules"
    names = [r["hotel"]["name"] for r in out["results"]]
    assert names[0] == "Alpha Inn"  # has a pool; Beta doesn't (ranks lower, still listed)
    assert "Has pool" in out["results"][0]["reasons"]


def test_budget_too_low_relaxes_and_says_so(client):
    out = client.post("/api/ai/plan", json={"query": "2 nights in Testville budget 100 per night"}).json()
    assert out["relaxed"] is True and out["results"] and "budget" in out["message"].lower()


def test_planner_never_returns_unavailable_or_other_city_hotels(client):
    out = client.post("/api/ai/plan", json={"query": "2 nights in Otherton for 4 people"}).json()
    assert out["results"] == []  # Gamma Lodge sleeps at most 2
    out = client.post("/api/ai/plan", json={"query": "2 nights in Otherton"}).json()
    assert {r["hotel"]["city"] for r in out["results"]} == {"Otherton"}


def test_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, "ai_rate_limit_per_minute", 2)
    for _ in range(2):
        assert client.post("/api/ai/plan", json={"query": "2 nights in Testville"}).status_code == 200
    assert client.post("/api/ai/plan", json={"query": "2 nights in Testville"}).status_code == 429


def test_query_validation(client):
    assert client.post("/api/ai/plan", json={"query": "hi"}).status_code == 422
    assert client.post("/api/ai/plan", json={"query": "x" * 301}).status_code == 422

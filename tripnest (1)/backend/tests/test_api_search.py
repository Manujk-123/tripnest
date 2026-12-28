from datetime import timedelta

from .conftest import FRI, MON, TUE_OUT, room_id

Q = {"check_in": MON.isoformat(), "check_out": TUE_OUT.isoformat()}


def test_health_and_cities(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    cities = {c["city"]: c for c in client.get("/api/cities").json()}
    assert set(cities) == {"Otherton", "Testville"}
    assert cities["Testville"]["hotels"] == 2 and cities["Testville"]["from_price"] == 2000


def test_search_by_city_is_case_insensitive(client):
    r = client.get("/api/hotels", params={**Q, "city": "testVILLE"}).json()
    assert {h["name"] for h in r} == {"Alpha Inn", "Beta Palace"}


def test_prices_shown_are_for_the_cheapest_available_room(client):
    r = {h["name"]: h for h in client.get("/api/hotels", params=Q).json()}
    assert r["Alpha Inn"]["from_price"] == 2000 and r["Alpha Inn"]["cheapest_room"] == "Standard"
    assert r["Alpha Inn"]["total_price"] == 4000


def test_weekend_stay_is_priced_higher(client):
    p = {"check_in": FRI.isoformat(), "check_out": (FRI + timedelta(days=1)).isoformat(), "city": "Testville"}
    alpha = next(h for h in client.get("/api/hotels", params=p).json() if h["name"] == "Alpha Inn")
    assert alpha["from_price"] == 2400


def test_sold_out_room_type_falls_back_to_next_room_then_disappears(client):
    def book(room, email):
        return client.post("/api/bookings", json={
            "room_id": room_id_for(client, room), "check_in": Q["check_in"], "check_out": Q["check_out"],
            "guests": 2, "guest_name": "Test Guest", "guest_email": email})

    def room_id_for(c, room):
        detail = c.get("/api/hotels/1", params=Q).json()
        return next(r["id"] for r in detail["rooms"] if r["name"] == room)

    assert book("Standard", "a@example.com").status_code == 201  # Alpha Standard had 1 unit
    alpha = next(h for h in client.get("/api/hotels", params=Q).json() if h["name"] == "Alpha Inn")
    assert alpha["cheapest_room"] == "Deluxe" and alpha["from_price"] == 3000
    for i in range(3):
        assert book("Deluxe", f"d{i}@example.com").status_code == 201
    names = {h["name"] for h in client.get("/api/hotels", params=Q).json()}
    assert "Alpha Inn" not in names  # nothing left at all


def test_guest_count_filters_rooms_that_are_too_small(client):
    r = client.get("/api/hotels", params={**Q, "guests": 4}).json()
    assert r == []  # no room in the test data sleeps 4
    r = client.get("/api/hotels", params={**Q, "guests": 3}).json()
    assert [h["name"] for h in r] == ["Alpha Inn"]  # only Alpha's Deluxe sleeps 3


def test_filters_and_sorting(client):
    base = {**Q, "city": "Testville"}
    assert [h["name"] for h in client.get("/api/hotels", params={**base, "min_stars": 4}).json()] == ["Beta Palace"]
    assert [h["name"] for h in client.get("/api/hotels", params={**base, "max_price": 5000}).json()] == ["Alpha Inn"]
    assert [h["name"] for h in client.get("/api/hotels", params={**base, "amenities": "spa"}).json()] == ["Beta Palace"]
    assert [h["name"] for h in client.get("/api/hotels", params={**base, "sort": "price_asc"}).json()] == ["Alpha Inn", "Beta Palace"]
    assert [h["name"] for h in client.get("/api/hotels", params={**base, "sort": "price_desc"}).json()] == ["Beta Palace", "Alpha Inn"]
    assert [h["name"] for h in client.get("/api/hotels", params={**base, "sort": "rating"}).json()][0] == "Beta Palace"


def test_bad_inputs_return_422(client):
    r = client.get("/api/hotels", params={"check_in": TUE_OUT.isoformat(), "check_out": MON.isoformat()})
    assert r.status_code == 422
    assert client.get("/api/hotels", params={**Q, "sort": "nope"}).status_code == 422
    assert client.get("/api/hotels", params={**Q, "guests": 0}).status_code == 422
    assert client.get("/api/hotels", params={"check_in": MON.isoformat(),
                                             "check_out": (MON + timedelta(days=40)).isoformat()}).status_code == 422


def test_hotel_detail(client):
    d = client.get("/api/hotels/1", params=Q).json()
    assert d["name"] == "Alpha Inn" and d["nights"] == 2
    assert [r["name"] for r in d["rooms"]] == ["Standard", "Deluxe"]
    assert d["rooms"][0]["rooms_left"] == 1 and d["rooms"][1]["rooms_left"] == 3
    assert client.get("/api/hotels/999", params=Q).status_code == 404

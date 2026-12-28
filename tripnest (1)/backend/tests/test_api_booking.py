from .conftest import MON, TUE_OUT

Q = {"check_in": MON.isoformat(), "check_out": TUE_OUT.isoformat()}


def payload(room_id, **kw):
    base = {"room_id": room_id, **Q, "guests": 2, "guest_name": "Asha Rao", "guest_email": "asha@example.com"}
    base.update(kw)
    return base


def deluxe_id(client):
    return next(r["id"] for r in client.get("/api/hotels/1", params=Q).json()["rooms"] if r["name"] == "Deluxe")


def test_create_lookup_cancel_flow(client):
    rid = deluxe_id(client)
    r = client.post("/api/bookings", json=payload(rid))
    assert r.status_code == 201
    b = r.json()
    assert b["status"] == "CONFIRMED" and b["total_price"] == 6000 and b["hotel_name"] == "Alpha Inn"

    got = client.get(f"/api/bookings/{b['reference']}", params={"email": "asha@example.com"})
    assert got.status_code == 200 and got.json()["reference"] == b["reference"]
    assert client.get(f"/api/bookings/{b['reference']}", params={"email": "x@example.com"}).status_code == 404

    c = client.post(f"/api/bookings/{b['reference']}/cancel", json={"email": "asha@example.com"})
    assert c.status_code == 200 and c.json()["status"] == "CANCELLED"
    again = client.post(f"/api/bookings/{b['reference']}/cancel", json={"email": "asha@example.com"})
    assert again.status_code == 409


def test_idempotency_key_replays_with_200(client):
    rid = deluxe_id(client)
    h = {"Idempotency-Key": "abc-123"}
    first = client.post("/api/bookings", json=payload(rid), headers=h)
    second = client.post("/api/bookings", json=payload(rid), headers=h)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["reference"] == second.json()["reference"]


def test_sold_out_returns_409_with_message(client):
    rid = deluxe_id(client)
    for i in range(3):
        assert client.post("/api/bookings", json=payload(rid, guest_email=f"g{i}@example.com")).status_code == 201
    r = client.post("/api/bookings", json=payload(rid, guest_email="late@example.com"))
    assert r.status_code == 409 and "sold out" in r.json()["detail"]


def test_validation_errors(client):
    rid = deluxe_id(client)
    assert client.post("/api/bookings", json=payload(rid, guest_email="not-an-email")).status_code == 422
    assert client.post("/api/bookings", json=payload(rid, guest_name="A")).status_code == 422
    assert client.post("/api/bookings", json=payload(rid, guests=0)).status_code == 422
    assert client.post("/api/bookings", json=payload(rid, guests=4)).status_code == 422  # Deluxe sleeps 3
    assert client.post("/api/bookings", json=payload(99999)).status_code == 404
    assert client.get("/api/nothing").status_code == 404

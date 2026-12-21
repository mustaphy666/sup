def test_unauthenticated_access(client):
    response = client.get("/auth/me")
    assert response.status_code in (401, 403)


def test_login(client, account):
    credentials, headers = account()
    response = client.post("/auth/login", json=credentials)
    assert response.status_code == 200
    assert response.json()["access_token"]
    identity = client.get("/auth/me", headers={
        "Authorization": "Bearer " + response.json()["access_token"]
    })
    assert identity.status_code == 200
    assert identity.json()["email"] == credentials["email"]
    assert identity.json()["customer_id"] == "TEST001"

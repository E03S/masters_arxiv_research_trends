from datetime import datetime, timedelta, timezone
import os
import jwt
from fastapi.testclient import TestClient
from app.main import create_app
from app.database import get_engine


def create(client, name="run", category="cs.CV"):
    response = client.post("/experiments", json={"name": name, "category": category})
    assert response.status_code == 201, response.text
    return response.json()


def auth(client):
    response = client.post("/auth/login", json={"username": "test-user", "password": "test-password"})
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def test_info(client):
    assert client.get("/info").json()["name"] == "arXiv Research API"
    assert client.get("/info").status_code == 200
    assert client.get("/docs").status_code == 200


def test_experiment(client):
    row = create(client)
    assert row["metrics"] == {"papers": 2, "citation_edges": 1, "papers_with_citation_count": 2,
                              "mean_citations": 6.0, "papers_by_year": {"2020": 1, "2021": 1},
                              "papers_by_category": {"cs.CV": 2}, "largest_weak_component": 2,
                              "isolated_papers": 0}
    assert client.get(f"/experiments/{row['id']}").json() == row


def test_validation(client):
    assert client.post("/experiments", json={"name": "x", "start_year": 2025, "end_year": 2020}).status_code == 422
    assert client.post("/experiments", json={"name": "x", "source": "unknown"}).status_code == 422
    assert client.get("/experiments?limit=0").status_code == 422
    assert client.get("/experiments?offset=-1").status_code == 422


def test_auth_and_no_mutation(client):
    row = create(client)
    path = f"/experiments/{row['id']}"
    expired = jwt.encode({"sub": "test-user", "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         os.environ["JWT_SECRET"], algorithm="HS256")
    bad_signature = jwt.encode({"sub": "test-user", "exp": datetime.now(timezone.utc) + timedelta(minutes=1)},
                               "wrong-key-" + "y" * 40, algorithm="HS256")
    for headers in ({}, {"Authorization": "Bearer malformed"}, {"Authorization": f"Bearer {expired}"},
                    {"Authorization": f"Bearer {bad_signature}"}):
        assert client.delete(path, headers=headers).status_code == 401
        assert client.get(path).json() == row
    assert client.post("/auth/login", json={"username": "test-user", "password": "wrong"}).status_code == 401


def test_pagination(client):
    rows = [create(client, f"run-{i}", "cs.LG" if i == 1 else "cs.CV") for i in range(5)]
    first = client.get("/experiments?category=cs.CV&limit=2&offset=0").json()
    second = client.get("/experiments?category=cs.CV&limit=2&offset=2").json()
    expected = [r["id"] for r in rows if r["category"] == "cs.CV"]
    assert [r["id"] for r in first + second] == expected
    assert client.get("/experiments?category=nonexistent").json() == []


def test_persistence_and_delete(client):
    row = create(client)
    path = f"/experiments/{row['id']}"
    get_engine(os.environ["DATABASE_URL"]).dispose()
    with TestClient(create_app()) as restarted:
        assert restarted.get(path).json() == row
        assert restarted.delete(path, headers=auth(restarted)).status_code == 204
    get_engine(os.environ["DATABASE_URL"]).dispose()
    with TestClient(create_app()) as restarted:
        assert restarted.get(path).status_code == 404
        assert restarted.get("/experiments").json() == []


def test_empty_selection(client):
    result = create(client, category="missing")["metrics"]
    assert result["papers"] == result["largest_weak_component"] == 0
    assert result["mean_citations"] is None


def test_missing_dataset(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "missing"))
    assert client.post("/experiments", json={"name": "no data"}).status_code == 503
    assert client.get("/experiments").json() == []


def test_import_external_result(client):
    body = {"name": "Synthetic test result", "experiment_type": "forecasting",
            "model": "Naive", "dataset": "test-fixture", "config": {"horizon": 12},
            "metrics": {"MASE": 1.0}}
    assert client.post('/experiments/results', json=body).status_code == 401
    assert client.get('/experiments').json() == []
    headers = auth(client)
    assert client.post('/experiments/results', json={**body, 'metrics': {}}, headers=headers).status_code == 422
    assert client.post('/experiments/results', json={**body, 'experiment_type': 'dataset_analysis'}, headers=headers).status_code == 422
    response = client.post('/experiments/results', json=body, headers=headers)
    assert response.status_code == 201, response.text
    row = response.json()
    assert all(row[k] == v for k, v in body.items())
    analysis = create(client)
    assert analysis['experiment_type'] == 'dataset_analysis'
    assert analysis['dataset'] == 'test-fixture'
    assert client.get('/experiments?experiment_type=forecasting&model=Naive').json() == [row]
    assert client.get('/experiments?experiment_type=dataset_analysis').json() == [analysis]
    assert client.get(f"/experiments/{row['id']}").json() == row

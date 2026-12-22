import pytest
import redis

from app.main import create_app


class FakeStore:
    def __init__(self):
        self.tasks = []
        self.available = True

    def ping(self):
        if not self.available:
            raise redis.ConnectionError("offline")
        return True

    def lrange(self, key, start, end):
        self.ping()
        return self.tasks[:]

    def rpush(self, key, value):
        self.ping()
        self.tasks.append(value)


@pytest.fixture
def store():
    return FakeStore()


@pytest.fixture
def client(store):
    return create_app(store).test_client()


def test_liveness_independent_of_database(client, store):
    store.available = False
    assert client.get("/healthz").status_code == 200


def test_readiness_when_connected(client):
    assert client.get("/ready").status_code == 200


def test_readiness_when_database_down(client, store):
    store.available = False
    assert client.get("/ready").status_code == 503


def test_create_and_read_task(client):
    response = client.post("/api/tasks", json={"task": "Deployment evidence"})
    assert response.status_code == 201
    assert client.get("/api/tasks").json["tasks"] == ["Deployment evidence"]


@pytest.mark.parametrize("value", ["", "  ", None, 123, "x" * 201])
def test_invalid_task(client, value):
    assert client.post("/api/tasks", json={"task": value}).status_code == 400


def test_form_submission(client):
    response = client.post("/api/tasks", data={"task": "Test task"})
    assert response.status_code == 303
    assert b"Test task" in client.get("/").data


def test_database_failure(client, store):
    store.available = False
    assert client.get("/api/tasks").status_code == 503
    assert client.post("/api/tasks", json={"task": "Test"}).status_code == 503


def test_html_escaped(client):
    client.post("/api/tasks", json={"task": "<script>bad</script>"})
    assert b"&lt;script&gt;" in client.get("/").data


def test_shared_store_across_replicas(store):
    a = create_app(store).test_client()
    b = create_app(store).test_client()
    a.post("/api/tasks", json={"task": "Shared"})
    assert b.get("/api/tasks").json["tasks"] == ["Shared"]

def test_intentional_failure():
    assert False, "Intentional CI gate demonstration"

from fastapi.testclient import TestClient
from app.main import app


def test_root_serves_dashboard():
    r = TestClient(app).get('/')
    assert r.status_code == 200
    assert '<div id="root"></div>' in r.text
    assert '/assets/index-' in r.text


def test_dashboard_assets_are_served():
    client = TestClient(app)
    html = client.get('/').text
    js = html.split('src="')[1].split('"')[0]
    css = html.split('href="')[1].split('"')[0]
    assert client.get(js).status_code == 200
    assert client.get(css).status_code == 200


def test_api_health_still_works_with_dashboard_mounted():
    r = TestClient(app).get('/api/health')
    assert r.status_code == 200
    assert r.json()['status'] == 'ok'

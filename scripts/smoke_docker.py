"""Local Docker/PostgreSQL acceptance check. Restarts the Compose stack twice."""
import getpass
import json
import subprocess
import time
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = 'http://localhost:8000'


def call(method, path, status, body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = f'Bearer {token}'
    req = Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                  headers=headers, method=method)
    try:
        response = urlopen(req, timeout=60)
    except HTTPError as exc:
        response = exc
    with response:
        actual = response.code
        raw = response.read()
    if actual != status:
        raise RuntimeError(f'{method} {path}: expected {status}, got {actual}')
    return json.loads(raw) if raw else None


def compose(*args):
    subprocess.run(['docker', 'compose', *args], check=True)


def wait_ready():
    for _ in range(60):
        try:
            call('GET', '/info', 200)
            call('GET', '/experiments?limit=1', 200)
            return
        except (URLError, ConnectionError, RuntimeError, TimeoutError):
            time.sleep(2)
    raise RuntimeError('API not ready; check docker compose logs api')


def restart():
    compose('down')  # no -v: preserve the database volume
    compose('up', '-d')
    wait_ready()


def main():
    print('Local check: Compose services will be stopped and started twice.')
    if input('Continue? [y/N] ').strip().lower() != 'y':
        return
    username = input('APP_USERNAME [researcher]: ').strip() or 'researcher'
    password = getpass.getpass('APP_PASSWORD: ')
    compose('config', '--quiet')
    uid = subprocess.check_output(['docker', 'compose', 'exec', '-T', 'api', 'id', '-u'], text=True).strip()
    assert uid.isdigit() and int(uid) != 0, 'API must run as non-root'
    # The API runs migrations on startup. Wait before checking a second upgrade.
    wait_ready()
    compose('exec', '-T', 'api', 'alembic', 'upgrade', 'head')
    assert '/experiments' in call('GET', '/openapi.json', 200)['paths']
    login = {'username': username, 'password': password}
    token = call('POST', '/auth/login', 200, login)['access_token']
    tag = 'smoke-' + uuid.uuid4().hex[:12]
    # Unique synthetic category for import records isolates pagination from existing data.
    row = call('POST', '/experiments', 201, {'name': tag, 'source': 'core'})
    assert row['experiment_type'] == 'dataset_analysis' and row['metrics']['papers'] >= 0
    path = f"/experiments/{row['id']}"
    call('POST', '/experiments', 422, {'name': ''})
    call('DELETE', path, 401)
    assert call('GET', path, 200) == row
    imported = []
    for n in range(4):
        # Explicitly synthetic fixture, removed before finishing the check.
        imported.append(call('POST', '/experiments/results', 201, {
            'name': tag, 'experiment_type': 'forecasting', 'model': 'smoke-test-fixture',
            'dataset': 'synthetic-smoke-test', 'category': tag,
            'config': {'fixture': True}, 'metrics': {'fixture_value': n}}, token))
    first = call('GET', f'/experiments?category={tag}&limit=2&offset=0', 200)
    second = call('GET', f'/experiments?category={tag}&limit=2&offset=2', 200)
    assert [r['id'] for r in first + second] == [r['id'] for r in imported]
    call('GET', '/experiments?limit=0', 422)
    for r in imported:
        call('DELETE', f"/experiments/{r['id']}", 204, token=token)
    restart()
    assert call('GET', path, 200) == row
    token = call('POST', '/auth/login', 200, login)['access_token']
    call('DELETE', path, 204, token=token)
    restart()
    call('GET', path, 404)
    assert call('GET', f'/experiments?category={tag}', 200) == []
    print('PASS: non-root, migrations, API, validation, JWT, pagination, persistent create/delete.')


if __name__ == '__main__':
    main()

import json
import os
import subprocess

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.catalog import ROOT
from adr.io import load
from adr.models import Project
from adr.network_fixes import NetworkOptions, generate_network
from adr.otel_live import LiveReceiver, receiver
from adr.packs import evaluate
from adr.terraform import import_terraform


def network_project():
    return Project.model_validate(import_terraform((ROOT / 'tests/fixtures/terraform/TEST_gcp_plan.json').read_text())['project'])


def test_network_scope_and_boundaries():
    p = network_project()
    node = next(n for n in p.nodes if n.type == 'compute_unit')
    options = NetworkOptions(target=node.id, allow_https_cidrs=['192.0.2.0/24'])
    result = generate_network(p, options)
    assert '0.0.0.0/0' in result['code'] and '::/0' in result['code']
    assert 'INGRESS_TRAFFIC_INTERNAL_ONLY' in result['merge_snippet']
    assert 'ALL_TRAFFIC' in result['merge_snippet']
    assert node.tf_address + '.project' not in result['code']
    client = TestClient(app)
    body = dict(project=p.model_dump(mode='json'), options=options.model_dump())
    assert client.post('/terraform/network-fixes', json=body).status_code == 200
    body['options']['allow_https_cidrs'] = ['0.0.0.0/0']
    assert client.post('/terraform/network-fixes', json=body).status_code == 422
    for cidr in ['8.8.8.0/24', '10.0.0.1/24', '::/64', '${bad}']:
        with pytest.raises(ValueError):
            NetworkOptions(target=node.id, subnet_cidr=cidr)


def test_live_auth_expiry_replacement_and_no_content():
    p = load(ROOT / 'tests/fixtures/otel/TEST_project.json')
    trace = (ROOT / 'tests/fixtures/otel/TEST_multiagent.json').read_text()
    live = LiveReceiver()
    with pytest.raises(PermissionError):
        live.ingest('invalid', trace)
    token = live.start(p)['token']
    live.ingest(token, trace)
    snap = live.snapshot()
    assert snap['sequence'] == 1 and 'token' not in snap
    assert all(not s['attributes'] and not s['events'] for s in snap['report']['spans'])
    for _ in range(3):
        live.ingest(token, trace)
    assert live.snapshot()['sequence'] == 4
    assert 'TEST_preserved' not in json.dumps(live.snapshot())
    live.start(p)
    with pytest.raises(PermissionError):
        live.ingest(token, trace)
    live.expires = 0
    assert live.snapshot() == {'active': False, 'sequence': 0, 'report': None}
    assert live.project is None


def test_live_http_and_boundaries():
    c = TestClient(app)
    p = load(ROOT / 'tests/fixtures/otel/TEST_project.json')
    trace = json.loads((ROOT / 'tests/fixtures/otel/TEST_multiagent.json').read_text())
    try:
        token = c.post('/otel/live/start', json=p.model_dump(mode='json')).json()['token']
        assert c.post('/v1/traces', json=trace).status_code == 403
        headers = {'X-AgentLearn-Token': token}
        assert c.post('/v1/traces', json=trace, headers=headers).status_code == 200
        assert c.get('/otel/live', headers=headers).json()['sequence'] == 1
        assert c.post('/v1/traces', content=b'x').status_code == 415
        assert c.post('/v1/traces', json={}, headers=headers).status_code == 422
        assert c.post('/v1/traces', json=trace, headers={**headers, 'Origin': 'https://example.invalid'}).status_code == 403
        assert c.post('/v1/traces', content=b'x'*(1024*1024+1), headers={**headers, 'Content-Type': 'application/json'}).status_code == 413
        assert c.post('/otel/live/stop', headers=headers).status_code == 200
        assert c.get('/otel/live', headers=headers).status_code == 403
    finally:
        receiver.stop()


def test_llm_pack_matrix_and_manual_coverage():
    p = load(ROOT / 'tests/fixtures/otel/TEST_project.json')
    result = evaluate(p, ['baseline', 'owasp-llm-2025'])
    assert len(result['matrices']['llm']) == 10
    assert result['matrix'] == result['matrices']['agentic']
    rows = result['packs'][1]['controls']
    assert len(rows) == 10
    assert all(r['status'] == 'manual' for r in rows if not r['rules'])
    assert any(r['status'] == 'unsatisfied' for r in rows)


@pytest.mark.skipif(os.environ.get('ADR_TF_VALIDATE') != '1', reason='Offline validator opt-in')
def test_network_real_terraform(tmp_path):
    p = network_project()
    n = next(n for n in p.nodes if n.type == 'compute_unit')
    result = generate_network(p, NetworkOptions(target=n.id, allow_https_cidrs=['192.0.2.0/24']))
    (tmp_path / 'network.tf').write_text(result['code'], encoding='utf-8')
    image = 'adr-terraform-validator:1.14.0-google7.12.0'
    base = (ROOT / 'tests/fixtures/terraform/validation_base.tf').read_text()
    snippet = result['merge_snippet'].split('template {', 1)[1].rsplit('}', 1)[0]
    snippet = '\n' + '\n'.join('  '+line for line in snippet.strip('\n').splitlines())
    base = base.replace('  template {', '  ingress = \"INGRESS_TRAFFIC_INTERNAL_ONLY\"\n  template {' + snippet, 1)
    # Canonical alignment alongside the existing name/location fields.
    base = base.replace('  ingress =', '  ingress  =')
    (tmp_path / 'base.tf').write_text(base, encoding='utf-8')
    run = subprocess.run(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges','--memory','512m','--tmpfs','/tmp:size=256m','--mount',f'type=bind,source={tmp_path},target=/input,readonly',image], capture_output=True,text=True,timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr


def test_old_session_cannot_read_or_stop_replacement():
    p = load(ROOT / 'tests/fixtures/otel/TEST_project.json')
    c = TestClient(app)
    try:
        old = c.post('/otel/live/start', json=p.model_dump(mode='json')).json()['token']
        new = c.post('/otel/live/start', json=p.model_dump(mode='json')).json()['token']
        for token in ('', old):
            headers = {'X-AgentLearn-Token': token}
            assert c.get('/otel/live', headers=headers).status_code == 403
            assert c.post('/otel/live/stop', headers=headers).status_code == 403
        headers = {'X-AgentLearn-Token': new}
        assert c.get('/otel/live', headers=headers).json()['active']
        assert c.post('/otel/live/stop', headers=headers).status_code == 200
    finally:
        receiver.stop()

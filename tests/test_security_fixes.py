import os
import socket
import subprocess

import pytest
from fastapi.testclient import TestClient

from adr.api import app
from adr.catalog import ROOT
from adr.models import Project
from adr.security_fixes import SecurityOptions, generate_security
from adr.terraform import import_terraform


def project():
    return Project.model_validate(import_terraform((ROOT / 'tests/fixtures/terraform/TEST_gcp_plan.json').read_text())['project'])


def options(p, kind):
    return SecurityOptions(kind=kind, target=next(n.id for n in p.nodes if n.type == ('identity' if kind == 'pam' else 'compute_unit')))


@pytest.mark.parametrize('kind', ['model_armor', 'pam'])
def test_offline_export_preserves_graph_and_ignores_untrusted_labels(kind, monkeypatch):
    p = project()
    opt = options(p, kind)
    next(n for n in p.nodes if n.id == opt.target).label = '${TEST_UNTRUSTED_LABEL}'
    original = p.model_dump_json()
    def forbidden(*args, **kwargs):
        raise AssertionError('Exporter must be offline')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(subprocess, 'run', forbidden)
    result = generate_security(p, opt)
    assert p.model_dump_json() == original
    assert not result['enforced'] and result['review_status'] == 'ai_draft'
    assert 'TEST_UNTRUSTED_LABEL' not in result['code']
    assert result['variables'] and result['instructions'] and result['sources']
    assert 'default =' not in result['code']
    if kind == 'pam':
        assert 'manual_approvals' in result['code'] and 'approvals_needed = 1' in result['code']
        assert 'precondition' in result['code'] and '900s' in result['code']
        assert 'google_project_iam_member' not in result['code']
    else:
        assert 'pi_and_jailbreak_filter_settings' in result['code']
        assert 'log_sanitize_operations = false' in result['code']


@pytest.mark.parametrize('change', [{'duration_seconds': 0}, {'duration_seconds': 3601}, {'duration_seconds': True}, {'role': 'roles/owner'}, {'role': '${bad}'}, {'kind': 'exec'}])
def test_reject_invalid_security_options(change):
    with pytest.raises(ValueError):
        SecurityOptions.model_validate({'kind': 'pam', 'target': 'TEST_target', **change})


def test_api_bounds_and_target_types():
    c, p = TestClient(app), project()
    opt = options(p, 'pam').model_dump()
    body = {'project': p.model_dump(mode='json'), 'options': opt}
    assert c.post('/terraform/security-fixes', json=body).status_code == 200
    opt['kind'] = 'model_armor'
    assert c.post('/terraform/security-fixes', json=body).status_code == 422
    opt['target'] = 'TEST_missing'
    assert c.post('/terraform/security-fixes', json=body).status_code == 422
    assert c.post('/terraform/security-fixes', json=body, headers={'Origin': 'https://example.invalid'}).status_code == 403
    assert c.post('/terraform/security-fixes', content=b'x'*(1024*1024+1)).status_code == 413
    assert c.post('/terraform/security-fixes', json={'TEST_SECRET': 'TEST_VALUE'}).status_code == 422


@pytest.mark.skipif(os.environ.get('ADR_TF_VALIDATE') != '1' and not os.environ.get('ADR_TF_NATIVE'), reason='Offline validator opt-in')
@pytest.mark.parametrize('kind', ['model_armor', 'pam'])
def test_real_provider_fmt_validate(tmp_path, kind):
    p = project()
    result = generate_security(p, options(p, kind))
    (tmp_path / 'security.tf').write_text(result['code'], encoding='utf-8')
    (tmp_path / 'base.tf').write_text((ROOT / 'tests/fixtures/terraform/validation_base.tf').read_text(), encoding='utf-8')
    if os.environ.get('ADR_TF_NATIVE'):
        binary = os.environ['ADR_TF_NATIVE']
        for args in (['init', '-backend=false', '-input=false', '-no-color'], ['fmt', '-check', '-diff'], ['validate', '-json']):
            run = subprocess.run([binary, *args], cwd=tmp_path, capture_output=True, text=True, timeout=60)
            assert run.returncode == 0, run.stdout + run.stderr
    else:
        run = subprocess.run(['docker', 'run', '--rm', '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--memory', '512m', '--tmpfs', '/tmp:size=256m', '--mount', f'type=bind,source={tmp_path},target=/input,readonly', 'adr-terraform-validator:1.14.0-google7.12.0'], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
    assert '"valid": true' in run.stdout

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from adr.api import app
from adr.models import Project
from adr.engine import analyze


def test_layout_is_validated_and_does_not_change_analysis(demo):
    before=analyze(Project.model_validate(demo))
    demo['layout']={'support':{'x':125.5,'y':-70}}
    project=Project.model_validate(demo)
    assert project.layout['support'].x == 125.5
    assert analyze(project)==before
    demo['layout']['ghost']={'x':0,'y':0}
    with pytest.raises(ValidationError):
        Project.model_validate(demo)


@pytest.mark.parametrize('x',[float('nan'),float('inf'),100001])
def test_layout_rejects_invalid_coordinates(demo,x):
    demo['layout']={'support':{'x':x,'y':0}}
    with pytest.raises(ValidationError):
        Project.model_validate(demo)


def test_validation_endpoint_returns_errors_without_echoing_input(demo):
    with TestClient(app) as client:
        result=client.post('/validate',json=demo)
        assert result.status_code==200 and result.json()['layout']=={}
        assert client.get('/templates/blank').json()['nodes']==[]
        demo['nodes'][0]['attributes']['classification']='DEMO_PRIVATE_INPUT'
        result=client.post('/validate',json=demo)
        assert result.status_code==422
        assert 'nodes.0' in result.json()['detail'][0]['path']
        assert 'DEMO_PRIVATE_INPUT' not in result.text


def test_origin_must_match_current_host_and_port(demo):
    with TestClient(app,base_url='http://127.0.0.1:8011') as client:
        assert client.post('/validate',json=demo,headers={'origin':'http://127.0.0.1:8011'}).status_code==200
        assert client.post('/validate',json=demo,headers={'origin':'http://127.0.0.1:8012'}).status_code==403
        assert client.post('/validate',json=demo,headers={'origin':'http://evil.invalid:8011'}).status_code==403

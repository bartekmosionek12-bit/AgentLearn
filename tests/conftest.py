import pytest

from adr.catalog import ROOT
from adr.io import load


@pytest.fixture
def demo():
    return load(ROOT / "templates/customer-service.yaml").model_dump(mode="json")

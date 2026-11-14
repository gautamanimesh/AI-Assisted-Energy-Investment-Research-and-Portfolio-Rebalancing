import pytest
from pathlib import Path
from uuid import uuid4
from stat_core.config import load_config
from stat_core.demo import synthetic_returns


def pytest_configure(config):
    # Keep test writes inside the project; Windows sandbox TEMP may be read-only.
    if config.option.basetemp is None:
        base = Path(__file__).resolve().parents[1] / "outputs" / ("pytest_" + uuid4().hex)
        base.parent.mkdir(parents=True, exist_ok=True)  # outputs/ is git-ignored, so a fresh clone lacks it
        config.option.basetemp = str(base)


@pytest.fixture
def config():
    return load_config()


@pytest.fixture
def returns(config):
    return synthetic_returns(periods=340, config=config)

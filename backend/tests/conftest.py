import pytest

from app.scoring import Scorer
from ml.synthetic import make_synthetic
from ml.train import train


@pytest.fixture(scope="session")
def bundle():
    return train(make_synthetic(n=6000), synthetic=True, kind="sklearn")


@pytest.fixture(scope="session")
def scorer(bundle):
    return Scorer(bundle)

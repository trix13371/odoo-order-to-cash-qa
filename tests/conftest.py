import pytest

from qa.client import Client, lab_config
from qa.database import connect


@pytest.fixture(scope="session")
def config():
    return lab_config()


@pytest.fixture
def api(config):
    client = Client(config["keys"]["operator"])
    yield client
    client.close()


@pytest.fixture
def db():
    with connect() as connection:
        yield connection

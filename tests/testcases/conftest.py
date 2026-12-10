from dataclasses import replace

import pytest

from config.settings import get_settings
from data_access.db import connect, init_db
from risk_service.app import create_app
from risk_service.models.mock import MockModel
from risk_service.server import BackgroundServer
from scheduler.risk_client import HttpRiskClient
from scheduler.workflow import BookingWorkflow


@pytest.fixture
def cfg(tmp_path):
    settings = replace(
        get_settings(),
        active_model="mock",
        db_path=str(tmp_path / "t.db"),
        log_dir=str(tmp_path / "logs"),
        model_dir=str(tmp_path / "models"),
        mock_score=0.30,
        mock_delay_ms=0,
        mock_fail=False,
    )
    with connect(settings.db_path) as conn:
        init_db(conn)
    return settings


@pytest.fixture
def service(cfg):
    """start(model=None, settings=None) -> running BackgroundServer (stopped at teardown)."""
    started = []

    def start(model=None, settings=None):
        app = create_app(settings or cfg, model=model if model is not None else MockModel())
        srv = BackgroundServer(app).start()
        started.append(srv)
        return srv

    yield start
    for srv in started:
        srv.stop()


@pytest.fixture
def http_client(cfg):
    made = []

    def make(url, timeout_ms=300, **kwargs):
        client = HttpRiskClient(url, timeout_ms=timeout_ms, log_dir=cfg.log_dir, **kwargs)
        made.append(client)
        return client

    yield make
    for client in made:
        client.close()


@pytest.fixture
def workflow(cfg):
    made = []

    def make(client, **kwargs):
        wf = BookingWorkflow(cfg.db_path, client, cfg.log_dir, **kwargs)
        made.append(wf)
        return wf

    yield make
    for wf in made:
        wf.shutdown()

from http.client import RemoteDisconnected
from unittest.mock import MagicMock, Mock

from scripts import lab


def test_readiness_retries_reset_and_disconnect_before_http_success(monkeypatch):
    response = MagicMock()
    response.__enter__.return_value.status = 200
    opener = Mock(side_effect=[ConnectionResetError("server starting"),
                               RemoteDisconnected("server not ready"), response])
    monkeypatch.setattr(lab.urllib.request, "urlopen", opener)
    monkeypatch.setattr(lab.time, "sleep", lambda seconds: None)

    lab.wait_for_app()

    assert opener.call_count == 3

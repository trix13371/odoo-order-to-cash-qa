import pytest

from qa.client import Client, RpcError


@pytest.mark.parametrize("url", ["https://example.com", "http://127.0.0.1:8069",
                                     "http://localhost:8097/path", "http://user:pass@127.0.0.1:8097"])
def test_client_refuses_non_lab_targets(url):
    with pytest.raises(ValueError):
        Client("unused", base_url=url)


def test_error_does_not_expose_debug_traceback():
    error = RpcError(400, {"name": "odoo.exceptions.UserError", "message": "Rejected",
                           "debug": "PRIVATE_TRACE_MARKER"})
    assert error.status == 400
    assert error.kind == "odoo.exceptions.UserError"
    assert "PRIVATE_TRACE_MARKER" not in str(error)

import threading

import pytest

from tts_engine.config import ServiceConfig
from tts_engine.http_api import make_server


@pytest.fixture()
def server():
    httpd = make_server("127.0.0.1", 0, ServiceConfig(chunk_size=256))
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield httpd
    finally:
        httpd.shutdown()
        httpd.server_close()

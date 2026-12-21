import pytest
from fastapi.testclient import TestClient

from app.config import Settings, get_settings
from app.main import app

TOKEN = "teste-token"
ZBX = "https://zabbix.exemplo.test"
GLPI = "https://glpi.exemplo.test/apirest.php"


def _settings(**extra) -> Settings:
    base = dict(
        api_key=TOKEN,
        zabbix_url=ZBX,
        zabbix_token="zbx-token",
        glpi_url=GLPI,
        glpi_app_token="app-token",
        glpi_user_token="user-token",
        alvos_permitidos="10.20.0.0/16,127.0.0.0/8,interno.test",
        auditoria_db=":memory:",
        permitir_escrita=False,
    )
    base.update(extra)
    return Settings(**base)


@pytest.fixture
def configurar():
    def _aplicar(**extra):
        s = _settings(**extra)
        app.dependency_overrides[get_settings] = lambda: s
        return s

    yield _aplicar
    app.dependency_overrides.clear()


@pytest.fixture
def cliente(configurar, monkeypatch):
    configurar()
    monkeypatch.setenv("SENTINELA_AUDITORIA_DB", ":memory:")
    monkeypatch.setenv("SENTINELA_CONFIRMACAO_TTL_S", "60")
    get_settings.cache_clear()
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as c:
        yield c

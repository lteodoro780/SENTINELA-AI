from fastapi.testclient import TestClient

from app.main import app


def test_saude_sem_token(cliente):
    assert cliente.get("/saude").json()["status"] == "ok"


def test_sem_token_recusa(cliente):
    with TestClient(app) as anonimo:
        assert anonimo.get("/zabbix/problemas").status_code == 401


def test_token_errado_recusa(cliente):
    r = cliente.get("/zabbix/problemas", headers={"Authorization": "Bearer outro"})
    assert r.status_code == 401


def test_sem_chave_configurada_bloqueia(configurar, cliente):
    configurar(api_key="")
    assert cliente.get("/zabbix/problemas").status_code == 503


def test_openapi_expoe_ferramentas(cliente):
    spec = cliente.get("/openapi.json").json()
    ids = {op["operationId"] for p in spec["paths"].values() for op in p.values()}
    assert {"zabbix_problemas_ativos", "glpi_buscar_chamados", "confirmar_acao", "diagnostico_ping"} <= ids
    assert "/saude" not in spec["paths"]

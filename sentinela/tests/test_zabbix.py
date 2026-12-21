import json

import httpx
import respx

from .conftest import ZBX


def _rpc(resultados: dict):
    def responder(request: httpx.Request):
        corpo = json.loads(request.content)
        assert request.headers["Authorization"] == "Bearer zbx-token"
        metodo = corpo["method"]
        if metodo not in resultados:
            return httpx.Response(
                200, json={"jsonrpc": "2.0", "error": {"message": "Método", "data": metodo}, "id": corpo["id"]}
            )
        valor = resultados[metodo]
        valor = valor(corpo["params"]) if callable(valor) else valor
        return httpx.Response(200, json={"jsonrpc": "2.0", "result": valor, "id": corpo["id"]})

    return responder


GATILHO = {
    "triggerid": "1",
    "description": "Pouco espaço em / no srv-arquivos",
    "priority": "4",
    "lastchange": "1766000000",
    "hosts": [{"hostid": "10", "name": "srv-arquivos"}],
    "lastEvent": {"eventid": "555", "acknowledged": "0", "clock": "1766000000"},
}


@respx.mock
def test_problemas_ativos(cliente):
    chamadas = []

    def trigger_get(params):
        chamadas.append(params)
        return [GATILHO]

    respx.post(f"{ZBX}/api_jsonrpc.php").mock(side_effect=_rpc({"trigger.get": trigger_get}))
    r = cliente.get("/zabbix/problemas", params={"severidade_minima": 3})
    assert r.status_code == 200
    p = r.json()[0]
    assert p["severidade"] == "alta" and p["hosts"] == ["srv-arquivos"] and p["eventid"] == "555"
    assert p["reconhecido"] is False
    assert chamadas[0]["min_severity"] == 3


@respx.mock
def test_status_host_com_interface_fora(cliente):
    host = {
        "hostid": "10",
        "host": "srv-arquivos",
        "name": "srv-arquivos",
        "status": "0",
        "maintenance_status": "0",
        "hostgroups": [{"name": "Servidores"}],
        "interfaces": [{"ip": "10.20.1.5", "dns": "", "type": "1", "available": "2", "error": "timeout"}],
    }
    respx.post(f"{ZBX}/api_jsonrpc.php").mock(side_effect=_rpc({"host.get": [host], "trigger.get": [GATILHO]}))
    d = cliente.get("/zabbix/hosts/srv-arquivos").json()
    assert d["interfaces"][0]["disponibilidade"] == "indisponível"
    assert d["grupos"] == ["Servidores"] and len(d["problemas_ativos"]) == 1


@respx.mock
def test_host_inexistente_404(cliente):
    respx.post(f"{ZBX}/api_jsonrpc.php").mock(side_effect=_rpc({"host.get": []}))
    assert cliente.get("/zabbix/hosts/nao-existe").status_code == 404


@respx.mock
def test_historico_resumo(cliente):
    item = {
        "itemid": "7",
        "name": "CPU",
        "key_": "system.cpu.util",
        "value_type": "0",
        "units": "%",
        "lastvalue": "30",
        "lastclock": "1766000000",
    }
    hist = [{"clock": "1766000000", "value": "30"}, {"clock": "1765999940", "value": "10"}]
    respx.post(f"{ZBX}/api_jsonrpc.php").mock(side_effect=_rpc({"item.get": [item], "history.get": hist}))
    d = cliente.get("/zabbix/historico", params={"host": "srv", "chave": "system.cpu.util"}).json()
    assert d["resumo"] == {"min": 10.0, "max": 30.0, "media": 20.0}
    assert d["unidade"] == "%"


@respx.mock
def test_erro_da_api_vira_502(cliente):
    respx.post(f"{ZBX}/api_jsonrpc.php").mock(side_effect=_rpc({}))
    r = cliente.get("/zabbix/problemas")
    assert r.status_code == 502 and "trigger.get" in r.json()["detail"]
    log = cliente.get("/auditoria").json()
    assert log[0]["ferramenta"] == "zabbix_problemas_ativos" and log[0]["resultado"] == "erro"

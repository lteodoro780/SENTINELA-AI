import httpx
import respx

from .conftest import GLPI, ZBX

CHAMADO = {"titulo": "Switch do bloco B sem gerência", "descricao": "Sem resposta SNMP desde 08h.", "urgencia": 4}


def test_escrita_desligada_por_padrao(cliente):
    assert cliente.post("/glpi/chamados", json=CHAMADO).status_code == 403
    assert cliente.post("/confirmar", json={"codigo": "123456"}).status_code == 403


@respx.mock
def test_criar_chamado_so_depois_de_confirmar(configurar, cliente):
    configurar(permitir_escrita=True)
    respx.get(f"{GLPI}/initSession").mock(return_value=httpx.Response(200, json={"session_token": "s"}))
    respx.get(f"{GLPI}/killSession").mock(return_value=httpx.Response(200, json=[]))
    criar = respx.post(f"{GLPI}/Ticket").mock(return_value=httpx.Response(201, json={"id": 99, "message": "ok"}))

    proposta = cliente.post("/glpi/chamados", json=CHAMADO).json()
    assert proposta["status"] == "aguardando_confirmacao" and len(proposta["codigo"]) == 6
    assert criar.call_count == 0  # nada foi criado ainda

    r = cliente.post("/confirmar", json={"codigo": proposta["codigo"]})
    assert r.status_code == 200 and r.json()["resultado"]["id"] == 99
    assert criar.call_count == 1

    # código é de uso único
    assert cliente.post("/confirmar", json={"codigo": proposta["codigo"]}).status_code == 404
    assert criar.call_count == 1


@respx.mock
def test_cancelar_descarta(configurar, cliente):
    configurar(permitir_escrita=True)
    ack = respx.post(f"{ZBX}/api_jsonrpc.php").mock(return_value=httpx.Response(200, json={"result": {}}))
    proposta = cliente.post("/zabbix/reconhecer", json={"eventid": "555", "mensagem": "Em análise"}).json()
    assert cliente.post("/cancelar", json={"codigo": proposta["codigo"]}).json() == {"cancelado": True}
    assert cliente.post("/confirmar", json={"codigo": proposta["codigo"]}).status_code == 404
    assert ack.call_count == 0


def test_codigo_mal_formado(configurar, cliente):
    configurar(permitir_escrita=True)
    assert cliente.post("/confirmar", json={"codigo": "abc"}).status_code == 422


def test_auditoria_nao_guarda_segredos(cliente):
    cliente.app.state.auditoria.registrar("x", {"user_token": "segredo", "texto": "ok"}, "ok")
    item = cliente.get("/auditoria").json()[0]
    assert item["parametros"]["user_token"] == "***" and item["parametros"]["texto"] == "ok"

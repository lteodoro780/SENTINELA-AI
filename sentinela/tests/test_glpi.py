import httpx
import respx

from .conftest import GLPI


def _sessao():
    respx.get(f"{GLPI}/initSession").mock(return_value=httpx.Response(200, json={"session_token": "s1"}))
    respx.get(f"{GLPI}/killSession").mock(return_value=httpx.Response(200, json=[]))


@respx.mock
def test_buscar_chamados_abertos(cliente):
    _sessao()
    rota = respx.get(f"{GLPI}/search/Ticket").mock(
        return_value=httpx.Response(
            200,
            json={
                "totalcount": 1,
                "data": [
                    {
                        "1": "Impressora do 2º andar",
                        "2": 42,
                        "3": 3,
                        "12": 2,
                        "15": "2026-12-20 09:00",
                        "19": "2026-12-21 10:00",
                    }
                ],
            },
        )
    )
    r = cliente.get("/glpi/chamados", params={"texto": "impressora"})
    assert r.status_code == 200
    c = r.json()[0]
    assert c["id"] == 42 and c["status"] == "em atendimento (atribuído)"
    q = rota.calls[0].request.url.params
    assert q["criteria[0][value]"] == "notold" and q["criteria[1][value]"] == "impressora"
    assert rota.calls[0].request.headers["Session-Token"] == "s1"


@respx.mock
def test_detalhes_chamado(cliente):
    _sessao()
    respx.get(f"{GLPI}/Ticket/42").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": 42,
                "name": "Impressora",
                "status": 4,
                "urgency": 4,
                "date": "2026-12-20",
                "date_mod": "2026-12-21",
                "content": "Não imprime",
                "itilcategories_id": "Hardware",
                "entities_id": "Raiz",
            },
        )
    )
    respx.get(f"{GLPI}/Ticket/42/ITILFollowup").mock(
        return_value=httpx.Response(
            200, json=[{"date": "2026-12-21", "users_id": "tecnico", "content": "Toner trocado"}]
        )
    )
    d = cliente.get("/glpi/chamados/42").json()
    assert d["status"] == "pendente" and d["urgencia"] == "alta"
    assert d["acompanhamentos"][0]["texto"] == "Toner trocado"


@respx.mock
def test_sessao_expirada_reabre(cliente):
    init = respx.get(f"{GLPI}/initSession").mock(
        side_effect=[
            httpx.Response(200, json={"session_token": "s1"}),
            httpx.Response(200, json={"session_token": "s2"}),
        ]
    )
    respx.get(f"{GLPI}/killSession").mock(return_value=httpx.Response(200, json=[]))
    respx.get(f"{GLPI}/search/Computer").mock(
        side_effect=[
            httpx.Response(401, json=["ERROR_SESSION_TOKEN_INVALID"]),
            httpx.Response(200, json={"data": [{"1": "PC-LAB-01", "2": 7, "5": "ABC123"}]}),
        ]
    )
    r = cliente.get("/glpi/ativos", params={"nome": "PC-LAB"})
    assert r.status_code == 200 and r.json()[0]["serie"] == "ABC123"
    assert init.call_count == 2


@respx.mock
def test_glpi_recusa_sessao(cliente):
    respx.get(f"{GLPI}/initSession").mock(return_value=httpx.Response(401, json=["ERROR"]))
    r = cliente.get("/glpi/chamados")
    assert r.status_code == 502 and "sessão" in r.json()["detail"]

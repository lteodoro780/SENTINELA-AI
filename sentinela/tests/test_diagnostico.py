import asyncio

import pytest

from app.diagnostico import AlvoNegado, ListaAlvos, porta_tcp


def resolver(lista, alvo):
    return asyncio.run(lista.resolver(alvo))


def test_ip_dentro_da_rede():
    assert resolver(ListaAlvos("10.20.0.0/16"), "10.20.3.4")[1] == ["10.20.3.4"]


@pytest.mark.parametrize("alvo", ["8.8.8.8", "10.21.0.1", "169.254.169.254"])
def test_ip_fora_da_rede(alvo):
    with pytest.raises(AlvoNegado):
        resolver(ListaAlvos("10.20.0.0/16"), alvo)


@pytest.mark.parametrize("alvo", ["http://10.20.0.1", "10.20.0.1:22", "a b", "10.20.0.1/x", ""])
def test_alvo_invalido(alvo):
    with pytest.raises(AlvoNegado):
        resolver(ListaAlvos("10.20.0.0/16"), alvo)


def test_lista_vazia_nega_tudo():
    with pytest.raises(AlvoNegado):
        resolver(ListaAlvos(""), "127.0.0.1")


def test_nome_resolvido_para_rede_permitida():
    assert "127.0.0.1" in resolver(ListaAlvos("127.0.0.0/8,::1/128"), "localhost")[1]


def test_porta_fechada_e_aberta():
    async def cenario():
        servidor = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        porta = servidor.sockets[0].getsockname()[1]
        aberta = await porta_tcp("127.0.0.1", porta, 2)
        servidor.close()
        await servidor.wait_closed()
        fechada = await porta_tcp("127.0.0.1", porta, 2)
        return aberta, fechada

    aberta, fechada = asyncio.run(cenario())
    assert aberta["aberta"] is True and fechada["aberta"] is False


def test_rota_nega_alvo_externo(cliente):
    r = cliente.get("/diagnostico/porta", params={"alvo": "8.8.8.8", "porta": 53})
    assert r.status_code == 403
    assert cliente.get("/auditoria").json()[0]["resultado"] == "negado"


def test_rota_dns_permitido(cliente):
    assert cliente.get("/diagnostico/dns", params={"alvo": "127.0.0.1"}).json()["enderecos"] == ["127.0.0.1"]


def test_interpretar_ping():
    from app.diagnostico import interpretar_ping

    saida = (
        "3 packets transmitted, 3 received, 0% packet loss, time 2003ms\n"
        "rtt min/avg/max/mdev = 0.041/0.052/0.067/0.010 ms\n"
    )
    r = interpretar_ping("10.20.0.1", 0, saida)
    assert r["respondeu"] is True and r["perda_pct"] == 0.0 and r["rtt_ms"]["media"] == 0.052
    falha = interpretar_ping("10.20.0.1", 1, "3 packets transmitted, 0 received, 100% packet loss")
    assert falha["respondeu"] is False and falha["perda_pct"] == 100.0 and falha["rtt_ms"] is None

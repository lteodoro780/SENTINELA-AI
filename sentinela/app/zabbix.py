"""Cliente mínimo da API JSON-RPC do Zabbix 6.4+/7.x (autenticação por token Bearer)."""

from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

SEVERIDADES = {
    0: "não classificada",
    1: "informação",
    2: "atenção",
    3: "média",
    4: "alta",
    5: "desastre",
}
DISPONIBILIDADE = {"0": "desconhecida", "1": "disponível", "2": "indisponível"}


class ZabbixErro(RuntimeError):
    pass


def _quando(clock: str | int | None) -> str | None:
    if not clock or str(clock) == "0":
        return None
    return datetime.fromtimestamp(int(clock), UTC).isoformat(timespec="seconds")


class Zabbix:
    def __init__(
        self,
        url: str,
        token: str,
        timeout: float = 10.0,
        verificar_tls: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if not url or not token:
            raise ZabbixErro("Zabbix não configurado (SENTINELA_ZABBIX_URL e SENTINELA_ZABBIX_TOKEN).")
        self.endpoint = url.rstrip("/") + "/api_jsonrpc.php"
        self._token = token
        self._client = httpx.AsyncClient(timeout=timeout, verify=verificar_tls, transport=transport)
        self._id = 0

    async def fechar(self) -> None:
        await self._client.aclose()

    async def chamar(self, metodo: str, params: dict[str, Any]) -> Any:
        self._id += 1
        resp = await self._client.post(
            self.endpoint,
            json={"jsonrpc": "2.0", "method": metodo, "params": params, "id": self._id},
            headers={"Authorization": f"Bearer {self._token}", "Content-Type": "application/json-rpc"},
        )
        resp.raise_for_status()
        corpo = resp.json()
        if "error" in corpo:
            erro = corpo["error"]
            raise ZabbixErro(f"{erro.get('message', 'erro')}: {erro.get('data', '')}".strip(": "))
        return corpo.get("result")

    async def problemas_ativos(
        self, severidade_minima: int = 2, host: str | None = None, limite: int = 20
    ) -> list[dict]:
        params: dict[str, Any] = {
            "output": ["triggerid", "description", "priority", "lastchange"],
            "only_true": True,
            "monitored": True,
            "active": True,
            "skipDependent": True,
            "filter": {"value": 1},
            "min_severity": severidade_minima,
            "expandDescription": True,
            "selectHosts": ["hostid", "name"],
            "selectLastEvent": ["eventid", "acknowledged", "clock"],
            "sortfield": ["priority", "lastchange"],
            "sortorder": "DESC",
            "limit": limite,
        }
        if host:
            params["host"] = host
        gatilhos = await self.chamar("trigger.get", params)
        problemas = []
        for g in gatilhos or []:
            evento = g.get("lastEvent") or {}
            problemas.append(
                {
                    "problema": g["description"],
                    "severidade": SEVERIDADES.get(int(g["priority"]), g["priority"]),
                    "hosts": [h["name"] for h in g.get("hosts", [])],
                    "desde": _quando(g.get("lastchange")),
                    "reconhecido": str(evento.get("acknowledged", "0")) == "1",
                    "eventid": evento.get("eventid"),
                }
            )
        return problemas

    async def status_host(self, nome: str) -> dict | None:
        hosts = await self.chamar(
            "host.get",
            {
                "output": ["hostid", "host", "name", "status", "maintenance_status"],
                "search": {"name": nome, "host": nome},
                "searchByAny": True,
                "selectInterfaces": ["ip", "dns", "type", "available", "error"],
                "selectHostGroups": ["name"],
                "limit": 5,
            },
        )
        if not hosts:
            return None
        h = hosts[0]
        problemas = await self.problemas_ativos(severidade_minima=0, host=h["host"], limite=20)
        return {
            "nome": h["name"],
            "host": h["host"],
            "monitorado": h.get("status") == "0",
            "em_manutencao": h.get("maintenance_status") == "1",
            "grupos": [g["name"] for g in h.get("hostgroups", [])],
            "interfaces": [
                {
                    "endereco": i.get("ip") or i.get("dns"),
                    "disponibilidade": DISPONIBILIDADE.get(str(i.get("available")), "desconhecida"),
                    "erro": i.get("error") or None,
                }
                for i in h.get("interfaces", [])
            ],
            "problemas_ativos": problemas,
            "outros_resultados": [x["name"] for x in hosts[1:]],
        }

    async def hosts_indisponiveis(self, limite: int = 50) -> list[dict]:
        hosts = await self.chamar(
            "host.get",
            {
                "output": ["host", "name"],
                "monitored_hosts": True,
                "selectInterfaces": ["ip", "dns", "available", "error"],
            },
        )
        fora = []
        for h in hosts or []:
            ruins = [i for i in h.get("interfaces", []) if str(i.get("available")) == "2"]
            if ruins:
                fora.append(
                    {
                        "nome": h["name"],
                        "interfaces": [
                            {"endereco": i.get("ip") or i.get("dns"), "erro": i.get("error") or None} for i in ruins
                        ],
                    }
                )
        return fora[:limite]

    async def historico_item(self, host: str, chave: str, horas: int = 6, limite: int = 100) -> dict | None:
        itens = await self.chamar(
            "item.get",
            {
                "output": ["itemid", "name", "key_", "value_type", "units", "lastvalue", "lastclock"],
                "host": host,
                "search": {"key_": chave},
                "limit": 1,
            },
        )
        if not itens:
            return None
        item = itens[0]
        inicio = int((datetime.now(UTC) - timedelta(hours=horas)).timestamp())
        valores = await self.chamar(
            "history.get",
            {
                "output": "extend",
                "history": int(item["value_type"]),
                "itemids": [item["itemid"]],
                "time_from": inicio,
                "sortfield": "clock",
                "sortorder": "DESC",
                "limit": limite,
            },
        )
        serie = [{"quando": _quando(v["clock"]), "valor": v["value"]} for v in valores or []]
        numeros = []
        for v in serie:
            try:
                numeros.append(float(v["valor"]))
            except (TypeError, ValueError):
                pass
        resumo = None
        if numeros:
            resumo = {"min": min(numeros), "max": max(numeros), "media": round(sum(numeros) / len(numeros), 3)}
        return {
            "item": item["name"],
            "chave": item["key_"],
            "unidade": item.get("units") or "",
            "ultimo_valor": item.get("lastvalue"),
            "ultima_coleta": _quando(item.get("lastclock")),
            "horas": horas,
            "resumo": resumo,
            "valores": serie,
        }

    async def reconhecer_evento(self, eventid: str, mensagem: str) -> Any:
        # action 6 = reconhecer (2) + adicionar mensagem (4)
        return await self.chamar("event.acknowledge", {"eventids": [eventid], "action": 6, "message": mensagem})

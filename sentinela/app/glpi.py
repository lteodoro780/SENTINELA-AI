"""Cliente mínimo da API REST v1 do GLPI 10 (App-Token + token pessoal do usuário de serviço)."""

from typing import Any

import httpx

STATUS_CHAMADO = {
    1: "novo",
    2: "em atendimento (atribuído)",
    3: "em atendimento (planejado)",
    4: "pendente",
    5: "solucionado",
    6: "fechado",
}
URGENCIA = {1: "muito baixa", 2: "baixa", 3: "média", 4: "alta", 5: "muito alta"}

# IDs das opções de busca padrão do GLPI 10 (listSearchOptions).
_TICKET = {"nome": "1", "id": "2", "prioridade": "3", "status": "12", "aberto_em": "15", "atualizado_em": "19"}
_COMPUTADOR = {"nome": "1", "id": "2", "local": "3", "serie": "5", "patrimonio": "6", "estado": "31"}


class GlpiErro(RuntimeError):
    pass


def _status(valor: Any) -> str:
    try:
        return STATUS_CHAMADO.get(int(valor), str(valor))
    except (TypeError, ValueError):
        return str(valor)


def _parametros_busca(campos: dict[str, str], criterios: list[tuple[str, str, str]], limite: int) -> dict:
    params: dict[str, Any] = {
        "range": f"0-{max(limite, 1) - 1}",
        "sort": campos.get("atualizado_em", "2"),
        "order": "DESC",
    }
    for i, campo in enumerate(campos.values()):
        params[f"forcedisplay[{i}]"] = campo
    for i, (campo, tipo, valor) in enumerate(criterios):
        if i:
            params[f"criteria[{i}][link]"] = "AND"
        params[f"criteria[{i}][field]"] = campo
        params[f"criteria[{i}][searchtype]"] = tipo
        params[f"criteria[{i}][value]"] = valor
    return params


def _linhas(resposta: dict, campos: dict[str, str]) -> list[dict]:
    linhas = []
    for linha in resposta.get("data", []) or []:
        linhas.append({nome: linha.get(campo) for nome, campo in campos.items()})
    return linhas


class Glpi:
    def __init__(
        self,
        url: str,
        app_token: str,
        user_token: str,
        timeout: float = 10.0,
        verificar_tls: bool = True,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        if not url or not app_token or not user_token:
            raise GlpiErro("GLPI não configurado (SENTINELA_GLPI_URL, _APP_TOKEN e _USER_TOKEN).")
        self.base = url.rstrip("/")
        self._app = app_token
        self._user = user_token
        self._sessao: str | None = None
        self._client = httpx.AsyncClient(timeout=timeout, verify=verificar_tls, transport=transport)

    async def _abrir(self) -> None:
        resp = await self._client.get(
            f"{self.base}/initSession",
            headers={"App-Token": self._app, "Authorization": f"user_token {self._user}"},
        )
        if resp.status_code != 200:
            raise GlpiErro(f"GLPI recusou a sessão (HTTP {resp.status_code}).")
        self._sessao = resp.json()["session_token"]

    async def fechar(self) -> None:
        if self._sessao:
            try:
                await self._client.get(f"{self.base}/killSession", headers=self._cabecalhos())
            except httpx.HTTPError:
                pass
            self._sessao = None
        await self._client.aclose()

    def _cabecalhos(self) -> dict:
        return {"App-Token": self._app, "Session-Token": self._sessao or "", "Content-Type": "application/json"}

    async def _req(self, metodo: str, caminho: str, **kwargs) -> Any:
        if not self._sessao:
            await self._abrir()
        resp = await self._client.request(metodo, f"{self.base}/{caminho}", headers=self._cabecalhos(), **kwargs)
        if resp.status_code == 401:  # sessão expirada: abre outra e tenta uma vez
            await self._abrir()
            resp = await self._client.request(metodo, f"{self.base}/{caminho}", headers=self._cabecalhos(), **kwargs)
        if resp.status_code >= 400:
            raise GlpiErro(f"GLPI respondeu HTTP {resp.status_code} em {caminho}: {resp.text[:200]}")
        return resp.json() if resp.content else None

    async def buscar_chamados(
        self, texto: str | None = None, somente_abertos: bool = True, limite: int = 20
    ) -> list[dict]:
        criterios = []
        if somente_abertos:
            criterios.append((_TICKET["status"], "equals", "notold"))
        if texto:
            criterios.append((_TICKET["nome"], "contains", texto))
        dados = await self._req("GET", "search/Ticket", params=_parametros_busca(_TICKET, criterios, limite))
        linhas = _linhas(dados or {}, _TICKET)
        for linha in linhas:
            linha["status"] = _status(linha["status"])
        return linhas

    async def detalhes_chamado(self, chamado_id: int) -> dict:
        t = await self._req("GET", f"Ticket/{chamado_id}", params={"expand_dropdowns": "true"})
        acompanhamentos = await self._req(
            "GET", f"Ticket/{chamado_id}/ITILFollowup", params={"range": "0-19", "sort": "date", "order": "DESC"}
        )
        return {
            "id": t.get("id"),
            "titulo": t.get("name"),
            "status": _status(t.get("status")),
            "urgencia": URGENCIA.get(t.get("urgency"), t.get("urgency")),
            "aberto_em": t.get("date"),
            "atualizado_em": t.get("date_mod"),
            "categoria": t.get("itilcategories_id"),
            "entidade": t.get("entities_id"),
            "descricao": t.get("content"),
            "acompanhamentos": [
                {"quando": a.get("date"), "autor": a.get("users_id"), "texto": a.get("content")}
                for a in (acompanhamentos or [])
            ],
        }

    async def buscar_ativo(self, nome: str, limite: int = 10) -> list[dict]:
        dados = await self._req(
            "GET",
            "search/Computer",
            params=_parametros_busca(
                {k: v for k, v in _COMPUTADOR.items()}, [(_COMPUTADOR["nome"], "contains", nome)], limite
            ),
        )
        return _linhas(dados or {}, _COMPUTADOR)

    async def criar_chamado(self, titulo: str, descricao: str, urgencia: int = 3) -> dict:
        r = await self._req(
            "POST", "Ticket", json={"input": {"name": titulo, "content": descricao, "urgency": urgencia, "type": 1}}
        )
        return {"id": r.get("id"), "mensagem": r.get("message")}

    async def adicionar_acompanhamento(self, chamado_id: int, texto: str) -> dict:
        r = await self._req(
            "POST",
            f"Ticket/{chamado_id}/ITILFollowup",
            json={"input": {"itemtype": "Ticket", "items_id": chamado_id, "content": texto}},
        )
        return {"id": r.get("id"), "mensagem": r.get("message")}

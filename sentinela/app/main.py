"""Sentinela 2.0: servidor de ferramentas OpenAPI para o Open WebUI.

Cada rota com operation_id vira uma ferramenta que o modelo pode chamar.
Leitura é livre (com autenticação); escrita exige SENTINELA_PERMITIR_ESCRITA=true
e confirmação explícita do usuário por código de uso único.
"""

import hmac
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from . import diagnostico
from .auditoria import Auditoria
from .config import Settings, get_settings
from .confirmacao import Confirmacoes
from .glpi import Glpi, GlpiErro
from .zabbix import Zabbix, ZabbixErro

VERSAO = "2.0.0"

DESCRICAO = """
Ferramentas de apoio à equipe de infraestrutura: consulta ao **Zabbix** (problemas, hosts, histórico),
ao **GLPI** (chamados e ativos) e diagnósticos de rede limitados a alvos autorizados.

Regras para o modelo:
- Responda com base no que as ferramentas retornarem; não invente hosts, chamados ou valores.
- Ferramentas de escrita não executam nada sozinhas: devolvem um código. Mostre a ação ao usuário
  e só chame `confirmar_acao` depois de um "sim" explícito dele.
"""


@asynccontextmanager
async def _vida(app: FastAPI) -> AsyncIterator[None]:
    s = get_settings()
    app.state.auditoria = Auditoria(s.auditoria_db)
    app.state.confirmacoes = Confirmacoes(s.confirmacao_ttl_s)
    yield


app = FastAPI(title="Sentinela", version=VERSAO, description=DESCRICAO, lifespan=_vida)
_bearer = HTTPBearer(auto_error=False)


def autenticar(
    cred: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    s: Annotated[Settings, Depends(get_settings)],
) -> None:
    esperado = s.api_key.get_secret_value()
    if not esperado:
        raise HTTPException(503, "Defina SENTINELA_API_KEY antes de usar o servidor.")
    if cred is None or not hmac.compare_digest(cred.credentials.encode(), esperado.encode()):
        raise HTTPException(401, "Token inválido.", headers={"WWW-Authenticate": "Bearer"})


Autenticado = Depends(autenticar)


# Fábricas substituíveis nos testes (app.dependency_overrides).
def fabrica_zabbix(s: Annotated[Settings, Depends(get_settings)]) -> Callable[[], Zabbix]:
    return lambda: Zabbix(s.zabbix_url, s.zabbix_token.get_secret_value(), s.timeout_s, s.verificar_tls)


def fabrica_glpi(s: Annotated[Settings, Depends(get_settings)]) -> Callable[[], Glpi]:
    return lambda: Glpi(
        s.glpi_url,
        s.glpi_app_token.get_secret_value(),
        s.glpi_user_token.get_secret_value(),
        s.timeout_s,
        s.verificar_tls,
    )


async def _executar(request: Request, ferramenta: str, params: dict, acao) -> Any:
    auditoria: Auditoria = request.app.state.auditoria
    try:
        resultado = await acao()
    except (ZabbixErro, GlpiErro) as erro:
        auditoria.registrar(ferramenta, params, "erro", str(erro))
        raise HTTPException(502, str(erro)) from erro
    except diagnostico.AlvoNegado as erro:
        auditoria.registrar(ferramenta, params, "negado", str(erro))
        raise HTTPException(403, str(erro)) from erro
    except (httpx.HTTPError, OSError, TimeoutError) as erro:
        auditoria.registrar(ferramenta, params, "erro", type(erro).__name__)
        raise HTTPException(502, f"Falha de comunicação: {type(erro).__name__}") from erro
    auditoria.registrar(ferramenta, params, "ok")
    return resultado


async def _com_zabbix(fabrica, fn):
    z = fabrica()
    try:
        return await fn(z)
    finally:
        await z.fechar()


async def _com_glpi(fabrica, fn):
    g = fabrica()
    try:
        return await fn(g)
    finally:
        await g.fechar()


def _exigir_escrita(s: Settings) -> None:
    if not s.permitir_escrita:
        raise HTTPException(403, "Ações de escrita estão desligadas (SENTINELA_PERMITIR_ESCRITA=false).")


# ---------------------------------------------------------------- saúde
@app.get("/saude", include_in_schema=False)
async def saude() -> dict:
    return {"status": "ok", "versao": VERSAO}


# ---------------------------------------------------------------- Zabbix
@app.get(
    "/zabbix/problemas",
    operation_id="zabbix_problemas_ativos",
    dependencies=[Autenticado],
    summary="Problemas ativos no Zabbix, do mais grave ao menos grave.",
)
async def zabbix_problemas(
    request: Request,
    fabrica: Annotated[Callable[[], Zabbix], Depends(fabrica_zabbix)],
    s: Annotated[Settings, Depends(get_settings)],
    severidade_minima: Annotated[int, Query(ge=0, le=5, description="0 não classificada … 5 desastre")] = 2,
    host: Annotated[str | None, Query(max_length=128, description="Filtrar por nome técnico do host")] = None,
    limite: Annotated[int, Query(ge=1, le=200)] = 20,
) -> list[dict]:
    limite = min(limite, s.max_itens)
    return await _executar(
        request,
        "zabbix_problemas_ativos",
        {"severidade_minima": severidade_minima, "host": host, "limite": limite},
        lambda: _com_zabbix(fabrica, lambda z: z.problemas_ativos(severidade_minima, host, limite)),
    )


@app.get(
    "/zabbix/hosts/{nome}",
    operation_id="zabbix_status_host",
    dependencies=[Autenticado],
    summary="Situação de um host: disponibilidade das interfaces, grupos e problemas ativos.",
)
async def zabbix_host(
    request: Request, nome: str, fabrica: Annotated[Callable[[], Zabbix], Depends(fabrica_zabbix)]
) -> dict:
    async def acao():
        r = await _com_zabbix(fabrica, lambda z: z.status_host(nome))
        if r is None:
            raise HTTPException(404, f"Nenhum host encontrado com '{nome}'.")
        return r

    return await _executar(request, "zabbix_status_host", {"nome": nome}, acao)


@app.get(
    "/zabbix/indisponiveis",
    operation_id="zabbix_hosts_indisponiveis",
    dependencies=[Autenticado],
    summary="Hosts monitorados com alguma interface indisponível.",
)
async def zabbix_indisponiveis(
    request: Request,
    fabrica: Annotated[Callable[[], Zabbix], Depends(fabrica_zabbix)],
    s: Annotated[Settings, Depends(get_settings)],
) -> list[dict]:
    return await _executar(
        request,
        "zabbix_hosts_indisponiveis",
        {},
        lambda: _com_zabbix(fabrica, lambda z: z.hosts_indisponiveis(s.max_itens)),
    )


@app.get(
    "/zabbix/historico",
    operation_id="zabbix_historico_item",
    dependencies=[Autenticado],
    summary="Últimos valores de um item (ex.: system.cpu.util, vfs.fs.size[/,pused]) com mín/máx/média.",
)
async def zabbix_historico(
    request: Request,
    fabrica: Annotated[Callable[[], Zabbix], Depends(fabrica_zabbix)],
    host: Annotated[str, Query(min_length=1, max_length=128)],
    chave: Annotated[str, Query(min_length=1, max_length=255, description="Chave do item ou parte dela")],
    horas: Annotated[int, Query(ge=1, le=168)] = 6,
) -> dict:
    async def acao():
        r = await _com_zabbix(fabrica, lambda z: z.historico_item(host, chave, horas))
        if r is None:
            raise HTTPException(404, f"Item '{chave}' não encontrado no host '{host}'.")
        return r

    return await _executar(request, "zabbix_historico_item", {"host": host, "chave": chave, "horas": horas}, acao)


class Reconhecimento(BaseModel):
    eventid: str = Field(pattern=r"^\d{1,20}$")
    mensagem: str = Field(min_length=3, max_length=500)


@app.post(
    "/zabbix/reconhecer",
    operation_id="zabbix_reconhecer_problema",
    dependencies=[Autenticado],
    summary="Propõe reconhecer um problema com mensagem. NÃO executa: devolve código para confirmação.",
)
async def zabbix_reconhecer(
    request: Request,
    corpo: Reconhecimento,
    fabrica: Annotated[Callable[[], Zabbix], Depends(fabrica_zabbix)],
    s: Annotated[Settings, Depends(get_settings)],
) -> dict:
    _exigir_escrita(s)
    proposta = request.app.state.confirmacoes.propor(
        "zabbix_reconhecer_problema",
        f'Reconhecer o evento {corpo.eventid} no Zabbix com a mensagem: "{corpo.mensagem}"',
        lambda: _com_zabbix(fabrica, lambda z: z.reconhecer_evento(corpo.eventid, corpo.mensagem)),
    )
    request.app.state.auditoria.registrar("zabbix_reconhecer_problema", corpo.model_dump(), "proposto")
    return proposta


# ---------------------------------------------------------------- GLPI
@app.get(
    "/glpi/chamados",
    operation_id="glpi_buscar_chamados",
    dependencies=[Autenticado],
    summary="Lista chamados do GLPI, opcionalmente filtrando pelo título.",
)
async def glpi_chamados(
    request: Request,
    fabrica: Annotated[Callable[[], Glpi], Depends(fabrica_glpi)],
    s: Annotated[Settings, Depends(get_settings)],
    texto: Annotated[str | None, Query(max_length=120, description="Trecho do título")] = None,
    somente_abertos: bool = True,
    limite: Annotated[int, Query(ge=1, le=200)] = 20,
) -> list[dict]:
    limite = min(limite, s.max_itens)
    return await _executar(
        request,
        "glpi_buscar_chamados",
        {"texto": texto, "somente_abertos": somente_abertos, "limite": limite},
        lambda: _com_glpi(fabrica, lambda g: g.buscar_chamados(texto, somente_abertos, limite)),
    )


@app.get(
    "/glpi/chamados/{chamado_id}",
    operation_id="glpi_detalhes_chamado",
    dependencies=[Autenticado],
    summary="Detalhes de um chamado com os acompanhamentos mais recentes.",
)
async def glpi_chamado(
    request: Request, chamado_id: int, fabrica: Annotated[Callable[[], Glpi], Depends(fabrica_glpi)]
) -> dict:
    return await _executar(
        request,
        "glpi_detalhes_chamado",
        {"chamado_id": chamado_id},
        lambda: _com_glpi(fabrica, lambda g: g.detalhes_chamado(chamado_id)),
    )


@app.get(
    "/glpi/ativos",
    operation_id="glpi_buscar_ativo",
    dependencies=[Autenticado],
    summary="Procura computadores no inventário do GLPI pelo nome.",
)
async def glpi_ativos(
    request: Request,
    fabrica: Annotated[Callable[[], Glpi], Depends(fabrica_glpi)],
    nome: Annotated[str, Query(min_length=2, max_length=120)],
) -> list[dict]:
    return await _executar(
        request, "glpi_buscar_ativo", {"nome": nome}, lambda: _com_glpi(fabrica, lambda g: g.buscar_ativo(nome))
    )


class NovoChamado(BaseModel):
    titulo: str = Field(min_length=5, max_length=200)
    descricao: str = Field(min_length=10, max_length=5000)
    urgencia: int = Field(default=3, ge=1, le=5, description="1 muito baixa … 5 muito alta")


@app.post(
    "/glpi/chamados",
    operation_id="glpi_criar_chamado",
    dependencies=[Autenticado],
    summary="Propõe abrir um chamado no GLPI. NÃO executa: devolve código para confirmação.",
)
async def glpi_criar(
    request: Request,
    corpo: NovoChamado,
    fabrica: Annotated[Callable[[], Glpi], Depends(fabrica_glpi)],
    s: Annotated[Settings, Depends(get_settings)],
) -> dict:
    _exigir_escrita(s)
    proposta = request.app.state.confirmacoes.propor(
        "glpi_criar_chamado",
        f'Abrir chamado "{corpo.titulo}" (urgência {corpo.urgencia}) no GLPI.',
        lambda: _com_glpi(fabrica, lambda g: g.criar_chamado(corpo.titulo, corpo.descricao, corpo.urgencia)),
    )
    request.app.state.auditoria.registrar("glpi_criar_chamado", corpo.model_dump(), "proposto")
    return proposta


class Acompanhamento(BaseModel):
    texto: str = Field(min_length=3, max_length=5000)


@app.post(
    "/glpi/chamados/{chamado_id}/acompanhamentos",
    operation_id="glpi_adicionar_acompanhamento",
    dependencies=[Autenticado],
    summary="Propõe registrar um acompanhamento num chamado. NÃO executa: devolve código para confirmação.",
)
async def glpi_acompanhar(
    request: Request,
    chamado_id: int,
    corpo: Acompanhamento,
    fabrica: Annotated[Callable[[], Glpi], Depends(fabrica_glpi)],
    s: Annotated[Settings, Depends(get_settings)],
) -> dict:
    _exigir_escrita(s)
    proposta = request.app.state.confirmacoes.propor(
        "glpi_adicionar_acompanhamento",
        f'Adicionar acompanhamento ao chamado {chamado_id}: "{corpo.texto[:120]}"',
        lambda: _com_glpi(fabrica, lambda g: g.adicionar_acompanhamento(chamado_id, corpo.texto)),
    )
    request.app.state.auditoria.registrar(
        "glpi_adicionar_acompanhamento", {"chamado_id": chamado_id, **corpo.model_dump()}, "proposto"
    )
    return proposta


# ---------------------------------------------------------------- confirmação
class Codigo(BaseModel):
    codigo: str = Field(pattern=r"^\d{6}$")


@app.post(
    "/confirmar",
    operation_id="confirmar_acao",
    dependencies=[Autenticado],
    summary="Executa uma ação proposta, SOMENTE depois que o usuário disse sim explicitamente.",
)
async def confirmar(request: Request, corpo: Codigo, s: Annotated[Settings, Depends(get_settings)]) -> dict:
    _exigir_escrita(s)
    pendente = request.app.state.confirmacoes.retirar(corpo.codigo)
    if pendente is None:
        request.app.state.auditoria.registrar("confirmar_acao", corpo.model_dump(), "negado", "código inválido")
        raise HTTPException(404, "Código inexistente, já usado ou expirado. Proponha a ação de novo.")
    resultado = await _executar(
        request,
        pendente.ferramenta + ":confirmado",
        {"codigo": corpo.codigo, "acao": pendente.descricao},
        pendente.executar,
    )
    return {"status": "executado", "acao": pendente.descricao, "resultado": resultado}


@app.post(
    "/cancelar",
    operation_id="cancelar_acao",
    dependencies=[Autenticado],
    summary="Descarta uma ação proposta que o usuário não quer mais.",
)
async def cancelar(request: Request, corpo: Codigo) -> dict:
    ok = request.app.state.confirmacoes.cancelar(corpo.codigo)
    request.app.state.auditoria.registrar("cancelar_acao", corpo.model_dump(), "ok" if ok else "inexistente")
    return {"cancelado": ok}


# ---------------------------------------------------------------- diagnóstico
def _alvos(s: Settings) -> diagnostico.ListaAlvos:
    return diagnostico.ListaAlvos(s.alvos_permitidos)


@app.get(
    "/diagnostico/ping",
    operation_id="diagnostico_ping",
    dependencies=[Autenticado],
    summary="Ping a partir do servidor da Sentinela (só alvos permitidos).",
)
async def diag_ping(
    request: Request,
    s: Annotated[Settings, Depends(get_settings)],
    alvo: Annotated[str, Query(min_length=1, max_length=253)],
) -> dict:
    async def acao():
        _, ips = await _alvos(s).resolver(alvo)
        return await diagnostico.ping(ips[0])

    return await _executar(request, "diagnostico_ping", {"alvo": alvo}, acao)


@app.get(
    "/diagnostico/dns",
    operation_id="diagnostico_dns",
    dependencies=[Autenticado],
    summary="Resolve um nome e diz se ele está dentro dos alvos permitidos.",
)
async def diag_dns(
    request: Request,
    s: Annotated[Settings, Depends(get_settings)],
    alvo: Annotated[str, Query(min_length=1, max_length=253)],
) -> dict:
    async def acao():
        nome, ips = await _alvos(s).resolver(alvo)
        return {"alvo": nome, "enderecos": ips}

    return await _executar(request, "diagnostico_dns", {"alvo": alvo}, acao)


@app.get(
    "/diagnostico/porta",
    operation_id="diagnostico_porta_tcp",
    dependencies=[Autenticado],
    summary="Testa se uma porta TCP aceita conexão (só alvos permitidos).",
)
async def diag_porta(
    request: Request,
    s: Annotated[Settings, Depends(get_settings)],
    alvo: Annotated[str, Query(min_length=1, max_length=253)],
    porta: Annotated[int, Query(ge=1, le=65535)],
) -> dict:
    async def acao():
        _, ips = await _alvos(s).resolver(alvo)
        return await diagnostico.porta_tcp(ips[0], porta, s.timeout_s)

    return await _executar(request, "diagnostico_porta_tcp", {"alvo": alvo, "porta": porta}, acao)


@app.get(
    "/diagnostico/http",
    operation_id="diagnostico_http",
    dependencies=[Autenticado],
    summary="Faz um GET num serviço web interno e mostra status e tempo (sem seguir redirecionamentos).",
)
async def diag_http(
    request: Request,
    s: Annotated[Settings, Depends(get_settings)],
    alvo: Annotated[str, Query(min_length=1, max_length=253)],
    https: bool = True,
    porta: Annotated[int | None, Query(ge=1, le=65535)] = None,
    caminho: Annotated[str, Query(max_length=200)] = "/",
) -> dict:
    async def acao():
        nome, _ = await _alvos(s).resolver(alvo)
        return await diagnostico.http_status(nome, porta, https, caminho, s.timeout_s, s.verificar_tls)

    return await _executar(
        request, "diagnostico_http", {"alvo": alvo, "https": https, "porta": porta, "caminho": caminho}, acao
    )


# ---------------------------------------------------------------- panorama e auditoria
@app.get(
    "/panorama",
    operation_id="panorama_operacao",
    dependencies=[Autenticado],
    summary="Resumo para começar o turno: problemas graves, hosts fora e chamados abertos.",
)
async def panorama(
    request: Request,
    fz: Annotated[Callable[[], Zabbix], Depends(fabrica_zabbix)],
    fg: Annotated[Callable[[], Glpi], Depends(fabrica_glpi)],
) -> dict:
    resumo: dict[str, Any] = {}
    try:
        resumo["problemas_graves"] = await _com_zabbix(fz, lambda z: z.problemas_ativos(4, None, 10))
        resumo["hosts_indisponiveis"] = await _com_zabbix(fz, lambda z: z.hosts_indisponiveis(20))
    except (ZabbixErro, httpx.HTTPError, OSError) as erro:
        resumo["zabbix_erro"] = str(erro) or type(erro).__name__
    try:
        resumo["chamados_abertos"] = await _com_glpi(fg, lambda g: g.buscar_chamados(None, True, 15))
    except (GlpiErro, httpx.HTTPError, OSError) as erro:
        resumo["glpi_erro"] = str(erro) or type(erro).__name__
    request.app.state.auditoria.registrar("panorama_operacao", {}, "ok")
    return resumo


@app.get(
    "/auditoria",
    operation_id="auditoria_recente",
    dependencies=[Autenticado],
    summary="Últimas chamadas de ferramentas registradas (sem segredos).",
)
async def auditoria_recente(request: Request, limite: Annotated[int, Query(ge=1, le=200)] = 30) -> list[dict]:
    return request.app.state.auditoria.recentes(limite)

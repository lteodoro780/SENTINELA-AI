"""Ações que alteram sistemas passam por duas etapas.

1. A ferramenta de escrita não executa nada: guarda a ação e devolve um código curto.
2. A IA mostra o resumo ao usuário; só com o "sim" dele chama `confirmar_acao(codigo)`.

O código é de uso único, expira (SENTINELA_CONFIRMACAO_TTL_S) e fica só na memória do processo.
"""

import secrets
import threading
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

Executor = Callable[[], Awaitable[Any]]


@dataclass
class Pendente:
    descricao: str
    executar: Executor
    ferramenta: str
    expira_em: float


class Confirmacoes:
    def __init__(self, ttl_s: int):
        self.ttl_s = ttl_s
        self._pendentes: dict[str, Pendente] = {}
        self._lock = threading.Lock()

    def _limpar_expiradas(self) -> None:
        agora = time.monotonic()
        for codigo in [c for c, p in self._pendentes.items() if p.expira_em < agora]:
            del self._pendentes[codigo]

    def propor(self, ferramenta: str, descricao: str, executar: Executor) -> dict:
        codigo = f"{secrets.randbelow(10**6):06d}"
        with self._lock:
            self._limpar_expiradas()
            while codigo in self._pendentes:
                codigo = f"{secrets.randbelow(10**6):06d}"
            self._pendentes[codigo] = Pendente(descricao, executar, ferramenta, time.monotonic() + self.ttl_s)
        return {
            "status": "aguardando_confirmacao",
            "codigo": codigo,
            "acao": descricao,
            "expira_em_segundos": self.ttl_s,
            "instrucao": (
                "Mostre a ação ao usuário e peça confirmação explícita. "
                "Só chame confirmar_acao com este código se ele responder que sim."
            ),
        }

    def retirar(self, codigo: str) -> Pendente | None:
        with self._lock:
            self._limpar_expiradas()
            return self._pendentes.pop(codigo.strip(), None)

    def cancelar(self, codigo: str) -> bool:
        return self.retirar(codigo) is not None

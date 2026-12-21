"""Registro de cada chamada de ferramenta em SQLite (sem segredos)."""

import json
import re
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

_SENSIVEL = re.compile(r"(token|senha|password|secret|key)", re.IGNORECASE)
_lock = threading.Lock()


def _limpar(dados: dict) -> dict:
    limpo = {}
    for chave, valor in dados.items():
        if _SENSIVEL.search(chave):
            limpo[chave] = "***"
        elif isinstance(valor, str) and len(valor) > 300:
            limpo[chave] = valor[:300] + "…"
        else:
            limpo[chave] = valor
    return limpo


class Auditoria:
    def __init__(self, caminho: str):
        self.caminho = caminho
        if caminho != ":memory:":
            Path(caminho).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(caminho, check_same_thread=False)
        self._conn.execute(
            """CREATE TABLE IF NOT EXISTS eventos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quando TEXT NOT NULL,
                ferramenta TEXT NOT NULL,
                parametros TEXT NOT NULL,
                resultado TEXT NOT NULL,
                detalhe TEXT
            )"""
        )
        self._conn.commit()

    def registrar(self, ferramenta: str, parametros: dict, resultado: str, detalhe: str = "") -> None:
        with _lock:
            self._conn.execute(
                "INSERT INTO eventos (quando, ferramenta, parametros, resultado, detalhe) VALUES (?,?,?,?,?)",
                (
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    ferramenta,
                    json.dumps(_limpar(parametros), ensure_ascii=False, default=str),
                    resultado,
                    detalhe[:500],
                ),
            )
            self._conn.commit()

    def recentes(self, limite: int = 50) -> list[dict]:
        with _lock:
            linhas = self._conn.execute(
                "SELECT quando, ferramenta, parametros, resultado, detalhe FROM eventos ORDER BY id DESC LIMIT ?",
                (limite,),
            ).fetchall()
        return [
            {"quando": q, "ferramenta": f, "parametros": json.loads(p), "resultado": r, "detalhe": d}
            for q, f, p, r, d in linhas
        ]

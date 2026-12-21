"""Diagnósticos de rede restritos a alvos permitidos (SENTINELA_ALVOS_PERMITIDOS)."""

import asyncio
import ipaddress
import re
import socket
import time

import httpx

_HOST_VALIDO = re.compile(r"^[A-Za-z0-9.-]{1,253}$")


class AlvoNegado(PermissionError):
    pass


class ListaAlvos:
    """Redes CIDR e domínios (ex.: 10.0.0.0/8, monitoramento.local). Domínio casa ele e subdomínios."""

    def __init__(self, texto: str):
        self.redes: list[ipaddress._BaseNetwork] = []
        self.dominios: list[str] = []
        for parte in (p.strip().lower() for p in texto.split(",")):
            if not parte:
                continue
            try:
                self.redes.append(ipaddress.ip_network(parte, strict=False))
            except ValueError:
                self.dominios.append(parte.lstrip("."))

    def _ip_ok(self, ip: str) -> bool:
        endereco = ipaddress.ip_address(ip)
        return any(endereco in rede for rede in self.redes)

    def _dominio_ok(self, nome: str) -> bool:
        nome = nome.lower().rstrip(".")
        return any(nome == d or nome.endswith("." + d) for d in self.dominios)

    async def resolver(self, alvo: str) -> tuple[str, list[str]]:
        """Devolve (alvo, IPs) se for permitido; senão levanta AlvoNegado."""
        alvo = alvo.strip()
        if not _HOST_VALIDO.match(alvo):
            raise AlvoNegado("Alvo inválido. Use um IP ou nome de host, sem esquema, porta ou caminho.")
        try:
            ipaddress.ip_address(alvo)
            ips = [alvo]
            por_nome = False
        except ValueError:
            infos = await asyncio.get_running_loop().getaddrinfo(alvo, None, type=socket.SOCK_STREAM)
            ips = sorted({i[4][0] for i in infos})
            por_nome = True
        if not ips:
            raise AlvoNegado(f"{alvo} não resolveu para nenhum endereço.")
        permitido = all(self._ip_ok(ip) for ip in ips) or (por_nome and self._dominio_ok(alvo))
        if not permitido:
            raise AlvoNegado(
                f"{alvo} está fora dos alvos permitidos. Peça ao administrador para incluí-lo em "
                "SENTINELA_ALVOS_PERMITIDOS."
            )
        return alvo, ips


def interpretar_ping(ip: str, codigo: int | None, texto: str) -> dict:
    perda = re.search(r"(\d+(?:\.\d+)?)% packet loss", texto)
    rtt = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)", texto)
    return {
        "alvo": ip,
        "respondeu": codigo == 0,
        "perda_pct": float(perda.group(1)) if perda else None,
        "rtt_ms": {"min": float(rtt.group(1)), "media": float(rtt.group(2)), "max": float(rtt.group(3))}
        if rtt
        else None,
    }


async def ping(ip: str, pacotes: int = 3) -> dict:
    try:
        proc = await asyncio.create_subprocess_exec(
            "ping",
            "-n",
            "-c",
            str(pacotes),
            "-W",
            "2",
            ip,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except FileNotFoundError:
        return {"alvo": ip, "respondeu": None, "erro": "comando ping indisponível neste servidor"}
    saida, _ = await asyncio.wait_for(proc.communicate(), timeout=pacotes * 3 + 5)
    return interpretar_ping(ip, proc.returncode, saida.decode(errors="replace"))


async def porta_tcp(ip: str, porta: int, timeout: float = 3.0) -> dict:
    inicio = time.perf_counter()
    try:
        _, escritor = await asyncio.wait_for(asyncio.open_connection(ip, porta), timeout=timeout)
        escritor.close()
        await escritor.wait_closed()
        return {"alvo": ip, "porta": porta, "aberta": True, "tempo_ms": round((time.perf_counter() - inicio) * 1000, 1)}
    except (TimeoutError, OSError) as erro:
        return {"alvo": ip, "porta": porta, "aberta": False, "erro": type(erro).__name__}


async def http_status(
    alvo: str, porta: int | None, https: bool, caminho: str, timeout: float, verificar_tls: bool
) -> dict:
    esquema = "https" if https else "http"
    caminho = "/" + caminho.lstrip("/")
    url = f"{esquema}://{alvo}{':' + str(porta) if porta else ''}{caminho}"
    inicio = time.perf_counter()
    async with httpx.AsyncClient(timeout=timeout, verify=verificar_tls, follow_redirects=False) as cliente:
        try:
            r = await cliente.get(url)
        except httpx.HTTPError as erro:
            return {"url": url, "ok": False, "erro": type(erro).__name__}
    return {
        "url": url,
        "ok": r.status_code < 400,
        "status": r.status_code,
        "tempo_ms": round((time.perf_counter() - inicio) * 1000, 1),
        "redireciona_para": r.headers.get("location"),
        "servidor": r.headers.get("server"),
    }

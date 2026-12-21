"""Configuração lida de variáveis de ambiente (arquivo .env no Compose)."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SENTINELA_", env_file=".env", extra="ignore")

    # Chave que o Open WebUI envia em "Authorization: Bearer ...".
    api_key: SecretStr = Field(default=SecretStr(""))

    # Zabbix 6.4+/7.x: URL do frontend e token de API (Usuários > Tokens de API).
    zabbix_url: str = ""
    zabbix_token: SecretStr = Field(default=SecretStr(""))

    # GLPI 10: URL da API REST (…/apirest.php), App-Token e token pessoal do usuário de serviço.
    glpi_url: str = ""
    glpi_app_token: SecretStr = Field(default=SecretStr(""))
    glpi_user_token: SecretStr = Field(default=SecretStr(""))

    # Ações que alteram Zabbix/GLPI ficam desligadas até você ligar aqui.
    # Mesmo ligadas, cada uma exige confirmação explícita com código de uso único.
    permitir_escrita: bool = False
    confirmacao_ttl_s: int = Field(default=300, ge=30, le=3600)

    # Alvos permitidos para ping/DNS/porta/HTTP: redes (CIDR) e domínios, separados por vírgula.
    # Vazio = nenhum alvo permitido. Evita que a IA vire scanner da rede.
    alvos_permitidos: str = ""

    timeout_s: float = Field(default=10.0, gt=0, le=60)
    verificar_tls: bool = True
    auditoria_db: str = "/data/auditoria.sqlite3"
    max_itens: int = Field(default=50, ge=1, le=500)


@lru_cache
def get_settings() -> Settings:
    return Settings()

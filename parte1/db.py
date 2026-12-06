"""Conexão com o PostgreSQL (RDS na AWS ou local).

Os dados de conexão vêm de variáveis de ambiente (ou do arquivo .env na raiz
do projeto), para não deixar senha no código que vai para o GitHub.
"""
import os
from pathlib import Path

import psycopg2


def _carregar_env():
    env = Path(__file__).resolve().parent.parent / ".env"
    if env.exists():
        for linha in env.read_text(encoding="utf-8").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                chave, valor = linha.split("=", 1)
                os.environ.setdefault(chave.strip(), valor.strip())


_carregar_env()


def conectar():
    """Abre uma conexão e fixa o search_path no schema universidade."""
    conn = psycopg2.connect(
        host=os.getenv("PG_HOST", "localhost"),
        port=int(os.getenv("PG_PORT", "5432")),
        dbname=os.getenv("PG_DB", "engdados"),
        user=os.getenv("PG_USER", "postgres"),
        password=os.getenv("PG_PASSWORD", ""),
        sslmode=os.getenv("PG_SSLMODE", "prefer"),
        connect_timeout=10,
    )
    with conn.cursor() as cur:
        cur.execute("SET search_path TO universidade")
    conn.commit()
    return conn

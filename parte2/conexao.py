"""Conexão com o MongoDB (Atlas na AWS, EC2 ou local)."""
import importlib.util
import os
from pathlib import Path

from pymongo import MongoClient

# reaproveita parte1/db.py (leitor do .env + conexão PostgreSQL), carregado pelo
# caminho do arquivo para não colidir com os módulos de mesmo nome da parte2
_spec = importlib.util.spec_from_file_location(
    "parte1_db", Path(__file__).resolve().parent.parent / "parte1" / "db.py")
_pg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_pg)


def cliente():
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/?directConnection=true")
    return MongoClient(uri, serverSelectionTimeoutMS=10000, tz_aware=False)


def banco(c=None):
    c = c or cliente()
    return c[os.getenv("MONGO_DB", "universidade")]


conectar_postgres = _pg.conectar

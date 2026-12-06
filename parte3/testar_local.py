"""Simula a execução do workflow do Apache Hop, usando os MESMOS textos SQL e
pipelines de agregação de etl_definicoes.py, para validar o ETL sem o Hop.

Cada etapa faz o que o transform correspondente faria:
  Table input  -> cursor.execute(sql) na conexão de origem
  MongoDB input-> collection.aggregate(pipeline)
  CSV input    -> leitura do CSV (cabeçalho, vírgula, aspas, UTF-8) + nº da linha
  Table output -> INSERT em lote na conexão "dw"

Uso: python parte3/testar_local.py   (variáveis do .env: PG_*, MONGO_*, DW_DB, DW_USER, DW_PASSWORD)
"""
import csv
import os
import sys
import time
from pathlib import Path

import psycopg2
from psycopg2.extras import execute_values

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "parte2"))
from conexao import banco, cliente, conectar_postgres  # noqa: E402  (carrega o .env)

import etl_definicoes as D  # noqa: E402

DADOS = Path(os.getenv("DADOS_UFS", AQUI / "hop" / "dados"))
csv.field_size_limit(10**9)


def conectar_dw():
    return psycopg2.connect(host=os.getenv("PG_HOST"), port=os.getenv("PG_PORT", "5432"),
                            dbname=os.getenv("DW_DB", "dw_universidade"),
                            user=os.getenv("DW_USER", "etl_hop"),
                            password=os.getenv("DW_PASSWORD", ""))


def table_output(dw, tabela, colunas, linhas):
    with dw.cursor() as cur:
        execute_values(cur, f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES %s",
                       linhas, page_size=5000)
    dw.commit()
    return len(linhas)


def etapa(nome, func):
    t = time.time()
    n = func()
    print(f"  {nome:<40} {n:>7} linha(s)  {time.time() - t:5.1f}s")


def main():
    dw = conectar_dw()
    print("0. Limpar staging e DW")
    with dw.cursor() as cur:
        cur.execute(D.LIMPAR)
    dw.commit()

    print("1. Extrair PostgreSQL")
    pg = conectar_postgres()
    for stg, sql in D.EXTRAIR_PG.items():
        def f(stg=stg, sql=sql):
            with pg.cursor() as cur:
                cur.execute(sql)
                linhas = cur.fetchall()
            return table_output(dw, f"stg.{stg}", D.STG_COLUNAS[stg], linhas)
        etapa(f"stg.{stg} <- Postgres", f)

    print("2. Extrair MongoDB")
    mdb = banco(cliente())
    for stg, (colecao, pipeline, campos) in D.EXTRAIR_MONGO.items():
        def f(stg=stg, colecao=colecao, pipeline=pipeline, campos=campos):
            nomes = [c for c, _ in campos]
            linhas = [tuple(doc.get(c) for c in nomes) for doc in mdb[colecao].aggregate(pipeline)]
            return table_output(dw, f"stg.{stg}", nomes, linhas)
        etapa(f"stg.{stg} <- Mongo", f)

    print("3. Extrair CSVs")
    for stg, (arquivos, cabecalho, copiar) in D.EXTRAIR_CSV.items():
        def f(stg=stg, arquivos=arquivos, cabecalho=cabecalho, copiar=copiar):
            total = 0
            for arq in arquivos:
                with open(DADOS / arq, encoding="utf-8", newline="") as fh:
                    leitor = csv.reader(fh)
                    assert next(leitor) == cabecalho, f"cabeçalho diferente em {arq}"
                    linhas = []
                    for n, reg in enumerate(leitor, start=1):
                        reg = dict(zip(cabecalho, [v if v != "" else None for v in reg]))
                        reg["linha"] = n
                        linhas.append(tuple(reg[c] for c in copiar))
                total += table_output(dw, f"stg.{stg}", copiar, linhas)
            return total
        etapa(f"stg.{stg} <- CSV", f)

    print("4. Carregar dimensões")
    for dim, (sql, colunas) in D.CARREGAR_DIM.items():
        def f(dim=dim, sql=sql, colunas=colunas):
            with dw.cursor() as cur:
                cur.execute(sql)
                linhas = cur.fetchall()
            return table_output(dw, f"dw.{dim}", colunas, linhas)
        etapa(f"dw.{dim}", f)

    print("5. Carregar fato")
    for nome, sql in D.CARREGAR_FATO.items():
        def f(sql=sql):
            with dw.cursor() as cur:
                cur.execute(sql)
                linhas = cur.fetchall()
            return table_output(dw, "dw.fato_turma", D.FATO_COLUNAS, linhas)
        etapa(f"dw.fato_turma <- {nome}", f)


if __name__ == "__main__":
    main()

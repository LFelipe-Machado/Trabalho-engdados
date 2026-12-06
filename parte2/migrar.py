"""Cria as 16 coleções no MongoDB (validadores + índices) e copia os dados do
PostgreSQL da Parte 1 (linhas do script + o que tiver sido inserido pelo CRUD).

Uso:  python parte2/migrar.py
ATENÇÃO: apaga e recria as coleções do banco MONGO_DB.
"""
from crud import ColecaoCRUD
from conexao import banco, cliente, conectar_postgres
from esquema import COLECOES, indices, json_schema
from integridade import auditar


def criar_colecoes(db):
    for nome in COLECOES:
        db.drop_collection(nome)
        db.create_collection(nome, validator=json_schema(nome),
                             validationLevel="strict", validationAction="error")
        for chaves, opcoes in indices(nome):
            db[nome].create_index(chaves, **opcoes)
    db.drop_collection("_contadores")
    print(f"{len(COLECOES)} coleções criadas com validador $jsonSchema e índices.")


def copiar_dados(cli, db):
    pg = conectar_postgres()
    with pg.cursor() as cur:
        for nome in COLECOES:
            conv = ColecaoCRUD.__new__(ColecaoCRUD)   # só para usar normalizar()
            conv.nome, conv.campos = nome, COLECOES[nome]["campos"]
            cur.execute(f"SELECT * FROM universidade.{nome}")
            cols = [d.name for d in cur.description]
            docs = [conv.normalizar(dict(zip(cols, linha))) for linha in cur.fetchall()]
            if docs:
                # carga em lote: as linhas já vêm íntegras do PostgreSQL; a
                # integridade referencial é conferida no fim por auditar()
                db[nome].insert_many(docs, ordered=True)
            serial = COLECOES[nome].get("serial")
            if serial:
                maior = max((d[serial] for d in docs), default=0)
                db["_contadores"].update_one({"_id": f"{nome}.{serial}"},
                                             {"$set": {"seq": maior}}, upsert=True)
            print(f"  {nome:<13} {len(docs):>3} documento(s)")
    pg.close()


def main():
    cli = cliente()
    db = banco(cli)
    criar_colecoes(db)
    print("Copiando dados do PostgreSQL...")
    copiar_dados(cli, db)
    problemas = auditar(db)
    print("Auditoria de integridade referencial:",
          "OK, nenhuma FK órfã" if not problemas else "\n  " + "\n  ".join(problemas))


if __name__ == "__main__":
    main()

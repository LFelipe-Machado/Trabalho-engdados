"""Integridade referencial no MongoDB, feita pela aplicação.

O MongoDB não tem FOREIGN KEY. Para manter as mesmas garantias do PostgreSQL,
toda escrita passa por estas funções, que leem a lista FKS de esquema.py e:

  * no INSERT/UPDATE do filho: confirmam que o documento pai existe
    (como no SQL, se alguma coluna da FK for NULL a verificação é dispensada:
    MATCH SIMPLE);
  * no DELETE do pai: aplicam a ação ON DELETE (CASCADE, SET NULL ou NO ACTION);
  * na mudança de chave do pai: aplicam a ação ON UPDATE (CASCADE).

Tudo roda dentro de uma transação multi-documento (session): se qualquer passo
falhar, nada é gravado, exatamente como um comando SQL que viola uma FK.
"""
from esquema import FKS


class ErroBanco(Exception):
    """Restrição violada (chave, NOT NULL, domínio ou integridade referencial)."""


def _valores(doc, colunas):
    return [doc.get(c) for c in colunas]


def verificar_fks(db, nome, doc, session, somente=None):
    """Garante que cada FK do documento aponta para um pai existente."""
    for filho, cols_f, pai, cols_p, _, _ in FKS:
        if filho != nome:
            continue
        if somente is not None and not set(cols_f) & set(somente):
            continue
        valores = _valores(doc, cols_f)
        if any(v is None for v in valores):
            continue
        if db[pai].find_one(dict(zip(cols_p, valores)), {"_id": 1}, session=session) is None:
            par = ", ".join(f"{c}={v!r}" for c, v in zip(cols_f, valores))
            raise ErroBanco(
                f"violação de integridade referencial: ({par}) não existe em {pai}"
            )


def inserir_documento(db, nome, doc, session):
    verificar_fks(db, nome, doc, session)
    db[nome].insert_one(doc, session=session)


def atualizar_documento(db, nome, antigo, novos, session):
    """UPDATE de um documento + ON UPDATE CASCADE nos filhos."""
    novo = {**antigo, **novos}
    verificar_fks(db, nome, novo, session, somente=novos.keys())
    db[nome].update_one({"_id": antigo["_id"]}, {"$set": novos}, session=session)

    for filho, cols_f, pai, cols_p, _, on_update in FKS:
        if pai != nome:
            continue
        de, para = _valores(antigo, cols_p), _valores(novo, cols_p)
        if de == para or any(v is None for v in de):
            continue
        filhos = list(db[filho].find(dict(zip(cols_f, de)), session=session))
        if not filhos:
            continue
        if on_update != "CASCADE":
            raise ErroBanco(f"{nome} ainda é referenciado por {filho} (ON UPDATE {on_update})")
        for f in filhos:
            atualizar_documento(db, filho, f, dict(zip(cols_f, para)), session)


def remover_documento(db, nome, doc, session):
    """DELETE de um documento aplicando ON DELETE nos filhos."""
    for filho, cols_f, pai, cols_p, on_delete, _ in FKS:
        if pai != nome:
            continue
        chave = _valores(doc, cols_p)
        if any(v is None for v in chave):
            continue
        filtro = dict(zip(cols_f, chave))
        if filho == nome:                     # auto-referência (pré-requisito)
            filtro["_id"] = {"$ne": doc["_id"]}
        filhos = list(db[filho].find(filtro, session=session))
        if not filhos:
            continue
        if on_delete == "CASCADE":
            for f in filhos:
                remover_documento(db, filho, f, session)
        elif on_delete == "SET NULL":
            for f in filhos:
                atualizar_documento(db, filho, f, {c: None for c in cols_f}, session)
        else:  # NO ACTION / RESTRICT
            raise ErroBanco(
                f"violação de integridade referencial: {nome} ainda é referenciado "
                f"por {len(filhos)} documento(s) de {filho} (ON DELETE {on_delete})"
            )
    db[nome].delete_one({"_id": doc["_id"]}, session=session)


def auditar(db):
    """Procura FKs órfãs em todo o banco (usado após a migração)."""
    problemas = []
    for filho, cols_f, pai, cols_p, _, _ in FKS:
        for doc in db[filho].find({}, {c: 1 for c in cols_f}):
            valores = _valores(doc, cols_f)
            if any(v is None for v in valores):
                continue
            if db[pai].find_one(dict(zip(cols_p, valores)), {"_id": 1}) is None:
                problemas.append(f"{filho}{tuple(cols_f)}={valores} sem pai em {pai}")
    return problemas

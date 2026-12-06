"""CRUD no MongoDB das coleções usuario, estudante, vinculo e curso.

A classe genérica ColecaoCRUD funciona para qualquer coleção do mapeamento
(usa os metadados de esquema.py). As subclasses acrescentam consultas
específicas. Cada escrita roda numa transação e passa por:
  1) normalização de tipos (ex.: cpf -> Int64, datas -> datetime);
  2) validador $jsonSchema do servidor (NOT NULL, domínios, enums, CHECK);
  3) índices únicos do servidor (PK e UNIQUE);
  4) integridade referencial (integridade.py).
"""
from datetime import date, datetime

from bson.int64 import Int64
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError, OperationFailure

from esquema import COLECOES
from integridade import ErroBanco, atualizar_documento, inserir_documento, remover_documento


def _resumir_validacao(err):
    """Extrai do errInfo do MongoDB quais campos violaram o $jsonSchema."""
    info = (err.details or {}).get("errInfo", {}).get("details", {})
    partes = []
    for regra in info.get("schemaRulesNotSatisfied", []):
        if "missingProperties" in regra:
            partes.append(f"campos obrigatórios ausentes {regra['missingProperties']}")
        for p in regra.get("propertiesNotSatisfied", []):
            motivos = [d.get("operatorName") for d in p.get("details", [])]
            partes.append(f"campo '{p['propertyName']}' ({', '.join(motivos)})")
        if "additionalProperties" in regra:
            partes.append(f"campos não previstos {regra['additionalProperties']}")
    return "; ".join(partes) or str(err)


class ColecaoCRUD:
    nome = ""

    def __init__(self, cliente, db):
        self.cliente, self.db = cliente, db
        meta = COLECOES[self.nome]
        self.campos, self.pk, self.serial = meta["campos"], meta["pk"], meta.get("serial")
        self.col = db[self.nome]

    # ----------------------------------------------------------- utilitários
    def _converter(self, campo, valor):
        if valor is None:
            return None
        spec = self.campos[campo]
        tipo = spec.get("bsonType", "string")
        if tipo == "long":
            return Int64(int(valor))
        if tipo == "int":
            return int(valor)
        if tipo == "double":
            return float(valor)
        if tipo == "date":
            if isinstance(valor, datetime):
                return valor
            if isinstance(valor, date):
                return datetime(valor.year, valor.month, valor.day)
            return datetime.strptime(str(valor).replace("/", "-"), "%Y-%m-%d")
        if tipo == "array":
            if isinstance(valor, str):
                valor = [v.strip() for v in valor.split(",") if v.strip()]
            return [str(v) for v in valor]
        return valor if not isinstance(valor, (int, float)) or "enum" in spec else str(valor)

    def normalizar(self, campos):
        desconhecidos = set(campos) - set(self.campos)
        if desconhecidos:
            raise ValueError(f"{self.nome}: campo(s) inexistente(s) {sorted(desconhecidos)}")
        try:
            return {k: self._converter(k, v) for k, v in campos.items()}
        except (TypeError, ValueError) as e:
            raise ErroBanco(f"valor incompatível com o domínio: {e}") from e

    def _filtro_pk(self, valores):
        if len(valores) != len(self.pk):
            raise ValueError(f"{self.nome}: a chave tem {len(self.pk)} campo(s): {self.pk}")
        return self.normalizar(dict(zip(self.pk, valores)))

    def _transacao(self, func):
        try:
            with self.cliente.start_session() as s:
                return s.with_transaction(func)
        except DuplicateKeyError as e:
            dup = (e.details or {}).get("keyValue")
            raise ErroBanco(f"violação de chave primária/UNIQUE (valor já existe): {dup}") from e
        except OperationFailure as e:
            if e.code == 121:
                raise ErroBanco(f"violação do validador $jsonSchema: {_resumir_validacao(e)}") from e
            raise

    def _proximo_serial(self, session):
        r = self.db["_contadores"].find_one_and_update(
            {"_id": f"{self.nome}.{self.serial}"}, {"$inc": {"seq": 1}},
            upsert=True, return_document=ReturnDocument.AFTER, session=session)
        return int(r["seq"])

    # ------------------------------------------------------------------ CRUD
    def inserir(self, **campos):
        doc = {k: None for k in self.campos}           # colunas omitidas = NULL
        doc.update(self.normalizar(campos))

        def tx(s):
            if self.serial and doc.get(self.serial) is None:
                doc[self.serial] = self._proximo_serial(s)
            inserir_documento(self.db, self.nome, doc, s)
            return {k: v for k, v in doc.items() if k != "_id"}
        return self._transacao(tx)

    def listar(self, **filtros):
        filtro = self.normalizar(filtros)
        return list(self.col.find(filtro, {"_id": 0}).sort([(k, 1) for k in self.pk]))

    def buscar(self, *valores_pk):
        return self.col.find_one(self._filtro_pk(valores_pk), {"_id": 0})

    def atualizar(self, valores_pk, **novos):
        if not novos:
            raise ValueError("nada para atualizar")
        if not isinstance(valores_pk, (tuple, list)):
            valores_pk = (valores_pk,)
        filtro, novos = self._filtro_pk(valores_pk), self.normalizar(novos)

        def tx(s):
            antigo = self.col.find_one(filtro, session=s)
            if antigo is None:
                return None
            atualizar_documento(self.db, self.nome, antigo, novos, s)
            return self.col.find_one({"_id": antigo["_id"]}, {"_id": 0}, session=s)
        return self._transacao(tx)

    def remover(self, *valores_pk):
        filtro = self._filtro_pk(valores_pk)

        def tx(s):
            doc = self.col.find_one(filtro, session=s)
            if doc is None:
                return None
            remover_documento(self.db, self.nome, doc, s)
            doc.pop("_id")
            return doc
        return self._transacao(tx)


# ====================================================================== coleções
class UsuarioCRUD(ColecaoCRUD):
    nome = "usuario"

    def adicionar_email(self, cpf, email):
        """$push no array email (equivale ao array_append do PostgreSQL)."""
        try:
            return self.col.find_one_and_update(
                {"cpf": Int64(int(cpf))},
                [{"$set": {"email": {"$concatArrays": [{"$ifNull": ["$email", []]}, [email]]}}}],
                projection={"_id": 0}, return_document=ReturnDocument.AFTER)
        except OperationFailure as e:
            raise ErroBanco(_resumir_validacao(e)) from e


class EstudanteCRUD(ColecaoCRUD):
    nome = "estudante"

    def listar_com_usuario(self, **filtros):
        """Estudantes com nome e e-mails do usuário ($lookup = JOIN)."""
        return list(self.col.aggregate([
            {"$match": self.normalizar(filtros)},
            {"$lookup": {"from": "usuario", "localField": "cpf",
                         "foreignField": "cpf", "as": "u"}},
            {"$unwind": {"path": "$u", "preserveNullAndEmptyArrays": True}},
            {"$project": {"_id": 0, "mat_estudante": 1, "nome": "$u.nome",
                          "email": "$u.email", "mc": 1, "ano_ingresso": 1}},
            {"$sort": {"mat_estudante": 1}},
        ]))


class VinculoCRUD(ColecaoCRUD):
    nome = "vinculo"

    def listar_detalhado(self, **filtros):
        """Vínculos com nome do curso e do estudante (dois $lookup)."""
        return list(self.col.aggregate([
            {"$match": self.normalizar(filtros)},
            {"$lookup": {"from": "curso", "localField": "curso",
                         "foreignField": "idcurso", "as": "c"}},
            {"$lookup": {"from": "estudante", "localField": "mat_estudante",
                         "foreignField": "mat_estudante", "as": "e"}},
            {"$lookup": {"from": "usuario", "localField": "e.cpf",
                         "foreignField": "cpf", "as": "u"}},
            {"$project": {"_id": 0, "idvinculo": 1, "mat_estudante": 1,
                          "estudante": {"$first": "$u.nome"}, "curso": 1,
                          "nome_curso": {"$first": "$c.nome"},
                          "turno": {"$first": "$c.turno"}, "status": 1}},
            {"$sort": {"idvinculo": 1}},
        ]))


class CursoCRUD(ColecaoCRUD):
    nome = "curso"

    def listar_com_total_alunos(self):
        """Cursos com o número de vínculos ativos ($lookup + $size)."""
        return list(self.col.aggregate([
            {"$lookup": {"from": "vinculo", "localField": "idcurso",
                         "foreignField": "curso", "as": "v"}},
            {"$project": {"_id": 0, "idcurso": 1, "nome": 1, "turno": 1, "campus": 1,
                          "ativos": {"$size": {"$filter": {
                              "input": "$v", "cond": {"$eq": ["$$this.status", "Ativo"]}}}}}},
            {"$sort": {"idcurso": 1}},
        ]))

"""Mapeamento do schema relacional `universidade` para o MongoDB.

Regra geral do mapeamento (detalhada no RELATORIO.md):
  * cada tabela vira uma coleção com o MESMO nome;
  * cada linha vira um documento; cada coluna vira um campo com o mesmo nome;
  * o _id é o ObjectId gerado pelo MongoDB. A chave primária relacional fica em
    campo(s) próprio(s) com índice UNIQUE. Assim a chave pode ser alterada
    (ON UPDATE CASCADE), o que não seria possível se ela fosse o _id (imutável);
  * atributos multivalorados (email, telefone) viram arrays;
  * SERIAL/SEQUENCE viram contadores na coleção `_contadores`.

Restrições:
  * chave primária / UNIQUE  -> índice único (parcial quando a coluna aceita NULL);
  * NOT NULL                 -> `required` + bsonType sem "null" no $jsonSchema;
  * domínio / tipo / CHECK / ENUM -> bsonType, maxLength, minimum/maximum, enum;
  * integridade referencial  -> não existe no MongoDB; é garantida pela camada
    de aplicação (integridade.py) usando a lista FKS abaixo, dentro de transação.
"""

# --------------------------------------------------------------------------
# Tipos (domínios) reutilizáveis.  Cada campo: (tipo, obrigatório, extras)
# --------------------------------------------------------------------------
MATRICULA = {"bsonType": "string", "maxLength": 7}           # DOMAIN matricula VARCHAR(7)
CPF = {"bsonType": "long", "minimum": 0, "maximum": 9999999999999}  # DOMAIN tipo_cpf NUMERIC(13)

ENUMS = {
    "tipo_jornada": ["20h", "40h", "DE"],
    "tipo_formacao": ["Graduação", "Especialização", "Mestrado", "Doutorado"],
    "tipo_grau": ["Bacharelado", "Licenciatura Plena"],
    "tipo_nivel": ["Graduação", "Mestrado", "Doutorado", "Lato"],
    "tipo_turno": ["Matutino", "Vespertino", "Noturno", "Turno Indefinido"],
    "status_estudante": ["Ativo", "Cancelada", "Formando", "Graduado"],
}


def texto(n=None):
    return {"bsonType": "string", **({"maxLength": n} if n else {})}


def inteiro(minimo=None, maximo=None):
    d = {"bsonType": "int"}
    if minimo is not None:
        d["minimum"] = minimo
    if maximo is not None:
        d["maximum"] = maximo
    return d


def enum(nome):
    return {"enum": ENUMS[nome]}


DOUBLE = {"bsonType": "double"}
DATA = {"bsonType": "date"}
LISTA_TEXTO = {"bsonType": "array", "items": {"bsonType": "string"}}
SMALLINT = inteiro(-32768, 32767)

# --------------------------------------------------------------------------
# Coleções: campos, chave primária, NOT NULL, UNIQUE e serial
#   campos: {nome: spec}; nn: campos NOT NULL; pk: chave primária;
#   unique: lista de (campos, partial?) ; serial: campo gerado por contador
# --------------------------------------------------------------------------
COLECOES = {
    "usuario": {
        "campos": {"cpf": CPF, "nome": texto(100), "data_nascimento": DATA,
                   "email": LISTA_TEXTO, "telefone": LISTA_TEXTO,
                   "login": texto(45), "senha": texto(32)},
        "pk": ("cpf",), "nn": ("nome",),
        "unique": [("login",)],
    },
    "professor": {
        "campos": {"mat_professor": MATRICULA, "cpf": CPF, "departamento": texto(5),
                   "formacao": enum("tipo_formacao"), "data_admissao": DATA,
                   "tipo_jornada_trabalho": enum("tipo_jornada"), "salario": DOUBLE},
        "pk": ("mat_professor",), "nn": (),
        "unique": [("cpf",)],
    },
    "departamento": {
        "campos": {"cod_depto": texto(5), "nome": texto(50), "chefe": MATRICULA,
                   # CHECK (orcamento > 0)
                   "orcamento": {"bsonType": "double", "minimum": 0, "exclusiveMinimum": True},
                   "comissal": DOUBLE},
        "pk": ("cod_depto",), "nn": ("nome",), "unique": [],
    },
    "curso": {
        "campos": {"idcurso": inteiro(1), "nome": texto(100), "grau": enum("tipo_grau"),
                   "turno": enum("tipo_turno"), "campus": texto(100), "nivel": enum("tipo_nivel")},
        "pk": ("idcurso",), "nn": ("nome", "turno"),
        "unique": [("nome", "turno", "campus", "nivel")],
        "serial": "idcurso",
    },
    "estudante": {
        # MC DECIMAL(2) = precisão 2, escala 0 -> inteiro de -99 a 99
        "campos": {"mat_estudante": MATRICULA, "cpf": CPF, "mc": inteiro(-99, 99),
                   "ano_ingresso": inteiro()},
        "pk": ("mat_estudante",), "nn": (), "unique": [("cpf",)],
    },
    "vinculo": {
        "campos": {"idvinculo": inteiro(1), "mat_estudante": MATRICULA, "curso": inteiro(),
                   "data_entrada": DATA, "status": enum("status_estudante"), "data_saida": DATA},
        "pk": ("idvinculo",), "nn": (), "unique": [],
        "serial": "idvinculo",
    },
    "projeto": {
        "campos": {"id_projeto": inteiro(), "descricao": texto()},
        "pk": ("id_projeto",), "nn": (), "unique": [],
    },
    "plano": {
        "campos": {"id_projeto": inteiro(), "mat_professor": MATRICULA,
                   "mat_estudante": MATRICULA, "ano": inteiro()},
        "pk": ("mat_estudante", "ano"), "nn": (), "unique": [],
    },
    "disciplina": {
        "campos": {"cod_disc": texto(8), "nome": texto(40), "pre_req": texto(8),
                   "creditos": inteiro(1, 11),          # CHECK (1 <= creditos < 12)
                   "depto_responsavel": texto(5)},
        "pk": ("cod_disc",), "nn": ("nome",), "unique": [],
    },
    "semestre": {
        "campos": {"ano": SMALLINT, "semestre": SMALLINT,
                   "data_inicio": DATA, "data_fom": DATA},
        "pk": ("ano", "semestre"), "nn": (), "unique": [],
    },
    "sala": {
        "campos": {"id_sala": inteiro(1), "descricao": texto()},
        "pk": ("id_sala",), "nn": (), "unique": [], "serial": "id_sala",
    },
    "horario": {
        "campos": {"id_horario": inteiro(1), "dia": texto(15), "slot": SMALLINT},
        "pk": ("id_horario",), "nn": ("dia", "slot"), "unique": [], "serial": "id_horario",
    },
    "turma": {
        "campos": {"id_turma": inteiro(1), "cod_disc": texto(8), "numero": inteiro(),
                   "ano": SMALLINT, "semestre": SMALLINT},
        "pk": ("id_turma",), "nn": ("cod_disc",),
        "unique": [("cod_disc", "numero", "semestre", "ano")],
        "serial": "id_turma",
    },
    "leciona": {
        "campos": {"id_turma": inteiro(), "mat_professor": MATRICULA},
        "pk": ("id_turma", "mat_professor"), "nn": ("id_turma", "mat_professor"), "unique": [],
    },
    "alocacao": {
        "campos": {"id_turma": inteiro(), "id_horario": inteiro(), "id_sala": inteiro()},
        "pk": ("id_turma", "id_horario"), "nn": (), "unique": [("id_horario", "id_sala")],
    },
    "cursa": {
        "campos": {"mat_estudante": MATRICULA, "id_turma": inteiro(), "nota": DOUBLE},
        "pk": ("mat_estudante", "id_turma"), "nn": (), "unique": [],
    },
}

# --------------------------------------------------------------------------
# Chaves estrangeiras do script (filho, colunas, pai, colunas, ON DELETE, ON UPDATE)
# --------------------------------------------------------------------------
FKS = [
    ("professor", ("cpf",), "usuario", ("cpf",), "SET NULL", "CASCADE"),
    ("professor", ("departamento",), "departamento", ("cod_depto",), "SET NULL", "CASCADE"),
    ("departamento", ("chefe",), "professor", ("mat_professor",), "SET NULL", "CASCADE"),
    ("estudante", ("cpf",), "usuario", ("cpf",), "SET NULL", "CASCADE"),
    ("vinculo", ("curso",), "curso", ("idcurso",), "SET NULL", "CASCADE"),
    ("vinculo", ("mat_estudante",), "estudante", ("mat_estudante",), "SET NULL", "CASCADE"),
    ("plano", ("id_projeto",), "projeto", ("id_projeto",), "CASCADE", "CASCADE"),
    ("plano", ("mat_professor",), "professor", ("mat_professor",), "SET NULL", "CASCADE"),
    ("plano", ("mat_estudante",), "estudante", ("mat_estudante",), "SET NULL", "CASCADE"),
    ("disciplina", ("pre_req",), "disciplina", ("cod_disc",), "SET NULL", "CASCADE"),
    ("disciplina", ("depto_responsavel",), "departamento", ("cod_depto",), "SET NULL", "CASCADE"),
    ("turma", ("cod_disc",), "disciplina", ("cod_disc",), "CASCADE", "CASCADE"),
    ("turma", ("ano", "semestre"), "semestre", ("ano", "semestre"), "NO ACTION", "CASCADE"),
    ("leciona", ("id_turma",), "turma", ("id_turma",), "CASCADE", "CASCADE"),
    ("leciona", ("mat_professor",), "professor", ("mat_professor",), "CASCADE", "CASCADE"),
    ("cursa", ("id_turma",), "turma", ("id_turma",), "CASCADE", "CASCADE"),
    ("cursa", ("mat_estudante",), "estudante", ("mat_estudante",), "CASCADE", "CASCADE"),
]
# Obs.: no script original a tabela alocacao não declara FKs; mantivemos igual.


def json_schema(nome):
    """Gera o validador $jsonSchema da coleção."""
    c = COLECOES[nome]
    obrigatorios = set(c["pk"]) | set(c["nn"])
    props = {"_id": {"bsonType": "objectId"}}
    for campo, spec in c["campos"].items():
        spec = dict(spec)
        if campo not in obrigatorios:          # coluna que aceita NULL
            if "enum" in spec:
                spec["enum"] = spec["enum"] + [None]
            else:
                spec["bsonType"] = [spec["bsonType"], "null"]
        props[campo] = spec
    return {
        "$jsonSchema": {
            "bsonType": "object",
            "title": f"universidade.{nome}",
            "required": sorted(obrigatorios),
            "properties": props,
            "additionalProperties": False,   # só os campos da tabela
        }
    }


def indices(nome):
    """Lista de (chaves, opções) dos índices únicos da coleção."""
    c = COLECOES[nome]
    obrigatorios = set(c["pk"]) | set(c["nn"])
    saida = [([(k, 1) for k in c["pk"]], {"unique": True, "name": f"pk_{nome}"})]
    for campos in c["unique"]:
        opcoes = {"unique": True, "name": f"uq_{nome}_{'_'.join(campos)}"}
        anulaveis = [k for k in campos if k not in obrigatorios]
        if anulaveis:
            # No SQL, várias linhas podem ter NULL numa coluna UNIQUE. No MongoDB um
            # índice único comum aceitaria só um null; o índice parcial só indexa
            # documentos em que essas colunas têm valor (não nulo).
            opcoes["partialFilterExpression"] = {
                k: {"$type": _tipo_bson(c["campos"][k])} for k in anulaveis
            }
        saida.append(([(k, 1) for k in campos], opcoes))
    # índices não únicos nas colunas de FK, para acelerar as verificações
    for filho, cols, *_ in FKS:
        if filho == nome and tuple(cols) != tuple(c["pk"][: len(cols)]):
            saida.append(([(k, 1) for k in cols], {"name": f"fk_{nome}_{'_'.join(cols)}"}))
    return saida


def _tipo_bson(spec):
    if "enum" in spec:
        return "string"
    return spec["bsonType"]

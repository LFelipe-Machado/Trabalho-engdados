"""Gera o projeto do Apache Hop (pipelines .hpl, workflow .hwf e metadados das
conexões) a partir de etl_definicoes.py.

Uso:  python parte3/gerar_hop.py      -> escreve em parte3/hop/

O formato XML segue os pipelines de teste de integração do próprio Apache Hop
(github.com/apache/hop, pasta integration-tests).
"""
import json
from pathlib import Path
from xml.sax.saxutils import escape

import etl_definicoes as D

SAIDA = Path(__file__).resolve().parent / "hop"
DATA = "2026/11/30 12:00:00.000"


# ------------------------------------------------------------------ XML base
def x(v):
    return escape(str(v))


def transform(nome, tipo, corpo, xloc, yloc, distribute="Y"):
    return f"""  <transform>
    <name>{x(nome)}</name>
    <type>{tipo}</type>
    <description/>
    <distribute>{distribute}</distribute>
    <custom_distribution/>
    <copies>1</copies>
    <partitioning>
      <method>none</method>
      <schema_name/>
    </partitioning>
{corpo}
    <attributes/>
    <GUI>
      <xloc>{xloc}</xloc>
      <yloc>{yloc}</yloc>
    </GUI>
  </transform>
"""


def pipeline(nome, descricao, transforms, hops, nota=None):
    ordem = "".join(f"""    <hop>
      <from>{x(a)}</from>
      <to>{x(b)}</to>
      <enabled>Y</enabled>
    </hop>
""" for a, b in hops)
    notepad = ""
    if nota:
        notepad = f"""    <notepad>
      <backgroundcolorblue>251</backgroundcolorblue>
      <backgroundcolorgreen>232</backgroundcolorgreen>
      <backgroundcolorred>201</backgroundcolorred>
      <bordercolorblue>90</bordercolorblue>
      <bordercolorgreen>58</bordercolorgreen>
      <bordercolorred>14</bordercolorred>
      <fontbold>N</fontbold>
      <fontcolorblue>90</fontcolorblue>
      <fontcolorgreen>58</fontcolorgreen>
      <fontcolorred>14</fontcolorred>
      <fontitalic>N</fontitalic>
      <fontname>Segoe UI</fontname>
      <fontsize>9</fontsize>
      <height>40</height>
      <xloc>48</xloc>
      <yloc>16</yloc>
      <note>{x(nota)}</note>
      <width>700</width>
    </notepad>
"""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<pipeline>
  <info>
    <name>{x(nome)}</name>
    <name_sync_with_filename>Y</name_sync_with_filename>
    <description>{x(descricao)}</description>
    <extended_description/>
    <pipeline_version/>
    <pipeline_type>Normal</pipeline_type>
    <parameters>
    </parameters>
    <capture_transform_performance>N</capture_transform_performance>
    <transform_performance_capturing_delay>1000</transform_performance_capturing_delay>
    <transform_performance_capturing_size_limit>100</transform_performance_capturing_size_limit>
    <created_user>-</created_user>
    <created_date>{DATA}</created_date>
    <modified_user>-</modified_user>
    <modified_date>{DATA}</modified_date>
  </info>
  <notepads>
{notepad}  </notepads>
  <order>
{ordem}  </order>
{''.join(transforms)}  <transform_error_handling>
  </transform_error_handling>
  <attributes/>
</pipeline>
"""


# ------------------------------------------------------------------ transforms
def table_input(nome, conexao, sql, xloc, yloc):
    corpo = f"""    <connection>{conexao}</connection>
    <sql>{x(sql)}</sql>
    <limit>0</limit>
    <lookup/>
    <execute_each_row>N</execute_each_row>
    <variables_active>N</variables_active>
    <specify_fields>N</specify_fields>
    <validate_specified_fields>N</validate_specified_fields>"""
    return transform(nome, "TableInput", corpo, xloc, yloc)


def table_output(nome, schema, tabela, colunas, xloc, yloc):
    campos = "".join(f"""      <field>
        <column_name>{c}</column_name>
        <stream_name>{c}</stream_name>
      </field>
""" for c in colunas)
    corpo = f"""    <commit>5000</commit>
    <connection>dw</connection>
    <fields>
{campos}    </fields>
    <ignore_errors>N</ignore_errors>
    <only_when_have_rows>N</only_when_have_rows>
    <return_field/>
    <return_keys>N</return_keys>
    <schema>{schema}</schema>
    <specify_fields>Y</specify_fields>
    <table>{tabela}</table>
    <tablename_field/>
    <tablename_in_field>N</tablename_in_field>
    <tablename_in_table>Y</tablename_in_table>
    <truncate>N</truncate>
    <use_batch>Y</use_batch>"""
    return transform(nome, "TableOutput", corpo, xloc, yloc)


def csv_input(nome, arquivo, cabecalho, xloc, yloc, rownum=""):
    campos = "".join(f"""      <field>
        <name>{c}</name>
        <type>String</type>
        <format/>
        <currency/>
        <decimal/>
        <group/>
        <length>-1</length>
        <precision>-1</precision>
        <trim_type>none</trim_type>
      </field>
""" for c in cabecalho)
    corpo = f"""    <filename>${{DADOS_UFS}}/{arquivo}</filename>
    <filename_field/>
    <rownum_field>{rownum}</rownum_field>
    <include_filename>N</include_filename>
    <separator>,</separator>
    <enclosure>"</enclosure>
    <header>Y</header>
    <buffer_size>50000</buffer_size>
    <lazy_conversion>N</lazy_conversion>
    <add_filename_result>N</add_filename_result>
    <parallel>N</parallel>
    <newline_possible>Y</newline_possible>
    <encoding>UTF-8</encoding>
    <fields>
{campos}    </fields>"""
    return transform(nome, "CSVInput", corpo, xloc, yloc)


def mongo_input(nome, colecao, pipeline_agg, campos, xloc, yloc):
    fs = "".join(f"""      <mongo_field>
        <field_name>{c}</field_name>
        <field_path>$.{c}</field_path>
        <field_type>{t}</field_type>
      </mongo_field>
""" for c, t in campos)
    corpo = f"""    <connection>mongo</connection>
    <fields_name/>
    <collection>{colecao}</collection>
    <json_field_name>json</json_field_name>
    <json_query>{x(json.dumps(pipeline_agg, ensure_ascii=False, indent=2))}</json_query>
    <output_json>N</output_json>
    <query_is_pipeline>Y</query_is_pipeline>
    <execute_for_each_row>N</execute_for_each_row>
    <mongo_fields>
{fs}    </mongo_fields>"""
    return transform(nome, "MongoDbInput", corpo, xloc, yloc, distribute="N")


# ------------------------------------------------------------------ pipelines
def p01_extrair_postgres():
    ts, hops = [], []
    for i, (stg, sql) in enumerate(D.EXTRAIR_PG.items()):
        a, b = f"Postgres - {stg}", f"stg.{stg}"
        ts += [table_input(a, "origem", sql, 96, 112 + 112 * i),
               table_output(b, "stg", stg, D.STG_COLUNAS[stg], 416, 112 + 112 * i)]
        hops.append((a, b))
    return pipeline("01_extrair_postgres",
                    "Extrai departamento, professor, disciplina e turmas (com métricas de cursa) do PostgreSQL da Parte 1 para a staging.",
                    ts, hops, "EXTRAÇÃO: PostgreSQL (banco da Parte 1, conexão 'origem') -> staging stg.univ_* (conexão 'dw')")


def p02_extrair_mongo():
    ts, hops = [], []
    for i, (stg, (col, agg, campos)) in enumerate(D.EXTRAIR_MONGO.items()):
        a, b = f"Mongo - {col}", f"stg.{stg} (Mongo)"
        ts += [mongo_input(a, col, agg, campos, 96, 112 + 112 * i),
               table_output(b, "stg", stg, [c for c, _ in campos], 416, 112 + 112 * i)]
        hops.append((a, b))
    return pipeline("02_extrair_mongo",
                    "Extrai as mesmas estruturas do MongoDB da Parte 2 com pipelines de agregação ($lookup = JOIN).",
                    ts, hops, "EXTRAÇÃO: MongoDB (Parte 2, conexão 'mongo') -> staging stg.univ_*. Linhas marcadas com origem = MONGO.")


def p03_extrair_csv():
    ts, hops, y = [], [], 112
    for stg, (arquivos, cabecalho, copiar) in D.EXTRAIR_CSV.items():
        destino = f"stg.{stg}"
        rownum = "linha" if "linha" in copiar else ""
        ys = []
        for arq in arquivos:
            nome = arq.replace(".csv", "")
            ts.append(csv_input(nome, arq, cabecalho, 96, y, rownum))
            hops.append((nome, destino))
            ys.append(y)
            y += 80
        ts.append(table_output(destino, "stg", stg, copiar, 480, sum(ys) // len(ys)))
        y += 32
    return pipeline("03_extrair_csv",
                    "Lê os CSVs do dados.ufs.br (unidades, componentes, docentes e turmas 2020-2026) para a staging.",
                    ts, hops, "EXTRAÇÃO: CSVs de ${DADOS_UFS} -> staging stg.ufs_*. Nas turmas, 'linha' = nº da linha no arquivo (o CSV não tem id).")


def p04_carregar_dimensoes():
    ts, hops = [], []
    for i, (dim, (sql, colunas)) in enumerate(D.CARREGAR_DIM.items()):
        a, b = f"Integrar - {dim}", f"dw.{dim}"
        ts += [table_input(a, "dw", sql, 96, 112 + 112 * i),
               table_output(b, "dw", dim, colunas, 416, 112 + 112 * i)]
        hops.append((a, b))
    return pipeline("04_carregar_dimensoes",
                    "Integra as fontes da staging e preenche as quatro dimensões do esquema estrela.",
                    ts, hops, "CARGA DAS DIMENSÕES: a consulta de cada Table input une as fontes e remove duplicatas (prioridade CSV UFS > Postgres > Mongo).")


def p05_carregar_fato():
    ts, hops = [], []
    for i, (nome, sql) in enumerate(D.CARREGAR_FATO.items()):
        ts.append(table_input(nome, "dw", sql, 96, 112 + 128 * i))
        hops.append((nome, "dw.fato_turma"))
    ts.append(table_output("dw.fato_turma", "dw", "fato_turma", D.FATO_COLUNAS, 416, 176))
    return pipeline("05_carregar_fato",
                    "Gera a tabela de fatos: uma linha por (turma, professor), com as chaves das dimensões e as métricas.",
                    ts, hops, "CARGA DO FATO: busca as chaves substitutas (sk_*) nas dimensões já carregadas. Sem correspondência -> sk = 0 ('Não informado').")


# ------------------------------------------------------------------ workflow
def acao_pipeline(nome, arquivo, xloc):
    return f"""    <action>
      <name>{x(nome)}</name>
      <description/>
      <type>PIPELINE</type>
      <attributes/>
      <add_date>N</add_date>
      <add_time>N</add_time>
      <clear_files>N</clear_files>
      <clear_rows>N</clear_rows>
      <create_parent_folder>N</create_parent_folder>
      <exec_per_row>N</exec_per_row>
      <filename>${{PROJECT_HOME}}/{arquivo}</filename>
      <logext/>
      <logfile/>
      <loglevel>Basic</loglevel>
      <parameters>
        <pass_all_parameters>Y</pass_all_parameters>
      </parameters>
      <params_from_previous>N</params_from_previous>
      <run_configuration>local</run_configuration>
      <set_append_logfile>N</set_append_logfile>
      <set_logfile>N</set_logfile>
      <wait_until_finished>Y</wait_until_finished>
      <parallel>N</parallel>
      <xloc>{xloc}</xloc>
      <yloc>112</yloc>
      <attributes_hac/>
    </action>
"""


def workflow(arquivos):
    acoes = [f"""    <action>
      <name>Start</name>
      <description/>
      <type>SPECIAL</type>
      <attributes/>
      <DayOfMonth>1</DayOfMonth>
      <hour>12</hour>
      <intervalMinutes>60</intervalMinutes>
      <intervalSeconds>0</intervalSeconds>
      <minutes>0</minutes>
      <repeat>N</repeat>
      <schedulerType>0</schedulerType>
      <weekDay>1</weekDay>
      <parallel>N</parallel>
      <xloc>48</xloc>
      <yloc>112</yloc>
      <attributes_hac/>
    </action>
    <action>
      <name>Limpar staging e DW</name>
      <description/>
      <type>SQL</type>
      <attributes/>
      <sql>{x(D.LIMPAR)}</sql>
      <useVariableSubstitution>F</useVariableSubstitution>
      <sqlfromfile>F</sqlfromfile>
      <sqlfilename/>
      <sendOneStatement>F</sendOneStatement>
      <connection>dw</connection>
      <parallel>N</parallel>
      <xloc>192</xloc>
      <yloc>112</yloc>
      <attributes_hac/>
    </action>
"""]
    nomes = ["Start", "Limpar staging e DW"]
    for i, arq in enumerate(arquivos):
        nome = arq.replace(".hpl", "")
        acoes.append(acao_pipeline(nome, arq, 352 + 160 * i))
        nomes.append(nome)
    acoes.append(f"""    <action>
      <name>Success</name>
      <description/>
      <type>SUCCESS</type>
      <attributes/>
      <parallel>N</parallel>
      <xloc>{352 + 160 * len(arquivos)}</xloc>
      <yloc>112</yloc>
      <attributes_hac/>
    </action>
""")
    nomes.append("Success")
    hops = "".join(f"""    <hop>
      <from>{x(a)}</from>
      <to>{x(b)}</to>
      <enabled>Y</enabled>
      <evaluation>Y</evaluation>
      <unconditional>{'Y' if a == 'Start' else 'N'}</unconditional>
    </hop>
""" for a, b in zip(nomes, nomes[1:]))
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<workflow>
  <name>00_principal</name>
  <name_sync_with_filename>Y</name_sync_with_filename>
  <description>ETL completo: limpa staging e DW, extrai PostgreSQL, MongoDB e CSVs, carrega dimensões e fato.</description>
  <extended_description/>
  <workflow_version/>
  <created_user>-</created_user>
  <created_date>{DATA}</created_date>
  <modified_user>-</modified_user>
  <modified_date>{DATA}</modified_date>
  <parameters>
    </parameters>
  <actions>
{''.join(acoes)}  </actions>
  <hops>
{hops}  </hops>
  <notepads>
  </notepads>
  <attributes/>
</workflow>
"""


# ------------------------------------------------------------------ metadados
def conexao_pg(nome, banco_var):
    return {
        "rdbms": {"POSTGRESQL": {
            "databaseName": f"${{{banco_var}}}", "pluginId": "POSTGRESQL", "accessType": 0,
            "hostname": "${PG_HOST}", "password": "${PG_PASSWORD}", "port": "${PG_PORT}",
            "pluginName": "PostgreSQL",
            "attributes": {
                "SUPPORTS_TIMESTAMP_DATA_TYPE": "Y", "QUOTE_ALL_FIELDS": "N",
                "SUPPORTS_BOOLEAN_DATA_TYPE": "Y", "FORCE_IDENTIFIERS_TO_LOWERCASE": "N",
                "PRESERVE_RESERVED_WORD_CASE": "Y", "SQL_CONNECT": "",
                "FORCE_IDENTIFIERS_TO_UPPERCASE": "N", "PREFERRED_SCHEMA_NAME": "",
                "EXTRA_OPTION_POSTGRESQL.sslmode": "${PG_SSLMODE}",
            },
            "manualUrl": "", "username": "${PG_USER}",
        }},
        "name": nome,
    }


VARIAVEIS = [
    ("PG_HOST", "seu-banco.xxxxxxxx.sa-east-1.rds.amazonaws.com", "Endpoint do RDS"),
    ("PG_PORT", "5432", "Porta do PostgreSQL"),
    ("PG_USER", "etl_hop", "Usuário das rotinas de integração (parte3/01_banco_e_usuario.sql)"),
    ("PG_PASSWORD", "TROQUE_ESTA_SENHA", "Senha do etl_hop"),
    ("PG_SSLMODE", "require", "RDS exige SSL por padrão"),
    ("PG_DB_ORIGEM", "engdados", "Banco da Parte 1 (schema universidade)"),
    ("PG_DB_DW", "dw_universidade", "Banco do esquema estrela"),
    ("MONGO_HOST", "ec2-XX-XX-XX-XX.sa-east-1.compute.amazonaws.com", "DNS público (ou Elastic IP) do EC2 com o MongoDB"),
    ("MONGO_PORT", "27017", "Porta do MongoDB"),
    ("MONGO_DB", "universidade", "Banco da Parte 2"),
    ("MONGO_USER", "usuario", "Usuário do MongoDB"),
    ("MONGO_PASSWORD", "senha", "Senha do MongoDB"),
    ("DADOS_UFS", "${PROJECT_HOME}/dados", "Pasta com os CSVs do dados.ufs.br"),
]


def main():
    (SAIDA / "metadata" / "rdbms").mkdir(parents=True, exist_ok=True)
    (SAIDA / "metadata" / "mongodb-connection").mkdir(parents=True, exist_ok=True)
    (SAIDA / "metadata" / "pipeline-run-configuration").mkdir(parents=True, exist_ok=True)
    (SAIDA / "metadata" / "workflow-run-configuration").mkdir(parents=True, exist_ok=True)

    arquivos = {
        "01_extrair_postgres.hpl": p01_extrair_postgres(),
        "02_extrair_mongo.hpl": p02_extrair_mongo(),
        "03_extrair_csv.hpl": p03_extrair_csv(),
        "04_carregar_dimensoes.hpl": p04_carregar_dimensoes(),
        "05_carregar_fato.hpl": p05_carregar_fato(),
    }
    for nome, conteudo in arquivos.items():
        (SAIDA / nome).write_text(conteudo, encoding="utf-8")
    (SAIDA / "00_principal.hwf").write_text(workflow(list(arquivos)), encoding="utf-8")

    def js(caminho, obj):
        (SAIDA / caminho).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

    js("metadata/rdbms/origem.json", conexao_pg("origem", "PG_DB_ORIGEM"))
    js("metadata/rdbms/dw.json", conexao_pg("dw", "PG_DB_DW"))
    js("metadata/mongodb-connection/mongo.json", {
        # Só campos que existem do Hop 2.10 ao 2.20: sem "connectionType" (SRV só
        # existe a partir do 2.18; sem o campo, o padrão é STANDARD) e com
        # SCRAM_SHA_1 (SCRAM_SHA_256 também só existe nas versões novas).
        "name": "mongo", "hostname": "${MONGO_HOST}",
        "port": "${MONGO_PORT}", "dbName": "${MONGO_DB}",
        "authenticationDatabaseName": "admin", "authenticationUser": "${MONGO_USER}",
        "authenticationPassword": "${MONGO_PASSWORD}", "authenticationMechanism": "SCRAM_SHA_1", "usingKerberos": False,
        "connectTimeoutMs": "", "socketTimeoutMs": "", "readPreference": "PRIMARY",
        "usingAllReplicaSetMembers": False, "readPrefTagSets": "", "usingSslSocketFactory": False,
        "writeConcern": "", "replicationTimeoutMs": "", "journaled": True,
    })
    js("metadata/pipeline-run-configuration/local.json", {
        "engineRunConfiguration": {"Local": {
            "feedback_size": "50000", "sample_size": "100", "sample_type_in_gui": "Last",
            "rowset_size": "10000", "safe_mode": False, "show_feedback": False,
            "topo_sort": False, "gather_metrics": False}},
        "configurationVariables": [], "name": "local", "description": ""})
    js("metadata/workflow-run-configuration/local.json", {
        "engineRunConfiguration": {"Local": {"safe_mode": False}},
        "name": "local", "description": "Execução local"})
    js("project-config.json", {
        "metadataBaseFolder": "${PROJECT_HOME}/metadata",
        "unitTestsBasePath": "${PROJECT_HOME}",
        "dataSetsCsvFolder": "${PROJECT_HOME}/datasets",
        "enforcingExecutionInHome": True,
        "config": {"variables": [{"name": n, "value": v, "description": d} for n, v, d in VARIAVEIS]},
    })
    print("Projeto Hop gerado em", SAIDA)
    for p in sorted(SAIDA.rglob("*")):
        if p.is_file() and "dados" not in p.parts:
            print("  ", p.relative_to(SAIDA))


if __name__ == "__main__":
    main()

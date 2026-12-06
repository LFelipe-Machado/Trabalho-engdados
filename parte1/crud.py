"""CRUD das tabelas usuario, professor, turma e leciona (schema universidade).

Cada tabela tem uma classe com os mesmos quatro métodos básicos:
    inserir(...)  -> INSERT ... RETURNING *
    listar(...)   -> SELECT com filtros opcionais
    buscar(...)   -> SELECT pela chave primária
    atualizar(...)-> UPDATE ... RETURNING *
    remover(...)  -> DELETE ... RETURNING *

Os comandos são montados com psycopg2.sql (identificadores escapados) e os
valores vão sempre como parâmetros (%s), nunca concatenados: isso evita SQL
injection. Cada operação é uma transação: commit se deu certo, rollback se o
banco recusou (chave duplicada, FK inexistente, CHECK, enum inválido...).
"""
from psycopg2 import sql, errors
from psycopg2.extras import RealDictCursor


class ErroBanco(Exception):
    """Erro do SGBD traduzido para uma mensagem legível."""


_MENSAGENS = {
    "23505": "violação de chave primária/UNIQUE (valor já existe)",
    "23503": "violação de integridade referencial (chave estrangeira)",
    "23502": "violação de NOT NULL (campo obrigatório vazio)",
    "23514": "violação de restrição CHECK",
    "22P02": "valor inválido para o tipo/domínio (ex.: enum ou número)",
    "22001": "texto maior que o tamanho permitido pelo domínio",
    "22003": "número fora da faixa permitida pelo domínio",
}


class TabelaCRUD:
    tabela: str = ""
    colunas: tuple = ()
    pk: tuple = ()
    ordem: tuple = ()

    def __init__(self, conn):
        self.conn = conn

    # ------------------------------------------------------------------ util
    def _executar(self, comando, params=(), varias=True):
        try:
            with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(comando, params)
                linhas = cur.fetchall() if cur.description else []
            self.conn.commit()
            return linhas if varias else (linhas[0] if linhas else None)
        except errors.Error as e:
            self.conn.rollback()
            motivo = _MENSAGENS.get(e.pgcode, "erro do banco")
            detalhe = (e.diag.message_detail or e.diag.message_primary or "").strip()
            raise ErroBanco(f"{motivo}: {detalhe}") from e

    def _where_pk(self, valores_pk):
        if len(valores_pk) != len(self.pk):
            raise ValueError(f"{self.tabela}: a chave tem {len(self.pk)} coluna(s): {self.pk}")
        cond = sql.SQL(" AND ").join(
            sql.SQL("{} = %s").format(sql.Identifier(c)) for c in self.pk
        )
        return cond, tuple(valores_pk)

    def _validar_colunas(self, nomes):
        invalidas = set(nomes) - set(self.colunas)
        if invalidas:
            raise ValueError(f"{self.tabela}: coluna(s) inexistente(s): {sorted(invalidas)}")

    # ----------------------------------------------------------------- CRUD
    def inserir(self, **valores):
        """INSERT. Colunas omitidas ficam NULL ou com o DEFAULT da tabela."""
        self._validar_colunas(valores)
        cols = list(valores)
        comando = sql.SQL("INSERT INTO {} ({}) VALUES ({}) RETURNING *").format(
            sql.Identifier(self.tabela),
            sql.SQL(", ").join(map(sql.Identifier, cols)),
            sql.SQL(", ").join(sql.Placeholder() * len(cols)),
        )
        return self._executar(comando, tuple(valores[c] for c in cols), varias=False)

    def listar(self, **filtros):
        """SELECT de todas as linhas, ou só das que casam com os filtros (igualdade)."""
        self._validar_colunas(filtros)
        comando = sql.SQL("SELECT * FROM {}").format(sql.Identifier(self.tabela))
        if filtros:
            comando += sql.SQL(" WHERE ") + sql.SQL(" AND ").join(
                sql.SQL("{} = %s").format(sql.Identifier(c)) for c in filtros
            )
        if self.ordem:
            comando += sql.SQL(" ORDER BY ") + sql.SQL(", ").join(map(sql.Identifier, self.ordem))
        return self._executar(comando, tuple(filtros.values()))

    def buscar(self, *valores_pk):
        """SELECT de uma linha pela chave primária (None se não existir)."""
        cond, params = self._where_pk(valores_pk)
        comando = sql.SQL("SELECT * FROM {} WHERE ").format(sql.Identifier(self.tabela)) + cond
        return self._executar(comando, params, varias=False)

    def atualizar(self, valores_pk, **novos):
        """UPDATE das colunas informadas na linha identificada pela chave."""
        if not novos:
            raise ValueError("nada para atualizar")
        self._validar_colunas(novos)
        if not isinstance(valores_pk, (tuple, list)):
            valores_pk = (valores_pk,)
        cond, params_pk = self._where_pk(valores_pk)
        comando = (
            sql.SQL("UPDATE {} SET ").format(sql.Identifier(self.tabela))
            + sql.SQL(", ").join(sql.SQL("{} = %s").format(sql.Identifier(c)) for c in novos)
            + sql.SQL(" WHERE ") + cond + sql.SQL(" RETURNING *")
        )
        return self._executar(comando, tuple(novos.values()) + params_pk, varias=False)

    def remover(self, *valores_pk):
        """DELETE pela chave primária. Retorna a linha apagada (None se não existia)."""
        cond, params = self._where_pk(valores_pk)
        comando = (
            sql.SQL("DELETE FROM {} WHERE ").format(sql.Identifier(self.tabela))
            + cond + sql.SQL(" RETURNING *")
        )
        return self._executar(comando, params, varias=False)


# ====================================================================== tabelas
class UsuarioCRUD(TabelaCRUD):
    tabela = "usuario"
    colunas = ("cpf", "nome", "data_nascimento", "email", "telefone", "login", "senha")
    pk = ("cpf",)
    ordem = ("cpf",)

    def adicionar_email(self, cpf, email):
        """Acrescenta um e-mail ao atributo multivalorado email (VARCHAR[])."""
        comando = sql.SQL(
            "UPDATE usuario SET email = array_append(COALESCE(email, '{}'), %s) "
            "WHERE cpf = %s RETURNING *"
        )
        return self._executar(comando, (email, cpf), varias=False)


class ProfessorCRUD(TabelaCRUD):
    tabela = "professor"
    colunas = ("mat_professor", "cpf", "departamento", "formacao",
               "data_admissao", "tipo_jornada_trabalho", "salario")
    pk = ("mat_professor",)
    ordem = ("mat_professor",)

    def listar_com_nome(self):
        """Professores com o nome vindo de usuario (JOIN)."""
        return self._executar(sql.SQL(
            "SELECT p.mat_professor, u.nome, p.departamento, p.formacao, "
            "p.tipo_jornada_trabalho, p.salario "
            "FROM professor p LEFT JOIN usuario u ON u.cpf = p.cpf "
            "ORDER BY p.mat_professor"
        ))


class TurmaCRUD(TabelaCRUD):
    tabela = "turma"
    colunas = ("id_turma", "cod_disc", "numero", "ano", "semestre")
    pk = ("id_turma",)
    ordem = ("id_turma",)

    def listar_detalhado(self, ano=None, semestre=None):
        """Turmas com nome da disciplina e professores (JOIN com leciona)."""
        comando = sql.SQL(
            "SELECT t.id_turma, t.cod_disc, d.nome AS disciplina, t.numero, t.ano, t.semestre, "
            "string_agg(l.mat_professor, ', ' ORDER BY l.mat_professor) AS professores "
            "FROM turma t JOIN disciplina d ON d.cod_disc = t.cod_disc "
            "LEFT JOIN leciona l ON l.id_turma = t.id_turma "
            "WHERE (%s::smallint IS NULL OR t.ano = %s::smallint) "
            "AND (%s::smallint IS NULL OR t.semestre = %s::smallint) "
            "GROUP BY t.id_turma, d.nome ORDER BY t.id_turma"
        )
        return self._executar(comando, (ano, ano, semestre, semestre))


class LecionaCRUD(TabelaCRUD):
    tabela = "leciona"
    colunas = ("id_turma", "mat_professor")
    pk = ("id_turma", "mat_professor")
    ordem = ("id_turma", "mat_professor")

    def trocar_professor(self, id_turma, mat_antigo, mat_novo):
        """UPDATE de parte da chave: passa a turma de um professor para outro."""
        return self.atualizar((id_turma, mat_antigo), mat_professor=mat_novo)

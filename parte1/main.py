"""Menu interativo do CRUD relacional (Parte 1).

Uso:  python parte1/main.py
"""
from tabulate import tabulate

from crud import ErroBanco, LecionaCRUD, ProfessorCRUD, TurmaCRUD, UsuarioCRUD
from db import conectar

ARRAYS = {"email", "telefone"}


def mostrar(linhas):
    if not linhas:
        print("(nenhuma linha)")
        return
    if isinstance(linhas, dict):
        linhas = [linhas]
    print(tabulate(linhas, headers="keys", tablefmt="psql", missingval="NULL", disable_numparse=True))


def ler_valor(coluna, obrigatorio=False):
    """Lê um valor do teclado. Vazio = não informar; NULL = valor nulo.
    Para e-mail/telefone, separar vários valores por vírgula."""
    while True:
        bruto = input(f"  {coluna}{' *' if obrigatorio else ''}: ").strip()
        if bruto == "" and obrigatorio:
            print("  campo obrigatório")
            continue
        if bruto == "":
            return ...  # sentinela: coluna não informada
        if bruto.upper() == "NULL":
            return None
        if coluna in ARRAYS:
            return [x.strip() for x in bruto.split(",") if x.strip()]
        return bruto


def ler_campos(colunas, obrigatorias=()):
    valores = {}
    for c in colunas:
        v = ler_valor(c, c in obrigatorias)
        if v is not ...:
            valores[c] = v
    return valores


def menu_tabela(crud):
    while True:
        print(f"\n== {crud.tabela.upper()} ==")
        print("1) Inserir  2) Listar  3) Buscar pela chave  4) Atualizar  5) Remover  0) Voltar")
        op = input("> ").strip()
        try:
            if op == "1":
                print("Deixe vazio para não informar; digite NULL para nulo.")
                mostrar(crud.inserir(**ler_campos(crud.colunas, crud.pk)))
                print("Inserido.")
            elif op == "2":
                mostrar(crud.listar())
            elif op == "3":
                pk = [input(f"  {c}: ").strip() for c in crud.pk]
                mostrar(crud.buscar(*pk))
            elif op == "4":
                pk = [input(f"  {c} (linha a alterar): ").strip() for c in crud.pk]
                atual = crud.buscar(*pk)
                if not atual:
                    print("Linha não encontrada.")
                    continue
                mostrar(atual)
                print("Novos valores (vazio = manter):")
                novos = ler_campos(crud.colunas)
                mostrar(crud.atualizar(tuple(pk), **novos))
                print("Atualizado.")
            elif op == "5":
                pk = [input(f"  {c}: ").strip() for c in crud.pk]
                removida = crud.remover(*pk)
                mostrar(removida)
                print("Removido." if removida else "Linha não encontrada.")
            elif op == "0":
                return
        except (ErroBanco, ValueError) as e:
            print(f"ERRO: {e}")


def main():
    conn = conectar()
    tabelas = {"1": UsuarioCRUD(conn), "2": ProfessorCRUD(conn),
               "3": TurmaCRUD(conn), "4": LecionaCRUD(conn)}
    try:
        while True:
            print("\n### CRUD Relacional - schema universidade ###")
            print("1) usuario  2) professor  3) turma  4) leciona  0) Sair")
            op = input("> ").strip()
            if op == "0":
                break
            if op in tabelas:
                menu_tabela(tabelas[op])
    finally:
        conn.close()


if __name__ == "__main__":
    main()

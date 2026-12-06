"""Menu interativo do CRUD NoSQL (Parte 2).

Uso:  python parte2/main.py
"""
from tabulate import tabulate

from conexao import banco, cliente
from crud import CursoCRUD, EstudanteCRUD, UsuarioCRUD, VinculoCRUD
from integridade import ErroBanco


def mostrar(docs):
    if not docs:
        print("(nenhum documento)")
        return
    if isinstance(docs, dict):
        docs = [docs]
    print(tabulate(docs, headers="keys", tablefmt="psql", missingval="null",
                   disable_numparse=True))


def ler_campos(campos, obrigatorios=()):
    """Vazio = não informar; NULL = valor nulo; arrays separados por vírgula."""
    valores = {}
    for c in campos:
        while True:
            bruto = input(f"  {c}{' *' if c in obrigatorios else ''}: ").strip()
            if bruto or c not in obrigatorios:
                break
            print("  campo obrigatório")
        if bruto:
            valores[c] = None if bruto.upper() == "NULL" else bruto
    return valores


def menu_colecao(crud):
    from esquema import COLECOES
    meta = COLECOES[crud.nome]
    obrig = set(meta["pk"]) | set(meta["nn"])
    if crud.serial:
        obrig.discard(crud.serial)
    while True:
        print(f"\n== {crud.nome.upper()} ==")
        print("1) Inserir  2) Listar  3) Buscar pela chave  4) Atualizar  5) Remover  0) Voltar")
        op = input("> ").strip()
        try:
            if op == "1":
                if crud.serial:
                    print(f"({crud.serial} vazio = gerado automaticamente)")
                mostrar(crud.inserir(**ler_campos(crud.campos, obrig)))
                print("Inserido.")
            elif op == "2":
                mostrar(crud.listar())
            elif op == "3":
                mostrar(crud.buscar(*[input(f"  {c}: ").strip() for c in crud.pk]))
            elif op == "4":
                pk = [input(f"  {c} (documento a alterar): ").strip() for c in crud.pk]
                atual = crud.buscar(*pk)
                if not atual:
                    print("Documento não encontrado.")
                    continue
                mostrar(atual)
                print("Novos valores (vazio = manter):")
                mostrar(crud.atualizar(tuple(pk), **ler_campos(crud.campos)))
                print("Atualizado.")
            elif op == "5":
                doc = crud.remover(*[input(f"  {c}: ").strip() for c in crud.pk])
                mostrar(doc)
                print("Removido." if doc else "Documento não encontrado.")
            elif op == "0":
                return
        except (ErroBanco, ValueError) as e:
            print(f"ERRO: {e}")


def main():
    cli = cliente()
    db = banco(cli)
    opcoes = {"1": UsuarioCRUD(cli, db), "2": EstudanteCRUD(cli, db),
              "3": VinculoCRUD(cli, db), "4": CursoCRUD(cli, db)}
    while True:
        print("\n### CRUD NoSQL (MongoDB) - universidade ###")
        print("1) usuario  2) estudante  3) vinculo  4) curso  0) Sair")
        op = input("> ").strip()
        if op == "0":
            break
        if op in opcoes:
            menu_colecao(opcoes[op])


if __name__ == "__main__":
    main()

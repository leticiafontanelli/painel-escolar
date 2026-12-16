"""Prepara o banco (Neon ou SQLite local). Pode rodar de novo sem apagar nada.

    python criar_banco.py                       cria as tabelas que faltam
    python criar_banco.py --importar dados/contratos.db
                                                copia contratos e pagamentos de um SQLite local
                                                (so para um banco de destino ainda vazio)

O destino e o mesmo do painel: DATABASE_URL (variavel de ambiente) ou [banco] url em
.streamlit/secrets.toml. Para apontar outro banco so desta execucao: --url "postgresql://..."
Sem nenhuma URL, o destino e o SQLite local (dados/contratos.db).
"""
from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path

import config
import db


def importar(origem: Path) -> int:
    if not origem.exists():
        print(f"Arquivo não encontrado: {origem}")
        return 1
    with db.conectar() as dst:
        if dst.execute("SELECT COUNT(*) AS n FROM contratos").fetchone()["n"]:
            print("O banco de destino já tem contratos. Para não duplicar, não importei nada.")
            return 1
        src = sqlite3.connect(f"file:{origem}?mode=ro", uri=True)
        src.row_factory = sqlite3.Row
        try:
            existentes = {r[1] for r in src.execute("PRAGMA table_info(contratos)")}
            colunas = [c for c in ["id", "criado_em", "atualizado_em"] + [c for c, _ in config.CAMPOS]
                       if c in existentes]   # bancos antigos nao tem as colunas novas
            contratos = src.execute(f"SELECT {','.join(colunas)} FROM contratos ORDER BY id").fetchall()
            pagtos = src.execute("SELECT contrato_id, ano, mes, valor_centavos, registrado_em "
                                 "FROM pagamentos ORDER BY id").fetchall()
        finally:
            src.close()
        marcas = ",".join("?" * len(colunas))
        for r in contratos:
            dst.execute(f"INSERT INTO contratos ({','.join(colunas)}) VALUES ({marcas})", tuple(r))
        for r in pagtos:
            dst.execute("INSERT INTO pagamentos (contrato_id, ano, mes, valor_centavos, registrado_em) "
                        "VALUES (?,?,?,?,?)", tuple(r))
        if dst.pg:  # a numeracao automatica continua depois do maior id importado
            for tabela in ("contratos", "pagamentos"):
                dst.execute(f"SELECT setval(pg_get_serial_sequence('{tabela}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {tabela}), 1), "
                            f"(SELECT MAX(id) FROM {tabela}) IS NOT NULL)")
    print(f"  Importados {len(contratos)} contrato(s) e {len(pagtos)} pagamento(s).")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--url", help="URL do Postgres só para esta execução")
    ap.add_argument("--importar", type=Path, metavar="SQLITE", help="importa de um contratos.db local")
    a = ap.parse_args()
    if a.url:
        os.environ["DATABASE_URL"] = a.url

    print(f"Destino: {db.destino()}")
    db.inicializar()
    print("  Tabelas conferidas (contratos, pagamentos, tentativas_login, motoristas).")
    erros = 0
    if a.importar:
        erros += importar(a.importar)
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())

"""Gera o hash de senha de um usuario do painel.

Uso:  python criar_usuario.py leticia
Cole a linha impressa em .streamlit/secrets.toml (secao [usuarios]) ou use a
variavel de ambiente APP_USUARIOS na hospedagem.
"""
import getpass
import hashlib
import hmac
import os
import sys
import base64

ITERACOES = 600_000


def gerar_hash(senha: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, ITERACOES)
    b = lambda x: base64.b64encode(x).decode()
    return f"pbkdf2_sha256${ITERACOES}${b(salt)}${b(dk)}"


def main() -> None:
    if len(sys.argv) != 2 or ":" in sys.argv[1] or ";" in sys.argv[1]:
        sys.exit("Uso: python criar_usuario.py NOME   (sem ':' nem ';' no nome)")
    nome = sys.argv[1]
    senha = getpass.getpass("Senha (mínimo 12 caracteres): ")
    if len(senha) < 12:
        sys.exit("Senha curta demais: use pelo menos 12 caracteres.")
    if not hmac.compare_digest(senha, getpass.getpass("Repita a senha: ")):
        sys.exit("As senhas não conferem.")
    h = gerar_hash(senha)
    print("\nEm .streamlit/secrets.toml:\n[usuarios]")
    print(f'{nome} = "{h}"')
    print("\nOu na variável de ambiente APP_USUARIOS:")
    print(f"{nome}:{h}")


if __name__ == "__main__":
    main()

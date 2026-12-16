"""Login do painel: senha com hash PBKDF2, bloqueio por tentativas e expiracao.

Usuarios vem de (nessa ordem de leitura, valendo ambos):
  1) .streamlit/secrets.toml:
         [usuarios]
         leticia = "pbkdf2_sha256$600000$..."
  2) variavel de ambiente APP_USUARIOS="leticia:pbkdf2_sha256$600000$...;outro:..."
Gere o hash com:  python criar_usuario.py leticia
Sem nenhum usuario configurado o painel nao abre (falha fechada).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time

import streamlit as st

import db

ITERACOES = 600_000
MAX_FALHAS_USUARIO = 5        # tentativas erradas por usuario na janela
MAX_FALHAS_GERAL = 30         # tentativas erradas somadas, qualquer usuario
JANELA_S = 15 * 60
EXPIRA_S = 60 * 60            # sessao expira apos 1 h sem uso


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def gerar_hash(senha: str, iteracoes: int = ITERACOES) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, iteracoes)
    return f"pbkdf2_sha256${iteracoes}${_b64(salt)}${_b64(dk)}"


def verificar(senha: str, hash_: str) -> bool:
    try:
        alg, it, salt, dk = hash_.split("$")
        if alg != "pbkdf2_sha256":
            return False
        calc = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"),
                                   base64.b64decode(salt), int(it))
        return hmac.compare_digest(calc, base64.b64decode(dk))
    except (ValueError, TypeError):
        return False


_HASH_FALSO = gerar_hash("x", 1000)  # gasta o mesmo tempo quando o usuario nao existe


def _usuarios() -> dict[str, str]:
    usuarios: dict[str, str] = {}
    try:
        for k, v in st.secrets.get("usuarios", {}).items():
            usuarios[str(k)] = str(v)
    except Exception:  # sem secrets.toml
        pass
    for par in os.environ.get("APP_USUARIOS", "").split(";"):
        nome, _, h = par.strip().partition(":")
        if nome and h:
            usuarios[nome.strip()] = h.strip()
    return usuarios


def sair() -> None:
    for k in ("auth_user", "auth_ts"):
        st.session_state.pop(k, None)


def _bloqueado(usuario: str) -> bool:
    return (db.contar_falhas(JANELA_S, usuario) >= MAX_FALHAS_USUARIO
            or db.contar_falhas(JANELA_S) >= MAX_FALHAS_GERAL)


def exigir_login() -> str:
    """Retorna o usuario logado; senao mostra o formulario e interrompe a pagina."""
    ss = st.session_state
    if ss.get("auth_user"):
        if time.time() - ss.get("auth_ts", 0) <= EXPIRA_S:
            ss["auth_ts"] = time.time()
            return ss["auth_user"]
        sair()
        st.warning("Sessão expirada. Entre novamente.")

    st.markdown("<style>.block-container, [data-testid='stMainBlockContainer'] "
                "{max-width: 480px;}</style>", unsafe_allow_html=True)
    st.title("Entrar")
    usuarios = _usuarios()
    if not usuarios:
        st.error("Nenhum usuário configurado. Veja as instruções no topo de auth.py.")
        st.stop()
    with st.form("login"):
        nome = st.text_input("Usuário", key="login_usuario").strip()
        senha = st.text_input("Senha", type="password", key="login_senha")
        enviar = st.form_submit_button("Entrar")
    if enviar:
        if _bloqueado(nome):
            st.error("Muitas tentativas. Aguarde alguns minutos e tente de novo.")
        else:
            hash_ = usuarios.get(nome)
            ok = verificar(senha, hash_ or _HASH_FALSO) and hash_ is not None
            if ok:
                db.limpar_falhas(nome)
                ss["auth_user"], ss["auth_ts"] = nome, time.time()
                st.rerun()
            db.registrar_falha(nome)
            st.error("Usuário ou senha inválidos.")
    st.stop()

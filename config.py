"""Configuracoes do painel de contratos.

Onde ficam os dados:
  - com DATABASE_URL (variavel de ambiente) ou [banco] url em .streamlit/secrets.toml:
    Postgres (Neon). Contratos, pagamentos e dados dos motoristas ficam no banco.
  - sem isso: SQLite local em dados/contratos.db (uso no proprio computador).
O texto do contrato fica em contrato_modelo.txt; o PDF e gerado a partir dele.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
# Em hospedagem, aponte DADOS_DIR para um disco persistente (senao os dados somem a cada reinicio)
PASTA_DADOS = Path(os.environ.get("DADOS_DIR", BASE_DIR / "dados"))
DB_PATH = PASTA_DADOS / "contratos.db"
XLSX_PATH = PASTA_DADOS / "contratos.xlsx"

# Motoristas (contratados). Nome, CNPJ, telefone e PIX de cada um sao cadastrados
# na pagina "Motoristas" do painel e entram no contrato como variaveis.
MOTORISTAS = ("Celia", "Nei")
MODELO_TEXTO = BASE_DIR / "contrato_modelo.txt"
CIDADE_PADRAO = "Colombo"      # sugestao no campo Cidade do formulario


def database_url() -> str:
    """URL do Postgres, ou '' para usar o SQLite local."""
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        try:
            import streamlit as st
            url = str(st.secrets["banco"]["url"]).strip()
        except Exception:  # sem secrets.toml ou sem a chave
            url = ""
    return url

# ---- aparencia do PDF ----
FONTE_NOME = "Helvetica"       # fontes embutidas do reportlab: nao precisam de instalacao
FONTE_NEGRITO = "Helvetica-Bold"
FONTE_TAMANHO = 10.0
ENTRELINHA = 13.0
COR_TEXTO = (0.12, 0.14, 0.19)  # mesmo tom do modelo em Word (1e2330)
COR_DADOS_HEX = "#1F4E8C"            # azul discreto dos dados preenchidos (negrito)
MARGENS_MM = {"esq": 22, "dir": 22, "topo": 16, "base": 20}

# Campos escritos em maiusculas no PDF (o banco guarda como foi digitado)
MAIUSCULAS_NO_PDF = (
    "contratante_nome", "endereco", "bairro", "cidade", "local_embarque",
    "aluno1_nome", "aluno2_nome", "colegio", "turno", "serie", "obs",
    "contratado_nome", "pix_titular",
)

# Desconto da parcela unica sobre o valor anual (o texto do contrato diz 5%)
DESCONTO_UNICA_PERCENTUAL = 5

# Colunas da tabela de contratos: (nome, tipo SQL). Fonte unica de verdade.
CAMPOS = [
    ("modelo", "TEXT NOT NULL"),
    ("contratante_nome", "TEXT"),
    ("contratante_cpf", "TEXT"),
    ("endereco", "TEXT"),
    ("bairro", "TEXT"),
    ("cidade", "TEXT"),
    ("local_embarque", "TEXT"),
    ("fone", "TEXT"),
    ("celular", "TEXT"),
    ("obs", "TEXT"),
    ("ano_letivo", "TEXT"),
    ("aluno1_nome", "TEXT"),
    ("aluno1_nasc", "TEXT"),
    ("aluno2_nome", "TEXT"),
    ("aluno2_nasc", "TEXT"),
    ("colegio", "TEXT"),
    ("turno", "TEXT"),
    ("serie", "TEXT"),
    ("plano", "TEXT"),
    ("n_parcelas", "INTEGER"),
    ("valor_centavos", "INTEGER"),
    ("vencimento_dia", "INTEGER"),
    ("unica_ate", "TEXT"),
    ("data_assinatura", "TEXT"),
]

ROTULOS = {
    "id": "ID", "criado_em": "Criado em", "atualizado_em": "Atualizado em",
    "modelo": "Motorista", "contratante_nome": "Responsável",
    "contratante_cpf": "CPF", "endereco": "Endereço", "bairro": "Bairro", "cidade": "Cidade",
    "local_embarque": "Local de embarque", "unica_ate": "Parcela única até",
    "fone": "Fones", "celular": "Celular", "obs": "Observação",
    "ano_letivo": "Ano letivo", "aluno1_nome": "Aluno 1",
    "aluno1_nasc": "Nascimento aluno 1", "aluno2_nome": "Aluno 2",
    "aluno2_nasc": "Nascimento aluno 2", "colegio": "Colégio", "turno": "Turno",
    "serie": "Série", "plano": "Plano", "n_parcelas": "Parcelas",
    "valor_centavos": "Valor (R$)", "vencimento_dia": "Vencimento (dia)",
    "data_assinatura": "Data de assinatura",
}

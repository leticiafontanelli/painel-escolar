"""Configuracoes do painel de contratos.

Onde ficam os dados:
  - com DATABASE_URL (variavel de ambiente) ou [banco] url em .streamlit/secrets.toml:
    Postgres (Neon). Contratos, pagamentos e os PDFs modelo ficam no banco.
  - sem isso: SQLite local em dados/contratos.db (uso no proprio computador).
Os PDFs modelo sao enviados pela pagina "Modelos" do painel (ou por
`python criar_banco.py --modelos`). A pasta modelos/ so serve de origem para esse
envio e de reserva no uso local; nao precisa existir no servidor.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PASTA_MODELOS = BASE_DIR / "modelos"
# Em hospedagem, aponte DADOS_DIR para um disco persistente (senao os dados somem a cada reinicio)
PASTA_DADOS = Path(os.environ.get("DADOS_DIR", BASE_DIR / "dados"))
DB_PATH = PASTA_DADOS / "contratos.db"
XLSX_PATH = PASTA_DADOS / "contratos.xlsx"

# Motoristas (contratados). Cada um tem seu PDF modelo, com nome e CNPJ ja escritos.
MOTORISTAS = ("Celia", "Nei")
# Arquivos locais usados so para o primeiro envio dos modelos ao banco (e como reserva)
MODELOS_LOCAIS = {
    "Celia": PASTA_MODELOS / "contrato_celia.pdf",
    "Nei": PASTA_MODELOS / "contrato_nei.pdf",
}
MODELO_TAMANHO_MAX = 5 * 1024 * 1024   # bytes; um contrato de 2 paginas tem ~100 KB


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

# ---- aparencia do texto escrito sobre o modelo ----
FONTE_NOME = "Helvetica"      # fonte padrao do PDF, sem dependencias
FONTE_TTF = None              # opcional: caminho de um .ttf (ex.: Carlito-Regular.ttf)
FONTE_TAMANHO = 10.0
FONTE_MINIMA = 6.5            # o texto encolhe ate aqui para caber no espaco
COR_TEXTO = (0.07, 0.16, 0.33)

# ---- posicionamento (em pontos; 1 pt = 1/72 pol) ----
MARGEM_DIREITA = 56.7         # x maximo para campos sem rotulo logo a direita
FOLGA_X = 4.0                 # distancia entre o rotulo e o inicio do texto
DESLOC_Y = 0.8                # sobe o texto em relacao a linha base do rotulo
MARCA_DX = 0.0                # ajuste horizontal do "X" dentro da caixa de selecao

# Campos escritos em maiusculas no PDF (o banco guarda como foi digitado)
MAIUSCULAS_NO_PDF = (
    "contratante_nome", "endereco", "bairro", "aluno1_nome", "aluno2_nome",
    "colegio", "turno", "serie", "obs",
)

DESCONTO_PARCELA_UNICA = "5%"  # apenas informativo; o texto vem do modelo

# Colunas da tabela de contratos: (nome, tipo SQL). Fonte unica de verdade.
CAMPOS = [
    ("modelo", "TEXT NOT NULL"),
    ("contratante_nome", "TEXT"),
    ("contratante_cpf", "TEXT"),
    ("endereco", "TEXT"),
    ("bairro", "TEXT"),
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
    ("data_assinatura", "TEXT"),
]

ROTULOS = {
    "id": "ID", "criado_em": "Criado em", "atualizado_em": "Atualizado em",
    "modelo": "Motorista", "contratante_nome": "Responsável",
    "contratante_cpf": "CPF", "endereco": "Endereço", "bairro": "Bairro",
    "fone": "Fones", "celular": "Celular", "obs": "Observação",
    "ano_letivo": "Ano letivo", "aluno1_nome": "Aluno 1",
    "aluno1_nasc": "Nascimento aluno 1", "aluno2_nome": "Aluno 2",
    "aluno2_nasc": "Nascimento aluno 2", "colegio": "Colégio", "turno": "Turno",
    "serie": "Série", "plano": "Plano", "n_parcelas": "Parcelas",
    "valor_centavos": "Valor (R$)", "vencimento_dia": "Vencimento (dia)",
    "data_assinatura": "Data de assinatura",
}

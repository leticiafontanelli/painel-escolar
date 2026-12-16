"""Gera o PDF do contrato a partir do texto em contrato_modelo.txt.

Em vez de escrever sobre um PDF pronto, o texto flui sozinho (reportlab Platypus):
campos longos quebram linha, o aluno 2 so aparece se for preenchido, e editar uma
clausula e editar o arquivo de texto, sem coordenadas. Roda em Python puro.
"""
from __future__ import annotations

import io
import re
from xml.sax.saxutils import escape

import pdfplumber
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import (BaseDocTemplate, Flowable, Frame, KeepTogether,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)

import config
from util import PLANO_UNICO, data_br, formatar_valor, valor_unica

MESES_MIN = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho",
             "agosto", "setembro", "outubro", "novembro", "dezembro"]
TIPOS_LOGRADOURO = ("rua", "r.", "av", "avenida", "alameda", "al.", "travessa", "tv.",
                    "estrada", "rodovia", "praça", "praca", "largo", "beco", "servidão",
                    "servidao", "rod.")
NAO_NEGRITO = {"obs"}          # texto livre e longo: fica em fonte normal

# O que aparece quando um dado esta vazio (linha para preencher a mao)
BRANCO_TEXTO = {
    "telefones": "(___) ______________, (___) ______________",
    "logradouro": "Rua " + "_" * 30,
    "aluno1_nasc": "___/___/______", "aluno2_nasc": "___/___/______",
    "unica_ate": "___/___/______", "ano_assinatura": "20_____",
}
BRANCO_TAMANHO = {
    "contratado_nome": 24, "contratado_cnpj": 20, "contratado_telefone": 14,
    "pix_chave": 22, "pix_titular": 22, "contratante_nome": 38, "contratante_cpf": 16,
    "bairro": 14, "cidade": 14, "aluno1_nome": 38, "aluno2_nome": 38, "colegio": 30,
    "turno": 14, "serie": 14, "ano_letivo": 8, "local_embarque": 52, "obs": 76,
    "n_parcelas": 6, "valor_parcela": 14, "valor_unica": 14, "valor_total": 14,
    "vencimento_dia": 6, "dia_assinatura": 6, "mes_assinatura": 18,
    "fone": 14, "celular": 14,
}


class ErroModelo(Exception):
    """Problema no texto do contrato (variavel desconhecida, sintaxe)."""


# ---------------------------------------------------------------- variaveis
def _s(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


def _logradouro(endereco: str) -> str:
    e = _s(endereco)
    if not e:
        return ""
    return e if e.lower().startswith(TIPOS_LOGRADOURO) else f"Rua {e}"


def valores(dados: dict, motorista: dict) -> dict[str, str]:
    """Todas as variaveis do texto do contrato, ja formatadas (vazio = nao informado)."""
    d, m = dados or {}, motorista or {}
    v: dict[str, str] = {}
    v["contratado_nome"] = _s(m.get("nome"))
    v["contratado_cnpj"] = _s(m.get("cnpj"))
    # o texto do modelo ja traz "(41)" antes do numero
    v["contratado_telefone"] = re.sub(r"^\(?41\)?[\s.-]*", "", _s(m.get("telefone")))
    v["pix_chave"] = _s(m.get("pix_chave"))
    v["pix_titular"] = _s(m.get("pix_titular"))

    for c in ("contratante_nome", "contratante_cpf", "bairro", "cidade", "fone", "celular",
              "aluno1_nome", "aluno2_nome", "colegio", "turno", "serie", "ano_letivo", "obs"):
        v[c] = _s(d.get(c))
    v["logradouro"] = _logradouro(d.get("endereco"))
    v["telefones"] = ", ".join(x for x in (v["fone"], v["celular"]) if x)
    local = _s(d.get("local_embarque")) or ", ".join(x for x in (v["logradouro"], v["bairro"]) if x)
    v["local_embarque"] = local.rstrip(". ")
    v["aluno1_nasc"] = data_br(d.get("aluno1_nasc") or "")
    v["aluno2_nasc"] = data_br(d.get("aluno2_nasc") or "")

    parcela = int(d.get("valor_centavos") or 0)
    n = int(d.get("n_parcelas") or 0)
    if parcela > 0 and n > 0:
        v["n_parcelas"] = str(n)
        v["valor_parcela"] = formatar_valor(parcela)
        v["valor_total"] = formatar_valor(parcela * n)
        v["valor_unica"] = formatar_valor(valor_unica(parcela, n, config.DESCONTO_UNICA_PERCENTUAL))
    else:
        v["n_parcelas"] = v["valor_parcela"] = v["valor_total"] = v["valor_unica"] = ""
    dia = int(d.get("vencimento_dia") or 0)
    v["vencimento_dia"] = f"{dia:02d}" if dia else ""
    v["unica_ate"] = data_br(d.get("unica_ate") or "")
    try:
        ano, mes, dia_a = (int(x) for x in str(d.get("data_assinatura") or "").split("-"))
        v["dia_assinatura"], v["mes_assinatura"], v["ano_assinatura"] = (
            f"{dia_a:02d}", MESES_MIN[mes - 1], str(ano))
    except (ValueError, IndexError):
        v["dia_assinatura"] = v["mes_assinatura"] = v["ano_assinatura"] = ""
    for c in config.MAIUSCULAS_NO_PDF:
        if c in v:
            v[c] = v[c].upper()
    return v


# ------------------------------------------------------------------- texto
_TOKEN = re.compile(r"\*\*|\{(\w+)\}")


def _branco(nome: str) -> str:
    return BRANCO_TEXTO.get(nome) or "_" * BRANCO_TAMANHO.get(nome, 14)


def _marcacao(texto: str, vals: dict, so_branco: bool = False) -> str:
    """Texto do modelo -> marcacao do Paragraph (negrito e variaveis)."""
    saida, negrito, pos = [], False, 0
    for m in _TOKEN.finditer(texto):
        saida.append(escape(texto[pos:m.start()]))
        pos = m.end()
        if m.group(0) == "**":
            negrito = not negrito
            saida.append("<b>" if negrito else "</b>")
            continue
        nome = m.group(1)
        if nome not in vals:
            raise ErroModelo(f"Variável desconhecida no texto do contrato: {{{nome}}}")
        val = "" if so_branco else vals[nome]
        if not val:
            saida.append(escape(_branco(nome)))
        elif negrito or nome in NAO_NEGRITO:
            saida.append(escape(val))
        else:
            saida.append(f'<font color="{config.COR_DADOS_HEX}"><b>{escape(val)}</b></font>')
    saida.append(escape(texto[pos:]))
    if negrito:
        saida.append("</b>")
    return "".join(saida)


class _Caixa(Flowable):
    """Caixa de selecao desenhada (a fonte embutida nao tem o glifo)."""
    LADO = 8.5

    def __init__(self, marcada: bool):
        super().__init__()
        self.marcada = marcada
        self.width, self.height = 14, config.ENTRELINHA

    def draw(self):
        c, s = self.canv, self.LADO
        y = self.height - s - 2.2
        c.setStrokeColor(colors.Color(*config.COR_TEXTO))
        c.setLineWidth(0.8)
        c.rect(0.5, y, s, s, stroke=1, fill=0)
        if self.marcada:
            c.setLineWidth(1.1)
            c.line(0.5 + 1.8, y + 1.8, 0.5 + s - 1.8, y + s - 1.8)
            c.line(0.5 + 1.8, y + s - 1.8, 0.5 + s - 1.8, y + 1.8)


def _estilos() -> dict[str, ParagraphStyle]:
    cor = colors.Color(*config.COR_TEXTO)
    base = ParagraphStyle("base", fontName=config.FONTE_NOME, fontSize=config.FONTE_TAMANHO,
                          leading=config.ENTRELINHA, alignment=TA_JUSTIFY, textColor=cor,
                          spaceAfter=5.5, allowWidows=0, allowOrphans=0)
    return {
        "base": base,
        "direita": ParagraphStyle("direita", parent=base, alignment=TA_RIGHT),
        "titulo": ParagraphStyle("titulo", parent=base, fontName=config.FONTE_NEGRITO,
                                 fontSize=13, leading=17, alignment=TA_CENTER, spaceAfter=10),
        "clausula": ParagraphStyle("clausula", parent=base, fontName=config.FONTE_NEGRITO,
                                   fontSize=11, leading=14, alignment=TA_LEFT, spaceBefore=7,
                                   spaceAfter=4, keepWithNext=1),
        "rotulo": ParagraphStyle("rotulo", parent=base, fontSize=10, alignment=TA_CENTER,
                                 spaceAfter=0, leading=12.5),
        "caixa": ParagraphStyle("caixa", parent=base, spaceAfter=0),
    }


class _Numerada(canvas.Canvas):
    """Canvas que escreve 'pagina / total' no rodape."""

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self._estados: list[dict] = []

    def showPage(self):
        self._estados.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._estados)
        for estado in self._estados:
            self.__dict__.update(estado)
            self.setFont(config.FONTE_NOME, 8)
            self.setFillColorRGB(0.42, 0.42, 0.42)
            self.drawRightString(A4[0] - config.MARGENS_MM["dir"] * mm, 10 * mm,
                                 f"{self._pageNumber} / {total}")
            super().showPage()
        super().save()


def _assinaturas(vals: dict, largura: float, est: dict) -> Table:
    laterais = largura * 0.455
    meio = largura - 2 * laterais
    nome = lambda t: Paragraph(escape(t) if t else "&nbsp;", est["rotulo"])  # noqa: E731
    dados = [
        ["", "", ""],
        [Paragraph("CONTRATADO", est["rotulo"]), "", Paragraph("CONTRATANTE", est["rotulo"])],
        [nome(vals["contratado_nome"]), "", nome(vals["contratante_nome"])],
    ]
    t = Table(dados, colWidths=[laterais, meio, laterais], rowHeights=[46, None, None])
    t.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (0, 0), 0.6, colors.Color(*config.COR_TEXTO)),
        ("LINEBELOW", (2, 0), (2, 0), 0.6, colors.Color(*config.COR_TEXTO)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING", (0, 1), (-1, 1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
    ]))
    return t


def _carregar_texto() -> list[str]:
    return config.MODELO_TEXTO.read_text(encoding="utf-8").splitlines()


def gerar(dados: dict, motorista: dict, em_branco: bool = False,
          texto: list[str] | None = None) -> tuple[bytes, list[str]]:
    """PDF do contrato. `dados` no formato do banco; `motorista` com nome, cnpj, telefone,
    pix_chave e pix_titular. Com em_branco=True gera o contrato para preencher a mao.
    Retorna (bytes_do_pdf, avisos)."""
    vals = valores({} if em_branco else dados, {} if em_branco else motorista)
    avisos: list[str] = []
    if not em_branco:
        faltam = [rot for k, rot in (("contratado_nome", "nome"), ("contratado_cnpj", "CNPJ"),
                                     ("contratado_telefone", "telefone"), ("pix_chave", "chave PIX"),
                                     ("pix_titular", "titular do PIX")) if not vals[k]]
        if faltam:
            avisos.append("Dados do motorista incompletos (" + ", ".join(faltam) +
                          "). Cadastre na página Motoristas; por enquanto ficam em branco no PDF.")
    plano = None if em_branco else (dados.get("plano") or "parcelado")

    est = _estilos()
    m = config.MARGENS_MM
    largura = A4[0] - (m["esq"] + m["dir"]) * mm
    fluxo: list = []
    for bruta in (texto if texto is not None else _carregar_texto()):
        linha = bruta.strip()
        if not linha or linha.startswith("%%"):
            continue
        if linha == "{{ASSINATURAS}}":
            tabela = _assinaturas(vals, largura, est)
            cauda = fluxo[-2:]                      # a frase final e a data ficam com as assinaturas
            del fluxo[-2:]
            fluxo.append(KeepTogether([*cauda, Spacer(1, 6), tabela]))
            continue
        cond = re.match(r"^\{\?(\w+)\}", linha)
        if cond:
            if cond.group(1) not in vals:
                raise ErroModelo(f"Variável desconhecida no texto do contrato: {{{cond.group(1)}}}")
            linha = linha[cond.end():]
            if not vals[cond.group(1)] and not em_branco:
                continue
        if linha.startswith("## "):
            fluxo.append(Paragraph(_marcacao(linha[3:], vals), est["clausula"]))
        elif linha.startswith("# "):
            titulo = linha[2:]
            estilo = est["titulo"]
            while stringWidth(titulo, config.FONTE_NEGRITO, estilo.fontSize) > largura and estilo.fontSize > 9:
                estilo = ParagraphStyle("t", parent=estilo, fontSize=estilo.fontSize - 0.5)
            fluxo.append(Paragraph(_marcacao(titulo, vals), estilo))
        elif linha.startswith("!! "):      # paragrafo em destaque (negrito e azul)
            fluxo.append(Paragraph(f'<font color="{config.COR_DADOS_HEX}"><b>'
                                   f'{_marcacao(linha[3:], vals)}</b></font>', est["base"]))
        elif linha.startswith(">> "):
            fluxo.append(Paragraph(_marcacao(linha[3:], vals), est["direita"]))
        elif linha.startswith("☐"):
            mm_ = re.match(r"^☐\((\w+)=(\w+)\)\s*(.*)$", linha)
            if not mm_:
                raise ErroModelo(f"Caixa de seleção mal formada: {linha[:50]}")
            marcada = mm_.group(1) == "plano" and plano == mm_.group(2)
            par = Paragraph(_marcacao(mm_.group(3), vals, so_branco=not marcada), est["caixa"])
            linha_t = Table([[_Caixa(marcada), par]], colWidths=[17, largura - 17])
            linha_t.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            fluxo.append(linha_t)
        else:
            fluxo.append(Paragraph(_marcacao(linha, vals), est["base"]))

    buf = io.BytesIO()
    doc = BaseDocTemplate(
        buf, pagesize=A4, leftMargin=m["esq"] * mm, rightMargin=m["dir"] * mm,
        topMargin=m["topo"] * mm, bottomMargin=m["base"] * mm, invariant=True,
        title="Contrato de prestação de serviços de transporte escolar")
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(
        doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f",
        leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)])])
    doc.build(fluxo, canvasmaker=_Numerada)
    return buf.getvalue(), avisos


def paginas_como_imagens(pdf_bytes: bytes, resolucao: int = 80):
    """Imagens PIL de cada pagina, para pre-visualizar no painel."""
    imgs = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for pg in pdf.pages:
            imgs.append(pg.to_image(resolution=resolucao).original)
    return imgs

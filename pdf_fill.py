"""Preenche o PDF modelo sobrepondo texto nas posicoes dos campos.

As posicoes nao ficam fixas no codigo: cada campo e localizado pelo texto dos
rotulos do proprio modelo (CPF:, Rua, Bairro, Aluno:, Nasc: ...). Assim, mover
um bloco ou trocar o nome/CNPJ no modelo nao exige recalibrar nada. Se um
rotulo for alterado ou removido, ModeloIncompativel diz qual.
"""
from __future__ import annotations

import io
from functools import lru_cache

import pdfplumber
from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

import config
import db
from util import (MESES, PLANO_UNICO, data_br, extenso_reais, formatar_valor)

if config.FONTE_TTF:
    pdfmetrics.registerFont(TTFont("FonteContrato", str(config.FONTE_TTF)))
    FONTE = FONTE_NEGRITO = "FonteContrato"
else:
    FONTE = config.FONTE_NOME
    FONTE_NEGRITO = FONTE + "-Bold" if FONTE in ("Helvetica", "Times-Roman", "Courier") else FONTE


class ModeloIncompativel(Exception):
    pass


# ---------------------------------------------------------------- leitura
@lru_cache(maxsize=8)
def _indexar(pdf_bytes: bytes):
    palavras, runs, dims = [], [], []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for i, pg in enumerate(pdf.pages):
            dims.append((float(pg.width), float(pg.height)))
            base = {(round(c["x0"], 1), round(c["top"], 1)): c["matrix"][5] for c in pg.chars}
            for w in pg.extract_words(x_tolerance=2, y_tolerance=2):
                b = base.get((round(w["x0"], 1), round(w["top"], 1)))
                if b is None:
                    b = dims[i][1] - w["bottom"] + 0.22 * (w["bottom"] - w["top"])
                palavras.append({"p": i, "t": w["text"], "x0": w["x0"], "x1": w["x1"], "base": b})
            sub = sorted((c for c in pg.chars if c["text"] == "_"),
                         key=lambda c: (-round(c["matrix"][5], 0), c["x0"]))
            atual = None
            for c in sub:
                b = c["matrix"][5]
                if atual and abs(atual["base"] - b) < 1.5 and c["x0"] - atual["x1"] < 2.5:
                    atual["x1"] = c["x1"]
                else:
                    atual = {"p": i, "x0": c["x0"], "x1": c["x1"], "base": b}
                    runs.append(atual)
    return palavras, runs, dims


def _mesma(a, b, tol=2.5):
    return a["p"] == b["p"] and abs(a["base"] - b["base"]) <= tol


def _depois(w, a, tol=2.5):
    if w["p"] != a["p"]:
        return w["p"] > a["p"]
    if abs(w["base"] - a["base"]) <= tol:
        return w["x0"] >= a["x1"] - 0.5
    return w["base"] < a["base"]


def _zona(p, x0, x1, base):
    return {"p": p, "x0": x0, "x1": x1, "base": base}


def carregar_modelo(modelo: str) -> bytes:
    """PDF modelo do motorista: o do banco; na falta dele, o arquivo local de reserva."""
    pdf = db.obter_modelo(modelo)
    if pdf is None:
        local = config.MODELOS_LOCAIS.get(modelo)
        if local is not None and local.exists():
            return local.read_bytes()
        raise FileNotFoundError(
            f"Ainda não há PDF modelo para {modelo}. Envie na página Modelos.")
    return pdf


def _geometria(pdf_bytes: bytes, nome: str) -> dict:
    W, R, dims = _indexar(pdf_bytes)
    F = config.FOLGA_X

    def margem(p):  # x maximo da area de texto na pagina p
        return dims[p][0] - config.MARGEM_DIREITA

    def achar(t, n=0, linha=None, apos=None):
        c = [w for w in W if w["t"] == t]
        if linha is not None:
            c = [w for w in c if _mesma(w, linha)]
        if apos is not None:
            c = [w for w in c if _depois(w, apos)]
        if len(c) <= n:
            raise ModeloIncompativel(
                f"Modelo '{nome}': não encontrei o texto {t!r}"
                + (f" (ocorrência {n + 1})" if n else "")
                + ". O rótulo foi alterado ou removido do PDF?")
        return c[n]

    def direita(a):
        return sorted((w for w in W if _mesma(w, a) and w["x0"] > a["x1"] + 0.5),
                      key=lambda w: w["x0"])

    def apos(a, ate=None):
        if ate is not None:
            x1 = ate["x0"] - F
        else:
            viz = direita(a)
            x1 = viz[0]["x0"] - F if viz else margem(a["p"])
        return _zona(a["p"], a["x1"] + F, x1, a["base"])

    def run_apos(a):
        c = [r for r in R if _depois(r, a)]
        c.sort(key=lambda r: (r["p"], -r["base"], r["x0"]))
        if not c:
            raise ModeloIncompativel(f"Modelo '{nome}': não há campo (____) depois de {a['t']!r}.")
        return c

    def marcador(ancora):
        """Caixa de selecao ao lado esquerdo da opcao (☐ ou '( )')."""
        esq = sorted((w for w in W if _mesma(w, ancora) and w["x1"] <= ancora["x0"] + 0.5),
                     key=lambda w: w["x0"])
        if not esq:
            raise ModeloIncompativel(f"Modelo '{nome}': não achei a caixa de seleção antes de {ancora['t']!r}.")
        a = esq[0]
        if a["t"] == "(" and len(esq) > 1 and esq[1]["t"] == ")":
            return (a["x0"] + esq[1]["x1"]) / 2, a["base"], esq[1]["x1"]
        return (a["x0"] + a["x1"]) / 2, a["base"], a["x1"]

    g = {}
    # --- contratante e contato
    c0 = achar("CONTRATANTE", 0)
    g["contratante_nome"] = apos(c0)
    g["contratante_cpf"] = apos(achar("CPF:"))
    rua, bairro = achar("Rua"), achar("Bairro")
    meio = [w for w in direita(rua) if w["x1"] <= bairro["x0"] + 0.5 and _mesma(w, bairro)]
    if meio:
        g["endereco"] = [_zona(rua["p"], rua["x1"] + F, meio[0]["x0"] - F, rua["base"]),
                         _zona(rua["p"], meio[-1]["x1"] + F, bairro["x0"] - F, rua["base"])]
    else:
        g["endereco"] = [_zona(rua["p"], rua["x1"] + F, bairro["x0"] - F, rua["base"]), None]
    g["bairro"] = apos(bairro)
    g["fone"] = apos(achar("Fones:"))
    g["celular"] = apos(achar("Celular"))
    g["obs"] = apos(achar("OBS:"))
    g["ano_letivo"] = run_apos(achar("letivo"))[0]
    # --- alunos
    for n in (0, 1):
        al, na = achar("Aluno:", n), achar("Nasc:", n)
        g[f"aluno{n + 1}_nome"] = apos(al, na)
        barras = [w for w in direita(na) if w["t"] == "/"]
        if len(barras) < 2:
            raise ModeloIncompativel(f"Modelo '{nome}': esperava duas barras '/' depois de 'Nasc:' (linha do aluno {n + 1}).")
        b1, b2 = barras[0], barras[1]
        g[f"aluno{n + 1}_nasc"] = [
            _zona(na["p"], na["x1"] + F, b1["x0"] - F, na["base"]),
            _zona(na["p"], b1["x1"] + F, b2["x0"] - F, na["base"]),
            _zona(na["p"], b2["x1"] + F, margem(na["p"]), na["base"])]
    col, turno, serie = achar("Colégio:"), achar("Turno"), achar("Série")
    g["colegio"], g["turno"], g["serie"] = apos(col), apos(turno), apos(serie)
    # --- pagamento
    # "parcelas," tambem aparece no texto da Clausula 3: a linha certa e a de "mensais"
    parcelas_row = achar("parcelas,", linha=achar("mensais"))
    for chave, ancora in (("unica", achar("única")), ("parcelado", parcelas_row)):
        mx, mb, mfim = marcador(ancora)
        g[f"marca_{chave}"] = (ancora["p"], mx, mb)
        linha = [w for w in W if _mesma(w, ancora) and w["x0"] > ancora["x0"]]
        abre = sorted((w for w in linha if w["t"] == "("), key=lambda w: w["x0"])
        fecha = sorted((w for w in linha if w["t"] == ")"), key=lambda w: w["x0"])
        if not abre or not fecha:
            raise ModeloIncompativel(f"Modelo '{nome}': não achei '( ... )' do valor por extenso na linha da opção {chave}.")
        rot = achar("5%") if chave == "unica" else achar("R$", linha=ancora)
        g[f"valor_{chave}"] = _zona(ancora["p"], rot["x1"] + F, abre[-1]["x0"] - F, ancora["base"])
        g[f"extenso_{chave}"] = _zona(ancora["p"], abre[-1]["x1"] + F, fecha[-1]["x0"] - F, ancora["base"])
        if chave == "parcelado":
            g["n_parcelas"] = _zona(ancora["p"], mfim + F, ancora["x0"] - F, ancora["base"])
    g["vencimento_dia"] = run_apos(achar("vencimento", 0))[0]
    # --- data e assinatura
    runs = run_apos(achar("Colombo,"))
    if len(runs) < 3:
        raise ModeloIncompativel(f"Modelo '{nome}': esperava 3 campos (dia, mês, ano) depois de 'Colombo,'.")
    g["data_dia"], g["data_mes"], g["data_ano"] = runs[0], runs[1], runs[2]
    c1 = achar("CONTRATANTE", 1)
    barra = [w for w in direita(c1) if w["t"] == "/"]
    g["assin_contratante"] = apos(barra[0] if barra else c1)
    return g


# --------------------------------------------------------------- escrita
def _largura(txt, tam, fonte=None):
    return pdfmetrics.stringWidth(txt, fonte or FONTE, tam)


def _tamanho_para(txt, largura, tam=None, minimo=None):
    t = tam or config.FONTE_TAMANHO
    minimo = minimo or config.FONTE_MINIMA
    while t > minimo and _largura(txt, t) > largura:
        t -= 0.25
    return t


def preencher(modelo: str, dados: dict, debug: bool = False, pdf_modelo: bytes | None = None):
    """Retorna (bytes_do_pdf, avisos). `dados` no formato do banco.
    `pdf_modelo` permite testar um PDF ainda nao salvo; sem ele usa o do banco."""
    pdf_modelo = pdf_modelo if pdf_modelo is not None else carregar_modelo(modelo)
    g = _geometria(pdf_modelo, modelo)
    _, _, dims = _indexar(pdf_modelo)

    ops = {i: [] for i in range(len(dims))}
    avisos = []

    def txt(campo, valor, z, centro=False):
        valor = (valor or "").strip()
        if campo in config.MAIUSCULAS_NO_PDF:
            valor = valor.upper()
        if debug:
            ops[z["p"]].append(("box", z["x0"], z["base"] - 2.5, z["x1"] - z["x0"], 11.5, campo))
        if not valor:
            return
        livre = z["x1"] - z["x0"]
        t = _tamanho_para(valor, livre)
        w = _largura(valor, t)
        if w > livre + 0.1:
            avisos.append(f"'{campo}' é maior que o espaço do modelo; confira no PDF.")
        x = z["x0"] + ((livre - w) / 2 if centro else 0)
        ops[z["p"]].append(("txt", x, z["base"] + config.DESLOC_Y, valor, t, False))

    def marca(chave):
        p, x, b = g[f"marca_{chave}"]
        t = config.FONTE_TAMANHO - 1.5
        ops[p].append(("txt", x + config.MARCA_DX - _largura("X", t, FONTE_NEGRITO) / 2, b + config.DESLOC_Y, "X", t, True))

    def endereco(valor):
        z1, z2 = g["endereco"]
        valor = (valor or "").strip()
        if "endereco" in config.MAIUSCULAS_NO_PDF:
            valor = valor.upper()
        if debug:
            for z in (z1, z2):
                if z:
                    ops[z["p"]].append(("box", z["x0"], z["base"] - 2.5, z["x1"] - z["x0"], 11.5, "endereco"))
        if not valor:
            return
        l1 = z1["x1"] - z1["x0"]
        if _largura(valor, config.FONTE_TAMANHO) <= l1 or z2 is None:
            t = _tamanho_para(valor, l1)
            if _largura(valor, t) > l1 + 0.1:
                avisos.append("'endereco' é maior que o espaço do modelo; confira no PDF.")
            ops[z1["p"]].append(("txt", z1["x0"], z1["base"] + config.DESLOC_Y, valor, t, False))
            return
        l2 = z2["x1"] - z2["x0"]
        palavras = valor.split()
        tam = config.FONTE_TAMANHO
        while tam >= config.FONTE_MINIMA - 1e-9:
            k = len(palavras)
            while k > 0 and _largura(" ".join(palavras[:k]), tam) > l1:
                k -= 1
            a, b = " ".join(palavras[:k]), " ".join(palavras[k:])
            if k > 0 and _largura(b, tam) <= l2:
                ops[z1["p"]].append(("txt", z1["x0"], z1["base"] + config.DESLOC_Y, a, tam, False))
                if b:
                    ops[z2["p"]].append(("txt", z2["x0"], z2["base"] + config.DESLOC_Y, b, tam, False))
                return
            tam -= 0.25
        avisos.append("'endereco' não cabe nas duas linhas do modelo; encurte o texto.")
        ops[z1["p"]].append(("txt", z1["x0"], z1["base"] + config.DESLOC_Y, valor, config.FONTE_MINIMA, False))

    d = dados
    txt("contratante_nome", d.get("contratante_nome"), g["contratante_nome"])
    txt("contratante_cpf", d.get("contratante_cpf"), g["contratante_cpf"])
    endereco(d.get("endereco"))
    for c in ("bairro", "fone", "celular", "obs", "colegio", "turno", "serie"):
        txt(c, d.get(c), g[c])
    txt("ano_letivo", str(d.get("ano_letivo") or ""), g["ano_letivo"], centro=True)
    for n in (1, 2):
        txt(f"aluno{n}_nome", d.get(f"aluno{n}_nome"), g[f"aluno{n}_nome"])
        br = data_br(d.get(f"aluno{n}_nasc") or "")
        if br:
            for parte, z in zip(br.split("/"), g[f"aluno{n}_nasc"]):
                txt(f"aluno{n}_nasc", parte, z, centro=True)
        elif debug:
            for z in g[f"aluno{n}_nasc"]:
                txt(f"aluno{n}_nasc", "", z)

    valor = int(d.get("valor_centavos") or 0)
    chave = "unica" if d.get("plano") == PLANO_UNICO else "parcelado"
    txt("valor", formatar_valor(valor), g[f"valor_{chave}"], centro=True)
    txt("extenso", extenso_reais(valor) if valor else "", g[f"extenso_{chave}"])
    if chave == "parcelado":
        txt("n_parcelas", str(d.get("n_parcelas") or ""), g["n_parcelas"], centro=True)
    marca(chave)
    if debug:  # mostra tambem as zonas da opcao nao escolhida
        outra = "parcelado" if chave == "unica" else "unica"
        for k in (f"valor_{outra}", f"extenso_{outra}"):
            txt(k, "", g[k])
        if outra == "parcelado":
            txt("n_parcelas", "", g["n_parcelas"])
    txt("vencimento_dia", f"{int(d.get('vencimento_dia') or 0):02d}", g["vencimento_dia"], centro=True)

    iso = d.get("data_assinatura") or ""
    try:
        ano, mes, dia = (int(x) for x in iso.split("-"))
        txt("data_dia", f"{dia:02d}", g["data_dia"], centro=True)
        txt("data_mes", MESES[mes - 1], g["data_mes"], centro=True)
        txt("data_ano", f"{ano % 100:02d}", g["data_ano"], centro=True)
    except (ValueError, IndexError):
        avisos.append("Data de assinatura inválida; o campo ficou em branco.")
    txt("assin_contratante", d.get("contratante_nome"), g["assin_contratante"])

    # ---- sobrepoe em cada pagina
    # clone_from anexa as paginas ao writer; merge_page so e valido assim (pypdf >= 7)
    saida = PdfWriter(clone_from=io.BytesIO(pdf_modelo))
    for i, pagina in enumerate(saida.pages):
        if ops[i]:
            buf = io.BytesIO()
            w, h = dims[i]
            c = canvas.Canvas(buf, pagesize=(w, h))
            for op in ops[i]:
                if op[0] == "txt":
                    _, x, y, s, t, neg = op
                    c.setFillColorRGB(*config.COR_TEXTO)
                    c.setFont(FONTE_NEGRITO if neg else FONTE, t)
                    c.drawString(x, y, s)
                else:
                    _, x, y, bw, bh, nome = op
                    c.setStrokeColorRGB(0.85, 0.1, 0.1)
                    c.setLineWidth(0.4)
                    c.rect(x, y, bw, bh)
                    c.setFillColorRGB(0.85, 0.1, 0.1)
                    c.setFont("Helvetica", 4.5)
                    c.drawString(x, y + bh + 0.8, nome)
            c.save()
            buf.seek(0)
            pagina.merge_page(PdfReader(buf).pages[0])
    saida.add_metadata({"/Title": "Contrato de prestação de serviços de transporte escolar"})
    out = io.BytesIO()
    saida.write(out)
    return out.getvalue(), avisos


def paginas_como_imagens(pdf_bytes: bytes, resolucao: int = 80):
    """Imagens PIL de cada pagina, para pre-visualizar no painel."""
    imgs = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for pg in pdf.pages:
            imgs.append(pg.to_image(resolution=resolucao).original)
    return imgs


def verificar_modelo(modelo: str, pdf_modelo: bytes | None = None) -> None:
    """Levanta ModeloIncompativel/FileNotFoundError se o modelo nao puder ser usado.
    Com `pdf_modelo`, confere esse arquivo (ex.: antes de salvar um envio)."""
    if pdf_modelo is None:
        pdf_modelo = carregar_modelo(modelo)
    elif len(pdf_modelo) > config.MODELO_TAMANHO_MAX:
        raise ModeloIncompativel("O arquivo é grande demais para um contrato (limite de 5 MB).")
    elif not pdf_modelo.lstrip()[:5] == b"%PDF-":
        raise ModeloIncompativel("O arquivo enviado não é um PDF.")
    try:
        _geometria(pdf_modelo, modelo)
    except ModeloIncompativel:
        raise
    except Exception as e:  # PDF corrompido, protegido por senha etc.
        raise ModeloIncompativel(f"Não consegui ler o PDF ({type(e).__name__}).") from e

"""Tabela de controle de pagamentos: regras de cor, estilo na tela e xlsx.

Uma linha por contrato (os irmaos do mesmo contrato aparecem juntos, porque
o contrato tem um unico valor). Cores por mes:
    verde    pago (valor pago >= valor do contrato)
    vermelho mes passado sem pagamento completo
    amarelo  mes atual sem pagamento completo
    branco   meses futuros
Parcela unica: o mes pago fica verde e os demais ficam brancos; enquanto nao
houver pagamento, segue a regra normal (vermelho/amarelo/branco).
"""
from __future__ import annotations

import io
from datetime import date

from util import MESES_ABREV, PLANO_UNICO, formatar_valor

CORES = {"pago": ("#C6EFCE", "#006100"), "atrasado": ("#FFC7CE", "#9C0006"),
         "atual": ("#FFEB9C", "#7F6000"), "futuro": ("#FFFFFF", "#000000"),
         "neutro": ("#FFFFFF", "#000000")}
LEGENDA = "Verde = pago · Vermelho = em atraso · Amarelo = mês atual · Branco = meses futuros"
COLUNAS_FIXAS = ["Criança", "Série", "Valor (R$)"]


def nome_criancas(c: dict) -> str:
    return " / ".join(n for n in (c.get("aluno1_nome"), c.get("aluno2_nome")) if n)


def status_mes(ano: int, mes: int, pago: int, esperado: int, hoje: date,
               quitado_unico: bool = False) -> str:
    if esperado > 0 and pago >= esperado:
        return "pago"
    if quitado_unico:
        return "neutro"
    if (ano, mes) < (hoje.year, hoje.month):
        return "atrasado"
    if (ano, mes) == (hoje.year, hoje.month):
        return "atual"
    return "futuro"


def montar(contratos: list[dict], pagos: dict, ano: int, hoje: date | None = None) -> list[dict]:
    """Uma linha por contrato: id, criancas, serie, esperado, unico, pago[12], status[12]."""
    hoje = hoje or date.today()
    linhas = []
    for c in sorted(contratos, key=lambda c: nome_criancas(c).upper()):
        esperado = int(c.get("valor_centavos") or 0)
        unico = c.get("plano") == PLANO_UNICO
        pago = [int(pagos.get((c["id"], m), 0)) for m in range(1, 13)]
        quitado = unico and esperado > 0 and any(p >= esperado for p in pago)
        status = [status_mes(ano, m, pago[m - 1], esperado, hoje, quitado) for m in range(1, 13)]
        linhas.append({"id": c["id"], "criancas": nome_criancas(c), "serie": c.get("serie") or "",
                       "esperado": esperado, "unico": unico, "pago": pago, "status": status})
    return linhas


def para_dataframe(linhas: list[dict]):
    import pandas as pd
    dados = []
    for l in linhas:
        valor = formatar_valor(l["esperado"]) + (" (única)" if l["unico"] else "")
        dados.append([l["criancas"], l["serie"], valor] +
                     [formatar_valor(p) if p else "" for p in l["pago"]])
    return pd.DataFrame(dados, columns=COLUNAS_FIXAS + MESES_ABREV)


def estilizar(df, linhas: list[dict]):
    """Styler do pandas com a cor de cada mes (para st.dataframe)."""
    import pandas as pd
    css = pd.DataFrame("", index=df.index, columns=df.columns)
    for i, l in enumerate(linhas):
        for m, s in enumerate(l["status"]):
            fundo, texto = CORES[s]
            css.iloc[i, len(COLUNAS_FIXAS) + m] = (
                f"background-color: {fundo}; color: {texto}; text-align: center")
    return df.style.apply(lambda _: css, axis=None)


def para_xlsx(linhas: list[dict], titulo: str = "Pagamentos") -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = titulo[:31]
    ws.append(COLUNAS_FIXAS + MESES_ABREV)
    for cel in ws[1]:
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="1F3A5F")
        cel.alignment = Alignment(horizontal="center", vertical="center")
    for l in linhas:
        ws.append([l["criancas"], l["serie"], l["esperado"] / 100] +
                  [p / 100 if p else None for p in l["pago"]])
        r = ws.max_row
        ws.cell(row=r, column=3).number_format = '"R$" #,##0.00'
        for m, s in enumerate(l["status"]):
            fundo, texto = CORES[s]
            cel = ws.cell(row=r, column=len(COLUNAS_FIXAS) + 1 + m)
            cel.fill = PatternFill("solid", fgColor=fundo.lstrip("#"))
            cel.font = Font(color=texto.lstrip("#"))
            cel.number_format = '#,##0.00'
            cel.alignment = Alignment(horizontal="center")
    ws.append([])
    ws.append([LEGENDA])
    ws.freeze_panes = "D2"
    ws.column_dimensions["A"].width = max([10] + [min(len(l["criancas"]) + 2, 50) for l in linhas])
    ws.column_dimensions["B"].width = 10
    ws.column_dimensions["C"].width = 16
    for i in range(len(COLUNAS_FIXAS) + 1, len(COLUNAS_FIXAS) + 13):
        ws.column_dimensions[get_column_letter(i)].width = 10
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()

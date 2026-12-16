"""Funcoes auxiliares: valor por extenso, CPF, datas e validacao."""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime

MESES = ["JANEIRO", "FEVEREIRO", "MARÇO", "ABRIL", "MAIO", "JUNHO", "JULHO",
         "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO"]

MESES_NOMES = [m.capitalize() for m in MESES]
MESES_ABREV = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]

PLANO_PARCELADO = "parcelado"
PLANO_UNICO = "unica"

_UNID = ["zero", "um", "dois", "três", "quatro", "cinco", "seis", "sete", "oito",
         "nove", "dez", "onze", "doze", "treze", "quatorze", "quinze", "dezesseis",
         "dezessete", "dezoito", "dezenove"]
_DEZ = ["", "", "vinte", "trinta", "quarenta", "cinquenta", "sessenta", "setenta",
        "oitenta", "noventa"]
_CENT = ["", "cento", "duzentos", "trezentos", "quatrocentos", "quinhentos",
         "seiscentos", "setecentos", "oitocentos", "novecentos"]


def _ate_999(n: int) -> str:
    if n == 0:
        return ""
    if n == 100:
        return "cem"
    c, r = divmod(n, 100)
    partes = []
    if c:
        partes.append(_CENT[c])
    if r:
        if r < 20:
            partes.append(_UNID[r])
        else:
            d, u = divmod(r, 10)
            partes.append(_DEZ[d])
            if u:
                partes.append(_UNID[u])
    return " e ".join(partes)


def _inteiro_extenso(n: int) -> str:
    if n == 0:
        return "zero"
    mil, resto = divmod(n, 1000)
    partes = []
    if mil:
        partes.append("mil" if mil == 1 else f"{_ate_999(mil)} mil")
    if resto:
        liga = " e " if (mil and (resto < 100 or resto % 100 == 0)) else " "
        partes.append(liga + _ate_999(resto) if mil else _ate_999(resto))
    return "".join(partes)


def extenso_reais(centavos: int) -> str:
    """345_00 -> 'TREZENTOS E QUARENTA E CINCO REAIS' (ate 999.999,99)."""
    if centavos < 0 or centavos >= 100_000_000:
        raise ValueError("valor fora do intervalo suportado")
    reais, cent = divmod(int(centavos), 100)
    partes = []
    if reais or not cent:
        partes.append(f"{_inteiro_extenso(reais)} {'real' if reais == 1 else 'reais'}")
    if cent:
        partes.append(f"{_inteiro_extenso(cent)} {'centavo' if cent == 1 else 'centavos'}")
    return " e ".join(partes).upper()


def formatar_valor(centavos: int) -> str:
    """34500 -> '345,00'; 123450 -> '1.234,50'."""
    reais, cent = divmod(int(centavos), 100)
    return f"{reais:,}".replace(",", ".") + f",{cent:02d}"


def valor_unica(parcela_centavos: int, n_parcelas: int, desconto_pct: int = 5) -> int:
    """Parcela unica = valor anual (parcela x n) com desconto, arredondada ao centavo."""
    return (int(parcela_centavos) * int(n_parcelas) * (100 - desconto_pct) + 50) // 100


def somente_digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def cpf_valido(s: str) -> bool:
    d = somente_digitos(s)
    if len(d) != 11 or d == d[0] * 11:
        return False
    for n in (9, 10):
        soma = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        dv = (soma * 10 % 11) % 10
        if dv != int(d[n]):
            return False
    return True


def formatar_cpf(s: str) -> str:
    d = somente_digitos(s)
    return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}" if len(d) == 11 else (s or "").strip()


def parse_data_br(s: str) -> date | None:
    try:
        return datetime.strptime((s or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def data_br(iso: str) -> str:
    """'2014-01-06' -> '06/01/2014'; vazio se nao for data valida."""
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return ""


def slug(texto: str, limite: int = 40) -> str:
    s = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s[:limite] or "contrato"


def ano_letivo_padrao(hoje: date | None = None) -> int:
    hoje = hoje or date.today()
    return hoje.year + 1 if hoje.month >= 10 else hoje.year


def _limpa(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip()


def normalizar(raw: dict):
    """Converte o que foi digitado no painel em registro do banco.

    raw usa strings (datas dd/mm/aaaa) e valor em reais (float).
    Retorna (dados, erros, avisos).
    """
    erros, avisos = [], []
    d = {k: _limpa(raw.get(k)) for k in (
        "modelo", "contratante_nome", "contratante_cpf", "endereco", "bairro",
        "cidade", "local_embarque", "fone", "celular", "obs", "ano_letivo", "aluno1_nome", "aluno2_nome",
        "colegio", "turno", "serie")}

    obrig = {"contratante_nome": "nome do responsável", "contratante_cpf": "CPF",
             "endereco": "endereço", "bairro": "bairro", "cidade": "cidade",
             "ano_letivo": "ano letivo",
             "aluno1_nome": "nome do aluno 1", "colegio": "colégio",
             "turno": "turno", "serie": "série"}
    for k, rot in obrig.items():
        if not d[k]:
            erros.append(f"Preencha {'a' if rot in ('cidade', 'série') else 'o'} {rot}.")

    if d["contratante_cpf"]:
        if len(somente_digitos(d["contratante_cpf"])) != 11:
            erros.append("O CPF precisa ter 11 dígitos.")
        else:
            if not cpf_valido(d["contratante_cpf"]):
                avisos.append("O CPF informado não passa na validação dos dígitos verificadores.")
            d["contratante_cpf"] = formatar_cpf(d["contratante_cpf"])

    if not (d["fone"] or d["celular"]):
        erros.append("Informe ao menos um telefone (Fones ou Celular).")

    for n in ("1", "2"):
        nasc = _limpa(raw.get(f"aluno{n}_nasc"))
        dt = parse_data_br(nasc) if nasc else None
        if nasc and not dt:
            erros.append(f"Nascimento do aluno {n}: use dd/mm/aaaa.")
        elif dt and dt > date.today():
            erros.append(f"Nascimento do aluno {n} está no futuro.")
        d[f"aluno{n}_nasc"] = dt.isoformat() if dt else ""
    if not d["aluno1_nasc"] and not any("aluno 1: use" in e for e in erros):
        erros.append("Informe o nascimento do aluno 1.")
    if bool(d["aluno2_nome"]) != bool(d["aluno2_nasc"]) and not any("aluno 2: use" in e for e in erros):
        erros.append("Aluno 2: informe nome e nascimento, ou deixe os dois em branco.")

    plano = raw.get("plano")
    d["plano"] = PLANO_UNICO if plano == PLANO_UNICO else PLANO_PARCELADO
    # valor_centavos e sempre o valor de CADA parcela mensal; a parcela unica
    # (valor anual com desconto) e calculada a partir dele
    centavos = int(round(float(raw.get("valor") or 0) * 100))
    if centavos <= 0:
        erros.append("Informe o valor da parcela.")
    elif centavos >= 100_000_000:
        erros.append("Valor acima do suportado (R$ 999.999,99).")
    d["valor_centavos"] = centavos
    try:
        d["n_parcelas"] = int(raw.get("n_parcelas") or 0)
    except (TypeError, ValueError):
        d["n_parcelas"] = 0
    if not 1 <= d["n_parcelas"] <= 36:
        erros.append("Informe o número de parcelas (de 1 a 36).")
    try:
        d["vencimento_dia"] = int(raw.get("vencimento_dia") or 0)
    except (TypeError, ValueError):
        d["vencimento_dia"] = 0
    if not 1 <= d["vencimento_dia"] <= 31:
        erros.append("O dia de vencimento deve estar entre 1 e 31.")

    ate = _limpa(raw.get("unica_ate")) if d["plano"] == PLANO_UNICO else ""
    dt_ate = parse_data_br(ate) if ate else None
    if ate and not dt_ate:
        erros.append("Parcela única até: use dd/mm/aaaa ou deixe em branco.")
    d["unica_ate"] = dt_ate.isoformat() if dt_ate else ""

    ds = raw.get("data_assinatura")
    if isinstance(ds, datetime):
        ds = ds.date()
    d["data_assinatura"] = ds.isoformat() if isinstance(ds, date) else _limpa(ds)
    if not d["data_assinatura"]:
        erros.append("Informe a data de assinatura.")
    return d, erros, avisos

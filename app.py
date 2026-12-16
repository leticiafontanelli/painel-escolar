"""Painel de contratos de transporte escolar.

Rodar localmente (sem telemetria):
    streamlit run app.py --server.address localhost --browser.gatherUsageStats false
Antes, crie um usuario: python criar_usuario.py NOME (instrucoes em auth.py).
"""
from __future__ import annotations

from datetime import date, datetime

import streamlit as st

import auth
import config
import db
import pagamentos
import pdf_fill
from util import (MESES_NOMES, PLANO_PARCELADO, PLANO_UNICO, ano_letivo_padrao,
                  data_br, formatar_valor, normalizar, slug)

st.set_page_config(page_title="Contratos de transporte escolar", layout="wide")
try:
    db.inicializar()
except Exception:  # sem detalhes na tela: ainda nao ha login
    st.error("Não consegui conectar ao banco de dados. Confira a configuração e tente de novo.")
    st.stop()
USUARIO = auth.exigir_login()  # nada abaixo roda sem login

CHAVES = ["modelo", "contratante_nome", "contratante_cpf", "endereco", "bairro",
          "fone", "celular", "obs", "ano_letivo", "aluno1_nome", "aluno1_nasc",
          "aluno2_nome", "aluno2_nasc", "colegio", "turno", "serie", "plano",
          "n_parcelas", "valor", "vencimento_dia", "data_assinatura"]


def padroes() -> dict:
    return {
        "modelo": config.MOTORISTAS[0], "contratante_nome": "", "contratante_cpf": "",
        "endereco": "", "bairro": "", "fone": "", "celular": "", "obs": "",
        "ano_letivo": str(ano_letivo_padrao()), "aluno1_nome": "", "aluno1_nasc": "",
        "aluno2_nome": "", "aluno2_nasc": "", "colegio": "", "turno": "", "serie": "",
        "plano": PLANO_PARCELADO, "n_parcelas": 12, "valor": 0.0, "vencimento_dia": 5,
        "data_assinatura": date.today(),
    }


def inicializar_estado() -> None:
    for k, v in padroes().items():
        st.session_state.setdefault(k, v)
    st.session_state.setdefault("pagina", "Novo contrato")
    st.session_state.setdefault("editando_id", None)
    st.session_state.setdefault("modelo_up_n", 0)


def limpar() -> None:
    for k, v in padroes().items():
        st.session_state[k] = v
    st.session_state["editando_id"] = None
    st.session_state.pop("resultado", None)


def carregar_para_edicao(id_: int) -> None:
    r = db.obter(id_)
    if not r:
        return
    ss = st.session_state
    for k in ("contratante_nome", "contratante_cpf", "endereco", "bairro", "fone",
              "celular", "obs", "ano_letivo", "aluno1_nome", "aluno2_nome",
              "colegio", "turno", "serie"):
        ss[k] = r.get(k) or ""
    ss["modelo"] = r["modelo"] if r["modelo"] in config.MOTORISTAS else config.MOTORISTAS[0]
    ss["aluno1_nasc"] = data_br(r.get("aluno1_nasc"))
    ss["aluno2_nasc"] = data_br(r.get("aluno2_nasc"))
    ss["plano"] = r["plano"] or PLANO_PARCELADO
    ss["n_parcelas"] = int(r["n_parcelas"] or 12)
    ss["valor"] = (r["valor_centavos"] or 0) / 100
    ss["vencimento_dia"] = int(r["vencimento_dia"] or 5)
    try:
        ss["data_assinatura"] = date.fromisoformat(r["data_assinatura"])
    except (TypeError, ValueError):
        ss["data_assinatura"] = date.today()
    ss["editando_id"] = id_
    ss["pagina"] = "Novo contrato"
    ss.pop("resultado", None)


def nome_arquivo(id_: int, nome: str) -> str:
    return f"contrato_{id_}_{slug(nome)}.pdf"


def estreito(px: int = 900) -> None:
    """Limita a largura do conteudo (formularios); as tabelas usam a tela toda."""
    st.markdown(f"<style>.block-container, [data-testid='stMainBlockContainer'] "
                f"{{max-width: {px}px;}}</style>", unsafe_allow_html=True)


def tabela(dados, n_linhas: int) -> None:
    """Tabela em largura total e com altura para mostrar as linhas sem rolagem (ate 18)."""
    altura = 40 + 36 * min(max(n_linhas, 1), 18)
    try:
        st.dataframe(dados, hide_index=True, width="stretch", height=altura)
    except Exception:  # versoes antigas do Streamlit
        st.dataframe(dados, hide_index=True, use_container_width=True, height=altura)


def mostrar_pdf(res: dict) -> None:
    for a in res.get("avisos", []):
        st.warning(a)
    st.download_button("Baixar PDF", res["pdf"], file_name=res["nome"],
                       mime="application/pdf", type="primary", key=f"dl_{res['nome']}")
    with st.expander("Pré-visualizar", expanded=True):
        for img in pdf_fill.paginas_como_imagens(res["pdf"]):
            st.image(img, width=700)


def checar_modelo(modelo: str) -> None:
    try:
        pdf_fill.verificar_modelo(modelo)
    except (FileNotFoundError, pdf_fill.ModeloIncompativel) as e:
        st.error(str(e))
        st.stop()


# ------------------------------------------------------------------ páginas
def pagina_novo() -> None:
    ss = st.session_state
    estreito()
    st.title("Novo contrato" if not ss["editando_id"] else f"Editando contrato #{ss['editando_id']}")
    st.radio("Motorista", list(config.MOTORISTAS), key="modelo", horizontal=True,
             help="Define qual PDF modelo é usado (nome e CNPJ já estão no modelo).")
    checar_modelo(ss["modelo"])

    st.subheader("Responsável")
    st.text_input("Nome do responsável", key="contratante_nome")
    c1, c2 = st.columns(2)
    c1.text_input("CPF", key="contratante_cpf")
    c2.text_input("Bairro", key="bairro")
    st.text_input("Endereço (rua, número e complemento)", key="endereco")
    c1, c2 = st.columns(2)
    c1.text_input("Fones", key="fone", help="Ex.: 41 98416-6597 (PAI)")
    c2.text_input("Celular", key="celular", help="Ex.: 41 99267-5899 (ADRIANO)")
    st.text_input("Observação", key="obs")

    st.subheader("Aluno(s)")
    st.text_input("Ano letivo", key="ano_letivo")
    c1, c2 = st.columns([3, 1])
    c1.text_input("Nome do aluno 1", key="aluno1_nome")
    c2.text_input("Nascimento", key="aluno1_nasc", placeholder="dd/mm/aaaa")
    c1, c2 = st.columns([3, 1])
    c1.text_input("Nome do aluno 2 (opcional)", key="aluno2_nome")
    c2.text_input("Nascimento ", key="aluno2_nasc", placeholder="dd/mm/aaaa")
    c1, c2, c3 = st.columns([2, 1, 1])
    c1.text_input("Colégio", key="colegio")
    c2.text_input("Turno", key="turno", help="Ex.: MANHÃ (VOLTA)")
    c3.text_input("Série", key="serie")

    st.subheader("Pagamento")
    st.radio("Plano", [PLANO_PARCELADO, PLANO_UNICO], key="plano", horizontal=True,
             format_func=lambda x: "Parcelado" if x == PLANO_PARCELADO else "Parcela única (5% de desconto)")
    unico = ss["plano"] == PLANO_UNICO
    c1, c2, c3 = st.columns(3)
    c1.number_input("Número de parcelas", min_value=1, max_value=36, step=1,
                    key="n_parcelas", disabled=unico)
    c2.number_input("Valor da parcela única (R$)" if unico else "Valor da parcela (R$)",
                    min_value=0.0, step=5.0, format="%.2f", key="valor")
    c3.number_input("Vencimento (dia do mês)", min_value=1, max_value=31, step=1,
                    key="vencimento_dia")
    if not unico and ss["valor"] > 0:
        total = round(ss["valor"] * 100) * int(ss["n_parcelas"])
        st.caption(f"Total anual: R$ {formatar_valor(total)}")
    st.date_input("Data de assinatura", key="data_assinatura", format="DD/MM/YYYY")

    b1, b2, _ = st.columns([2, 2, 3])
    salvar = b1.button("Salvar e gerar PDF", type="primary")
    b2.button("Novo (limpar)", on_click=limpar)

    if salvar:
        dados, erros, avisos = normalizar({k: ss[k] for k in CHAVES})
        for e in erros:
            st.error(e)
        if not erros:
            try:
                pdf, av = pdf_fill.preencher(dados["modelo"], dados)
            except (FileNotFoundError, pdf_fill.ModeloIncompativel) as e:
                st.error(str(e))
                return
            if ss["editando_id"]:
                db.atualizar(ss["editando_id"], dados)
            else:
                ss["editando_id"] = db.inserir(dados)
            planilha_ok = db.atualizar_planilha()
            ss["resultado"] = {"nome": nome_arquivo(ss["editando_id"], dados["contratante_nome"]),
                               "pdf": pdf, "avisos": avisos + av, "id": ss["editando_id"],
                               "planilha_ok": planilha_ok}
            st.rerun()

    res = ss.get("resultado")
    if res:
        st.success(f"Contrato #{res['id']} salvo. Os próximos salvamentos atualizam este registro; "
                   "use “Novo (limpar)” para cadastrar outro.")
        if not res["planilha_ok"]:
            st.warning("Salvo no banco, mas a planilha está aberta no Excel e não foi atualizada. "
                       "Feche-a e salve de novo, ou baixe a planilha na aba Consulta.")
        mostrar_pdf(res)


def pagina_consulta() -> None:
    ss = st.session_state
    st.title("Consulta")
    c1, c2 = st.columns([3, 2])
    busca = c1.text_input("Buscar", placeholder="nome, CPF, aluno, colégio ou bairro")
    motorista = c2.radio("Motorista", ["Todos", *config.MOTORISTAS], horizontal=True, key="filtro_motorista")
    regs = db.listar(busca, None if motorista == "Todos" else motorista)
    regs.sort(key=lambda r: r["aluno1_nome"])
    st.caption(f"{len(regs)} contrato(s).")
    if not regs:
        return
    linhas_tabela = [{"ID": r["id"], "Responsável": r["contratante_nome"],
               "Aluno(s)": f"{r['aluno1_nome']} & {r['aluno2_nome']}" if r.get("aluno2_nome") else r["aluno1_nome"],
                "Colégio": r["colegio"], "Turno": r["turno"], "Série": r["serie"],
                "Endereço": r["endereco"] + " - " + r["bairro"],
                 "Telefones": " / ".join(x for x in (r["fone"], r["celular"]) if x),
                "Criado em": r["criado_em"][:10]} for r in regs]
    tabela(linhas_tabela, len(linhas_tabela))
    st.download_button("Baixar planilha (.xlsx)", db.planilha_bytes(regs),
                       file_name="alunos.xlsx" if motorista == "Todos" else f"alunos_{motorista}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    st.divider()
    por_id = {r["id"]: r for r in regs}
    id_ = st.selectbox("Contrato", list(por_id), format_func=lambda i: (
        f"#{i} · {por_id[i]['contratante_nome']} · {por_id[i]['aluno1_nome']}"))
    r = por_id[id_]
    c1, c2, c3 = st.columns(3)
    if c1.button("Gerar PDF"):
        try:
            pdf, av = pdf_fill.preencher(r["modelo"], r)
            ss["pdf_consulta"] = {"nome": nome_arquivo(id_, r["contratante_nome"]), "pdf": pdf,
                                  "avisos": av, "id": id_}
        except (FileNotFoundError, pdf_fill.ModeloIncompativel) as e:
            st.error(str(e))
    c2.button("Editar", on_click=carregar_para_edicao, args=(id_,))
    with c3:
        confirma = st.checkbox("Confirmo excluir", help="Apaga também os pagamentos deste contrato.")
        if st.button("Excluir", disabled=not confirma):
            db.excluir(id_)
            db.atualizar_planilha()
            ss.pop("pdf_consulta", None)
            st.rerun()
    pc = ss.get("pdf_consulta")
    if pc and pc["id"] == id_:
        mostrar_pdf(pc)


def registrar_baixa() -> None:
    ss = st.session_state
    id_, ano, meses = ss.get("pg_contrato"), ss.get("pg_ano"), sorted(ss.get("pg_meses") or [])
    valor = ss.get(f"pg_valor_{id_}") or 0
    if not id_ or not meses or round(valor * 100) <= 0:
        ss["pg_msg"] = ("erro", "Escolha a criança, ao menos um mês e informe o valor pago.")
        return
    db.registrar_pagamentos(id_, ano, meses, round(valor * 100))
    nomes = ", ".join(MESES_NOMES[m - 1] for m in meses)
    ss["pg_msg"] = ("ok", f"Baixa registrada: {nomes}/{ano}, R$ {formatar_valor(round(valor * 100))} por mês.")
    ss["pg_meses"] = []


def desfazer_baixa() -> None:
    ss = st.session_state
    id_, ano, meses = ss.get("pg_contrato"), ss.get("pg_ano"), sorted(ss.get("pg_meses") or [])
    if not id_ or not meses:
        ss["pg_msg"] = ("erro", "Escolha a criança e os meses cuja baixa será desfeita.")
        return
    n = db.desfazer_pagamentos(id_, ano, meses)
    ss["pg_msg"] = ("ok", f"{n} baixa(s) desfeita(s).")
    ss["pg_meses"] = []


def pagina_pagamentos() -> None:
    ss = st.session_state
    st.title("Controle de pagamentos")
    anos = sorted(set(db.anos_letivos()) | {ano_letivo_padrao()}, reverse=True)
    c1, c2 = st.columns([2, 1])
    motorista = c1.radio("Motorista", list(config.MOTORISTAS), horizontal=True, key="pg_motorista")
    ano = c2.selectbox("Ano letivo", anos, key="pg_ano",
                       index=anos.index(ano_letivo_padrao()))
    contratos = [c for c in db.listar(motorista=motorista) if str(c["ano_letivo"]) == str(ano)]
    if not contratos:
        st.info(f"Nenhum contrato de {motorista} com ano letivo {ano}.")
        return

    pagos = db.pagamentos_do_ano(ano, [c["id"] for c in contratos])
    linhas = pagamentos.montar(contratos, pagos, ano, date.today())
    df = pagamentos.para_dataframe(linhas)

    st.subheader("Dar baixa")
    por_id = {c["id"]: c for c in contratos}
    ids = [l["id"] for l in linhas]
    c1, c2, c3 = st.columns([3, 3, 2])
    id_ = c1.selectbox("Criança (selecione ou digite para buscar)", ids, key="pg_contrato",
                       format_func=lambda i: f"{pagamentos.nome_criancas(por_id[i])} · {por_id[i]['serie']}")
    c2.multiselect("Mês(es)", list(range(1, 13)), key="pg_meses",
                   format_func=lambda m: MESES_NOMES[m - 1])
    padrao = (por_id[id_].get("valor_centavos") or 0) / 100
    c3.number_input("Valor pago por mês (R$)", min_value=0.0, step=5.0, format="%.2f",
                    value=float(padrao), key=f"pg_valor_{id_}",
                    help="Substitui o valor anterior do mês. Para pagamento parcial, informe o total pago no mês.")
    b1, b2, _ = st.columns([1, 1, 4])
    b1.button("Registrar pagamento", type="primary", on_click=registrar_baixa)
    b2.button("Desfazer baixa", on_click=desfazer_baixa)
    msg = ss.pop("pg_msg", None)
    if msg:
        (st.success if msg[0] == "ok" else st.error)(msg[1])

    st.divider()
    st.subheader(f"Pagamentos de {motorista} em {ano}")
    tabela(pagamentos.estilizar(df, linhas), len(df))
    st.caption(pagamentos.LEGENDA + ". Valores nos meses = quanto foi pago.")
    st.download_button("Baixar tabela (.xlsx)", pagamentos.para_xlsx(linhas, f"{motorista} {ano}"),
                       file_name=f"pagamentos_{motorista}_{ano}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def pagina_teste() -> None:
    estreito()
    st.title("Teste de posicionamento")
    st.caption("Preenche o modelo com dados fictícios e mostra as caixas de cada campo, "
               "para conferir o alinhamento depois de alterar um PDF modelo.")
    modelo = st.radio("Modelo", list(config.MOTORISTAS), horizontal=True, key="modelo_teste")
    caixas = st.checkbox("Mostrar caixas dos campos", value=True)
    plano = st.radio("Plano", [PLANO_PARCELADO, PLANO_UNICO], horizontal=True, key="plano_teste",
                     format_func=lambda x: "Parcelado" if x == PLANO_PARCELADO else "Parcela única")
    checar_modelo(modelo)
    amostra = amostra_contrato(modelo, plano)
    try:
        pdf, av = pdf_fill.preencher(modelo, amostra, debug=caixas)
    except (FileNotFoundError, pdf_fill.ModeloIncompativel) as e:
        st.error(str(e))
        return
    mostrar_pdf({"pdf": pdf, "avisos": av, "nome": f"teste_{modelo}.pdf"})


def amostra_contrato(modelo: str, plano: str) -> dict:
    return {
        "modelo": modelo, "contratante_nome": "Maria Aparecida de Souza Oliveira",
        "contratante_cpf": "529.982.247-25",
        "endereco": "Rua Pintor Ricardo Krieger, 100, Sobrado 106", "bairro": "Atuba",
        "fone": "41 98416-6597 (PAI)", "celular": "41 99267-5899 (MÃE)", "obs": "Teste de posicionamento",
        "ano_letivo": str(ano_letivo_padrao()), "aluno1_nome": "João Pedro de Souza Oliveira",
        "aluno1_nasc": "2014-01-06", "aluno2_nome": "Ana Clara de Souza Oliveira",
        "aluno2_nasc": "2016-05-30", "colegio": "Colégio Teste", "turno": "MANHÃ (VOLTA)",
        "serie": "8º", "plano": plano, "n_parcelas": 12, "valor_centavos": 34500 if plano == PLANO_PARCELADO else 393300,
        "vencimento_dia": 5, "data_assinatura": date.today().isoformat(),
    }


def pagina_modelos() -> None:
    ss = st.session_state
    estreito()
    st.title("Modelos de contrato")
    st.caption("Cada motorista tem o seu PDF modelo, guardado no banco. Um arquivo novo é conferido "
               "antes de salvar. Trocar o modelo não altera contratos nem pagamentos já cadastrados.")
    msg = ss.pop("modelo_msg", None)
    if msg:
        st.success(msg)
    motorista = st.radio("Motorista", list(config.MOTORISTAS), horizontal=True, key="modelo_up")
    versoes = db.versoes_modelo(motorista)
    if versoes:
        v = versoes[0]
        st.info(f"Modelo atual: {v['arquivo_nome'] or 'sem nome'} · enviado em "
                f"{datetime.fromisoformat(v['criado_em']).strftime('%d/%m/%Y %H:%M')} · "
                f"{v['tamanho'] / 1024:.0f} KB")
    else:
        st.warning(f"Ainda não há modelo para {motorista}.")

    arq = st.file_uploader("Enviar novo modelo (PDF)", type=["pdf"],
                           key=f"modelo_arq_{motorista}_{ss['modelo_up_n']}")
    if arq is not None:
        pdf = arq.getvalue()
        try:
            pdf_fill.verificar_modelo(motorista, pdf)
            amostra = amostra_contrato(motorista, PLANO_PARCELADO)
            previa, av = pdf_fill.preencher(motorista, amostra, debug=True, pdf_modelo=pdf)
        except pdf_fill.ModeloIncompativel as e:
            st.error(f"Este PDF não pode ser usado: {e}")
        else:
            st.success("PDF compatível. A prévia abaixo usa dados fictícios, com as caixas dos campos.")
            for a in av:
                st.warning(a)
            with st.expander("Pré-visualizar", expanded=True):
                for img in pdf_fill.paginas_como_imagens(previa):
                    st.image(img, width=700)
            if st.button(f"Salvar como modelo de {motorista}", type="primary"):
                gravou = db.salvar_modelo(motorista, pdf, arq.name)
                ss["modelo_up_n"] += 1
                ss["modelo_msg"] = (f"Modelo de {motorista} atualizado." if gravou
                                    else "Este PDF já é o modelo atual; nada mudou.")
                st.rerun()

    if len(versoes) > 1:
        st.subheader("Versões anteriores")
        st.caption(f"Ficam guardadas as últimas {db.MAX_VERSOES_MODELO} versões de cada motorista.")
        tabela([{"Versão": v["id"], "Arquivo": v["arquivo_nome"] or "",
                 "Enviado em": datetime.fromisoformat(v["criado_em"]).strftime("%d/%m/%Y %H:%M"),
                 "Tamanho (KB)": round(v["tamanho"] / 1024)} for v in versoes], len(versoes))
        antigas = [v["id"] for v in versoes[1:]]
        escolhida = st.selectbox("Versão", antigas, key=f"modelo_ver_{motorista}")
        c1, c2, _ = st.columns([1, 1, 3])
        c1.download_button("Baixar esta versão", db.obter_modelo(motorista, escolhida) or b"",
                           file_name=f"modelo_{slug(motorista)}_v{escolhida}.pdf",
                           mime="application/pdf")
        if c2.button("Restaurar esta versão"):
            nome = next(v["arquivo_nome"] for v in versoes if v["id"] == escolhida)
            db.salvar_modelo(motorista, db.obter_modelo(motorista, escolhida), nome)
            ss["modelo_msg"] = f"Versão {escolhida} restaurada como modelo de {motorista}."
            st.rerun()


# --------------------------------------------------------------------- main
inicializar_estado()
with st.sidebar:
    st.radio("Menu", ["Novo contrato", "Consulta", "Pagamentos", "Modelos", "Teste de posicionamento"], key="pagina")
    st.caption(f"Usuário: {USUARIO}")
    st.button("Sair", on_click=auth.sair)
    if st.session_state["editando_id"]:
        st.info(f"Editando contrato #{st.session_state['editando_id']}")

{"Novo contrato": pagina_novo, "Consulta": pagina_consulta, "Pagamentos": pagina_pagamentos,
 "Modelos": pagina_modelos, "Teste de posicionamento": pagina_teste}[st.session_state["pagina"]]()

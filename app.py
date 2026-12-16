"""Painel de contratos de transporte escolar.

Rodar localmente (sem telemetria):
    streamlit run app.py --server.address localhost --browser.gatherUsageStats false
Antes, crie um usuario: python criar_usuario.py NOME (instrucoes em auth.py).
"""
from __future__ import annotations

from datetime import date

import streamlit as st

import auth
import config
import db
import pagamentos
import contrato_pdf
from util import (MESES_NOMES, PLANO_PARCELADO, PLANO_UNICO, ano_letivo_padrao,
                  data_br, formatar_valor, normalizar, slug, valor_unica)

st.set_page_config(page_title="Contratos de transporte escolar", layout="wide")
try:
    db.inicializar()
except Exception:  # sem detalhes na tela: ainda nao ha login
    st.error("Não consegui conectar ao banco de dados. Confira a configuração e tente de novo.")
    st.stop()
USUARIO = auth.exigir_login()  # nada abaixo roda sem login

CHAVES = ["modelo", "contratante_nome", "contratante_cpf", "endereco", "bairro",
          "cidade", "local_embarque", "fone", "celular", "obs", "ano_letivo", "aluno1_nome", "aluno1_nasc",
          "aluno2_nome", "aluno2_nasc", "colegio", "turno", "serie", "plano",
          "n_parcelas", "valor", "vencimento_dia", "unica_ate", "data_assinatura"]


def padroes() -> dict:
    return {
        "modelo": config.MOTORISTAS[0], "contratante_nome": "", "contratante_cpf": "",
        "endereco": "", "bairro": "", "cidade": config.CIDADE_PADRAO, "local_embarque": "",
        "unica_ate": "", "fone": "", "celular": "", "obs": "",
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
    for k in ("contratante_nome", "contratante_cpf", "endereco", "bairro", "cidade", "local_embarque",
              "fone", "celular", "obs", "ano_letivo", "aluno1_nome", "aluno2_nome",
              "colegio", "turno", "serie"):
        ss[k] = r.get(k) or ""
    ss["modelo"] = r["modelo"] if r["modelo"] in config.MOTORISTAS else config.MOTORISTAS[0]
    ss["aluno1_nasc"] = data_br(r.get("aluno1_nasc"))
    ss["aluno2_nasc"] = data_br(r.get("aluno2_nasc"))
    ss["plano"] = r["plano"] or PLANO_PARCELADO
    ss["n_parcelas"] = int(r["n_parcelas"] or 12)
    ss["valor"] = (r["valor_centavos"] or 0) / 100
    ss["vencimento_dia"] = int(r["vencimento_dia"] or 5)
    ss["unica_ate"] = data_br(r.get("unica_ate"))
    ss["cidade"] = r.get("cidade") or config.CIDADE_PADRAO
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
        for img in contrato_pdf.paginas_como_imagens(res["pdf"]):
            st.image(img, width=700)


def gerar_contrato(dados: dict) -> tuple[bytes, list[str]]:
    return contrato_pdf.gerar(dados, db.obter_motorista(dados["modelo"]))


# ------------------------------------------------------------------ páginas
def pagina_novo() -> None:
    ss = st.session_state
    estreito()
    st.title("Novo contrato" if not ss["editando_id"] else f"Editando contrato #{ss['editando_id']}")
    st.radio("Motorista", list(config.MOTORISTAS), key="modelo", horizontal=True,
             help="Nome, CNPJ, telefone e PIX do motorista vêm do cadastro (página Motoristas).")

    st.subheader("Responsável")
    st.text_input("Nome do responsável", key="contratante_nome")
    st.text_input("CPF", key="contratante_cpf")
    st.text_input("Endereço (rua, número e complemento)", key="endereco",
                  help="O contrato escreve “Rua” antes, a menos que você digite Av., Travessa etc.")
    c1, c2 = st.columns(2)
    c1.text_input("Bairro", key="bairro")
    c2.text_input("Cidade", key="cidade")
    st.text_input("Local de embarque (opcional)", key="local_embarque",
                  help="Se ficar em branco, o contrato usa o endereço e o bairro acima.")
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
    c1.number_input("Número de parcelas", min_value=1, max_value=36, step=1, key="n_parcelas")
    c2.number_input("Valor de cada parcela mensal (R$)", min_value=0.0, step=5.0,
                    format="%.2f", key="valor")
    c3.number_input("Vencimento (dia do mês)", min_value=1, max_value=31, step=1,
                    key="vencimento_dia")
    parcela = round(ss["valor"] * 100)
    if parcela > 0:
        n = int(ss["n_parcelas"])
        st.caption(f"Total anual: R$ {formatar_valor(parcela * n)} · parcela única com "
                   f"{config.DESCONTO_UNICA_PERCENTUAL}% de desconto: "
                   f"R$ {formatar_valor(valor_unica(parcela, n, config.DESCONTO_UNICA_PERCENTUAL))}")
    if unico:
        st.text_input("Parcela única paga até (opcional)", key="unica_ate", placeholder="dd/mm/aaaa")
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
                pdf, av = gerar_contrato(dados)
            except contrato_pdf.ErroModelo as e:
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
            pdf, av = gerar_contrato(r)
            ss["pdf_consulta"] = {"nome": nome_arquivo(id_, r["contratante_nome"]), "pdf": pdf,
                                  "avisos": av, "id": id_}
        except contrato_pdf.ErroModelo as e:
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


def amostra_contrato(modelo: str, plano: str) -> dict:
    return {
        "modelo": modelo, "contratante_nome": "Maria Aparecida de Souza Oliveira",
        "contratante_cpf": "529.982.247-25", "endereco": "Pintor Ricardo Krieger, 100, Sobrado 106",
        "bairro": "Atuba", "cidade": config.CIDADE_PADRAO, "fone": "41 98416-6597 (PAI)",
        "celular": "41 99267-5899 (MÃE)", "obs": "Exemplo de observação.",
        "ano_letivo": str(ano_letivo_padrao()), "aluno1_nome": "João Pedro de Souza Oliveira",
        "aluno1_nasc": "2014-01-06", "aluno2_nome": "Ana Clara de Souza Oliveira",
        "aluno2_nasc": "2016-05-30", "colegio": "Colégio Exemplo", "turno": "MANHÃ (VOLTA)",
        "serie": "8º", "plano": plano, "n_parcelas": 12, "valor_centavos": 34500,
        "vencimento_dia": 5, "unica_ate": date.today().isoformat(),
        "data_assinatura": date.today().isoformat(),
    }


def pagina_motoristas() -> None:
    ss = st.session_state
    estreito()
    st.title("Motoristas")
    st.caption("Estes dados entram no contrato no lugar do nome, CNPJ, telefone e PIX do CONTRATADO. "
               "O texto do contrato fica no arquivo contrato_modelo.txt.")
    msg = ss.pop("mot_msg", None)
    if msg:
        st.success(msg)
    motorista = st.radio("Motorista", list(config.MOTORISTAS), horizontal=True, key="mot_sel")
    atual = db.obter_motorista(motorista)
    with st.form(f"form_mot_{motorista}"):
        nome = st.text_input("Nome completo (como no contrato)", value=atual["nome"])
        cnpj = st.text_input("CNPJ", value=atual["cnpj"])
        fone = st.text_input("Telefone (sem o DDD 41, que já está no texto)", value=atual["telefone"])
        pix = st.text_input("Chave PIX", value=atual["pix_chave"])
        titular = st.text_input("PIX em nome de", value=atual["pix_titular"])
        if st.form_submit_button("Salvar", type="primary"):
            db.salvar_motorista(motorista, {"nome": nome, "cnpj": cnpj, "telefone": fone,
                                            "pix_chave": pix, "pix_titular": titular})
            ss["mot_msg"] = f"Dados de {motorista} salvos."
            st.rerun()

    st.subheader("Exemplo")
    plano = st.radio("Plano do exemplo", [PLANO_PARCELADO, PLANO_UNICO], horizontal=True,
                     key="plano_exemplo",
                     format_func=lambda x: "Parcelado" if x == PLANO_PARCELADO else "Parcela única")
    try:
        pdf, av = gerar_contrato(amostra_contrato(motorista, plano))
    except contrato_pdf.ErroModelo as e:
        st.error(str(e))
        return
    mostrar_pdf({"pdf": pdf, "avisos": av, "nome": f"exemplo_{slug(motorista)}.pdf"})
    em_branco, _ = contrato_pdf.gerar({}, {}, em_branco=True)
    st.download_button("Baixar contrato em branco (para preencher à mão)", em_branco,
                       file_name="contrato_em_branco.pdf", mime="application/pdf")


# --------------------------------------------------------------------- main
inicializar_estado()
with st.sidebar:
    st.radio("Menu", ["Novo contrato", "Consulta", "Pagamentos", "Motoristas"], key="pagina")
    st.caption(f"Usuário: {USUARIO}")
    st.button("Sair", on_click=auth.sair)
    if st.session_state["editando_id"]:
        st.info(f"Editando contrato #{st.session_state['editando_id']}")

{"Novo contrato": pagina_novo, "Consulta": pagina_consulta, "Pagamentos": pagina_pagamentos,
 "Motoristas": pagina_motoristas}[st.session_state["pagina"]]()

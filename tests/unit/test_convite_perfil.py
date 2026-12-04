import re
from io import BytesIO

import pytest

from tests.unit.test_admin import _login
from tests.unit.test_convite_admin import CONVITE
from tests.unit.test_convite_publico import ACEITE
from tests.unit.test_lote import xlsx

LOTE = [("Ana Beatriz Costa", 52998224725.0, "ana@exemplo.org", "(11) 91234-5678"),
        ("Bruno Dias Melo", "111.444.777-35", "bruno@exemplo.org", "")]


def _perfis_de_cada(amb):
    with amb.banco._con() as con:
        return [r["perfil"] for r in con.execute("SELECT perfil FROM solicitacoes ORDER BY id")]


def _lote(amb, **extra):
    r = amb.client.post("/admin/convidar/lote", data={"planilha": (BytesIO(xlsx(
        ("Nome", "CPF", "E-mail", "Telefone"), *LOTE)), "p.xlsx")}, content_type="multipart/form-data")
    return amb.client.post(r.headers["Location"], data={
        "enviar_0": "sim", "enviar_1": "sim", "uid_0": "anacosta", "uid_1": "brunomelo",
        "organizacao": "CLIENTE-A", **extra})


def _convidar_email(amb, **extra):
    return amb.client.post("/admin/convidar-por-email", data={
        "acao": "enviar", "email": "a@x.org", "organizacao": "CLIENTE-A", **extra})


PAGINAS = ["/admin/convidar", "/admin/convidar-por-email"]


def _com_cliente_e_admin(amb):
    amb.dir.contas["existente"] = dict(uid="existente", cn="E", mail="e@y", ou="CLIENTE-A", cpf="9", telefone="",
                                       senha=None)
    _login(amb)
    return amb


@pytest.fixture
def adm(amb):
    return _com_cliente_e_admin(amb)


@pytest.fixture
def adm_perfis(amb_perfis):
    return _com_cliente_e_admin(amb_perfis)


@pytest.fixture
def adm_um_perfil(amb_um_perfil):
    return _com_cliente_e_admin(amb_um_perfil)


def _previa_lote(amb):
    r = amb.client.post("/admin/convidar/lote", data={"planilha": (BytesIO(xlsx(
        ("Nome", "CPF", "E-mail", "Telefone"), *LOTE)), "p.xlsx")}, content_type="multipart/form-data")
    return amb.client.get(r.headers["Location"]).text


# --- sem perfis: igual a hoje


@pytest.mark.parametrize("caminho", PAGINAS)
def test_sem_perfis_formularios_nao_mostram_perfil(adm, caminho):
    assert 'name="perfil"' not in adm.client.get(caminho).text


def test_sem_perfis_previa_do_lote_nao_mostra_perfil(adm):
    assert 'name="perfil"' not in _previa_lote(adm)


def test_sem_perfis_convites_ignoram_o_campo_e_nao_gravam_perfil(adm):
    assert adm.client.post("/admin/convidar", data={**CONVITE, "perfil": "equipe"}).status_code == 302
    assert _convidar_email(adm, perfil="equipe").status_code == 302
    assert _lote(adm, perfil="equipe").status_code == 200
    assert _perfis_de_cada(adm) == [None] * 4


def test_sem_perfis_aceite_cria_conta_sem_perfil(adm):
    adm.client.post("/admin/convidar", data=CONVITE)
    link = adm.correio.caminho_do_link()
    adm.client.post("/admin/sair")
    assert adm.client.post(link, data=ACEITE).status_code == 302
    assert adm.dir.contas["joanalima"]["perfil"] is None


# --- com perfis


@pytest.mark.parametrize("caminho", PAGINAS)
def test_com_perfis_formularios_mostram_o_seletor(adm_perfis, caminho):
    html = adm_perfis.client.get(caminho).text
    assert 'name="perfil"' in html and 'value="equipe"' in html and "Cliente</option>" in html


def test_com_perfis_previa_do_lote_mostra_o_seletor(adm_perfis):
    html = _previa_lote(adm_perfis)
    assert 'name="perfil"' in html and 'value="cliente"' in html


def test_um_perfil_o_admin_continua_escolhendo(adm_um_perfil):
    assert 'name="perfil"' in adm_um_perfil.client.get("/admin/convidar").text


@pytest.mark.parametrize("perfil", [None, "", "inexistente"])
def test_com_perfis_sem_perfil_valido_nao_cria_convite(adm_perfis, perfil):
    extra = {} if perfil is None else {"perfil": perfil}
    r = adm_perfis.client.post("/admin/convidar", data={**CONVITE, **extra})
    assert r.status_code == 400 and "Escolha um perfil válido." in r.text
    r = _convidar_email(adm_perfis, **extra)
    assert r.status_code == 400 and "Escolha um perfil válido." in r.text
    r = _lote(adm_perfis, **extra)
    assert r.status_code == 400 and "Escolha um perfil válido." in r.text
    assert _perfis_de_cada(adm_perfis) == []


def test_convite_individual_grava_o_perfil(adm_perfis):
    assert adm_perfis.client.post("/admin/convidar", data={**CONVITE, "perfil": "cliente"}).status_code == 302
    assert _perfis_de_cada(adm_perfis) == ["cliente"]


def test_convite_por_email_grava_o_perfil(adm_perfis):
    assert _convidar_email(adm_perfis, perfil="equipe").status_code == 302
    assert _perfis_de_cada(adm_perfis) == ["equipe"]


def test_lote_grava_o_mesmo_perfil_em_todos_os_convites(adm_perfis):
    assert _lote(adm_perfis, perfil="cliente").status_code == 200
    assert _perfis_de_cada(adm_perfis) == ["cliente", "cliente"]


# --- aceite


def _convidar_e_sair(amb, **extra):
    amb.client.post("/admin/convidar", data={**CONVITE, **extra})
    link = amb.correio.caminho_do_link()
    amb.client.post("/admin/sair")
    return link


def test_aceite_sem_mudancas_cria_conta_com_o_perfil_do_convite(adm_perfis):
    link = _convidar_e_sair(adm_perfis, perfil="equipe")
    assert adm_perfis.client.post(link, data=ACEITE).status_code == 302
    assert adm_perfis.dir.contas["joanalima"]["perfil"] == "equipe"


def test_aceite_com_perfil_que_saiu_da_config_vai_para_aprovacao(adm_perfis):
    link = _convidar_e_sair(adm_perfis, perfil="equipe")
    adm_perfis.banco.atualizar(1, perfil="antigo")
    r = adm_perfis.client.post(link, data=ACEITE)
    assert r.status_code == 200 and "joanalima" not in adm_perfis.dir.contas
    sol = adm_perfis.banco.obter(1)
    assert sol["status"] == "pendente" and sol["perfil"] == "antigo"
    assert ("convite", "convite_alterado", "campos: perfil indisponível; uid do convite: joanalima") in [
        (h["ator"], h["acao"], h["detalhe"]) for h in adm_perfis.banco.historico(1)]


def test_aceite_sem_perfil_guardado_vai_para_aprovacao(adm_perfis):
    link = _convidar_e_sair(adm_perfis, perfil="equipe")
    adm_perfis.banco.atualizar(1, perfil=None)
    adm_perfis.client.post(link, data=ACEITE)
    assert "joanalima" not in adm_perfis.dir.contas and adm_perfis.banco.obter(1)["status"] == "pendente"


def test_aceite_com_mudancas_mantem_o_perfil_e_o_admin_aprova_com_ele(adm_perfis):
    link = _convidar_e_sair(adm_perfis, perfil="cliente")
    adm_perfis.client.post(link, data={**ACEITE, "nome": "Joana Souza Lima"})
    sol = adm_perfis.banco.obter(1)
    assert sol["status"] == "pendente" and sol["perfil"] == "cliente"
    _login(adm_perfis)
    html = adm_perfis.client.get("/admin/solicitacao/1").text
    assert re.search(r'<option value="cliente" selected>', html)


def _criado(amb, sid):
    return [h["detalhe"] for h in amb.banco.historico(sid) if h["acao"] == "convite_criado"]


def test_auditoria_do_convite_inclui_o_perfil(adm_perfis):
    adm_perfis.client.post("/admin/convidar", data={**CONVITE, "perfil": "equipe"})
    _convidar_email(adm_perfis, perfil="cliente")
    assert _criado(adm_perfis, 1) == ["uid=joanalima org=CLIENTE-A perfil=equipe"]
    assert _criado(adm_perfis, 2) == ["email=a@x.org org=CLIENTE-A perfil=cliente"]


def test_auditoria_do_convite_sem_perfis_nao_muda(adm):
    adm.client.post("/admin/convidar", data=CONVITE)
    _convidar_email(adm)
    assert _criado(adm, 1) == ["uid=joanalima org=CLIENTE-A"]
    assert _criado(adm, 2) == ["email=a@x.org org=CLIENTE-A"]

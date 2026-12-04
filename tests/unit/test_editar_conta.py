from tests.fakes import auditoria
from tests.unit.test_admin import _login

USUARIO = "cn=Usuario,ou=Groups,dc=exemplo,dc=org"
EQUIPE = "cn=equipe,ou=Groups,dc=exemplo,dc=org"
SUPORTE = "cn=suporte,ou=Groups,dc=exemplo,dc=org"


def _maria(amb, **over):
    conta = dict(uid="maria", cn="Maria Souza", mail="maria@exemplo.org", ou="CLIENTE-A", cpf="52998224725",
                 telefone="+5511912345678", senha=None, grupos=["Usuario"])
    conta.update(over)
    amb.dir.contas[conta["uid"]] = conta
    amb.dir.contas.setdefault("outra", dict(uid="outra", cn="Outra Pessoa", mail="outra@exemplo.org", ou="CLIENTE-B",
                                            cpf="11144477735", telefone="", senha=None))
    _login(amb)
    return conta


def _post(amb, uid="maria", **over):
    c = amb.dir.contas[uid]
    dados = dict(nome=c["cn"], cpf=c["cpf"], telefone=c["telefone"], email=c["mail"], organizacao=c["ou"],
                 grupos=[d for d, cn in amb.dir.grupos_ldap.items() if cn in c.get("grupos", [])])
    dados.update(over)
    return amb.client.post(f"/admin/contas/{uid}/editar", data=dados)


def _editadas(amb):
    return [a for a in auditoria(amb.banco) if a["acao"] == "conta_editada"]


def test_exige_login(amb):
    r = amb.client.get("/admin/contas/maria/editar")
    assert r.status_code == 302 and "/admin/login" in r.headers["Location"]


def test_get_preenchido_e_404(amb):
    _maria(amb)
    r = amb.client.get("/admin/contas/maria/editar")
    assert r.status_code == 200
    assert 'value="Maria Souza"' in r.text and 'value="52998224725"' in r.text and "CLIENTE-B" in r.text
    assert f'value="{USUARIO}" checked' in r.text and f'value="{EQUIPE}">' in r.text
    assert amb.client.get("/admin/contas/ninguem/editar").status_code == 404


def test_ficha_tem_link_editar(amb):
    _maria(amb)
    assert "/admin/contas/maria/editar" in amb.client.get("/admin/contas/maria").text


def test_nada_mudou(amb):
    _maria(amb)
    r = _post(amb)
    assert r.status_code == 302 and r.headers["Location"].endswith("/admin/contas/maria")
    assert _editadas(amb) == []
    assert "Nada mudou." in amb.client.get("/admin/contas/maria").text


def test_edita_so_o_que_mudou_e_audita_sem_valores(amb):
    _maria(amb)
    r = _post(amb, nome="Maria da Silva Lima", telefone="", cpf="")
    assert r.status_code == 302
    c = amb.dir.contas["maria"]
    assert (c["cn"], c["telefone"], c["cpf"], c["mail"], c["ou"]) == ("Maria Lima", "", "", "maria@exemplo.org",
                                                                      "CLIENTE-A")
    [a] = _editadas(amb)
    assert (a["ator"], a["alvo"], a["detalhe"]) == ("chefe", "maria", "nome, cpf, telefone")
    assert "Editou a conta" in amb.client.get("/admin/contas/maria").text


def test_cliente_novo_exige_confirmacao(amb):
    _maria(amb)
    r = _post(amb, organizacao="__nova__", organizacao_nova="CLIENTE-C")
    assert r.status_code == 400 and "Confirme a criação do cliente novo." in r.text
    assert amb.dir.contas["maria"]["ou"] == "CLIENTE-A"
    assert _post(amb, organizacao="__nova__", organizacao_nova="CLIENTE-C", confirmar_nova="sim").status_code == 302
    assert amb.dir.contas["maria"]["ou"] == "CLIENTE-C"


def test_validacao_reexibe_valores(amb):
    _maria(amb)
    r = _post(amb, cpf="123", nome="Maria da Silva Lima")
    assert r.status_code == 400 and "CPF inválido." in r.text and 'value="Maria da Silva Lima"' in r.text
    assert amb.dir.contas["maria"]["cn"] == "Maria Souza"


def test_conflitos_de_cpf_e_email(amb):
    _maria(amb)
    r = _post(amb, cpf="11144477735")
    assert r.status_code == 409 and "Este CPF já é usado pela conta outra." in r.text
    r = _post(amb, email="OUTRA@exemplo.org")
    assert r.status_code == 409 and "Este e-mail já é usado pela conta outra." in r.text
    assert amb.dir.contas["maria"]["cpf"] == "52998224725" and _editadas(amb) == []


def test_email_direto_cancela_troca_pendente(amb):
    _maria(amb)
    amb.client.post("/admin/contas/maria/email", data={"email": "pendente@exemplo.org"})
    link = amb.correio.caminho_do_link()
    assert _post(amb, email="nova@exemplo.org").status_code == 302
    assert amb.dir.contas["maria"]["mail"] == "nova@exemplo.org"
    assert amb.banco.email_pendente("maria") is None
    amb.client.post(link)  # link antigo da troca pendente: invalidado, não volta o e-mail
    assert amb.dir.contas["maria"]["mail"] == "nova@exemplo.org"
    [a] = _editadas(amb)
    assert a["detalhe"] == "email" and "nova@exemplo.org" not in a["detalhe"]


def test_conta_admin_troca_email_e_telefone_direto(amb):
    _maria(amb, uid="chefe", cn="Chefe Teste", mail="chefe@exemplo.org")
    r = _post(amb, uid="chefe", email="outro@exemplo.org", telefone="95 99111-2222")
    assert r.status_code == 302
    c = amb.dir.contas["chefe"]
    assert (c["mail"], c["telefone"]) == ("outro@exemplo.org", "+5595991112222")
    [a] = _editadas(amb)
    assert a["detalhe"] == "telefone, email"


def test_grupos_inclui_e_remove(amb):
    _maria(amb)
    r = _post(amb, grupos=[EQUIPE, SUPORTE])
    assert r.status_code == 302
    assert sorted(amb.dir.contas["maria"]["grupos"]) == ["equipe", "suporte"]
    [a] = _editadas(amb)
    assert a["detalhe"] == "grupos +equipe +suporte -Usuario"


def test_grupo_desconhecido(amb):
    _maria(amb)
    r = _post(amb, grupos=["cn=sudo,ou=Groups,dc=exemplo,dc=org"])
    assert r.status_code == 400 and "Grupo inválido." in r.text


def test_falha_no_meio_dos_grupos(amb):
    _maria(amb)
    amb.dir.falhar_grupo = SUPORTE
    r = _post(amb, telefone="95 99111-2222", grupos=[USUARIO, EQUIPE, SUPORTE])
    assert r.status_code == 503 and "Falha no grupo suporte" in r.text
    c = amb.dir.contas["maria"]
    assert c["telefone"] == "+5595991112222" and "equipe" in c["grupos"] and "suporte" not in c["grupos"]
    acoes = {a["acao"]: a["detalhe"] for a in auditoria(amb.banco)}
    assert acoes["conta_editada"] == "telefone, grupos +equipe"
    assert "suporte" in acoes["erro_ldap"]


def test_ldap_fora_nos_atributos(amb):
    _maria(amb)
    amb.dir.falhar_criacao = True
    r = _post(amb, telefone="95 99111-2222")
    assert r.status_code == 503 and _editadas(amb) == []
    assert any(a["acao"] == "erro_ldap" for a in auditoria(amb.banco))


def test_so_grupos_nao_chama_editar_conta(amb):
    _maria(amb)
    amb.dir.falhar_criacao = True
    r = _post(amb, grupos=[USUARIO, EQUIPE])
    assert r.status_code == 302
    assert sorted(amb.dir.contas["maria"]["grupos"]) == ["Usuario", "equipe"]
    assert [a["detalhe"] for a in _editadas(amb)] == ["grupos +equipe"]


def test_ldap_fora_nas_checagens(amb):
    _maria(amb)
    amb.dir.falhar = True
    r = _post(amb, telefone="95 99111-2222")
    assert r.status_code == 503
    assert [a for a in auditoria(amb.banco) if a["acao"] in ("conta_editada", "erro_ldap")] == []


def test_erro_grupo_sem_grupo(amb, monkeypatch):
    from app.diretorio import ErroGrupo

    _maria(amb)

    def falha(uid, adicionar, remover):
        raise ErroGrupo(None, "ldap fora do ar", [])

    monkeypatch.setattr(amb.dir, "definir_grupos", falha)
    r = _post(amb, grupos=[USUARIO, EQUIPE])
    assert r.status_code == 503 and "Falha no grupo —" in r.text
    assert _editadas(amb) == []
    assert any(a["acao"] == "erro_ldap" for a in auditoria(amb.banco))


def test_so_atributos_nao_chama_definir_grupos(amb, monkeypatch):
    from app.diretorio import ErroGrupo

    _maria(amb)

    def falha(uid, adicionar, remover):
        raise ErroGrupo(None, "x", [])

    monkeypatch.setattr(amb.dir, "definir_grupos", falha)
    assert _post(amb, telefone="95 99111-2222").status_code == 302
    assert amb.dir.contas["maria"]["telefone"] == "+5595991112222"


def test_telas_da_conta_usam_layout_largo(amb):
    # Abas do painel só cabem numa linha no layout largo, como nas demais telas do admin.
    _maria(amb)
    for url in ("/admin/contas/maria/editar", "/admin/contas/maria/email"):
        assert '<main class="largo">' in amb.client.get(url).text, url

import pytest

from app import edicao
from app.contas import DadosInvalidos

CONTA = dict(uid="maria", cn="Maria Souza", mail="maria@exemplo.org", ou="CLIENTE-A", cpf="52998224725",
             telefone="+5511912345678")
ORGS = ["CLIENTE-A", "CLIENTE-B"]


def _form(**over):
    base = dict(nome="Maria Souza", cpf="52998224725", telefone="+5511912345678", email="maria@exemplo.org",
                organizacao="CLIENTE-A")
    base.update(over)
    return base


def test_sem_mudanca():
    assert edicao.mudancas(CONTA, _form(), ORGS) == ({}, {})


def test_formatos_equivalentes_nao_contam_como_mudanca():
    form = _form(cpf="529.982.247-25", telefone="(11) 91234-5678", email=" Maria@Exemplo.org ", nome=" Maria  Souza ")
    assert edicao.mudancas(CONTA, form, ORGS) == ({}, {})


def test_nome_mudou_usa_o_nome_completo_validado():
    mud, erros = edicao.mudancas(CONTA, _form(nome="Maria da Silva Lima"), ORGS)
    assert (mud, erros) == ({"nome": "Maria da Silva Lima"}, {})


def test_nome_que_deriva_no_mesmo_cn_nao_muda():
    assert edicao.mudancas(CONTA, _form(nome="Maria da Silva Souza"), ORGS) == ({}, {})


def test_nome_invalido():
    _, erros = edicao.mudancas(CONTA, _form(nome="M"), ORGS)
    assert "nome" in erros


def test_cpf_novo_valido_e_invalido():
    assert edicao.mudancas(CONTA, _form(cpf="111.444.777-35"), ORGS) == ({"cpf": "11144477735"}, {})
    assert "cpf" in edicao.mudancas(CONTA, _form(cpf="123"), ORGS)[1]


def test_cpf_e_telefone_vazios_removem():
    assert edicao.mudancas(CONTA, _form(cpf="", telefone=""), ORGS) == ({"cpf": "", "telefone": ""}, {})


def test_telefone_novo_normalizado():
    assert edicao.mudancas(CONTA, _form(telefone="95 99111-2222"), ORGS) == ({"telefone": "+5595991112222"}, {})


def test_email_novo_e_obrigatorio():
    assert edicao.mudancas(CONTA, _form(email="Nova@Exemplo.org"), ORGS) == ({"mail": "nova@exemplo.org"}, {})
    assert "email" in edicao.mudancas(CONTA, _form(email=""), ORGS)[1]


def test_campos_legados_fora_do_formato_nao_travam_outro_campo():
    legado = dict(CONTA, cpf="", telefone="3623-0000", mail="", ou="")
    form = dict(nome="Maria Lima", cpf="", telefone="3623-0000", email="", organizacao="")
    assert edicao.mudancas(legado, form, ORGS) == ({"nome": "Maria Lima"}, {})


def test_legado_com_espacos_e_fora_do_formato_ecoado_nao_muda():
    legado = dict(CONTA, cn="Maria  Souza (TI)", telefone=" 3623-0000", mail=" X@Y.org ")
    form = _form(nome="Maria  Souza (TI)", telefone=" 3623-0000", email=" X@Y.org ")
    assert edicao.mudancas(legado, form, ORGS) == ({}, {})


def test_cliente_novo_vazio_e_erro_e_igual_ao_atual_nao_muda():
    _, erros = edicao.mudancas(CONTA, _form(organizacao="__nova__", organizacao_nova="", confirmar_nova="sim"), ORGS)
    assert "organizacao" in erros
    assert edicao.mudancas(CONTA, _form(organizacao="__nova__", organizacao_nova="CLIENTE-A", confirmar_nova="sim"),
                           ORGS) == ({}, {})


def test_cpf_texto_com_cpf_existente_e_erro_nao_remocao():
    mud, erros = edicao.mudancas(CONTA, _form(cpf="não tem"), ORGS)
    assert "cpf" in erros and "cpf" not in mud


def test_cliente_existente_e_novo():
    assert edicao.mudancas(CONTA, _form(organizacao="CLIENTE-B"), ORGS) == ({"org": "CLIENTE-B"}, {})
    _, erros = edicao.mudancas(CONTA, _form(organizacao="__nova__", organizacao_nova="CLIENTE-C"), ORGS)
    assert erros == {"organizacao": "Confirme a criação do cliente novo."}
    _, erros = edicao.mudancas(CONTA, _form(organizacao=""), ORGS)
    assert erros == {"organizacao": "Escolha o cliente."}
    mud, _ = edicao.mudancas(CONTA, _form(organizacao="__nova__", organizacao_nova="CLIENTE-C", confirmar_nova="sim"),
                             ORGS)
    assert mud == {"org": "CLIENTE-C"}


def test_escolher_org():
    assert edicao.escolher_org({"organizacao": "CLIENTE-A"}, ORGS) == "CLIENTE-A"
    with pytest.raises(DadosInvalidos):
        edicao.escolher_org({"organizacao": "OUTRO"}, ORGS)
    assert edicao.escolher_org({"organizacao": "OUTRO", "confirmar_nova": "sim"}, ORGS) == "OUTRO"


G = {"cn=a,ou=G", "cn=b,ou=G", "cn=c,ou=G"}


def test_grupos_diferenca():
    assert edicao.grupos({"cn=a,ou=G", "cn=b,ou=G"}, G, ["cn=b,ou=G", "cn=c,ou=G"]) == ({"cn=c,ou=G"}, {"cn=a,ou=G"})
    assert edicao.grupos({"cn=a,ou=G"}, G, ["cn=a,ou=G"]) == (set(), set())


def test_grupos_desconhecido_e_recusado():
    with pytest.raises(DadosInvalidos):
        edicao.grupos(set(), G, ["cn=x,ou=G"])


def test_resumo_sem_valores_sensiveis():
    texto = edicao.resumo({"nome": "X Y", "cpf": "11144477735", "telefone": "", "mail": "a@b.c", "org": "Z"},
                          {"cn=c,ou=G"}, {"cn=a,ou=G"}, {"cn=a,ou=G": "a", "cn=c,ou=G": "c"})
    assert texto == "nome, cpf, telefone, email, cliente, grupos +c -a"
    assert "11144477735" not in texto and "a@b.c" not in texto
    assert edicao.resumo({}, {"cn=c,ou=G"}, set(), {"cn=c,ou=G": "c"}) == "grupos +c"

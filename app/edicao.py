"""Edição da conta pelo admin: valida e calcula só o que mudou entre o formulário e a conta (sem rede)."""
import re

from . import contas
from .contas import DadosInvalidos

# Chave de Diretorio.editar_conta → nome do campo na auditoria, na ordem do resumo.
_CAMPOS = (("nome", "nome"), ("cpf", "cpf"), ("telefone", "telefone"), ("mail", "email"), ("org", "cliente"))


def escolher_org(form, orgs: list[str]) -> str:
    """Cliente do formulário: um da lista ou um novo (exige confirmação). Levanta DadosInvalidos."""
    org = form.get("organizacao", "")
    if org == "__nova__" or org not in orgs:
        if form.get("confirmar_nova") != "sim":
            raise DadosInvalidos("Confirme a criação do cliente novo.")
        if org == "__nova__":
            org = form.get("organizacao_nova", "")
    return contas.validar_org(org)


def _equivale(normalizar, bruto: str, atual: str) -> bool:
    try:
        return normalizar(bruto) == atual
    except DadosInvalidos:
        return False


def mudancas(conta: dict, form, orgs: list[str]) -> tuple[dict, dict]:
    """(argumentos para Diretorio.editar_conta, erros por campo do formulário).

    Campo igual ao atual (após normalizar) não é validado nem gravado: dado legado fora do formato
    não impede corrigir outro campo. CPF e telefone vazios removem o valor; e-mail é obrigatório.
    """
    mud, erros = {}, {}

    nome = " ".join(form.get("nome", "").split())
    if nome != " ".join(conta["cn"].split()):
        try:
            nome = contas.validar_nome(nome)
            if contas.derivar_nomes(nome)["cn"] != conta["cn"]:
                mud["nome"] = nome
        except DadosInvalidos as e:
            erros["nome"] = str(e)

    bruto = form.get("cpf", "").strip()
    cpf = re.sub(r"\D", "", bruto)
    if cpf != conta["cpf"] or (bruto and not cpf):
        try:
            mud["cpf"] = contas.validar_cpf(bruto) if bruto else ""
        except DadosInvalidos as e:
            erros["cpf"] = str(e)

    telefone = form.get("telefone", "").strip()
    if telefone != conta["telefone"].strip() and not _equivale(contas.normalizar_telefone, telefone, conta["telefone"]):
        try:
            mud["telefone"] = contas.normalizar_telefone(telefone) if telefone else ""
        except DadosInvalidos as e:
            erros["telefone"] = str(e)

    email = form.get("email", "").strip().lower()
    if email != conta["mail"].strip().lower():
        try:
            mud["mail"] = contas.validar_email(email)
        except DadosInvalidos as e:
            erros["email"] = str(e)

    org = form.get("organizacao", "")
    if org != conta["ou"]:
        try:
            if not org and conta["ou"]:
                raise DadosInvalidos("Escolha o cliente.")
            org = escolher_org(form, orgs)
            if org != conta["ou"]:
                mud["org"] = org
        except DadosInvalidos as e:
            erros["organizacao"] = str(e)

    return mud, erros


def grupos(atuais: set, disponiveis: set, marcados: list) -> tuple[set, set]:
    """(DNs a incluir, DNs a remover). Só grupos da OU de grupos; DN desconhecido levanta DadosInvalidos."""
    marcados = set(marcados)
    if not marcados <= disponiveis:
        raise DadosInvalidos("Grupo inválido.")
    atuais = atuais & disponiveis
    return marcados - atuais, atuais - marcados


def resumo(mud: dict, adicionados, removidos, cn_de: dict) -> str:
    """Detalhe da auditoria: nomes dos campos e grupos (+cn/-cn), nunca os valores."""
    partes = [rotulo for chave, rotulo in _CAMPOS if chave in mud]
    g = [f"+{cn_de[d]}" for d in sorted(adicionados)] + [f"-{cn_de[d]}" for d in sorted(removidos)]
    if g:
        partes.append("grupos " + " ".join(g))
    return ", ".join(partes)

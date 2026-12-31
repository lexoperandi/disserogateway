#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'leitor_pjc.py - le o arquivo de calculo do PJe-Calc (.PJC) e o entrega ao auditor.'

























































from __future__ import annotations

import datetime as _dt
import re
import zipfile
import xml.etree.ElementTree as ET
from xml.parsers import expat
from decimal import Decimal, InvalidOperation



VERSOES_MEDIDAS = ("2.16.0",)

TETO_XML = 50 * 1024 * 1024


_ORDEM_MIN, _ORDEM_MAX = -30, 15
_VERSAO = re.compile(r"\d{1,4}(\.\d{1,4}){1,4}")
_FUSO_BRASILIA = _dt.timezone(_dt.timedelta(hours=-3))


class PjcRecusado(Exception):
    def __init__(self, codigo, mensagem):
        super().__init__("%s: %s" % (codigo, mensagem))
        self.codigo = codigo
        self.mensagem = mensagem


def _xml_do_zip(caminho):
    try:
        z = zipfile.ZipFile(caminho)
    except FileNotFoundError:
        raise PjcRecusado("pjc_ilegivel", "o arquivo indicado nao foi encontrado")
    except Exception:


        raise PjcRecusado("pjc_formato_desconhecido",
                          "o arquivo nao e um calculo exportado do PJe-Calc (nao e um ZIP)")
    with z:
        entradas = [i for i in z.infolist() if not i.is_dir()]
        if len(entradas) != 1:
            raise PjcRecusado("pjc_formato_desconhecido",
                              "o ZIP tem %d entradas; o .PJC tem uma so" % len(entradas))
        if entradas[0].file_size > TETO_XML:
            raise PjcRecusado("pjc_formato_desconhecido",
                              "o conteudo descompactado passa do teto de %d MB" % (
                                  TETO_XML // (1024 * 1024)))


        try:
            with z.open(entradas[0]) as parte:
                dados = parte.read(TETO_XML + 1)
        except Exception:
            raise PjcRecusado("pjc_ilegivel", "o ZIP esta corrompido ou cifrado")
        if len(dados) > TETO_XML:
            raise PjcRecusado("pjc_formato_desconhecido",
                              "o conteudo descompactado passa do teto de %d MB" % (
                                  TETO_XML // (1024 * 1024)))
        return dados


class _DeclaracaoRecusada(Exception):
    pass


def _recusar_declaracao(*_args):
    raise _DeclaracaoRecusada()


def _raiz(xml):
    'A recusa de DOCTYPE e de entidade vem do proprio parser, em qualquer codificacao, antes de'

    sonda = expat.ParserCreate()
    sonda.StartDoctypeDeclHandler = _recusar_declaracao
    sonda.EntityDeclHandler = _recusar_declaracao
    try:
        sonda.Parse(xml, True)
        raiz = ET.fromstring(xml)
    except _DeclaracaoRecusada:
        raise PjcRecusado("pjc_formato_desconhecido",
                          "o XML declara DOCTYPE ou entidade, o que o PJe-Calc nao grava")
    except (ET.ParseError, expat.ExpatError, LookupError, ValueError, UnicodeError):
        raise PjcRecusado("pjc_ilegivel", "o XML de dentro do arquivo esta malformado ou em "
                                          "codificacao desconhecida")
    if raiz.tag != "Calculo":
        raise PjcRecusado("pjc_formato_desconhecido",
                          "o XML nao tem a raiz <Calculo> do PJe-Calc")
    return raiz


def _texto(elem, campo):
    valor = (elem.findtext(campo) or "").strip()
    return None if valor in ("", "null") else valor


def _dec(elem, campo):
    valor = _texto(elem, campo)
    if valor is None:
        return None
    try:
        numero = Decimal(valor)
    except InvalidOperation:
        numero = None
    if (numero is None or not numero.is_finite()
            or (numero != 0 and not _ORDEM_MIN <= numero.adjusted() <= _ORDEM_MAX)):

        raise PjcRecusado("pjc_ilegivel", "o campo %s traz um numero ilegivel" % campo)
    return numero


def _data(elem, campo):
    valor = _texto(elem, campo)
    if valor is None:
        return None
    try:

        instante = (_dt.datetime(1970, 1, 1, tzinfo=_dt.timezone.utc)
                    + _dt.timedelta(milliseconds=int(valor))).astimezone(_FUSO_BRASILIA)
    except (ValueError, OverflowError, OSError):
        raise PjcRecusado("pjc_ilegivel", "o campo %s traz uma data ilegivel" % campo)
    return instante.date()


def _verbas(raiz):
    'Cada verba (Calculada, Informada ou Reflexo) uma vez so, onde quer que esteja aninhada.'




    bloco = raiz.find("verbas")
    vistas = {}
    for elem in (bloco.iter() if bloco is not None else ()):
        if elem.tag in ("Calculada", "Informada", "Reflexo") and elem.find("nome") is not None:
            ident = _texto(elem, "id")
            if ident is None or (elem.tag, ident) in vistas:
                raise PjcRecusado("pjc_formato_desconhecido",
                                  "verba sem identificador ou repetida por inteiro, o que o "
                                  "PJe-Calc nao grava")
            vistas[(elem.tag, ident)] = elem
        elif elem.find("nome") is not None and elem.find("ocorrencias") is not None:

            raise PjcRecusado("pjc_formato_desconhecido",
                              "ha verba de um tipo que o leitor nao conhece")
    return list(vistas.values())


def _meses_do_fgts(raiz):
    """As ocorrencias mensais; a copia dentro da `ocorrenciaOriginal` nao e mes do calculo."""
    bloco = raiz.find("fgts")
    return [oc for pai in (bloco.iter() if bloco is not None else ())
            if pai.tag != "ocorrenciaOriginal" for oc in pai if oc.tag == "OcorrenciaDeFgts"]


def _fgts(raiz):
    'As bases do FGTS de cada mes, como o arquivo as grava. Base nula e o normal do mes sem verba'


    meses = []
    for oc in _meses_do_fgts(raiz):
        base, mes = _dec(oc, "baseVerba"), _data(oc, "ocorrencia")
        if mes is None:
            continue
        item = {"mes": "%04d-%02d" % (mes.year, mes.month)}
        if base is not None:
            item["base_verbas"] = float(base)
        historico, recolhido = _dec(oc, "baseHistorico"), _dec(oc, "depositado")
        if historico:
            item["base_historico"] = float(historico)
        if _texto(oc, "tipoDeBaseDoFgts") == "INFORMADA":

            item["historico_digitado"] = True
        if recolhido:
            item["recolhido"] = float(recolhido)
        meses.append(item)
    return sorted(meses, key=lambda m: m["mes"])


def _alteracoes(oc):
    'O que o mes tem de diferente do que o programa gerou para ele. Campo que a copia nao guarda'

    original = oc.find("ocorrenciaOriginal/OcorrenciaDeVerba")
    if original is None:
        return []
    lista = []
    for campo in ("quantidade", "divisor", "multiplicador", "pago", "devido"):
        gerado, atual = _dec(original, campo), _dec(oc, campo)
        if gerado is not None and (atual is None or abs(gerado - atual) > Decimal("0.000001")):
            lista.append({"campo": campo, "gerado": float(gerado),
                          "atual": None if atual is None else float(atual)})
    gerado, atual = _texto(original, "dobra"), _texto(oc, "dobra") == "true"
    if gerado in ("true", "false") and (gerado == "true") != atual:
        lista.append({"campo": "dobra", "gerado": gerado == "true", "atual": atual})
    return lista


def _copia_completa(oc):
    """A copia traz o que todo arquivo medido traz nela: pago, dobra e a quantidade ou o devido."""
    original = oc.find("ocorrenciaOriginal/OcorrenciaDeVerba")
    return original is not None and None not in (_texto(original, "pago"), _texto(original, "dobra")) \
        and (_texto(original, "quantidade") or _texto(original, "devido")) is not None


def _desativada(nome, oc):
    item = {"verba": nome, "rotulo": _rotulo(nome, _data(oc, "dataInicial"), _data(oc, "dataFinal"))}
    valor = _dec(oc, "devido")
    original = oc.find("ocorrenciaOriginal/OcorrenciaDeVerba")
    if valor is None and original is not None:
        valor = _dec(original, "devido")
    if valor is not None:
        item["valor"] = float(valor)
    return item


def _incidencia_fgts(verba, oc, inicio):
    """Os campos de FGTS da parcela de verba com incidencia, pela regra medida."""
    if _texto(verba, "ocorrenciaDePagamento") != "PERIODO_AQUISITIVO":
        return {"incide_fgts": True}
    if _texto(oc, "feriasIndenizadas") == "true":
        return {}
    if _texto(oc, "feriasComAbono") == "true":
        return {"incide_fgts": True, "fgts_nao_medido": True}
    if inicio is None:
        return {"incide_fgts": True}
    return {"incide_fgts": True, "fgts_mes": "%04d-%02d" % (inicio.year, inicio.month)}


def _aviso_fora_da_multa(raiz):
    """Quanto da base do FGTS ficou fora da multa calculada, por ser aviso previo."""
    bloco = raiz.find("fgts/Fgts")
    if (bloco is None or _texto(bloco, "multa") != "true"
            or _texto(bloco, "excluirAvisoDaMulta") != "true"
            or _texto(bloco, "tipoDoValorDaMulta") != "CALCULADA"
            or _texto(bloco, "incidenciaDoFgts") == "SOBRE_DEPOSITADO_SACADO"):
        return 0.0
    total = Decimal(0)
    for oc in _meses_do_fgts(raiz):
        com, sem = _dec(oc, "baseVerba"), _dec(oc, "baseVerbaSemAvisoPrevio")
        if com is not None and sem is not None:
            total += com - sem
    return float(total)



_BASE_DA_MULTA = {"SOBRE_O_TOTAL_DEVIDO": "devido",
                  "SOBRE_DIFERENCA": "diferenca",
                  "SOBRE_TOTAL_DEVIDO_MAIS_SAQUE_E_OU_SALDO": "devido_mais_saque",
                  "SOBRE_TOTAL_DEVIDO_MENOS_SAQUE_E_OU_SALDO": "devido_menos_saque",
                  "SOBRE_DEPOSITADO_SACADO": "saque"}
_CORRECAO_DO_FGTS = ("UTILIZAR_INDICE_TRABALHISTA", "UTILIZAR_INDICE_JAM_E_TRABALHISTA")
_PERCENTUAL_DA_MULTA = {"VINTE_POR_CENTO": 0.2, "QUARENTA_POR_CENTO": 0.4}


def _fatores(elem, campos):
    """{chave: float}, ou None se algum faltar: conta com fator suposto nao e a do arquivo."""
    lidos = {chave: _dec(elem, campo) for chave, campo in campos}
    return None if None in lidos.values() else {k: float(v) for k, v in lidos.items()}


def _multa_do_fgts(bloco, nao_medido):
    if _texto(bloco, "multa") != "true":
        if _texto(bloco, "multaDoArtigo467") == "true":
            nao_medido.append("art_467_sem_multa")
        return None
    multa = _fatores(bloco, (("indice", "indiceMulta"),
                             ("taxa_de_juros", "taxaDeJurosParaDataDemissao")))
    if multa is None:
        nao_medido.append("multa_sem_indice")
        return None
    tipo = _texto(bloco, "tipoDoValorDaMulta")
    if tipo == "INFORMADA":
        valor = _dec(bloco, "valorInformadoDaMulta")
        if valor is None:
            nao_medido.append("multa_sem_valor")
            return None
        multa["valor_digitado"] = float(valor)
    else:
        base = _BASE_DA_MULTA.get(_texto(bloco, "incidenciaDoFgts"))
        percentual = _PERCENTUAL_DA_MULTA.get(_texto(bloco, "multaDoFgts"))
        if tipo != "CALCULADA" or base is None or percentual is None:
            nao_medido.append("base_da_multa")
            return None
        if base == "diferenca" and _texto(bloco, "excluirAvisoDaMulta") == "true":
            nao_medido.append("diferenca_sem_aviso")
        multa.update(percentual=percentual, base=base)
    if _texto(bloco, "multaDoArtigo467") == "true":
        indice = _dec(bloco, "indiceMulta467")
        if indice is None:
            nao_medido.append("art_467_sem_indice")
            return None
        multa["indice_art_467"] = float(indice)
    return multa


def _fechamento_do_fgts(raiz):
    'Os fatores do FGTS que o arquivo declara. `nao_medido` traz os codigos (`MOTIVOS` de'

    bloco = raiz.find("fgts/Fgts")
    if bloco is None:
        return None
    nao_medido, linhas, saques = [], [], []
    sem_aviso = _texto(bloco, "excluirAvisoDaMulta") == "true"
    for oc in _meses_do_fgts(raiz):
        com = _dec(oc, "baseVerba") or Decimal(0)
        sem = _dec(oc, "baseVerbaSemAvisoPrevio")
        historico = _dec(oc, "baseHistorico") or Decimal(0)
        if not com and not historico and not _dec(oc, "depositado"):
            continue
        linha, mes = _fatores(oc, (("indice", "indiceAcumulado"),
                                   ("taxa_de_juros", "taxaDeJuros"))), _data(oc, "ocorrencia")
        if linha is None or mes is None or (sem is None and com):
            nao_medido.append("mes_incompleto")
            continue
        if _texto(oc, "aliquotaDoFgtsEnum") != "OITO_POR_CENTO":
            nao_medido.append("aliquota")
            continue
        linha.update(mes="%04d-%02d" % (mes.year, mes.month), aliquota=0.08,
                     base=float(com + historico),
                     base_da_multa=float(((sem if sem_aviso else com) or Decimal(0)) + historico),
                     recolhido=float(_dec(oc, "depositado") or 0))
        linhas.append(linha)
    for op in bloco.findall("operacoesDeFgts/Set/*"):
        saque = _fatores(op, (("valor", "valor"), ("indice", "indiceAcumulado"),
                              ("taxa_de_juros", "taxaDeJuros")))
        if saque is None or _texto(op, "tipoDeOperacaoDoFgts") != "DEPOSITO":
            nao_medido.append("saque_formato")
        else:
            saques.append(saque)
    if saques and _texto(bloco, "deduzirDoFGTS") != "true":
        nao_medido.append("saque_sem_deduzir")
    parametros = raiz.find("parametrosDeAtualizacao/ParametrosDeAtualizacao")
    if parametros is not None and (
            _texto(parametros, "indiceDeCorrecaoDoFGTS") not in _CORRECAO_DO_FGTS
            or _texto(parametros, "jurosDeFgtsComJam") == "true"):
        nao_medido.append("correcao_do_fgts")
    fgts = {"linhas": sorted(linhas, key=lambda x: x["mes"])}
    multa = _multa_do_fgts(bloco, nao_medido)
    for chave, conteudo in (("saques", saques), ("multa", multa),
                            ("nao_medido", sorted(set(nao_medido)))):
        if conteudo:
            fgts[chave] = conteudo
    if "true" in (_texto(bloco, "multa10"), _texto(bloco, "contribuicaoSocial05")):
        fgts["lc_110"] = True
    if _texto(bloco, "comporPrincipal") == "NAO":
        fgts["compoe_principal"] = False
    declarado = next((_dec(g, "depositoFgts") for g in raiz.iter() if g.tag.lower() == "gprec"), None)
    if declarado is not None and _texto(bloco, "destinoDoFgts") == "DEPOSITAR":

        fgts["total_declarado"] = float(declarado)
    return fgts


def _fechamento(raiz):
    saida, fgts = {}, _fechamento_do_fgts(raiz)
    if fgts and (fgts["linhas"] or fgts.get("saques") or fgts.get("total_declarado")
                 or "valor_digitado" in fgts.get("multa", {})
                 or {"mes_incompleto", "aliquota"} & set(fgts.get("nao_medido", ()))):
        saida["fgts"] = fgts
    juros = []
    for ap in raiz.iter("ApuracaoDeJuros"):
        valor = _dec(ap, "valorCorrigido")
        if valor is None:
            continue


        descontos = [_dec(ap, c) or Decimal(0) for c in (
            "contribuicaoSocialNormal", "contribuicaoSocialDecimoTerceiro", "previdenciaPrivada")]
        taxa = _dec(ap, "taxaDeJuros")
        item = {"capital": float(valor - sum(descontos))}
        if taxa is not None:
            item["taxa_de_juros"] = float(taxa)
        if descontos[2]:
            item["previdencia_privada"] = True
        juros.append(item)
    if juros:
        saida["juros_das_verbas"] = juros
    return saida


def _prescricao(raiz):
    marcadas = {"quinquenal": _texto(raiz, "prescricaoQuinquenal") == "true",
                "fgts": _texto(raiz, "prescricaoFgts") == "true"}
    if not any(marcadas.values()):
        return None
    for campo, chave in (("dataAdmissao", "admissao"), ("dataAjuizamento", "ajuizamento")):
        data = _data(raiz, campo)
        if data:
            marcadas[chave] = data.isoformat()
    return marcadas


def _rotulo(nome, inicio, fim):
    if inicio and fim:
        return "%s (%s a %s)" % (nome, inicio.strftime("%d/%m/%Y"), fim.strftime("%d/%m/%Y"))
    return nome


def _alterado():
    return PjcRecusado("pjc_alterado_apos_liquidacao",
                       "o calculo foi alterado depois da ultima liquidacao: os totais gravados sao "
                       "os antigos e nao correspondem as verbas. Peca o arquivo liquidado de novo")


def ler_pjc(caminho):
    """Contrato `dsr.auditoria_calculo.v1` a partir do .PJC; levanta PjcRecusado."""
    raiz = _raiz(_xml_do_zip(caminho))

    versao = _texto(raiz, "versaoDoSistema")
    if versao is None or _texto(raiz, "hashCodeLiquidacao") is None:
        raise PjcRecusado("pjc_sem_liquidacao",
                          "o calculo nao foi liquidado no PJe-Calc: sem liquidacao nao ha "
                          "valor a conferir")
    if versao not in VERSOES_MEDIDAS:

        dita = versao if _VERSAO.fullmatch(versao) else "nao reconhecida"
        raise PjcRecusado("pjc_versao_nao_medida",
                          "o arquivo foi liquidado em versao do PJe-Calc que o leitor nao "
                          "conhece (%s); ele conhece %s" % (dita, ", ".join(VERSOES_MEDIDAS)))

    if _texto(raiz, "hashCalculoCorreto") != "true":
        raise _alterado()

    parcelas, desativadas, sem_valor, sem_copia = [], [], [], 0
    for verba in _verbas(raiz):
        if _texto(verba, "ativo") != "true":
            continue
        nome = (verba.findtext("nome") or "").strip() or "verba sem nome"
        compoe = _texto(verba, "comporPrincipal")
        if compoe not in ("SIM", "NAO"):
            raise PjcRecusado("pjc_formato_desconhecido",
                              "verba com o parametro Compor Principal fora do formato medido")
        zera_negativo = _texto(verba, "zeraValorNegativo") == "true"
        incide_fgts = _texto(verba, "incidenciaFGTS") == "true"
        lista = verba.find("ocorrencias/List")
        tem_valor = False
        for oc in (list(lista) if lista is not None else []):
            if oc.tag != "OcorrenciaDeVerba":
                continue
            if _texto(oc, "ativo") != "true":
                desativadas.append(_desativada(nome, oc))
                continue
            devido = _dec(oc, "devido")
            if devido is None:


                raise _alterado()
            inicio, fim = _data(oc, "dataInicial"), _data(oc, "dataFinal")
            parcela = {"rotulo": _rotulo(nome, inicio, fim), "verba": nome,
                       "valor": float(devido)}
            base, divisor = _dec(oc, "base"), _dec(oc, "divisor")
            mult, qtd = _dec(oc, "multiplicador"), _dec(oc, "quantidade")
            if base is not None:
                parcela["base"] = float(base)
            tipo_valor = _texto(oc, "valor")
            if tipo_valor not in ("CALCULADO", "INFORMADO"):
                raise PjcRecusado("pjc_formato_desconhecido",
                                  "ocorrencia com tipo de valor fora do formato medido")
            informado = tipo_valor == "INFORMADO"
            tem_fator = None not in (divisor, mult, qtd) and divisor != 0
            if not informado and (base is None or not tem_fator):
                parcela["formula_incompleta"] = True
            dobra = _texto(oc, "dobra") == "true"
            if tem_fator:
                parcela["fator_da_formula" if informado else "fator"] = float(
                    mult * qtd * (2 if dobra else 1) / divisor)
            if informado:
                parcela["valor_informado"] = True
            if dobra:
                parcela["dobrado"] = True
            if compoe == "NAO":
                parcela["compoe_principal"] = False
            if zera_negativo:
                parcela["zera_negativo"] = True
            if incide_fgts:
                parcela.update(_incidencia_fgts(verba, oc, inicio))
            alteracoes = _alteracoes(oc)
            if alteracoes:
                parcela["alteracoes"] = alteracoes
            if not _copia_completa(oc):
                sem_copia += 1
            pago = _dec(oc, "pago")
            tem_valor = tem_valor or devido != 0 or bool(pago)
            if pago is not None:
                parcela["pago"] = float(pago)
            ind = _dec(oc, "indiceAcumulado")
            if ind is not None and ind <= 0:
                raise PjcRecusado("pjc_formato_desconhecido",
                                  "ha indice de correcao negativo ou zero, o que o leitor nao "
                                  "sabe interpretar (pode ser conversao de moeda antiga)")
            if ind is not None:
                parcela["indice"] = float(ind)
            if inicio:
                parcela["periodo_inicio"] = inicio.isoformat()
            if fim:
                parcela["periodo_fim"] = fim.isoformat()
            parcelas.append(parcela)
        if not tem_valor:
            sem_valor.append(nome)


    vezes = {}
    for parcela in parcelas:
        n = vezes[parcela["rotulo"]] = vezes.get(parcela["rotulo"], 0) + 1
        if n > 1:
            parcela["chave"] = "%s #%d" % (parcela["rotulo"], n)
    if not parcelas:
        raise PjcRecusado("pjc_sem_verbas",
                          "o calculo liquidado nao tem ocorrencia ativa de verba com valor")

    corrigidos = [_dec(a, "valorCorrigido") for a in raiz.iter("ApuracaoDeJuros")]
    corrigidos = [c for c in corrigidos if c is not None]

    inicio = _data(raiz, "dataInicioCalculo") or _data(raiz, "dataAdmissao")
    fim = _data(raiz, "dataTerminoCalculo") or _data(raiz, "dataDemissao")
    dado = {"parcelas": parcelas,
            "origem": {"formato": "pjc", "versao_pjecalc": versao}}
    fgts = _fgts(raiz)
    if fgts:
        dado["fgts"] = fgts
    for chave, conteudo in (("ocorrencias_desativadas", desativadas),
                            ("verbas_sem_valor", sem_valor),
                            ("meses_sem_copia_do_gerado", sem_copia),
                            ("aviso_fora_da_multa", _aviso_fora_da_multa(raiz)),
                            ("prescricao", _prescricao(raiz)),
                            ("fechamento", _fechamento(raiz))):
        if conteudo:
            dado[chave] = conteudo
    if corrigidos:
        dado["total_corrigido"] = float(sum(corrigidos, Decimal(0)))
        dado["corrigido_por_ocorrencia"] = True
    liquidacao = _data(raiz, "dataDeLiquidacao")
    if liquidacao:
        dado["data_liquidacao"] = liquidacao.isoformat()
    if inicio:
        dado["periodo_inicio"] = inicio.isoformat()
    if fim:
        dado["periodo_fim"] = fim.isoformat()
    return dado

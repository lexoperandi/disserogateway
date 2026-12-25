#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'fechamento_pjc.py - refaz os totais do FGTS, da multa e dos juros que o .PJC nao grava.'















from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_EVEN, localcontext


BASES_DA_MULTA = {"devido": 0, "diferenca": 0, "devido_mais_saque": 1, "devido_menos_saque": -1,
                  "saque": 1}
TETO = 1e12
INDICE_MIN, INDICE_MAX = 1e-6, 1e6


MOTIVOS = {
    "aliquota": "aliquota do FGTS diferente de 8%",
    "art_467_sem_indice": "multa do art. 467 sem indice, ou com indice fora de escala",
    "art_467_sem_multa": "multa do art. 467 marcada sem a multa do FGTS",
    "base_da_multa": "base ou percentual da multa do FGTS",
    "diferenca_sem_aviso": "multa sobre a diferenca do FGTS com o aviso previo excluido",
    "correcao_do_fgts": "FGTS corrigido so pelo JAM ou com juros JAM",
    "mes_incompleto": "mes do FGTS com data, indice, taxa de juros ou base ausente ou fora de escala",
    "mes_negativo": "mes do FGTS com base ou recolhido negativo",
    "multa_sem_indice": "multa do FGTS com indice ou taxa de juros ausente ou fora de escala",
    "multa_sem_saque": "multa so sobre saldo ou saque, e nenhum foi lancado",
    "multa_sem_valor": "multa do FGTS digitada, com valor ausente ou negativo",
    "saque_formato": "saldo ou saque do FGTS em formato nao conferido",
    "saque_maior": "saldo ou saque maior que o FGTS devido",
    "saque_sem_deduzir": "saldo ou saque do FGTS lancado sem ser deduzido",
    "sem_meses": "o calculo declara total de FGTS, mas nao traz os meses",
}
NAO_RECONHECIDO = "motivo nao reconhecido"

O_QUE_E_O_FECHAMENTO = (
    "totais refeitos com as bases, os indices e as taxas que o proprio arquivo grava, para comparar "
    "com o relatorio em PDF que a outra parte juntou. No resumo do PDF estao o FGTS, o saldo ou "
    "saque, a multa, a do art. 467 e os juros de cada um; a base da multa esta no demonstrativo da "
    "multa, e os juros das verbas, no total do Demonstrativo de Juros sobre Verbas. `total_do_fgts` "
    "soma as linhas do FGTS, sem a multa do art. 467. "
    "Se um valor diferir, confira se o PDF e o "
    "arquivo sao da mesma liquidacao")

FORA_DO_PRINCIPAL = (
    ". Neste calculo o FGTS nao compoe o principal: o resumo do PDF traz essas linhas em `Verbas que "
    "nao compoem o Principal`, com valor e juros ja somados; separados, estao no demonstrativo do FGTS")

DESTAQUES = (
    ("multa_fgts_digitada", "o valor da multa do FGTS foi digitado, e nao calculado sobre a base. "
                            "Confira a origem do numero"),
    ("base_da_multa_com_saque", "a multa do FGTS nao foi calculada so sobre o total devido: o saldo ou "
                                "saque informado entrou na conta dela. Confira com o titulo"),
    ("multa_art_467_no_fgts", "o calculo cobra a multa do art. 467 da CLT sobre a multa do FGTS. "
                              "Confira se o titulo a deferiu"),
    ("saque_fgts_abatido", "o calculo abate do FGTS um saldo ou saque informado a mao. Confira no "
                           "extrato da conta vinculada"),
    ("saque_fgts_nao_abatido", "ha saldo ou saque do FGTS lancado, mas o calculo nao o abate. Confira "
                               "no extrato da conta vinculada"),
    ("lc_110_no_fgts", "o calculo cobra contribuicao social da Lei Complementar 110/2001 sobre o "
                       "FGTS. Ela sai em linha propria e nao entra no total do FGTS mostrado aqui"),
    ("fgts_fora_do_principal", "o FGTS esta no calculo, mas marcado para NAO compor o principal. "
                               "Confira se o titulo permite exclui-lo"),
)


def _num(valor):
    """O numero que o leitor entregou, ou None: texto, booleano, infinito e fora de escala nao valem."""
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        return None

    return float(valor) if -TETO <= valor <= TETO else None


def _exatos(item, *chaves):
    """Os campos em Decimal, ou None se algum falta, nao se le ou foge da escala de um calculo."""
    if not isinstance(item, dict):
        return None
    valores = [_num(item.get(c)) for c in chaves]
    if None in valores:
        return None
    return [Decimal(repr(v)) for v in valores]


def _centavos(valor):
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def _lista(valor):
    return valor if isinstance(valor, list) else []


def _indice_medido(valor):
    return INDICE_MIN <= valor <= INDICE_MAX


def _motivos_declarados(fgts):
    dito = fgts.get("nao_medido", [])
    if not isinstance(dito, list):
        return [NAO_RECONHECIDO]
    return sorted({MOTIVOS.get(m, NAO_RECONHECIDO) if isinstance(m, str) else NAO_RECONHECIDO
                   for m in dito})


def _fechar_fgts(fgts):
    '(totais em Decimal, None), ou (None, motivo). A ordem dos arredondamentos e a do PJe-Calc:'



    declarados = _motivos_declarados(fgts)
    if declarados:
        return None, "; ".join(declarados)
    if not isinstance(fgts.get("linhas"), list) or not isinstance(fgts.get("saques", []), list):
        return None, MOTIVOS["mes_incompleto"]
    if not fgts["linhas"] and _num(fgts.get("total_declarado")):
        return None, MOTIVOS["sem_meses"]
    devido = juros = para_multa = saque = juros_saque = Decimal(0)
    aviso_excluido = False
    for linha in fgts["linhas"]:
        lidos = _exatos(linha, "base", "base_da_multa", "aliquota", "recolhido", "indice",
                        "taxa_de_juros")
        if lidos is None:
            return None, MOTIVOS["mes_incompleto"]
        base, base_multa, aliquota, recolhido, indice, taxa = lidos
        if float(aliquota) != 0.08:
            return None, MOTIVOS["aliquota"]
        if not _indice_medido(indice) or taxa < 0:
            return None, MOTIVOS["mes_incompleto"]
        if recolhido < 0 or base < 0 or base_multa < 0:
            return None, MOTIVOS["mes_negativo"]
        corrigido = _centavos(max(base * aliquota - recolhido, Decimal(0)) * indice)
        devido += corrigido
        juros += _centavos(corrigido * taxa / 100)
        para_multa += _centavos(base_multa * aliquota * indice)
        aviso_excluido = aviso_excluido or base_multa != base
    for item in _lista(fgts.get("saques")):
        lidos = _exatos(item, "valor", "indice", "taxa_de_juros")
        if lidos is None or lidos[0] < 0 or not _indice_medido(lidos[1]) or lidos[2] < 0:
            return None, MOTIVOS["saque_formato"]
        corrigido = _centavos(lidos[0] * lidos[1])
        saque += corrigido
        juros_saque += _centavos(corrigido * lidos[2] / 100)
    if saque + juros_saque > devido + juros:
        return None, MOTIVOS["saque_maior"]
    totais = {"fgts": devido, "juros_do_fgts": juros}
    if saque:
        totais.update(saque_deduzido=saque, juros_do_saque=juros_saque)
    total = devido + juros - saque - juros_saque
    multa = fgts.get("multa")
    if multa is not None:
        lidos = _exatos(multa, "indice", "taxa_de_juros")
        if lidos is None or not _indice_medido(lidos[0]) or lidos[1] < 0:
            return None, MOTIVOS["multa_sem_indice"]
        indice, taxa = lidos
        if multa.get("valor_digitado") is not None:
            digitado = _exatos(multa, "valor_digitado")
            if digitado is None or digitado[0] < 0:
                return None, MOTIVOS["multa_sem_valor"]
            nominal = _centavos(digitado[0])
        else:
            lidos, qual = _exatos(multa, "percentual"), multa.get("base")
            if (lidos is None or float(lidos[0]) not in (0.2, 0.4) or not isinstance(qual, str)
                    or qual not in BASES_DA_MULTA):
                return None, MOTIVOS["base_da_multa"]
            if qual == "saque" and not saque:
                return None, MOTIVOS["multa_sem_saque"]
            if qual == "diferenca":
                if aviso_excluido:
                    return None, MOTIVOS["diferenca_sem_aviso"]
                para_multa = devido
            base = BASES_DA_MULTA[qual] * _centavos(saque / indice)
            if qual != "saque":
                base += _centavos(para_multa / indice)
            if base < 0:
                return None, MOTIVOS["saque_maior"]
            totais["base_da_multa"] = base
            nominal = _centavos(base * lidos[0])
        corrigida = _centavos(nominal * indice)
        totais.update(multa=corrigida, juros_da_multa=_centavos(corrigida * taxa / 100))
        total += totais["multa"] + totais["juros_da_multa"]
        if multa.get("indice_art_467") is not None:
            indice_467 = _exatos(multa, "indice_art_467")
            if indice_467 is None or not _indice_medido(indice_467[0]):
                return None, MOTIVOS["art_467_sem_indice"]

            valor = _centavos(_centavos(nominal / 2) * indice_467[0])
            totais.update(multa_art_467=valor, juros_da_multa_art_467=_centavos(valor * taxa / 100))
    totais["total_do_fgts"] = total
    return totais, None


def _fechar_juros(itens):
    """Os juros em Decimal, ou o motivo em texto."""
    juros = Decimal(0)
    for item in itens:
        lidos = _exatos(item, "capital", "taxa_de_juros")
        if lidos is None or lidos[1] < 0:
            return "competencia sem capital ou sem taxa de juros legivel"
        if item.get("previdencia_privada") is True:
            return "ha previdencia privada no capital dos juros"
        if lidos[0] < 0:
            return "ha competencia com capital negativo"
        juros += _centavos(lidos[0] * lidos[1] / 100)
    return juros


def conferir_fechamento(calculo, tolerancia):
    """(bloco `fechamento`, apontamentos, avisos, destaques)."""
    dado = calculo.get("fechamento")
    if not isinstance(dado, dict):
        return None, [], [], []
    bloco, aps, avisos, destaques = {}, [], [], []
    fgts = dado.get("fgts")
    if isinstance(fgts, dict):
        with localcontext() as contexto:
            contexto.prec = 80
            totais, motivo = _fechar_fgts(fgts)
        if motivo:
            avisos.append("O total do FGTS e a multa nao foram refeitos, porque a regra do PJe-Calc "
                          "para este caso nao foi conferida: %s" % motivo)
        else:
            bloco["fgts"] = {k: float(v) for k, v in totais.items()}
            declarado = _num(fgts.get("total_declarado"))
            if declarado is not None:
                bloco["fgts"]["total_declarado"] = declarado
                folga = tolerancia * math.sqrt(max(len(_lista(fgts.get("linhas"))), 1)) + 1e-6
                if abs(bloco["fgts"]["total_do_fgts"] - declarado) > folga:
                    aps.append({"tipo": "total_fgts_nao_bate", "estado": "a_conferir", "parcela": "FGTS",
                                "medido": bloco["fgts"]["total_do_fgts"], "declarado": declarado,
                                "diferenca": round(bloco["fgts"]["total_do_fgts"] - declarado, 2),
                                "o_que_diz": "o total do FGTS que o calculo declara nao e o que "
                                   "resulta das bases, dos indices e da multa dele mesmo"})
        destaques = _destaques_da_multa(fgts, bloco.get("fgts") or {})
    juros = _lista(dado.get("juros_das_verbas"))
    if juros:
        with localcontext() as contexto:
            contexto.prec = 80
            resultado = _fechar_juros(juros)
        if isinstance(resultado, str):
            avisos.append("O total dos juros das verbas nao foi refeito: %s" % resultado)
        else:
            bloco["verbas"] = {"juros": float(resultado)}
    if bloco:
        fora = "fgts" in bloco and fgts.get("compoe_principal") is False
        bloco["o_que_e"] = O_QUE_E_O_FECHAMENTO + (FORA_DO_PRINCIPAL if fora else "")
    return bloco or None, aps, avisos, destaques


def _destaques_da_multa(fgts, totais):
    textos, multa = dict(DESTAQUES), fgts.get("multa")
    multa = multa if isinstance(multa, dict) else {}
    saques = [s for s in _lista(fgts.get("saques")) if isinstance(s, dict) and _num(s.get("valor"))]
    achados = []
    if multa.get("valor_digitado") is not None:
        achados.append(("multa_fgts_digitada", _num(multa["valor_digitado"])))
    elif saques and multa.get("base") in ("devido_mais_saque", "devido_menos_saque", "saque"):
        achados.append(("base_da_multa_com_saque", totais.get("base_da_multa")))
    if multa.get("indice_art_467") is not None:
        achados.append(("multa_art_467_no_fgts", totais.get("multa_art_467")))
    if saques and "saque_sem_deduzir" in _lista(fgts.get("nao_medido")):
        achados.append(("saque_fgts_nao_abatido", None))
    elif saques:
        achados.append(("saque_fgts_abatido", totais.get("saque_deduzido")))
    if fgts.get("lc_110") is True:
        achados.append(("lc_110_no_fgts", None))
    if fgts.get("compoe_principal") is False:
        achados.append(("fgts_fora_do_principal", totais.get("total_do_fgts")))
    saida = []
    for tipo, valor in achados:
        g = {"tipo": tipo, "verba": "FGTS", "parcelas": [], "o_que_diz": textos[tipo]}
        if valor is not None:
            g["valor"] = valor
        saida.append(g)
    return saida

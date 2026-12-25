#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""auditar_calculo_alheio.py - confere o calculo do outro lado CONTRA ELE MESMO.

POR QUE NAO RECALCULA. Recalcular o valor exige indice oficial, tabela de INSS, fracao de
progressao e revisao humana, e cada uma dessas contas e capacidade propria, com ficha e chave
(`capacidades_juridicas.json`). Este modulo nao recalcula nada. Ele audita a COERENCIA
INTERNA do que a outra parte apresentou: soma que nao fecha, fator que nao bate com o
percentual declarado, mesma base saindo com dois valores, periodo fora do contrato, item
obrigatorio do laudo ausente. Nenhuma dessas conferencias precisa de fonte externa, porque a
referencia e o proprio documento auditado.

E ISSO NAO E UM CONSOLO. Aritmetica que nao fecha e o apontamento mais forte que existe numa
impugnacao: nao se discute tese, mostra-se a conta. O que este modulo NAO faz e dizer que o
valor esta juridicamente errado - para isso seria preciso recalcular, e recalcular sem fonte
oficial e o defeito que a politica das capacidades existe para impedir.

O QUE ELE NAO FAZ, e nao pode passar a fazer sem virar outra coisa:
  - nao recalcula, nao corrige e nao propoe valor;
  - nao aplica indice, aliquota, fracao nem correcao monetaria;
  - nao conclui que o laudo esta errado: todo apontamento sai `a_conferir`, e quem conclui e
    o advogado com o assistente tecnico contador;
  - nao substitui o assistente tecnico. O cenario 10 e marcado RISCO, e continua sendo.

AS SETE CONFERENCIAS, e cada uma corresponde a um apontamento com dispositivo quando cabe:
  1. SOMA - a soma das parcelas bate com o total declarado, dentro da tolerancia?
  2. FATOR - valor declarado da parcela bate com base x fator, dentro da tolerancia?
  3. BASE DIVERGENTE - a MESMA base aparece com valores diferentes em parcelas distintas?
  4. PERIODO - o periodo da parcela cai dentro do periodo de apuracao declarado?
  5. SINAL - parcela declarada como desconto vem positiva, ou vice-versa?
  6. ESTRUTURA - os itens que o CPC art. 473 e a NBC TP 01 (R2) item 58 exigem estao presentes?
  7. BASE DO FGTS - a base declarada em cada mes e a soma das verbas que o proprio documento marca
     com incidencia? So quando ele traz as bases (hoje, o .PJC).

FECHAMENTO DO FGTS E DOS JUROS. Fica em `fechamento_pjc.py`, e nao aqui: ele refaz os totais que o
.PJC nao grava usando so as bases, os indices e as taxas do proprio arquivo.

A TOLERANCIA E O UNICO NUMERO ARBITRARIO, e por isso e configuravel nos dois pontos de
entrada - com PISO. Centavo de arredondamento nao e inconsistencia: um laudo com trinta
parcelas acumula diferenca de arredondamento legitima. TOLERANCIA_PADRAO = 0.01 por parcela,
escalada pela raiz do numero de parcelas na conferencia da soma (erro de arredondamento
cresce com a raiz, nao linearmente). Tolerancia ZERO transformaria todo laudo em suspeito, e
apontamento que aparece sempre nao e lido.

TRES TRANCAS: a funcao publica exige `autorizado=True`, a CLI exige DSR_AUDITAR_CALCULO=1, e
as duas leem a ficha `auditoria_pjecalc` do registro de capacidades: ficha desligada
(`ficha_desligada`) ou vencida (`ficha_vencida`) recusa, e o motivo diz o que fazer. A recusa
pela ficha sai tambem no campo `ficha_recusada`.

SIGILO. A entrada e o calculo da outra parte, que traz valores e pode trazer nome. A SAIDA
carrega o rotulo da parcela como veio (e preciso, para o apontamento ser acionavel) e os
numeros - nao ha como apontar sem eles. Resultado deste modulo e SAIDA DE EXECUCAO, nunca
conteudo de repositorio.

Stdlib apenas. Uso:
    DSR_AUDITAR_CALCULO=1 python auditar_calculo_alheio.py --arquivo calculo.json
    DSR_AUDITAR_CALCULO=1 python auditar_calculo_alheio.py --pjc calculo.PJC
Exit 0 sem apontamento - 1 com apontamento - 2 RECUSADO (falha fechada). O 1 e resultado, nao erro.
Com --arquivo, a falta do bloco `laudo` conta como apontamento. Com --pjc ela so aparece em
`estrutura_do_laudo`: o .PJC nunca traz o laudo, e contar a falta faria toda conta limpa sair 1.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import io
import json
import math
import os
import re
import sys
from decimal import Decimal, ROUND_HALF_EVEN, localcontext

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)
from fechamento_pjc import conferir_fechamento
from ficha_capacidade import FichaRecusada, exigir as exigir_ficha

SCHEMA_VERSION = "dsr.auditoria_calculo.v1"
VARIAVEL_AMBIENTE = "DSR_AUDITAR_CALCULO"
CAPACIDADE = "auditoria_pjecalc"



TOLERANCIA_PADRAO = 0.01
PISO_TOLERANCIA = 0.0
TETO_TOLERANCIA = 1000.0




ITENS_LAUDO = (
    ("objeto", "exposicao do objeto da pericia", "CPC, art. 473, I"),
    ("analise", "analise tecnica ou cientifica realizada", "CPC, art. 473, II"),
    ("metodo", "indicacao do metodo, esclarecido e demonstrado como predominantemente "
               "aceito", "CPC, art. 473, III"),
    ("respostas_quesitos", "resposta conclusiva a TODOS os quesitos",
     "CPC, art. 473, IV"),
    ("resumo_autos", "sintese do caso", "NBC TP 01 (R2), item 58, b"),
    ("relato_diligencias", "relato das diligencias realizadas", "NBC TP 01 (R2), item 58, e"),
    ("termo_encerramento", "termo de encerramento com relacao de anexos e apendices",
     "NBC TP 01 (R2), item 58, h"),
    ("assinatura_crc", "identificacao e assinatura com numero de registro no CRC e, se houver, "
                       "no CNPC", "NBC TP 01 (R2), item 58, i"),
)

MOTIVO_DESLIGADO = (
    "modulo nao autorizado: a funcao publica exige autorizado=True e a linha de comando exige "
    "%s=1 no ambiente. A ficha %s do registro de capacidades e outra tranca, conferida a "
    "parte" % (VARIAVEL_AMBIENTE, CAPACIDADE))

AVISO_NAO_RECALCULA = (
    "ESTE MODULO NAO RECALCULA. Ele confere o calculo apresentado CONTRA ELE MESMO - soma, "
    "fator, base, periodo, sinal e estrutura. Nao aplica indice, aliquota nem correcao que nao esteja no "
    "proprio documento, e "
    "portanto NAO diz que o valor esta juridicamente errado: diz que a conta nao fecha com a "
    "propria premissa declarada")

AVISO_A_CONFERIR = (
    "TODO APONTAMENTO E `a_conferir`, nunca conclusao. Quem conclui e o advogado com o "
    "assistente tecnico contador - a pericia contabil e competencia exclusiva de contador "
    "regular no CRC (NBC TP 01, item 4), e este modulo nao a substitui")


AVISO_SEM_COPIA = (
    "Em %d mes(es) de verba nao foi possivel dizer se houve edicao: falta, ou esta incompleta, a copia do "
    "que o PJe-Calc gerou, que todos os arquivos medidos trazem")

AVISO_FORA_DO_PJC = (
    "O QUE NAO FOI CONFERIDO: INSS, IRPF, custas e honorarios nao sao lidos do .PJC. Tambem nao se "
    "examinou quais verbas tem incidencia de FGTS, nem se os indices e as taxas de juros gravados "
    "no arquivo sao os devidos: isso e escolha de quem calculou. A falta de apontamento nao diz nada "
    "sobre eles: confira-os no relatorio do PJe-Calc")



DESTAQUES = (
    ("fora_do_principal", "a verba esta no calculo, mas marcada para NAO compor o principal: o "
                          "valor dela nao entra no total. Confira se o titulo permite exclui-la"),
    ("valor_digitado_a_mao", "o valor foi digitado, e nao calculado pela formula: o fator nao foi "
                             "conferido. Confira a origem do numero"),
    ("negativo_zerado", "o pago supera o devido e a diferenca foi contada como zero, por escolha "
                        "do calculo. O valor mostrado e o excesso que deixou de ser abatido"),
    ("negativo_abatido", "o pago supera o devido e o excesso reduz o total, isto e, abate o que e "
                         "devido em outros meses ou verbas. O valor mostrado e o excesso. Confira se o "
                         "titulo manda deduzir mes a mes ou pelo total"),
    ("mes_alterado", "o mes foi editado: o valor atual difere do que o PJe-Calc gerou pelos "
                     "parametros da verba. Pode ser ajuste legitimo; confira a prova que o sustenta"),
    ("formula_incompleta", "o valor consta como calculado, mas o arquivo nao traz a formula inteira "
                           "(base, divisor, multiplicador e quantidade): o fator nao foi conferido. "
                           "Confira a origem do numero"),
    ("valor_dobrado", "o devido foi contado em dobro, por escolha do calculo"),
    ("historico_fgts_digitado", "a base do FGTS sobre o historico salarial foi digitada neste mes "
                                "(zero tira o salario do mes da conta). Confira nos recibos de "
                                "salario"),
    ("mes_desativado", "o mes foi desligado a mao e ficou fora da conta. Confira o motivo"),
    ("verba_sem_valor", "a verba esta ativa no calculo, mas nao tem valor em mes nenhum: aparece pelo "
                        "nome e nao cobra nada. Confira se o titulo a deferiu"),
    ("prescricao_quinquenal", "o calculo aplica a prescricao quinquenal as verbas. Confira a data em "
                              "que elas comecam com o titulo e com o ajuizamento"),
    ("prescricao_fgts", "o calculo aplica a prescricao ao FGTS, em caixa separada da quinquenal. "
                        "Confira o primeiro mes com o titulo e com a regra de transicao do prazo"),
    ("aviso_fora_da_multa", "o aviso previo entra na base do FGTS, mas nao na da multa. E o que o "
                            "PJe-Calc traz marcado de inicio, e nao indica erro: so importa se o titulo "
                            "mandar inclui-lo. O valor mostrado e a base excluida, e nao a multa"),
    ("recolhido_fgts_abatido", "o calculo abate FGTS como ja recolhido. Confira no extrato da "
                               "conta vinculada"),
)




_INTEIRO = re.compile(r"[+-]?\d+")

_BRASILEIRO = re.compile(r"[+-]?(?:[1-9]\d{0,2}(?:\.\d{3})+|\d+)(?:,\d+)?")


_PONTO_DECIMAL = re.compile(r"[+-]?(?:\d+\.(?:\d{1,2}|\d{4,})|0\.\d+)")
_MES = re.compile(r"\d{4}-(?:0[1-9]|1[0-2])", re.ASCII)
_SO_NUMERAL = re.compile(r"[+-]?[\d.,]*\d[\d.,]*")


_FATOR_PONTO = re.compile(r"[+-]?\d+\.\d+")


def _ler(valor, fator=False):
    'O que `_interpretar` le, desde que caiba num numero finito: inteiro gigante derrubaria a'

    try:
        numero, problema = _interpretar(valor, fator)
    except OverflowError:
        return None, "ilegivel"
    if numero is not None and not math.isfinite(numero):
        return None, "ilegivel"
    return numero, problema


def _interpretar(valor, fator):
    '(numero, None), ou (None, motivo) com motivo `ilegivel` ou `ambiguo`.'




    if isinstance(valor, bool) or valor is None:
        return None, "ilegivel"
    if isinstance(valor, (int, float)):

        return (float(valor), None) if math.isfinite(valor) else (None, "ilegivel")
    if not isinstance(valor, str):
        return None, "ilegivel"
    bruto = valor.strip().replace(" ", "")
    if not bruto:
        return None, "ilegivel"
    if _INTEIRO.fullmatch(bruto):
        return float(bruto), None
    if fator and _FATOR_PONTO.fullmatch(bruto):
        return float(bruto), None
    if _BRASILEIRO.fullmatch(bruto):
        return float(bruto.replace(".", "").replace(",", ".")), None
    if _PONTO_DECIMAL.fullmatch(bruto):
        return float(bruto), None
    if _SO_NUMERAL.fullmatch(bruto):
        return None, "ambiguo"
    return None, "ilegivel"


def _num(valor):
    """Numero, ou None (ilegivel ou ambiguo)."""
    return _ler(valor)[0]


def _ambiguo(campo, rotulo, valor):
    return _ap("valor_ambiguo" if campo != "total" else "total_ambiguo", rotulo, None, None,
               "o %s %r nao segue um formato de numero reconhecivel (por exemplo 1.000 ou "
               "1.234,56), e nao foi lido para nao ser lido errado: confira na planilha "
               "original. %s" % (campo, valor, {
                   "valor": "Esta parcela nao entra na soma, e a soma passa a nao poder ser "
                            "conferida",
                   "base": "A conferencia do fator desta parcela nao foi feita",
                   "fator": "A conferencia do fator desta parcela nao foi feita",
                   "total": "Sem o total nao ha como conferir a soma"}[campo]))


def _data(valor):
    if not isinstance(valor, str) or len(valor.strip()) < 10:
        return None
    b = valor.strip()
    try:
        return _dt.date(int(b[0:4]), int(b[5:7]), int(b[8:10]))
    except (ValueError, TypeError):
        return None


def _ap(tipo, parcela, medido, declarado, texto, dispositivo=None):
    ap = {"tipo": tipo, "estado": "a_conferir", "parcela": parcela, "o_que_diz": texto}
    if medido is not None:
        ap["medido"] = round(medido, 4)
    if declarado is not None:
        ap["declarado"] = round(declarado, 4)
    if medido is not None and declarado is not None:
        ap["diferenca"] = round(medido - declarado, 4)
    if dispositivo:
        ap["dispositivo"] = dispositivo
    return ap


def _em_centavos(diferenca, ind):
    'Produto arredondado a centavo como o PJe-Calc arredonda: meio centavo exato vai para o par'

    with localcontext() as contexto:
        contexto.prec = 700
        return float((Decimal(repr(diferenca)) * Decimal(repr(ind))).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def _finito(valor):
    """O proprio valor, ou None se a conta estourou: infinito nao e JSON nem informacao."""
    return valor if valor is not None and math.isfinite(valor) else None


def _destaques(parcelas, abate_pago):
    """As escolhas de DESTAQUES presentes nas parcelas, agrupadas por verba."""
    grupos = {}
    for i, p in enumerate(parcelas):
        valor = _num(p.get("valor")) if isinstance(p, dict) else None
        if valor is None:
            continue
        pago = _num(p.get("pago")) or 0.0
        presentes = {
            "fora_do_principal": p.get("compoe_principal") is False,
            "valor_digitado_a_mao": p.get("valor_informado") is True,
            "negativo_zerado": p.get("zera_negativo") is True and valor < pago,
            "negativo_abatido": (abate_pago and p.get("zera_negativo") is not True
                                 and valor < pago and pago > 0
                                 and p.get("compoe_principal") is not False),
            "mes_alterado": bool(_alteracoes(p)),
            "formula_incompleta": p.get("formula_incompleta") is True,
            "valor_dobrado": p.get("dobrado") is True,
        }
        rot = str(p.get("rotulo") or "parcela[%d]" % i)
        verba = str(p.get("verba") or rot)
        for tipo, texto in DESTAQUES:
            if not presentes.get(tipo):
                continue
            g = grupos.setdefault((tipo, verba), {"tipo": tipo, "verba": verba, "valor": 0.0,
                                                  "parcelas": [], "o_que_diz": texto})
            excesso = tipo in ("negativo_zerado", "negativo_abatido")
            g["valor"] = round(g["valor"] + (pago - valor if excesso else valor), 4)
            g["parcelas"].append(rot)
            if excesso:
                ind, anterior = _ler(p.get("indice"), fator=True)[0], g.get("valor_corrigido", 0.0)
                g["valor_corrigido"] = (None if None in (ind, anterior, _finito(pago - valor))
                                        else round(anterior + _em_centavos(pago - valor, ind), 2))
            if tipo == "mes_alterado":
                g.setdefault("alteracoes", []).extend(
                    dict(a, parcela=rot) for a in _alteracoes(p))
            if tipo == "valor_digitado_a_mao":
                base, fator = _num(p.get("base")), _ler(p.get("fator_da_formula"), fator=True)[0]
                anterior = g.get("valor_pela_formula", 0.0)
                g["valor_pela_formula"] = (None if None in (base, fator, anterior)
                                           else round(anterior + base * fator, 4))
    for g in grupos.values():
        for campo in ("valor", "valor_pela_formula", "valor_corrigido"):
            if _finito(g.get(campo, 0)) is None:
                del g[campo]
    return list(grupos.values())


def _alteracoes(p):
    lista = p.get("alteracoes")
    return [{"campo": a["campo"], "gerado": _dado_simples(a.get("gerado")),
             "atual": _dado_simples(a.get("atual"))}
            for a in lista if isinstance(a, dict) and isinstance(a.get("campo"), str)
            ] if isinstance(lista, list) else []


def _dado_simples(valor):
    return valor if isinstance(valor, bool) else _num(valor)


def _destaques_do_calculo(calculo):
    """Escolhas que nao moram numa parcela: o que ficou de fora dela, a prescricao e a multa."""
    textos, saida, grupos = dict(DESTAQUES), [], {}
    desativadas, sem_valor = calculo.get("ocorrencias_desativadas"), calculo.get("verbas_sem_valor")
    for oc in desativadas if isinstance(desativadas, list) else []:
        if not isinstance(oc, dict) or not oc.get("rotulo"):
            continue
        verba = str(oc.get("verba") or oc["rotulo"])
        g = grupos.setdefault(verba, {"tipo": "mes_desativado", "verba": verba, "valor": 0.0,
                                      "parcelas": [], "o_que_diz": textos["mes_desativado"]})
        g["parcelas"].append(str(oc["rotulo"]))
        valor = _num(oc.get("valor"))
        g["valor"] = None if None in (valor, g["valor"]) else round(g["valor"] + valor, 4)
    for g in grupos.values():
        if _finito(g["valor"]) is None:
            del g["valor"]
        saida.append(g)
    for verba in sem_valor if isinstance(sem_valor, list) else []:
        if isinstance(verba, str):
            saida.append({"tipo": "verba_sem_valor", "verba": verba, "valor": 0.0, "parcelas": [],
                          "o_que_diz": textos["verba_sem_valor"]})
    presc = calculo.get("prescricao")
    if isinstance(presc, dict):
        inicios = [_data(p.get("periodo_inicio")).isoformat() for p in calculo["parcelas"]
                   if isinstance(p, dict) and _data(p.get("periodo_inicio"))]
        meses = [m["mes"] for m in _meses_fgts(calculo)
                 if _num(m.get("base_verbas")) or _num(m.get("base_historico"))]
        for chave, quais in (("quinquenal", inicios), ("fgts", meses)):
            if presc.get(chave) is True:
                g = {"tipo": "prescricao_" + chave, "verba": "FGTS" if chave == "fgts" else "todas",
                     "parcelas": [], "o_que_diz": textos["prescricao_" + chave]}
                g.update({k: _data(presc[k]).isoformat() for k in ("admissao", "ajuizamento")
                          if _data(presc.get(k))})
                if quais:
                    g["comeca_em"] = min(quais)
                saida.append(g)
    fora = _num(calculo.get("aviso_fora_da_multa"))
    if fora and fora > 0:
        saida.append({"tipo": "aviso_fora_da_multa", "verba": "FGTS", "valor": round(fora, 4),
                      "parcelas": [], "o_que_diz": textos["aviso_fora_da_multa"]})
    return saida


def _meses_fgts(calculo):
    fgts = calculo.get("fgts")
    return [m for m in fgts if isinstance(m, dict) and isinstance(m.get("mes"), str)
            and _MES.fullmatch(m["mes"])] if isinstance(fgts, list) else []


def _mes_br(mes):
    return "%s/%s" % (mes[5:7], mes[0:4])


def _destaques_fgts(calculo):
    saida, meses = [], _meses_fgts(calculo)
    digitados = [(m["mes"], _num(m.get("base_historico")) or 0.0) for m in meses
                 if m.get("historico_digitado") is True]
    recolhidos = [(m["mes"], _num(m.get("recolhido"))) for m in meses if _num(m.get("recolhido"))]
    for tipo, itens in (("historico_fgts_digitado", digitados),
                        ("recolhido_fgts_abatido", recolhidos)):
        if itens:
            saida.append({"tipo": tipo, "verba": "FGTS",
                          "valor": _finito(round(sum(valor for _, valor in itens), 4)),
                          "parcelas": ["FGTS " + _mes_br(mes) for mes, _ in itens],
                          "o_que_diz": dict(DESTAQUES)[tipo]})
    return saida


def _conferir_base_fgts(calculo, tolerancia):
    '(apontamentos, avisos). A base que o documento declara no mes, contra as verbas que ele'


    declaradas = _meses_fgts(calculo)
    somas, quantas, ambiguos, sem_data = {}, {}, set(), False
    for p in calculo["parcelas"]:
        if not isinstance(p, dict) or p.get("incide_fgts") is not True:
            continue
        valor = _num(p.get("valor"))
        ini, fim = _data(p.get("periodo_inicio")), _data(p.get("periodo_fim"))
        if valor is None or ini is None:

            sem_data = True
            ambiguos.update(m["mes"] for m in declaradas)
            continue
        mes = ini.isoformat()[:7]
        ultimo = fim.isoformat()[:7] if fim else mes
        if p.get("fgts_mes") == mes:
            ultimo = mes
        if ultimo != mes or p.get("fgts_nao_medido") is True:

            ambiguos.update([mes, ultimo])
            ambiguos.update(m["mes"] for m in declaradas if mes <= m["mes"] <= ultimo)
            continue
        somas[mes] = somas.get(mes, 0.0) + max(valor - (_num(p.get("pago")) or 0.0), 0.0)
        quantas[mes] = quantas.get(mes, 0) + 1
    aps, com_base, vistos, repetidos = [], set(), set(), set()
    for m in declaradas:
        base, mes = _num(m.get("base_verbas")), m["mes"]
        if mes in vistos and mes not in repetidos:
            repetidos.add(mes)
            aps.append(_ap("competencia_fgts_repetida", "FGTS " + _mes_br(mes), None, None,
                           "o calculo traz este mes mais de uma vez no FGTS"))
        vistos.add(mes)
        if base is None:
            continue
        com_base.add(mes)
        if mes in ambiguos:
            continue
        if abs(somas.get(mes, 0.0) - base) > _folga_fgts(tolerancia, quantas.get(mes, 0)):
            aps.append(_ap("base_fgts_nao_bate", "FGTS " + _mes_br(mes), somas.get(mes, 0.0), base,
                           "a base do FGTS deste mes nao e a soma das verbas que o proprio calculo "
                           "marca com incidencia de FGTS (devido menos pago)"))
    sem_base = [mes for mes, soma in somas.items() if mes not in com_base and mes not in ambiguos
                and soma > _folga_fgts(tolerancia, quantas[mes])]
    return aps, _avisos_fgts(ambiguos, sem_base, sem_data)


def _folga_fgts(tolerancia, quantas):
    return tolerancia * math.sqrt(max(quantas, 1)) + 1e-6


def _avisos_fgts(ambiguos, sem_base, sem_data):
    avisos = []
    if ambiguos:
        avisos.append("A base do FGTS nao foi conferida em %s: ha verba com incidencia que nao se "
                      "consegue situar num mes so" % ", ".join(map(_mes_br, sorted(ambiguos))))
    elif sem_data:
        avisos.append("A base do FGTS nao foi conferida: ha verba com incidencia sem valor ou sem "
                      "data, e o calculo nao declara a base de mes nenhum")
    if sem_base:
        avisos.append("O calculo tem verba com incidencia, mas nao declara a base do FGTS em %s. "
                      "Pode ser escolha legitima (prescricao, por exemplo) ou FGTS que ficou de "
                      "fora: confira" % ", ".join(map(_mes_br, sorted(sem_base))))
    return avisos


def _acrescentar_destaques(saida, calculo, extras=()):
    """So acrescenta chave quando ha o que dizer: o contrato do JSON comum nao muda."""
    origem = calculo.get("origem")
    pjc = isinstance(origem, dict) and origem.get("formato") == "pjc"

    abate_pago = pjc or _num(calculo.get("total_corrigido")) is not None
    destaques = (_destaques(calculo["parcelas"], abate_pago) + _destaques_fgts(calculo)
                 + _destaques_do_calculo(calculo) + list(extras))
    if destaques:
        saida["destaques"] = destaques
    if pjc:
        sem_copia = _num(calculo.get("meses_sem_copia_do_gerado"))
        if sem_copia:
            saida["avisos"].append(AVISO_SEM_COPIA % sem_copia)
        saida["avisos"].append(AVISO_FORA_DO_PJC)
        if saida["estado"] == "auditado":
            saida["parcelas_com_fator_conferido"] = sum(
                1 for p in calculo["parcelas"] if isinstance(p, dict)
                and _num(p.get("base")) is not None
                and _ler(p.get("fator"), fator=True)[0] is not None)
    return saida


def auditar(calculo, autorizado=False, tolerancia=TOLERANCIA_PADRAO, hoje=None,
            registro_capacidades=None):
    'Apontamentos de coerencia interna. Nunca conclui, nunca recalcula.'



    motivos = []
    ficha_recusada = None
    if autorizado is not True:
        motivos.append(MOTIVO_DESLIGADO)
    try:
        exigir_ficha(CAPACIDADE, hoje=hoje, registro=registro_capacidades)
    except FichaRecusada as exc:
        ficha_recusada = exc.codigo
        motivos.append(exc.mensagem)
    if not isinstance(calculo, dict):
        motivos.append("calculo deve ser objeto")
    if not isinstance(tolerancia, (int, float)) or isinstance(tolerancia, bool):
        motivos.append("tolerancia deve ser numero")
    elif tolerancia < PISO_TOLERANCIA:
        motivos.append("tolerancia negativa: %r" % tolerancia)
    elif not tolerancia <= TETO_TOLERANCIA:
        motivos.append("tolerancia fora de escala: o maximo e %.0f" % TETO_TOLERANCIA)
    if motivos:
        recusa = {"schema_version": SCHEMA_VERSION, "estado": "recusado", "motivos": motivos}
        if ficha_recusada:
            recusa["ficha_recusada"] = ficha_recusada
        return recusa

    parcelas = calculo.get("parcelas")
    if not isinstance(parcelas, list) or not parcelas:
        return {"schema_version": SCHEMA_VERSION, "estado": "recusado",
                "motivos": ["`parcelas` deve ser lista nao vazia: sem parcela nao ha o que "
                            "conferir, e devolver 'nenhum apontamento' aqui seria dizer que "
                            "a conta fecha"]}

    aps = []
    soma = 0.0


    soma_corr = 0.0
    corr_legivel = True
    por_ocorrencia = calculo.get("corrigido_por_ocorrencia") is True
    bases = {}
    ini_ap = _data(calculo.get("periodo_inicio"))
    fim_ap = _data(calculo.get("periodo_fim"))

    for i, p in enumerate(parcelas):
        dita = p.get("rotulo") if isinstance(p, dict) else None
        rot = str(dita or "parcela[%d]" % i).strip() or "parcela[%d]" % i
        if not isinstance(p, dict):
            aps.append(_ap("parcela_ilegivel", rot, None, None,
                           "item da lista nao e objeto: nao ha como conferir"))
            continue
        valor, problema = _ler(p.get("valor"))
        if problema == "ambiguo":
            aps.append(_ambiguo("valor", rot, p.get("valor")))
            continue
        if valor is None:
            aps.append(_ap("valor_ilegivel", rot, None, None,
                           "valor ausente ou ilegivel: parcela sem valor nao entra na soma, "
                           "e a soma passa a nao poder ser conferida"))
            continue
        soma += valor
        pago, _ = _ler(p.get("pago"))
        ind, _ = _ler(p.get("indice"), fator=True)
        diferenca = valor - (pago or 0.0)
        if p.get("zera_negativo") is True:
            diferenca = max(diferenca, 0.0)
        if p.get("compoe_principal") is False:
            pass
        elif ind is None:
            corr_legivel = False
        else:


            soma_corr += _em_centavos(diferenca, ind) if por_ocorrencia else diferenca * ind


        base, prob_base = _ler(p.get("base"))
        fator, prob_fator = _ler(p.get("fator"), fator=True)
        for campo, prob in (("base", prob_base), ("fator", prob_fator)):
            if prob == "ambiguo":
                aps.append(_ambiguo(campo, rot, p.get(campo)))
        if base is not None and fator is not None:
            esperado = base * fator
            if abs(esperado - valor) > tolerancia:
                aps.append(_ap("fator_nao_bate", rot, esperado, valor,
                               "base x fator nao chega ao valor declarado da parcela"))


        nome_base = str(p.get("base_nome") or "").strip()
        if nome_base and base is not None:
            visto = bases.setdefault(nome_base, base)
            if abs(visto - base) > tolerancia:
                aps.append(_ap("base_divergente", rot, base, visto,
                               "a base '%s' aparece com dois valores diferentes no mesmo "
                               "calculo" % nome_base))


        pi, pf = _data(p.get("periodo_inicio")), _data(p.get("periodo_fim"))
        if pi and pf and pi > pf:
            aps.append(_ap("periodo_invertido", rot, None, None,
                           "o periodo da parcela comeca depois de terminar"))
        for rotulo_data, d in (("inicio", pi), ("fim", pf)):
            if d and ini_ap and d < ini_ap:
                aps.append(_ap("periodo_fora_da_apuracao", rot, None, None,
                               "o %s da parcela e anterior ao periodo de apuracao declarado "
                               "(%s)" % (rotulo_data, ini_ap.isoformat())))
            if d and fim_ap and d > fim_ap:
                aps.append(_ap("periodo_fora_da_apuracao", rot, None, None,
                               "o %s da parcela e posterior ao periodo de apuracao declarado "
                               "(%s)" % (rotulo_data, fim_ap.isoformat())))


        if p.get("desconto") is True and valor > 0:
            aps.append(_ap("sinal_contrario", rot, valor, None,
                           "declarada como DESCONTO e vem com valor positivo: somada assim, "
                           "ela aumenta o total em vez de reduzir"))
        if p.get("desconto") is False and valor < 0:
            aps.append(_ap("sinal_contrario", rot, valor, None,
                           "declarada como credito e vem com valor negativo"))



    folga = tolerancia * math.sqrt(max(len(parcelas), 1))
    total, prob_total = _ler(calculo.get("total"))
    total_corr, _ = _ler(calculo.get("total_corrigido"))
    if total_corr is not None:


        if not corr_legivel:
            aps.append(_ap("soma_corrigida_sem_indice", None, None, total_corr,
                           "ha parcela sem indice declarado: a soma do corrigido nao pode ser "
                           "conferida"))
        elif abs(soma_corr - total_corr) > folga:
            aps.append(_ap("soma_corrigida_nao_fecha", None, soma_corr, total_corr,
                           "(devido - pago) x indice declarado, somado, nao chega ao valor "
                           "corrigido declarado (folga de arredondamento admitida: %.4f)" % folga))
    if prob_total == "ambiguo":
        aps.append(_ambiguo("total", None, calculo.get("total")))
    elif total is None and total_corr is not None:
        pass
    elif total is None:
        aps.append(_ap("total_ausente", None, soma, None,
                       "o calculo nao declara total: sem ele nao ha como conferir a soma, e "
                       "a soma e a conferencia mais forte que existe"))
    else:
        if abs(soma - total) > folga:
            aps.append(_ap("soma_nao_fecha", None, soma, total,
                           "a soma das parcelas nao chega ao total declarado (folga de "
                           "arredondamento admitida: %.4f)" % folga))


    aps_fgts, avisos_fgts = _conferir_base_fgts(calculo, tolerancia)
    aps.extend(aps_fgts)
    fechamento, aps_fecho, avisos_fecho, extras = conferir_fechamento(calculo, tolerancia)
    aps.extend(aps_fecho)


    laudo = calculo.get("laudo")
    estrutura = []
    if isinstance(laudo, dict):
        for chave, descricao, dispositivo in ITENS_LAUDO:
            if not laudo.get(chave):
                estrutura.append({"item": chave, "estado": "a_conferir",
                                  "falta": descricao, "dispositivo": dispositivo})
    else:
        estrutura.append({"item": "(bloco `laudo` ausente)", "estado": "a_conferir",
                          "falta": "a conferencia estrutural nao foi pedida: sem o bloco "
                                   "`laudo`, os oito itens do CPC art. 473 e da NBC TP 01 "
                                   "(R2) item 58 nao foram verificados",
                          "dispositivo": "CPC, art. 473; NBC TP 01 (R2), item 58"})

    avisos = [AVISO_NAO_RECALCULA, AVISO_A_CONFERIR] + avisos_fgts + avisos_fecho
    saida = {
        "schema_version": SCHEMA_VERSION,
        "estado": "auditado",
        "parcelas_conferidas": len(parcelas),
        "soma_das_parcelas": round(soma, 4),
        "total_declarado": total,
        "total_corrigido_declarado": total_corr,
        "tolerancia_por_parcela": tolerancia,
        "apontamentos": aps,
        "estrutura_do_laudo": estrutura,
        "avisos": avisos,
    }
    if fechamento:
        saida["fechamento"] = fechamento
    return _acrescentar_destaques(saida, calculo, extras)









AVISO_COMPARA = ("A comparacao nao recalcula: a nossa conta vem da memoria do motor, anexada. A causa "
                 "apontada e PROVAVEL; quem conclui e o advogado, com o assistente tecnico.")


def _chave(p, i):
    for campo in ("chave", "competencia", "rotulo"):
        v = str((p or {}).get(campo) or "").strip().lower()
        if v:
            return re.sub(r"\s+", " ", v)
    return "parcela[%d]" % i


def _campo(p, nome, fator=False):
    """(numero, estado): `ok`, `ausente` ou `ilegivel`. Ilegivel nao pode passar por ausente."""
    if p.get(nome) is None:
        return None, "ausente"
    numero, problema = _ler(p.get(nome), fator=fator)
    return numero, ("ilegivel" if problema else "ok")


def _confrontar_pago(d, n, tolerancia):
    'Pago, indice e o parametro que zera negativo. (causas, campos a mostrar, nao comparados).'

    causas, campos, faltam = [], {}, []
    (pd, ed), (pn, en) = _campo(d, "pago"), _campo(n, "pago")
    if "ilegivel" in (ed, en):
        causas.append("pago_ilegivel")
    elif ed == en == "ok":
        if abs(pd - pn) > tolerancia:
            causas.append("pago_diferente")
            campos.update({"pago_deles": round(pd, 4), "pago_nosso": round(pn, 4)})
    elif pd or pn:
        faltam.append("pago")
    liquidos, negativo = [], False
    for p, pago in ((d, pd), (n, pn)):
        liquido = (_num(p.get("valor")) or 0.0) - (pago or 0.0)
        negativo = negativo or liquido < 0
        liquidos.append(max(liquido, 0.0) if p.get("zera_negativo") is True else liquido)
    zera_d, zera_n = d.get("zera_negativo") is True, n.get("zera_negativo") is True
    if negativo and ed == en == "ok" and zera_d != zera_n:
        causas.append("negativo_zerado_so_deles" if zera_d else "negativo_zerado_so_nosso")
    (a, ea), (b, eb) = _campo(d, "indice", True), _campo(n, "indice", True)
    if "ilegivel" in (ea, eb):
        causas.append("indice_ilegivel")
    elif ea == eb == "ok":
        if abs(a - b) * max(map(abs, liquidos)) > tolerancia:
            causas.append("indice_diferente")
            campos.update({"indice_deles": a, "indice_nosso": b})
    elif ea != eb:
        faltam.append("indice")
    return causas, campos, faltam


def _avisos_da_comparacao(deles, nosso, faltam):
    """`faltam`: {campo: [parcelas em que so um lado o declara]}."""
    sem_par = []
    for campo in ("pago", "indice"):
        nomes = faltam.get(campo)
        if nomes:
            sem_par.append("%s (%d parcela%s: %s%s)" % (
                campo, len(nomes), "s" if len(nomes) > 1 else "", ", ".join(nomes[:3]),
                " e outras" if len(nomes) > 3 else ""))
    brutas = deles.get("data_liquidacao"), nosso.get("data_liquidacao")
    a, b = map(_data, brutas)
    avisos = []
    if a and b and a != b:
        avisos.append("As duas contas foram liquidadas em datas diferentes (a deles em %s, a nossa "
                      "em %s): a correcao nao e comparavel sem igualar a data"
                      % (a.strftime("%d/%m/%Y"), b.strftime("%d/%m/%Y")))
    elif not (a and b) and any(x is not None for x in brutas):
        sem_par.append("data de liquidacao")
    if sem_par:
        avisos.append("NAO FOI COMPARADO, porque so um dos lados declara de forma legivel: %s. Ai, "
                      "parcela sem diferenca quer dizer mesmo valor devido, e nao mesmo resultado"
                      % ", ".join(sem_par))
    return avisos


def comparar(deles, nosso, autorizado=False, tolerancia=TOLERANCIA_PADRAO, hoje=None,
             registro_capacidades=None):
    """Diferencas parcela a parcela entre o calculo do outro lado e a nossa memoria. Nunca conclui."""
    trava = auditar({"parcelas": [{"valor": 0}]}, autorizado=autorizado, tolerancia=tolerancia,
                    hoje=hoje, registro_capacidades=registro_capacidades)
    if trava.get("estado") == "recusado":
        return trava
    lados = {}
    for nome, calc in (("deles", deles), ("nosso", nosso)):
        parcelas = calc.get("parcelas") if isinstance(calc, dict) else None
        if not isinstance(parcelas, list) or not parcelas:
            return {"schema_version": SCHEMA_VERSION, "estado": "recusado",
                    "motivos": ["`parcelas` do calculo %s deve ser lista nao vazia" % nome]}
        lados[nome] = {}
        for i, p in enumerate(parcelas):
            if isinstance(p, dict):
                lados[nome].setdefault(_chave(p, i), p)
    diferencas, iguais, faltam = [], 0, {}
    soma = {"deles": 0.0, "nosso": 0.0}
    fora = {"deles": 0.0, "nosso": 0.0}
    for k in list(lados["nosso"]) + [k for k in lados["deles"] if k not in lados["nosso"]]:
        d, n = lados["deles"].get(k), lados["nosso"].get(k)
        vd, vn = (_num(d.get("valor")) if d else None), (_num(n.get("valor")) if n else None)
        soma["deles"] += vd or 0.0
        soma["nosso"] += vn or 0.0
        so_eles_excluem = False
        if d and d.get("compoe_principal") is False:
            fora["deles"] += vd or 0.0
            so_eles_excluem = n is not None and n.get("compoe_principal") is not False
        if n and n.get("compoe_principal") is False:
            fora["nosso"] += vn or 0.0
        if d is None or n is None:
            causas = ["parcela_so_nossa" if d is None else "parcela_so_deles"]
            if d is not None and d.get("compoe_principal") is False:
                causas.append("fora_do_principal_deles")
            diferencas.append({"parcela": k, "estado": "a_conferir", "causa_provavel": causas,
                               "deles": vd, "nosso": vn})
            continue
        if vd is None or vn is None:
            diferencas.append({"parcela": k, "estado": "a_conferir", "causa_provavel": ["valor_ilegivel"],
                               "deles": vd, "nosso": vn})
            continue
        causas = ["fora_do_principal_deles"] if so_eles_excluem else []
        do_pagamento, campos, sem_par = _confrontar_pago(d, n, tolerancia)
        causas += do_pagamento
        for campo in sem_par:
            faltam.setdefault(campo, []).append(k)
        if abs(vd - vn) <= tolerancia:
            if causas:
                diferencas.append({"parcela": k, "estado": "a_conferir", "causa_provavel": causas,
                                   "deles": round(vd, 4), "nosso": round(vn, 4),
                                   "diferenca": round(vd - vn, 4), **campos})
            else:
                iguais += 1
            continue
        for campo, causa, eh_fator in (("base", "base_diferente", False), ("fator", "fator_ou_indice_diferente", True),
                                       ("juros", "juros_diferente", False)):
            a, b = _ler(d.get(campo), fator=eh_fator)[0], _ler(n.get(campo), fator=eh_fator)[0]
            if a is not None and b is not None and abs(a - b) > (1e-6 if eh_fator else tolerancia):
                causas.append(causa)
        if not [c for c in causas if c not in do_pagamento]:
            causas.append("arredondamento_provavel" if abs(vd - vn) <= tolerancia * 10 else "conta_diferente")
        diferencas.append({"parcela": k, "estado": "a_conferir", "causa_provavel": causas,
                           "deles": round(vd, 4), "nosso": round(vn, 4), "diferenca": round(vd - vn, 4),
                           **campos})
    nossas = list(lados["nosso"].items())
    idx = sorted({0, len(nossas) // 2, len(nossas) - 1})
    amostra = [{"parcela": nossas[i][0], **{c: nossas[i][1].get(c) for c in ("base", "fator", "juros", "valor")
                                           if nossas[i][1].get(c) is not None}} for i in idx]
    saida = {
        "schema_version": SCHEMA_VERSION, "estado": "comparado",
        "parcelas_iguais": iguais, "diferencas": diferencas,
        "total_deles": round(soma["deles"], 4), "total_nosso": round(soma["nosso"], 4),
        "diferenca_total": round(soma["deles"] - soma["nosso"], 4),
        "amostra_para_conferir_na_calculadora": amostra,
        "tolerancia_por_parcela": tolerancia, "avisos": [AVISO_COMPARA, AVISO_A_CONFERIR]
        + _avisos_da_comparacao(deles, nosso, faltam),
    }
    for lado in ("deles", "nosso"):
        if fora[lado]:
            saida["total_%s_no_principal" % lado] = round(soma[lado] - fora[lado], 4)
    return _acrescentar_destaques(saida, deles, conferir_fechamento(deles, tolerancia)[3])


def _json_limpo(valor):
    """A saida e sempre JSON valido em UTF-8: conta que estourou vira nulo, e caractere partido, `?`."""
    if isinstance(valor, float):
        return valor if math.isfinite(valor) else None
    if isinstance(valor, str):
        return valor.encode("utf-8", "replace").decode("utf-8")
    if isinstance(valor, dict):
        return {_json_limpo(k): _json_limpo(v) for k, v in valor.items()}
    return [_json_limpo(v) for v in valor] if isinstance(valor, (list, tuple)) else valor


def _ler_json(caminho):
    """(dado, None) ou (None, motivo). O motivo nao repete o caminho, que pode trazer nome de parte."""
    try:
        with io.open(caminho, encoding="utf-8") as arq:
            return json.load(arq), None
    except FileNotFoundError:
        return None, "arquivo ilegivel: nao foi encontrado"
    except OSError:
        return None, "arquivo ilegivel: nao foi possivel abri-lo"
    except (ValueError, RecursionError):
        return None, "arquivo ilegivel: nao e um JSON valido em UTF-8"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    origem = ap.add_mutually_exclusive_group(required=True)
    origem.add_argument("--arquivo", help="JSON com o calculo da outra parte")
    origem.add_argument("--pjc", help="arquivo .PJC exportado do PJe-Calc (calculo liquidado), "
                                      "lido por leitor_pjc.py")
    ap.add_argument("--comparar-com", dest="comparar_com",
                    help="JSON com a NOSSA memoria de calculo (parcelas), feita por um motor do plugin")
    ap.add_argument("--tolerancia", type=float, default=TOLERANCIA_PADRAO)
    args = ap.parse_args(argv)
    if args.pjc is not None:


        travas = []
        if os.environ.get(VARIAVEL_AMBIENTE) != "1":
            travas.append(MOTIVO_DESLIGADO)
        try:
            exigir_ficha(CAPACIDADE)
        except FichaRecusada as exc:
            travas.append(exc.mensagem)
            recusa_ficha = exc.codigo
        else:
            recusa_ficha = None
        if travas:
            saida = {"schema_version": SCHEMA_VERSION, "estado": "recusado", "motivos": travas}
            if recusa_ficha:
                saida["ficha_recusada"] = recusa_ficha
            print(json.dumps(saida, ensure_ascii=False))
            return 2
        import leitor_pjc
        try:
            dado = leitor_pjc.ler_pjc(args.pjc)
        except leitor_pjc.PjcRecusado as exc:
            print(json.dumps({"schema_version": SCHEMA_VERSION, "estado": "recusado",
                              "recusa": exc.codigo, "motivos": [exc.mensagem]},
                             ensure_ascii=False))
            return 2
    problema = problema_nosso = nosso = None
    if args.pjc is None:
        dado, problema = _ler_json(args.arquivo)
    if args.comparar_com:
        nosso, problema_nosso = _ler_json(args.comparar_com)
    if problema or problema_nosso:
        print(json.dumps({"schema_version": SCHEMA_VERSION, "estado": "recusado",
                          "motivos": [m for m in (problema, problema_nosso) if m]},
                         ensure_ascii=False))
        return 2
    if args.comparar_com:
        r = comparar(dado, nosso, autorizado=os.environ.get(VARIAVEL_AMBIENTE) == "1",
                     tolerancia=args.tolerancia)
        print(json.dumps(_json_limpo(r), ensure_ascii=False, indent=2, allow_nan=False))
        if r["estado"] != "comparado":
            return 2
        return 1 if r["diferencas"] else 0
    r = auditar(dado, autorizado=os.environ.get(VARIAVEL_AMBIENTE) == "1",
                tolerancia=args.tolerancia)
    print(json.dumps(_json_limpo(r), ensure_ascii=False, indent=2, allow_nan=False))
    if r["estado"] != "auditado":
        return 2
    pendente_no_laudo = args.pjc is None and r["estrutura_do_laudo"]
    return 1 if (r["apontamentos"] or pendente_no_laudo) else 0


if __name__ == "__main__":
    for _fluxo_utf8 in (sys.stdout, sys.stderr):
        try:
            _fluxo_utf8.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main())

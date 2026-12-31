#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""conferencia_stj.py — conferência das citações de julgado do STJ pela evidência que o Zetema devolve.

O Zetema é a fonte de evidência; o Dissero NÃO coleta no STJ (nada de coletor próprio, de navegador de reserva
ou de contorno de bloqueio). Este módulo faz só duas coisas, as duas determinísticas:

1. `pedido`: agrupa as citações do plano por julgado e monta o que vai ao Zetema, UMA consulta por julgado no
   lote, só com identificadores (classe, número, registro, órgão, relator, datas). Nunca o trecho, a frase da
   peça, nome de parte ou fato do caso.
2. `interpretar`: lê a resposta do Zetema e decide, por TRECHO, o estado da conferência, comparando cada passagem
   transcrita na peça com o texto oficial lido aqui, localmente:

   trecho_verificado                  identidade inequívoca + inteiro teor lido + passagem idêntica ao texto
   identidade_conferida               identidade inequívoca + inteiro teor lido, e a peça não transcreve trecho
   inteiro_teor_indisponivel_no_lote  julgado localizado (metadado, ementa ou resumo), sem o inteiro teor
   trecho_nao_confirmado              inteiro teor lido, e ele não sustenta a passagem (valor, percentual ou
                                      palavra divergente conta como não sustentada)
   trecho_com_omissao_a_conferir      inteiro teor lido, as partes transcritas estão nele, mas o corte («(...)»)
                                      omite negação ou ressalva, passa do teto da lacuna ou deixa fragmento curto
                                      demais para localizar a passagem: o advogado confere o trecho omitido
   identidade_ambigua                 mais de um julgado distinto casa com a citação, ou o único diverge dela
   fonte_indisponivel                 bloqueio, desafio anti-robô, limite de taxa, erro temporário
   sem_resultado                      a busca correu e não achou; NÃO prova ausência (a cobertura vai junto)

   O campo `teor` do JSON do catálogo é resumo do desfecho, NÃO inteiro teor: sozinho, ele só localiza o julgado.
   Registros repetidos (o mesmo conteúdo em JSONs com IDs diferentes, medido na edição de 03/12/2026) contam uma
   vez: duplicata não é ambiguidade.

O veredito de cada citação (o que libera ou segura a peça) sai no formato que `verificacao_citacoes.registrar`
aceita, com `estado_conferencia` por extenso. Citação com mais de uma passagem ao mesmo julgado: cada passagem é
conferida em separado, e a citação fica com o pior estado entre elas.

Contrato com o Zetema (o que ele precisa devolver): docs/CONTRATO-ZETEMA-STJ-INTEGRAS.md.

Uso:
  python conferencia_stj.py pedido      --citacoes C.json            > pedido.json
  python conferencia_stj.py interpretar --citacoes C.json --resposta R.json
`--citacoes` aceita a lista de citações do plano (`VERIFICACAO_CITACOES.json`, chave `citacoes`) ou a lista solta."""
import argparse
import difflib
import hashlib
import json
import re
import sys
import unicodedata

SCHEMA_PEDIDO = "dsr.conferencia_stj.pedido.v1"
SCHEMA_RESPOSTA = "zetema.stj_evidencias.v1"
SCHEMA_RESULTADO = "dsr.conferencia_stj.resultado.v1"

TRECHO_VERIFICADO = "trecho_verificado"
IDENTIDADE_CONFERIDA = "identidade_conferida"
TEOR_FORA_DO_LOTE = "inteiro_teor_indisponivel_no_lote"
TRECHO_NAO_CONFIRMADO = "trecho_nao_confirmado"
TRECHO_COM_OMISSAO = "trecho_com_omissao_a_conferir"
IDENTIDADE_AMBIGUA = "identidade_ambigua"
FONTE_INDISPONIVEL = "fonte_indisponivel"
SEM_RESULTADO = "sem_resultado"
ESTADOS = (TRECHO_VERIFICADO, IDENTIDADE_CONFERIDA, TEOR_FORA_DO_LOTE, TRECHO_NAO_CONFIRMADO,
           IDENTIDADE_AMBIGUA, FONTE_INDISPONIVEL, SEM_RESULTADO, TRECHO_COM_OMISSAO)

_GRAVIDADE = {TRECHO_NAO_CONFIRMADO: 0, IDENTIDADE_AMBIGUA: 1, FONTE_INDISPONIVEL: 2, SEM_RESULTADO: 3,
              TEOR_FORA_DO_LOTE: 4, IDENTIDADE_CONFERIDA: 5, TRECHO_VERIFICADO: 6,

              TRECHO_COM_OMISSAO: 0.5}

VEREDITO_DO_ESTADO = {
    TRECHO_VERIFICADO: ("CONFIRMADO", ""),
    IDENTIDADE_CONFERIDA: ("CONFIRMADO", ""),
    TEOR_FORA_DO_LOTE: ("PARCIAL", "inteiro_teor_nao_verificado"),
    TRECHO_NAO_CONFIRMADO: ("NAO_CONFIRMADO", "trecho_nao_confirmado"),


    TRECHO_COM_OMISSAO: ("NAO_CONFIRMADO", "trecho_nao_confirmado"),
    IDENTIDADE_AMBIGUA: ("PARCIAL", "candidatos_multiplos"),
    FONTE_INDISPONIVEL: ("INDISPONIVEL", "fonte_indisponivel"),
    SEM_RESULTADO: ("INDISPONIVEL", "fora_do_recorte"),
}

BUSCA_CONCLUIDA = "concluida"
BUSCA_PARCIAL = "parcial"
BUSCAS_DE_FALHA = ("bloqueada", "erro_temporario", "indisponivel")
REASON_CODES_DE_FALHA = ("denied_401_403", "challenge", "rate_limited", "upstream_5xx", "timeout")


CAMPOS_DO_PEDIDO = ("classe", "numero", "registro", "orgao", "relator", "data_julgamento", "data_publicacao")
TRECHO_MINIMO = 20
_RX_REGISTRO = re.compile(r"\b(\d{4})/(\d{5,8})-(\d)\b")
_RX_SHA256 = re.compile(r"[0-9a-f]{64}")


class Recusa(Exception):
    pass




def _s(x):
    return isinstance(x, str) and bool(x.strip())


def _digitos(x):
    return re.sub(r"\D", "", str(x or ""))


def _classe(x):
    return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore")
                  .decode().lower())


def _numero(x):
    return _digitos(str(x or "").split("/")[0]).lstrip("0")


def _nome(x):
    t = unicodedata.normalize("NFKD", str(x or "")).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"\b(?:min(?:istr[oa])?|rel(?:ator[a]?)?|des)\b\.?", " ", t)
    return " ".join(re.findall(r"[a-z0-9]+", t))


def _orgao(x):
    t = _nome(x)
    for ext, num in (("primeira", "1"), ("segunda", "2"), ("terceira", "3"), ("quarta", "4"),
                     ("quinta", "5"), ("sexta", "6")):
        t = re.sub(r"\b" + ext + r"\b", num, t)
    return re.sub(r"\b(\d)\s*a\b", r"\1", t)


def _data(x):
    d = _digitos(x)
    if len(d) == 8 and re.match(r"\d{4}-", str(x)):
        return d
    if len(d) == 8:
        return d[4:] + d[2:4] + d[:2]
    return d


def chave_do_julgado(ref):
    'A chave do julgado: classe + número (sem UF, sem zeros à esquerda). Duas citações ao mesmo REsp, com'

    return f"{_classe(ref.get('classe'))}:{_numero(ref.get('numero'))}"


def _ref(c):
    return c.get("referencia") if isinstance(c.get("referencia"), dict) else c


def _eh_stj(c):
    r = _ref(c)
    return (c.get("tipo") in (None, "julgado")) and str(r.get("tribunal") or "STJ").upper() == "STJ" \
        and _s(r.get("classe")) and _s(_numero(r.get("numero")))




_RX_ASPAS = re.compile(r"“([^”]{%d,})”|\"([^\"]{%d,})\"|«([^»]{%d,})»" % ((TRECHO_MINIMO,) * 3))


_MARCA_DE_CORTE = r"(?:\(\s*(?:(?:\.\s*){3}|…\s*)\)|\[\s*(?:(?:\.\s*){3}|…\s*)\]|(?:\.\s*){3}|…)"



_RX_CORTE_DE_LIGACAO = re.compile(_MARCA_DE_CORTE + r"|[\[(]\s*omissis\s*[\])]", re.I)
_RX_NOTA_DE_QUEM_CITA = re.compile(
    r"\(\s*(?:grifei|grifamos|grifou-se|grifo nosso|grifos nossos|destaquei|destacamos|sic)\s*\)", re.I)
TETO_LIGACAO = 60


def _so_corte(entre):
    """O intervalo entre duas passagens entre aspas é só marca de corte (ao menos uma) e pontuação?"""
    if len(entre) > TETO_LIGACAO:
        return False
    resto, marcas = _RX_CORTE_DE_LIGACAO.subn(" ", entre)
    if not marcas:
        return False
    resto = _RX_NOTA_DE_QUEM_CITA.sub(" ", resto)
    return not any(ch.isalpha() or ch.isdecimal() for ch in resto)


def trechos_da_citacao(c):
    'Cada passagem que a peça atribui ao julgado, uma por ocorrência (sem repetir). O plano guarda só a'

    vistos, out = set(), []

    def add(t):
        t = " ".join(str(t or "").split())
        if len(t) >= TRECHO_MINIMO and _norm(t) not in vistos:
            vistos.add(_norm(t))
            out.append(t)
    add(c.get("transcricao"))
    for oc in c.get("ocorrencias") or []:
        if isinstance(oc, dict):
            frase = str(oc.get("frase") or "")


            grupo, fim_anterior = [], None
            for m in _RX_ASPAS.finditer(frase):
                t = next(g for g in m.groups() if g)
                if grupo and _so_corte(frase[fim_anterior:m.start()]):
                    grupo.append(t)
                else:
                    if grupo:
                        add(" (...) ".join(grupo))
                    grupo = [t]
                fim_anterior = m.end()
            if grupo:
                add(" (...) ".join(grupo))
    for t in c.get("trechos") or []:
        add(t)
    return out




def pedido(citacoes):
    """Agrupa por julgado e devolve o pedido ao Zetema (só identificadores) e o mapa julgado -> citações."""
    julgados, mapa = {}, {}
    for c in citacoes:
        if not isinstance(c, dict) or not _eh_stj(c):
            continue
        r = _ref(c)
        k = chave_do_julgado(r)
        item = julgados.setdefault(k, {"chave": k})
        for campo in CAMPOS_DO_PEDIDO:
            v = r.get(campo)
            if _s(v) and not _s(item.get(campo)):
                item[campo] = " ".join(v.split())
        if not _s(item.get("registro")):
            m = _RX_REGISTRO.search(str(r.get("texto") or ""))
            if m:
                item["registro"] = m.group(0)
        mapa.setdefault(k, []).append(c.get("id"))
    return {"schema": SCHEMA_PEDIDO, "tribunal": "STJ", "julgados": list(julgados.values())}, mapa




_ASPAS = dict.fromkeys(map(ord, "“”„‟«»″"), '"')
_ASPAS.update(dict.fromkeys(map(ord, "‘’‚‛′"), "'"))
_ASPAS.update(dict.fromkeys(map(ord, "‐‑‒–—―"), "-"))
_ASPAS[0x00AD] = None
_RX_CORTE = re.compile(r"\s*" + _MARCA_DE_CORTE + r"\s*")


_TRAVESSAO = "\ue000"
_COM_TRAVESSAO = dict(_ASPAS)
_COM_TRAVESSAO.update(dict.fromkeys(map(ord, "–—―"), _TRAVESSAO))


def _norm(s, travessao=False):
    'Forma de comparação: só o que não muda o sentido. Espaço em branco colapsado, aspas e traços'


    s = unicodedata.normalize("NFC", str(s or "")).translate(_COM_TRAVESSAO if travessao else _ASPAS)
    s = re.sub(r"(\w)[-\ue000]\s*\n\s*(\w)", r"\1\2", s)
    return " ".join(s.split())


def _frouxa(s):
    s = unicodedata.normalize("NFKD", _norm(s)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9%]+", s))


def _fragmentos(trecho):
    'As partes da transcrição entre as marcas de corte. A parte de menos de três caracteres sem letra (pontuação'



    return [f for f in (x.strip(" ,;") for x in _RX_CORTE.split(_norm(trecho)))
            if len(f) >= 3 or any(ch.isalpha() for ch in f)]






TETO_LACUNA = 400

ANCORA_MIN_CARACTERES = 12
ANCORA_MIN_PALAVRAS = 3




_RX_MUDA_SENTIDO = re.compile(
    r"\b(?:nao|nem|nunca|jamais|nenhum|nenhuma|ninguem|sem|inexist\w*|salvo|exceto|excetuad\w*|ressalva\w*"
    r"|desde que|a menos que|a nao ser|contanto que|apenas|somente|so|mas|porem|contudo|todavia|entretanto"
    r"|no entanto|embora|ainda que|afast\w*|descab\w*|incabiv\w*|improced\w*|indefer\w*|neg(?:a|ou|ad[oa]|ar|am)"
    r"|vedad\w*|rejeit\w*|tampouco|inviav\w*|impossiv\w*|falt(?:a|ou|am|ando|aram)|ausen\w*|deix(?:a|ou|am|aram) de"
    r"|excec\w*|equivoc\w*|indevid\w*|ilegitim\w*|inadmiss\w*|inaplic\w*|improv\w*|incab\w*)\b")
MOTIVO_OMISSAO = {
    "negacao_ou_ressalva": "o trecho omitido traz negação ou ressalva",
    "lacuna_extensa": f"o corte salta mais de {TETO_LACUNA} caracteres do texto oficial",
    "fragmento_curto": "há fragmento curto demais para localizar a passagem no texto oficial",
}



TETO_INOCUO = 160
_RX_TOKEN_INOCUO = re.compile(
    r"(?:art|arts|artigo|artigos|inc|inciso|incisos|par|paragrafo|paragrafos|unico|caput"
    r"|alinea|alineas|item|itens|lei|leis|decreto|lc|ec|mp|n|no|nos|na|nas|do|da|dos|das|de|e|c|cc|termos|forma"
    r"|conforme|cf|crfb|cpc|cpp|cp|cdc|clt|ctn|lindb|eca|fls|fl|norma)")


_RX_MARCA_DE_DISPOSITIVO = re.compile(r"art|arts|artigo|artigos|lei|leis|decreto|lc|ec|mp|fls|fl")


_RX_NUMERO = re.compile(r"\d+[a-z]?")
_RX_ROMANO = re.compile(r"(?=[ivxlcdm])m{0,3}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})")
_RX_ABRE_NUMERACAO = re.compile(r"art|arts|artigo|artigos|inc|inciso|incisos|par|paragrafo|paragrafos|alinea|alineas"
                                r"|item|itens|lei|leis|decreto|lc|ec|mp|fls|fl")
_SEGUE_NUMERACAO = frozenset(("n", "no", "e", "c", "cc"))


_RX_DIPLOMA = re.compile(
    r"\b(?:codigo de defesa do consumidor|codigo de processo (?:civil|penal)|codigo (?:civil|penal)"
    r"|codigo tributario nacional|constituicao(?: da republica)?(?: federal)?)\b")

_RX_ANO_DO_DIPLOMA = re.compile(
    r"\b(crfb|cpc|cpp|cp|cdc|clt|ctn|lindb|eca|cc|cf)\s*/\s*(?:(?:19|20)\d\d|\d\d)\b", re.I)

_PARTICULAS = frozenset(("e", "de", "do", "da", "dos", "das", "no", "na", "nos", "nas", "n", "c"))


def _omissao_inocua(omitido):
    'O trecho omitido é só pontuação, ou só referência a dispositivo legal (com a marca do dispositivo e o'


    if len(omitido) > TETO_INOCUO:
        return False
    ts = _RX_DIPLOMA.sub(" norma ", _frouxa(_RX_ANO_DO_DIPLOMA.sub(r"\1", _norm(omitido)))).split()
    if not ts:
        return True
    for w in re.findall(r"[^\W\d_]+", _norm(omitido).lower()):
        w = w.replace("º", "").replace("ª", "")
        if w and _frouxa(w) in _PARTICULAS and w != _frouxa(w):
            return False
    numerando = False
    for t in ts:
        if _RX_NUMERO.fullmatch(t) or (_RX_ROMANO.fullmatch(t) and t not in _SEGUE_NUMERACAO):
            if not numerando:
                return False
        elif _RX_ABRE_NUMERACAO.fullmatch(t):
            numerando = True
        elif not _RX_TOKEN_INOCUO.fullmatch(t):
            return False
        elif t not in _SEGUE_NUMERACAO:
            numerando = False
    return any(_RX_MARCA_DE_DISPOSITIVO.fullmatch(t) for t in ts) and any(t[0].isdigit() for t in ts)








def _em_fronteira(frag, texto_n, i, texto_t=None):
    fim = i + len(frag)
    antes = (texto_t or texto_n)[i - 1] if i > 0 else " "
    depois = texto_n[fim] if fim < len(texto_n) else " "
    return (not (frag[0].isalnum() and (antes.isalnum() or antes == "-"))
            and not (frag[-1].isalnum() and depois.isalnum()))


def _achar(frag, texto_n, pos=0, ate=None, texto_t=None):
    """A primeira ocorrência do fragmento a partir de `pos` (antes de `ate`) que fica em fronteira de palavra, ou -1."""
    lim = len(texto_n) if ate is None else ate
    i = texto_n.find(frag, pos, lim)
    while i >= 0 and not _em_fronteira(frag, texto_n, i, texto_t):
        i = texto_n.find(frag, i + 1, lim)
    return i


def _ancora_fraca(frag):
    return len(frag) < ANCORA_MIN_CARACTERES or len(frag.split()) < ANCORA_MIN_PALAVRAS


def _omissoes(frags, spans, texto_n):
    '(a conferir, a ler). `a conferir`: os cortes que seguram o trecho como não confirmado'




    out, ler = [], []
    for i in range(len(spans) - 1):
        omitido = texto_n[spans[i][1]:spans[i + 1][0]].strip()
        motivos = []
        if _RX_MUDA_SENTIDO.search(_frouxa(omitido)):
            motivos.append("negacao_ou_ressalva")
        if len(omitido) > TETO_LACUNA:
            motivos.append("lacuna_extensa")
        if _ancora_fraca(frags[i]) or _ancora_fraca(frags[i + 1]):
            motivos.append("fragmento_curto")
        if motivos:

            out.append({"omitido": omitido[:600], "caracteres": len(omitido), "motivos": motivos})
        elif not _omissao_inocua(omitido):
            ler.append({"omitido": omitido[:600], "caracteres": len(omitido)})
    return out, ler


def _linha_de(texto, pos):
    return texto.count("\n", 0, pos) + 1


_RX_NUMERICO = re.compile(r"\d")


def _melhor_janela(frag, texto_n):
    """A passagem do texto oficial mais parecida com o fragmento (para dizer ao advogado o que diverge)."""
    tf = frag.split()
    tt = texto_n.split()
    if not tf or not tt:
        return None, 0.0
    n = len(tf)
    ancoras = [w for w in tf if len(w) >= 5 and not _RX_NUMERICO.search(w)] or tf
    starts = set()
    for i, w in enumerate(tt):
        for j, a in enumerate(ancoras[:8]):
            if w == a:
                starts.add(max(0, i - tf.index(a)))
        if len(starts) > 400:
            break
    melhor, nota = None, 0.0
    for st in sorted(starts):
        jan = tt[st:st + n]
        r = difflib.SequenceMatcher(None, tf, jan, autojunk=False).ratio()
        if r > nota:
            melhor, nota = jan, r
    return melhor, nota


def _divergencias(frag, janela):
    out = []
    tf = frag.split()
    janela = list(janela)


    if janela and tf and janela[-1] != tf[-1] and janela[-1].rstrip(",;:.") == tf[-1]:
        janela[-1] = tf[-1]
    sm = difflib.SequenceMatcher(None, tf, janela, autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            continue
        peca, fonte = " ".join(tf[i1:i2]), " ".join(janela[j1:j2])
        out.append({"campo": "trecho", "peca": peca or "(nada)", "fonte": fonte or "(nada)",
                    "numerica": bool(_RX_NUMERICO.search(peca + fonte))})
    out.sort(key=lambda d: not d["numerica"])
    return out


def comparar_trecho(trecho, texto):
    '{"confere": bool, "localizacao": {...} | None, "divergencias": [...], "so_forma": bool, "omissoes": [...]}.'




    texto_n = _norm(texto)
    texto_t = _norm(texto, travessao=True)
    if len(texto_t) != len(texto_n):
        texto_t = None
    pos, primeira = 0, None
    frags = _fragmentos(trecho)
    spans = []
    if not frags:
        return {"confere": False, "localizacao": None, "divergencias": [], "so_forma": False}
    for f in frags:
        i = _achar(f, texto_n, pos, texto_t=texto_t)
        if i < 0:
            so_forma = _frouxa(f) in _frouxa(texto_n[pos:])
            jan, nota = _melhor_janela(f, texto_n[pos:])
            divs = _divergencias(f, jan) if jan and nota >= 0.5 else []
            if not divs:
                divs = [{"campo": "trecho", "peca": f, "fonte": "", "numerica": bool(_RX_NUMERICO.search(f))}]
            return {"confere": False, "localizacao": None, "divergencias": divs, "so_forma": so_forma}
        if primeira is None:
            primeira = i
        pos = i + len(f)
        spans.append((i, pos))
    if len(spans) > 1:

        perto, prox = spans[0][0], _achar(frags[0], texto_n, spans[0][0] + 1, spans[1][0], texto_t)
        while prox >= 0:
            perto, prox = prox, _achar(frags[0], texto_n, prox + 1, spans[1][0], texto_t)
        if perto > spans[0][0]:
            spans[0] = (perto, perto + len(frags[0]))
            primeira = perto
    omissoes, cortes = _omissoes(frags, spans, texto_n)
    if omissoes:
        return {"confere": False, "localizacao": None, "divergencias": [], "so_forma": False, "omissoes": omissoes}

    bruto = str(texto)
    ini = bruto.find(frags[0][:40])
    loc = {"caractere": primeira, "linha": _linha_de(bruto, ini) if ini >= 0 else None}
    out = {"confere": True, "localizacao": loc, "divergencias": [], "so_forma": False}
    if cortes:

        out["cortes"] = cortes
    return out




def _conteudo(reg):
    base = {k: reg.get(k) for k in ("classe", "numero", "registro", "orgao", "relator", "data_julgamento",
                                    "data_publicacao", "ementa", "resumo_desfecho")}
    return hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _distintos(registros):
    """Dedup: o mesmo documento do lote (SeqDocumento) ou o mesmo conteúdo em recursos diferentes é UM julgado."""
    vistos, out = {}, []
    for reg in registros:
        if not isinstance(reg, dict):
            continue
        k = ("seq", str(reg["seq_documento"])) if _s(str(reg.get("seq_documento") or "")) else \
            ("sha", reg.get("conteudo_sha256") or _conteudo(reg))
        k2 = ("sha", reg.get("conteudo_sha256") or _conteudo(reg))
        if k in vistos or k2 in vistos:
            ant = vistos.get(k) or vistos.get(k2)

            if _integra_lida(reg) and not _integra_lida(ant):
                out[out.index(ant)] = reg
                vistos[k] = vistos[k2] = reg
            continue
        vistos[k] = vistos[k2] = reg
        out.append(reg)
    return out


def _integra_lida(reg):
    it = (reg or {}).get("integra") if isinstance((reg or {}).get("integra"), dict) else {}
    return bool(it.get("disponivel")) and it.get("evidence_basis") == "acervo_integras" and _s(it.get("texto")) \
        and _s(str(reg.get("seq_documento") or ""))


def _integra_completa(reg):
    it = reg.get("integra") or {}
    return _integra_lida(reg) and it.get("texto_completo", True) is not False


def _discrepancias(ref, reg):
    """O que a citação afirma e o registro desmente (só campos que os dois trazem)."""
    out = []
    if _s(ref.get("registro")) and _s(reg.get("registro")) and _digitos(ref["registro"]) != _digitos(reg["registro"]):
        out.append(("registro", ref["registro"], reg["registro"]))
    if _s(ref.get("orgao")) and _s(reg.get("orgao")) and _orgao(ref["orgao"]) != _orgao(reg["orgao"]):
        out.append(("órgão julgador", ref["orgao"], reg["orgao"]))
    if _s(ref.get("relator")) and _s(reg.get("relator")):
        a, b = set(_nome(ref["relator"]).split()), set(_nome(reg["relator"]).split())
        if not (a and b and (a <= b or b <= a)):
            out.append(("relator", ref["relator"], reg["relator"]))
    for campo, rot in (("data_julgamento", "data do julgamento"), ("data_publicacao", "data da publicação")):
        if _s(ref.get(campo)) and _s(reg.get(campo)) and _data(ref[campo]) != _data(reg[campo]):
            out.append((rot, ref[campo], reg[campo]))
    return out


def _candidato(reg):
    partes = [f"{reg.get('classe') or ''} {reg.get('numero') or ''}".strip()]
    for campo in ("orgao", "relator", "data_julgamento"):
        if _s(reg.get(campo)):
            partes.append(str(reg[campo]).strip())
    if _s(str(reg.get("seq_documento") or "")):
        partes.append(f"documento {reg['seq_documento']} do lote")
    return ", ".join(p for p in partes if p)


def resolver_julgado(ref, resp_j):
    """Estado do JULGADO (antes dos trechos): (estado, registro | None, detalhe)."""
    busca = resp_j.get("busca") if isinstance(resp_j.get("busca"), dict) else {}
    estado_b = busca.get("estado")
    cobertura = busca.get("cobertura") if isinstance(busca.get("cobertura"), dict) else {}
    if estado_b in BUSCAS_DE_FALHA or busca.get("reason_code") in REASON_CODES_DE_FALHA:
        return FONTE_INDISPONIVEL, None, {"motivo": busca.get("reason_code") or estado_b,
                                          "mensagem": busca.get("mensagem") or ""}
    if estado_b not in (BUSCA_CONCLUIDA, BUSCA_PARCIAL):

        return FONTE_INDISPONIVEL, None, {"motivo": "resposta_sem_estado_da_busca", "mensagem": ""}
    regs = [r for r in _distintos(resp_j.get("registros") or [])
            if _classe(r.get("classe")) == _classe(ref.get("classe"))
            and _numero(r.get("numero")) == _numero(ref.get("numero"))]
    if not regs:
        return SEM_RESULTADO, None, {"parcial": estado_b == BUSCA_PARCIAL or cobertura.get("completa") is not True,
                                     "cobertura": cobertura}

    sem_conflito = [r for r in regs if not _discrepancias(ref, r)]
    if len(sem_conflito) == 1:
        return None, sem_conflito[0], {"cobertura": cobertura}
    endereco = next((r.get("recurso_url") for r in regs if _s(r.get("recurso_url"))), "")
    if len(sem_conflito) > 1:
        return IDENTIDADE_AMBIGUA, None, {"candidatos": [_candidato(r) for r in sem_conflito], "endereco": endereco}
    if len(regs) == 1:
        return IDENTIDADE_AMBIGUA, None, {"candidatos": [_candidato(regs[0])], "endereco": endereco,
                                          "discrepancias": _discrepancias(ref, regs[0])}
    return IDENTIDADE_AMBIGUA, None, {"candidatos": [_candidato(r) for r in regs], "endereco": endereco}


def _estado_trecho(trecho, reg):
    if not _integra_lida(reg):
        return TEOR_FORA_DO_LOTE, {"motivo": "sem_integra_no_lote"}
    cmp_ = comparar_trecho(trecho, reg["integra"]["texto"])
    if cmp_["confere"]:
        return TRECHO_VERIFICADO, cmp_
    if cmp_.get("omissoes"):

        return TRECHO_COM_OMISSAO, cmp_
    if not _integra_completa(reg):

        return TEOR_FORA_DO_LOTE, {"motivo": "integra_recebida_incompleta"}
    return TRECHO_NAO_CONFIRMADO, cmp_




def _rotulo(ref):
    return " ".join(x for x in (str(ref.get("classe") or ""), str(ref.get("numero") or "")) if x).strip()


def _fonte_verificavel(reg):
    it = reg.get("integra") or {}
    return {"endereco": reg.get("recurso_url") or it.get("zip_url") or "",
            "recurso": str(reg.get("recurso_id") or ""),
            "documento": str(reg.get("seq_documento") or ""),
            "arquivo": str(it.get("arquivo") or ""),
            "edicao": str(reg.get("edicao") or ""),
            "sha256": str(it.get("sha256") or "")}


def _ressalva_dos_cortes(cortes, com_omitido=True):
    "A ressalva do trecho verificado cujo corte omite texto que não é inócuo, ou ''. O advogado lê o omitido,"

    if not cortes:
        return ""
    fecho = "confira se o trecho omitido não muda o sentido da passagem (as partes transcritas conferem)"
    if not com_omitido:
        return f"o corte da transcrição omite trecho do texto oficial; leia-o e {fecho}"
    o = cortes[0]["omitido"]
    mais = f" e mais {len(cortes) - 1} trecho(s)" if len(cortes) > 1 else ""

    return f"o corte da transcrição omite «{o[:80]}{'…' if len(o) > 80 else ''}»{mais}; {fecho}"


def _ressalva_registravel(cortes):
    'A ressalva como o registro da verificação a aceita: com o trecho omitido transcrito; se o texto oficial'


    completa = _ressalva_dos_cortes(cortes)
    try:
        import verificacao_citacoes as _vc
        limpo = _vc._texto_ao_advogado(completa)[1]
    except Exception:
        limpo = True
    return completa if limpo else _ressalva_dos_cortes(cortes, com_omitido=False)


def _texto_ao_advogado(estado, r, det, trecho=None, fv=None):
    t = f"«{trecho[:140]}{'…' if len(trecho) > 140 else ''}»" if trecho else ""
    if estado == TRECHO_VERIFICADO:
        loc = (det or {}).get("localizacao") or {}
        onde = f", linha {loc['linha']}" if loc.get("linha") else ""
        cortes = _ressalva_dos_cortes((det or {}).get("cortes"))
        return (f"{r}: trecho verificado {t} no inteiro teor oficial do STJ (dados abertos, edição "
                f"{fv['edicao'] or 'informada'}, documento {fv['documento']}{onde}; {fv['endereco']})"
                + (f". Ressalva: {cortes}" if cortes else ""))
    if estado == IDENTIDADE_CONFERIDA:
        return (f"{r}: julgado conferido no inteiro teor oficial do STJ (documento {fv['documento']}; "
                f"{fv['endereco']}); a peça não transcreve trecho dele")
    if estado == TEOR_FORA_DO_LOTE:
        extra = (" (o texto recebido veio incompleto)" if (det or {}).get("motivo") == "integra_recebida_incompleta"
                 else "")
        quem = f"O trecho {t}" if t else "A citação"
        return (f"{r}: julgado localizado; inteiro teor indisponível neste lote{extra}. {quem} segue pendente de "
                "conferência; isso não indica que o julgado não exista")
    if estado == TRECHO_NAO_CONFIRMADO:
        divs = (det or {}).get("divergencias") or []
        if divs and divs[0].get("fonte"):
            d = "; ".join(f"a peça diz «{x['peca']}», o texto oficial diz «{x['fonte']}»" for x in divs[:3])
        else:
            d = "a passagem não está no texto oficial"
        forma = " (difere só em acento, caixa ou pontuação, o que também conta)" if (det or {}).get("so_forma") else ""
        return f"{r}: inteiro teor lido; trecho {t} não confirmado: {d}{forma}"
    if estado == TRECHO_COM_OMISSAO:
        partes = []
        for o in ((det or {}).get("omissoes") or [])[:3]:
            porque = "; ".join(MOTIVO_OMISSAO[m] for m in o["motivos"])
            partes.append(f"o corte omite «{o['omitido'][:300]}{'…' if len(o['omitido']) > 300 else ''}» ({porque})")
        return (f"{r}: inteiro teor lido; as partes transcritas de {t} estão no texto oficial, mas "
                f"{'; '.join(partes)}. Confira o trecho omitido: se o corte não muda o sentido da passagem, a "
                f"transcrição pode ficar como está; se muda, ajuste-a")
    if estado == IDENTIDADE_AMBIGUA:
        cs = "; ".join((det or {}).get("candidatos") or [])
        ds = "; ".join(f"{c}: a citação diz {a}, a fonte diz {b}" for c, a, b in (det or {}).get("discrepancias") or [])
        return (f"{r}: identidade ambígua, o advogado escolhe o julgado certo ({cs})" + (f"; {ds}" if ds else ""))
    if estado == FONTE_INDISPONIVEL:
        return (f"{r}: fonte oficial indisponível (bloqueio ou erro temporário); a citação segue pendente, e isso "
                "não prova que o julgado não exista")
    cob = (det or {}).get("cobertura") or {}
    rec = ", ".join(cob.get("recursos_consultados") or [])
    parcial = "busca parcial" if (det or {}).get("parcial") else "busca no recorte consultado"
    return (f"{r}: sem resultado ({parcial}{': ' + rec if rec else ''}); isso não prova que o julgado não exista, "
            "confira a referência")


def _veredito(c, estado, reg, trechos_res, det_j, consultado_em):
    ref = _ref(c)
    ve, motivo = VEREDITO_DO_ESTADO[estado]
    v = {"id": c.get("id"), "veredito": ve, "motivo": motivo, "estado_conferencia": estado,
         "integridade": "limpa", "divergencias": [], "correcao": ""}
    fo = {"url": "", "tribunal": "STJ", "consultado_em": consultado_em}
    if reg is not None:
        fv = _fonte_verificavel(reg)
        fo["url"] = fv["endereco"]
        if _integra_lida(reg):
            loc = next((t["localizacao"] for t in trechos_res if t.get("localizacao")), None)
            v["evidencia"] = {"tipo_documento": "acervo_integras", "sha256": fv["sha256"],
                              "obtido_em": consultado_em, "localizacao": loc or {"secao": "inteiro teor"},
                              "recurso": fv["recurso"] or fv["endereco"], "dataset_versao": fv["edicao"],
                              "seq_documento": fv["documento"], "arquivo": fv["arquivo"]}
            ok = [t for t in trechos_res if t["estado"] == TRECHO_VERIFICADO]
            v["trecho_oficial"] = ok[0]["trecho"] if ok else _norm(reg["integra"]["texto"])[:400]
        else:
            v["evidencia"] = {"tipo_documento": "espelho", "obtido_em": consultado_em,
                              "recurso": fv["recurso"] or fv["endereco"], "dataset_versao": fv["edicao"]}
            v["trecho_oficial"] = (reg.get("ementa") or reg.get("resumo_desfecho")
                                   or f"{_candidato(reg)} (metadados do julgado)")
    v["fonte_oficial"] = fo
    if estado == TRECHO_NAO_CONFIRMADO:
        for t in trechos_res:
            if t["estado"] == TRECHO_NAO_CONFIRMADO:
                for d in t.get("divergencias") or [{"peca": t["trecho"], "fonte": ""}]:
                    v["divergencias"].append({"campo": "trecho", "peca": d.get("peca", ""),
                                              "fonte": d.get("fonte", "")})
    if estado == TRECHO_COM_OMISSAO:
        for t in trechos_res:
            for o in (t.get("omissoes") or []) if t["estado"] == TRECHO_COM_OMISSAO else []:
                v["divergencias"].append({"campo": "trecho", "peca": "(...)", "fonte": o["omitido"][:400]})
    if estado == TRECHO_VERIFICADO:


        cortes = [o for t in trechos_res for o in (t.get("cortes") or [])]
        if cortes:
            v["ressalva"] = _ressalva_registravel(cortes)
            v["cortes"] = [{"omitido": o["omitido"][:400], "caracteres": o["caracteres"]} for o in cortes]
    if estado == IDENTIDADE_AMBIGUA:
        cands = list((det_j or {}).get("candidatos") or [])
        for campo, a, b in (det_j or {}).get("discrepancias") or []:
            cands.append(f"a citação diz {campo} {a}")
        v["candidatos"] = cands
        fo["url"] = fo["url"] or (det_j or {}).get("endereco") or ""
    if estado == SEM_RESULTADO:
        cob = (det_j or {}).get("cobertura") or {}
        rec = ", ".join(cob.get("recursos_consultados") or [])
        v["ressalva"] = ("busca parcial" if (det_j or {}).get("parcial") else "busca no recorte consultado") + \
            (f" nos recursos {rec}" if rec else "")
    return v


def interpretar(citacoes, resposta, consultado_em=""):
    if not isinstance(resposta, dict) or resposta.get("schema") != SCHEMA_RESPOSTA:
        raise Recusa(f"a resposta do Zetema não é do contrato {SCHEMA_RESPOSTA}")
    por_chave = {}
    for j in resposta.get("julgados") or []:
        if isinstance(j, dict) and _s(j.get("chave")):
            por_chave[j["chave"]] = j
    consultado_em = consultado_em or str(resposta.get("consultado_em") or "")
    out = []
    for c in citacoes:
        if not isinstance(c, dict) or not _eh_stj(c):
            continue
        ref = _ref(c)
        k = chave_do_julgado(ref)
        r = _rotulo(ref)
        resp_j = por_chave.get(k)
        if resp_j is None:
            estado_j, reg, det_j = FONTE_INDISPONIVEL, None, {"motivo": "julgado_sem_resposta"}
        else:
            estado_j, reg, det_j = resolver_julgado(ref, resp_j)
        trechos = trechos_da_citacao(c)
        res_t = []
        if estado_j is None:
            if not trechos:
                estado_t = IDENTIDADE_CONFERIDA if _integra_lida(reg) else TEOR_FORA_DO_LOTE
                res_t.append({"trecho": "", "estado": estado_t, "localizacao": None})
            for t in trechos:
                et, det = _estado_trecho(t, reg)
                res_t.append({"trecho": t, "estado": et, "localizacao": det.get("localizacao"),
                              "divergencias": [{k2: x[k2] for k2 in ("peca", "fonte")}
                                               for x in det.get("divergencias") or []],
                              "so_forma": det.get("so_forma", False)})
                if det.get("omissoes"):
                    res_t[-1]["omissoes"] = det["omissoes"]
                if det.get("cortes"):
                    res_t[-1]["cortes"] = det["cortes"]
        else:
            for t in trechos or [""]:
                res_t.append({"trecho": t, "estado": estado_j, "localizacao": None})
        estado = min((t["estado"] for t in res_t), key=_GRAVIDADE.get)
        fv = _fonte_verificavel(reg) if reg is not None else None
        for t in res_t:
            t["ao_advogado"] = _texto_ao_advogado(t["estado"], r, {**(det_j or {}), **t}, t["trecho"], fv)
        out.append({"id": c.get("id"), "julgado": k, "estado": estado, "trechos": res_t,
                    "fonte_verificavel": fv if estado in (TRECHO_VERIFICADO, IDENTIDADE_CONFERIDA) else None,
                    "veredito": _veredito(c, estado, reg, res_t, det_j, consultado_em)})
    return {"schema": SCHEMA_RESULTADO, "citacoes": out}




def _citacoes_de(caminho):
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    return d.get("citacoes") if isinstance(d, dict) else d


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("pedido")
    p1.add_argument("--citacoes", required=True)
    p2 = sub.add_parser("interpretar")
    p2.add_argument("--citacoes", required=True)
    p2.add_argument("--resposta", required=True)
    p2.add_argument("--consultado-em", default="")
    a = ap.parse_args(argv)
    try:
        cits = _citacoes_de(a.citacoes)
        if a.cmd == "pedido":
            ped, mapa = pedido(cits)

            print(json.dumps({"ao_zetema": ped, "local_citacoes_por_julgado": mapa}, ensure_ascii=False, indent=2))
            return 0
        with open(a.resposta, encoding="utf-8") as f:
            resp = json.load(f)
        print(json.dumps(interpretar(cits, resp, a.consultado_em), ensure_ascii=False, indent=2))
        return 0
    except (Recusa, OSError, ValueError) as e:
        print(json.dumps({"erro": str(e)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    sys.exit(main())

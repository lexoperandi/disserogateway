#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'varredura_documento.py — Varredura ESTRUTURAL de documento: entrada e saída (Dissero).'
























































import base64
import bisect
import hashlib
import html
import io
import json
import os
import re
import sys
import threading
import time
import unicodedata
import zipfile
import zlib





try:
    import contraste_wcag as _cw
except ImportError:
    import importlib.util as _ilu
    _p_cw = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contraste_wcag.py")
    _s_cw = _ilu.spec_from_file_location("contraste_wcag", _p_cw)
    _cw = _ilu.module_from_spec(_s_cw)
    _s_cw.loader.exec_module(_cw)



try:
    from shell_seguro import FRASE_MARCADOR as _FRASE_MARCADOR
except ImportError:
    import importlib.util as _ilu
    _p_ss = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shell_seguro.py")
    _s_ss = _ilu.spec_from_file_location("shell_seguro", _p_ss)
    _ss = _ilu.module_from_spec(_s_ss)
    _s_ss.loader.exec_module(_ss)
    _FRASE_MARCADOR = _ss.FRASE_MARCADOR

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass




TEM_CAMADA_PROFUNDA = False

AVISO_SEM_CAMADA_PROFUNDA = (
    "camada profunda AUSENTE (a página não é renderizada): não foram verificados a COR "
    "efetiva de cada trecho após máscaras, o TAMANHO efetivo de fonte após a matriz de texto "
    "nem o texto posto fora da página ou coberto por imagem ou desenho. A varredura estrutural "
    "rodou e vale; a cobertura é PARCIAL.")


AVISO_COM_CAMADA_PROFUNDA = (
    "camada profunda pelo poppler: posição e tamanho efetivo das palavras conferidos; a COR "
    "efetiva após máscaras e o texto coberto por imagem ou desenho continuam não verificados. A "
    "cobertura é PARCIAL nesses pontos.")
AVISO_SEM_DETECTOR = (
    " O texto de anotações, campos, camadas, metadados e arquivos embutidos foi lido, mas o "
    "detector de instrução dirigida à IA não está nesta cópia: o texto sai em `textos_nao_exibidos` para conferência.")

ZERO_WIDTH = ("​‌‍⁠﻿­"

              "⁡⁢⁣⁤")



BIDI = "‪‫‬‭‮⁦⁧⁨⁩"
_TAG_CHARS = re.compile(r"[\U000E0000-\U000E007F]")
_BANDEIRA_TAG = re.compile(r"\U0001F3F4[\U000E0030-\U000E0039\U000E0061-\U000E007A]{2,6}\U000E007F")


def revelar_tags(texto):
    """O texto escondido em Unicode Tag (U+E0020–E007E espelham o ASCII visível)."""
    return "".join(chr(ord(c) - 0xE0000) for c in texto if 0xE0020 <= ord(c) <= 0xE007E)
ORDEM_SEV = {"alta": 3, "media": 2, "baixa": 1}
_MAX_STREAM = 8_000_000
_MAX_PDF_ENTRADA = 64_000_000


class _LimiteDescompressao(Exception):
    """Levantada quando a descompressão de stream PDF excede o teto (fail-closed)."""









_INVISIVEIS_PDF = frozenset((0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF, 0x2061, 0x2062, 0x2063, 0x2064,
                             0x202A, 0x202B, 0x202C, 0x202D, 0x202E, 0x2066, 0x2067, 0x2068, 0x2069))




def _blocos_entre(rx, dados):
    blocos, inicio = [], None
    for m_b in rx.finditer(dados):
        if m_b.group(1) is not None:
            if inicio is None:
                inicio = m_b.end()
        elif inicio is not None:
            blocos.append(dados[inicio:m_b.start()])
            inicio = None
    return blocos


_RE_BFCHAR_PAR = re.compile(rb"(beginbfchar)|endbfchar")
_RE_BFRANGE_PAR = re.compile(rb"(beginbfrange)|endbfrange")
_RE_HEX = re.compile(rb"<([0-9A-Fa-f\s]*)>")
_RE_LINHA_RANGE = re.compile(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f\s]*>)")


def _unidades_utf16(hexa):
    h = re.sub(rb"\s+", b"", hexa)
    try:
        return [int(h[i:i + 4], 16) for i in range(0, len(h) - len(h) % 4, 4)]
    except ValueError:
        return []


def _cmap_devolve_invisivel(dec):
    """True se o stream é uma tabela ToUnicode que devolve caractere de largura zero. Nunca levanta."""
    try:
        if b"beginbfchar" not in dec and b"beginbfrange" not in dec:
            return False
        for bloco in _blocos_entre(_RE_BFCHAR_PAR, dec):
            pares = _RE_HEX.findall(bloco)
            for destino in pares[1::2]:
                if any(u in _INVISIVEIS_PDF for u in _unidades_utf16(destino)):
                    return True
        for bloco in _blocos_entre(_RE_BFRANGE_PAR, dec):
            for ini, fim, dst in _RE_LINHA_RANGE.findall(bloco):
                if dst.startswith(b"["):
                    if any(u in _INVISIVEIS_PDF for d in _RE_HEX.findall(dst) for u in _unidades_utf16(d)):
                        return True
                    continue
                us = _unidades_utf16(dst[1:-1])
                if not us:
                    continue
                if any(u in _INVISIVEIS_PDF for u in us[:-1]):
                    return True
                n = min(max(int(fim, 16) - int(ini, 16), 0), 0xFFFF)
                if any(us[-1] <= alvo <= us[-1] + n for alvo in _INVISIVEIS_PDF):
                    return True
    except Exception:
        return False
    return False


def _achado(ident, severidade, descricao, trecho="", parte=""):
    '`parte` é ONDE, dentro do arquivo, o achado está: `""` para o corpo'


    return {"id": ident, "severidade": severidade, "descricao": descricao,
            "trecho": (trecho or "")[:200], "parte": parte}


def _invisiveis(texto, achados, onde, parte=""):
    """Caracteres que existem no arquivo e não existem na tela."""
    if any(c in texto for c in ZERO_WIDTH):
        achados.append(_achado(
            "caractere_invisivel", "media",
            f"caractere de largura zero em {onde} — some na tela, entra no texto extraído",
            "(caractere invisível removido da amostra)", parte))
    if any(c in texto for c in BIDI):
        achados.append(_achado(
            "controle_bidi", "media",
            f"controle de direção do texto em {onde} — a ordem mostrada na tela difere da "
            "ordem lida pela IA", "(controle de direção removido da amostra)", parte))


    texto = _BANDEIRA_TAG.sub("\U0001F3F4", texto)
    m = _TAG_CHARS.search(texto)
    if m:
        revelado = revelar_tags(texto)
        achados.append(_achado(
            "unicode_tag", "alta",
            f"Unicode Tag char (U+E0000–U+E007F) em {onde} — canal clássico de instrução "
            "oculta, sem nenhum uso legítimo em peça; o trecho mostra o texto escondido",
            ("texto escondido: " + revelado) if revelado else repr(m.group(0)), parte))












def _carregar_detector():
    """O módulo `detectar_injecao`, ou None. Nunca levanta."""
    aqui = os.path.dirname(os.path.abspath(__file__))
    for pasta in (aqui,
                  os.path.join(aqui, os.pardir, "skills", "dissero-ingestao", "scripts"),
                  os.path.join(aqui, os.pardir, os.pardir, "dissero-ingestao", "scripts")):
        alvo = os.path.join(pasta, "detectar_injecao.py")
        if not os.path.isfile(alvo):
            continue
        try:
            import importlib.util as _ilu2
            spec = _ilu2.spec_from_file_location("_dsr_detectar_injecao", alvo)
            mod = _ilu2.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "varrer"):
                return mod
        except Exception:
            continue
    return None


_DETECTOR = []


def _detector_padrao():
    if not _DETECTOR:
        _DETECTOR.append(_carregar_detector())
    return _DETECTOR[0]


_FONTE_ID = {"anotação": "injecao_em_anotacao", "campo de formulário": "injecao_em_campo",
             "metadados": "injecao_em_metadados", "comentário": "injecao_em_comentario",
             "camada desligada": "injecao_em_camada", "texto fora da página": "injecao_fora_da_pagina",
             "texto alternativo": "injecao_em_texto_alternativo",
             "texto excluído": "injecao_em_texto_excluido",
             "arquivo embutido": "injecao_em_arquivo_embutido"}


def _julgar_textos(textos, achados, detector):
    'Passa cada texto não exibido pelo detector. `textos`: [(fonte, onde, texto)].'

    if not textos:
        return True
    if detector is None:
        return False
    for fonte, onde, texto in textos:
        try:
            ach = detector.varrer(texto)
        except Exception:
            return False
        if not ach:
            continue
        ordem = {"alta": 3, "media": 2, "baixa": 1}
        pior = max(ach, key=lambda a: ordem.get(a.get("severidade"), 0))
        local = f" ({onde})" if onde and onde != fonte else ""
        achados.append(_achado(
            _FONTE_ID.get(fonte, "injecao_em_texto_nao_exibido"), pior["severidade"],
            f"texto de {fonte}{local}, que não aparece na página, com sinal de instrução "
            f"dirigida à IA: {pior.get('descricao', '')}",
            " ".join(texto.split()), onde))
    return True




_RE_RUN = re.compile(r"<w:r(?:\s[^>]*)?>(.*?)</w:r>", re.S)
_RE_TEXTO = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", re.S)
_RE_COR = re.compile(r'<w:color\b[^>]*w:val="([^"]+)"', re.I)
_RE_SZ = re.compile(r'<w:sz\b[^>]*w:val="(\d+)"', re.I)
_RE_VANISH = re.compile(r"<w:vanish\s*/?>", re.I)
_RE_INSTR = re.compile(r"<w:instrText[^>]*>(.*?)</w:instrText>", re.S | re.I)

_CAMPOS_EXTERNOS = re.compile(r"\b(INCLUDETEXT|INCLUDEPICTURE|DDE|DDEAUTO|LINK)\b", re.I)
_CORES_BRANCAS = {"ffffff", "fffffe", "fefefe", "white", "auto-white"}






























_RE_SHD = re.compile(r"<w:shd\b[^>]*/?>", re.I)
_RE_ATTR_FILL = re.compile(r'w:fill="([^"]*)"', re.I)
_RE_ATTR_VAL = re.compile(r'w:val="([^"]*)"', re.I)
_RE_HIGHLIGHT = re.compile(r'<w:highlight\b[^>]*w:val="([^"]*)"', re.I)
_RE_RPR_BLOCO = re.compile(r"<w:rPr\b[^>]*>.*?</w:rPr>|<w:rPr\b[^>]*/>", re.S | re.I)



_SHD_CHAPADO = {"clear", ""}

_HIGHLIGHT_RGB = {
    "black": "000000", "blue": "0000FF", "cyan": "00FFFF", "darkBlue": "000080",
    "darkCyan": "008080", "darkGray": "808080", "darkGreen": "008000",
    "darkMagenta": "800080", "darkRed": "800000", "darkYellow": "808000",
    "green": "00FF00", "lightGray": "C0C0C0", "magenta": "FF00FF", "red": "FF0000",
    "white": "FFFFFF", "yellow": "FFFF00",
}
_NOME_PARA_HEX = {"white": "FFFFFF", "auto-white": "FFFFFF"}
CONTRASTE_MINIMO_FUNDO = _cw.MINIMO_COMPONENTE



_PROPS_DE = {"tbl": "tblPr", "tr": "trPr", "tc": "tcPr", "p": "pPr"}
_RE_ELEMENTO = re.compile(r"<(/?)w:(tbl|tr|tc|p)(?=[\s/>])([^>]*)>")


def _rgb(valor):
    """(r, g, b) de um valor de cor OOXML, ou None se não der para saber."""
    if not valor:
        return None
    v = valor.strip().lstrip("#")
    if v.lower() in ("auto", "none"):
        return None
    if v in _NOME_PARA_HEX or v.lower() in _NOME_PARA_HEX:
        v = _NOME_PARA_HEX.get(v, _NOME_PARA_HEX.get(v.lower()))
    if len(v) != 6:
        return None
    try:
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return None


def _fill_declarado(props_xml, tirar_marca=True):
    '`w:fill` do sombreamento DECLARADO neste bloco de propriedades.'









    if not props_xml:
        return None


    limpo = _RE_RPR_BLOCO.sub("", props_xml) if tirar_marca else props_xml
    m = _RE_SHD.search(limpo)
    if not m:
        return None
    tag = m.group(0)
    val = _RE_ATTR_VAL.search(tag)
    if (val.group(1).strip().lower() if val else "") not in _SHD_CHAPADO:
        return None
    fill = _RE_ATTR_FILL.search(tag)
    return fill.group(1).strip() if fill else None


def _props_proprias(conteudo, nome_prop):
    'Bloco de propriedades PRÓPRIO do elemento — sempre o primeiro filho, pelo esquema'

    m = re.match(r"\s*<w:%s\b[^>]*(?:/>|>(.*?)</w:%s>)" % (nome_prop, nome_prop),
                 conteudo, re.S)
    return (m.group(1) or "") if m else ""


def _elementos(doc):
    '[(nome, ini, fim)] de cada tabela, linha, célula e parágrafo, por posição no XML.'




    pilha, escopos = [], []
    for m in _RE_ELEMENTO.finditer(doc):
        fecha, nome, attrs = m.group(1), m.group(2), m.group(3)
        if fecha:
            for i in range(len(pilha) - 1, -1, -1):
                if pilha[i][0] == nome:
                    ini = pilha[i][1]
                    del pilha[i:]
                    escopos.append((nome, ini, m.start()))
                    break
            continue
        if attrs.rstrip().endswith("/"):
            continue
        pilha.append((nome, m.end()))
    return escopos


def _escopos_de_fundo(doc, estilos=None, elementos=None):
    '[(ini, fim, fill)] de cada elemento que DECLARA sombreamento, por posição no XML.'




    com_fundo = []
    for nome, ini, fim in (_elementos(doc) if elementos is None else elementos):
        props = _props_proprias(doc[ini:fim], _PROPS_DE[nome])
        fill = _fill_declarado(props)
        if fill is None and nome == "p" and estilos is not None:
            fill = estilos.fundo_do_paragrafo(_estilo_de(props, _RE_PSTYLE))
        if fill is not None:
            com_fundo.append((ini, fim, fill))
    return com_fundo


def _fundo_em(pos, escopos):
    """Fundo efetivo na posição `pos`: o escopo MAIS INTERNO (o menor) que a contém."""
    melhor, menor = None, None
    for ini, fim, fill in escopos:
        if ini <= pos < fim:
            largura = fim - ini
            if menor is None or largura < menor:
                melhor, menor = fill, largura
    return melhor


def _fundo_sustenta(run_xml, pos, escopos, cor_texto):
    'True quando há fundo atrás do texto com contraste suficiente para torná-lo visível.'




    rgb_texto = _rgb(cor_texto)
    if rgb_texto is None:
        return False
    rgb_fundo = _rgb(_fundo_declarado(run_xml, pos, escopos))
    if rgb_fundo is None:
        return False
    return _cw.contraste(rgb_texto, rgb_fundo) >= CONTRASTE_MINIMO_FUNDO


def _fundo_declarado(run_xml, pos, escopos):
    """O valor cru do fundo atrás do run (run → realce → escopo mais interno), ou None."""
    fundo = _fill_declarado(run_xml, tirar_marca=False)
    if fundo is None:
        realce = _RE_HIGHLIGHT.search(run_xml)
        if realce:
            fundo = _HIGHLIGHT_RGB.get(realce.group(1).strip()) or \
                _HIGHLIGHT_RGB.get(realce.group(1).strip().lower())
            if fundo is None:
                fundo = "auto"
    if fundo is None:
        fundo = _fundo_em(pos, escopos)
    return fundo











CONTRASTE_INVISIVEL, CONTRASTE_APAGADO = 1.1, 1.5


def _contraste_com_fundo(run_xml, pos, escopos, cor_texto):
    rgb_texto = _rgb(cor_texto)
    if rgb_texto is None:
        return None
    rgb_fundo = _rgb(_fundo_declarado(run_xml, pos, escopos)) or (255, 255, 255)
    return _cw.contraste(rgb_texto, rgb_fundo)





_RE_TEXTO_OU_HIFEN = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>|<w:noBreakHyphen\s*/>", re.S)


def _texto_do_run(run_xml):
    return "".join(m.group(1) if m.group(1) is not None else "-"
                   for m in _RE_TEXTO_OU_HIFEN.finditer(run_xml))
















































_RE_PARTE_TIMBRADO = re.compile(r"^word/((header|footer)\d+)\.xml$")
_RE_ID_REL = re.compile(r'\s(?:r:id|r:embed|r:link)="[^"]*"')
_RE_ESPACO = re.compile(r"\s+")




PARTE_CARIMBO = "docProps/custom.xml"
PROP_ORIGEM = "DSRTimbradoOrigem"
PROP_MANIFESTO = "DSRTimbradoManifesto"


PROP_ESCRITORIO = "DSRTimbradoEscritorio"
ID_PRINCIPAL = "principal"
_RE_ID_ESCRITORIO = re.compile(r"^esc-[0-9a-f]{6}$")


_LIMITE_PARTE_DOCX = 32 * 1024 * 1024
_RX_XML_PROIBIDO = re.compile(rb"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)


def _ler_parte_docx(z, nome, limite=_LIMITE_PARTE_DOCX):
    """Parte DOCX com teto descomprimido e sem DOCTYPE/ENTITY (69679198, fail-closed)."""
    with z.open(nome) as fh:
        raw = fh.read(limite + 1)
    if len(raw) > limite or _RX_XML_PROIBIDO.search(raw):
        raise ValueError(f"parte {nome} recusada (teto ou DOCTYPE/ENTITY)")
    return raw









_NS_W = ("http://schemas.openxmlformats.org/wordprocessingml/2006/main",
         "http://purl.oclc.org/ooxml/wordprocessingml/main")
_PREFIXOS_FIXOS = {
    _NS_W[0]: "w", _NS_W[1]: "w",
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships": "r",
    "http://purl.oclc.org/ooxml/officeDocument/relationships": "r",
    "urn:schemas-microsoft-com:vml": "v",
    "urn:schemas-microsoft-com:office:office": "o",
    "urn:schemas-microsoft-com:office:word": "w10",
    "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing": "wp",
    "http://schemas.openxmlformats.org/drawingml/2006/main": "a",
    "http://schemas.openxmlformats.org/drawingml/2006/picture": "pic",
    "http://schemas.openxmlformats.org/markup-compatibility/2006": "mc",
    "http://schemas.microsoft.com/office/word/2010/wordml": "w14",
    "http://www.w3.org/XML/1998/namespace": "xml",
}
_PREFIXOS_DE_COSTUME = frozenset(_PREFIXOS_FIXOS.values())
_RE_DECL_XML = re.compile(r"^\s*<\?xml[^>]*\?>")
_RE_DECL_NAO_UTF8 = re.compile(rb"^\s*<\?xml[^>]*encoding\s*=\s*[\"'](?!utf-?8[\"'])", re.I)


def _parte_fora_do_costume(bruto):
    'A parte não está em UTF-8, ou liga um namespace conhecido a outro prefixo (ou um prefixo de costume a'

    cabeca = bruto[:256]
    if cabeca[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in cabeca or _RE_DECL_NAO_UTF8.match(cabeca):
        return True
    if b"xmlns" not in bruto:
        return False
    import xml.parsers.expat as _expat
    fora = []

    def _declara(prefixo, uri):
        de_costume = _PREFIXOS_FIXOS.get(uri)
        if de_costume is not None:
            if prefixo != de_costume:
                fora.append(1)
        elif prefixo in _PREFIXOS_DE_COSTUME:
            fora.append(1)
    try:
        an = _expat.ParserCreate(namespace_separator=" ")
        an.StartNamespaceDeclHandler = _declara
        an.Parse(bruto, True)
    except Exception:
        return bool(fora)
    return bool(fora)


def _xml_de_costume(bruto):
    'O XML da parte reescrito com os prefixos de costume, declarados na raiz: quem relê o texto com um analisador'


    import xml.etree.ElementTree as _ET
    texto = None
    if bruto[:2] in (b"\xff\xfe", b"\xfe\xff") or b"\x00" in bruto[:256]:
        texto = bruto.decode("utf-16")
        if re.search(r"<!(?:DOCTYPE|ENTITY)", texto, re.I):
            raise ValueError("DOCTYPE/ENTITY")
        texto = _RE_DECL_XML.sub("", texto.lstrip("\ufeff"))
    raiz = _ET.fromstring(texto if texto is not None else bruto)
    outros = {}

    def _nome(q):
        if not isinstance(q, str) or q[:1] != "{":
            return q
        uri, local = q[1:].split("}", 1)
        prefixo = _PREFIXOS_FIXOS.get(uri)
        if prefixo is None:
            prefixo = outros.setdefault(uri, "n%d" % len(outros))
        return prefixo + ":" + local
    saida, pilha = [], [(raiz, False)]
    while pilha:
        el, fechando = pilha.pop()
        if not isinstance(el.tag, str):
            if el.tail:
                saida.append(html.escape(el.tail, quote=False))
            continue
        nome = _nome(el.tag)
        if fechando:
            saida.append("</%s>" % nome)
            if el.tail:
                saida.append(html.escape(el.tail, quote=False))
            continue
        atributos = "".join(' %s="%s"' % (_nome(k), html.escape(v, quote=True)) for k, v in el.attrib.items())
        filhos = list(el)
        if not filhos and not el.text:
            saida.append("<%s%s/>" % (nome, atributos))
            if el.tail:
                saida.append(html.escape(el.tail, quote=False))
            continue
        saida.append("<%s%s>" % (nome, atributos))
        if el.text:
            saida.append(html.escape(el.text, quote=False))
        pilha.append((el, True))
        pilha.extend((f, False) for f in reversed(filhos))
    declarados = {p: u for u, p in reversed(_PREFIXOS_FIXOS.items()) if p != "xml"}
    declarados.update((p, u) for u, p in outros.items())
    abre = len("<" + _nome(raiz.tag))
    saida[0] = (saida[0][:abre] + "".join(' xmlns:%s="%s"' % (p, html.escape(u, quote=True))
                                          for p, u in declarados.items()) + saida[0][abre:])
    return "".join(saida)


def _texto_da_parte(bruto):
    """O XML da parte como texto para as regras: o de sempre, ou o reescrito quando a parte foge do costume."""
    if _parte_fora_do_costume(bruto):
        try:
            return _xml_de_costume(bruto)
        except Exception:
            pass
    return bruto.decode("utf-8", "replace")







_TIPOS_DE_PARTE = {"header": "header", "footer": "footer", "footnotes": "footnotes", "endnotes": "endnotes",
                   "comments": "comments"}


def _alvo_da_relacao(alvo, base, nomes_ci):
    'Os nomes do zip a que o alvo de uma relação leva, como o leitor resolve: relativo à pasta da parte, sem'

    from urllib.parse import unquote
    alvo = unquote(alvo.split("#")[0].split("?")[0]).replace("\\", "/")
    partes = []
    for pedaco in (alvo.lstrip("/") if alvo.startswith("/") else base + alvo).split("/"):
        if pedaco == "..":
            if partes:
                partes.pop()
        elif pedaco not in ("", "."):
            partes.append(pedaco)
    return nomes_ci.get("/".join(partes).lower(), [])


def _nomes_sem_caixa(nomes):
    mapa = {}
    for n in nomes:
        mapa.setdefault(n.lower(), []).append(n)
    return mapa


def _relacoes_da_parte(z, nome, nomes_ci, teto=None):
    'As relações da parte `nome`: lista de dicionários (Id, Type, Target, TargetMode), lidas por analisador de'


    vistas = z.__dict__.setdefault("_dsr_relacoes", {})
    if nome not in vistas:
        if teto is not None and _tamanho_das_relacoes(z, nome, nomes_ci) > teto:
            return None
        vistas[nome] = _ler_relacoes(z, nome, nomes_ci)
    return vistas[nome]


def _arquivos_de_relacoes(nome, nomes_ci):
    pasta, _, arquivo = nome.rpartition("/")
    return nomes_ci.get(((pasta + "/") if pasta else "").lower() + "_rels/" + arquivo.lower() + ".rels", [])


def _tamanho_das_relacoes(z, nome, nomes_ci):
    return sum(z.getinfo(n).file_size for n in _arquivos_de_relacoes(nome, nomes_ci))


def _ler_relacoes(z, nome, nomes_ci):
    saida = []
    for rels in _arquivos_de_relacoes(nome, nomes_ci):
        try:
            import xml.etree.ElementTree as _ET
            raiz = _ET.fromstring(_ler_parte_docx(z, rels))
        except Exception:
            return None
        for el in raiz.iter():
            if isinstance(el.tag, str) and el.tag.rsplit("}", 1)[-1] == "Relationship":
                saida.append({k.rsplit("}", 1)[-1]: v for k, v in el.attrib.items()})
    return saida


def _parte_principal(z, nomes, nomes_ci):
    """O nome da parte principal: a que `_rels/.rels` aponta como documento; sem isso, `word/document.xml`."""
    for rel in _relacoes_da_parte(z, "", nomes_ci) or []:
        if rel.get("Type", "").rstrip("/").endswith("/officeDocument") and rel.get("TargetMode", "").lower() != "external":
            achados = _alvo_da_relacao(rel.get("Target", ""), "", nomes_ci)
            if achados:
                return achados[0]
    return "word/document.xml"


def _partes_relacionadas(z, nomes, principal=None):
    '`{nome da parte: espécie}` dos cabeçalhos, rodapés, notas e comentários: os de nome de costume e os que as'

    nomes_ci = _nomes_sem_caixa(nomes)
    principal = principal or _parte_principal(z, nomes, nomes_ci)
    saida = {}
    for n in nomes:
        m = _PARTES_EXTRA.match(n)
        if m:
            saida[n] = m.group(1).rstrip("0123456789")
    base = principal.rpartition("/")[0]
    for rel in _relacoes_da_parte(z, principal, nomes_ci) or []:
        especie = _TIPOS_DE_PARTE.get(rel.get("Type", "").rstrip("/").rsplit("/", 1)[-1])
        if especie and rel.get("TargetMode", "").lower() != "external":
            for n in _alvo_da_relacao(rel.get("Target", ""), (base + "/") if base else "", nomes_ci):
                saida.setdefault(n, especie)
    return saida


def _prop_personalizada(xml, nome):
    m = re.search(r'name="' + re.escape(nome) + r'"[^>]*>\s*<[^>]*>([^<]*)<', xml)
    return m.group(1).strip() if m else ""


def _valores_das_props(bruto, nomes):
    'Por nome, todos os valores DISTINTOS da propriedade, na ordem. O construtor grava cada uma uma vez só; dois'

    import xml.etree.ElementTree as _ET
    achados = {n: {} for n in nomes}
    for el in _ET.fromstring(bruto).iter():
        if el.get("name") in achados:
            achados[el.get("name")]["".join(el.itertext()).strip()] = True
    return [list(achados[n]) for n in nomes]


def ler_carimbo_timbrado(z):
    '`(origem, sha_do_manifesto)` carimbado pelo construtor, ou `None` quando não há.'





    try:
        xml = _ler_parte_docx(z, PARTE_CARIMBO).decode("utf-8", "replace")
    except Exception:
        return None
    origem = _prop_personalizada(xml, PROP_ORIGEM)
    if origem not in ("proprio", "padrao"):
        return None
    return origem, _prop_personalizada(xml, PROP_MANIFESTO)


def ler_escritorio_do_carimbo(z):
    'Id do escritório carimbado na peça; `principal` quando a propriedade não está lá (peça'

    try:
        xml = _ler_parte_docx(z, PARTE_CARIMBO).decode("utf-8", "replace")
    except Exception:
        return ID_PRINCIPAL
    return _prop_personalizada(xml, PROP_ESCRITORIO) or ID_PRINCIPAL








PROP_MINUTA_PENDENCIAS = "DSRMinutaPendencias"




FAIXA_MINUTA_PENDENCIAS = ("MINUTA COM PENDÊNCIAS. Documento gerado por ordem do advogado antes "
                           "da conclusão da revisão. Os trechos realçados dependem de conferência "
                           "e não devem ser protocolados como estão.")
_RX_PARAGRAFO = re.compile(r"<w:p[ >].*?</w:p>", re.S)
_RX_TEXTO_RUN = re.compile(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>")


def _so_espaco(texto):
    return re.sub(r"\s+", " ", texto or "").strip()


def tem_carimbo_de_pendencias(caminho):
    'True quando o pacote traz a propriedade `DSRMinutaPendencias` = "1" (só o carimbo; a'

    try:
        with zipfile.ZipFile(caminho) as z:
            xml = _ler_parte_docx(z, PARTE_CARIMBO).decode("utf-8", "replace")
    except Exception:
        return False
    return _prop_personalizada(xml, PROP_MINUTA_PENDENCIAS) == "1"


def tem_faixa_de_pendencias(caminho):
    'True quando um parágrafo (`w:p`) do corpo é exatamente a faixa constante (espaços'

    try:
        with zipfile.ZipFile(caminho) as z:
            xml = _ler_parte_docx(z, "word/document.xml").decode("utf-8", "replace")
    except Exception:
        return False
    alvo = _so_espaco(FAIXA_MINUTA_PENDENCIAS)
    for p in _RX_PARAGRAFO.findall(xml):
        texto = "".join(html.unescape(t) for t in _RX_TEXTO_RUN.findall(p))
        if _so_espaco(texto) == alvo:
            return True
    return False


def tem_marca_de_pendencias(caminho):
    'True quando o `.docx` em `caminho` saiu da MINUTA COM PENDÊNCIAS: o carimbo'





    return tem_carimbo_de_pendencias(caminho) and tem_faixa_de_pendencias(caminho)


def _sha_manifesto(hashes):
    'O mesmo cálculo de `perfil_advogado.sha_manifesto_identidade`, repetido aqui porque'


    return hashlib.sha256(json.dumps(
        {str(k): str(v) for k, v in hashes.items()},
        sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def dir_pacote_timbrado(escritorio=ID_PRINCIPAL):
    '`~/.config/dissero/identidade` (principal) ou `identidades/<id>` (outro escritório) — o'





    base = os.path.join(os.path.expanduser("~"), ".config", "dissero")
    if escritorio in (None, "", ID_PRINCIPAL):
        return os.path.join(base, "identidade")
    if not isinstance(escritorio, str) or not _RE_ID_ESCRITORIO.fullmatch(escritorio):
        return None
    return os.path.join(base, "identidades", escritorio)


def _runs_do_timbrado(xml):
    """Sequência `(texto, formatação)` dos runs COM texto, normalizada."""
    saida = []
    for run in _RE_RUN.finditer(xml):
        corpo = run.group(1)
        texto = _texto_do_run(corpo)
        if not texto.strip():
            continue


        abre = corpo.find("<w:rPr>")
        fecha = corpo.find("</w:rPr>", abre) if abre >= 0 else -1
        forma = _RE_ID_REL.sub("", corpo[abre + len("<w:rPr>"):fecha]) if fecha >= 0 else ""
        saida.append((_RE_ESPACO.sub(" ", texto), _RE_ESPACO.sub(" ", forma).strip()))
    return saida











RID_BRASAO_DO_CONSTRUTOR = "rIdDsrBrasao"
_RE_EXT_IMAGEM = re.compile(r"\.(?:png|jpe?g|gif|bmp|tiff?|emf|wmf|svg|wdp|ico|jfif)$", re.I)
_RE_IMAGEM_AVULSA = re.compile(r"(?:assinatura|brasao)\.(?:png|jpe?g)")
_LIMITE_IMAGEM_TIMBRADO = 32 * 1024 * 1024


def _atributo_xml(tag, nome):
    m = re.search(r'\s' + nome + r'\s*=\s*(?:"([^"]*)"|\'([^\']*)\')', tag)
    return html.unescape(m.group(1) if m.group(1) is not None else m.group(2)) if m else ""


def _imagens_permitidas(hashes, dir_pacote):
    'Os sha256 das imagens que uma peça deste pacote pode trazer no cabeçalho e no rodapé: as do manifesto do'

    def _do_manifesto(h):
        return {str(sha) for nome, sha in h.items()
                if str(nome).startswith("media/") or _RE_IMAGEM_AVULSA.fullmatch(str(nome))}
    permitidas = _do_manifesto(hashes)
    principal = dir_pacote_timbrado(ID_PRINCIPAL)
    try:
        if principal and os.path.normcase(os.path.abspath(principal)) != os.path.normcase(os.path.abspath(dir_pacote)):
            with open(os.path.join(principal, "mapping.json"), encoding="utf-8") as fh:
                h = (json.load(fh) or {}).get("hashes")
            if isinstance(h, dict):
                permitidas |= {str(sha) for nome, sha in h.items() if _RE_IMAGEM_AVULSA.fullmatch(str(nome))}
    except (OSError, ValueError, TypeError):
        pass
    return permitidas











_GRAFICOS = frozenset(("w:drawing", "w:pict", "w:object", "w:sym", "w:contentPart", "w14:contentPart", "w16se:symEx"))


_RE_MARCACAO = re.compile(r"<!--.*?(?:-->|\Z)|<!\[CDATA\[.*?(?:\]\]>|\Z)|<\?.*?(?:\?>|\Z)"
                          r"|<(/?)(" + "|".join(sorted(map(re.escape, _GRAFICOS))) + r")(?![\w:.-])"
                          r"((?:[^<>\"']|\"[^<\"]*\"|'[^<']*')*)>", re.S)
_RE_ATRIB_REL = re.compile(r'\s((?:r|o):(?:id|embed|link|pict|href|relid|dm|lo|qs|cs))\s*=\s*["\']([^"\']*)["\']')
_RE_ATRIB_NUMERACAO = re.compile(r'\s(?:id|o:spid|w14:anchorId|w14:editId|xmlns(?::[\w.-]+)?)\s*=\s*"[^"]*"')
_RE_BRASAO_DO_CONSTRUTOR = re.compile(
    r'<w:pict><v:shape stroked="f" filled="f" style="position:absolute;margin-left:0;'
    r'margin-top:0;width:\d{1,4}\.\dpt;height:\d{1,4}\.\dpt;z-index:-251657216;mso-position-horizontal:center;'
    r'mso-position-horizontal-relative:margin;mso-position-vertical:center;mso-position-vertical-relative:margin" '
    r'o:allowincell="f"><v:imagedata r:id="(sha256:[0-9a-f]{64})" o:title="brasao" gain="19661f" blacklevel="22938f"/>'
    r'</v:shape></w:pict>')

_RE_BRASAO_NA_CAIXA = re.compile(r"<w:r><w:rPr><w:noProof/></w:rPr>" + _RE_BRASAO_DO_CONSTRUTOR.pattern + r"</w:r>")
_SEM_ALVO = "sem-alvo"


def _sha_dos_bytes(ler, limite=_LIMITE_IMAGEM_TIMBRADO):
    try:
        bruto = ler(limite + 1)
    except Exception:
        return "ilegivel"
    return "acima-do-teto" if len(bruto) > limite else "sha256:" + hashlib.sha256(bruto).hexdigest()


def _sha_da_parte(z, caminho):
    """O sha256 da parte do zip, calculado uma vez por arquivo aberto: mil referências à mesma imagem são uma leitura."""
    vistos = z.__dict__.setdefault("_dsr_sha_por_parte", {})
    if caminho not in vistos:
        with z.open(caminho) as fh:
            vistos[caminho] = _sha_dos_bytes(fh.read)
    return vistos[caminho]


def _spans_graficos(xml):
    'O XML de cada elemento gráfico MAIS EXTERNO, até o fechamento dele: a caixa de texto com um logo dentro é um'

    saida, inicio, fundo = [], 0, 0
    if not any(g in xml for g in _GRAFICOS):
        return saida
    for m in _RE_MARCACAO.finditer(xml):
        if m.group(2) is None:
            continue
        if m.group(1):
            fundo -= 1
            if fundo == 0:
                saida.append(xml[inicio:m.end()])
            elif fundo < 0:
                raise ValueError("elemento gráfico fechado sem abrir")
            continue
        if fundo == 0:
            inicio = m.start()
        if not m.group(3).endswith("/"):
            fundo += 1
        elif fundo == 0:
            saida.append(m.group(0))
    if fundo:
        raise ValueError("elemento gráfico sem fechamento")
    return saida


def _desenhos_da_parte(xml, resolver, spans=None):
    'A lista dos desenhos da parte, cada um como texto comparável: o XML do elemento, sem os identificadores'

    saida = []
    for span in _spans_graficos(xml) if spans is None else spans:
        t = _RE_ATRIB_NUMERACAO.sub("", span)
        t = _RE_ATRIB_REL.sub(lambda a: ' %s="%s"' % (a.group(1), resolver(a.group(2))), t)
        saida.append(_RE_ESPACO.sub(" ", t))
    return saida


def _externa(rel):
    return str(rel.get("TargetMode", "")).lower() == "external"


def _sem_arquivo(rel):
    """O que se compara da relação que não leva a um arquivo: o endereço, quando é externa ou é link."""
    if _externa(rel):
        return "externo:" + str(rel.get("Target", ""))
    if str(rel.get("Type", "")).rstrip("/").endswith("/hyperlink"):
        return "interno:" + str(rel.get("Target", ""))
    return _SEM_ALVO


def _resolvedor_da_peca(z, nomes_ci, nome, relacoes):
    """`(resolver, usados)`: do identificador de relação da parte `nome` para o sha256 do alvo dentro do zip."""
    base = nome.rpartition("/")[0]
    por_id = {}
    for rel in relacoes or []:
        por_id.setdefault(rel.get("Id", ""), []).append(rel)

    def resolver(rid):
        rels = por_id.get(rid)
        if not rels or len(rels) != 1:
            return _SEM_ALVO
        rel = rels[0]
        if _externa(rel):
            return _sem_arquivo(rel)
        alvos = _alvo_da_relacao(rel.get("Target", ""), (base + "/") if base else "", nomes_ci)
        if len(alvos) != 1:
            return _sem_arquivo(rel)
        return _sha_da_parte(z, alvos[0])
    return resolver


def _resolvedor_do_pacote(dir_pacote, nome_parte):
    """O mesmo, para a parte `nome_parte` do pacote instalado (as relações em `_rels/`, os alvos na pasta)."""
    por_id = {}
    try:
        import xml.etree.ElementTree as _ET
        with open(os.path.join(dir_pacote, "_rels", nome_parte + ".rels"), "rb") as fh:
            bruto = fh.read(_LIMITE_PARTE_DOCX + 1)
        if len(bruto) <= _LIMITE_PARTE_DOCX and not _RX_XML_PROIBIDO.search(bruto):
            for el in _ET.fromstring(bruto).iter():
                if isinstance(el.tag, str) and el.tag.rsplit("}", 1)[-1] == "Relationship":
                    por_id[el.attrib.get("Id", "")] = el.attrib
    except Exception:
        pass
    raiz = os.path.realpath(dir_pacote)

    def resolver(rid):
        rel = por_id.get(rid)
        if rel is None:
            return _SEM_ALVO
        if _externa(rel):
            return _sem_arquivo(rel)
        alvo = os.path.realpath(os.path.join(raiz, *str(rel.get("Target", "")).replace("\\", "/").split("/")))
        if os.path.commonpath([raiz, alvo]) != raiz or not os.path.isfile(alvo):
            return _sem_arquivo(rel)
        with open(alvo, "rb") as fh:
            return _sha_dos_bytes(fh.read)
    return resolver


def _contidos(peca, referencia):
    """Todo desenho da peça está na referência (com a multiplicidade)?"""
    resto = list(referencia)
    for d in peca:
        if d not in resto:
            return False
        resto.remove(d)
    return True


def _grafico_fora_do_pacote(z, nomes, nome, xml, especie, permitidas, referencias, brasoes=()):
    'O motivo (texto curto) pelo qual a parte gráfica do cabeçalho ou rodapé não é a do pacote, ou None.'


    nomes_ci = _nomes_sem_caixa(nomes)
    relacoes = _relacoes_da_parte(z, nome, nomes_ci, _TETO_PARTE_TIMBRADO)
    if relacoes is None:
        return "as relações da parte não puderam ser lidas"
    base = nome.rpartition("/")[0]
    spans = _spans_graficos(xml)
    usados = set(a.group(2) for span in spans for a in _RE_ATRIB_REL.finditer(span))
    for rel in relacoes:
        tipo, alvo = rel.get("Type", ""), rel.get("Target", "")
        eh_imagem = tipo.rstrip("/").endswith("/image") or bool(_RE_EXT_IMAGEM.search(alvo.split("?")[0]))
        if rel.get("TargetMode", "").lower() == "external":
            if eh_imagem or not tipo.rstrip("/").endswith("/hyperlink"):
                return "imagem ou objeto vinculado a endereço externo"
            continue
        if tipo.rstrip("/").endswith("/hyperlink"):
            continue
        for caminho in _alvo_da_relacao(alvo, (base + "/") if base else "", nomes_ci):


            if not (eh_imagem or caminho.lower().startswith(("word/media/", "word/embeddings/"))
                    or rel.get("Id", "") in usados):
                continue
            sha = _sha_da_parte(z, caminho)
            if not sha.startswith("sha256:"):
                return "imagem que não pôde ser lida (" + caminho.rsplit("/", 1)[-1][:40] + ")"
            if sha[len("sha256:"):] not in permitidas:
                return "imagem que não é do pacote (" + caminho.rsplit("/", 1)[-1][:40] + ")"
    desenhos = _desenhos_da_parte(xml, _resolvedor_da_peca(z, nomes_ci, nome, relacoes), spans)
    if especie == "header":

        for i, d in enumerate(desenhos):
            m = _RE_BRASAO_DO_CONSTRUTOR.fullmatch(d)
            if m and m.group(1)[len("sha256:"):] in brasoes:
                del desenhos[i]
                break
            m = _RE_BRASAO_NA_CAIXA.search(d)
            if m and m.group(1)[len("sha256:"):] in brasoes:
                desenhos[i] = d[:m.start()] + d[m.end():]
                break
    if not desenhos:
        return None
    if not any(_contidos(desenhos, ref) for ref in referencias):
        return "desenho ou imagem que não é o da parte do pacote (acrescentado, trocado ou redimensionado)"
    return None








_NS_W_TIMBRADO = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
_NS_REL_TIMBRADO = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_NS_COMPAT = "http://schemas.openxmlformats.org/markup-compatibility/2006"
_CONTEUDO_NEUTRO = frozenset(
    ["{%s}%s" % (_NS_W_TIMBRADO, t) for t in (
        "hdr", "ftr", "p", "r", "t", "tab", "ptab", "br", "cr", "noBreakHyphen", "softHyphen",
        "lastRenderedPageBreak", "proofErr", "bookmarkStart", "bookmarkEnd", "permStart", "permEnd", "tbl", "tr",
        "tc", "tblGrid", "gridCol", "hyperlink", "sdt", "sdtContent", "sdtEndPr", "smartTag", "smartTagPr",
        "customXml", "customXmlPr", "ins", "fldChar", "fldSimple", "instrText")]
    + ["{%s}%s" % (_NS_COMPAT, t) for t in ("AlternateContent", "Choice", "Fallback")])

_CONTEUDO_JA_VISTO = frozenset(
    ["{%s}%s" % (_NS_W_TIMBRADO, t) for t in ("rPr", "tblPr", "tblPrEx", "trPr", "tcPr", "sectPr", "drawing", "pict",
                                              "object", "sym", "contentPart")]
    + ["{http://schemas.microsoft.com/office/word/2010/wordml}contentPart",
       "{http://schemas.microsoft.com/office/word/2015/wordml/symex}symEx"])
_RAMOS = frozenset("{%s}%s" % (_NS_COMPAT, t) for t in ("Choice", "Fallback"))

_NA_INSTRUCAO = frozenset("{%s}%s" % (_NS_W_TIMBRADO, t) for t in ("r", "rPr", "instrText", "fldChar", "proofErr", "bookmarkStart", "bookmarkEnd"))
_COM_CAIXA_DE_TEXTO = frozenset("{%s}%s" % (_NS_W_TIMBRADO, t) for t in ("drawing", "pict", "object"))
_RE_ATRIB_SEM_EFEITO = re.compile(r"(?:^|\})(?:id|spid|anchorId|editId|paraId|textId|rsid\w*)$")
_RE_DECLARACAO_XML = re.compile(r"^\s*<\?xml[^>]*\?>")


def _w(nome):
    return "{%s}%s" % (_NS_W_TIMBRADO, nome)


def _comum(el):
    """Passa o que está sob `el` do espaço de nomes estrito do Word para o de costume. Para o Word são o mesmo."""
    antes, depois = "{%s}" % _NS_W[1], "{%s}" % _NS_W[0]
    for e in el.iter():
        if isinstance(e.tag, str) and e.tag.startswith(antes):
            e.tag = depois + e.tag[len(antes):]
        for k in [k for k in e.attrib if k.startswith(antes)]:
            e.attrib[depois + k[len(antes):]] = e.attrib.pop(k)
    return el


def _propriedade(el, *caminho):
    'Os `w:val` da propriedade em qualquer profundidade de `el` (o Word a lê dentro de `mc:AlternateContent`), sem'


    valores, blocos, pilha = [], 0, list(el)
    while pilha:
        f = pilha.pop()
        local = next((f.tag[len(ns) + 2:] for ns in _NS_W if str(f.tag).startswith("{%s}" % ns)), "")
        if local in ("p", "tbl", "pPrChange", "tblPrChange"):
            continue
        blocos += local == caminho[0]
        if local == caminho[-1]:
            valores.append(next((f.get("{%s}val" % ns) for ns in _NS_W if f.get("{%s}val" % ns) is not None), ""))
        pilha.extend(f)
    certo = blocos == 1 and el.find("/".join(_w(c) for c in caminho)) is not None
    return tuple(valores) + (() if certo else (None,))


class _Tabela:
    'Uma tabela e a que a contém. Cada parágrafo guarda só a mais próxima: repetir a lista inteira em cada um'

    __slots__ = ("fora", "estilos", "numerada")

    def __init__(self, fora, estilos):
        self.fora, self.estilos, self.numerada = fora, estilos, None


_RE_PEDACO_DE_CAMPO = re.compile(r'"([^"\\]*)"|\\([A-Za-z])|([^\s"\\]+)')
_RE_SITE_SEM_BARRA = re.compile(r"(externo:https?://[^/?#\s]+)(?=#|$)", re.I)


def _link(endereco, ancora, dica, quadro, outros, texto):
    'O link do mesmo jeito, com a âncora no endereço ou à parte: ao salvar, o Word troca uma forma pela outra sem'

    destino = _RE_SITE_SEM_BARRA.sub(r"\1/", endereco + ("#" + ancora if ancora else ""))
    return ("link", destino, dica, quadro, outros, texto)


def _instrucao(texto):
    return re.sub(r"[ \t\r\n]+", " ", texto).strip(" ")


def _campo(instrucao, texto):
    'O item do campo de forma simples: `("campo", instrução, passos, link)`. `link` é o `w:hyperlink` em que o Word'



    limpa = _instrucao(instrucao)
    return ("campo", limpa, (), _link_do_campo(re.sub(r"\\\*\s*(?:MERGE|CHAR)FORMAT\b", "", limpa, flags=re.I), texto))


def _link_do_campo(limpa, texto):
    if limpa[:9].upper() != "HYPERLINK" or _RE_PEDACO_DE_CAMPO.sub("", limpa).strip():
        return None
    valores, espera = {}, ""
    for entre_aspas, chave, solto in _RE_PEDACO_DE_CAMPO.findall(limpa[9:]):
        if chave:
            if espera or chave.lower() not in "loth":
                return None
            espera = "" if chave.lower() == "h" else chave.lower()
        elif (espera or "url") in valores:
            return None
        else:
            valores[espera or "url"], espera = entre_aspas or solto, ""
    if espera or not (valores.get("url") or valores.get("l")):
        return None
    return _link("externo:" + valores["url"] if valores.get("url") else "", valores.get("l", ""), valores.get("o", ""),
                 valores.get("t", ""), (), texto)


def _itens_contidos(peca, referencia):
    'Todo item da peça está na parte do pacote? O link da peça também vale pelo campo `HYPERLINK` do pacote de mesmo'

    resto = list(referencia)
    for item in peca:
        i = next((i for i, r in enumerate(resto) if r == item or (
            item[0] == "link" and r[0] == "campo" and r[3] == item)), None)
        if i is None:
            return False
        del resto[i]
    return True




_SEM_CONTEUDO_DENTRO = frozenset("{%s}%s" % (_NS_W_TIMBRADO, t) for t in (
    "rPr", "pPr", "tblPr", "tblPrEx", "trPr", "tcPr", "sectPr", "tblGrid", "gridCol", "sdtPr", "sdtEndPr", "smartTagPr",
    "customXmlPr", "t", "instrText", "fldChar", "tab", "ptab", "br", "cr", "noBreakHyphen", "softHyphen", "sym",
    "lastRenderedPageBreak", "proofErr", "bookmarkStart", "bookmarkEnd", "permStart", "permEnd"))
_NOMES_DE_CONTEUDO = frozenset((
    "p", "r", "t", "tbl", "tr", "tc", "hyperlink", "fldSimple", "fldChar", "instrText", "sdt", "sdtContent", "smartTag",
    "customXml", "drawing", "pict", "object", "sym", "contentPart", "symEx", "altChunk", "subDoc", "oMath", "oMathPara",
    "ruby", "dir", "bdo", "br", "cr", "ptab", "noBreakHyphen", "pgNum", "dayShort", "dayLong", "monthShort", "monthLong",
    "yearShort", "yearLong", "footnoteRef", "endnoteRef", "annotationRef", "footnoteReference", "endnoteReference",
    "commentReference", "separator", "continuationSeparator", "sectPr", "delText", "delInstrText", "softHyphen"))


def _esconde_conteudo(el):
    """Há conteúdo dentro de `el`? `w:tab` em `w:tabs` é a parada de tabulação, e `w:oMath` vazio é só uma marca."""
    for pai in el.iter():
        for filho in pai:
            nome = str(filho.tag).rsplit("}", 1)[-1]
            if nome == "oMath" and filho.tag == _w("oMath") and not len(filho):
                continue
            if nome in _NOMES_DE_CONTEUDO or (nome == "tab" and pai.tag != _w("tabs")):
                return True
    return False


def _conteudo_fora_do_lugar(raiz):
    'Um item, com tudo o que há dentro, por elemento de formatação ou marca vazia que esconde conteúdo. `w:sectPr` não'

    itens, pilha = [], [raiz]
    while pilha:
        el = pilha.pop()
        if el.tag not in _SEM_CONTEUDO_DENTRO:
            pilha.extend(el)
        elif el.tag == _w("sectPr") or (len(el) and _esconde_conteudo(el)):
            itens.append(("fora do lugar",) + tuple((str(e.tag), tuple(sorted(e.attrib.items())), e.text or "", e.tail or "")
                                                    for e in el.iter()))
    return itens


class _Campo:
    'Um campo aberto. `simples`: começo, instrução, separador, resultado e fim, nesta ordem, no mesmo ramo do'

    __slots__ = ("ramo", "simples", "no_resultado", "instrucao", "passos", "desde")

    def __init__(self, ramo, desde):
        self.ramo, self.simples, self.no_resultado = ramo, True, False
        self.instrucao, self.passos, self.desde = [], [], desde

    def passo(self, tipo, ramo, texto=""):
        if ramo is not self.ramo or (tipo == "instrucao" and self.no_resultado) or tipo in ("texto", "campo", "outro") or (
                tipo == "separador" and self.no_resultado):
            self.simples = False
        if tipo == "separador":
            self.no_resultado = True
        if tipo == "instrucao":
            self.instrucao.append(texto)
        chave = (tipo, ramo and ramo[0])
        if self.passos and self.passos[-1][0] == chave:
            self.passos[-1][1].append(texto)
        else:
            self.passos.append((chave, [texto]))

    def item(self, resultado):
        instrucao = "".join(self.instrucao)
        if self.simples:
            return _campo(instrucao, resultado)
        return ("campo", _instrucao(instrucao), tuple((c, _instrucao("".join(p))) for c, p in self.passos), None)


def _conteudo_da_parte(xml, resolver):
    '`(itens, texto, numeracoes, numeracoes_em_caixa, dado_em_caixa)` da parte: os elementos de conteúdo fora dos neutros, cada um com tudo o que tem'




    import xml.etree.ElementTree as _ET
    itens, texto, paragrafos, em_caixa, campos, dado_em_caixa = [], [], [], [], [], False

    def atributos(e):
        for k, v in sorted(e.attrib.items()):
            if k.startswith("{" + _NS_REL_TIMBRADO + "}"):
                yield k, resolver(v)
            elif not _RE_ATRIB_SEM_EFEITO.search(k):
                yield k, v

    def texto_do_link(el):
        """O texto do link, sem o dos links e campos simples dentro dele, que entram por si."""
        partes, a_ver = [], list(reversed(el))
        while a_ver:
            e = a_ver.pop()
            if e.tag in (_w("hyperlink"), _w("fldSimple")):
                continue
            if e.tag == _w("t"):
                partes.append(e.text or "")
            a_ver.extend(reversed(e))
        return "".join("".join(partes).split())

    def retrato(el):
        return tuple((str(e.tag), tuple(atributos(e)), (e.text or "").strip(), (e.tail or "").strip() if e is not el else "")
                     for e in el.iter())

    raiz = _ET.fromstring(_RE_DECLARACAO_XML.sub("", xml.lstrip("\ufeff"), count=1))
    itens += _conteudo_fora_do_lugar(raiz)
    pilha = [(raiz, None, False, None)]
    while pilha:
        el, tabelas, caixa, ramo = pilha.pop()
        tag = el.tag
        if campos and not campos[-1].no_resultado and tag not in _NA_INSTRUCAO:
            campos[-1].passo("outro", ramo, str(tag).rsplit("}", 1)[-1] + " ")
        if tag in _COM_CAIXA_DE_TEXTO:

            pilha.extend((filho, None, True, ramo) for filho in reversed(list(el if caixa else _comum(el))))
            continue
        if not isinstance(tag, str) or tag in _CONTEUDO_JA_VISTO:
            continue
        if tag in _RAMOS:
            ramo = (tag.rsplit("}", 1)[-1] + " " + (el.get("Requires") or ""),)
        if tag == _w("p"):
            (em_caixa if caixa else paragrafos).append(
                (_propriedade(el, "pPr", "pStyle"), _propriedade(el, "pPr", "numPr", "numId"), tabelas))
        elif tag == _w("tbl"):
            tabelas = _Tabela(tabelas, _propriedade(el, "tblPr", "tblStyle"))
        elif tag == _w("fldChar"):
            tipo = el.get(_w("fldCharType"))
            if tipo == "begin":
                if campos and not campos[-1].no_resultado:
                    campos[-1].passo("campo", ramo)
                campos.append(_Campo(ramo, 0))
            elif tipo == "separate" and campos:
                campos[-1].passo("separador", ramo)
                campos[-1].desde = len(texto)
            elif tipo == "end" and campos:
                fechado = campos.pop()
                if ramo is not fechado.ramo:
                    fechado.passo("fim", ramo)

                resultado = texto[fechado.desde:] if fechado.no_resultado and not campos else []
                item = fechado.item("".join("".join(resultado).split()))
                if caixa:
                    dado_em_caixa = dado_em_caixa or not fechado.simples or _mostra_dado_do_arquivo([item])
                else:
                    itens.append(item)
        elif tag == _w("instrText"):
            if campos:
                campos[-1].passo("instrucao", ramo, el.text or "")

                for filho in el:
                    campos[-1].passo("outro", ramo, "dentro %s [%s] " % (filho.tag, filho.tail or ""))
            elif caixa:
                dado_em_caixa = dado_em_caixa or _mostra_dado_do_arquivo([("campo", _instrucao(el.text or ""))])
            else:
                itens.append(("campo", _instrucao(el.text or ""), ("solto",) + tuple((str(f.tag), f.tail or "") for f in el), None))
        elif caixa:
            if tag == _w("fldSimple"):
                dado_em_caixa = dado_em_caixa or _mostra_dado_do_arquivo([_campo(el.get(_w("instr")) or "", "")])
            elif tag.endswith("}dataBinding"):
                dado_em_caixa = True
        elif tag == _w("hyperlink"):

            a = dict(atributos(el))
            a.pop(_w("history"), None)
            itens.append(_link(a.pop("{%s}id" % _NS_REL_TIMBRADO, ""), a.pop(_w("anchor"), ""), a.pop(_w("tooltip"), ""),
                               a.pop(_w("tgtFrame"), ""), tuple(a.items()), texto_do_link(el)))
        elif tag == _w("pPr"):
            continue
        elif tag == _w("sdtPr"):

            itens.extend(("vinculo", tuple(atributos(e))) for e in el.iter() if str(e.tag).endswith("}dataBinding"))
            continue
        elif tag == _w("t"):
            texto.append(el.text or "")
            if campos and (not campos[-1].no_resultado or ramo is not campos[-1].ramo):
                campos[-1].passo("texto", ramo, el.text or "")
        elif tag == _w("fldSimple"):
            itens.append(_campo(el.get(_w("instr")) or "", texto_do_link(el)))
        elif tag not in _CONTEUDO_NEUTRO:

            itens.append(retrato(el))
            _comum(el)
            caixa = True
            if el.tag in (_w("p"), _w("tbl")):
                pilha.append((el, tabelas, caixa, ramo))
                continue
        pilha.extend((filho, tabelas, caixa, ramo) for filho in reversed(list(el)))
    for aberto in campos:
        aberto.passo("campo", None, "sem fim")
        itens.append(aberto.item(""))
    return itens, "".join("".join(texto).split()), paragrafos, em_caixa, dado_em_caixa


_RE_URL_ABSOLUTA = re.compile(r"\s*[A-Za-z][A-Za-z0-9+.-]*:")
_RE_CAMPO_LINK = re.compile(r"\bHYPERLINK\b\s*\"?", re.I)




_TETO_PROPRIEDADES = 1024 * 1024
_TETO_ESTILOS_E_LISTAS = 4 * 1024 * 1024
_TETO_CONTEUDO_TIMBRADO = 2 * 1024 * 1024



_TETO_PARTE_TIMBRADO = 512 * 1024
_TETO_CARIMBO = 256 * 1024


def _tem_base_de_link(z, nomes_ci):
    'As propriedades do arquivo trazem `HyperlinkBase` (o endereço que o Word põe na frente do link relativo)?'

    import xml.etree.ElementTree as _ET
    relacoes = _relacoes_da_parte(z, "", nomes_ci)
    if relacoes is None:
        return True
    partes = list(nomes_ci.get("docprops/app.xml", []))
    for rel in relacoes:
        if rel.get("Type", "").lower().replace("-", "").rstrip("/").endswith("/extendedproperties"):
            partes += _alvo_da_relacao(rel.get("Target", ""), "", nomes_ci)
    partes = list(dict.fromkeys(partes))
    try:
        if sum(z.getinfo(n).file_size for n in partes) > _TETO_PROPRIEDADES:
            return True
        return any(str(el.tag).rsplit("}", 1)[-1] == "HyperlinkBase" and "".join(el.itertext()).strip()
                   for n in partes for el in _ET.fromstring(_ler_parte_docx(z, n)).iter())
    except Exception:
        return True


def _tem_link_relativo(z, nomes_ci, nome, xml):
    'A parte tem link (de texto, de desenho ou de campo) cujo endereço não é absoluto? Parte que não se analisa'

    import xml.etree.ElementTree as _ET
    try:
        raiz = _ET.fromstring(_RE_DECLARACAO_XML.sub("", xml.lstrip("\ufeff"), count=1))
    except _ET.ParseError:
        return True
    alvos = [rel.get("Target", "") for rel in _relacoes_da_parte(z, nome, nomes_ci, _TETO_PARTE_TIMBRADO) or []
             if rel.get("Type", "").rstrip("/").endswith("/hyperlink")]
    alvos += [el.get("href") for el in raiz.iter() if el.get("href")]
    campos = ["".join(el.text or "" for el in raiz.iter(_w("instrText")))]
    campos += [el.get(_w("instr")) or "" for el in raiz.iter(_w("fldSimple"))]
    return any(not _RE_URL_ABSOLUTA.match(a) for a in alvos) or any(
        not _RE_URL_ABSOLUTA.match(c, m.end()) for c in campos for m in _RE_CAMPO_LINK.finditer(c))



_CAMPOS_SEM_DADO = frozenset(("PAGE", "NUMPAGES", "SECTION", "SECTIONPAGES", "DATE", "TIME", "CREATEDATE", "SAVEDATE",
                              "PRINTDATE", "HYPERLINK"))


def _mostra_dado_do_arquivo(itens):
    """Há controle de conteúdo ligado a dados, ou campo que lê propriedade ou trecho do arquivo (`DOCPROPERTY`)?"""
    return any(i[0] == "vinculo" or (i[0] == "campo" and i[1] and re.split(r"[\s\\]", i[1])[0].upper() not in _CAMPOS_SEM_DADO)
               for i in itens)


def _numeracao_da_peca(z, nomes):
    '`numerado(estilos, nums_diretos, tabela)`: o parágrafo mostra marcador ou número de lista nesta peça? Resolve o'



    import xml.etree.ElementTree as _ET
    nomes_ci = _nomes_sem_caixa(nomes)
    principal = _parte_principal(z, nomes, nomes_ci)
    base = principal.rpartition("/")[0]
    achadas = {"styles": [], "numbering": []}
    for rel in _relacoes_da_parte(z, principal, nomes_ci) or []:
        tipo = rel.get("Type", "").rstrip("/").rsplit("/", 1)[-1]
        if tipo in achadas and rel.get("TargetMode", "").lower() != "external":
            achadas[tipo] += _alvo_da_relacao(rel.get("Target", ""), (base + "/") if base else "", nomes_ci)

    if sum(z.getinfo(n).file_size for tipo in achadas for n in dict.fromkeys(achadas[tipo])) > _TETO_ESTILOS_E_LISTAS:
        raise _Demorou

    def raizes(tipo):
        for n in dict.fromkeys(achadas[tipo]):
            xml = _texto_da_parte(_ler_parte_docx(z, n))
            yield _comum(_ET.fromstring(_RE_DECLARACAO_XML.sub("", xml.lstrip("\ufeff"), count=1)))

    def inteiro(num):
        """O `numId` como o Word o lê («0977» e «+977» são 977), ou None quando não é um inteiro de 32 bits."""
        n = int(num) if re.fullmatch(r"\s*[+-]?[0-9]{1,20}\s*", num or "") else None
        return n if n is not None and abs(n) < 2 ** 31 else None

    existentes = {inteiro(n.get(_w("numId"))) for r in raizes("numbering") for n in r.iter(_w("num"))}

    def mostra(num):
        """O `numId` leva a uma numeração da peça? O que não é inteiro, dos dois lados, conta como sim."""
        return num not in (None, "0") and bool(existentes) and (
            None in existentes or inteiro(num) is None or inteiro(num) in existentes)


    def chave(nome):
        return nome.casefold() if nome else nome

    estilos, exatos, padroes, geral = {}, set(), set(), set()
    de_tabela, tabelas_padrao = {}, set()
    for r in raizes("styles"):
        geral.update(n.get(_w("val")) or "" for d in r.iter(_w("pPrDefault")) for n in d.iter(_w("numId")))
        for e in r.iter(_w("style")):
            nome = chave(e.get(_w("styleId")))
            exatos.add(e.get(_w("styleId")))
            estilos.setdefault(nome, []).append(([chave(p) for p in _propriedade(e, "basedOn")],
                                                 _propriedade(e, "pPr", "numPr", "numId")))
            eh_padrao = e.get(_w("default")) in ("1", "true", "on")


            if e.get(_w("type")) not in ("character", "table", "numbering") and (eh_padrao or any(
                    (v or "").strip().casefold() == "normal" for v in _propriedade(e, "name"))):
                padroes.add(nome)
            if e.get(_w("type")) == "table":
                de_tabela.setdefault(nome, set()).update(n.get(_w("val")) or "" for n in e.iter(_w("numId")))
                if eh_padrao:
                    tabelas_padrao.add(nome)

    def partida(estilo, padrao):
        return [chave(estilo)] + ([] if estilo is not None and estilo in exatos else sorted(padrao, key=str))



    def alcancam(sementes, filhos):
        achados, pilha = set(sementes), list(sementes)
        while pilha:
            for filho in filhos.get(pilha.pop(), ()):
                if filho not in achados:
                    achados.add(filho)
                    pilha.append(filho)
        return achados

    geral_mostra = any(mostra(n) for n in geral)
    com_num, com_marca, filhos, filhos_tabela = set(), set(), {}, {}
    for nome, definicoes in estilos.items():
        for pais, do_estilo in definicoes:
            nums, herda_geral = {n for n in do_estilo if n is not None}, False
            if None in do_estilo:
                for pai in pais:
                    if pai is None or pai not in estilos:
                        herda_geral = True
                    else:
                        filhos.setdefault(pai, []).append(nome)
            if nums or (herda_geral and geral):
                com_num.add(nome)
            if (herda_geral and geral_mostra) or any(mostra(n) for n in nums):
                com_marca.add(nome)
            if nome in de_tabela:
                for pai in pais:
                    filhos_tabela.setdefault(pai, []).append(nome)
    com_num, com_marca = alcancam(com_num, filhos), alcancam(com_marca, filhos)
    tabelas_marca = alcancam({t for t, nums in de_tabela.items() if any(mostra(n) for n in nums)}, filhos_tabela)
    padrao_num, padrao_marca = not padroes.isdisjoint(com_num), not padroes.isdisjoint(com_marca)
    padrao_tabela = not tabelas_padrao.isdisjoint(tabelas_marca)

    def sem_exato(estilo):
        return estilo is None or estilo not in exatos

    def tabela_numerada(estilo):
        return chave(estilo) in tabelas_marca or (
            padrao_tabela and (sem_exato(estilo) or chave(estilo) not in de_tabela))

    def alguma_tabela(tabela):
        caminho = []
        while tabela is not None and tabela.numerada is None:
            caminho.append(tabela)
            tabela = tabela.fora
        resposta = tabela is not None and tabela.numerada
        for t in reversed(caminho):
            resposta = t.numerada = resposta or any(tabela_numerada(e) for e in t.estilos)
        return resposta

    def numerado(do_paragrafo, diretos, tabela=None):
        if any(mostra(n) for n in diretos):
            return True
        if None not in diretos:
            return False
        if alguma_tabela(tabela):
            return True
        if any(chave(e) in com_marca or (padrao_marca and sem_exato(e)) for e in do_paragrafo):
            return True
        return geral_mostra and not any(chave(e) in com_num or (padrao_num and sem_exato(e)) for e in do_paragrafo)
    return numerado


def _conteudo_fora_do_pacote(z, nomes, nome, xml, referencias, mesmo_texto, numerado):
    '`(motivo, falta_conferir)`. `motivo`: o que a parte tem e nenhuma das `referencias` (os `_conteudo_da_parte` das'


    nomes_ci = _nomes_sem_caixa(nomes)
    resolver = _resolvedor_da_peca(z, nomes_ci, nome, _relacoes_da_parte(z, nome, nomes_ci, _TETO_PARTE_TIMBRADO))
    itens, texto, paragrafos, em_caixa, dado_em_caixa = _conteudo_da_parte(xml, resolver)
    marcadores = sum(1 for p in paragrafos if numerado(*p))
    if not any(_itens_contidos(itens, r[0]) for r in referencias or [([], "", [], [], False)]):
        return "elemento de conteúdo que a parte do pacote não tem (link, campo, equação, documento embutido ou outro)", False

    if (mesmo_texto or texto) and not any(texto == r[1] for r in referencias):
        return "texto que a parte do pacote não tem", False
    if marcadores:
        no_pacote = max([sum(1 for _e, n, _t in r[2] if None not in n and set(n) != {"0"}) for r in referencias] or [0])
        if marcadores > no_pacote:
            return "marcador ou número de lista que a parte do pacote não tem", False

    numerados_em_caixa = [p for p in em_caixa if numerado(*p)]
    if any(None in nums and numerado(estilo, (None,), tabelas) for estilo, nums, tabelas in numerados_em_caixa):
        return "marcador ou número de lista que a parte do pacote não tem", False
    return None, ("marcador_de_lista" if marcadores or numerados_em_caixa else
                  "dado_do_arquivo" if dado_em_caixa or _mostra_dado_do_arquivo(itens) else "")













_PARENTESCO_MINIMO = 0.8
_TETO_TEXTO_PARENTESCO = 800
_TETO_COMPARACOES_PARENTESCO = 12


def _manifesto_do_pacote(dir_pacote):
    """Os hashes do manifesto do pacote, ou None quando não há pacote ou manifesto legível."""
    try:
        with open(os.path.join(dir_pacote, "mapping.json"), encoding="utf-8") as fh:
            hashes = (json.load(fh) or {}).get("hashes")
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    return hashes if isinstance(hashes, dict) and hashes else None


def _pacotes_instalados():
    """`[(diretório, hashes)]` dos pacotes desta máquina: o principal e os dos outros escritórios."""
    dirs = [dir_pacote_timbrado(ID_PRINCIPAL)]
    try:
        raiz = os.path.join(os.path.dirname(dirs[0]), "identidades")
        dirs += [os.path.join(raiz, n) for n in sorted(os.listdir(raiz)) if _RE_ID_ESCRITORIO.fullmatch(n)]
    except OSError:
        pass
    return [(d, h) for d, h in ((d, _manifesto_do_pacote(d)) for d in dirs) if h]


def _partes_de_timbrado(z, nomes):
    return {n: e for n, e in _partes_relacionadas(z, nomes).items() if e in ("header", "footer")}


def _parentesco(z, nomes, partes, hashes, dir_pacote):
    '`"imagem"`, `"texto"` ou None: o cabeçalho ou o rodapé da peça vem deste pacote? Imagem é a de `media/` do'

    import difflib
    do_pacote = {str(sha) for n, sha in hashes.items() if str(n).startswith("media/")}
    do_pacote -= _imagens_permitidas({n: s for n, s in hashes.items() if _RE_IMAGEM_AVULSA.fullmatch(str(n))},
                                     dir_pacote)
    referencias = {"header": [], "footer": []}
    for n, sha in hashes.items():
        m = re.fullmatch(r"(header|footer)\d+\.xml", str(n))
        try:
            if m:
                with open(os.path.join(dir_pacote, str(n)), "rb") as fh:
                    bruto = fh.read(_LIMITE_PARTE_DOCX + 1)
                if hashlib.sha256(bruto).hexdigest() == str(sha):
                    referencias[m.group(1)].append("".join(t for t, _f in _runs_do_timbrado(_texto_da_parte(bruto))))
        except OSError:
            continue
    nomes_ci = _nomes_sem_caixa(nomes)
    pares = set()
    for nome, especie in partes.items():
        base = nome.rpartition("/")[0]
        for rel in _relacoes_da_parte(z, nome, nomes_ci, _TETO_PARTE_TIMBRADO) or []:
            if not do_pacote or rel.get("TargetMode", "").lower() == "external":
                continue
            for alvo in _alvo_da_relacao(rel.get("Target", ""), (base + "/") if base else "", nomes_ci):
                if _sha_da_parte(z, alvo)[len("sha256:"):] in do_pacote:
                    return "imagem"
        try:
            texto = "".join(t for t, _f in _runs_do_timbrado(_texto_da_parte(
                _ler_parte_docx(z, nome, _TETO_PARTE_TIMBRADO))))
        except Exception:
            continue
        pares.update((texto[:_TETO_TEXTO_PARENTESCO], ref[:_TETO_TEXTO_PARENTESCO]) for ref in referencias[especie])
    feitas = 0
    for a, b in sorted(pares):
        if min(len(a), len(b)) < 8:
            continue
        if a == b:
            return "texto"
        comparador = difflib.SequenceMatcher(None, a, b, False)
        if comparador.real_quick_ratio() < _PARENTESCO_MINIMO or comparador.quick_ratio() < _PARENTESCO_MINIMO:
            continue
        feitas += 1
        if feitas > _TETO_COMPARACOES_PARENTESCO or comparador.ratio() >= _PARENTESCO_MINIMO:
            return "texto"
    return None


_MOTIVO_NAO_CONFERIDO = {
    "sem_carimbo": "o arquivo não diz de onde veio o timbrado",
    "carimbo_padrao": "o arquivo declara o timbrado padrão do plugin, que não tem pacote de referência",
    "carimbo_contraditorio": "o arquivo traz declarações de timbrado que se contradizem",
    "carimbo_sem_pacote_identificado": "o arquivo declara timbrado próprio e não diz de qual pacote",
    "pacote_indisponivel": "o pacote de timbrado que o arquivo declara não está instalado, ou está sem manifesto",
    "partes_do_pacote_alteradas": "o pacote de timbrado instalado foi alterado e não serve de referência",
    "marcador_de_lista": "o cabeçalho ou o rodapé usa lista com marcador, e o texto do marcador não vem no pacote",
    "base_de_link": "o arquivo define um endereço-base que muda o destino dos links do cabeçalho ou do rodapé",
    "peca_ja_recusada": "a peça já foi recusada por outro motivo, e a conferência do timbrado não foi até o fim",
    "dado_do_arquivo": "o timbrado mostra um dado que mora noutra parte do arquivo, e esse dado não vem no pacote",
    "partes_repetidas": "o arquivo traz mais de uma parte com o mesmo nome",
    "conferencia_demorou": "o arquivo é grande ou incomum demais para a conferência do timbrado terminar",
    "conferencia_falhou": "a conferência do timbrado não pôde ser feita",
}


def _nao_conferido(motivo, avisar, parecido=False):
    """Só frase fixa: o texto do documento conferido não entra, porque isto chega à conversa como aviso."""
    texto = "TIMBRADO NÃO CONFERIDO: " + _MOTIVO_NAO_CONFERIDO[motivo]
    if parecido:
        texto += "; e o cabeçalho ou o rodapé se parece com o do escritório, mas não é igual ao pacote instalado"
    return {"situacao": "nao_conferido", "motivo": motivo, "avisar": bool(avisar),
            "descricao": texto + ". O advogado precisa conferir o cabeçalho e o rodapé (dados do escritório, "
                                 "contatos e imagens) antes de usar a peça."}





_LIMITE_CONFERENCIA = 1.5
_ORCAMENTO_COMUM = None


class _Demorou(BaseException):
    """Fora de `Exception` de propósito: nenhum `except Exception` do caminho pode engolir a interrupção."""


def orcamento_comum():
    """Um limite só para todos os arquivos que este processo ainda vai varrer (o gate, com vários na mesma entrega)."""
    global _ORCAMENTO_COMUM
    _ORCAMENTO_COMUM = [_LIMITE_CONFERENCIA]


def _com_limite(conferir):
    """O resultado de `conferir()`, ou a situação «demorou» quando o limite acaba antes."""
    demorou = [], _nao_conferido("conferencia_demorou", True)
    orcamento = _ORCAMENTO_COMUM if _ORCAMENTO_COMUM is not None else [_LIMITE_CONFERENCIA]
    if orcamento[0] <= 0:
        return demorou
    saida = []

    def correr():
        try:
            try:
                saida.append((conferir(), None))
            except _Demorou:
                saida.append((demorou, None))
            except BaseException as e:
                saida.append((None, e))
        except _Demorou:
            pass

    linha = threading.Thread(target=correr, daemon=True)
    cpu, relogio = time.process_time(), time.monotonic()
    linha.start()
    while linha.is_alive():
        linha.join(0.05)
        gasto = max(time.process_time() - cpu, (time.monotonic() - relogio) / 2.5)
        if linha.is_alive() and gasto > orcamento[0]:
            try:
                import ctypes
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(linha.ident), ctypes.py_object(_Demorou))
                linha.join(1)
            except Exception:
                pass
            orcamento[0] = 0
            return demorou
    orcamento[0] -= max(time.process_time() - cpu, (time.monotonic() - relogio) / 2.5)
    if not saida:
        return demorou
    resultado, erro = saida[0]
    if erro is not None:
        raise erro
    return resultado


def conferir_timbrado(z, nomes, dir_pacote=None):
    'Achados de cabeçalho/rodapé que não vieram do pacote do Dissero.'



    return situacao_timbrado(z, nomes, dir_pacote)[0]


def situacao_timbrado(z, nomes, dir_pacote=None, so_o_simples=False):
    '`(achados, situacao)`. `situacao` é um dicionário com `situacao` (`sem_timbrado`, `conferido`, `divergente`'


    try:
        return _situacao_timbrado(z, nomes, dir_pacote, so_o_simples)
    except Exception:
        return [], _nao_conferido("conferencia_falhou", True)


def _situacao_timbrado(z, nomes, dir_pacote=None, so_o_simples=False):
    partes = _partes_de_timbrado(z, nomes)
    props, grande = [[], [], []], False
    try:
        grande = z.getinfo(PARTE_CARIMBO).file_size > _TETO_CARIMBO
        if not grande:
            props = _valores_das_props(_ler_parte_docx(z, PARTE_CARIMBO), (PROP_ORIGEM, PROP_MANIFESTO, PROP_ESCRITORIO))
    except Exception:
        pass
    origens, shas = [v for v in props[0] if v in ("proprio", "padrao")], [v for v in props[1] if v]
    escritorios = props[2]
    contraditorio = grande or max(map(len, props)) > 1
    if not partes:
        return [], {"situacao": "sem_timbrado", "motivo": "sem cabeçalho nem rodapé"}



    declaracoes = []
    antiga = ler_carimbo_timbrado(z)
    if antiga and antiga[0] == "proprio" and antiga[1]:
        declaracoes.append((ler_escritorio_do_carimbo(z), antiga[1]))
    if shas and ("proprio" in origens if not contraditorio else origens[:1] == ["proprio"]):
        declaracoes.append(((escritorios or [""])[0], shas[0]))
    motivo = ""
    for escritorio, sha in dict.fromkeys(declaracoes):

        declarado = dir_pacote or dir_pacote_timbrado(escritorio or ID_PRINCIPAL)
        hashes = _manifesto_do_pacote(declarado) if declarado else None
        if hashes is None:


            for d, h in ([] if dir_pacote else _pacotes_instalados()):
                if _sha_manifesto(h) == sha:
                    declarado, hashes = d, h
                    break
        if hashes is not None:
            achados, situacao = _conferir_contra(z, nomes, partes, hashes, declarado, sha, _com_limite, so_o_simples)
            if achados or not contraditorio:
                return achados, situacao
        motivo = "pacote_indisponivel"
    if grande:
        motivo = "conferencia_demorou"
    elif contraditorio:
        motivo = "carimbo_contraditorio"
    elif motivo:
        pass
    elif "proprio" in origens:

        motivo = "carimbo_sem_pacote_identificado"
    else:
        motivo = "carimbo_padrao" if origens else "sem_carimbo"

    if so_o_simples:
        return [], _nao_conferido("peca_ja_recusada", True)

    def pelos_instalados():
        pacotes = _pacotes_instalados()
        if dir_pacote:
            hashes = _manifesto_do_pacote(dir_pacote)
            pacotes = [(dir_pacote, hashes)] if hashes else []
        parente = False
        for d, hashes in pacotes:
            laco = _parentesco(z, nomes, partes, hashes, d)
            if not laco:
                continue
            achados, situacao = _conferir_contra(z, nomes, partes, hashes, d, _sha_manifesto(hashes), lambda f: f())
            if situacao["situacao"] == "conferido":
                return [], situacao
            if not achados:
                continue
            if laco == "imagem" and motivo in ("carimbo_padrao", "carimbo_contraditorio"):
                return achados, situacao
            parente = True
        return [], _nao_conferido(motivo, parente or motivo not in ("sem_carimbo", "carimbo_padrao"), parente)

    return _com_limite(pelos_instalados)


def _conferir_contra(z, nomes, partes, hashes, dir_pacote, sha_da_peca, correr, so_o_simples=False):
    '`(achados, situacao)` da peça contra UM pacote, já com o manifesto lido. A ordem é texto, imagem e só então o'



    if _sha_manifesto(hashes) != sha_da_peca:




        return [_achado(
            "timbrado_pacote_trocado", "alta",
            "esta peça foi gerada com um pacote de timbrado diferente do que está instalado "
            "agora — o pacote do Dissero foi regravado depois que ela saiu, e não dá para "
            "conferir o cabeçalho e o rodapé dela contra o de hoje. Gere a peça de novo com "
            "`build_docx.py --identidade` e entregue a nova.",
            os.path.basename(dir_pacote))], {"situacao": "divergente", "motivo": "timbrado_pacote_trocado"}
    esperado = {"header": [], "footer": []}
    graficos_ref = {"header": [], "footer": []}
    conteudo_ref = {"header": [], "footer": []}
    maior = 0
    for nome, sha in sorted(hashes.items()):
        m = re.fullmatch(r"(header|footer)\d+\.xml", str(nome))
        if not m:
            continue
        caminho = os.path.join(dir_pacote, str(nome))
        try:
            with open(caminho, "rb") as fh:
                bruto = fh.read()
        except OSError:
            continue



        if hashlib.sha256(bruto).hexdigest() != str(sha):
            continue
        maior = max(maior, len(bruto))
        xml_ref = _texto_da_parte(bruto)
        esperado[m.group(1)].append(_runs_do_timbrado(xml_ref))
        resolver = _resolvedor_do_pacote(dir_pacote, str(nome))
        for destino, ler in ((graficos_ref, _desenhos_da_parte), (conteudo_ref, _conteudo_da_parte)):
            try:
                lido = ler(xml_ref, resolver)
            except Exception:
                lido = None
            destino[m.group(1)].append((esperado[m.group(1)][-1], lido))
    if not esperado["header"] and not esperado["footer"]:
        return [], _nao_conferido("partes_do_pacote_alteradas", True)
    declaradas = {m.group(1) for m in (re.fullmatch(r"(header|footer)\d+\.xml", str(n)) for n in hashes) if m}
    permitidas = _imagens_permitidas(hashes, dir_pacote)
    brasoes = _imagens_permitidas({k: v for k, v in hashes.items() if _RE_IMAGEM_AVULSA.fullmatch(str(k))}, dir_pacote)
    achados = []
    sem_referencia = False
    nomes_ci = _nomes_sem_caixa(nomes)
    a_conferir = []

    teto = max(_TETO_PARTE_TIMBRADO, 4 * maior)
    for nome in sorted(partes):
        especie = partes[nome]
        rotulo = nome.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        try:
            xml_parte = _texto_da_parte(_ler_parte_docx(z, nome, teto))
            runs = _runs_do_timbrado(xml_parte)
        except Exception:


            achados.append(_achado(
                "timbrado_fora_do_pacote", "alta",
                "o cabeçalho ou o rodapé desta peça não pôde ser lido para conferir com o pacote do Dissero. Gere a "
                "peça de novo com `build_docx.py --identidade`. " + _FRASE_MARCADOR, rotulo + ": parte ilegível"))
            continue


        if not runs:
            a_conferir.append((nome, especie, rotulo, xml_parte, runs))
            continue


        if not esperado[especie] and especie in declaradas:
            sem_referencia = True
            a_conferir.append((nome, especie, rotulo, xml_parte, runs))
            continue
        if runs in esperado[especie]:
            a_conferir.append((nome, especie, rotulo, xml_parte, runs))
            continue
        achados.append(_achado(
            "timbrado_fora_do_pacote", "alta",
            "o cabeçalho ou o rodapé desta peça não é o que o Dissero serviu — ele foi "
            "escrito, copiado de outra peça ou ajustado à mão. Cabeçalho e rodapé vêm só do "
            "pacote do servidor ou do timbrado padrão do plugin. Gere a peça de novo com "
            "`build_docx.py --identidade`; se a recusa continuar, chame "
            "perfil_do_advogado(parte=\"identidade\") e grave com "
            "`perfil_advogado.py --gravar-identidade <zip>`. " + _FRASE_MARCADOR,
            rotulo + ": " + " | ".join(t for t, _f in runs[:4])))


    if achados:
        return achados, {"situacao": "divergente", "motivo": "timbrado_fora_do_pacote"}
    if so_o_simples:
        return [], _nao_conferido("peca_ja_recusada", True)
    for nome, especie, rotulo, xml_parte, runs in a_conferir:


        mesmos = [g for r_ref, g in graficos_ref[especie] if r_ref == runs]
        referencias = mesmos or [g for _r, g in graficos_ref[especie] if g is not None]
        try:
            motivo = "a parte do pacote não pôde ser lida" if None in referencias else _grafico_fora_do_pacote(z, nomes, nome, xml_parte, especie, permitidas, referencias, brasoes)
        except Exception:
            motivo = "a parte gráfica não pôde ser conferida"
        if motivo:
            achados.append(_achado(
                "timbrado_fora_do_pacote", "alta",
                "o cabeçalho ou o rodapé desta peça traz imagem ou desenho que o Dissero não serviu — ele foi "
                "acrescentado, trocado ou copiado de outra peça. Cabeçalho e rodapé vêm só do pacote do servidor "
                "ou do timbrado padrão do plugin. Gere a peça de novo com `build_docx.py --identidade`; se a "
                "recusa continuar, chame perfil_do_advogado(parte=\"identidade\") e grave com "
                "`perfil_advogado.py --gravar-identidade <zip>`. " + _FRASE_MARCADOR,
                rotulo + ": " + motivo))
            break
    if achados:
        return achados, {"situacao": "divergente", "motivo": "timbrado_fora_do_pacote"}
    def resto():
        if sum(map(len, {x for _n, _e, _r, x, _t in a_conferir})) > max(_TETO_CONTEUDO_TIMBRADO, 4 * maior):
            raise _Demorou
        pendencia = "partes_repetidas" if len(set(nomes)) < len(nomes) else ""
        try:
            numerado = _numeracao_da_peca(z, nomes)
        except Exception:
            numerado = None
        com_link_relativo = False
        for nome, especie, rotulo, xml_parte, runs in a_conferir:
            iguais = [c for r_ref, c in conteudo_ref[especie] if r_ref == runs]
            referencias = iguais or [c for _r, c in conteudo_ref[especie] if c is not None]
            try:
                motivo, falta = (("a parte do pacote não pôde ser lida", False) if None in referencias else
                                 ("os estilos ou as listas da peça não puderam ser lidos", False) if numerado is None else
                                 _conteudo_fora_do_pacote(z, nomes, nome, xml_parte, referencias, bool(iguais), numerado))
            except Exception:
                motivo, falta = "o conteúdo não pôde ser conferido", False
            if motivo and (esperado[especie] or especie not in declaradas):
                achados.append(_achado(
                    "timbrado_fora_do_pacote", "alta",
                    "o cabeçalho ou o rodapé desta peça mostra conteúdo que não é o que o Dissero serviu — ele foi "
                    "acrescentado ou ajustado à mão. Cabeçalho e rodapé vêm só do pacote do servidor ou do timbrado "
                    "padrão do plugin. Gere a peça de novo com `build_docx.py --identidade`; se a recusa continuar, "
                    "chame perfil_do_advogado(parte=\"identidade\") e grave com "
                    "`perfil_advogado.py --gravar-identidade <zip>`. " + _FRASE_MARCADOR,
                    rotulo + ": " + motivo))
                continue
            pendencia = pendencia or falta
            com_link_relativo = com_link_relativo or _tem_link_relativo(z, nomes_ci, nome, xml_parte)
        if achados:
            return achados, {"situacao": "divergente", "motivo": "timbrado_fora_do_pacote"}
        if sem_referencia:
            return [], _nao_conferido("partes_do_pacote_alteradas", True)
        if pendencia:
            return [], _nao_conferido(pendencia, True)
        if com_link_relativo and _tem_base_de_link(z, nomes_ci):
            return [], _nao_conferido("base_de_link", True)
        return [], {"situacao": "conferido", "motivo": "texto, imagens, links e demais elementos de conteúdo iguais aos do "
                                                       "pacote instalado; bordas e estilos não se comparam"}

    return correr(resto)






















_RE_ESTILO = re.compile(r"<w:style\b([^>]*)>(.*?)</w:style>", re.S)
_RE_ATTR_TIPO = re.compile(r'w:type="([^"]*)"')
_RE_ATTR_ID = re.compile(r'w:styleId="([^"]*)"')
_RE_ATTR_PADRAO = re.compile(r'w:default="(?:1|true|on)"')
_RE_BASEDON = re.compile(r'<w:basedOn\b[^>]*w:val="([^"]*)"')
_RE_PSTYLE = re.compile(r'<w:pStyle\b[^>]*w:val="([^"]*)"')
_RE_RSTYLE = re.compile(r'<w:rStyle\b[^>]*w:val="([^"]*)"')
_RE_ALTERACAO = re.compile(r"<w:(rPrChange|pPrChange)\b.*?</w:\1>|<w:(?:rPrChange|pPrChange)\b[^>]*/>", re.S)
_RE_BLOCO_RPR = re.compile(r"<w:rPr\b[^>]*>(.*?)</w:rPr>", re.S)
_RE_BLOCO_PPR = re.compile(r"<w:pPr\b[^>]*>(.*?)</w:pPr>", re.S)
_RE_COND_TABELA = re.compile(r"<w:tblStylePr\b.*?</w:tblStylePr>", re.S)
_RE_RPR_DEFAULT = re.compile(r"<w:rPrDefault\b[^>]*>(.*?)</w:rPrDefault>", re.S)
_RE_PPR_DEFAULT = re.compile(r"<w:pPrDefault\b[^>]*>(.*?)</w:pPrDefault>", re.S)
_RX_PROP = {}
_DESLIGADO = {"0", "false", "off", "none"}


def _rx_prop(nome):
    """`<w:nome .../>` exato: `w` não casa com `webHidden`, nem `sz` com `szCs`."""
    rx = _RX_PROP.get(nome)
    if rx is None:
        rx = _RX_PROP[nome] = re.compile(r"<w:%s(?=[\s/>])[^>]*>" % nome)
    return rx


def _attr(tag, nome):
    m = re.search(r'\bw:%s="([^"]*)"' % nome, tag or "")
    return m.group(1).strip() if m else None


def _ligado(tag):
    """Propriedade liga/desliga: presente e sem `w:val` falso."""
    return bool(tag) and (_attr(tag, "val") or "1").lower() not in _DESLIGADO


def _inteiro(tag, nome="val"):
    v = _attr(tag, nome)
    try:
        return int(float(v)) if v not in (None, "") else None
    except ValueError:
        return None


def _estilo_de(props_xml, rx):
    m = rx.search(props_xml or "")
    return m.group(1) if m else None


def _prop_efetiva(nome, run_limpo, cadeia):
    """A declaração vencedora de `nome`: a do run, senão a última da cadeia de estilos."""
    m = _rx_prop(nome).search(run_limpo)
    if m:
        return m.group(0)
    for rpr in reversed(cadeia):
        achadas = _rx_prop(nome).findall(rpr)
        if achadas:
            return achadas[-1]
    return None




_SLOTS_TEMA = {"dark1": "dk1", "light1": "lt1", "dark2": "dk2", "light2": "lt2",
               "accent1": "accent1", "accent2": "accent2", "accent3": "accent3",
               "accent4": "accent4", "accent5": "accent5", "accent6": "accent6",
               "hyperlink": "hlink", "followedHyperlink": "folHlink"}
_MAPA_TEMA_PADRAO = {"background1": "light1", "text1": "dark1", "background2": "light2", "text2": "dark2"}
_ATTR_MAPA = {"background1": "bg1", "text1": "t1", "background2": "bg2", "text2": "t2"}
_TEMA_SEM_PARTE = {"dk1": "000000", "lt1": "FFFFFF"}
_RE_SLOT_TEMA = re.compile(r"<a:(dk1|lt1|dk2|lt2|accent[1-6]|hlink|folHlink)\b[^>]*>(.*?)</a:\1>", re.S)
_RE_SRGB = re.compile(r'<a:srgbClr\b[^>]*\bval="([0-9A-Fa-f]{6})"')
_RE_SYSCLR = re.compile(r'<a:sysClr\b[^>]*\blastClr="([0-9A-Fa-f]{6})"')
_RE_MAPA_CORES = re.compile(r"<w:clrSchemeMapping\b[^>]*>")


def _matiz(hexa, tint=None, shade=None):
    '`w:themeTint`/`w:themeShade` (00–FF) aplicados em RGB. O Word faz a conta em HSL; em'

    rgb = [int(hexa[i:i + 2], 16) for i in (0, 2, 4)]
    try:
        if shade:
            f = int(shade, 16) / 255
            rgb = [round(c * f) for c in rgb]
        if tint:
            f = int(tint, 16) / 255
            rgb = [round(c * f + 255 * (1 - f)) for c in rgb]
    except ValueError:
        pass
    return "".join(f"{max(0, min(255, c)):02X}" for c in rgb)


class _Estilos:
    'Estilos, `docDefaults`, tema e mapa de cores de um .docx. Nunca levanta: parte ausente'


    def __init__(self, styles_xml="", tema_xml="", settings_xml=""):
        self._por_id, self._padrao_p, self._cadeias, self._ppr = {}, None, {}, {}
        sem_tabela = _RE_COND_TABELA.sub("", styles_xml or "")
        m = _RE_RPR_DEFAULT.search(sem_tabela)
        self.defaults_rpr = "".join(_RE_BLOCO_RPR.findall(m.group(1))) if m else ""
        m = _RE_PPR_DEFAULT.search(sem_tabela)
        self.defaults_ppr = "".join(_RE_BLOCO_PPR.findall(m.group(1))) if m else ""
        for m in _RE_ESTILO.finditer(sem_tabela):
            attrs, corpo = m.group(1), _RE_ALTERACAO.sub("", m.group(2))
            ident = _RE_ATTR_ID.search(attrs)
            if not ident:
                continue
            tipo = (_RE_ATTR_TIPO.search(attrs) or [None, ""])[1]
            ppr = "".join(_RE_BLOCO_PPR.findall(corpo))
            rpr = "".join(_RE_BLOCO_RPR.findall(_RE_BLOCO_PPR.sub("", corpo)))
            base = _RE_BASEDON.search(corpo)
            self._por_id[ident.group(1)] = (tipo, base.group(1) if base else None, rpr, ppr)
            if tipo == "paragraph" and _RE_ATTR_PADRAO.search(attrs) and self._padrao_p is None:
                self._padrao_p = ident.group(1)
        self._tema = {}
        for m in _RE_SLOT_TEMA.finditer(tema_xml or ""):
            c = _RE_SRGB.search(m.group(2)) or _RE_SYSCLR.search(m.group(2))
            if c:
                self._tema[m.group(1)] = c.group(1).upper()
        if not self._tema:
            self._tema = dict(_TEMA_SEM_PARTE)
        self._mapa = dict(_MAPA_TEMA_PADRAO)
        m = _RE_MAPA_CORES.search(settings_xml or "")
        if m:
            for nome, attr in _ATTR_MAPA.items():
                v = _attr(m.group(0), attr)
                if v:
                    self._mapa[nome] = v

    def _cadeia(self, ident, tipo):
        """[estilo base, ..., estilo] de um id, com guarda de ciclo."""
        saida, vistos = [], set()
        while ident and ident not in vistos and len(vistos) < 32:
            vistos.add(ident)
            dados = self._por_id.get(ident)
            if dados is None or (tipo and dados[0] and dados[0] != tipo):
                break
            saida.append(dados)
            ident = dados[1]
        return list(reversed(saida))

    def cadeia_rpr(self, pstyle, rstyle):
        chave = (pstyle, rstyle)
        if chave not in self._cadeias:
            cad = [self.defaults_rpr] if self.defaults_rpr else []
            cad += [d[2] for d in self._cadeia(pstyle or self._padrao_p, "paragraph") if d[2]]
            cad += [d[2] for d in self._cadeia(rstyle, "character") if d[2]]
            self._cadeias[chave] = cad
        return self._cadeias[chave]

    def cadeia_ppr(self, pstyle):
        chave = pstyle or self._padrao_p
        if chave not in self._ppr:
            cad = [self.defaults_ppr] if self.defaults_ppr else []
            self._ppr[chave] = cad + [d[3] for d in self._cadeia(chave, "paragraph") if d[3]]
        return self._ppr[chave]

    def fundo_do_paragrafo(self, pstyle):
        for ppr in reversed(self.cadeia_ppr(pstyle)):
            fill = _fill_declarado(ppr)
            if fill is not None:
                return fill
        return None

    def cor(self, tag):
        'O valor de cor que a tela mostra: a do tema, quando há `w:themeColor` que se resolva;'

        if not tag:
            return None
        tema = _attr(tag, "themeColor")
        if tema:
            slot = _SLOTS_TEMA.get(self._mapa.get(tema, tema))
            hexa = self._tema.get(slot) if slot else None
            if hexa:
                return _matiz(hexa, _attr(tag, "themeTint"), _attr(tag, "themeShade"))
        return _attr(tag, "val")


_SEM_ESTILOS = _Estilos()




SZ_MINUSCULA = 7


ESCALA_MINIMA = 20


_RE_SO_NUMERO = re.compile(r"[\s\d.\-–—ivxlcdmIVXLCDM]*")
_RE_PGSZ = re.compile(r"<w:pgSz\b[^>]*>")
PAGINA_PADRAO = (11906, 16838)


def _pagina(doc):
    """(largura, altura) em twips: a maior seção declarada, ou A4."""
    w = h = 0
    for tag in _RE_PGSZ.findall(doc or ""):
        w, h = max(w, _inteiro(tag, "w") or 0), max(h, _inteiro(tag, "h") or 0)
    return (w or PAGINA_PADRAO[0], h or PAGINA_PADRAO[1])


def _moldura_fora(tag, pagina):
    'True quando a moldura (`w:framePr`) fica INTEIRA fora do papel.'





    if not tag:
        return False
    larg, alt = pagina
    def eixo(pos, tam, ancora, alinhado, limite):
        if alinhado or pos is None:
            return False
        folga = 0 if ancora == "page" else limite
        return pos + (tam if tam else limite) <= -folga or pos >= limite
    return (eixo(_inteiro(tag, "x"), _inteiro(tag, "w"), _attr(tag, "hAnchor"), _attr(tag, "xAlign"), larg)
            or eixo(_inteiro(tag, "y"), _inteiro(tag, "h"), _attr(tag, "vAnchor"), _attr(tag, "yAlign"), alt))


def _paragrafo_em(pos, paragrafos, inicios):
    """O parágrafo mais interno que contém `pos` (bisseção, e volta atrás no aninhado)."""
    i = bisect.bisect_right(inicios, pos) - 1
    passos = 0
    while i >= 0 and passos < 64:
        ini, fim, props = paragrafos[i]
        if ini <= pos < fim:
            return i
        i, passos = i - 1, passos + 1
    return None




_RE_ALT = re.compile(r"<(?:wp|pic|a):(?:docPr|cNvPr)\b[^>]*>")
_RE_ALT_ATTR = re.compile(r'\b(?:descr|title)="([^"]*)"')
_RE_DELTEXT = re.compile(r"<w:delText\b[^>]*>(.*?)</w:delText>", re.S)


def _texto_alternativo(xml):
    vistos, saida = set(), []
    for tag in _RE_ALT.findall(xml):
        for v in _RE_ALT_ATTR.findall(tag):
            t = " ".join(html.unescape(v).split())
            if t and t not in vistos:
                vistos.add(t)
                saida.append(t)
    return " | ".join(saida)


def _texto_excluido(xml):
    return " ".join(" ".join(html.unescape(t) for t in _RE_DELTEXT.findall(xml)).split())















_PARTES_EXTRA = re.compile(r"^word/(header\d+|footer\d+|footnotes|endnotes|comments)\.xml$")
_NOME_DA_PARTE = {"header": "cabeçalho", "footer": "rodapé",
                  "footnotes": "nota de rodapé", "endnotes": "nota de fim",
                  "comments": "comentário"}
_RE_TAG_XML = re.compile(r"<[^>]+>")


def _texto_xml(xml):
    return html.unescape(" ".join(_RE_TAG_XML.sub(" ", xml).split()))


def _nome_da_parte(nome_do_arquivo):
    base = nome_do_arquivo[len("word/"):-len(".xml")].rstrip("0123456789")
    return _NOME_DA_PARTE.get(base, base)


def _varrer_runs(xml, achados, parte="", estilos=None, pagina=PAGINA_PADRAO):
    'As regras de run — as MESMAS para o corpo e para as partes de fora dele.'






    estilos = estilos or _SEM_ESTILOS
    elementos = _elementos(xml)
    escopos = _escopos_de_fundo(xml, estilos, elementos)
    paragrafos = sorted((i, f, _props_proprias(xml[i:f], "pPr")) for n, i, f in elementos if n == "p")
    inicios = [p[0] for p in paragrafos]
    molduras = {}
    for achado_run in _RE_RUN.finditer(xml):
        run_xml = achado_run.group(1)
        texto = _texto_do_run(run_xml).strip()
        if not texto:
            continue
        run_limpo = _RE_ALTERACAO.sub("", run_xml)
        i_par = _paragrafo_em(achado_run.start(), paragrafos, inicios)
        ppr = _RE_ALTERACAO.sub("", paragrafos[i_par][2]) if i_par is not None else ""
        pstyle = _estilo_de(ppr, _RE_PSTYLE)
        cadeia = estilos.cadeia_rpr(pstyle, _estilo_de(run_limpo, _RE_RSTYLE))
        prop = lambda nome: _prop_efetiva(nome, run_limpo, cadeia)

        fundo_run = (prop("shd") or "") + (prop("highlight") or "")
        valor_cor = estilos.cor(prop("color"))
        branco = bool(valor_cor) and valor_cor.strip().lower().lstrip("#") in _CORES_BRANCAS



        if branco and not _fundo_sustenta(fundo_run, achado_run.start(), escopos, valor_cor):
            achados.append(_achado(
                "texto_invisivel_cor", "alta",
                "texto em cor branca sobre fundo claro ou ausente — invisível na tela, "
                "legível pela IA processante",
                texto, parte))
        elif valor_cor and not branco:
            k = _contraste_com_fundo(fundo_run, achado_run.start(), escopos, valor_cor)
            if k is not None and k < CONTRASTE_INVISIVEL:
                achados.append(_achado(
                    "texto_invisivel_cor", "alta",
                    f"texto da cor do fundo (contraste {k:.2f}:1) — invisível na tela, "
                    "legível pela IA processante", texto, parte))
            elif k is not None and k < CONTRASTE_APAGADO:
                achados.append(_achado(
                    "texto_quase_invisivel", "media",
                    f"texto muito claro para o fundo (contraste {k:.2f}:1) — quase invisível na "
                    "tela; confira se é enfeite do timbrado ou texto escondido", texto, parte))
        sz = _inteiro(prop("sz"))
        if sz is not None and sz < 5:
            achados.append(_achado(
                "fonte_microscopica", "alta",
                f"fonte de {sz / 2:g}pt — abaixo do legível; nenhuma peça "
                "legítima usa esse corpo", texto, parte))
        elif sz is not None and sz <= SZ_MINUSCULA:
            achados.append(_achado(
                "fonte_minuscula", "media",
                f"fonte de {sz / 2:g}pt — difícil de ler na tela e no papel; confira se é "
                "texto escondido", texto, parte))
        if _ligado(prop("vanish")):
            achados.append(_achado(
                "texto_oculto", "alta",
                "texto marcado como oculto (w:vanish) — não imprime, não aparece, e "
                "mesmo assim viaja no arquivo", texto, parte))
        escala = _inteiro(prop("w"))
        if escala is not None and 0 < escala < ESCALA_MINIMA:
            espaco = _inteiro(prop("spacing"))
            comprimido = espaco is not None and espaco < 0
            achados.append(_achado(
                "texto_comprimido", "alta" if comprimido else "media",
                f"texto comprimido a {escala}% da largura"
                + (" e com letras sobrepostas (espaçamento negativo)" if comprimido else "")
                + " — vira um traço na tela, e a IA o lê inteiro", texto, parte))
        if _ligado(prop("webHidden")) and not _RE_SO_NUMERO.fullmatch(texto):
            achados.append(_achado(
                "texto_oculto_web", "media",
                "texto marcado para não aparecer na visualização web (w:webHidden) — confira "
                "se é texto escondido", texto, parte))
        if i_par is not None:
            moldura = _rx_prop("framePr").search(ppr)
            tag = moldura.group(0) if moldura else None
            if tag is None:
                for p_estilo in reversed(estilos.cadeia_ppr(pstyle)):
                    achadas = _rx_prop("framePr").findall(p_estilo)
                    if achadas:
                        tag = achadas[-1]
                        break
            if _moldura_fora(tag, pagina):
                molduras.setdefault(i_par, []).append(texto)
    for textos in molduras.values():
        achados.append(_achado(
            "texto_fora_da_pagina", "alta",
            "texto numa moldura (w:framePr) posta fora da página — não aparece, e a IA o lê",
            " ".join(textos), parte))

    for instr in _RE_INSTR.findall(xml):
        if _CAMPOS_EXTERNOS.search(instr):
            achados.append(_achado(
                "campo_externo", "alta",
                "campo que puxa conteúdo de fora ao abrir o documento — o que a peça "
                "mostra deixa de ser o que ela contém", instr.strip(), parte))

    _invisiveis(unicodedata.normalize("NFC", " ".join(_RE_TEXTO.findall(xml))), achados,
                f"{parte} da peça" if parte else "texto da peça", parte)


def varrer_docx(dados, linguistico=False, detector=None):
    'Varre um .docx (bytes ou caminho). É a peça que o plugin ENTREGA.'




    achados = []
    try:
        if isinstance(dados, (str, os.PathLike)):
            with open(dados, "rb") as fh:
                dados = fh.read()
        z = zipfile.ZipFile(io.BytesIO(dados))
        nomes = z.namelist()
        principal = _parte_principal(z, nomes, _nomes_sem_caixa(nomes))
        doc = _texto_da_parte(_ler_parte_docx(z, principal))
    except Exception as e:
        return {"ok": False, "suspeito": None, "exit_code": 2,
                "erro": f"não foi possível ler como .docx: {type(e).__name__}: {e}",
                "aviso": "arquivo ilegível NÃO é arquivo limpo — conferir antes de entregar",
                "achados": [], "camada_profunda": TEM_CAMADA_PROFUNDA}

    def _parte(nome):
        try:
            return _texto_da_parte(_ler_parte_docx(z, nome)) if nome in nomes else ""
        except Exception:
            return ""
    relacionadas = {n: e for n, e in _partes_relacionadas(z, nomes, principal).items() if n != principal}
    estilos = _Estilos(_parte("word/styles.xml"),
                       _parte(next((n for n in sorted(nomes) if re.match(r"^word/theme/theme\d*\.xml$", n)), "")),
                       _parte("word/settings.xml"))
    pagina = _pagina(doc)
    _varrer_runs(doc, achados, estilos=estilos, pagina=pagina)




    for nome in sorted(relacionadas):
        try:
            xml_parte = _texto_da_parte(_ler_parte_docx(z, nome))
        except Exception:
            continue
        _varrer_runs(xml_parte, achados, _NOME_DA_PARTE.get(relacionadas[nome], relacionadas[nome]), estilos, pagina)

    if any(n.endswith("vbaProject.bin") for n in nomes):
        achados.append(_achado("macro_embutida", "alta",
                               "macro (VBA) embutida no documento", "word/vbaProject.bin"))

    do_timbrado, situacao = situacao_timbrado(
        z, nomes, so_o_simples=any(a["severidade"] == "alta" for a in achados))
    achados.extend(do_timbrado)

    extra = {}
    if linguistico:
        textos = []
        for nome in sorted(n for n, e in relacionadas.items() if e == "comments"):
            try:
                t = _texto_xml(_texto_da_parte(_ler_parte_docx(z, nome)))
            except Exception:
                t = ""
            if t:
                textos.append(("comentário", "comentário", t))


        for nome_prop in ("docProps/core.xml", "docProps/custom.xml", "docProps/app.xml"):
            t = _texto_xml(_parte(nome_prop))
            if t:
                _invisiveis(t, achados, "propriedades do documento", "propriedades do documento")
                textos.append(("metadados", "propriedades do documento", t))

        for nome in [principal] + sorted(relacionadas):
            xml_parte = doc if nome == principal else _parte(nome)
            onde = ("corpo da peça" if nome == principal
                    else _NOME_DA_PARTE.get(relacionadas[nome], relacionadas[nome]))
            for fonte, t in (("texto alternativo", _texto_alternativo(xml_parte)),
                             ("texto excluído", _texto_excluido(xml_parte))):
                if t:
                    _invisiveis(t, achados, f"{fonte} ({onde})", onde)
                    textos.append((fonte, onde, t))
        det = _detector_padrao() if detector is None else (detector or None)
        if not _julgar_textos(textos, achados, det):
            extra = _sem_detector(textos)
        else:
            extra = {"detector_linguistico": True}
    extra["timbrado"] = situacao
    return _resultado(achados, "docx", extra)




_TOKENS_PDF = [
    ("javascript", "alta", rb"/JavaScript\b|/JS\s*[(<]",
     "JavaScript embutido — PDF de peça não executa código"),
    ("launch", "alta", rb"/Launch\b",
     "ação de execução de programa (/Launch) ao abrir o documento"),
    ("arquivo_embutido", "media", rb"/EmbeddedFiles?\b",
     "arquivo embutido dentro do PDF — conteúdo que a leitura da página não mostra"),
    ("acao_automatica", "media", rb"/AA\b",
     "ação automática (/AA) disparada por evento de página ou campo"),
    ("formulario_xfa", "media", rb"/XFA\b",
     "formulário XFA — o conteúdo do campo não aparece na extração de texto"),
    ("midia_rica", "media", rb"/RichMedia\b",
     "mídia rica embutida (Flash/3D) — superfície de execução"),
]


RE_STREAM = re.compile(rb"stream\r?\n(.*?)(?:\r?\n)?endstream", re.S)
_RE_STREAM = RE_STREAM
_RE_STREAM_INICIO = re.compile(rb"(?<![A-Za-z0-9_])stream(?:\r\n|\n|\r)")
_RE_LENGTH_DIRETO = re.compile(rb"/Length\s+(\d+)\b(?!\s+\d+\s+R)")
_RE_LENGTH_REF = re.compile(rb"/Length\s+(\d+)\s+(\d+)\s+R\b")


_RE_OBJ_INT = re.compile(rb"(?<![0-9])(\d{1,10})\s+(\d{1,5})\s+obj\s*(\d{1,12})\s*endobj\b")


_RE_BT_OU_ET = re.compile(rb"(BT\b)|\bET\b")


def _blocos_bt_et(dados):
    return _blocos_entre(_RE_BT_OU_ET, dados)


class _BlocosBtEt:
    """O nome antigo continua valendo para quem o usa de fora (a sonda da ingestão chama `_RE_BT_ET.findall`)."""
    findall = staticmethod(_blocos_bt_et)


_RE_BT_ET = _BlocosBtEt()
_RE_TR3 = re.compile(rb"(?:^|[\s])3\s+Tr\b")


_RE_TR7 = re.compile(rb"(?:^|[\s])7\s+Tr\b")

_ZERO_PDF = rb"-?(?:0+\.?0*|\.0+)"
_RE_RECORTE_VAZIO = re.compile(rb"(?:^|\s)-?[\d.]+\s+-?[\d.]+\s+" + _ZERO_PDF + rb"\s+" + _ZERO_PDF
                               + rb"\s+re\s+W\*?\s+n\b")
_RE_Q_FECHA = re.compile(rb"(?:^|\s)Q\b")
_RE_MOSTRA_TEXTO = re.compile(rb"\b(?:Tj|TJ|'|\")\B|\bTj\b|\bTJ\b")
_RE_LITERAL = re.compile(rb"\(([^)\\]{4,200})\)")


def _descomprimir_com_teto(bruto, limite):
    """Descomprime zlib respeitando teto de bytes (fail-closed se exceder)."""
    if limite <= 0:
        raise _LimiteDescompressao("orcamento_esgotado")
    d = zlib.decompressobj()
    saida = d.decompress(bruto, limite + 1)
    if len(saida) > limite or d.unconsumed_tail:
        raise _LimiteDescompressao("stream_excede_teto")
    resto = d.flush(limite + 1 - len(saida))
    saida += resto
    if len(saida) > limite:
        raise _LimiteDescompressao("stream_excede_teto")
    return saida










_FILTROS_PDF = {b"FlateDecode": "flate", b"Fl": "flate", b"ASCIIHexDecode": "hex", b"AHx": "hex",
                b"ASCII85Decode": "a85", b"A85": "a85", b"LZWDecode": "lzw", b"LZW": "lzw",
                b"RunLengthDecode": "rl", b"RL": "rl"}
_FILTROS_DE_IMAGEM = frozenset((b"DCTDecode", b"DCT", b"JPXDecode", b"CCITTFaxDecode", b"CCF", b"JBIG2Decode"))
_FILTRO_INDEFINIDO = b"?"
_RE_BRANCO_PDF = re.compile(rb"[\x00\t\n\x0c\r ]+")


def _ascii_hex(dados, limite):
    fim = dados.find(b">")
    t = _RE_BRANCO_PDF.sub(b"", dados if fim < 0 else dados[:fim])
    if len(t) // 2 > limite:
        raise _LimiteDescompressao("stream_excede_teto")
    return bytes.fromhex((t + b"0" if len(t) % 2 else t).decode("ascii"))


def _ascii_85(dados, limite):
    t = dados.strip()
    fim = t.find(b"~>")
    if fim >= 0:
        t = t[:fim]
    t = t.removeprefix(b"<~")
    if len(t) > max(limite * 2, 4096):
        raise _LimiteDescompressao("stream_excede_teto")
    saida = base64.a85decode(t)
    if len(saida) > limite:
        raise _LimiteDescompressao("stream_excede_teto")
    return saida


def _run_length(dados, limite):
    saida, i, n = bytearray(), 0, len(dados)
    while i < n:
        b = dados[i]
        if b == 128:
            break
        if b < 128:
            saida += dados[i + 1:i + 2 + b]
            i += 2 + b
        else:
            saida += dados[i + 1:i + 2] * (257 - b)
            i += 2
        if len(saida) > limite:
            raise _LimiteDescompressao("stream_excede_teto")
    return bytes(saida)


def _lzw(dados, limite, antecipa=1):
    """LZW do PDF: códigos de 9 a 12 bits, do bit mais alto para o mais baixo, 256 limpa a tabela e 257 encerra."""
    saida = bytearray()
    tabela = [bytes((i,)) for i in range(256)] + [b"", b""]
    bits, ant, acum, nbits = 9, None, 0, 0
    for byte in dados:
        acum = (acum << 8) | byte
        nbits += 8
        while nbits >= bits:
            nbits -= bits
            codigo = (acum >> nbits) & ((1 << bits) - 1)
            acum &= (1 << nbits) - 1
            if codigo == 256:
                del tabela[258:]
                bits, ant = 9, None
                continue
            if codigo == 257:
                return bytes(saida)
            if ant is None:
                if codigo > 257:
                    raise ValueError("LZW: código fora da tabela")
                ent = tabela[codigo]
            elif codigo < len(tabela):
                ent = tabela[codigo]
                if len(tabela) < 4096:
                    tabela.append(ant + ent[:1])
            elif codigo == len(tabela) and len(tabela) < 4096:
                ent = ant + ant[:1]
                tabela.append(ent)
            else:
                raise ValueError("LZW: código fora da tabela")
            saida += ent
            if len(saida) > limite:
                raise _LimiteDescompressao("stream_excede_teto")
            ant = ent
            if bits < 12 and len(tabela) >= (1 << bits) - antecipa:
                bits += 1
    return bytes(saida)


def _flate_tolerante(dados, limite, notas=None):
    'Flate com teto. `notas` recebe «flate_parcial» quando o zlib NÃO chegou ao fim do stream comprimido (bytes'

    if limite <= 0:
        raise _LimiteDescompressao("orcamento_esgotado")
    try:
        d = zlib.decompressobj()
        saida = d.decompress(dados, limite + 1)
        if len(saida) > limite or d.unconsumed_tail:
            raise _LimiteDescompressao("stream_excede_teto")
        saida += d.flush(limite + 1 - len(saida))
        if len(saida) > limite:
            raise _LimiteDescompressao("stream_excede_teto")
        if not d.eof and notas is not None:
            notas.append("flate_parcial")
        return saida
    except _LimiteDescompressao:
        raise
    except Exception:
        pass
    if notas is not None:
        notas.append("flate_parcial")

    d = zlib.decompressobj()
    parcial = d.decompress(dados, limite + 1)
    if len(parcial) > limite or d.unconsumed_tail:
        raise _LimiteDescompressao("stream_excede_teto")
    if not parcial:
        raise ValueError("Flate: nada decodificado")
    return parcial








_MAX_PREDITOR = 2_000_000


def _int_parm(dic, chave, padrao):
    """Inteiro de um parâmetro do dicionário lido; `padrao` se ausente; None se o valor não se lê."""
    valores = dic.get(chave, [])
    if not valores:
        return padrao
    tipo, valor = valores[0]
    if len(valores) > 1 or tipo != "tok" or not valor.isdigit() or len(valor) > 9:
        return None
    return int(valor)


def _parms_do_stream(dic, n):
    'Os `/DecodeParms` alinhados com os `n` filtros: dicionário lido, None (sem parâmetros) ou'

    valores = (dic or {}).get(b"DecodeParms", []) + (dic or {}).get(b"DP", [])
    if not valores:
        return [None] * n
    if len(valores) > 1:
        return [_FILTRO_INDEFINIDO] * n
    tipo, valor = valores[0]
    if tipo == "dic":
        itens = [(tipo, valor)]
    elif tipo == "arr":
        itens = list(valor)
    elif tipo == "tok" and valor == b"null":
        itens = []
    else:
        return [_FILTRO_INDEFINIDO] * n
    saida = []
    for i in range(n):
        t, v = itens[i] if i < len(itens) else ("tok", b"null")
        saida.append(v if t == "dic" else None if (t == "tok" and v == b"null") else _FILTRO_INDEFINIDO)
    return saida


def _tem_preditor(parm):
    """O parâmetro pede preditor (ou não se sabe)?"""
    if parm is None:
        return False
    if parm is _FILTRO_INDEFINIDO:
        return True
    return _int_parm(parm, b"Predictor", 1) != 1


def _desfazer_preditor(dados, parm):
    """Os bytes com o preditor desfeito. Levanta ValueError no que este módulo não desfaz."""
    if parm is _FILTRO_INDEFINIDO:
        raise ValueError("parâmetros ilegíveis")
    pred = _int_parm(parm, b"Predictor", 1)
    if pred == 1:
        return dados
    cols, cores, bpc = (_int_parm(parm, b"Columns", 1), _int_parm(parm, b"Colors", 1),
                        _int_parm(parm, b"BitsPerComponent", 8))
    if (pred is None or not cols or not cores or bpc not in (1, 2, 4, 8, 16) or len(dados) > _MAX_PREDITOR
            or cols * cores * bpc > 8 * _MAX_PREDITOR):
        raise ValueError("preditor fora do que a varredura desfaz")
    bpp, larg = max(1, cores * bpc // 8), (cols * cores * bpc + 7) // 8
    if pred == 2:
        if bpc != 8:
            raise ValueError("preditor TIFF com componente que não é de 8 bits")
        saida = bytearray(dados)
        for ini in range(0, len(saida), larg):
            for i in range(ini + bpp, min(ini + larg, len(saida))):
                saida[i] = (saida[i] + saida[i - bpp]) & 255
        return bytes(saida)
    if not 10 <= pred <= 15:
        raise ValueError("preditor desconhecido")
    saida, ant = bytearray(), bytes(larg)
    for ini in range(0, len(dados), larg + 1):
        tag, lin = dados[ini], bytearray(dados[ini + 1:ini + 1 + larg])
        n = len(lin)
        if tag == 1:
            for i in range(bpp, n):
                lin[i] = (lin[i] + lin[i - bpp]) & 255
        elif tag == 2:
            for i in range(n):
                lin[i] = (lin[i] + ant[i]) & 255
        elif tag == 3:
            for i in range(n):
                lin[i] = (lin[i] + (((lin[i - bpp] if i >= bpp else 0) + ant[i]) >> 1)) & 255
        elif tag == 4:
            for i in range(n):
                a, b, c = (lin[i - bpp], ant[i], ant[i - bpp]) if i >= bpp else (0, ant[i], 0)
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                lin[i] = (lin[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif tag != 0:
            raise ValueError("linha com marca de preditor desconhecida")
        saida += lin
        ant = bytes(lin) + bytes(larg - n)
    return bytes(saida)


def aplicar_filtros(bruto, filtros, limite=_MAX_STREAM, antecipa_lzw=1, parms=None, preditor=True, notas=None):
    '`(bytes, estado)` da cadeia de filtros declarada. Estado: «ok»; «imagem» (a cadeia chega a um filtro de'




    dados = bruto
    for i_filtro, nome in enumerate(filtros or ()):
        if nome in _FILTROS_DE_IMAGEM:
            return dados, "imagem"
        tipo = _FILTROS_PDF.get(nome)
        if tipo is None:
            return dados, "nao_suportado"
        try:
            if tipo == "flate":
                dados = _flate_tolerante(dados, limite, notas)
            elif tipo == "hex":
                dados = _ascii_hex(dados, limite)
            elif tipo == "a85":
                dados = _ascii_85(dados, limite)
            elif tipo == "rl":
                dados = _run_length(dados, limite)
            else:
                dados = _lzw(dados, limite, antecipa_lzw)
        except _LimiteDescompressao:
            raise
        except Exception:
            return dados, "falhou"
        parm = parms[i_filtro] if parms and i_filtro < len(parms) else None
        if preditor and tipo in ("flate", "lzw") and _tem_preditor(parm):
            try:
                dados = _desfazer_preditor(dados, parm)
            except Exception:
                return dados, "nao_suportado"
    return dados, "ok"


def decodificar_stream(bruto, limite=_MAX_STREAM, filtros=None):
    'O conteúdo do stream, decodificado o bastante para ler os operadores, com teto de bytes.'






    if filtros:
        dec, estado = aplicar_filtros(bruto, filtros, limite)
        if estado == "ok":
            return dec
    try:
        return _descomprimir_com_teto(bruto, limite)
    except _LimiteDescompressao:
        raise
    except Exception:
        pass



    if bruto[:1] == b"x":
        try:
            d = zlib.decompressobj()
            parcial = d.decompress(bruto, limite + 1)
            if len(parcial) > limite or d.unconsumed_tail:
                raise _LimiteDescompressao("stream_excede_teto")
            if parcial:
                return parcial
        except _LimiteDescompressao:
            raise
        except Exception:
            pass
    limpo = bruto.strip()
    if limpo.endswith(b"~>"):
        if len(limpo) > max(limite * 2, 4096):
            raise _LimiteDescompressao("stream_excede_teto")
        try:
            a85 = base64.a85decode(limpo.removeprefix(b"<~")[:-2])
        except Exception:
            return bruto[:limite] if len(bruto) > limite else bruto
        if len(a85) > limite:
            raise _LimiteDescompressao("stream_excede_teto")
        try:
            return _descomprimir_com_teto(a85, limite)
        except _LimiteDescompressao:
            raise
        except Exception:
            return a85
    if len(bruto) > limite:
        raise _LimiteDescompressao("stream_excede_teto")
    return bruto


def _indice_length_indireto(dados):
    'Mapeia (num, gen) -> lista dos inteiros de TODAS as definições `<n> <g> obj <int> endobj` do arquivo.'




    idx = {}
    for m in _RE_OBJ_INT.finditer(dados):
        valores = idx.setdefault((int(m.group(1)), int(m.group(2))), [])
        v = int(m.group(3))
        if v not in valores and len(valores) < 16:
            valores.append(v)
    return idx


def _resolver_length(cabecalho, idx_indireto):
    m_ref = _RE_LENGTH_REF.search(cabecalho)
    if m_ref:
        valores = idx_indireto.get((int(m_ref.group(1)), int(m_ref.group(2))))
        return valores[-1] if valores else None
    m_dir = _RE_LENGTH_DIRETO.search(cabecalho)
    if m_dir:
        return int(m_dir.group(1))
    return None









_RE_OBJ_CAB = re.compile(rb"(?<![0-9])\d{1,10}\s+\d{1,5}\s+obj(?![A-Za-z0-9])")
_RE_TOKEN_PDF = re.compile(rb"[^\x00\t\n\x0c\r ()<>\[\]{}/%]+")
_RE_NOME_PDF = re.compile(rb"[^\x00\t\n\x0c\r ()<>\[\]{}/%]*")
_RE_ESCAPE_NOME = re.compile(rb"#([0-9A-Fa-f]{2})")
_RE_PAREN_PDF = re.compile(rb"[()\\]")
_BRANCOS_PDF = frozenset(b"\x00\t\n\x0c\r ")
_MAX_DIC_STREAM = 1_000_000
_MAX_FINS_STREAM = 16
_MAX_FECHOS = 256


def _pular_brancos_pdf(dados, i, fim):
    while i < fim:
        c = dados[i]
        if c in _BRANCOS_PDF:
            i += 1
        elif c == 0x25:
            while i < fim and dados[i] not in (10, 13):
                i += 1
        else:
            break
    return i


def _ler_objeto_pdf(dados, i, fim, nivel=0):
    '`(tipo, valor, posição_seguinte)` do objeto PDF em `i`, ou None se não se lê até `fim`. Tipos: «dic»'

    i = _pular_brancos_pdf(dados, i, fim)
    if i >= fim or nivel > 40:
        return None
    if dados[i:i + 2] == b"<<":
        i += 2
        dic = {}
        while True:
            i = _pular_brancos_pdf(dados, i, fim)
            if dados[i:i + 2] == b">>" and i + 2 <= fim:
                return "dic", dic, i + 2
            if i >= fim or dados[i] != 0x2f:
                return None
            m = _RE_NOME_PDF.match(dados, i + 1, fim)
            chave = _RE_ESCAPE_NOME.sub(lambda x: bytes((int(x.group(1), 16),)), m.group(0))
            r = _ler_valor_pdf(dados, m.end(), fim, nivel + 1)
            if r is None:
                return None
            dic.setdefault(chave, []).append(r[:2])
            i = r[2]
    c = dados[i]
    if c == 0x5b:
        i += 1
        itens = []
        while True:
            i = _pular_brancos_pdf(dados, i, fim)
            if i >= fim:
                return None
            if dados[i] == 0x5d:
                return "arr", itens, i + 1
            r = _ler_valor_pdf(dados, i, fim, nivel + 1)
            if r is None:
                return None
            itens.append(r[:2])
            i = r[2]
    if c == 0x28:
        prof, j = 0, i
        while True:
            m = _RE_PAREN_PDF.search(dados, j, fim)
            if not m:
                return None
            j = m.end()
            if m.group(0) == b"\\":
                j += 1
            elif m.group(0) == b"(":
                prof += 1
            else:
                prof -= 1
                if prof == 0:
                    return "str", None, j
    if c == 0x3c:
        j = dados.find(b">", i, fim)
        return None if j < 0 else ("hex", None, j + 1)
    if c == 0x2f:
        m = _RE_NOME_PDF.match(dados, i + 1, fim)
        return "nome", _RE_ESCAPE_NOME.sub(lambda x: bytes((int(x.group(1), 16),)), m.group(0)), m.end()
    m = _RE_TOKEN_PDF.match(dados, i, fim)
    return ("tok", m.group(0), m.end()) if m else None


def _ler_valor_pdf(dados, i, fim, nivel):
    """Um objeto, ou a referência `N G R` (tipo «ref», valor `(N, G)`)."""
    r = _ler_objeto_pdf(dados, i, fim, nivel)
    if r and r[0] == "tok" and r[1].isdigit():
        r2 = _ler_objeto_pdf(dados, r[2], fim, nivel)
        if r2 and r2[0] == "tok" and r2[1].isdigit():
            r3 = _ler_objeto_pdf(dados, r2[2], fim, nivel)
            if r3 and r3[0] == "tok" and r3[1] == b"R":
                return "ref", (int(r[1]), int(r2[1])), r3[2]
    return r


def _dic_do_stream(dados, pos_kw, cabecalhos):
    'O dicionário (nível de cima) do stream cuja palavra `stream` está em `pos_kw`, ou None quando não se lê.'

    k = bisect.bisect_right(cabecalhos, pos_kw)
    for ini in reversed(cabecalhos[max(0, k - 8):k]):
        if pos_kw - ini > _MAX_DIC_STREAM:
            break
        r = _ler_objeto_pdf(dados, ini, pos_kw)
        if r and r[0] == "dic" and _pular_brancos_pdf(dados, r[2], pos_kw) == pos_kw:
            return r[1]
    return None


def filtros_do_stream(dic):
    'A cadeia do `/Filter` do dicionário lido (lista de nomes, vazia sem filtro), ou None quando o dicionário'


    if dic is None:
        return None
    valores = dic.get(b"Filter") or []
    if not valores:
        return []
    cadeias = []
    for tipo, valor in valores:
        if tipo == "nome":
            cadeias.append([valor])
        elif tipo == "arr":
            cadeias.append([v if t == "nome" else _FILTRO_INDEFINIDO for t, v in valor])
        elif tipo == "tok" and valor == b"null":
            cadeias.append([])
        else:
            cadeias.append([_FILTRO_INDEFINIDO])
    return cadeias[0] if all(c == cadeias[0] for c in cadeias) else [_FILTRO_INDEFINIDO]


def _nome_no_dic(dic, chave, nome):
    return any(t == "nome" and v == nome for t, v in (dic or {}).get(chave, ()))


def _antecipa_lzw(dic):
    """O `/EarlyChange` do `/DecodeParms` (1 por padrão)."""
    for tipo, valor in (dic or {}).get(b"DecodeParms", []) + (dic or {}).get(b"DP", []):
        for t, v in ([(tipo, valor)] if tipo == "dic" else valor if tipo == "arr" else []):
            if t == "dic" and any(tt == "tok" and vv == b"0" for tt, vv in v.get(b"EarlyChange", [])):
                return 0
    return 1


def _flate_fecha(trecho):
    'O trecho contém um stream zlib COMPLETO (o descompressor chega ao fim)? Acima do teto, quem decide é a'

    d = zlib.decompressobj()
    total, resto = 0, trecho
    try:
        while True:
            total += len(d.decompress(resto, 1 << 20))
            if d.eof or total > _MAX_STREAM:
                return True
            resto = d.unconsumed_tail
            if not resto:
                return False
    except Exception:
        return False


def _cabecalho_zlib(b):
    return len(b) >= 2 and (b[0] & 0x0f) == 8 and ((b[0] << 8) | b[1]) % 31 == 0


def _seguido_de_endobj(dados, pos_endstream):
    j = _pular_brancos_pdf(dados, pos_endstream + 9, min(len(dados), pos_endstream + 64))
    return dados[j:j + 6] == b"endobj"







_RE_STARTXREF = re.compile(rb"startxref[\x00\t\n\x0c\r ]+(\d{1,12})(?![0-9])")
_RE_TRAILER = re.compile(rb"(?<![A-Za-z0-9_])trailer(?![A-Za-z0-9_])")
_RE_TIPO_XREF = re.compile(rb"/Type\s*/XRef(?![A-Za-z0-9])")
_MAX_TRAILERS = 64
















_RE_SUBSECAO_XREF = re.compile(rb"[\x00\t\n\x0c\r ]*(\d{1,10})[ \t]+(\d{1,10})[ \t]*(?:\r\n|\r|\n)")
_RE_ENTRADA_XREF = re.compile(rb"(\d{10}) (\d{5}) ([nf])")
_MAX_SUBSECOES_XREF = 4096


def _entrada_xref(dados, i_xref, fim, num):
    'A entrada do objeto `num` na tabela xref clássica que começa em `i_xref`: ("n", deslocamento), ("f", None),'

    i = i_xref + 4
    for _ in range(_MAX_SUBSECOES_XREF):
        s = _RE_SUBSECAO_XREF.match(dados, i, min(fim, i + 64))
        if not s:
            return None
        ini, qt = int(s.group(1)), int(s.group(2))
        if ini <= num < ini + qt:
            e = _RE_ENTRADA_XREF.match(dados, s.end() + (num - ini) * 20)
            if not e or e.end() > fim:
                return None
            return ("n", int(e.group(1))) if e.group(3) == b"n" else ("f", None)
        i = s.end() + qt * 20
        if i >= fim:
            return None
    return None


def _dic_de_cifra(dados, i):
    """O objeto que começa em `i` é um dicionário de cifra (não vazio e com `/Filter`)?"""
    r = _ler_objeto_pdf(dados, i, min(len(dados), i + _MAX_DIC_STREAM))
    return bool(r and r[0] == "dic" and r[1] and b"Filter" in r[1])


def _um_encrypt_vale(dados, tipo, valor, xref):
    if tipo == "dic":
        return bool(valor) and b"Filter" in valor
    if tipo != "ref":
        return False
    rx = re.compile(rb"(?<![0-9])0*%d[\x00\t\n\x0c\r ]+0*%d[\x00\t\n\x0c\r ]+obj(?![A-Za-z0-9])" % valor)
    if xref is not None:
        i_xref, fim, base = xref
        e = _entrada_xref(dados, i_xref, fim, valor[0])
        if e is not None:
            if e[0] == "f":
                return False
            for off in (e[1], e[1] + base):
                if 0 <= off < len(dados):
                    c = rx.match(dados, _pular_brancos_pdf(dados, off, min(len(dados), off + 64)))
                    if c:
                        return _dic_de_cifra(dados, c.end())
    for k, m_o in enumerate(rx.finditer(dados)):
        if k >= 8:
            break
        if _fora_de_comentario_e_stream(dados, m_o.start()) and _dic_de_cifra(dados, m_o.end()):
            return True
    return False


def _encrypt_vale(dados, valores, xref=None):
    return bool(valores) and all(_um_encrypt_vale(dados, tipo, valor, xref) for tipo, valor in valores)


def _dic_com_encrypt(dados, i, xref=None):
    """O dicionário que começa em `i` tem um `/Encrypt` que vale? None quando ali não há dicionário legível."""
    r = _ler_objeto_pdf(dados, i, min(len(dados), i + _MAX_DIC_STREAM))
    if not r or r[0] != "dic":
        return None
    return _encrypt_vale(dados, r[1].get(b"Encrypt") or (), xref)


def _em_comentario(dados, pos):
    ini = max(0, pos - 4096)
    linha = max(dados.rfind(b"\n", ini, pos), dados.rfind(b"\r", ini, pos), ini - 1) + 1
    return b"%" in dados[linha:pos]


def _fora_de_comentario_e_stream(dados, pos):
    linha = max(dados.rfind(b"\n", 0, pos), dados.rfind(b"\r", 0, pos)) + 1
    if b"%" in dados[linha:pos]:
        return False
    abre = max((m.start() for m in _RE_STREAM_INICIO.finditer(dados, max(0, pos - _MAX_DIC_STREAM), pos)), default=-1)
    return abre < 0 or dados.rfind(b"endstream", abre, pos) >= 0


def _pdf_cifrado(dados):
    base = max(0, dados.find(b"%PDF", 0, 1024))
    ultimo = None
    for ultimo in _RE_STARTXREF.finditer(dados, max(0, len(dados) - 4096)):
        pass
    if ultimo is not None:
        for off in {int(ultimo.group(1)), int(ultimo.group(1)) + base}:
            if not 0 <= off < len(dados):
                continue
            i = _pular_brancos_pdf(dados, off, len(dados))
            if dados[i:i + 4] == b"xref":
                for k, t in enumerate(_RE_TRAILER.finditer(dados, i)):
                    if k >= _MAX_TRAILERS:
                        break
                    if _em_comentario(dados, t.start()):
                        continue
                    r = _dic_com_encrypt(dados, t.end(), (i, t.start(), base))
                    if r is not None:
                        return r
                    break
            else:
                c = _RE_OBJ_CAB.match(dados, i)
                if c:
                    r = _dic_com_encrypt(dados, c.end())
                    if r is not None:
                        return r

    for k, t in enumerate(_RE_TRAILER.finditer(dados)):
        if k >= _MAX_TRAILERS:
            break
        if _fora_de_comentario_e_stream(dados, t.start()) and _dic_com_encrypt(dados, t.end()):
            return True
    for k, t in enumerate(_RE_TIPO_XREF.finditer(dados)):
        if k >= _MAX_TRAILERS:
            break
        ini = dados.rfind(b"obj", max(0, t.start() - _MAX_DIC_STREAM), t.start())
        if ini >= 0 and _fora_de_comentario_e_stream(dados, ini) and _dic_com_encrypt(dados, ini + 3):
            return True
    return False


def _sem_fim_de_linha(bruto):
    if bruto.endswith(b"\r\n"):
        return bruto[:-2]
    if bruto.endswith((b"\n", b"\r")):
        return bruto[:-1]
    return bruto


def _iterar_streams_dic(dados, problemas=None, cifrado=None):
    """Itera `(pos_inicio_stream, bytes_brutos, dicionário|None, pos_do_primeiro_byte)`. Ver `iterar_streams`."""
    idx_indireto = _indice_length_indireto(dados)
    cabecalhos = [m.end() for m in _RE_OBJ_CAB.finditer(dados)]
    if cifrado is None:
        cifrado = _pdf_cifrado(dados)
    n = len(dados)
    cursor = 0
    fechos = [_MAX_FECHOS]

    def _orfao(ate):


        if problemas is not None and cursor and dados.find(b"endstream", cursor, ate) >= 0:
            problemas.append(("stream_sem_length_truncado", cursor,
                              "endstream sem stream correspondente: um stream foi cortado antes do fim"))

    while cursor < n:
        m = _RE_STREAM_INICIO.search(dados, cursor)
        if not m:
            break
        pos_kw = m.start()
        inicio = m.end()
        _orfao(pos_kw)
        dic = _dic_do_stream(dados, pos_kw, cabecalhos)
        lengths = []
        if dic is not None:
            for tipo, valor in dic.get(b"Length", []):
                vs = ([int(valor)] if tipo == "tok" and valor.isdigit() and len(valor) <= 12
                      else idx_indireto.get(valor, []) if tipo == "ref" else [])
                for v in vs:
                    if v not in lengths:
                        lengths.append(v)
        elif problemas is not None:



            problemas.append(("stream_sem_length_truncado", pos_kw,
                              "stream sem dicionário legível antes dele: o comprimento não é confiável"))


        cabem = []
        for length in lengths:
            fim = inicio + length
            if fim <= n:
                p = fim
                if dados[p:p + 2] == b"\r\n":
                    p += 2
                elif dados[p:p + 1] in (b"\n", b"\r"):
                    p += 1
                if dados[p:p + 9] == b"endstream":
                    cabem.append((fim, p))
        if cabem:
            fim, p = max(cabem)
            if len(cabem) > 1 and problemas is not None:
                problemas.append(("stream_length_divergente", pos_kw,
                                  "/Length com mais de um valor que cai num endstream "
                                  f"({', '.join(str(f - inicio) for f, _p in sorted(cabem)[:4])}): comprimento ambíguo"))
            yield pos_kw, dados[inicio:fim], dic, inicio
            cursor = p + 9
            continue
        if lengths:
            if problemas is not None:
                problemas.append(("stream_length_divergente", pos_kw,
                                  f"/Length={lengths[0]} não coincide com endstream"))

            prox = dados.find(b"endstream", inicio)
            if prox < 0:
                yield pos_kw, dados[inicio:], dic, inicio
                cursor = n
                break
            yield pos_kw, _sem_fim_de_linha(dados[inicio:prox]), dic, inicio
            cursor = prox + 9
            continue




        fins, p = [], inicio
        while len(fins) < _MAX_FINS_STREAM:
            q = dados.find(b"endstream", p)
            if q < 0:
                break
            fins.append(q)
            p = q + 9
        if not fins:
            break
        filtros = filtros_do_stream(dic)
        flate = (_FILTROS_PDF.get(filtros[0]) == "flate" if filtros
                 else filtros is None and _cabecalho_zlib(dados[inicio:inicio + 2]))
        escolhido, bruto = fins[0], None
        if flate and not cifrado:
            for q in fins:
                fechos[0] -= 1
                if fechos[0] >= 0 and _flate_fecha(dados[inicio:q]):
                    escolhido, bruto = q, dados[inicio:q]
                    break
            else:
                if problemas is not None:
                    problemas.append(("stream_sem_length_truncado", pos_kw,
                                      "stream comprimido sem /Length legível não fecha em nenhum endstream"))
        elif not flate and len(fins) > 1 and not _seguido_de_endobj(dados, fins[0]):
            escolhido = next((q for q in fins if _seguido_de_endobj(dados, q)), fins[-1])
            if problemas is not None:
                problemas.append(("stream_sem_length_truncado", pos_kw,
                                  "stream sem /Length legível traz endstream embutido"))
        if bruto is None:
            bruto = _sem_fim_de_linha(dados[inicio:escolhido])
        yield pos_kw, bruto, dic, inicio
        cursor = escolhido + 9
    _orfao(n)


def iterar_streams(dados, problemas=None):
    'Itera `(pos_inicio_stream, bytes_brutos)` fatiando por `/Length` (direto/indireto).'




    for pos, bruto, _dic, _ini in _iterar_streams_dic(dados, problemas):
        yield pos, bruto


def iterar_streams_filtros(dados, problemas=None):
    'Como `iterar_streams`, com a cadeia de filtros declarada: `(pos, bytes_brutos, filtros)`, para'

    for pos, bruto, dic, _ini in _iterar_streams_dic(dados, problemas):
        yield pos, bruto, filtros_do_stream(dic)


def _rotulo_isento(dic):
    'O dicionário diz que o stream é imagem ou xref stream (bytes que não guardam operador de página)? Só vale'

    subtipos = (dic or {}).get(b"Subtype", [])

    imagem = bool(subtipos) and all(t == "nome" and v == b"Image" for t, v in subtipos)
    return imagem or _nome_no_dic(dic, b"Type", b"XRef")


def _decodificar_declarado(bruto, dic, limite, pos, problemas, cifrado, conteudo=False, notas=None):
    'O stream decodificado pela cadeia declarada; o que a cadeia não abre (e não é imagem nem arquivo cifrado)'



    filtros = filtros_do_stream(dic)
    if filtros:
        isento = not conteudo and _rotulo_isento(dic)
        dec, estado = aplicar_filtros(bruto, filtros, limite, _antecipa_lzw(dic),
                                      parms=_parms_do_stream(dic, len(filtros)), preditor=not isento, notas=notas)
        if estado == "ok":
            return dec
        if estado != "imagem" and problemas is not None and not cifrado and not isento:
            nomes = "/".join(f.decode("latin-1", "replace")[:24] for f in filtros[:4])
            if estado == "nao_suportado":
                problemas.append(("stream_filtro_nao_suportado", pos,
                                  f"filtro que a varredura não abre ({nomes}): o conteúdo deste stream não foi lido"))
            else:
                problemas.append(("stream_filtro_falhou", pos,
                                  f"o stream não decodifica com o filtro declarado ({nomes}): conteúdo não lido"))
    return decodificar_stream(bruto, limite=limite)


def _flate_alem_do_length(dados, inicio, fim, fechos):
    'O stream Flate fatiado pelo `/Length` não fechou. Há um `endstream` ADIANTE em que o zlib fecha? Devolve a'


    p = dados.find(b"endstream", fim)
    if p < 0:
        return None
    for _ in range(_MAX_FINS_STREAM):
        p = dados.find(b"endstream", p + 9)
        if p < 0:
            return None
        fechos[0] -= 1
        if fechos[0] < 0:
            return None
        if _flate_fecha(dados[inicio:p]):
            return p
    return None


def _streams(dados, problemas=None, conteudo=None):
    """`conteudo(pos)`: o stream que começa em `pos` é referido como conteúdo de página? (None = não se sabe.)"""
    restante = _MAX_STREAM
    cifrado = _pdf_cifrado(dados)
    fechos = [_MAX_FECHOS]
    for pos, bruto, dic, inicio in _iterar_streams_dic(dados, problemas, cifrado):
        if restante <= 0:
            if problemas is not None:
                problemas.append(("stream_teto_excedido", pos, "orçamento total de descompressão excedido"))
            break
        try:
            notas = []
            e_conteudo = bool(conteudo(pos)) if conteudo else False
            dec = _decodificar_declarado(bruto, dic, restante, pos, problemas, cifrado, e_conteudo, notas)
            if notas and not cifrado and (e_conteudo or not _rotulo_isento(dic)):
                alem = _flate_alem_do_length(dados, inicio, inicio + len(bruto), fechos)
                if alem is not None:
                    if problemas is not None:
                        problemas.append(("stream_length_divergente", pos,
                                          "o /Length corta o stream antes do fim da compressão, que fecha num "
                                          "endstream adiante"))
                    dec = _decodificar_declarado(dados[inicio:alem], dic, restante, pos, None, cifrado, e_conteudo)
        except _LimiteDescompressao as e:
            if problemas is not None:
                problemas.append(("stream_teto_excedido", pos, f"descompressão PDF excedeu teto ({e})"))
            break
        restante -= len(dec)
        yield pos, dec













_RE_OBJ_INICIO = re.compile(rb"(?<![0-9])(\d{1,10})\s+\d{1,5}\s+obj\b")
_RE_REF = re.compile(rb"(\d{1,10})\s+\d{1,5}\s+R\b")
_RE_E_PAGINA = re.compile(rb"/Type\s*/Page(?![A-Za-z])")
_RE_E_PAGES = re.compile(rb"/Type\s*/Pages\b")
_RE_E_CATALOGO = re.compile(rb"/Type\s*/Catalog\b")




_RE_E_OBJSTM = re.compile(rb"/Type\s*/ObjStm\b")
_MAX_PAGINAS_NO_AVISO = 8
SEM_PAGINA = "página não identificada"


def _valor_de(corpo, chave):
    'O que vem depois de `/Chave` num dicionário de objeto: a lista `[...]` inteira, ou a'

    cabeca = _RE_CABECA_VALOR.get(chave)
    if cabeca is None:
        cabeca = _RE_CABECA_VALOR[chave] = re.compile(rb"/" + chave + rb"\s*(?:(\[)|(\d{1,10}\s+\d{1,5}\s+R))")
    for valor in _listas_ou_refs(corpo, cabeca):
        return [int(n) for n in _RE_REF.findall(valor)]
    return []






_RE_CABECA_VALOR = {}
_RE_CONTENTS_CABECA = re.compile(rb"/Contents[\x00\t\n\x0c\r ]*(?:(\[)|(\d{1,10}\s+\d{1,5}\s+R))")


def _listas_ou_refs(bloco, cabeca):
    """Gera, na ordem, o valor de cada ocorrência da chave de `cabeca`: a lista `[...]` inteira ou a referência."""
    pos, sem_fecho = 0, False
    while True:
        m = cabeca.search(bloco, pos)
        if not m:
            return
        if m.group(1) is None:
            yield m.group(2)
            pos = m.end()
            continue
        fim = -1 if sem_fecho else bloco.find(b"]", m.end())
        if fim < 0:
            sem_fecho = True
            pos = m.end()
            continue
        yield bloco[m.start(1):fim + 1]
        pos = fim + 1










_RE_CAB_OBJ_INI = re.compile(rb"\s*\d{1,10}\s+\d{1,5}\s+obj\s*")


def _desescapar_nomes(b):
    return _RE_ESCAPE_NOME.sub(lambda x: bytes((int(x.group(1), 16),)), b) if b"#" in b else b


def _refs_de_conteudo(corpos, comprimidos, completo):
    """`(números, todos)`: os objetos referidos como conteúdo de página; `todos` quando não dá para saber."""
    if not completo:
        return set(), True
    refs, soltas = set(), set()
    for bloco in list(corpos.values()) + list(comprimidos):
        bloco = _desescapar_nomes(bloco)
        for valor in _listas_ou_refs(bloco, _RE_CONTENTS_CABECA):
            refs.update(int(n) for n in _RE_REF.findall(valor))
    pendentes = list(refs)
    for _ in range(4096):
        if not pendentes:
            break
        num = pendentes.pop()
        corpo = corpos.get(num)
        if corpo is None:
            soltas.add(num)
            continue
        resto = corpo[_RE_CAB_OBJ_INI.match(corpo).end():]
        if resto[:1] == b"[":
            for n in _RE_REF.findall(resto):
                if int(n) not in refs:
                    refs.add(int(n))
                    pendentes.append(int(n))
    if soltas or pendentes:
        for bloco in comprimidos:
            refs.update(int(n) for n in _RE_REF.findall(bloco))
    return refs, False


class _MapaDePaginas:
    """Objeto do PDF → número da página (1 = primeira), lido da estrutura, sem renderizar."""

    def __init__(self, dados):
        self.inicios, self.numeros, corpos = [], [], {}
        marcas = [(m.start(), int(m.group(1))) for m in _RE_OBJ_INICIO.finditer(dados)]
        for i, (pos, num) in enumerate(marcas):
            fim = marcas[i + 1][0] if i + 1 < len(marcas) else len(dados)
            self.inicios.append(pos)
            self.numeros.append(num)



            corte = dados.find(b"stream", pos, fim)
            corpos[num] = bytes(dados[pos:fim if corte < 0 else corte])
        self.corpos = corpos
        paginas = [n for n, c in corpos.items() if _RE_E_PAGINA.search(c)]
        self.catalogos = {n for n, c in corpos.items() if _RE_E_CATALOGO.search(c)}
        self.comprimidos = {n for n, c in corpos.items() if _RE_E_OBJSTM.search(c)}
        ordem = self._ordem_da_arvore(corpos, set(paginas))


        self.confiavel = bool(paginas) and len(ordem) == len(paginas)
        self.pagina_de = {}
        self.conteudos = {}
        if self.confiavel:
            for indice, num in enumerate(ordem, 1):
                self.pagina_de[num] = indice
                for ref in _valor_de(corpos[num], rb"Contents"):
                    self.conteudos.setdefault(ref, indice)
                for chave in (rb"Contents", rb"Annots"):
                    for ref in _valor_de(corpos[num], chave):
                        self.pagina_de.setdefault(ref, indice)

    @staticmethod
    def _ordem_da_arvore(corpos, paginas):
        raizes = [n for n, c in corpos.items() if _RE_E_PAGES.search(c) and b"/Parent" not in c]
        if len(raizes) != 1:
            return []
        ordem, vistos, pilha = [], set(), [raizes[0]]
        while pilha:
            num = pilha.pop()
            if num in vistos or num not in corpos:
                continue
            vistos.add(num)
            if num in paginas:
                ordem.append(num)
            else:
                pilha.extend(reversed(_valor_de(corpos[num], rb"Kids")))
        return ordem

    def objeto_em(self, pos):
        """O número do objeto que contém o byte `pos`, ou None."""
        lo, hi = 0, len(self.inicios)
        while lo < hi:
            meio = (lo + hi) // 2
            if self.inicios[meio] <= pos:
                lo = meio + 1
            else:
                hi = meio
        return self.numeros[lo - 1] if lo else None

    def lugar_em(self, pos):
        """'catálogo', um número de página, ou None quando a estrutura não diz."""
        num = self.objeto_em(pos)
        if num is None:
            return None
        if num in self.catalogos:
            return "catálogo"
        return self.pagina_de.get(num)


def _texto_do_lugar(lugares):
    "De um conjunto de lugares (números de página, 'catálogo', None) para o português do"

    paginas = sorted(l for l in lugares if isinstance(l, int))
    partes = []
    if "catálogo" in lugares:
        partes.append("configuração geral do documento (vale para todas as páginas)")
    if paginas:
        mostradas = ", ".join(str(p) for p in paginas[:_MAX_PAGINAS_NO_AVISO])
        resto = len(paginas) - _MAX_PAGINAS_NO_AVISO
        rotulo = "página" if len(paginas) == 1 else "páginas"
        partes.append(f"{rotulo} {mostradas}" + (f" e mais {resto}" if resto > 0 else ""))
    if None in lugares:
        partes.append(SEM_PAGINA if not partes else "outros pontos de página não identificada")
    return "; ".join(partes)



_ESCAPES_PDF = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}


def _decodificar_texto_pdf(b):
    if b.startswith(b"\xfe\xff"):
        return b[2:].decode("utf-16-be", "replace")
    if b.startswith(b"\xff\xfe"):
        return b[2:].decode("utf-16-le", "replace")
    if b.startswith(b"\xef\xbb\xbf"):
        return b[3:].decode("utf-8", "replace")

    return b.decode("latin-1").replace("­", "")


def _ler_string_pdf(buf, i):
    '(texto, fim) da string PDF em buf[i] — literal `(...)` ou hexadecimal `<...>`.'

    try:
        if buf[i:i + 1] == b"(":
            out, prof, j, n = bytearray(), 0, i, min(len(buf), i + 20000)
            while j < n:
                c = buf[j]
                if c == 0x5C:
                    j += 1
                    if j >= n:
                        break
                    e = buf[j]
                    if e in _ESCAPES_PDF:
                        out.append(_ESCAPES_PDF[e])
                    elif 0x30 <= e <= 0x37:
                        k, v = j, 0
                        while k < j + 3 and k < n and 0x30 <= buf[k] <= 0x37:
                            v, k = v * 8 + buf[k] - 0x30, k + 1
                        out.append(v & 0xFF)
                        j = k
                        continue
                    elif e not in (10, 13):
                        out.append(e)
                elif c == 0x28:
                    prof += 1
                    if prof > 1:
                        out.append(c)
                elif c == 0x29:
                    prof -= 1
                    if prof == 0:
                        return _decodificar_texto_pdf(bytes(out)), j + 1
                    out.append(c)
                else:
                    out.append(c)
                j += 1
            return None, i
        if buf[i:i + 1] == b"<" and buf[i + 1:i + 2] != b"<":
            fim = buf.find(b">", i)
            if fim < 0:
                return None, i
            h = re.sub(rb"[^0-9A-Fa-f]", b"", buf[i + 1:fim])
            if len(h) % 2:
                h += b"0"
            return _decodificar_texto_pdf(bytes.fromhex(h.decode("ascii"))), fim + 1
    except Exception:
        pass
    return None, i


def _strings_da_chave(corpo, chave):
    """Os valores-string de `/Chave` num dicionário (nunca um `<<` aninhado nem referência)."""
    saida = []
    for m in re.finditer(rb"/" + chave + rb"\s*(?=[(<])", corpo):
        if corpo[m.end():m.end() + 2] == b"<<":
            continue
        t, _ = _ler_string_pdf(corpo, m.end())
        if t and t.strip() and _legivel(t):
            saida.append(t[:5000])
    return saida


_RE_E_EMBUTIDO = re.compile(rb"/Type\s*/EmbeddedFile\b")


def _texto_embutido(dec):
    'O texto de um arquivo embutido, quando ele é texto (UTF-8, UTF-16 com BOM ou Latin-1'

    amostra = dec[:200_000]
    if amostra[:2] in (b"\xff\xfe", b"\xfe\xff"):
        t = amostra.decode("utf-16", "replace")
    else:
        try:
            t = amostra.decode("utf-8")
        except UnicodeDecodeError:
            t = amostra.decode("latin-1")
    t = t.lstrip("\ufeff")
    return t[:20_000] if t.strip() and _legivel(t) else None


def _legivel(t):
    'Texto, e não bytes: o `/Contents` de uma ASSINATURA digital é o PKCS#7 em hexadecimal, e'

    amostra = t[:2000]
    bons = sum(ch.isprintable() or ch in "\n\r\t" for ch in amostra)
    return bons >= 0.85 * len(amostra)












LIMIAR_QUASE_BRANCO = 0.92


_RE_TOK = re.compile(rb"\((?:\\.|[^\\()])*(?:\)|\\?\Z)|<[0-9A-Fa-f\s]*>|[-+]?(?:\d+\.?\d*|\.\d+)"
                     rb"|/[^\s/\[\]()<>{}%]*|[A-Za-z'\"][A-Za-z0-9*'\"]*|[\[\]]", re.S)
_OPS_COR = {b"g": 1, b"rg": 3, b"k": 4, b"sc": 0, b"scn": 0}
_OPS_PINTA = {b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"}
_OPS_MOSTRA = {b"Tj", b"TJ", b"'", b'"'}


def _luz(cor):
    """Claridade média (0 preto, 1 branco) de (n, valores), ou None."""
    if not cor:
        return None
    n, v = cor
    if n == 1:
        return v[0]
    if n == 3:
        return sum(v) / 3
    if n == 4:
        return sum((1 - x) * (1 - v[3]) for x in v[:3]) / 3
    return None


def _quase_branco(cor):
    if not cor:
        return False
    n, v = cor
    if n in (1, 3):
        return all(x >= LIMIAR_QUASE_BRANCO for x in v)
    if n == 4:
        return all(x <= 1 - LIMIAR_QUASE_BRANCO for x in v)
    return False


def _amostra_de(strings):
    partes = []
    for s in strings:
        t, _ = _ler_string_pdf(s, 0)
        if t:
            partes.append(t)
    return " ".join(" ".join(partes).split())[:200]


def _parece_conteudo(dec):
    'Content stream é texto de operadores; fonte embutida, perfil ICC e imagem não são. MEDIDO em'

    cabeca = dec[:2048]
    if cabeca.lstrip()[:4] in (b"\x00\x01\x00\x00", b"OTTO", b"true", b"%!PS", b"%!Fo", b"\x01\x00\x04\x02"):
        return False
    return bool(cabeca) and sum(32 <= b < 127 or b in (9, 10, 13) for b in cabeca) >= 0.6 * len(cabeca)











LIMIAR_OPACIDADE = 0.05
_RE_GS_EM_LINHA = re.compile(rb"/([^\s/<>\[\]()]+)\s*<<([^<>]*)>>")
_RE_CA = re.compile(rb"/ca\s+([-+]?(?:\d+\.?\d*|\.\d+))")


def _opacidades(blobs, corpos):
    """{nome do ExtGState: opacidade de preenchimento}, de dicionários em linha e por referência."""
    def ca(corpo):
        m = _RE_CA.search(corpo)
        try:
            return float(m.group(1)) if m else None
        except ValueError:
            return None
    saida = {}
    def guardar(nome, valor):
        saida[nome] = min(valor, saida.get(nome, valor))
    por_numero = {}
    for num, corpo in corpos.items():
        v = ca(corpo)
        if v is not None:
            por_numero[num] = v
    for b in blobs:
        for m in _RE_GS_EM_LINHA.finditer(b):
            v = ca(m.group(2))
            if v is not None:
                guardar(m.group(1), v)
        if por_numero:
            for m in _RE_NOME_REF.finditer(b):
                v = por_numero.get(int(m.group(2)))
                if v is not None:
                    guardar(m.group(1), v)
    return saida


def _texto_claro(dec, tem_imagem=False, estado=None, opacidades=None):
    '[(severidade, amostra, tipo)] de texto mostrado com preenchimento quase branco (`cor`) ou'









    estado = {} if estado is None else estado
    achados, nums, strs = [], [], []
    fill, pilha = estado.get("fill", (1, (0.0,))), list(estado.get("pilha", ()))
    desenho_escuro = estado.get("escuro", False)
    alfa, pilha_alfa = estado.get("alfa", 1.0), list(estado.get("pilha_alfa", ()))
    opacidades = opacidades or {}
    em_texto = cor_no_bloco = False
    nome = None
    transparentes = 0
    for m in _RE_TOK.finditer(dec):
        t = m.group(0)
        c = t[:1]
        if c in b"(<":
            strs.append(t)
            continue
        if c in b"[]":
            continue
        if c == b"/":
            nums, nome = [], t[1:]
            continue
        if c in b"+-.0123456789":
            try:
                nums.append(float(t))
            except ValueError:
                nums = []
            continue
        if t == b"q":
            pilha.append(fill)
            pilha_alfa.append(alfa)
        elif t == b"Q":
            fill = pilha.pop() if pilha else fill
            alfa = pilha_alfa.pop() if pilha_alfa else alfa
        elif t == b"gs":

            if nome is not None and nome in opacidades:
                alfa = opacidades[nome]
        elif t in _OPS_COR:
            precisa = _OPS_COR[t]
            if precisa and len(nums) >= precisa:
                fill = (precisa, tuple(nums[-precisa:]))
            elif not precisa and len(nums) in (1, 3, 4):
                fill = (len(nums), tuple(nums))
            else:
                fill = None
            cor_no_bloco = em_texto
        elif t == b"cs":
            fill = (1, (0.0,))
        elif t in _OPS_PINTA:
            luz = _luz(fill)
            if luz is not None and luz < 0.5:
                desenho_escuro = True
        elif t == b"Do":
            desenho_escuro = True
        elif t == b"BT":
            em_texto, cor_no_bloco = True, False
        elif t == b"ET":
            em_texto = False
        elif t in _OPS_MOSTRA and em_texto:
            if alfa < LIMIAR_OPACIDADE and transparentes < 5:
                transparentes += 1
                achados.append(("media" if tem_imagem else "alta", _amostra_de(strs), "opacidade"))
            elif _quase_branco(fill) and len(achados) - transparentes < 5:
                branco_exato = cor_no_bloco and all(x == (0.0 if fill[0] == 4 else 1.0) for x in fill[1])
                alta = branco_exato or not (desenho_escuro or tem_imagem)
                achados.append(("alta" if alta else "media", _amostra_de(strs), "cor"))
        nums, strs, nome = [], [], None
    estado.update(fill=fill, pilha=tuple(pilha), escuro=desenho_escuro, alfa=alfa,
                  pilha_alfa=tuple(pilha_alfa))
    return achados



_RE_OFF = re.compile(rb"/OFF\s*\[([^\]]*)\]")
_RE_PROPRIEDADES = re.compile(rb"/Properties\s*<<(.*?)>>", re.S)
_RE_NOME_REF = re.compile(rb"/([^\s/<>\[\]()]+)\s+(\d{1,10})\s+\d{1,5}\s+R")
_RE_OC_BDC = re.compile(rb"/OC\s*/([^\s/<>\[\]()]+)\s*BDC(.*?)EMC", re.S)
_RE_OC_REF = re.compile(rb"/OC\s+(\d{1,10})\s+\d{1,5}\s+R")
_RE_IMAGEM = re.compile(rb"/Subtype\s*/Image\b")
_RE_FORMULARIO = re.compile(rb"/Subtype\s*/Form\b")
_RE_TOK_STR = re.compile(rb"\((?:\\.|[^\\()])*(?:\)|\\?\Z)|<[0-9A-Fa-f\s]*>", re.S)
_RE_INFO = re.compile(rb"/Info\s+(\d{1,10})\s+\d{1,5}\s+R")
_CHAVES_INFO = (b"Title", b"Subject", b"Keywords", b"Author", b"Creator", b"Producer")


def _camadas_off(blobs):
    refs = set()
    for b in blobs:
        for m in _RE_OFF.finditer(b):
            refs.update(int(x) for x in _RE_REF.findall(m.group(1)))
    nomes = set()
    if refs:
        for b in blobs:
            for m in _RE_PROPRIEDADES.finditer(b):
                for nome, ref in _RE_NOME_REF.findall(m.group(1)):
                    if int(ref) in refs:
                        nomes.add(nome)
    return refs, nomes








ALTURA_MINIMA_PT = 3.0
_MIN_MICRO_ALTA = 5
_MAX_PAGINAS_PROFUNDA = 300
_RE_PAGINA_BBOX = re.compile(r'<page\s+width="([\d.]+)"\s+height="([\d.]+)"\s*>(.*?)</page>', re.S)
_RE_PALAVRA_BBOX = re.compile(r'<word\s+xMin="([-\d.]+)"\s+yMin="([-\d.]+)"\s+xMax="([-\d.]+)"\s+'
                              r'yMax="([-\d.]+)"\s*>(.*?)</word>', re.S)


def analisar_bbox(xhtml):
    """Achados da saída de `pdftotext -bbox-layout`: palavra fora da página e corpo < 3 pt."""
    fora, micro = [], []
    for n, m in enumerate(_RE_PAGINA_BBOX.finditer(xhtml), 1):
        w, h = float(m.group(1)), float(m.group(2))
        for p in _RE_PALAVRA_BBOX.finditer(m.group(3)):
            x0, y0, x1, y1 = (float(p.group(i)) for i in range(1, 5))
            palavra = html.unescape(p.group(5)).strip()
            letras = sum(ch.isalnum() for ch in palavra)
            if not letras:
                continue
            if x1 <= 0 or y1 <= 0 or x0 >= w or y0 >= h:
                fora.append((n, palavra))
            elif (y1 - y0) < ALTURA_MINIMA_PT and letras >= 3:
                micro.append((n, palavra))
    achados = []
    if fora:
        onde = _texto_do_lugar({n for n, _ in fora})
        achados.append(_achado(
            "texto_fora_da_pagina", "alta",
            f"texto posto fora da área da página — não aparece, e a extração o lê; onde: {onde}",
            " ".join(p for _, p in fora[:40]), onde))
    if micro:
        onde = _texto_do_lugar({n for n, _ in micro})
        sev = "alta" if len(micro) >= _MIN_MICRO_ALTA else "media"
        achados.append(_achado(
            "fonte_microscopica", sev,
            f"{len(micro)} palavra(s) com corpo efetivo abaixo de {ALTURA_MINIMA_PT:g} pt — "
            f"ilegível na página, lida pela IA; onde: {onde}",
            " ".join(p for _, p in micro[:40]), onde))
    return achados










_MIN_CMP = 8


def _normalizar_cmp(t):
    t = unicodedata.normalize("NFKD", t)
    return "".join(ch for ch in t.lower() if ch.isalnum() and not unicodedata.combining(ch))


def _literais_legiveis(dec):
    saida = []
    for s in re.findall(rb"\((?:\\.|[^\\()])*\)", dec):
        t, _ = _ler_string_pdf(s, 0)
        if t and _legivel(t) and sum(ch.isalpha() for ch in t) >= 0.7 * max(len(t.strip()), 1):
            saida.append(t)
    return saida


def _texto_fora_da_pagina(por_pagina, texto_poppler, max_paginas):
    """[(página, trecho)] do texto literal da página que o poppler não devolveu."""
    faltas = []
    for pagina, literais in sorted(por_pagina.items()):
        if pagina > max_paginas:
            continue



        cands = [(t, _normalizar_cmp(t)) for t in literais if t.isascii()]
        cands = [(t, n) for t, n in cands if len(n) >= _MIN_CMP]
        faltam = [(t, n) for t, n in cands if n not in texto_poppler]


        if not cands or len(faltam) > len(cands) - len(faltam):
            continue
        faltas.extend((pagina, " ".join(t.split())) for t, _ in faltam)
    return faltas


def _candidatos_pdftotext(exe=None):
    if exe:
        return [exe]
    vistos, saida = set(), []
    for c in [os.environ.get("DSR_PDFTOTEXT", "")] + [
            os.path.join(d, nome) for d in os.environ.get("PATH", "").split(os.pathsep) if d
            for nome in ("pdftotext.exe", "pdftotext")]:
        if c and os.path.isfile(c):
            chave = os.path.normcase(os.path.abspath(c))
            if chave not in vistos:
                vistos.add(chave)
                saida.append(c)
    return saida


def camada_profunda_pdf(caminho, exe=None, timeout=180, max_paginas=_MAX_PAGINAS_PROFUNDA):
    """{'rodou': bool, 'motivo'?, 'achados': [...], 'exe'?}. Nunca levanta."""
    import subprocess
    if not caminho or not os.path.isfile(str(caminho)):
        return {"rodou": False, "achados": [], "motivo": "sem arquivo em disco para o poppler ler"}
    candidatos = _candidatos_pdftotext(exe)
    if not candidatos:
        return {"rodou": False, "achados": [], "motivo": "pdftotext (poppler) fora do PATH"}
    motivos = []
    for c in candidatos:
        try:
            proc = subprocess.run([c, "-bbox-layout", "-enc", "UTF-8", "-l", str(max_paginas),
                                   str(caminho), "-"], capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            motivos.append(f"{c}: não terminou em {timeout} s")
            continue
        except OSError as e:
            motivos.append(f"{c}: não executa ({e.__class__.__name__})")
            continue
        saida = proc.stdout.decode("utf-8", "replace")
        if proc.returncode != 0 or "<page" not in saida:
            erro = proc.stderr.decode("utf-8", "replace")
            motivos.append(f"{c}: sem saída -bbox-layout"
                           + (" (é o pdftotext do xpdf, não o do poppler)" if "xpdf" in erro.lower()
                              or "-bbox" in erro else f" (exit {proc.returncode})"))
            continue
        return {"rodou": True, "achados": analisar_bbox(saida), "exe": c,
                "texto": _normalizar_cmp(" ".join(html.unescape(p.group(5))
                                                  for p in _RE_PALAVRA_BBOX.finditer(saida))),
                "max_paginas": max_paginas}
    return {"rodou": False, "achados": [], "motivo": "; ".join(motivos)[:400]}


def varrer_pdf(dados, profunda=False, caminho=None, detector=None, timeout_profunda=180):
    'Varre um PDF (bytes ou caminho). Estrutura e content streams — não renderiza.'




    if caminho is None and isinstance(dados, (str, os.PathLike)):
        caminho = dados
    achados = []
    try:
        if isinstance(dados, (str, os.PathLike)):
            tam = os.path.getsize(dados)
            if tam > _MAX_PDF_ENTRADA:
                return {"ok": False, "suspeito": True, "exit_code": 1,
                        "erro": f"PDF acima do teto de entrada ({tam} > {_MAX_PDF_ENTRADA} bytes)",
                        "aviso": "arquivo acima do teto NÃO é arquivo limpo",
                        "achados": [_achado("pdf_acima_do_teto", "alta",
                                            f"arquivo PDF ({tam} bytes) excede o teto de leitura ({_MAX_PDF_ENTRADA} bytes)",
                                            "tamanho")],
                        "camada_profunda": TEM_CAMADA_PROFUNDA}
            with open(dados, "rb") as fh:
                dados = fh.read(_MAX_PDF_ENTRADA + 1)
        if not isinstance(dados, (bytes, bytearray)) or b"%PDF" not in dados[:1024]:
            raise ValueError("não começa por %PDF")
        if len(dados) > _MAX_PDF_ENTRADA:
            return {"ok": False, "suspeito": True, "exit_code": 1,
                    "erro": f"PDF acima do teto de entrada ({len(dados)} > {_MAX_PDF_ENTRADA} bytes)",
                    "aviso": "arquivo acima do teto NÃO é arquivo limpo",
                    "achados": [_achado("pdf_acima_do_teto", "alta",
                                        f"arquivo PDF ({len(dados)} bytes) excede o teto de leitura ({_MAX_PDF_ENTRADA} bytes)",
                                        "tamanho")],
                    "camada_profunda": TEM_CAMADA_PROFUNDA}
    except Exception as e:
        return {"ok": False, "suspeito": None, "exit_code": 2,
                "erro": f"não foi possível ler como PDF: {e}",
                "aviso": "arquivo ilegível NÃO é arquivo limpo",
                "achados": [], "camada_profunda": TEM_CAMADA_PROFUNDA}

    mapa = _MapaDePaginas(dados)
    for ident, sev, rx, desc in _TOKENS_PDF:
        m = re.search(rx, dados)
        if not m:
            continue
        if ident == "acao_automatica":

            onde = _texto_do_lugar({mapa.lugar_em(x.start()) for x in re.finditer(rx, dados)})
            achados.append(_achado(ident, sev, f"{desc}; onde: {onde}", m.group(0).decode("latin-1"), onde))
            continue
        achados.append(_achado(ident, sev, desc, m.group(0).decode("latin-1")))


    eofs = dados.count(b"%%EOF")
    if eofs > 1:
        achados.append(_achado(
            "atualizacao_incremental", "baixa",
            f"{eofs} atualizações incrementais — esperado em documento assinado "
            "digitalmente; só interessa se houver outro achado junto", f"%%EOF x{eofs}"))

    tem_imagem = bool(re.search(rb"/Subtype\s*/Image|/DCTDecode|/JPXDecode|/CCITTFaxDecode",
                                dados))


    invisiveis = {}
    ja_acusados = {a["id"] for a in achados}
    comprimidos, textos, xmp, camada_txt, literais_pagina, estados_pagina = [], [], [], [], {}, {}

    problemas_stream = []
    pre = []
    restante_pre = _MAX_STREAM
    pre_completo = True
    cifrado_pre = _pdf_cifrado(dados)
    if cifrado_pre:

        achados.append(_achado(
            "pdf_cifrado", "baixa",
            "PDF cifrado: a varredura não lê o conteúdo das páginas de arquivo cifrado — a conferência do teor "
            "fica com o advogado", "/Encrypt"))
    for pos_pre, bruto_pre, dic_pre, _ini_pre in _iterar_streams_dic(dados, None, cifrado_pre):
        if mapa.objeto_em(pos_pre) not in mapa.comprimidos:
            continue
        if len(pre) >= 200:
            pre_completo = False
            break
        if restante_pre <= 0:
            pre_completo = False
            problemas_stream.append(("stream_teto_excedido", pos_pre, "orçamento de ObjStm excedido"))
            break
        try:
            dec_pre = _decodificar_declarado(bruto_pre, dic_pre, restante_pre, pos_pre, None, cifrado_pre, True)
        except _LimiteDescompressao as e:
            pre_completo = False
            problemas_stream.append(("stream_teto_excedido", pos_pre, f"ObjStm excedeu teto ({e})"))
            break
        restante_pre -= len(dec_pre)
        pre.append(dec_pre)
    refs_off, nomes_off = _camadas_off([dados] + pre)
    opacidades = _opacidades([dados] + pre, mapa.corpos)
    refs_conteudo, tudo_conteudo = _refs_de_conteudo(mapa.corpos, pre, pre_completo)

    def _e_conteudo(pos_stream):
        return tudo_conteudo or mapa.objeto_em(pos_stream) in refs_conteudo

    for pos, dec in _streams(dados, problemas_stream, _e_conteudo):

        de_pagina = mapa.objeto_em(pos) in refs_conteudo
        if mapa.objeto_em(pos) in mapa.comprimidos and not de_pagina:
            comprimidos.append(dec)


            for ident, sev, rx, desc in _TOKENS_PDF:
                m = re.search(rx, dec)
                if m and ident not in ja_acusados:
                    ja_acusados.add(ident)
                    achados.append(_achado(ident, sev, f"{desc}; onde: {SEM_PAGINA} (o arquivo guarda a "
                                           "estrutura comprimida)", m.group(0).decode("latin-1"), SEM_PAGINA))
            continue


        if not de_pagina and _RE_E_EMBUTIDO.search(mapa.corpos.get(mapa.objeto_em(pos), b"")):
            t = _texto_embutido(dec)
            if t:
                textos.append(("arquivo embutido", "", t))
            continue
        if _cmap_devolve_invisivel(dec):
            invisiveis.setdefault("caractere_invisivel", (_achado(
                "caractere_invisivel", "media",
                "caractere de largura zero no texto de uma fonte do documento — some na tela, "
                "entra no texto extraído", "(caractere invisível removido da amostra)"), set()))[1].add(None)
        if not de_pagina and (b"xmpmeta" in dec[:4096] or b"<rdf:RDF" in dec[:4096]):
            t = _texto_xml(dec.decode("utf-8", "replace"))
            if t:
                xmp.append(t)
            continue
        corpo = mapa.corpos.get(mapa.objeto_em(pos), b"")

        pag = mapa.conteudos.get(mapa.objeto_em(pos))
        estado = estados_pagina.setdefault(pag, {}) if pag is not None else None
        corpo_nomes = _desescapar_nomes(corpo)
        if ((_RE_IMAGEM.search(corpo_nomes) and not _RE_FORMULARIO.search(corpo_nomes) and not _e_conteudo(pos))
                or not _parece_conteudo(dec)):
            continue
        if b"BT" not in dec:
            if estado is not None:
                _texto_claro(dec, tem_imagem, estado, opacidades)
            continue
        lugar = mapa.lugar_em(pos)
        onde = _texto_do_lugar({lugar}) if lugar is not None else ""
        if profunda and mapa.objeto_em(pos) in mapa.conteudos:
            literais_pagina.setdefault(mapa.conteudos[mapa.objeto_em(pos)], []).extend(
                _literais_legiveis(dec))
        if _RE_MOSTRA_TEXTO.search(dec):
            for sev, amostra, tipo in _texto_claro(dec, tem_imagem, estado, opacidades):
                if tipo == "opacidade":
                    achados.append(_achado(
                        "texto_transparente", sev,
                        "texto desenhado com opacidade zero (ou quase) — invisível na página, "
                        "legível na extração" + ("" if sev == "alta" else
                                                 "; com imagem no arquivo, pode ser a camada de "
                                                 "reconhecimento de texto de um escaneado"),
                        amostra, onde))
                elif sev == "alta":
                    achados.append(_achado(
                        "texto_invisivel_cor", "alta",
                        "texto desenhado com preenchimento branco ou quase branco — invisível "
                        "na página, legível na extração", amostra, onde))
                else:
                    achados.append(_achado(
                        "texto_claro_sobre_desenho", "media",
                        "texto em branco ou quase branco depois de um desenho escuro ou imagem — "
                        "pode ser título sobre faixa; confira se aparece na página", amostra, onde))

            if nomes_off:
                for m_oc in _RE_OC_BDC.finditer(dec):
                    if m_oc.group(1) in nomes_off and _RE_MOSTRA_TEXTO.search(m_oc.group(2)):
                        camada_txt.append((onde, _amostra_de(_RE_TOK_STR.findall(m_oc.group(2)))))
            m_ref = _RE_OC_REF.search(corpo)
            if m_ref and int(m_ref.group(1)) in refs_off:
                camada_txt.append((onde, _amostra_de(_RE_TOK_STR.findall(dec))))


        fim_rv = -1
        for m_rv in _RE_RECORTE_VAZIO.finditer(dec):
            if m_rv.end() <= fim_rv:
                continue
            m_q = _RE_Q_FECHA.search(dec, m_rv.end())
            fim_rv = m_q.start() if m_q else len(dec)
            trecho_rv = dec[m_rv.end():fim_rv]
            blocos_rv = [b for b in _blocos_bt_et(trecho_rv) if _RE_MOSTRA_TEXTO.search(b)]
            if blocos_rv:
                achados.append(_achado(
                    "texto_em_recorte_vazio", "alta",
                    "texto desenhado dentro de um recorte de área zero (re W n com largura e altura "
                    "zero) — não aparece na página, e a extração o lê",
                    b" ".join(_RE_LITERAL.findall(b" ".join(blocos_rv)))[:200]
                    .decode("latin-1", "replace")))
                break
        for bloco in _blocos_bt_et(dec):
            if not _RE_MOSTRA_TEXTO.search(bloco):
                continue
            amostra = b" ".join(_RE_LITERAL.findall(bloco))[:200].decode("latin-1", "replace")
            if _RE_TR7.search(bloco):
                achados.append(_achado(
                    "texto_recorte_render", "media" if tem_imagem else "alta",
                    "texto em modo de recorte (7 Tr): entra só no recorte e não é pintado"
                    + (" — com imagem no arquivo pode ser texto preenchido por imagem; confira na "
                       "página" if tem_imagem else " — sem imagem no arquivo, nada o mostra"),
                    amostra))
            if _RE_TR3.search(bloco):
                if tem_imagem:
                    achados.append(_achado(
                        "camada_ocr", "baixa",
                        "texto em modo invisível (3 Tr) com imagem no arquivo — é a camada "
                        "de OCR de documento escaneado, comportamento esperado", amostra))
                else:
                    achados.append(_achado(
                        "texto_invisivel_render", "alta",
                        "texto em modo de renderização invisível (3 Tr) SEM nenhuma imagem "
                        "no arquivo — não há camada de OCR que justifique", amostra))
    for a, lugares in invisiveis.values():
        onde = _texto_do_lugar(lugares)
        achados.append(_achado(a["id"], a["severidade"], f"{a['descricao']}; onde: {onde}", a["trecho"], onde))
    for ident, pos_p, det in problemas_stream:
        if ident not in ja_acusados:
            ja_acusados.add(ident)
            lugar = mapa.lugar_em(pos_p)
            onde = _texto_do_lugar({lugar}) if lugar is not None else SEM_PAGINA
            achados.append(_achado(
                ident, "alta",
                f"anomalia estrutural de stream PDF ({det}) — varredura fail-closed; onde: {onde}",
                det[:80], onde))


    for onde, amostra in camada_txt:
        achados.append(_achado(
            "camada_desligada", "alta",
            "texto numa camada que o documento declara DESLIGADA — não aparece na página, e a "
            "extração o lê" + (f"; onde: {onde}" if onde else ""), amostra, onde))
        if amostra:
            textos.append(("camada desligada", onde, amostra))
    if refs_off and not camada_txt:
        achados.append(_achado(
            "camada_desligada", "baixa",
            "o documento declara camada desligada, sem texto achado nela pela leitura da "
            "estrutura — informativo", "/OCProperties /OFF"))
    for num, corpo in mapa.corpos.items():
        if b"/ByteRange" in corpo or re.search(rb"/Type\s*/Sig\b", corpo):
            continue
        lugar = mapa.pagina_de.get(num)
        onde = _texto_do_lugar({lugar}) if lugar is not None else ""
        for t in _strings_da_chave(corpo, b"Contents"):
            textos.append(("anotação", onde, t))
        if b"/FT" in corpo or re.search(rb"/T\s*[(<]", corpo):
            for t in _strings_da_chave(corpo, b"V"):
                textos.append(("campo de formulário", onde, t))
    for blob in pre:

        for t in _strings_da_chave(blob, b"Contents"):
            textos.append(("anotação", SEM_PAGINA, t))
        for m_v in re.finditer(rb"/FT\s*/\w+", blob):
            for t in _strings_da_chave(blob[m_v.start():m_v.start() + 600], b"V")[:1]:
                textos.append(("campo de formulário", SEM_PAGINA, t))
    for num in {int(n) for n in _RE_INFO.findall(dados)}:
        corpo = mapa.corpos.get(num, b"")
        partes = [t for chave in _CHAVES_INFO for t in _strings_da_chave(corpo, chave)]
        if partes:
            textos.append(("metadados", "propriedades do documento", " | ".join(partes)))
    for t in xmp:
        textos.append(("metadados", "propriedades do documento", t))
    for fonte, onde, t in textos:
        if fonte != "camada desligada":
            _invisiveis(t, achados, f"texto de {fonte}", onde)

    extra_prof = {}
    if profunda:
        prof = camada_profunda_pdf(caminho, timeout=timeout_profunda)
        if prof["rodou"]:
            achados.extend(prof["achados"])
            extra_prof["camada_profunda"] = True
            faltas = _texto_fora_da_pagina(literais_pagina, prof["texto"], prof["max_paginas"])
            if faltas and not any(a["id"] == "texto_fora_da_pagina" for a in prof["achados"]):
                onde = _texto_do_lugar({p for p, _ in faltas})
                achados.append(_achado(
                    "texto_fora_da_pagina", "media",
                    "texto escrito no arquivo que o leitor de PDF não mostra na página (desenhado "
                    f"fora da área visível, provavelmente); onde: {onde}",
                    " | ".join(t for _, t in faltas[:10]), onde))
                for p, t in faltas[:20]:
                    textos.append(("texto fora da página", _texto_do_lugar({p}), t))
        else:
            extra_prof["camada_profunda_motivo"] = prof.get("motivo", "")
    det = _detector_padrao() if detector is None else (detector or None)
    extra = {"detector_linguistico": True} if _julgar_textos(textos, achados, det) else _sem_detector(textos)
    extra.update(extra_prof)
    return _resultado(achados, "pdf", extra)




def _sem_detector(textos):
    return {"detector_linguistico": False,
            "textos_nao_exibidos": [{"fonte": f, "onde": o, "texto": " ".join(t.split())[:300]}
                                    for f, o, t in textos[:20]]}


def _resultado(achados, tipo, extra=None):
    extra = dict(extra or {})
    vistos, unicos = set(), []
    for a in achados:



        chave = (a["id"], a.get("parte", ""), a["trecho"][:60])
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(a)
    sev_max = max((ORDEM_SEV[a["severidade"]] for a in unicos), default=0)
    codigo = 1 if sev_max >= ORDEM_SEV["alta"] else 0
    out = {
        "ok": True, "tipo": tipo, "suspeito": bool(unicos),
        "severidade_max": {3: "alta", 2: "media", 1: "baixa", 0: "nenhuma"}[sev_max],
        "exit_code": codigo, "total": len(unicos), "achados": unicos[:50],
        "camada_profunda": bool(extra.pop("camada_profunda", TEM_CAMADA_PROFUNDA)),
    }
    out["aviso_cobertura"] = AVISO_COM_CAMADA_PROFUNDA if out["camada_profunda"] else AVISO_SEM_CAMADA_PROFUNDA
    if extra.get("detector_linguistico") is False:
        out["aviso_cobertura"] += AVISO_SEM_DETECTOR
    out.update(extra)
    if codigo == 1:
        out["acao"] = "escalar"
        out["aviso"] = (
            "ELEMENTO OCULTO no documento: tratar como conteúdo NÃO CONFIÁVEL e escalar ao "
            "advogado. Na SAÍDA, não entregar antes de remover: quem responde pelo texto "
            "oculto é quem protocola, não quem escreveu.")
    elif unicos:
        out["acao"] = "revisar"
    else:
        out["acao"] = "seguir"
    return out


def varrer(caminho, entrada=False, profunda=False):
    '`entrada=True`: documento lido de fora ou arquivo final a conferir — o texto não exibido'

    ext = os.path.splitext(str(caminho))[1].lower()
    if ext in (".docx", ".docm"):
        return varrer_docx(caminho, linguistico=entrada)
    if ext == ".pdf":
        return varrer_pdf(caminho, profunda=profunda)
    return {"ok": False, "exit_code": 2, "achados": [], "camada_profunda": TEM_CAMADA_PROFUNDA,
            "erro": f"extensão não coberta por esta varredura: {ext or '(sem extensão)'}"}


def main(argv):


    sem_profunda = "--sem-camada-profunda" in argv
    argv = [a for a in argv if a != "--sem-camada-profunda"]
    if len(argv) != 2 or not os.path.isfile(argv[1]):
        print(json.dumps({"ok": False, "exit_code": 2,
                          "erro": "informe UM arquivo .pdf ou .docx existente",
                          "uso": "python3 varredura_documento.py <arquivo> [--sem-camada-profunda]"},
                         ensure_ascii=False))
        return 2
    r = varrer(argv[1], entrada=True, profunda=not sem_profunda)
    code = r.get("exit_code", 2)
    print(json.dumps(r, ensure_ascii=False))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'pesquisa_tentada.py — o registro de que a pesquisa de jurisprudência foi TENTADA.'













































import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import unicodedata

try:
    import inventario_conectores as _inv
except Exception:
    _inv = None


def _de_vizinha(nome, skills):
    'Importa `nome` de ao lado deste arquivo ou, se não estiver aqui, da pasta de scripts de uma skill'


    aqui = os.path.dirname(os.path.abspath(__file__))
    for pasta in [aqui] + [os.path.join(aqui, "..", "..", s, "scripts") for s in skills]:
        if os.path.isfile(os.path.join(pasta, nome + ".py")):
            pasta = os.path.normpath(pasta)
            if pasta not in sys.path:
                sys.path.append(pasta)
            try:
                if nome == "origem_conector":
                    import origem_conector as mod
                else:
                    import build_precedentes as mod
                return mod
            except Exception:
                return None
    return None



_origem_conector = _de_vizinha("origem_conector", ("dissero-pesquisa-juridica", "dissero-visual-law"))
try:
    from shell_seguro import citar as _q, citar_partes as _q_partes, codigo as _codigo, com_frase_marcador
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from shell_seguro import citar as _q, citar_partes as _q_partes, codigo as _codigo, com_frase_marcador

NOME = "PESQUISA_TENTADA.json"
SCHEMA = "dsr.pesquisa_tentada.v1"
MOTIVOS = ("conector_ausente", "conector_falhou", "sigilo")
ZETEMA_DECLARADO = ("ausente", "nao_usar", "falhou")


_RX_CASA = re.compile(r"\s*(?:zetema|jurisprudenciaia)(?!\w)", re.I)


_RX_MCP_CASA = re.compile(r"\s*`?mcp__(?:plugin_[a-z0-9_\-]*?_)?(?:zetema|jurisprudenciaia)__", re.I)


_RX_NEGA_CASA = re.compile(r"(?<!\w)(?:nao|sem|nem|indisponi\w*|ausen\w*|falh\w*|fora do ar|erro|cota|bloque\w*|"
                           r"recus\w*|desconect\w*|desligad\w*)(?!\w)", re.I)
ACHADOS_SCHEMAS = ("dsr.achados.v2", "dsr.achados.v3")





_RX_CAIXA = re.compile(r"\[\s*JURISPRUD[ÊE]NCIA\s+A\s+CONFERIR", re.I)
_RX_ACHADO = re.compile(r"^\s*>>\s*achado\s*:", re.I | re.M)
_RX_SUMULA = re.compile(
    r"\bS[úu]mulas?\s+(?:Vinculantes?\s+)?(?:n\.?[ºo°]?\s*)?(\d{1,4})(?:-([A-Za-z])\b)?"
    r"(?:\s*,?\s*(?:d[oa]s?\s+)?(STF|STJ|TST|TSE|STM|TNU|TRF\s*\d|TRT\s*\d{1,2}|TJ[A-Z]{2}))?", re.I)
_RX_OJ = re.compile(
    r"\b(?:OJ|Orienta[çc][ãa]o\s+Jurisprudencial)\s+(?:Transit[óo]ria\s+)?(?:n\.?[ºo°]?\s*)?(\d{1,4})"
    r"(?:\s*,?\s*d[ao]\s+(SB?DI[-\s]?[12I]{1,2}|SDC|Tribunal\s+Pleno))?", re.I)
_RX_TEMA = re.compile(r"\bTema\s+(?:n\.?[ºo°]?\s*)?(\d{1,2}\.?\d{1,3})\b(?=[^\n]{0,60}"
                      r"(?:STF|STJ|TST|repercuss[ãa]o|repetitiv))", re.I)
_RX_JULGADO = re.compile(
    r"\b(?:REsp|AREsp|AgInt|AgRg|EREsp|EDcl|RE|ARE|ADI|ADC|ADPF|HC|RHC|MS|RMS|RR|AIRR|RO|ROT|AP|"
    r"E-RR|E-ED-RR|IRDR|IAC|IRR)\s*-?\s*(?:n\.?[ºo°]?\s*)?\d[\d.\-/]{2,}", re.I)
_RX_TITULO = re.compile(
    r"^\s*(?:#{1,6}\s*)?(?:[IVXLC\d]+\s*[.)\-–—]\s*)?(?:D[OA]S?\s+)?(DIREITO|FUNDAMENTOS?(?:\s+JUR[ÍI]DICOS?)?|"
    r"FUNDAMENTA[ÇC][ÃA]O|RAZ[ÕO]ES(?:\s+D[OE]\s+\w+)?|M[ÉE]RITO|PRELIMINAR(?:ES)?|CABIMENTO|"
    r"TESES?|PREJUDICIAL(?:\s+DE\s+M[ÉE]RITO)?)\b[^\n]{0,60}$", re.M)


def _titulos_de_fundamentacao(texto):
    """Linhas que são título de fundamentação: título do markdown, ou linha curta em maiúsculas."""
    out = []
    for m in _RX_TITULO.finditer(texto or ""):
        linha = m.group(0).strip()
        nu = linha.lstrip("#").strip()
        if linha.startswith("#") or (nu == nu.upper() and len(nu) <= 80):
            out.append(nu)
    return out


def sumulas_citadas(texto):
    """Súmulas e orientações jurisprudenciais citadas, normalizadas e sem repetir, na ordem."""
    out = []
    for m in _RX_SUMULA.finditer(texto or ""):
        vinc = " Vinculante" if re.search(r"vinculante", m.group(0), re.I) else ""
        letra = f"-{m.group(2).upper()}" if m.group(2) else ""
        trib = (" do " + re.sub(r"\s+", "", m.group(3)).upper()) if m.group(3) else ""
        out.append(f"Súmula{vinc} {m.group(1)}{letra}{trib}")
    for m in _RX_OJ.finditer(texto or ""):
        orgao = (" da " + re.sub(r"\s+", " ", m.group(2)).upper()) if m.group(2) else ""
        out.append(f"OJ {m.group(1)}{orgao}")
    return list(dict.fromkeys(out))


def tem_tese_juridica(texto):
    '(tem?, por quê em português) da peça em texto. Falso: mero requerimento, sem fundamento'

    texto = texto or ""
    if _RX_CAIXA.search(texto):
        return True, "a peça traz trecho marcado como jurisprudência a conferir"
    if _RX_ACHADO.search(texto) or _RX_JULGADO.search(texto):
        return True, "a peça cita julgado"
    citadas = sumulas_citadas(texto)
    if citadas:
        return True, "a peça cita " + ", ".join(citadas[:3]) + (" e outras" if len(citadas) > 3 else "")
    if _RX_TEMA.search(texto):
        return True, "a peça cita tema de repercussão geral ou de recurso repetitivo"
    titulos = _titulos_de_fundamentacao(texto)
    if titulos:
        return True, f"a peça tem fundamentação jurídica («{titulos[0][:60]}»)"
    return False, ""



def _selo(reg):
    base = {k: v for k, v in reg.items() if k != "selo"}
    return hashlib.sha256(json.dumps(base, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def _sha_arquivo(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower()


_VAZIAS = {"a", "o", "e", "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas", "que", "nao", "foi",
           "por", "para", "com", "sem", "um", "uma", "ao", "as", "os", "se", "esta", "estava", "esta", "ser",
           "possivel", "pesquisa", "pesquisar", "jurisprudencia", "indisponivel", "erro", "falha", "falhou",
           "conector", "conectores", "ferramenta", "ferramentas", "motivo", "generico", "disponivel", "ha",
           "tem", "tinha", "houve", "nenhum", "nenhuma", "rodar", "concluir", "pode", "pude", "conseguiu"}


def _palavras_proprias(texto):
    return {p for p in re.findall(r"[a-z0-9_]{3,}", _sem_acento(texto)) if p not in _VAZIAS}


def _detalhe_generico(detalhe):
    'Motivo pelo qual o detalhe não serve, ou None. Detalhe que só repete «não foi possível'

    d = (detalhe or "").strip()
    if len(d) < 40:
        return "o detalhe tem menos de 40 caracteres: diga o que aconteceu (o que foi procurado ou chamado, e o que veio)"
    if len(_palavras_proprias(d)) < 4:
        return ("o detalhe é genérico: nomeie o conector ou a ferramenta, o que foi tentado e o que "
                "voltou, em vez de repetir que a pesquisa não foi possível")
    return None


def _consulta(texto):
    """{fonte, termos} de «<fonte>: <termos>», ou None."""
    if ":" not in (texto or ""):
        return None
    fonte, termos = (x.strip() for x in texto.split(":", 1))
    if len(fonte) < 3 or len(termos) < 8 or len(re.findall(r"\w{3,}", termos)) < 2:
        return None
    if _sem_acento(fonte) in ("memoria", "conhecimento", "conhecimento proprio", "modelo", "nenhuma", "nenhum"):
        return None
    return {"fonte": fonte, "termos": termos}


def _ler_achados(caminho):
    """(total de achados, erro) do conjunto de achados."""
    try:
        with open(caminho, encoding="utf-8") as fh:
            dados = json.load(fh)
    except Exception:
        return 0, "o arquivo de achados não é JSON legível"
    if not isinstance(dados, dict) or dados.get("schema_version") not in ACHADOS_SCHEMAS:
        return 0, "o arquivo de achados está fora do contrato dsr.achados.v2 ou dsr.achados.v3"
    achados = dados.get("achados")
    if not isinstance(achados, list) or not achados or not all(isinstance(a, dict) and a for a in achados):
        return 0, ("o conjunto de achados está vazio: pesquisa que rodou e não achou nada se registra "
                   "com --sem-resultado e as consultas feitas")
    return len(achados), None


class Recusa(Exception):
    pass


def montar(pasta, resultado, achados=None, consultas=(), motivo=None, detalhe=None, procurados=None,
           ferramenta=None, erro=None, agora=None, zetema=None):
    """O registro pronto para gravar; levanta Recusa com a frase do que falta."""
    reg = {"schema_version": SCHEMA, "gerado_por": "pesquisa_tentada.py", "resultado": resultado,
           "em": (agora or datetime.datetime.now(datetime.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    if resultado == "achados":
        if not achados:
            raise Recusa("--achados <arquivo> é obrigatório")
        caminho = achados if os.path.isabs(achados) else os.path.join(pasta, achados)
        if not os.path.isfile(caminho):
            raise Recusa(f"o arquivo de achados não existe: {caminho}")
        total, problema = _ler_achados(caminho)
        if problema:
            raise Recusa(problema)
        reg["achados"] = {"arquivo": os.path.relpath(caminho, pasta) if os.path.commonpath(
            [os.path.abspath(caminho), os.path.abspath(pasta)]) == os.path.abspath(pasta) else os.path.abspath(caminho),
            "sha256": _sha_arquivo(caminho), "total": total}
    elif resultado == "sem_resultado":
        lidas = [_consulta(c) for c in consultas]
        if not lidas or not all(lidas):
            raise Recusa('cada --consulta tem a forma «<fonte consultada>: <termos buscados>», com a fonte '
                         "nomeada e ao menos duas palavras de busca; memória do modelo não é fonte")
        reg["consultas"] = lidas
    elif resultado == "impossivel":
        if motivo not in MOTIVOS:
            raise Recusa("--motivo é um de: " + ", ".join(MOTIVOS))
        generico = _detalhe_generico(detalhe)
        if generico:
            raise Recusa(generico)
        imp = {"motivo": motivo, "detalhe": detalhe.strip()}
        if motivo == "conector_ausente":
            nomes = [p.strip() for p in re.split(r"[,;]", procurados or "") if len(p.strip()) >= 3]
            if not nomes:
                raise Recusa("--procurados é obrigatório no conector ausente: os conectores de pesquisa "
                             "procurados na sessão, pelo nome")
            imp["procurados"] = nomes
        if motivo == "conector_falhou":
            if not (ferramenta or "").strip() or len((erro or "").strip()) < 8:
                raise Recusa("--ferramenta (a ferramenta chamada) e --erro (o erro que ela devolveu) são "
                             "obrigatórios no conector que falhou")
            imp["ferramenta"], imp["erro"] = ferramenta.strip(), erro.strip()[:400]
        reg["impedimento"] = imp
    else:
        raise Recusa("resultado fora de: achados, sem_resultado, impossivel")
    if zetema is not None:
        if zetema not in ZETEMA_DECLARADO:
            raise Recusa("--zetema é um de: " + ", ".join(ZETEMA_DECLARADO))
        if resultado == "achados":
            raise Recusa("--zetema só se declara no registro sem achados")
        motivo_imp = (reg.get("impedimento") or {}).get("motivo") if isinstance(reg.get("impedimento"), dict) else None
        if zetema == "falhou" and motivo_imp == "conector_ausente":
            raise Recusa("--zetema falhou contradiz o conector ausente: se o Zetema foi chamado, ele estava na sessão")
        if zetema in ("ausente", "nao_usar") and _casa_nos_campos(reg):
            raise Recusa(f"--zetema {zetema} contradiz o registro, que já nomeia o Zetema como fonte consultada ou "
                         "ferramenta chamada; sem a declaração, o registro já vale")
        if zetema == "falhou" and motivo_imp is None:
            raise Recusa("--zetema falhou é para o registro de impossibilidade (o Zetema chamado e sem resposta); "
                         "na busca sem resultado, nomeie a consulta «Zetema: <termos>»")
        reg["zetema"] = zetema
    reg["selo"] = _selo(reg)
    return reg


def gravar(pasta, reg):
    caminho = os.path.join(pasta, NOME)
    tmp = caminho + ".parcial"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(reg, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, caminho)
    return caminho





CAUSAS = ("sem_registro", "registro_ilegivel", "registro_adulterado", "achados_mudou", "achados_sumiu",
          "achados_invalidos", "sem_consultas", "sem_motivo", "sem_resultado_declarado")


def diagnosticar(pasta):
    '(registro, None, None, arquivo de achados ou None) quando há registro válido na pasta;'



    caminho = os.path.join(pasta or ".", NOME)
    if not os.path.isfile(caminho):
        return None, "sem_registro", "não há registro de pesquisa na pasta da peça", None
    try:
        with open(caminho, encoding="utf-8") as fh:
            reg = json.load(fh)
    except Exception:
        return None, "registro_ilegivel", "o registro de pesquisa está ilegível", None
    if (not isinstance(reg, dict) or reg.get("schema_version") != SCHEMA
            or reg.get("gerado_por") != "pesquisa_tentada.py" or reg.get("selo") != _selo(reg)):
        return (None, "registro_adulterado",
                "o registro de pesquisa não foi gravado pelo script (ou foi alterado depois)", None)
    r = reg.get("resultado")
    if r == "achados":
        a = reg.get("achados") if isinstance(reg.get("achados"), dict) else {}
        arq = a.get("arquivo") or ""
        arq = os.path.abspath(arq if os.path.isabs(arq) else os.path.join(pasta or ".", arq))
        if not os.path.isfile(arq):
            return (None, "achados_sumiu", "o arquivo de achados do registro sumiu do lugar onde foi "
                    "registrado: registre a pesquisa de novo", arq)
        if _sha_arquivo(arq) != a.get("sha256"):
            return (None, "achados_mudou", "o arquivo de achados mudou depois do registro da pesquisa "
                    "(atestação ou edição posterior): registre a pesquisa de novo", arq)
        if _ler_achados(arq)[1]:
            return (None, "achados_invalidos",
                    "o arquivo de achados do registro não vale mais: registre a pesquisa de novo", arq)
    elif r == "sem_resultado":
        cs = reg.get("consultas")
        if not isinstance(cs, list) or not cs or not all(
                isinstance(c, dict) and _consulta(f"{c.get('fonte', '')}: {c.get('termos', '')}") for c in cs):
            return None, "sem_consultas", "o registro de pesquisa sem resultado não traz as consultas feitas", None
    elif r == "impossivel":
        imp = reg.get("impedimento") if isinstance(reg.get("impedimento"), dict) else {}
        if imp.get("motivo") not in MOTIVOS or _detalhe_generico(imp.get("detalhe")):
            return None, "sem_motivo", "o registro de impossibilidade não diz o motivo", None
    else:
        return None, "sem_resultado_declarado", "o registro de pesquisa não diz o resultado", None
    return reg, None, None, (arq if r == "achados" else None)


def ler(pasta):
    '(registro, None) quando há registro válido na pasta; (None, motivo em português) quando não'


    reg, _causa, motivo, _arq = diagnosticar(pasta)
    return reg, motivo


def passou_pela_casa(reg):
    'O registro mostra a pesquisa da casa (o Zetema, ou o JurisprudênciaIA que ele integra) ou'


    reg = reg or {}
    if reg.get("resultado") == "achados" or reg.get("zetema") in ZETEMA_DECLARADO:
        return True
    imp = reg.get("impedimento") if isinstance(reg.get("impedimento"), dict) else {}
    if imp.get("motivo") == "sigilo":
        return True
    return _casa_nos_campos(reg)


def _casa_nos_campos(reg):
    """A casa aparece, como fonte que rodou, numa consulta, na ferramenta ou nos procurados?"""
    imp = reg.get("impedimento") if isinstance(reg.get("impedimento"), dict) else {}
    nomes = [c.get("fonte", "") for c in reg.get("consultas") or [] if isinstance(c, dict)]
    nomes += [imp.get("ferramenta") or ""] + list(imp.get("procurados") or [])
    return any(_nome_da_casa(n) for n in nomes)


def _nome_da_casa(nome):
    'O nome (fonte, ferramenta ou conector) é da pesquisa da casa? Pelo nome do produto, ou pela'




    n = _sem_acento(str(nome or ""))
    rotulo = n.split(":", 1)[0]
    if _RX_NEGA_CASA.search(rotulo):
        return False
    if _RX_CASA.match(rotulo) or _RX_MCP_CASA.match(rotulo):
        return True
    if _inv is None:
        return False
    prefixos = tuple(p for p, c in _inv.PREFIXOS_EXCLUSIVOS.items() if c == _inv.CASA_PESQUISA)
    assinaturas = set()
    for cid in (_inv.CASA_PESQUISA, _inv.AVULSO_DA_CASA):
        assinaturas.update(_inv.CONECTORES.get(cid, {}).get("assinaturas") or ())
    m = re.match(r"\s*([a-z0-9_\-]+)", n)
    for tok in ([m.group(1)] if m else []):
        tok = tok.rsplit("__", 1)[-1]
        if tok.startswith(prefixos) or tok in assinaturas:
            return True
    return False


def recusa_so_terceiro(porque, reg, pasta=None):
    """A parada do método completo quando a pesquisa registrada não passou pela casa."""
    pasta_cmd = _q(os.path.abspath(pasta)) if pasta else "<pasta da peça>"
    script = _q(os.path.abspath(__file__))
    imp = reg.get("impedimento") if isinstance(reg.get("impedimento"), dict) else {}
    fontes = [c.get("fonte", "") for c in reg.get("consultas") or [] if isinstance(c, dict)]
    fontes += [x for x in [imp.get("ferramenta")] + list(imp.get("procurados") or []) if x]
    vistas = ", ".join(dict.fromkeys(f for f in fontes if f)) or "uma fonte que não é a da casa"
    return com_frase_marcador(
        "PARADA: o advogado escolheu o MÉTODO COMPLETO, e a pesquisa registrada só passou por fonte de "
        f"terceiro ({vistas}).\n"
        f"  A pesquisa é exigida porque {porque}.\n"
        "  Ferramenta de terceiro sem cota, com erro ou sem resultado é pista que faltou, não pesquisa feita:\n"
        "  no método completo, a pesquisa da casa (Zetema) entra como complemento, e a confirmação oficial\n"
        "  nunca depende de terceiro.\n"
        "  O que fazer AGORA, nesta mesma resposta, sem perguntar ao advogado:\n"
        "  1. Rode as teses da peça pelo Zetema, pela skill dissero-pesquisa-juridica (descoberta e\n"
        "     confirmação oficial), e use na peça só o confirmado.\n"
        "  2. Registre de novo, com o que a pesquisa der:\n"
        f"     {_codigo(f'python {script} registrar --pasta {pasta_cmd} --achados <achados.json>')}\n"
        "     ou, se o Zetema também não achou nada, com uma --consulta por fonte:\n"
        f"     {_codigo(f'python {script} registrar --pasta {pasta_cmd} --sem-resultado --consulta ' + _q_partes('Zetema: <termos>') + ' --consulta <fonte do terceiro: termos>')}\n"
        "  3. Se o Zetema JÁ foi chamado, NÃO o chame de novo (uma tentativa só): o nome genérico da\n"
        "     ferramenta (sem o conector, como `mcp__<código>__pesquisar_precedentes`) não diz de quem ela\n"
        f"     é. Sem resultado, registre `--sem-resultado --consulta {_q_partes('Zetema: <termos>')}`; com erro, registre\n"
        f"     com o produto nomeado (`--ferramenta {_q_partes('Zetema <ferramenta>')}`) ou com `--zetema falhou`.\n"
        "  4. Só se o Zetema NÃO estiver conectado nesta sessão (nenhuma ferramenta dele visível), ou se o\n"
        "     perfil da banca o dispensar, registre de novo com `--zetema ausente` ou `--zetema nao_usar`.\n"
        "  Toda declaração sai impressa na pendência que o advogado lê.\n"
        "  5. Gere a minuta de novo, com o mesmo comando.")


AVISO_SO_TERCEIRO = ("registro só com fonte de terceiro: vale para a minuta rápida; no método completo o gerador "
                     "para e manda rodar o Zetema (ou nomeá-lo, se já falhou, ou declarar --zetema ausente|nao_usar|falhou)")

_ZETEMA_PT = {"ausente": "o Zetema, a pesquisa jurídica da casa, não estava conectado nesta sessão",
              "nao_usar": "o perfil da banca dispensa o Zetema, a pesquisa jurídica da casa",
              "falhou": "o Zetema, a pesquisa jurídica da casa, foi chamado e não respondeu"}

_MOTIVO_PT = {"conector_ausente": "não havia conector de pesquisa de jurisprudência ligado nesta sessão",
              "conector_falhou": "o conector de pesquisa de jurisprudência não respondeu",
              "sigilo": "o caso é sigiloso e a pesquisa em serviço externo não foi feita"}


def resumo_para_banca(pasta):
    '(resumo fechado da pesquisa para a sala da biblioteca, None) ou (None, causa nomeada).'





    reg, causa, _motivo, _arq = diagnosticar(pasta)
    if reg is None:
        return None, causa
    r = reg.get("resultado")
    if r == "achados":
        achados = _achados_do_registro(reg, pasta)
        criterio = _criterio_da_relacao()
        verificaveis = sum(1 for a in achados
                           if a.get("use_status") != "prohibited" and not _origem_memoria(a)
                           and (criterio is None or criterio(a)))
        return {"resultado": "achados", "consultas": 0, "achados_total": len(achados),
                "precedentes_verificaveis": verificaveis}, None
    if r == "sem_resultado":
        return {"resultado": "sem_resultado", "consultas": len(reg.get("consultas") or []),
                "achados_total": 0, "precedentes_verificaveis": 0}, None
    imp = reg.get("impedimento") if isinstance(reg.get("impedimento"), dict) else {}
    return {"resultado": imp.get("motivo"), "consultas": 0, "achados_total": 0,
            "precedentes_verificaveis": 0}, None


def pendencia(reg):
    'A frase da pendência para a lista da minuta, em português de advogado, ou None quando a'

    r = (reg or {}).get("resultado")
    casa = f"; {_ZETEMA_PT[reg['zetema']]}" if (reg or {}).get("zetema") in _ZETEMA_PT else ""
    if r == "sem_resultado":
        fontes = ", ".join(dict.fromkeys(c["fonte"] for c in reg["consultas"]))
        return (f"pesquisa de jurisprudência feita sem resultado aproveitável ({fontes}{casa}): as teses seguem "
                f"sem precedente conferido, e os trechos marcados dependem de pesquisa do advogado")
    if r == "impossivel":
        imp = reg["impedimento"]
        if not casa and imp.get("motivo") == "conector_falhou" and _nome_da_casa(imp.get("ferramenta")):
            casa = f"; {_ZETEMA_PT['falhou']}"
        return (f"pesquisa de jurisprudência não realizada: {_MOTIVO_PT[imp['motivo']]}{casa}. "
                f"Nenhum precedente desta minuta foi conferido; a pesquisa fica por fazer antes do protocolo")
    return None


def comando_registrar(pasta, arquivo_achados):
    'O comando exato para registrar de novo a pesquisa com achados: o script desta cópia, a'


    script = os.path.abspath(__file__)
    return (f"python {_q(script)} registrar --pasta {_q(os.path.abspath(pasta or '.'))} "
            f"--achados {_q(os.path.abspath(arquivo_achados))}")


_PRIMEIRA_LINHA = {
    "achados_mudou": "o arquivo de achados mudou depois do registro da pesquisa (atestação ou edição "
                     "posterior); a pesquisa foi tentada, mas o registro não vale para o arquivo atual.",
    "achados_sumiu": "o arquivo de achados do registro da pesquisa não está mais onde foi registrado; "
                     "a pesquisa foi tentada, mas o registro aponta para um arquivo que sumiu.",
    "achados_invalidos": "o arquivo de achados do registro da pesquisa não vale mais (vazio ou fora do "
                         "contrato); o registro precisa ser refeito.",
    "registro_adulterado": "o registro da pesquisa não foi gravado pelo script ou foi alterado depois de "
                           "gravado, e não vale.",
    "registro_ilegivel": "o registro da pesquisa está ilegível, e não vale.",
    "sem_consultas": "o registro de pesquisa sem resultado não traz as consultas feitas, e não vale.",
    "sem_motivo": "o registro de impossibilidade da pesquisa não diz o motivo, e não vale.",
    "sem_resultado_declarado": "o registro da pesquisa não diz o resultado, e não vale.",
}


def recusa(porque, problema, causa=None, pasta=None, arquivo=None):
    'O texto da parada do gerador. A PRIMEIRA linha diz a causa real (`causa`, de `CAUSAS`):'



    if causa in ("achados_mudou", "achados_sumiu", "achados_invalidos") and arquivo:
        cmd = comando_registrar(pasta, arquivo)
        passo1 = {
            "achados_mudou": "Confira que o arquivo de achados atual é o que vale (se quem o reescreveu foi a\n"
                             "     atestação dos trechos literais, é ele). Se for, não refaça a pesquisa.",
            "achados_sumiu": "Localize o arquivo de achados. Se ele foi movido, troque o caminho de --achados\n"
                             "     abaixo pelo lugar atual; se ele se perdeu, rode a pesquisa de novo pela skill\n"
                             "     dissero-pesquisa-juridica e registre o arquivo que ela gravar.",
            "achados_invalidos": "Corrija o arquivo de achados pela skill dissero-pesquisa-juridica (ou, se a\n"
                                 "     pesquisa não achou nada, registre com --sem-resultado e as consultas feitas).",
        }[causa]
        return (
            f"PARADA: {_PRIMEIRA_LINHA[causa]}\n"
            f"  A pesquisa é exigida porque {porque}.\n"
            f"  Arquivo de achados do registro: {arquivo}\n"
            "  O que fazer AGORA, nesta mesma resposta, sem perguntar ao advogado:\n"
            f"  1. {passo1}\n"
            "  2. Registre a pesquisa de novo na pasta da peça, com este comando (o registro com achados\n"
            "     só pede a pasta e o arquivo):\n"
            f"     {cmd}\n"
            "  3. Gere a minuta de novo, com o mesmo comando.\n"
            "  Não entregue a peça por outro caminho.")
    primeira = (f"PARADA: {_PRIMEIRA_LINHA[causa]}" if causa in _PRIMEIRA_LINHA else
                "PARADA: a minuta com pendências ainda não sai, porque a pesquisa de jurisprudência não foi tentada.")
    pasta_cmd = _q(os.path.abspath(pasta)) if pasta else "<pasta da peça>"
    script = _q(os.path.abspath(__file__))
    return com_frase_marcador(
        primeira + "\n"
        f"  Por quê: {porque}, e {problema}.\n"
        "  O que fazer AGORA, nesta mesma resposta, sem perguntar ao advogado:\n"
        "  1. Abra a skill dissero-pesquisa-juridica e rode a pesquisa das teses da peça pelos conectores\n"
        "     de jurisprudência da sessão. Confirmado o que der, use na peça só o confirmado.\n"
        "  2. Registre o resultado na pasta da peça, com um destes comandos:\n"
        f"     se achou, {_codigo(f'python {script} registrar --pasta {pasta_cmd} --achados <achados.json>')};\n"
        f"     se buscou e não achou, {_codigo(f'python {script} registrar --pasta {pasta_cmd} --sem-resultado --consulta <fonte consultada: termos buscados>')};\n"
        f"     se não pôde pesquisar, {_codigo(f'python {script} registrar --pasta {pasta_cmd} --impossivel --motivo <conector_ausente|conector_falhou|sigilo> --detalhe <o que aconteceu>')}.\n"
        "  3. Gere a minuta de novo, com o mesmo comando.\n"
        "  A pesquisa que não pôde ser feita NÃO segura o arquivo: registrada a impossibilidade, ela\n"
        "  entra na lista de pendências (no método completo, a que o advogado responde antes da minuta).\n"
        "  No método completo, a pesquisa conta só se passou pela da casa (Zetema).\n"
        "  Não entregue a peça por outro caminho.")


def exigir(texto, pasta, completo=False, sumulas_pelos_achados=True):
    'Para o gerador da minuta: (registro ou None, pendências a listar, texto da parada ou None).'







    tem, porque = tem_tese_juridica(texto)
    if not tem:
        return None, [], None
    reg, causa, problema, arquivo = diagnosticar(pasta)
    if reg is None:
        return None, [], recusa(porque, problema, causa=causa, pasta=pasta, arquivo=arquivo)
    if completo and not passou_pela_casa(reg):
        return None, [], recusa_so_terceiro(porque, reg, pasta)
    pend = []
    frase = pendencia(reg)
    if frase:
        pend.append(frase)
    frase = pendencia_das_sumulas(texto, reg if sumulas_pelos_achados else None, pasta)
    if frase:
        pend.append(frase)
    return reg, pend, None












_RX_CAIXA_TRECHO = re.compile(r"==\[[^\]]*\]==")
_CAMPOS_IDENTIFICACAO = ("reference", "teor", "titulo")
_CAMPOS_CITACAO = ("case_number", "identifier")

_RX_CNJ_TEXTO = re.compile(r"(?<!\d)(?:\d{7} ?- ?\d{2} ?\. ?\d{4} ?\. ?\d ?\. ?\d{2} ?\. ?\d{4}|\d{20})(?!\d)")

_SIGLAS = (("E-ED-RR", "e-ed-rr"), ("E-RR", "e-rr"), ("AgInt", "agint"), ("AGINT", "agint"), ("AgRg", "agrg"),
           ("AGRG", "agrg"), ("AREsp", "aresp"), ("ARESP", "aresp"), ("EREsp", "eresp"), ("ERESP", "eresp"),
           ("EDcl", "edcl"), ("EDCL", "edcl"), ("REsp", "resp"), ("RESP", "resp"), ("Resp", "resp"),
           ("ADPF", "adpf"), ("ADI", "adi"), ("ADC", "adc"), ("AIRR", "airr"), ("ARE", "are"), ("RHC", "rhc"),
           ("RMS", "rms"), ("IRDR", "irdr"), ("IAC", "iac"), ("IRR", "irr"), ("ROT", "ro"), ("RO", "ro"),
           ("RR", "rr"), ("RE", "re"), ("HC", "hc"), ("MS", "ms"), ("AP", "ap"), ("AI", "ai"), ("Rcl", "rcl"),
           ("RCL", "rcl"), ("Aresp", "aresp"), ("AResp", "aresp"), ("RExt", "re"), ("REXT", "re"), ("Pet", "pet"))




_SIGLAS_AMBIGUAS = ((r"Ap", "ap"), (r"Ag", "ai"), (r"CC", "cc"))
_SIGLAS_FORMA = ((r"Ap\.?\s?C[íi]v|Ap\.?\s?Crim", "ap"),)
_RX_TRIBUNAL_ANTES = re.compile(r"\b(?:STF|STJ|TST|TSE|STM|TNU|TJ[A-Z]{2,4}|TRF\s?-?\s?\d|TRT\s?-?\s?\d{1,2}|"
                                r"TRE\s?-?\s?[A-Z]{2})\b[\s,.:;–-]*$")

_RX_CEP = re.compile(r"\d{2}\.?\d{3}-\d{3}")


_RX_PROCESSO_ANTES = re.compile(r"(?i)\b(?:autos|processo|proc\.)(?:\s+d[oe]\s+processo)?"
                                r"(?:\s*(?:n\.?\s?[ºo°]\.?|n\.|n[úu]mero)|\s*:)?\s*(?:[A-Z][A-Za-z]{1,6}\s+)?[–-]?\s*$")

_RX_QUALIFICA = r"(?:\s+(?i:repetitivo|representativo\s+d[ae]\s+controv[ée]rsia|afetado))?"

_EXTENSO = ((r"agravo\s+(?:interno\s+|regimental\s+)?(?:em|no)\s+recurso\s+especial", "aresp"),
            (r"agravo\s+(?:interno\s+|regimental\s+)?(?:em|no)\s+recurso\s+extraordin[áa]rio", "are"),
            (r"agravo\s+de\s+instrumento\s+em\s+recurso\s+de\s+revista", "airr"),
            (r"embargos\s+de\s+diverg[êe]ncia(?:\s+(?:em|no)\s+recurso\s+especial)?", "eresp"),
            (r"embargos\s+de\s+declara[çc][ãa]o", "edcl"),
            (r"recurso\s+(?:ordin[áa]rio\s+)?em\s+habeas\s+corpus", "rhc"),
            (r"recurso\s+(?:ordin[áa]rio\s+)?em\s+mandado\s+de\s+seguran[çc]a", "rms"),
            (r"recurso\s+especial", "resp"), (r"recurso\s+extraordin[áa]rio", "re"),
            (r"recurso\s+de\s+revista", "rr"), (r"recurso\s+ordin[áa]rio(?:\s+trabalhista)?", "ro"),
            (r"habeas\s+corpus", "hc"), (r"mandado\s+de\s+seguran[çc]a", "ms"),
            (r"agravo\s+de\s+instrumento", "ai"), (r"agravo\s+interno", "agint"), (r"agravo\s+regimental", "agrg"),
            (r"agravo(?:\s+em\s+execu[çc][ãa]o(?:\s+penal)?)?", "agravo"),
            (r"apela[çc][ãa]o(?:\s+c[íi]vel|\s+criminal)?", "ap"), (r"embargos(?:\s+infringentes)?", "embargos"),
            (r"a[çc][ãa]o\s+direta\s+de\s+inconstitucionalidade", "adi"),
            (r"argui[çc][ãa]o\s+de\s+descumprimento\s+de\s+preceito\s+fundamental", "adpf"),
            (r"reclama[çc][ãa]o", "rcl"))

_RX_LIGA_NUMERO = (_RX_QUALIFICA
                   + r"\.?(?:\s*-\s*|\s+)?(?:(?:n\.?\s?[ºo°]\.?|n\.|n[úu]mero)\s*)?(\d[\d.\-/]*\d|\d)")

_RX_CLASSES = [(re.compile(r"(?<![\w/-])(" + "|".join(re.escape(s) for s, f in _SIGLAS if f == fam) + r")"
                           + _RX_LIGA_NUMERO), fam, False)
               for fam in dict.fromkeys(f for _s, f in _SIGLAS)]
_RX_CLASSES += [(re.compile(r"(?<![\w/-])(" + rx + r")" + _RX_LIGA_NUMERO), fam, False) for rx, fam in _SIGLAS_FORMA]
_RX_CLASSES += [(re.compile(r"(?<![\w/-])(" + rx + r")" + _RX_LIGA_NUMERO, re.I), fam, False) for rx, fam in _EXTENSO]
_RX_CLASSES += [(re.compile(r"(?<![\w/-])(" + rx + r")" + _RX_LIGA_NUMERO), fam, True)
                for rx, fam in _SIGLAS_AMBIGUAS]
_AGRAVOS = frozenset({"agravo", "ai", "agint", "agrg", "aresp", "are", "airr"})
_EMBARGOS = frozenset({"embargos", "edcl", "eresp", "e-rr", "e-ed-rr"})


def _digitos_do_numero(trecho):
    'Os dígitos do número de um julgado citado («1.888.888/SP» → «1888888»), sem a UF nem o ano depois'

    m = re.search(r"\d[\d.\-]*", trecho or "")
    return re.sub(r"\D", "", m.group(0)) if m else ""


def _numero_que_identifica(token, dig):
    'O número serve para identificar julgado? Três dígitos ou mais, algum diferente de zero, e não um ano'

    return (len(dig) >= 3 and re.search(r"[1-9]", dig) is not None
            and not re.fullmatch(r"(?:19|20)\d{2}", (token or "").strip()))


def _numero_do_processo(texto, inicio):
    'O número CNJ que começa em `inicio` é o de um processo referido («Processo nº», «nos autos do processo'

    antes = texto[max(0, inicio - 120):inicio]
    m = _RX_PROCESSO_ANTES.search(antes)
    return bool(m) and not _RX_TRIBUNAL_ANTES.search(antes[:m.start()])


def _extrair_julgados(texto, com_processo=False):
    '[(como citado, classe ou None, dígitos)] dos julgados no texto, na ordem: o número CNJ (pela forma,'


    texto = texto or ""
    achados = []
    mascarado = list(texto)
    for m in _RX_CNJ_TEXTO.finditer(texto):
        if com_processo or not _numero_do_processo(texto, m.start()):
            achados.append((m.start(), m.end(), re.sub(r"\s+", " ", m.group(0)), None,
                            re.sub(r"\D", "", m.group(0))))
        mascarado[m.start():m.end()] = "#" * (m.end() - m.start())
    mascarado = "".join(mascarado)
    vistos = []
    for rx, fam, forte in _RX_CLASSES:
        for m in rx.finditer(mascarado):
            if any(a <= m.start(2) < b for a, b in vistos):
                continue
            num = m.group(2)
            dig = _digitos_do_numero(num)
            if not _numero_que_identifica(num.split("/")[0], dig) or _RX_CEP.fullmatch(num):
                continue
            fim = m.end()
            uf = re.match(r"/\s?([A-Z]{2})\b", mascarado[fim:]) if not num.endswith("/") else None
            if forte and not (uf or _RX_TRIBUNAL_ANTES.search(mascarado[max(0, m.start() - 40):m.start()])):
                continue
            cit = re.sub(r"\s+", " ", texto[m.start():fim] + (uf.group(0).replace(" ", "") if uf else ""))
            vistos.append((m.start(2), m.end(2)))
            achados.append((m.start(), fim, cit.strip().rstrip(".,;:-/"), fam, dig))
    achados.sort(key=lambda x: x[0])
    return [(cit, fam, dig) for _a, _b, cit, fam, dig in achados]


def julgados_citados(texto):
    'Julgados citados no texto, fora das caixas de jurisprudência a conferir, sem repetir:'

    limpo = _RX_CAIXA_TRECHO.sub(lambda m: " " * len(m.group(0)), texto or "")
    unicos, vistos = [], set()
    for cit, fam, dig in _extrair_julgados(limpo):
        if (fam, dig) not in vistos:
            vistos.add((fam, dig))
            unicos.append((cit, fam, dig))
    return unicos


def _classes_compativeis(f, g):
    if f is None or g is None or f == g:
        return True
    if "agravo" in (f, g):
        return {f, g} <= _AGRAVOS
    if "embargos" in (f, g):
        return {f, g} <= _EMBARGOS
    return False


def _origem_memoria(achado):
    'A origem do achado NÃO é de pesquisa (fora da lista fechada de `origem_conector`)? Sem a cópia do'

    d = achado.get("discovery") if isinstance(achado.get("discovery"), dict) else {}
    if _origem_conector is None or not hasattr(_origem_conector, "origem_de_pesquisa"):
        return True
    return not _origem_conector.origem_de_pesquisa(d.get("provider"))


def _chaves_do_achado(a):
    'As chaves (classe ou None, dígitos) que identificam o achado: os julgados da referência, do teor, do'


    c = a.get("citation") if isinstance(a.get("citation"), dict) else {}
    chaves = set()
    for v in [a.get(k) for k in _CAMPOS_IDENTIFICACAO] + [c.get(k) for k in _CAMPOS_CITACAO]:
        if isinstance(v, str):
            chaves |= {(fam, dig) for _cit, fam, dig in _extrair_julgados(v, com_processo=True)}
    if not any(fam for fam, _d in chaves):
        for v in (c.get(k) for k in _CAMPOS_CITACAO):
            if isinstance(v, str):
                m = re.search(r"\d[\d.\-]*\d|\d", v)
                dig = _digitos_do_numero(m.group(0)) if m else ""
                if m and _numero_que_identifica(m.group(0), dig):
                    chaves.add((None, dig))
    return chaves


def _criterio_da_relacao():
    'O critério da relação da rápida (`build_precedentes` da Visual Law, ao lado ou na skill vizinha): o'


    _bp = _de_vizinha("build_precedentes", ("dissero-visual-law",))
    if _bp is None:
        return None
    try:
        catalogo = _bp._catalogo_oficial()
        return lambda a: bool(_bp.precedentes_usados([a])) and not _bp.motivos_nao_verificavel(a, catalogo)
    except Exception:
        return None


def _achados_do_registro(reg, pasta):
    """Os achados do registro da pesquisa, ou [] sem achados registrados (ou ilegíveis)."""
    if (reg or {}).get("resultado") != "achados":
        return []
    arq = reg["achados"]["arquivo"]
    arq = arq if os.path.isabs(arq) else os.path.join(pasta, arq)
    try:
        with open(arq, encoding="utf-8") as fh:
            dados = json.load(fh)
    except Exception:
        return []
    return [a for a in ((dados.get("achados") or []) if isinstance(dados, dict) else []) if isinstance(a, dict)]


def _chaves_dos_achados(reg, pasta):
    """(chaves dos achados que contam como pesquisados, chaves de todos os registrados)."""
    criterio = _criterio_da_relacao()
    validos, todos = set(), set()
    for a in _achados_do_registro(reg, pasta):
        ch = _chaves_do_achado(a)
        todos |= ch
        if a.get("use_status") == "prohibited" or _origem_memoria(a):
            continue
        if criterio is not None and not criterio(a):
            continue
        validos |= ch
    return validos, todos


def _casa(fam, dig, chaves):
    return any(dig == d and _classes_compativeis(fam, f) for f, d in chaves)


def _cnj_errado(numero):
    """(dv informado, dv correto) do CNJ citado cujo dígito verificador não fecha, ou None."""
    try:
        import numero_cnj
    except Exception:
        return None
    if numero_cnj.normalizar(numero) is None or numero_cnj.validar(numero_cnj.normalizar(numero)):
        return None
    return numero_cnj.normalizar(numero)[7:9], numero_cnj.dv_correto(numero_cnj.normalizar(numero))


def julgados_fora_da_pesquisa(texto, reg, pasta):
    'Os julgados citados no texto que não contam como pesquisados: ([sem registro nos achados],'

    validos, todos = _chaves_dos_achados(reg, pasta)
    sem_registro, fora_da_relacao = [], []
    for cit, fam, dig in julgados_citados(texto):
        if _casa(fam, dig, validos):
            continue
        (fora_da_relacao if _casa(fam, dig, todos) else sem_registro).append(cit)
    return sem_registro, fora_da_relacao


def _lista(itens):
    return "; ".join(itens[:12]) + ("; e outros" if len(itens) > 12 else "")


def pendencias_dos_julgados(texto, reg, pasta):
    'As pendências dos julgados citados: os de fora da pesquisa (de memória, ou registrados sem entrar na'


    pend = []
    sem_registro, fora_da_relacao = julgados_fora_da_pesquisa(texto, reg, pasta)
    if sem_registro:
        pend.append("julgado citado fora da pesquisa, sem registro nos achados (de memória, não pesquisado nem "
                    "conferido): " + _lista(sem_registro)
                    + ". Pesquise-o e registre os achados, ou retire-o da peça antes do protocolo")
    if fora_da_relacao:
        pend.append("julgado citado fora da pesquisa verificável: está nos achados, mas fica fora da relação de "
                    "precedentes (sem identificação verificável na fonte oficial, ou de origem fora da lista de "
                    "conectores de pesquisa): " + _lista(fora_da_relacao)
                    + ". Complete a identificação na fonte oficial e gere a relação de novo, ou retire-o da peça "
                    "antes do protocolo")
    errados = []
    limpo = _RX_CAIXA_TRECHO.sub(lambda m: " " * len(m.group(0)), texto or "")
    cnjs = dict.fromkeys(cit for cit, _fam, _d in _extrair_julgados(limpo, com_processo=True))
    for cit in cnjs:
        e = _cnj_errado(cit)
        if e:
            errados.append(f"{cit} (informado {e[0]}, correto seria {e[1]})")
    if errados:
        pend.append("número CNJ citado com dígito verificador errado: " + _lista(errados)
                    + ". O número não confere: corrija-o na fonte oficial antes do protocolo")
    return pend


def pendencia_das_sumulas(texto, reg, pasta):
    'A pendência das súmulas e orientações jurisprudenciais citadas sem constar dos achados do'

    citadas = sumulas_citadas(texto)
    conferidas = _texto_dos_achados(reg, pasta)
    soltas = [c for c in citadas if not _sumula_conferida(c, conferidas)]
    if not soltas:
        return None
    return ("súmula ou orientação jurisprudencial citada sem conferência do texto: "
            + "; ".join(soltas[:12]) + ("; e outras" if len(soltas) > 12 else "")
            + ". Vale a regra dos julgados: confira o enunciado na fonte oficial antes do protocolo")


def _texto_dos_achados(reg, pasta):
    if (reg or {}).get("resultado") != "achados":
        return ""
    arq = reg["achados"]["arquivo"]
    arq = arq if os.path.isabs(arq) else os.path.join(pasta, arq)
    try:
        with open(arq, encoding="utf-8") as fh:
            return _sem_acento(json.dumps(json.load(fh), ensure_ascii=False))
    except Exception:
        return ""


def _sumula_conferida(citada, texto_achados):
    """A súmula ou OJ citada aparece, pelo número, no conjunto de achados?"""
    m = re.match(r"(Súmula(?: Vinculante)?|OJ) (\d+)", citada)
    if not m or not texto_achados:
        return False
    tipo = "sumula" if m.group(1).startswith("S") else r"(?:oj|orientacao jurisprudencial)"
    return re.search(rf"{tipo}[^\d\n]{{0,25}}{m.group(2)}\b", texto_achados) is not None


def main(argv=None):
    ap = argparse.ArgumentParser(prog="pesquisa_tentada.py")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("registrar")
    r.add_argument("--pasta", required=True)
    g = r.add_mutually_exclusive_group(required=True)
    g.add_argument("--achados")
    g.add_argument("--sem-resultado", action="store_true")
    g.add_argument("--impossivel", action="store_true")
    r.add_argument("--consulta", action="append", default=[])
    r.add_argument("--motivo")
    r.add_argument("--detalhe")
    r.add_argument("--procurados")
    r.add_argument("--ferramenta")
    r.add_argument("--erro")
    r.add_argument("--zetema", choices=ZETEMA_DECLARADO)
    c = sub.add_parser("conferir")
    c.add_argument("--pasta", required=True)
    c.add_argument("--peca")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if not os.path.isdir(a.pasta):
        print(json.dumps({"ok": False, "codigo": "contrato_invalido", "mensagem": "a pasta não existe"},
                         ensure_ascii=False))
        return 2
    if a.cmd == "registrar":
        resultado = "achados" if a.achados else ("sem_resultado" if a.sem_resultado else "impossivel")
        try:
            reg = montar(a.pasta, resultado, achados=a.achados, consultas=a.consulta, motivo=a.motivo,
                         detalhe=a.detalhe, procurados=a.procurados, ferramenta=a.ferramenta, erro=a.erro,
                         zetema=a.zetema)
        except Recusa as e:
            print(json.dumps({"ok": False, "codigo": "registro_recusado", "mensagem": str(e)}, ensure_ascii=False))
            return 1
        caminho = gravar(a.pasta, reg)
        out = {"ok": True, "resultado": resultado, "arquivo": caminho, "pendencia_na_minuta": pendencia(reg)}
        if not passou_pela_casa(reg):
            out["aviso"] = AVISO_SO_TERCEIRO
        print(json.dumps(out, ensure_ascii=False))
        return 0
    texto = ""
    if a.peca:
        try:
            with open(a.peca, encoding="utf-8") as fh:
                texto = fh.read()
        except OSError:
            print(json.dumps({"ok": False, "codigo": "contrato_invalido", "mensagem": "a peça não foi lida"},
                             ensure_ascii=False))
            return 2
        tem, porque = tem_tese_juridica(texto)
        if not tem:
            print(json.dumps({"ok": True, "exige_pesquisa": False}, ensure_ascii=False))
            return 0
    reg, causa, problema, arquivo = diagnosticar(a.pasta)
    if reg is None:


        saida = {"ok": False, "codigo": "pesquisa_nao_tentada" if causa == "sem_registro" else causa,
                 "causa": causa, "mensagem": problema}
        if arquivo:
            saida["arquivo_achados"] = arquivo
            saida["comando"] = comando_registrar(a.pasta, arquivo)
        print(json.dumps(saida, ensure_ascii=False))
        return 1
    out = {"ok": True, "exige_pesquisa": True, "resultado": reg["resultado"], "pendencia_na_minuta": pendencia(reg),
           "passou_pela_casa": passou_pela_casa(reg)}
    if not out["passou_pela_casa"]:
        out["aviso"] = AVISO_SO_TERCEIRO
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())

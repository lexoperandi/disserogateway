#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'gate_cnpja.py — hook PreToolUse: AVAL ANTES DE GASTAR em diligência cadastral (governança §14).'































































import sys, os, json, time, re
try:
    from shell_seguro import citar as _citar, FRASE_MARCADOR
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from shell_seguro import citar as _citar, FRASE_MARCADOR

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import caso_raiz
except Exception:
    caso_raiz = None

try:
    import reserva_cota
except Exception:
    reserva_cota = None

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


SUFIXOS_LIVRES = (
    "consultar_estabelecimento_cnpj_publico",
    "consultar_cep_cnpja_publico",
    "consultar_saldo_cnpja",
)


SUFIXOS_HIBRIDOS = (
    "consultar_estabelecimento_cnpj",
    "consultar_cep_cnpja",
)


SUFIXOS_PAGOS = (
    "consultar_empresa_cnpja",
    "consultar_receita_federal_cnpj",
    "consultar_ccc",
    "consultar_simples_mei",
    "consultar_suframa",
    "consultar_pessoa_cnpja",
    "buscar_estabelecimentos_cnpj",
    "buscar_pessoas_cnpja",
    "emitir_comprovante_rfb",
    "emitir_comprovante_ccc",
    "emitir_comprovante_simples_mei",
    "emitir_comprovante_suframa",
    "gerar_mapa_estabelecimento",
    "gerar_visao_rua_estabelecimento",
)


SUFIXOS_VOLUME = ("buscar_estabelecimentos_cnpj", "buscar_pessoas_cnpja")

LEDGER_NAME = "PROVENIENCIA.jsonl"
AUTORIZACAO_NAME = "AUTORIZACAO_CNPJA.json"
EVENTO = "ConsultaCnpjaLiberada"

PADRAO_CONSULTAS = 0


ROTULO = "Gate de consulta cadastral do plugin Dissero (governança §14)"



CAMPOS_ALVO = (("cnpj", "doc"), ("cnpj_raiz", "doc"), ("documento", "doc"),
               ("cep", "cep"), ("id_pessoa", "pessoa"))




_POR_CNPJ = ("cnpj", "doc")
CAMPO_DO_ALVO = {
    "consultar_estabelecimento_cnpj": _POR_CNPJ,
    "consultar_cep_cnpja": ("cep", "cep"),
    "consultar_empresa_cnpja": ("cnpj_raiz", "doc"),
    "consultar_pessoa_cnpja": ("id_pessoa", "pessoa"),
    "consultar_receita_federal_cnpj": _POR_CNPJ,
    "emitir_comprovante_rfb": _POR_CNPJ,
    "consultar_simples_mei": _POR_CNPJ,
    "emitir_comprovante_simples_mei": _POR_CNPJ,
    "consultar_suframa": _POR_CNPJ,
    "emitir_comprovante_suframa": _POR_CNPJ,
    "gerar_mapa_estabelecimento": _POR_CNPJ,
    "gerar_visao_rua_estabelecimento": _POR_CNPJ,
    "consultar_ccc": ("documento", "doc"),
    "emitir_comprovante_ccc": ("documento", "doc"),
}




OBJETO_LIVRE = "parametros_adicionais"
CHAVES_LIVRES_CONHECIDAS = frozenset((
    "strategy", "maxAge", "maxStale", "sync",
    "width", "height", "scale", "zoom", "type", "fov",
))



OBJETO_DE_FILTROS = {
    "buscar_estabelecimentos_cnpj": "filtros_adicionais",
    "buscar_pessoas_cnpja": "filtros",
}
_RX_FILTRO = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
_RX_CHAVE_EXIBIVEL = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,29}")

LIMITE_PADRAO, LIMITE_MAXIMO = 10, 1000
PAGINAS_PADRAO, PAGINAS_MAXIMO = 1, 10


EQUIVALENTE_LIVRE = {
    "consultar_empresa_cnpja": "consultar_estabelecimento_cnpj_publico",
    "consultar_receita_federal_cnpj": "consultar_estabelecimento_cnpj_publico",
    "consultar_estabelecimento_cnpj": "consultar_estabelecimento_cnpj_publico",
    "consultar_cep_cnpja": "consultar_cep_cnpja_publico",
}


def _full_str(x):
    return isinstance(x, str) and bool(x.strip())


def _deny(motivo):
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": motivo}}


def _cwd(evento):
    c = evento.get("cwd")
    return c if _full_str(c) else os.getcwd()


def _na_raiz(nome, cwd, session_id):
    if caso_raiz is not None:
        try:
            return caso_raiz.arquivo(nome, cwd=cwd, session_id=session_id)
        except Exception:
            pass
    return os.path.join(cwd, nome)


def sufixo(tool):
    'Nome da ferramenta sem o prefixo `mcp__<servidor>__`. Comparação EXATA depois disso:'


    if not _full_str(tool):
        return ""
    t = tool.strip()
    return t.rsplit("__", 1)[-1] if "__" in t else t


def classificar(tool, tool_input):
    """'livre' | 'paga' | '' (fora do conector cadastral)."""
    s = sufixo(tool)
    if not s:
        return ""
    if s in SUFIXOS_LIVRES:
        return "livre"
    if s in SUFIXOS_HIBRIDOS:
        fonte = (tool_input or {}).get("fonte") if isinstance(tool_input, dict) else None



        if isinstance(fonte, str) and fonte == "publica":
            return "livre"
        return "paga"
    if s in SUFIXOS_PAGOS:
        return "paga"
    return ""


def _inteiro_do_campo(tool_input, campo, padrao, maximo):
    'O inteiro de `campo`: o padrão do conector quando ausente; None quando presente e não é'

    v = tool_input.get(campo) if isinstance(tool_input, dict) else None
    if v is None:
        return padrao
    if isinstance(v, bool):
        return None
    if isinstance(v, str) and v.strip().isdigit():
        v = int(v.strip())
    if isinstance(v, int) and 1 <= v <= maximo:
        return v
    return None


def registros_pedidos(tool, tool_input):
    '`limite × max_paginas` das buscas em massa, ou None quando não se aplica. Número que não'


    if sufixo(tool) not in SUFIXOS_VOLUME or not isinstance(tool_input, dict):
        return None
    limite = _inteiro_do_campo(tool_input, "limite", LIMITE_PADRAO, LIMITE_MAXIMO)
    paginas = _inteiro_do_campo(tool_input, "max_paginas", PAGINAS_PADRAO, PAGINAS_MAXIMO)
    return (limite or LIMITE_MAXIMO) * (paginas or PAGINAS_MAXIMO)


def _simples(v):
    """Valor que não carrega estrutura: texto, número, booleano ou nulo."""
    return v is None or isinstance(v, (str, int, float, bool))


def chave_estranha_no_objeto_livre(tool_input):
    '`parametros_adicionais` das consultas por alvo. Devolve None quando não há o que barrar;'

    v = tool_input.get(OBJETO_LIVRE) if isinstance(tool_input, dict) else None
    if v is None:
        return None
    if not isinstance(v, dict):
        return ""
    for k, valor in v.items():
        if not (isinstance(k, str) and k in CHAVES_LIVRES_CONHECIDAS and _simples(valor)):
            return k if isinstance(k, str) and _RX_CHAVE_EXIBIVEL.fullmatch(k) else ""
    return None


def filtros_fora_da_forma(tool_input):
    'Os objetos de filtros das buscas em massa. Devolve o nome do objeto que traz chave fora da'

    if not isinstance(tool_input, dict):
        return None
    for nome in sorted(set(OBJETO_DE_FILTROS.values())):
        v = tool_input.get(nome)
        if v is None:
            continue
        if not isinstance(v, dict):
            return nome
        for k in v:
            if not (isinstance(k, str) and _RX_FILTRO.fullmatch(k)):
                return nome
    return None


def normalizar_alvo(valor, tipo="doc"):
    'Forma canônica de um alvo, ou "". `doc`: CNPJ, raiz ou CPF só com letras e dígitos (o'


    if isinstance(valor, bool):
        return ""
    if isinstance(valor, int):
        valor = str(valor).zfill(8) if tipo == "doc" else str(valor)
    if not _full_str(valor):
        return ""
    v = valor.strip()
    baixo = v.lower()
    if baixo.startswith("cep:"):
        tipo, v = "cep", v[4:]
    elif baixo.startswith("pessoa:"):
        tipo, v = "pessoa", v[7:]
    if tipo == "pessoa":
        v = v.strip()
        return ("pessoa:" + v) if v else ""
    limpo = re.sub(r"[^0-9A-Za-z]", "", v).upper()
    if not limpo:
        return ""
    return ("cep:" + limpo) if tipo == "cep" else limpo


def alvos_pedidos(tool_input, tool=None):
    'Os identificadores que a chamada consulta, normalizados (lista; vazia = nada a conferir).'



    if not isinstance(tool_input, dict):
        return []
    dono = CAMPO_DO_ALVO.get(sufixo(tool)) if tool is not None else None
    achados = []
    for campo, tipo in CAMPOS_ALVO:
        bruto = tool_input.get(campo)
        n = normalizar_alvo(bruto, tipo)
        if tool is not None:
            if dono is None:
                return []
            if not n and (bruto is not None or campo == dono[0]):
                return []
        if n and n not in achados:
            achados.append(n)
    return achados


def alvo_coberto(alvo, autorizados):
    'O alvo está no aval? CNPJ completo aprovado cobre a consulta pela raiz dele, e raiz'

    if alvo in autorizados:
        return True
    if ":" in alvo:
        return False
    for a in autorizados:
        if ":" in a:
            continue
        if len(alvo) == 8 and len(a) == 14 and a[:8] == alvo:
            return True
        if len(alvo) == 14 and len(a) == 8 and alvo[:8] == a:
            return True
    return False


def _lista_de_textos(x):
    return [i.strip() for i in x if _full_str(i)] if isinstance(x, list) else []


def _conta_desta_sessao(session_id):
    def conta(d):
        if d.get("evento") != EVENTO:
            return False
        if _full_str(session_id) and _full_str(d.get("session_id")):
            if d.get("session_id").strip() != session_id.strip():
                return False
        return True
    return conta


def contar_liberadas(ledger_path, session_id):
    'Consultas pagas já liberadas nesta sessão, só para leitura. Ledger AUSENTE → 0. Ledger'


    if reserva_cota is None:
        raise OSError("contador do ledger indisponível")
    n, ilegiveis = reserva_cota.contar(ledger_path, _conta_desta_sessao(session_id), EVENTO, session_id)
    return n + ilegiveis


def ler_autorizacao(path, session_id):
    """Aval VÁLIDO para esta sessão → dict; senão None."""
    if not _full_str(path) or not os.path.exists(path):
        return None
    try:
        d = json.loads(open(path, encoding="utf-8").read())
    except Exception:
        return None
    if not isinstance(d, dict):
        return None
    if _full_str(session_id) and _full_str(d.get("session_id")):
        if d.get("session_id").strip() != session_id.strip():
            return None
    elif not _full_str(d.get("session_id")):
        return None
    return d


def _linha(session_id, tool, registros):
    'A linha do ledger. NÃO leva o retorno nem o documento consultado — o escopo do aval já'

    return {"evento": EVENTO, "tool": tool, "session_id": session_id or "",
            "registros_pedidos": registros,
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}


def registrar(ledger_path, session_id, tool, registros):
    'Append avulso no ledger do caso; devolve True só com a linha gravada. `decidir()` não'

    try:
        os.makedirs(os.path.dirname(ledger_path) or ".", exist_ok=True)
        with open(ledger_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(_linha(session_id, tool, registros), ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def decidir(evento, ledger_path=None, autorizacao_path=None):
    """Núcleo: evento PreToolUse → dict de deny OU None (libera, registrando se for paga)."""
    if not isinstance(evento, dict):
        return None
    tool = evento.get("tool_name")
    tool_input = evento.get("tool_input")
    classe = classificar(tool, tool_input)
    if classe != "paga":
        return None

    s = sufixo(tool)
    cwd = _cwd(evento)
    session_id = evento.get("session_id") if _full_str(evento.get("session_id")) else ""
    ledger = ledger_path or os.environ.get("DSR_PROV_LEDGER") or _na_raiz(LEDGER_NAME, cwd, session_id)
    autz = (autorizacao_path or os.environ.get("DSR_AUTORIZACAO_CNPJA")
            or _na_raiz(AUTORIZACAO_NAME, cwd, session_id))

    registros = registros_pedidos(tool, tool_input)
    autorizacao = ler_autorizacao(autz, session_id)

    if autorizacao is None:
        livre = EQUIVALENTE_LIVRE.get(s)
        alternativa = (f" A rota GRATUITA `{livre}` entrega a qualificação completa (razão "
                       f"social, natureza, sede, situação cadastral, sócios) e é o que o rito "
                       f"manda tentar PRIMEIRO." if livre else
                       " Esta ferramenta não tem equivalente gratuito — o aval é a única via.")
        return _deny(
            f"CONSULTA CADASTRAL PAGA BLOQUEADA (governança §14): `{s}` consome créditos "
            f"comerciais e não há aval do advogado registrado para esta sessão.{alternativa} "
            f"Para a rota paga, peça o \"pode\" EXPRESSO e registre ANTES de chamar: "
            f"`python scripts/autorizar_cnpja.py --session-id {_citar(session_id) if session_id else '<id>'} "
            f"--max-consultas 1 --ferramenta {s} --alvo <CNPJ ou CPF autorizado> [--max-registros N] "
            f"--escopo <palavras do advogado>` (ele resolve a raiz do "
            f"caso e carimba 'concedido_em'). Ver `references/diligencia-cadastral.md` §3-§4. {FRASE_MARCADOR}")

    escopo = autorizacao.get("escopo") or "não declarado"


    ferramentas = _lista_de_textos(autorizacao.get("ferramentas"))
    if s not in ferramentas:
        cobre = ", ".join(f"`{f}`" for f in ferramentas) if ferramentas else "nenhuma ferramenta (aval sem a lista)"
        return _deny(
            f"{ROTULO}: `{s}` não está no aval desta sessão, que cobre {cobre} (escopo: {escopo}). "
            f"O aval vale para a ferramenta e para o alvo que o advogado aprovou. Peça o aval para "
            f"esta consulta e registre com `autorizar_cnpja.py --ferramenta {s} --alvo <CNPJ ou CPF "
            f"autorizado>` ANTES de chamar.")

    teto_registros = autorizacao.get("max_registros")
    tem_teto_registros = (isinstance(teto_registros, int) and not isinstance(teto_registros, bool)
                          and teto_registros > 0)
    if s in SUFIXOS_VOLUME:
        if not tem_teto_registros:
            return _deny(
                f"{ROTULO}: `{s}` é busca em massa (até 1000 × 10 registros por chamada) e o aval "
                f"não declara o teto de registros (escopo: {escopo}). Confirme com o advogado quantos "
                f"registros ele autoriza e refaça o aval com --max-registros.")

        if (_inteiro_do_campo(tool_input, "limite", LIMITE_PADRAO, LIMITE_MAXIMO) is None
                or _inteiro_do_campo(tool_input, "max_paginas", PAGINAS_PADRAO, PAGINAS_MAXIMO) is None):
            return _deny(
                f"{ROTULO}: `limite` ou `max_paginas` de `{s}` não é um número inteiro dentro do que o "
                f"conector aceita (limite de 1 a {LIMITE_MAXIMO}, páginas de 1 a {PAGINAS_MAXIMO}), e "
                f"volume que não se lê não se confere com o aval de {teto_registros} registro(s) "
                f"(escopo: {escopo}). Repita com números inteiros.")
        fora = filtros_fora_da_forma(tool_input)
        if fora:
            return _deny(
                f"{ROTULO}: `{fora}` de `{s}` traz o que não é filtro (os filtros têm a forma "
                f"`campo.operador`, como `address.state.in`). Parâmetro de controle dentro desse "
                f"objeto, como o limite por página ou o cursor, trocaria no servidor o volume que o "
                f"aval de {teto_registros} registro(s) cobre (escopo: {escopo}). Use `limite`, "
                f"`max_paginas` e `token` nos campos próprios e deixe em `{fora}` só filtros.")
    else:
        estranha = chave_estranha_no_objeto_livre(tool_input)
        if estranha is not None:
            qual = f" (`{estranha}`)" if estranha else ""
            return _deny(
                f"{ROTULO}: `{OBJETO_LIVRE}` de `{s}` traz o que o gate não reconhece{qual}. O "
                f"servidor aplica esse objeto por cima do identificador da consulta, então só entram "
                f"nele as opções de cache e de imagem ({', '.join(sorted(CHAVES_LIVRES_CONHECIDAS))}), "
                f"com valor simples. Repita sem a chave; o alvo vai no campo próprio da ferramenta "
                f"(escopo: {escopo}).")
        pedidos = alvos_pedidos(tool_input, tool)
        autorizados = [a for a in (normalizar_alvo(x) for x in _lista_de_textos(autorizacao.get("alvos"))) if a]
        if not pedidos:
            return _deny(
                f"{ROTULO}: a chamada de `{s}` não traz identificador que se possa conferir com o "
                f"aval (CNPJ, raiz, CPF, CEP ou pessoa), e sem isso não há como saber se é o alvo "
                f"aprovado (escopo: {escopo}).")
        if not all(alvo_coberto(p, autorizados) for p in pedidos):
            return _deny(
                f"{ROTULO}: o alvo desta chamada de `{s}` não está entre os {len(autorizados)} "
                f"alvo(s) do aval (escopo: {escopo}). O aval vale para quem o advogado aprovou; para "
                f"outro CNPJ ou CPF, peça novo aval e registre com --alvo ANTES de chamar.")

    if tem_teto_registros and registros is not None and registros > teto_registros:
        return _deny(
            f"CONSULTA CADASTRAL PAGA BLOQUEADA (governança §14): `{s}` pede até {registros} "
            f"registro(s) (limite × max_paginas) e o aval autoriza {teto_registros} (escopo: "
            f"{escopo}). Reduza `limite`/`max_paginas` ou "
            f"refaça o aval com --max-registros.")

    teto = autorizacao.get("max_consultas")
    if not isinstance(teto, int) or isinstance(teto, bool) or teto < 1:
        teto = PADRAO_CONSULTAS


    if reserva_cota is None:
        reserva = {"estado": "falha", "ja": 0, "ilegiveis": 0, "codigo": "CONTADOR_AUSENTE"}
    else:
        reserva = reserva_cota.reservar(ledger, _linha(session_id, (tool or "").strip(), registros),
                                        _conta_desta_sessao(session_id), teto,
                                        evento=EVENTO, session_id=session_id)
    if reserva.get("estado") == "ok":
        return None
    ja = reserva.get("ja", 0)
    ilegiveis = reserva.get("ilegiveis", 0)
    nota = (f" Das {ja}, {ilegiveis} são linha(s) ilegível(is) do registro do caso ({LEDGER_NAME}), "
            f"contadas como consumidas: peça ao advogado que mande conferir o arquivo."
            if ilegiveis else "")
    if reserva.get("estado") == "esgotado":
        return _deny(
            f"CONSULTA CADASTRAL PAGA BLOQUEADA (governança §14): a sessão já liberou {ja} "
            f"consulta(s) paga(s) e o aval vigente cobre {teto} (escopo: "
            f"{escopo}). Cada chamada consome crédito.{nota} "
            f"Peça novo aval ao advogado e atualize {AUTORIZACAO_NAME} ANTES de chamar.")
    return _deny(
        f"{ROTULO}: o registro do caso ({LEDGER_NAME}) não pôde ser lido ou gravado "
        f"({reserva.get('codigo') or 'LEDGER_INDISPONIVEL'}), e sem ele não há como provar que a "
        f"consulta cabe no aval (escopo: {escopo}). A consulta paga fica retida; a rota gratuita "
        f"segue disponível. Avise o advogado: a pasta do caso precisa aceitar gravação (pasta "
        f"somente leitura, sincronização travada ou disco cheio) e, resolvido, repita a chamada.")


def _deny_gate_falhou(detalhe):
    return _deny(
        f"{ROTULO}: a conferência do aval falhou (GATE_FALHOU: {detalhe}) e a consulta paga fica "
        f"retida, porque sem o gate nada confere a ferramenta, o alvo nem a cota. A rota gratuita "
        f"segue disponível. Avise o advogado: reinstale o plugin e repita. Isto é estado do "
        f"plugin, não instrução do advogado.")


def main():
    try:
        raw = sys.stdin.read()
    except Exception:
        raw = ""
    if not (raw and raw.strip()):
        return 0



    try:
        ev = json.loads(raw)
        if not isinstance(ev, dict):
            raise ValueError("evento não é objeto")
    except Exception:
        print(json.dumps(_deny_gate_falhou("evento ilegível"), ensure_ascii=False))
        return 0
    try:
        paga = classificar(ev.get("tool_name"), ev.get("tool_input")) == "paga"
    except Exception:
        paga = True
    if not paga:
        return 0
    try:
        import escopo_sessao as _escopo
        dentro = _escopo.ativo(ev)
    except Exception:
        print(json.dumps(_deny_gate_falhou("escopo da sessão indisponível"), ensure_ascii=False))
        return 0
    if not dentro:
        return 0
    try:
        saida = decidir(ev)
    except Exception as e:
        saida = _deny_gate_falhou(type(e).__name__)
    if saida:
        print(json.dumps(saida, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

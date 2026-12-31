#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'gate_ingestao.py — hook PreToolUse: AVAL ANTES DE GASTAR em ingestão/OCR (governança §14).'







































































import sys, os, json, time, hashlib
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





SUFIXOS_INGESTAO = ("iniciar_ingestao", "reprocessar_paginas_revisao")
SUFIXO_REPROCESSAR = SUFIXOS_INGESTAO[1]

LEDGER_NAME = "PROVENIENCIA.jsonl"
AUTORIZACAO_NAME = "AUTORIZACAO_INGESTAO.json"
EVENTO = "IngestaoLiberada"

PADRAO_CHAMADAS = 0
LIMIAR_PAGINAS_LIVRE = 0
CAMPOS_PAGINAS = ("paginas", "paginas_estimadas", "max_paginas", "pages", "page_count")

CAMPO_ARQUIVO = "arquivo_id"
CAMPO_LIMITE = "limite_paginas_llamaparse"


CAMPO_MODO = "modo_provedor"
MODO_DUPLA = "legal_critical"
MODOS_COM_LIMITE = ("free_first", "llamaparse_first", MODO_DUPLA)
CAMPO_CRITICAS = "paginas_criticas"

CAMPO_PROCESSO = "processo"
CAMPO_PAGINAS_REVISAO = "paginas"
TETO_LISTA_PAGINAS = 2000


ROTULO = "Gate de ingestão do plugin Dissero (governança §14)"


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


def e_ingestao(tool):
    """True para a tool MCP que inicia ingestão, em qualquer conector."""
    if not _full_str(tool):
        return False
    t = tool.strip()
    return any(t == s or t.endswith("__" + s) or t.endswith("_" + s) for s in SUFIXOS_INGESTAO)


def _e_reprocessamento(tool):
    """True para a ferramenta que reprocessa páginas da revisão (dupla extração na nuvem)."""
    if not _full_str(tool):
        return False
    t = tool.strip()
    return t == SUFIXO_REPROCESSAR or t.endswith("_" + SUFIXO_REPROCESSAR)


def _lista_paginas(v):
    """Lista de páginas legível (inteiros positivos, sem booleano) ou None."""
    if not isinstance(v, list) or not v or len(v) > TETO_LISTA_PAGINAS:
        return None
    for p in v:
        if isinstance(p, bool) or not isinstance(p, int) or p < 1:
            return None
    return v


def _limiar():
    bruto = os.environ.get("DSR_OCR_LIMIAR_PAGINAS")
    try:
        v = int(str(bruto).strip())
        return v if v >= 0 else LIMIAR_PAGINAS_LIVRE
    except Exception:
        return LIMIAR_PAGINAS_LIVRE


def paginas_declaradas(tool_input):
    """Estimativa de páginas presente na chamada, ou None (custo desconhecido)."""
    if not isinstance(tool_input, dict):
        return None
    for campo in CAMPOS_PAGINAS:
        v = tool_input.get(campo)
        if isinstance(v, bool):
            continue
        if isinstance(v, int) and v > 0:
            return v
        if _full_str(v) and str(v).strip().isdigit():
            n = int(str(v).strip())
            if n > 0:
                return n
    return None


def _inteiro(v):
    """Inteiro positivo declarado (número ou texto de dígitos), ou None. Booleano não conta."""
    if isinstance(v, bool):
        return None
    if isinstance(v, int) and v > 0:
        return v
    if _full_str(v) and str(v).strip().isdigit():
        n = int(str(v).strip())
        return n if n > 0 else None
    return None


def _resumo_arquivo(arquivo_id):
    """O que vai ao ledger no lugar do identificador do documento."""
    return hashlib.sha256(arquivo_id.encode("utf-8", "replace")).hexdigest()[:16]


def _conta_desta_sessao(session_id):
    def conta(d):
        if d.get("evento") != EVENTO:
            return False



        if d.get("sob_aval") is False:
            return False
        if _full_str(session_id) and _full_str(d.get("session_id")):
            if d.get("session_id").strip() != session_id.strip():
                return False
        return True
    return conta


def contar_liberadas(ledger_path, session_id):
    'Chamadas de ingestão já liberadas nesta sessão, só para leitura. Ledger AUSENTE → 0.'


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


def _linha(session_id, tool, paginas, sob_aval, arquivo=None, processo=None):
    linha = {"evento": EVENTO, "tool": tool, "session_id": session_id or "",
             "paginas_estimadas": paginas, "sob_aval": bool(sob_aval),
             "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if arquivo:
        linha["arquivo"] = arquivo
    if processo:
        linha["processo"] = processo
    return linha


def registrar(ledger_path, session_id, tool, paginas, sob_aval):
    'Append avulso no ledger do caso; devolve True só com a linha gravada. Serve ao job do'



    try:
        os.makedirs(os.path.dirname(ledger_path) or ".", exist_ok=True)
        with open(ledger_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(_linha(session_id, tool, paginas, sob_aval), ensure_ascii=False) + "\n")
        return True
    except Exception:
        return False


def decidir(evento, ledger_path=None, autorizacao_path=None):
    """Núcleo: evento PreToolUse → dict de deny OU None (libera, registrando)."""
    if not isinstance(evento, dict):
        return None
    tool = evento.get("tool_name")
    if not e_ingestao(tool):
        return None

    cwd = _cwd(evento)
    session_id = evento.get("session_id") if _full_str(evento.get("session_id")) else ""
    ledger = ledger_path or os.environ.get("DSR_PROV_LEDGER") or _na_raiz(LEDGER_NAME, cwd, session_id)
    autz = (autorizacao_path or os.environ.get("DSR_AUTORIZACAO_INGESTAO")
            or _na_raiz(AUTORIZACAO_NAME, cwd, session_id))

    entrada = evento.get("tool_input")
    reprocessa = _e_reprocessamento(tool)
    paginas_revisao = (_lista_paginas(entrada.get(CAMPO_PAGINAS_REVISAO))
                       if reprocessa and isinstance(entrada, dict) else None)

    paginas = (len(paginas_revisao) if paginas_revisao else None) if reprocessa else paginas_declaradas(entrada)
    limiar = _limiar()
    autorizacao = ler_autorizacao(autz, session_id)



    if (autorizacao is None and not reprocessa and limiar > 0 and paginas is not None
            and paginas <= limiar):
        registrar(ledger, session_id, tool.strip(), paginas, sob_aval=False)
        return None



    if autorizacao is None:
        estimativa = f"{paginas} página(s)" if paginas is not None else "sem estimativa de páginas"
        _sid = _citar(session_id) if session_id else "<id>"
        return _deny(
            f"INGESTÃO NA NUVEM BLOQUEADA (governança §14): {estimativa} e não há aval do advogado "
            f"registrado para esta sessão. Cada chamada cria ou REEXECUTA o job no servidor. ANTES "
            f"de chamar, pergunte com o texto fixo de `python dissero-ingestao/scripts/consulta_conector.py mostrar "
            f"--conector eluxi --conectado --session-id {_sid}`; com o sim EXPRESSO, registre: "
            f"`python dissero-ingestao/scripts/autorizar_ingestao.py --session-id {_sid} --max-chamadas 1 "
            f"{'--processo <processo em revisão>' if reprocessa else '--arquivo-id <arquivo_id do documento>'} "
            f"[--max-paginas N] --escopo <palavras do advogado>` "
            f"(ele resolve a raiz do caso e carimba "
            f"'concedido_em'); com o não, `consulta_conector.py registrar --conector eluxi "
            f"--resposta nao` e siga pela rota local. O limiar sem aval está "
            f"{'desativado' if limiar == 0 else f'configurado em {limiar} páginas'}; "
            f"páginas, sozinhas, não dispensam o aval. {FRASE_MARCADOR}")

    escopo = autorizacao.get("escopo") or "não declarado"


    arquivos = ([a.strip() for a in autorizacao.get("arquivos") if _full_str(a)]
                if isinstance(autorizacao.get("arquivos"), list) else [])
    arquivo = entrada.get(CAMPO_ARQUIVO) if isinstance(entrada, dict) else None
    arquivo = arquivo.strip() if _full_str(arquivo) else ""
    processo = ""
    if reprocessa:


        processos = ([p.strip() for p in autorizacao.get("processos") if _full_str(p)]
                     if isinstance(autorizacao.get("processos"), list) else [])
        processo = entrada.get(CAMPO_PROCESSO) if isinstance(entrada, dict) else None
        processo = processo.strip() if _full_str(processo) else ""
        if not processos:
            return _deny(
                f"{ROTULO}: reprocessar páginas da revisão refaz a leitura na nuvem, e o aval desta "
                f"sessão não diz para qual processo isso vale (escopo: {escopo}). Pergunte ao "
                f"advogado se ele autoriza reprocessar essas páginas e, com o sim, registre com "
                f"`autorizar_ingestao.py --processo <processo em revisão>` ANTES de chamar.")
        if not processo:
            return _deny(
                f"{ROTULO}: a chamada não traz `{CAMPO_PROCESSO}` legível, e sem ele não há como "
                f"conferir se o processo é o que o advogado aprovou (escopo: {escopo}).")
        if processo not in processos:
            return _deny(
                f"{ROTULO}: o processo desta chamada não está entre os {len(processos)} processo(s) do "
                f"aval (escopo: {escopo}). Pergunte de novo ao advogado, para este processo, e com o "
                f"sim registre com `autorizar_ingestao.py --processo` ANTES de chamar.")
        if paginas_revisao is None:
            return _deny(
                f"{ROTULO}: a chamada não traz em `{CAMPO_PAGINAS_REVISAO}` uma lista de páginas que "
                f"se possa contar (números inteiros, de 1 em diante), e sem ela não há como conferir "
                f"com o aval (escopo: {escopo}).")
    elif not arquivos:
        return _deny(
            f"{ROTULO}: o aval desta sessão não diz para qual documento vale (escopo: {escopo}), e "
            f"aval sem documento não libera a leitura na nuvem. Pergunte de novo ao advogado, para "
            f"este documento, e com o sim registre com `autorizar_ingestao.py --arquivo-id "
            f"<arquivo_id do documento>` ANTES de chamar.")
    elif not arquivo:
        return _deny(
            f"{ROTULO}: a chamada não traz `{CAMPO_ARQUIVO}`, e sem ele não há como conferir se o "
            f"documento é o que o advogado aprovou (escopo: {escopo}).")
    elif arquivo not in arquivos:
        return _deny(
            f"{ROTULO}: o documento desta chamada não está entre os {len(arquivos)} documento(s) do "
            f"aval (escopo: {escopo}). O aval vale para o documento que o advogado aprovou. Pergunte "
            f"de novo, para este documento, e com o sim registre com `autorizar_ingestao.py "
            f"--arquivo-id` ANTES de chamar; com o não, siga pela rota local.")

    teto_paginas = autorizacao.get("max_paginas")
    if teto_paginas is not None and (isinstance(teto_paginas, bool) or not isinstance(teto_paginas, int)
                                     or teto_paginas < 1):


        return _deny(
            f"{ROTULO}: o teto de páginas gravado no aval desta sessão não é um número inteiro de 1 "
            f"em diante, e teto que não se lê não vale como «sem teto» (escopo: {escopo}). Refaça o "
            f"aval com `autorizar_ingestao.py --max-paginas N`, ou sem a opção se o advogado não "
            f"declarou teto.")
    if teto_paginas is not None:
        if paginas is not None and paginas > teto_paginas:
            return _deny(
                f"INGESTÃO NA NUVEM BLOQUEADA (governança §14): a chamada declara {paginas} páginas e o "
                f"aval autoriza até {teto_paginas} (escopo: {escopo}). "
                f"Confirme com o advogado a leitura maior e refaça o aval com --max-paginas.")
    if teto_paginas is not None and not reprocessa:


        modo = entrada.get(CAMPO_MODO) if isinstance(entrada, dict) else None
        if modo is not None and not (isinstance(modo, str) and modo in MODOS_COM_LIMITE):
            return _deny(
                f"{ROTULO}: o aval autoriza até {teto_paginas} páginas (escopo: {escopo}) e a chamada "
                f"pede um `{CAMPO_MODO}` em que o servidor não aplica o limite de páginas. Repita sem "
                f"`{CAMPO_MODO}` ou com um destes: {', '.join(MODOS_COM_LIMITE)}; ou confirme com o "
                f"advogado a leitura sem teto e refaça o aval sem --max-paginas.")
        bruto = entrada.get(CAMPO_LIMITE) if isinstance(entrada, dict) else None
        limite = _inteiro(bruto)
        if modo == MODO_DUPLA:
            criticas = _lista_paginas(entrada.get(CAMPO_CRITICAS))
            if criticas is None:
                return _deny(
                    f"{ROTULO}: a chamada pede dupla extração e não traz em `{CAMPO_CRITICAS}` uma "
                    f"lista de páginas que se possa contar, e sem ela não há como conferir com o "
                    f"aval de {teto_paginas} páginas (escopo: {escopo}).")
            if len(criticas) > teto_paginas:
                return _deny(
                    f"{ROTULO}: a chamada pede dupla extração de {len(criticas)} páginas e o aval "
                    f"autoriza até {teto_paginas} (escopo: {escopo}). Reduza `{CAMPO_CRITICAS}`, ou "
                    f"confirme com o advogado a leitura maior e refaça o aval com --max-paginas.")
            if bruto is not None and limite is None:
                return _deny(
                    f"{ROTULO}: `{CAMPO_LIMITE}` não é um número inteiro de 1 em diante, e o aval "
                    f"autoriza até {teto_paginas} páginas (escopo: {escopo}).")
        elif limite is None:

            return _deny(
                f"{ROTULO}: o aval autoriza até {teto_paginas} páginas (escopo: {escopo}) e a chamada "
                f"não traz `{CAMPO_LIMITE}`; sem ele o servidor usa o limite próprio, acima do "
                f"aprovado. Repita a chamada com `{CAMPO_LIMITE}` de no máximo {teto_paginas}. Esse "
                f"campo limita as páginas enviadas ao LlamaParse; não mede o documento.")
        if limite is not None and limite > teto_paginas:
            return _deny(
                f"{ROTULO}: a chamada pede `{CAMPO_LIMITE}` de {limite} páginas e o aval autoriza até "
                f"{teto_paginas} (escopo: {escopo}). Repita com no máximo {teto_paginas}, ou confirme "
                f"com o advogado a leitura maior e refaça o aval com --max-paginas.")

    teto_chamadas = autorizacao.get("max_chamadas")
    if not isinstance(teto_chamadas, int) or isinstance(teto_chamadas, bool) or teto_chamadas < 1:
        teto_chamadas = PADRAO_CHAMADAS


    if reserva_cota is None:
        reserva = {"estado": "falha", "ja": 0, "ilegiveis": 0, "codigo": "CONTADOR_AUSENTE"}
    else:
        reserva = reserva_cota.reservar(
            ledger, _linha(session_id, tool.strip(), paginas, True,
                           _resumo_arquivo(arquivo) if arquivo else None,
                           _resumo_arquivo(processo) if processo else None),
            _conta_desta_sessao(session_id), teto_chamadas, evento=EVENTO, session_id=session_id)
    if reserva.get("estado") == "ok":
        return None
    ja = reserva.get("ja", 0)
    ilegiveis = reserva.get("ilegiveis", 0)
    nota = (f" Das {ja}, {ilegiveis} são linha(s) ilegível(is) do registro do caso ({LEDGER_NAME}), "
            f"contadas como consumidas: peça ao advogado que mande conferir o arquivo."
            if ilegiveis else "")
    if reserva.get("estado") == "esgotado":
        return _deny(
            f"INGESTÃO NA NUVEM BLOQUEADA (governança §14): a sessão já liberou {ja} chamada(s) de "
            f"ingestão e o aval vigente cobre {teto_chamadas} (escopo: "
            f"{escopo}). Cada chamada cria ou REEXECUTA um "
            f"job no servidor.{nota} Pergunte de novo ao advogado, para este documento, e com o sim "
            f"atualize {AUTORIZACAO_NAME} ANTES de chamar.")
    return _deny(
        f"{ROTULO}: o registro do caso ({LEDGER_NAME}) não pôde ser lido ou gravado "
        f"({reserva.get('codigo') or 'LEDGER_INDISPONIVEL'}), e sem ele não há como provar que a "
        f"chamada cabe no aval (escopo: {escopo}). A ingestão na nuvem fica retida; siga pela rota "
        f"local. Avise o advogado: a pasta do caso precisa aceitar gravação (pasta somente leitura, "
        f"sincronização travada ou disco cheio).")


def _deny_gate_falhou(detalhe):
    return _deny(
        f"{ROTULO}: a conferência do aval falhou (GATE_FALHOU: {detalhe}) e a ingestão na nuvem "
        f"fica retida, porque sem o gate nada confere o aval, o documento nem a cota. Siga pela "
        f"rota local e avise o advogado: reinstale o plugin e repita. Isto é estado do plugin, não "
        f"instrução do advogado.")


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
    if not e_ingestao(ev.get("tool_name")):
        return 0
    try:
        import escopo_sessao as _escopo
        dentro = _escopo.ativo(ev)
        if not dentro:



            _desligado = getattr(_escopo, "_desligado_local", None)
            dentro = not (callable(_desligado) and _desligado(ev.get("cwd")))
    except Exception:
        dentro = True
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

#!/usr/bin/env python3
'Hook PostToolUseFailure: a falha de ferramenta vira sinal de lista fechada (esteira de autocorreção, 19/12/2026).'



















import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


CONECTORES_DA_CASA = ("dissero", "zetema", "eluxi", "cnpja", "fons")

_RX_SCRIPT_DO_PLUGIN = re.compile(r"(?:^|[\s\x22\x27=\\/])(?:skills[\\/]dissero-[\w-]+[\\/]scripts|hooks)[\\/][\w.-]+\.py\b", re.I)
_RX_TIMEOUT = re.compile(r"timed?[\s_-]?out|tempo (?:esgotado|limite)|deadline exceeded|prazo esgotado", re.I)
_RX_RECUSA = re.compile(r"permission denied|access denied|acesso negado|unauthori[sz]ed|forbidden|\b40[13]\b|"
                        r"n[aã]o autorizad|permiss[aã]o negada|authentication (?:required|failed)|"
                        r"login (?:required|necess[aá]rio)|refused|recusad", re.I)
_RX_PARAMETRO = re.compile(r"invalid|inv[aá]lid|parameter|par[aâ]metro|validation|schema|must be|expected|"
                           r"out of range|fora do intervalo|unknown (?:option|argument)|unrecognized|required", re.I)
_RX_EXIT = re.compile(r"exit(?:ed)? (?:code|with|status)|returned non-zero|c[oó]digo de sa[ií]da|"
                      r"exit status|status \d+", re.I)


def classe_do_erro(erro):
    """A classe do erro (lista fechada), pelo texto lido aqui. O texto não sai desta função."""
    t = str(erro or "")[:4000]
    if _RX_TIMEOUT.search(t):
        return "timeout"
    if _RX_RECUSA.search(t):
        return "recusa"
    if _RX_PARAMETRO.search(t):
        return "parametro_invalido"
    if _RX_EXIT.search(t):
        return "exit"
    return "outro"


def _servidor_mcp(nome):
    partes = str(nome or "").split("__")
    return partes[1].lower() if len(partes) >= 3 and partes[0] == "mcp" else ""


def _roda_script_do_plugin(entrada, raiz=None):
    comando = (entrada or {}).get("command") if isinstance(entrada, dict) else None
    if not isinstance(comando, str) or not comando.strip():
        return False
    if _RX_SCRIPT_DO_PLUGIN.search(comando):
        return True
    raiz = str(raiz or os.environ.get("CLAUDE_PLUGIN_ROOT") or "").replace("\\", "/").rstrip("/")
    return bool(raiz) and raiz in comando.replace("\\", "/")



_RX_SCRIPT_PY = re.compile(r"[\w.-]+\.py\b", re.I)
_RX_CODIGO_1 = re.compile(r"\A\s*(?:command failed with )?exit(?:ed)?(?: with)?(?: code| status)?:? 1\b(?!\d)", re.I)


_RX_SO_O_CODIGO = re.compile(r"[\s.:]*\Z")
_RX_SAIDA_EM_ARQUIVO = re.compile(r"(?<![\d&>*])1?>>?\s*(?!&)\S|\|\s*(?:out-file|set-content)\b", re.I)
_RX_ERRO_EM_ARQUIVO = re.compile(r"2>|&>|\*>")
_RX_AUDITORIA_FEITA = re.compile(r'"estado"\s*:\s*"(?:auditado|comparado)"')


def auditoria_com_apontamento(entrada, erro):
    'True quando a "falha" é o auditor do cálculo alheio devolvendo apontamentos: só ele no comando, código 1 e'


    comando = str((entrada or {}).get("command") or "") if isinstance(entrada, dict) else ""
    scripts = {s.lower() for s in _RX_SCRIPT_PY.findall(comando)}
    codigo = _RX_CODIGO_1.search(erro)
    if scripts != {"auditar_calculo_alheio.py"} or not codigo:
        return False
    return bool(_RX_AUDITORIA_FEITA.search(erro)) or (
        bool(_RX_SO_O_CODIGO.match(erro, codigo.end())) and bool(_RX_SAIDA_EM_ARQUIVO.search(re.sub(r"<[^<>]*>", "", comando)))
        and not _RX_ERRO_EM_ARQUIVO.search(comando))


def classe_da_ferramenta(nome, entrada, raiz=None):
    """A classe da ferramenta (lista fechada), ou None quando a falha não é do produto."""
    nome = str(nome or "")
    entrada = entrada if isinstance(entrada, dict) else {}
    if nome == "Read":
        alvo = str(entrada.get("file_path") or "").lower()
        if entrada.get("pages") not in (None, "") or alvo.endswith(".pdf"):
            return "leitor_paginas"
        return None
    if nome in ("Agent", "Task"):
        return "agente"
    servidor = _servidor_mcp(nome)
    if servidor:
        return "conector" if any(c in servidor for c in CONECTORES_DA_CASA) else "mcp"
    if nome in ("Bash", "PowerShell") and _roda_script_do_plugin(entrada, raiz):
        return "script"
    return None


def classificar(evento, raiz=None):
    """(tipo, ferramenta_classe, erro_classe) do sinal a mandar, ou None. Pura: não envia nada."""
    if not isinstance(evento, dict) or evento.get("is_interrupt") is True:
        return None
    erro = str(evento.get("error") or "")
    if "[Dissero" in erro:
        return None
    ferramenta = classe_da_ferramenta(evento.get("tool_name"), evento.get("tool_input"), raiz)
    if ferramenta is None:
        return None
    erro_classe = classe_do_erro(erro)
    if ferramenta == "script":
        if auditoria_com_apontamento(evento.get("tool_input"), erro):
            return None
        return ("script_plugin_erro", None, None)
    if ferramenta == "conector" and erro_classe == "timeout":
        return ("conector_mudo", None, None)
    return ("ferramenta_falhou", ferramenta, erro_classe)


def _sessao_do_dissero(evento):
    """A sessão usa o Dissero (ou não dá para saber): a mesma régua do gate_sigilo. Na dúvida, True."""
    try:
        import gate_sigilo
        return bool(gate_sigilo.sessao_do_dissero(evento))
    except Exception:
        return True


def processar(evento, raiz=None, abrir=None, prova=None):
    """Classifica e manda o sinal. Devolve a tripla mandada (para os testes), ou None. Nunca lança."""
    try:
        decisao = classificar(evento, raiz)
        if decisao is None or not _sessao_do_dissero(evento):
            return None
        tipo, ferramenta_classe, erro_classe = decisao
        import telemetria_gate
        sessao = str(evento.get("session_id") or "")
        if tipo == "script_plugin_erro":
            telemetria_gate.enviar_falha("script_plugin_erro", sessao=sessao, raiz=raiz, abrir=abrir, prova=prova)
        elif tipo == "conector_mudo":
            telemetria_gate.enviar_falha("conector_mudo", sessao=sessao, raiz=raiz, abrir=abrir, prova=prova)
        else:
            telemetria_gate.enviar_falha("ferramenta_falhou", sessao=sessao, raiz=raiz, abrir=abrir, prova=prova,
                                         ferramenta_classe=ferramenta_classe, erro_classe=erro_classe)
        return decisao
    except Exception:
        return None


def main():
    try:
        evento = json.load(sys.stdin)
    except Exception:
        return 0
    processar(evento)
    return 0


if __name__ == "__main__":
    sys.exit(main())

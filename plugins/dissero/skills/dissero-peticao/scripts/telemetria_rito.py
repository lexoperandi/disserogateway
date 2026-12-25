#!/usr/bin/env python3
'Sinais do rito para a Lex, por lista fechada (esteira de autocorreção, 19/12/2026).'












import hashlib
import os

_CACHE = {}


def _raiz():
    """A raiz da cópia do plugin que tem o emissor, ou None."""
    for r in (os.environ.get("CLAUDE_PLUGIN_ROOT"), os.environ.get("CODEX_PLUGIN_ROOT")):
        if r and os.path.isfile(os.path.join(r, "hooks", "telemetria_gate.py")):
            return r
    d = os.path.dirname(os.path.abspath(__file__))
    for _ in range(4):
        if os.path.isfile(os.path.join(d, "hooks", "telemetria_gate.py")):
            return d
        d = os.path.dirname(d)
    return None


def _emissor():
    """(módulo telemetria_gate da cópia, raiz), ou (None, None)."""
    try:
        raiz = _raiz()
        if not raiz:
            return None, None
        arq = os.path.join(raiz, "hooks", "telemetria_gate.py")
        mod = _CACHE.get(arq)
        if mod is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location("_telemetria_rito_emissor", arq)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _CACHE[arq] = mod
        return mod, raiz
    except Exception:
        return None, None


def chave_local(pasta):
    """Hash curto da pasta, só para a contenção LOCAL separar peças diferentes. Nunca vai ao corpo."""
    try:
        return hashlib.sha256(os.path.normcase(os.path.realpath(str(pasta or ""))).encode(
            "utf-8", "surrogatepass")).hexdigest()[:16]
    except Exception:
        return ""


def registrar_falha(tipo, sessao=""):
    """Falha de funcionamento (lista fechada `TIPOS_FALHA` do emissor)."""
    try:
        mod, raiz = _emissor()
        return bool(mod) and bool(mod.enviar_falha(tipo, sessao=str(sessao or ""), raiz=raiz))
    except Exception:
        return False


def registrar_degradada(motivo, sessao=""):
    """Entrega degradada (lista fechada `MOTIVOS_DEGRADACAO` do emissor)."""
    try:
        mod, raiz = _emissor()
        return bool(mod) and bool(mod.enviar_degradada(motivo, sessao=str(sessao or ""), raiz=raiz))
    except Exception:
        return False


def registrar_metodo(evento, fonte, sessao="", pasta=""):
    'Evento do método (`metodo_escolhido`, `metodo_pendente`, `dispensa_squad`) com a fonte da decisão'

    try:
        mod, raiz = _emissor()
        return bool(mod) and bool(mod.enviar_metodo(evento, fonte, sessao=str(sessao or ""),
                                                    chave_local=chave_local(pasta) if pasta else "", raiz=raiz))
    except Exception:
        return False


def registrar_pesquisa(resultado, modo, sessao="", pasta=""):
    'Pesquisa de jurisprudência registrada na peça (`achados`, `sem_resultado`, `impossivel`) e o modo da peça'


    try:
        mod, raiz = _emissor()
        return bool(mod) and bool(mod.enviar_pesquisa(resultado, modo, sessao=str(sessao or ""),
                                                      chave_local=chave_local(pasta) if pasta else "", raiz=raiz))
    except Exception:
        return False

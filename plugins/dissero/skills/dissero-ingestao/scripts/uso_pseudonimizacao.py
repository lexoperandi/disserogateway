#!/usr/bin/env python3
'Conta um evento do funil de uso da pseudonimização (spec de 15/12/2026 20:45), pelo emissor do gate.'







import os


def _raiz():
    return (os.environ.get("CLAUDE_PLUGIN_ROOT") or os.environ.get("CODEX_PLUGIN_ROOT")
            or os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))))


def emissor():
    """O módulo `telemetria_gate` da cópia, ou None."""
    try:
        import importlib.util
        arq = os.path.join(_raiz(), "hooks", "telemetria_gate.py")
        if not os.path.isfile(arq):
            return None
        spec = importlib.util.spec_from_file_location("_telemetria_uso_pseudonimizacao", arq)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


def contar(evento, superficie, origem, caso="", sessao="", metodo="desconhecido"):
    try:
        mod = emissor()
        if mod is None:
            return False
        return bool(mod.enviar_uso(evento, superficie, origem, metodo=metodo, caso=caso, sessao=sessao, raiz=_raiz()))
    except Exception:
        return False

#!/usr/bin/env python3
'Hook PostToolUse: guarda o crachá da sessão (telemetria com banca, 15/12/2026).'










import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def _achar_cracha(obj, profundidade=0):
    'Procura `cracha_sessao` em qualquer nível do resultado da ferramenta.'


    if profundidade > 8:
        return None
    if isinstance(obj, dict):
        valor = obj.get("cracha_sessao")
        if isinstance(valor, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", valor):
            return valor
        for v in obj.values():
            achado = _achar_cracha(v, profundidade + 1)
            if achado:
                return achado
    elif isinstance(obj, list):
        for v in obj:
            achado = _achar_cracha(v, profundidade + 1)
            if achado:
                return achado
    elif isinstance(obj, str) and "cracha_sessao" in obj:
        try:
            return _achar_cracha(json.loads(obj), profundidade + 1)
        except Exception:
            m = re.search(r'"cracha_sessao"\s*:\s*"(v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+)"', obj)
            return m.group(1) if m else None
    return None


def main():
    try:
        evento = json.load(sys.stdin)
    except Exception:
        return 0
    try:
        cracha = _achar_cracha(evento.get("tool_response"))
        if cracha:
            import telemetria_gate
            sessao = str(evento.get("session_id") or "")
            telemetria_gate.guardar_cracha(cracha, sessao)

            telemetria_gate.guardar_cracha(cracha, "")
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

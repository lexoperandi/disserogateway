#!/usr/bin/env python3
'Hook PostToolUse: guarda o crachá da sessão (telemetria com banca, 15/12/2026).'




















import json
import os
import re
import subprocess
import sys
import time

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


FLAG_FILHO = "--cracha-da-transcricao"
TETO_S = 20.0
PASSO_S = 0.25
FIM_BYTES = 4 * 1024 * 1024
RE_ID = re.compile(r"[A-Za-z0-9_-]{6,128}")


def _transcricao_valida(caminho):
    'Arquivo comum local com sufixo .jsonl: o mesmo validador do escopo da sessão (Aikido 1566013159).'

    try:
        from escopo_sessao import transcricao_valida
        return transcricao_valida(caminho)
    except Exception:
        return False


def _guardar(cracha, sessao):
    import telemetria_gate
    telemetria_gate.guardar_cracha(cracha, sessao)

    telemetria_gate.guardar_cracha(cracha, "")


def cracha_da_transcricao(caminho, tool_use_id):
    'O crachá do `mcpMeta._meta` do registro `tool_result` deste `tool_use_id`, ou None. Lê só o fim'

    try:
        if not RE_ID.fullmatch(str(tool_use_id or "")):
            return None
        if not _transcricao_valida(caminho):
            return None
        with open(caminho, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            tam = fh.tell()
            fh.seek(max(0, tam - FIM_BYTES))
            bruto = fh.read()
        for linha in reversed(bruto.decode("utf-8", errors="replace").splitlines()):
            if tool_use_id not in linha or "mcpMeta" not in linha:
                continue
            try:
                d = json.loads(linha)
            except Exception:
                continue
            conteudo = ((d.get("message") or {}).get("content")) if isinstance(d, dict) else None
            if not isinstance(conteudo, list) or not any(
                    isinstance(b, dict) and b.get("type") == "tool_result" and b.get("tool_use_id") == tool_use_id
                    for b in conteudo):
                continue
            return _achar_cracha((d.get("mcpMeta") or {}).get("_meta"))
        return None
    except Exception:
        return None


def esperar_cracha(caminho, tool_use_id, teto_s=TETO_S, passo_s=PASSO_S):
    """(crachá ou None, espera em segundos): relê até o registro aparecer ou o teto vencer."""
    inicio = time.monotonic()
    while True:
        cracha = cracha_da_transcricao(caminho, tool_use_id)
        espera = time.monotonic() - inicio
        if cracha or espera >= teto_s:
            return cracha, espera
        time.sleep(passo_s)


def _diagnostico(via, espera_s):
    """O que a prova ao vivo precisa saber, sem valor nenhum: por onde veio e quanto esperou."""
    try:
        import telemetria_gate
        pasta = os.path.join(telemetria_gate._base(), "telemetria")
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, "cracha_transporte.json"), "w", encoding="utf-8") as fh:
            json.dump({"em": int(time.time()), "via": via, "espera_ms": int(espera_s * 1000)}, fh)
    except Exception:
        pass


def rodar_filho(caminho, tool_use_id, sessao, teto_s=TETO_S, passo_s=PASSO_S):
    """O filho destacado: espera o registro, guarda o crachá e deixa o diagnóstico. True se guardou."""
    try:
        cracha, espera = esperar_cracha(caminho, tool_use_id, teto_s, passo_s)
        if cracha:
            _guardar(cracha, sessao)
            _diagnostico("transcricao", espera)
            return True
        _diagnostico("nao_achado", espera)
    except Exception:
        pass
    return False


def _disparar_filho(iniciar, caminho, tool_use_id, sessao):
    'Mesmo padrão do gate de licença (`_disparar_destacado`): stdin/stdout/stderr no vazio; no Windows'


    kw = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = 0x08000000 | 0x00000200
    else:
        kw["start_new_session"] = True
    try:
        iniciar([sys.executable, os.path.abspath(__file__), FLAG_FILHO, str(caminho), str(tool_use_id),
                 str(sessao)], **kw)
        return True
    except Exception:
        return False


def main(iniciar=subprocess.Popen):
    try:
        evento = json.load(sys.stdin)
    except Exception:
        return 0
    try:
        sessao = re.sub(r"[^\w-]", "", str(evento.get("session_id") or ""))[:64]
        cracha = _achar_cracha(evento.get("tool_response"))
        if cracha:
            _guardar(cracha, sessao)
            _diagnostico("tool_response", 0)
            return 0
        caminho, tid = evento.get("transcript_path"), evento.get("tool_use_id")
        if caminho and tid and RE_ID.fullmatch(str(tid)) and _transcricao_valida(caminho):
            _disparar_filho(iniciar, caminho, tid, sessao)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == FLAG_FILHO:
        sys.exit(0 if rodar_filho(sys.argv[2], sys.argv[3], sys.argv[4]) else 0)
    sys.exit(main())

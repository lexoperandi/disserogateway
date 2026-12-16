#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'superficie.py — onde a sessão roda, para dizer ao advogado só o que a pseudonimização pode cumprir (15/12/2026).'


















import os
import re

CLASSES = ("local_pasta", "local_sem_pasta", "nuvem", "desconhecida")
PROMETE_ANTES_DA_LEITURA = frozenset(("local_pasta",))





_SANDBOX = re.compile(r"^/mnt/(?:user-data|skills)(?:/|$)|^/sessions/[^/]+(?:/|$)", re.I)
_UPLOADS = re.compile(r"(?:^|/)\.claude/uploads(?:/|$)", re.I)


def _norm(p):
    return str(p or "").strip().replace("\\", "/")


def _temporaria(p):
    n = _norm(p).lower()
    if not n:
        return False
    for t in (os.environ.get("TMPDIR"), os.environ.get("TEMP"), os.environ.get("TMP"), "/tmp", "/var/tmp",
              "/private/tmp", "/private/var/folders"):
        t = _norm(t).lower().rstrip("/")
        if t and (n == t or n.startswith(t + "/")):
            return True
    return False


def em_uploads(caminho):
    """O caminho é da pasta de envios (o arquivo já subiu)?"""
    return bool(_UPLOADS.search(_norm(caminho)))


def pasta_real(caminho):
    'Pasta do computador onde a pseudonimização pode vir antes da leitura: nem envios, nem montagem da VM da'



    n = _norm(caminho)
    if not n or em_uploads(n) or _SANDBOX.search(n):
        return False
    return bool(re.match(r"^(?:/|[A-Za-z]:/|//)", n))


def chave_do_caso(raiz):
    'A chave da escolha de um caso: sha256 (16 hexadecimais) do caminho real da raiz REGISTRADA. O gate e o script'

    import hashlib
    try:
        r = os.path.normcase(os.path.realpath(str(raiz)))
    except (OSError, ValueError):
        return None
    return hashlib.sha256(r.encode("utf-8", "surrogatepass")).hexdigest()[:16] if r else None


def remota(env=None):
    """A mesma regra de `caso_raiz.superficie_remota`: `CLAUDE_CODE_REMOTE` verdadeiro ou entrada `remote*`."""
    env = os.environ if env is None else env
    try:
        remoto = str(env.get("CLAUDE_CODE_REMOTE") or "").strip().lower() in ("true", "1")
        entrada = str(env.get("CLAUDE_CODE_ENTRYPOINT") or "").strip().lower()
    except Exception:
        return False
    return remoto or entrada.startswith("remote")


def classificar(sinais):
    "A classe da superfície para um documento. `sinais`: {'remota': bool, 'efemero': bool, 'documento': caminho,"

    try:
        s = sinais if isinstance(sinais, dict) else {}
        doc, raiz, cwd = _norm(s.get("documento")), _norm(s.get("raiz_caso")), _norm(s.get("cwd"))
        if s.get("remota") or any(_SANDBOX.search(x) for x in (doc, raiz, cwd) if x):
            return "nuvem"
        if s.get("remota") is None and not doc and not raiz:
            return "desconhecida"
        if doc and em_uploads(doc):
            return "local_sem_pasta"
        if s.get("efemero"):

            return "desconhecida"
        alvo = doc or raiz
        if alvo and not re.match(r"^(?:/|[A-Za-z]:/|//)", alvo):
            return "desconhecida"
        if alvo and pasta_real(alvo):
            return "local_pasta"
        return "local_sem_pasta"
    except Exception:
        return "desconhecida"


def da_sessao(documento=None, raiz_caso=None, env=None, cwd=None):
    """Classifica pelos sinais do processo atual (e a pasta de trabalho do evento, quando o hook a tem)."""
    efemero = False
    try:
        import caso_raiz
        efemero = bool(caso_raiz.ambiente().get("efemero"))
    except Exception:
        efemero = False
    return classificar({"remota": remota(env), "efemero": efemero, "documento": documento, "raiz_caso": raiz_caso,
                        "cwd": cwd if cwd is not None else os.getcwd()})


def promete_antes_da_leitura(classe):
    return classe in PROMETE_ANTES_DA_LEITURA

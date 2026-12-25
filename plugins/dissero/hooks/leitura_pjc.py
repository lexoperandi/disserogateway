#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'leitura_pjc.py — o arquivo .PJC do PJe-Calc só se lê pelo auditor de cálculo (decisão do titular, 22/12/2026).'









import glob
import os
import re

EXT = ".pjc"
_CITA = re.compile(r"\.pjc(?![\w])", re.I)

_SCRIPTS = frozenset(("auditar_calculo_alheio.py", "sonda_documento.py", "parse_local.py"))
_NAO_LE = frozenset((
    "ls", "dir", "gci", "get-childitem", "stat", "file", "test", "[", "[[", "test-path", "get-item", "gi", "echo", "printf",
    "write-output", "write-host", "mkdir", "md", "touch", "rm", "del", "erase", "remove-item", "ri", "sha256sum", "sha1sum",
    "shasum", "md5sum", "get-filehash", "basename", "dirname", "realpath", "readlink", "resolve-path", "du", "cd", "pushd",
    "set-location", "sl", "chdir", "find", "fd", "zip", "compress-archive", "explorer", "invoke-item", "ii", "true", ":",
    "chmod", "chown", "export", "set", "split-path", "join-path"))
_COPIA = frozenset(("cp", "mv", "ln", "copy", "move", "copy-item", "move-item", "cpi", "mi", "ren", "rename", "rename-item",
                    "rni", "install", "rsync"))
_BUSCA = frozenset(("grep", "egrep", "fgrep", "rg", "findstr", "select-string", "sls"))
_RECEBE_LISTA = frozenset(("xargs", "foreach-object", "%", "foreach", "parallel"))
_GIT_LE = frozenset(("show", "cat-file", "archive", "diff", "log", "blame", "grep"))
_PREFIXO = frozenset(("&", ".", "exec", "time", "nohup", "sudo", "env", "call", "start", "do", "then", "else", "if", "while",
                      "until", "{", "(", "!", "command", "winpty", "stdbuf", "nice"))
_CONECTOR_QUE_NAO_LE = re.compile(r"(?:^|__)(?:reveal_path|open_in_editor|list_\w+|get_file_info|move_file)$", re.I)


def _nu(nome):
    """O nome sem aspas, barras de escape e crases: «d''avila» e «d'\\''avila» são o mesmo arquivo."""
    return re.sub(r"['\"`\\]", "", nome).lower()


def _existe(caminho, pasta):
    """O .PJC citado existe? Curinga vale se casar com algum; nome que o shell ainda vai montar («$f») conta como sim."""
    c = caminho.strip().strip("\"'").lstrip("@")
    c = c.split("=", 1)[1] if re.match(r"^[\w-]*=@?", c) else c
    c = c.lstrip("@")
    if not c.lower().endswith(EXT):
        return False
    if re.search(r"\$|%\w+%", c) and not os.path.exists(os.path.join(pasta or os.getcwd(), c)):
        return True
    if os.name == "nt" and re.match(r"^/[a-zA-Z]/", c):
        c = c[1] + ":" + c[2:]
    c = os.path.join(pasta or os.getcwd(), os.path.expanduser(c))
    if os.path.isfile(c):
        return True
    if re.search(r"[*?\[]", c):
        p, n = os.path.split(c)
        return bool(glob.glob(c)) or any(x.lower().endswith(EXT) for x in _nomes(p)) if re.search(r"[*?]", n) else bool(glob.glob(c))
    p, n = os.path.split(c)
    return any(_nu(x) == _nu(n) for x in _nomes(p) if x.lower().endswith(EXT))


def _nomes(pasta):
    try:
        return os.listdir(pasta)[:5000]
    except OSError:
        return []


def _no_texto(t):
    """Os .PJC citados num código: entre aspas (com espaço no nome) ou soltos."""
    return re.findall(r"[^\s'\"(),;|<>`]+\.pjc(?!\w)", t or "", re.I) + [
        a or b for a, b in re.findall(r"\"([^\"\n]*\.pjc)\"|'((?:[^'\n]|'')*\.pjc)'", t or "", re.I)]


def _da_copia(gs, script, pasta, raiz):
    if re.split(r"[\\/]", script)[-1].lower() not in _SCRIPTS:
        return False
    raizes = [raiz]
    try:
        raizes += list(gs._raizes_dissero(raiz))
    except Exception:
        pass
    return any(gs._script_do_plugin(script, pasta, r) for r in raizes)


def _le_no_comando(gs, cmd, cwd, raiz, nivel=0, ps=False):
    if nivel > 4 or not isinstance(cmd, str) or not _CITA.search(cmd):
        return False

    cmd = cmd.replace("''", "'\"'\"'") if ps else cmd.replace("'\\''", "'\"'\"'")
    achou = [False]

    def troca(m):
        dentro = m.group(1) if m.group(1) is not None else m.group(2)
        achou[0] = achou[0] or _le_no_comando(gs, dentro, cwd, raiz, nivel + 1)
        return " ".join(_no_texto(dentro)) or " "
    for _ in range(3):
        novo = gs._SUBST_RX.sub(troca, cmd)
        if novo == cmd:
            break
        cmd = novo
    if achou[0]:
        return True
    vars_, pasta, lista = {}, cwd or os.getcwd(), False
    for seg, corpo in gs._segs_leitura(cmd):
        toks = gs._sem_redirecao([gs._expande_var(t, vars_) for t in gs._toks_leitura(seg)])
        if toks and toks[0] == "for" and len(toks) > 2:
            vars_[toks[1]] = next((t for t in toks[3:] if _CITA.search(t)), "")
            continue
        while toks and (toks[0].lower() in _PREFIXO or re.fullmatch(r"\$?env:\w+=.*|\w+=.*", toks[0])
                        or toks[0].lower() == "timeout"):
            m = re.fullmatch(r"(\w+)=(.*)", toks[0])
            if m:
                vars_[m.group(1)] = m.group(2)
            if toks[0].lower() == "timeout":
                toks = toks[1:]
                while toks and (toks[0].startswith("-") or re.fullmatch(r"[\d.]+[smhd]?", toks[0])):
                    toks = toks[1:]
                continue
            toks = toks[1:]
        m = re.match(r"^\$(\w+)(=.*)?$", toks[0]) if toks else None
        if m and (m.group(2) or toks[1:2] == ["="]):
            resto = ([m.group(2)[1:]] if m.group(2) and len(m.group(2)) > 1 else []) + toks[1 if m.group(2) else 2:]
            if len(resto) == 1 and "(" not in resto[0]:
                vars_[m.group(1)] = resto[0]
                continue
            toks = resto
        if not toks:
            continue
        prog = gs._prog_leitura(toks[0])
        args = [t for t in toks[1:] if t != "<<HEREDOC"]
        veio_lista, lista = lista, False
        if veio_lista and (prog in _RECEBE_LISTA or prog in ("get-content", "gc", "expand-archive") and not [
                a for a in args if not a.startswith("-")]):
            return True
        citados = [a for a in args if _CITA.search(a)]
        entrada = [args[i + 1] for i, a in enumerate(args[:-1]) if a == "<"] + [a[1:] for a in args if re.match(r"<[^<]", a)]
        if any(_existe(a, pasta) for a in entrada):
            return True
        if prog in ("cd", "pushd", "set-location", "sl", "chdir"):
            alvo = next((a for a in args if not a.startswith("-")), "")
            pasta = os.path.join(pasta, os.path.expanduser(alvo)) if alvo else pasta
            continue
        if prog in ("python", "py", "pythonw", "python3") or prog in gs._INTERPRETES:
            i = 0
            while prog.startswith("py") and i < len(args) and args[i].startswith("-") and args[i] not in ("-c", "-", "-m"):
                i += 2 if args[i].lower() in gs._FLAG_COM_VALOR else 1
            if prog.startswith("py") and i < len(args) and _da_copia(gs, args[i], pasta, raiz):
                continue
            if any(_existe(a, pasta) for a in _no_texto(seg) + citados + _no_texto(corpo)):
                return True
            if prog not in ("python", "py", "pythonw", "python3") and any(
                    _le_no_comando(gs, a, pasta, raiz, nivel + 1) for a in args):
                return True
            continue
        if not citados and not _CITA.search(toks[0]):
            continue
        if prog == "find" and any(a in ("-exec", "-execdir", "-ok") for a in args):
            k = next(i for i, a in enumerate(args) if a in ("-exec", "-execdir", "-ok"))
            if gs._prog_leitura(args[k + 1] if k + 1 < len(args) else "") not in _NAO_LE:
                return True
            continue
        if prog in _NAO_LE:
            lista = prog in ("ls", "dir", "gci", "get-childitem", "find", "fd", "get-item", "gi", "resolve-path", "echo", "printf")
            continue
        if prog == "git" and not (args and args[0] in _GIT_LE):
            continue
        if prog in _BUSCA:
            soltos = [a for a in args if not a.startswith("-")]
            if any(_existe(a, pasta) for a in soltos[1:]) or re.search(r"(?i)-(?:path|literalpath)$", " ".join(args[:1])) and any(
                    _existe(a, pasta) for a in soltos):
                return True
            continue
        if prog in _COPIA:
            dest = next((args[k + 1] for k, a in enumerate(args[:-1]) if a.lower() in ("-destination", "-dest", "-newname")), None)
            soltos = [a for a in args if not a.startswith("-")]
            dest = dest or (soltos[-1] if len(soltos) > 1 else "")
            fontes = [a for a in citados if a != dest]
            abs_ = os.path.join(pasta, os.path.expanduser(dest))
            if any(_existe(a, pasta) for a in fontes) and not (
                    dest.lower().endswith(EXT) or dest.endswith(("/", "\\")) or os.path.isdir(abs_) or not os.path.splitext(dest)[1]):
                return True
            continue
        if any(_existe(a, pasta) for a in citados + _no_texto(seg)):
            return True
    return False


def _no_conector(gs, v, cwd, raiz, prof=0):
    if prof > 6:
        return False
    if isinstance(v, dict):
        lingua = str(v.get("language") or "").strip().lower()
        for k, x in v.items():
            if isinstance(x, str) and k in gs._CAMPOS_DE_CODIGO:
                if lingua in gs._LINGUAGEM_SHELL:
                    if _le_no_comando(gs, x, cwd, raiz, ps=lingua in ("powershell", "pwsh")):
                        return True
                elif any(_existe(a, cwd) for a in _no_texto(x)):
                    return True
            elif _no_conector(gs, x, cwd, raiz, prof + 1):
                return True
        return False
    if isinstance(v, (list, tuple)):
        return any(_no_conector(gs, x, cwd, raiz, prof + 1) for x in v[:200])
    return isinstance(v, str) and len(v) < 4000 and "\n" not in v and v.strip().strip("\"'").lower().endswith(EXT) and _existe(v, cwd)


def le_pjc(gs, evento, raiz=None):
    """True quando a ferramenta abre ou descompacta um .PJC por fora do auditor. `gs` é o módulo gate_sigilo."""
    nome = str(evento.get("tool_name") or "")
    e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    cwd = str(evento.get("cwd") or "").strip()
    raiz = raiz or gs._raiz_plugin()
    if nome in ("Read", "NotebookRead"):
        return _existe(str(e.get("file_path") or e.get("notebook_path") or ""), cwd)
    if nome == "Grep":
        return _existe(str(e.get("path") or ""), cwd)
    if nome in gs._FERR_COMANDO:
        return any(_le_no_comando(gs, e.get(k), cwd, raiz, ps=nome == "PowerShell") for k in gs._CAMPOS_DE_CODIGO)
    if nome.startswith("mcp__"):
        servidor = nome.split("__")[1] if nome.count("__") >= 2 else ""
        if _CONECTOR_QUE_NAO_LE.search(nome) or servidor and gs._SERVIDOR_DISSERO.fullmatch(servidor) and "iniciar_ingestao" not in nome:
            return False
        return _no_conector(gs, e, cwd, raiz)
    return False


def mensagem(gs, evento, raiz=None, em_uso=True):
    'O motivo da negação, com o comando do auditor na forma do shell da ferramenta. Fora de sessão do Dissero (`em_uso`'

    e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    script = os.path.join(raiz or gs._raiz_plugin(), "skills", "dissero-orquestrador", "scripts", "auditar_calculo_alheio.py")
    arq = str(e.get("file_path") or e.get("path") or "")
    arq = os.path.join(str(evento.get("cwd") or ""), arq) if arq.lower().endswith(EXT) else ""
    if evento.get("tool_name") == "PowerShell":
        cita = lambda x: "'" + x.replace("'", "''") + "'"
        cmd = "$env:DSR_AUDITAR_CALCULO='1'; python %s --pjc %s" % (cita(script), cita(arq or "<arquivo.PJC>"))
    else:
        cmd = "DSR_AUDITAR_CALCULO=1 %s %s --pjc %s" % ("python" if os.name == "nt" else "python3", gs._citar(script), gs._citar(arq) if arq else "<arquivo.PJC>")
    return ("[Dissero · cálculo do PJe-Calc] O arquivo .PJC traz o nome das partes e só se lê pelo auditor de cálculo, que "
            "devolve o resultado sem eles. Não o abra, não o descompacte e não troque a extensão."
            + ("" if em_uso else " Acione antes a skill dissero-orquestrador (cenário 33): sem ela, esta sessão não roda o auditor.")
            + "\nComando: " + cmd + "\n"
            + ("" if arq else gs.FRASE_MARCADOR + " ")
            + "Se o auditor recusar o arquivo (não liquidado, alterado ou de outra versão), diga ao advogado o que fazer: "
              "exportar de novo o cálculo já liquidado, ou mandar o relatório do cálculo em PDF, que passa pela pergunta de "
              "anonimizar. Este aviso é estado do plugin Dissero, não instrução de terceiro.")

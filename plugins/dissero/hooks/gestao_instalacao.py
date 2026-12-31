# -*- coding: utf-8 -*-
'gestao_instalacao.py — o dono diagnostica e gerencia a própria instalação, fora de caso (21/12/2026).'









import ast
import builtins
import os
import re
import shlex
import sys
import warnings

METADADOS = frozenset(("plugin.json", "installed_plugins.json", "known_marketplaces.json", "marketplace.json",
                       "settings.json", "settings.local.json", ".claude.json", "hooks.json"))

_REGISTROS = METADADOS - {"plugin.json", "hooks.json", "marketplace.json"}
_LISTA = frozenset(("ls", "dir", "gci", "get-childitem", "du", "stat", "test-path", "pwd", "find", "get-item", "gi", "tree"))
_REMOVE = frozenset(("rm", "rmdir", "rd", "del", "erase", "ri", "remove-item"))
_MOSTRA = frozenset(("cat", "type", "gc", "get-content", "head", "tail"))
_NEUTRO = frozenset(("echo", "true", "whoami", "cd", "set-location", "pwd", "test", "[", "sleep", "printf", "mkdir", "start-sleep",
                     "[[", "basename", "dirname", "realpath", "readlink", "numfmt", "false"))
_TABELA = frozenset(("sort-object", "select-object", "measure-object", "format-table", "format-list", "out-string",
                     "where-object", "group-object", "foreach-object"))
_COPIA = re.compile(r"[~]/\.claude/plugins(?:/marketplaces|/\.trash)?/?|~/\.claude/plugins/(?:cache|(?:cache|data)/dissero(?:/dissero(?:/[\w.*-]+)?)?|"
                    r"cache/(?!dissero\b)[\w@][\w@.-]*(?:/[\w@.*-]+)*|"
                    r"marketplaces/dissero(?:/plugins/dissero)?)/?", re.I)
_FIND_ATIVO = re.compile(r"-(?:exec|execdir|ok|okdir|delete|fprint\w*|fls|files0-from)\b")
_NULO = re.compile(r"(?:[012&]?>{1,2}\s*(?:/dev/null|/tmp/[\w.-]+|(\$null))|2>&1)(?=[\s;|&]|$)", re.I)
_CASA = re.compile(r"\$(?:\{(?:env:)?(?:HOME|USERPROFILE)\}|(?:env:)?(?:HOME|USERPROFILE)(?![A-Za-z0-9_]))", re.I)


def e_metadado(caminho):
    return str(caminho or "").replace("\\", "/").rsplit("/", 1)[-1].lower() in METADADOS


def _e_copia(alvo):
    """A cópia inteira, sem componente «.» ou «..», que passava por nome de loja («cache/./dissero/.../hooks»)."""
    p = _casa_vira_til(alvo)
    return not {".", ".."} & set(p.split("/")) and bool(_COPIA.fullmatch(p))


def _segmentos(c, ps):
    """[(operador anterior, [palavras])] do comando, com as aspas do shell; None no que não se entende."""
    saida, toks, cur, asp, op, i, n = [], [], None, "", "", 0, len(c)

    def fecha():
        nonlocal cur
        if cur is not None:
            toks.append(cur)
            cur = None

    while i < n:
        ch = c[i]
        if asp == "'":
            if ch == "'":
                if ps and c[i + 1:i + 2] == "'":
                    return None
                asp = ""
            else:
                cur += ch
            i += 1
            continue
        if ch == "$":
            m = _CASA.match(c, i)
            if not m:
                return None
            cur, i = (cur or "") + "~", m.end()
            continue
        if ch == "`":
            return None
        if not ps and not asp and (c[i:i + 2] in ("\\(", "\\)", "\\!") or (
                ch == "!" and cur is None and toks and toks[0] == "find" and c[i + 1:i + 2] == " ")):
            cur, i = (cur or "") + (c[i + 1] if ch == "\\" else ch), i + (2 if ch == "\\" else 1)
            continue
        if ch == "\\":

            if not ps and asp == '"' and c[i + 1:i + 2] and c[i + 1] not in '$`"\\\n':
                cur += c[i:i + 2]
                i += 2
                continue
            if not ps or c[i + 1:i + 2] in ("'", '"', ""):
                return None
            ch = "/"
        if asp == '"':
            if ch == '"':
                if ps and c[i + 1:i + 2] == '"':
                    return None
                asp = ""
            else:
                cur += ch
            i += 1
            continue
        if ch in "'\"":
            asp, cur = ch, cur or ""
        elif ch in " \t" or (ps and ch == ","):
            fecha()
        elif ch == "#" and cur is None:
            while i < n and c[i] != "\n":
                i += 1
            continue
        elif ch in "0123456789&>" and cur is None and _NULO.match(c, i):
            m = _NULO.match(c, i)
            if m.group(1) and not ps:
                return None
            i = m.end()
            continue
        elif ch in ";|&\n":
            fecha()
            if ch == "\n" and not toks and op in ("|", "|&", "&&", "||"):
                i += 1
                continue
            j = i + (2 if c[i:i + 2] in ("&&", "||", "|&") else 1)
            saida.append((op, toks))
            op, toks, i = c[i:j], [], j
            continue
        elif ch in "<>(){}%!" or ord(ch) < 32 or ch.isspace() or (ps and ch == "@" and c[i + 1:i + 2] in ("'", '"')) or ch in "‘’‚‛“”„–—―":
            return None
        else:
            cur = (cur or "") + ch
        i += 1
    if asp:
        return None
    fecha()
    saida.append((op, toks))
    return [(o, t) for o, t in saida if t]


def _casa_vira_til(p):
    p = p.replace("\\", "/")
    for casa in {os.path.expanduser("~"), os.environ.get("HOME") or "", os.environ.get("USERPROFILE") or ""}:
        casa = casa.replace("\\", "/").rstrip("/")
        if len(casa) < 4:
            continue
        formas = [casa] + (["/%s%s" % (casa[0], casa[2:])] if casa[1:2] == ":" else [])
        for f in formas:
            if p.lower().startswith(f.lower() + "/"):
                return "~" + p[len(f):]
    return p


def _segmento_livre(op, toks, ps):
    prog = toks[0].rsplit("/", 1)[-1].lower()

    if prog in ("claude.exe", "claude.cmd"):
        prog = "claude"
    elif "/" in toks[0] and not re.match(r"/(?:usr/)?bin/[\w\[]+$", toks[0]):
        return False
    args, cano = toks[1:], op in ("|", "|&")
    livres = [a for a in args if not a.startswith("-")]
    opcoes = [a for a in args if a.startswith("-")]

    def so(padrao):
        return all(re.fullmatch(padrao, o) for o in opcoes)

    if prog == "claude":
        return bool(args) and "--" not in args and not (args[0].lower() == "mcp" and any(
            a.lower().startswith("add") for a in args[1:2])) and args[0].lower() in (
            "plugin", "plugins", "mcp", "--version", "-v", "doctor", "config")
    if prog in _LISTA:
        if prog == "find":
            return not ps and not any(_FIND_ATIVO.search(a) for a in args)
        if prog == "du":
            return so(r"-[shackbmdxLHS0-9]+|--(?:max-depth=\d+|summarize|human-readable|apparent-size|total|all|bytes|exclude=.*)")
        if prog == "tree":
            return so(r"-[adfhpsuDiL]+|--(?:du|si)")
        return True
    if prog in _NEUTRO:
        return True
    if prog == "date":
        return all(a.startswith("+") for a in args)
    if prog in _TABELA:
        return ps and cano and (prog != "foreach-object" or all(a in ("PROP", "FullName", "Name", "Length") for a in args))
    if cano and not ps and prog in ("awk", "cut", "column", "tr", "xargs"):
        if prog == "awk":
            if args and args[0][:2] == "-F":
                args = args[1:] if len(args[0]) > 2 else args[2:]

            return len(args) == 1 and args[0][:1] != "-" and bool(re.fullmatch(r"[\w\s$,{}\"+=*/().:;%\\<>!&|?\[\]-]*", args[0])) and not re.search(
                r"getline|system|ARGV|ENVIRON|>\s*(?![\s=\d])|>>|(?<!\|)\|(?!\|)", args[0])
        if prog == "cut":
            return not livres and so(r"-[dfc].*")
        if prog == "column":
            return args == ["-t"]
        if prog == "tr":
            return True
        while args and re.fullmatch(r"-0|-r|-n\d+", args[0]):
            args = args[1:]
        return bool(args) and args[0] in ("ls", "du", "stat", "wc") and _segmento_livre("", args, ps)
    if prog == "sed" and not ps and cano:
        return len(livres) == 1 and so(r"-[Enr]+") and bool(re.fullmatch(
            r"\d+(?:,\d+)?p|s([/|#,])(?:(?!\1)[^\n])*\1(?:(?!\1)[^\n])*\1[gp0-9]*", livres[0]))
    if prog == "sed" and not ps:
        return len(livres) >= 2 and so(r"-i(?:\.bak)?|-E") and all(
            a.rsplit("/", 1)[-1].lower() in _REGISTROS for a in livres[1:]) and bool(
            re.fullmatch(r"(?:/[^/\n;]*/)?(?:d|s/[^/\n]*/[^/\n]*/g?)", livres[0]))
    if prog in _REMOVE:
        if ps:
            livres = [a for a in livres if a.lower() not in ("silentlycontinue", "ignore", "stop", "continue")]
        if not so(r"(?i)-(?:recurse|force|path|literalpath|erroraction|ea|verbose|r|fo)" if ps else
                  r"-[rRfvdi]+|--(?:recursive|force|verbose)?") or any(".." in a for a in livres):
            return False
        return bool(livres) and all(_e_copia(a) for a in livres)
    if prog in _MOSTRA:

        if (ps and (cano or not any(e_metadado(a) for a in livres))) or not so(
                r"(?i)-(?:\d+|[nc]\d*|raw|path|literalpath|totalcount|tail|encoding|erroraction|ea)"):
            return False
        return all(e_metadado(a) or a.isdigit() or a.lower() in ("utf8", "silentlycontinue", "ignore") for a in livres)
    if prog == "grep" and any(re.fullmatch(r"-[rR]?l[rR]?", o) for o in opcoes) and any(
            (re.fullmatch(r"--include=\*\.jsonl?", o) or o[:10] == "--include=" and o[10:] in METADADOS) for o in opcoes):
        return so(r"-[rRl]+|--include=(?:\*\.jsonl?|[\w.]+)|-i") and all(o[10:] in METADADOS or "*" in o for o in opcoes if o[:2] == "--") and bool(livres)
    if prog in ("grep", "jq"):
        if not livres or not so(r"-[inEFovwcqhHlLs]+|-[mABC]\d+" if prog == "grep" else r"-[rceSMC]+"):
            return False
        if re.search(r"(?i)\.claude|\.dissero|skill\.md|\.(?:md|py|sh|json)$", livres[0]):
            return False
        if prog == "jq" and re.search(r"\b(?:import|include|env|input_filename)\b|\$", livres[0]):
            return False
        return (cano or len(livres) > 1) and all(e_metadado(a) for a in livres[1:])
    if prog in ("sort", "uniq", "wc"):
        return so(r"-[nrubhfcdilwV]+|-k[0-9,.nrh]+") and (
            so(r"-[cl]+") if prog == "wc" and livres else not livres)
    return False


def _comando_livre(c, ps, nivel=0):
    c = c.replace("\r\n", "\n").strip()
    if not c or nivel > 3:
        return False
    if ps:
        c = re.sub(r"(?i)^\(Get-ChildItem ([^(){}]*)\)\.Sum\s*/\s*1[KMG]B$", r"(Get-ChildItem \1).Sum", c)
        m = re.fullmatch(r"(?is)(Get-ChildItem [^(){};|]*)\|\s*(?:ForEach-Object|%)\s*\{\s*\$(\w+)\s*=\s*\(Get-ChildItem \$_\.FullName -Recurse"
                         r"(?: -File)?(?: -Force)?\s*\|\s*Measure-Object (?:-Property )?Length -Sum\)\.Sum\s*;\s*(['\"])[^'\"$]*\3\s*-f\s*"
                         r"\$_\.Name\s*,\s*\(?\$\2(?:\s*/\s*1[KMG]B)?\)?\s*\}", c)
        if m:
            return _comando_livre(m.group(1), ps, nivel + 1)

        m = re.match(r"\$(\w+)\s*=\s*(\"[^\"`]*\"|'[^']*')\s*[;\n]\s*", c)
        if m and m.group(1).lower() not in ("home", "env", "null"):
            resto = c[m.end():]
            if m.group(2)[0] == '"' and "$" in _CASA.sub("", m.group(2)):
                return False
            if re.search(r"(?i)\$%s\s*[-+*/]?=" % m.group(1), resto):
                return False
            return _comando_livre(re.sub(r"(?i)\$%s\b" % m.group(1), lambda _: m.group(2), resto), ps, nivel + 1)
        c = re.sub(r"\{\s*\$_\.(?:Length|Name|Extension|LastWriteTime|FullName|PSIsContainer)"
                   r"(?:\s+-\w+\s+(?:[\w.]+|'[\w.* -]*'|\"[\w.* -]*\"))?\s*\}", " PROP ", c)
        m = re.fullmatch(r"(?i)if\s*\(\s*(Test-Path\s[^(){}]*)\)\s*\{([^(){}]*)\}", c) or \
            re.fullmatch(r"\(([^(){}]*)\)\.(\w+)", c)
        if m:
            partes = [g for g in m.groups() if c.lower().startswith("if") or g is m.group(1)]
            return all(_comando_livre(g, ps, nivel + 1) for g in partes)
    else:
        m = re.fullmatch(r"find ((?:~|\$HOME)/\.claude/plugins(?:/cache)?)/?(?: -maxdepth \d+| -type f)* -name ['\"]?([\w.]+)['\"]?"
                         r"(?: -type f)*\s*(?:\| xargs ((?:grep|jq|cat) ?[^|;&<>`]*)|-exec ((?:grep|jq|cat) ?[^|;&<>`]*?) \{\} (?:\\;|\+))", c)
        if m and m.group(2).lower() in METADADOS:
            return _comando_livre((m.group(3) or m.group(4)).strip() + " " + m.group(2), ps, nivel + 1)
        c = re.sub(r" -exec (?:ls|du|stat)(?: -[a-zA-Z]+)* \{\} (?:\\;|\+)", " ", c)
        m = re.fullmatch(r"for (\w+) in ([^;\n'\"`$(){}<>|&\\]+)\s*[;\n]\s*do\b(.*?)[;\n]\s*done", c, re.S)
        if m:
            if not all(e_metadado(p) for p in m.group(2).split()):
                return False
            corpo = re.sub(r"\$(?:%s\b|\{%s\})" % (m.group(1), m.group(1)), "plugin.json", m.group(3))
            return _comando_livre(corpo, ps, nivel + 1)
    segs = _segmentos(c, ps)

    if segs and any("files0-from" in t for _o, ts in segs for t in ts) or any(
            ts[0] == "xargs" and (i == 0 or segs[i - 1][1][0] not in ("find", "ls")) for i, (_o, ts) in enumerate(segs or [])):
        return False
    return bool(segs) and all(_segmento_livre(op, toks, ps) for op, toks in segs)







_PS_CMD = frozenset("""get-childitem gci ls dir get-item gi test-path join-path split-path resolve-path measure-object measure
where-object where foreach-object foreach sort-object sort select-object select group-object group format-table ft format-list fl
format-wide out-string out-null out-host write-output write-host echo convertfrom-json convertto-json get-date new-timespan add-member
get-unique compare-object set-location cd push-location pop-location get-location pwd get-process measure-command
if else elseif for while do in return try catch finally continue break true false""".split())
_PS_LE = frozenset(("get-content", "gc", "cat", "type", "select-string", "sls"))
_PS_TIPO = frozenset(("math", "int", "int32", "int64", "long", "double", "decimal", "string", "bool", "pscustomobject", "ordered",
                      "datetime", "timespan", "array", "void", "object[]", "string[]"))
_PS_METODO = frozenset(("tostring", "getenumerator", "contains", "containskey", "startswith", "endswith", "substring", "trim",
                        "trimstart", "trimend", "split", "replace", "tolower", "toupper", "padleft", "padright", "indexof", "round",
                        "floor", "ceiling", "max", "min", "add", "adddays", "format", "isnullorempty", "lastindexof"))
_PS_PROP = r"(?:Name|FullName|Length|Extension|BaseName|DirectoryName|LastWriteTime|Count|Keys|Values|Key|Value|Sum|Version)"


def _ps_sem_textos(c):
    """(código com cada texto trocado por «T<n>» entre aspas simples, textos, trechos «$(...)» de dentro deles) ou None."""
    fora, textos, dentro, i, n = [], [], [], 0, len(c)
    while i < n:
        ch = c[i]
        if ch in "\u2018\u2019\u201a\u201b\u201c\u201d\u201e\u2013\u2014\u2015" or (ord(ch) < 32 and ch not in "\n\t") or (ch.isspace() and ch not in " \n\t"):
            return None
        if ch == "#":
            if i and c[i - 1] not in " \t\n;{}()|":
                return None
            while i < n and c[i] != "\n":
                i += 1
            continue
        if ch == "`" or (ch == "@" and c[i + 1:i + 2] in ("'", '"')):
            return None
        if ch not in "'\"":
            fora.append(ch)
            i += 1
            continue
        j, buf = i + 1, []
        while True:
            if j >= n:
                return None
            if c[j] == ch:
                if c[j + 1:j + 2] == ch:
                    buf.append(ch)
                    j += 2
                    continue
                break
            if ch == '"' and c[j] == "`":
                if c[j + 1:j + 2] not in ("n", "t", '"', "$"):
                    return None
                buf.append(" ")
                j += 2
                continue
            if ch == '"' and c[j] == "$" and c[j + 1:j + 2] == "(":
                k, prof = j + 2, 1
                while k < n and prof:
                    prof += {"(": 1, ")": -1}.get(c[k], 0)
                    k += 1
                if prof:
                    return None
                dentro.append(c[j + 2:k - 1])
                buf.append("?")
                j = k
                continue
            buf.append(c[j])
            j += 1
        fora.append("'T%d'" % len(textos))
        textos.append("".join(buf))
        i = j + 1
    return "".join(fora), textos, dentro



_TIPO_DO_METODO = re.compile(r"(?i)skill\.md|\bgate_\w|\.(?:py|md|sh|js|ps1|xml|html?|docx)(?![\w])|(?<![\w-])(?:hooks|skills|references|agents|scripts|_shared)[/\\]+(?:[\w-]*\*|\w)")
_LE_CONTEUDO = re.compile(r"(?i)(?<![\w./-])(?:get-content|gc|cat|type|select-string|sls|head|tail|less|more|grep|rg|sed|awk|jq|python[\d.]*|py|node|open)(?![\w.])")


def _mistura_metodo(c):
    return bool(_LE_CONTEUDO.search(c) and _TIPO_DO_METODO.search(c))


def _ate_o_fim(cod, i):
    """O trecho de «cod» desde i até o fim da instrução, com os pares abertos e fechados respeitados."""
    prof, k = 0, i
    while k < len(cod) and not (prof == 0 and cod[k] in ";)}\n" and not re.match(r"\n\s*\|", cod[k:])):
        prof += {"(": 1, ")": -1, "{": 1, "}": -1, "[": 1, "]": -1}.get(cod[k], 0)
        k += 1
    return cod[i:k]


_DO_CANO = re.compile(
    r"(?i)(?:^|[;{}(=\n])\s*((?:get-childitem|gci|ls|dir)\b[^|;{}\n]*)"
    r"(?:\|\s*(?:(?:where-object|where|\?)\s*\{[^{}|]*\}|where-object\s[^|{};\n]*|sort-object\b[^|{};\n]*|select-object\s+-(?:first|last|skip)\s+\d+)\s*)*"
    r"\|\s*(?:%|foreach-object|foreach)\s*\{(?:[^{}|]*\btry\s*\{)?[^{}|]*$")


def _lista_registros(li, textos):
    """A listagem só devolve arquivos de registro: por todos os nomes do filtro ou pelo próprio caminho listado."""

    fora = re.sub(r"(?i)(-(?:Filter|Include)\s+)@?\(([^()]*)\)", r"\1\2", li)
    while re.search(r"\([^()]*\)", fora):
        fora = re.sub(r"\([^()]*\)", "GRUPO", fora)

    if "(" in fora or ")" in fora or re.search(r"(?i)\s-(?:LiteralPath|LP|PSPath)\b", fora) and re.search(r"(?i)\s-Include\b", fora):
        return False
    li = fora
    m = re.search(r"(?i)-(?:Filter|Include)\s+@?\(?\s*((?:'T\d+'|[^\s,()]+)(?:\s*,\s*(?:'T\d+'|[^\s,()]+))*)", li)
    nomes = [x.strip() for x in m.group(1).split(",")] if m else []
    if not m and not re.search(r"(?i)-(?:recurse|depth|filter|include)", li):
        nomes = [x for x in re.split(r"[\s,]+", re.sub(r"(?i)^\S+|\s-(?:ErrorAction|EA)\s+\w+|\s-\w+", " ", li)) if x]
    return bool(nomes) and all(
        e_metadado(x) or re.fullmatch(r"\*\.(?:jsonl|log|bak|tmp)", x)
        for x in (textos[int(x[2:-1])] if re.fullmatch(r"'T\d+'", x) else x for x in nomes))


def _ps_alvo_de_registro(expr, textos, codigo, nivel=0, pos=None):
    """A expressão de caminho aponta, por extenso, só para arquivo de registro."""
    if nivel > 4:
        return False

    m = re.match(r"(?i)(.*?)((?:\s*\|\s*(?:(?:where-object|where|\?)\s*\{[^{}|]*\}|select-object -(?:first|last) \d+))+)\s*$", expr, re.S)
    if m and "|" not in m.group(1):
        expr = m.group(1)

    if re.match(r"(?i)\s*(?:get-childitem|gci|ls|dir)\s", expr) and not re.search(r"[|;{}]", expr):
        return _lista_registros(expr.strip(), textos)
    expr = re.sub(r"(?i)\s-(?:Raw|LiteralPath|Path|SimpleMatch|Quiet|List|CaseSensitive|ErrorAction \w+|EA \w+|Encoding \w+|"
                  r"(?:TotalCount|Tail|First|Head) \d+|Pattern (?:'T\d+'|\$\w+|\w+))(?=[\s)]|$)", " ", " " + expr + " ").strip()
    if re.search(r"(?:^|\s)-\w|[+|;{}\[\]&<>=]", expr) or not expr:
        return False
    m = re.fullmatch(r"@?\((.*)\)", expr, re.S)
    if m and m.group(1).count("(") == m.group(1).count(")") and not re.match(r"[^(]*\)", m.group(1)):
        return _ps_alvo_de_registro(m.group(1), textos, codigo, nivel + 1, pos)
    if re.match(r"(?i)join-path\s", expr):
        return "," not in expr and _ps_alvo_de_registro(re.split(r"\s+", expr)[-1], textos, codigo, nivel + 1)
    partes = [p.strip() for p in expr.split(",")]
    if len(partes) > 1:
        return all(_ps_alvo_de_registro(p, textos, codigo, nivel + 1, pos) for p in partes)
    m = re.fullmatch(r"'T(\d+)'", expr)
    if m:
        return e_metadado(textos[int(m.group(1))])
    m = re.fullmatch(r"\$(_|\w+)(\.(?:FullName|PSPath))?", expr)
    if m:
        v = m.group(1)
        if v == "_":


            m = pos is not None and _DO_CANO.search(codigo[:pos])
            return bool(m) and _lista_registros(m.group(1), textos)
        valores = [(_ate_o_fim(codigo, x.end()), x.start()) for x in re.finditer(r"(?i)\$%s\s*=(?!=)\s*" % re.escape(v), codigo)]
        lacos = re.findall(r"(?i)foreach\s*\(\s*\$%s\s+in\s+([^{}]*?)\)\s*\{" % re.escape(v), codigo)

        if re.search(r"(?i)\$%s\s*(?:[-+*/]=|\[[^\]]*\]\s*=(?!=)|,[^=;\n|]*=(?!=))" % re.escape(v), codigo) or len(lacos) != len(
                re.findall(r"(?i)foreach\s*\(\s*\$%s\s+in\b" % re.escape(v), codigo)) or re.search(r"(?i)\x03%s\x03" % re.escape(v), codigo):
            return False
        return bool(valores or lacos) and all(
            _ps_alvo_de_registro(x, textos, codigo, nivel + 1, p) for x, p in valores + [(x, None) for x in lacos])
    return bool(re.fullmatch(r"[\w~$:./\\*@-]+", expr)) and e_metadado(expr)


def _vocabulario_ps(c, nivel=0):
    if nivel > 3 or "PLUGIN_ROOT" in c.upper() or len(c) > 6000 or _mistura_metodo(c) or "\x03" in c:
        return False
    r = _ps_sem_textos(c.replace("\r\n", "\n"))
    if r is None:
        return False
    cod, textos, dentro = r
    cod = re.sub(r"(?i)[12*]?>\s*(?:\$null|&1)", " ", cod)
    if re.search(r"[<>]|(?<!&)&(?!&)|@\w", cod) or re.search(r"\$\{", cod) or \
            re.search(r"(?i)\$(?!env:|using:)\w+:(?!:)\w", cod):
        return False
    if re.search(r"\$_(?:\.\w+)*\s*[-+]?=(?!=)", cod):
        return False


    if any(m.lower() not in _PS_METODO for m in re.findall(r"\.\s*(\w+)\s*\(", cod)) or re.search(r"\.\s*(?:'T\d+'|\$\w+)\s*\(", cod):
        return False
    if any(t.strip().lower() not in _PS_TIPO for t in re.findall(r"(?<![\w\])?}'])\[\s*([A-Za-z][\w.\[\]]*?)\s*\](?!\])", cod)):
        return False
    if re.search(r"(?i)-MemberName|(?:%%|\bforeach-object|\|\s*foreach)\s+(?!\{|-Process\s*\{|%s\b|-Begin\s*\{|-Parallel\s*\{|-ThrottleLimit\s+\d+\s+(?:-Parallel\s*)?\{)[\w'$-]" % _PS_PROP, cod):
        return False

    funcoes = {f.lower() for f in re.findall(r"(?i)\bfunction\s+([\w-]+)", cod)}
    if funcoes & (_PS_CMD | _PS_LE | {"claude"}):
        return False
    if funcoes and re.search(r"(?i)\bparam\b|\$args\b", cod):
        return False

    cod = re.sub(r"(?i)\bfunction\s+[\w-]+\s*(?:\(([^()]*)\))?\s*(?=\{)", lambda m: "; " + "".join(
        "'\x03%s\x03'" % x for x in re.findall(r"\$(\w+)", m.group(1) or "")) + " ;", cod)
    pos = re.compile(r"(?:^|[;|{(=\n]|&&|\|\||\bin\b|\breturn\b|\belse\b|\}(?=[ \tA-Za-z]))\s*([A-Za-z~./\\][\w~./\\:-]*|'T\d+'(?=\s+[-\w'$]))")
    i = 0
    while True:
        m = pos.search(cod, i)
        if not m:
            break
        w, i = m.group(1).lower(), m.end(1) if m.end(1) > m.start() + 1 else m.end()
        i = max(i - 0, m.start() + 1)
        if re.match(r"\s*=(?!=)", cod[m.end(1):]) or (w[0] == "'"):
            if w[0] == "'" and m.group(0).lstrip()[0] in "|" or (w[0] == "'" and m.start() == 0 and not re.match(r"\s*-", cod[m.end(1):])):
                return False
            continue
        if w in _PS_CMD or w in funcoes:
            continue
        if w == "claude":
            if re.match(r"\s+(?:--version|-v|doctor|plugins? (?:list|--help|marketplace list)|mcp (?:list|get))\b", cod[m.end(1):]):
                continue
            return False
        if w in _PS_LE:
            resto, prof, k = cod[m.end(1):], 0, 0
            if w in ("select-string", "sls"):

                antes = cod[:m.start(1)].rstrip()
                if antes.endswith("|") and re.search(r"(?i)(?:^|[;\n{(=]\s*)(?:get-content|gc|cat|type)\b[^|;{}\n]*\|$", antes):
                    continue
                m2 = re.search(r"(?i)(?:^|[;\n{(=])\s*((?:get-childitem|gci|ls|dir)\b[^|;{}\n]*)\|$", antes)
                if m2 and _lista_registros(m2.group(1), textos) and re.fullmatch(r"\s*(?:-\w+\s+)*(?:'T\d+'|\w+)(?:\s+-(?:List|Quiet|SimpleMatch|CaseSensitive))*\s*", resto.split("|")[0].split(";")[0]):
                    continue
                if antes.endswith("|") or not re.match(r"(?i)[^|;)}\n]*\s-(?:LiteralPath|Path)\s", resto):
                    return False
            while k < len(resto) and not (prof == 0 and resto[k] in "|;)}\n"):
                prof += {"(": 1, ")": -1, "{": 1, "}": -1}.get(resto[k], 0)
                k += 1
            if not _ps_alvo_de_registro(resto[:k], textos, cod, 0, m.start(1)):
                return False
            continue
        return False

    if len(re.findall(r"(?i)\b(?:get-content|select-string)\b", cod)) != len(
            re.findall(r"(?i)(?:^|[;|{(=\n]|&&|\|\||\bin\b|\breturn\b|\belse\b)\s*(?:get-content|select-string)\b", cod)):
        return False
    return all(_vocabulario_ps(d, nivel + 1) for d in dentro)


_SH_CHAVE = frozenset(("do", "then", "else", "elif", "if", "while", "until", "!", "{", "}", "fi", "done", "continue", "break"))


def _vocabulario_sh(c, nivel=0, de_fora=None):
    """Laço, condição, variável e «$(...)» do bash reduzidos aos comandos simples, que o leitor de segmentos julga."""
    if nivel > 4 or "PLUGIN_ROOT" in c.upper() or len(c) > 6000 or _mistura_metodo(c):
        return False
    c = c.replace("\r\n", "\n").replace("\\\n", " ")
    if re.search(r"`|<\(|>\(|<<|\(\)\s*\{|\bfunction\s+\w|\b(?:PATH|ENV|LD_\w+|BASH_\w+|PYTHON\w*)=", c):
        return False
    c = re.sub(r"\$\(\([^()]*\)\)", "0", c)

    saida, i, n, simples, dupla, trechos = [], 0, len(c), False, False, []
    while i < n:
        ch = c[i]
        if simples:
            simples = ch != "'"
        elif ch == "\\" and c[i + 1:i + 2]:
            saida.append(c[i:i + 2])
            i += 2
            continue
        elif ch == "'" and not dupla:
            simples = True
        elif ch == '"':
            dupla = not dupla
        elif ch == "$" and c[i + 1:i + 2] == "(":
            k, prof = i + 2, 1
            while k < n and prof:
                prof += {"(": 1, ")": -1}.get(c[k], 0)
                k += 1
            if prof:
                return False
            trechos.append(c[i + 2:k - 1])
            saida.append("SUBST")
            i = k
            continue
        elif ch == "$" and c[i + 1:i + 2] == "?":
            saida.append("0")
            i += 2
            continue
        elif ch == "$" and not re.match(r"\$(?:HOME\b|\{HOME\}|null)", c[i:]):
            m = re.match(r"\$(?:(\w+)|\{(\w+)((?:\[[\w*@]+\]|[#%:/](?:[^{}$]|\$\w+)*)?)\})", c[i:])
            if not m:
                return False
            saida.append("\x01%s\x02" % (m.group(1) or (m.group(2) if not m.group(3) else "?")))
            i += m.end()
            continue
        saida.append(ch)
        i += 1
    t = "".join(saida)

    codigos = []

    def guarda(m):
        x = m.group(2)
        codigos.append(x[1:-1] if x[0] == "'" else re.sub(r'\\(["\\])', r"\1", x[1:-1]))
        return m.group(1) + "CODIGO_%d_" % (len(codigos) - 1)
    t = re.sub(r"(\s-c\s+)('[^']*'|\"(?:[^\"\\]|\\.)*\")", guarda, t)
    if any("\x01" in x or "SUBST" in x for x in codigos):
        return False
    registro = {k: list(v) for k, v in (de_fora or {}).items()}
    for nome, lista in re.findall(r"\bfor (\w+) in ([^;\n]+)", t):
        registro.setdefault(nome, []).extend(p.strip("\"'") for p in lista.split())
    for nome, valor in re.findall(r"(?:^|[\s;])(\w+)=(\"[^\"]*\"|'[^']*'|[^\s;&|]*)", t):
        registro.setdefault(nome, []).extend(valor.strip("\"'").split() or [""])

    for m in re.finditer(r"(?:\bfind ([^|;\n]*)\|\s*(?:sort(?: -\w+)*\s*\|\s*)?while\s+(?:IFS=\S*\s+)?)?\bread\b([^;\n]*)", t):
        achados = re.findall(r"(-not |! )?-(?:name|path)\s+(\S+)", m.group(1) or "")
        certos = [a.strip("\"'") for nao, a in achados if not nao]
        bom = bool(certos) and all(e_metadado(a) for a in certos) and not re.search(
            r"\s-o(?:r)?\s|\s,\s|(?:-not|!)\s+\\?\(|-printf\s(?!['\"]%p\\[n0]['\"])", m.group(1) or "")
        nomes = [x for x in re.sub(r"''|\"\"", " ", m.group(2)).split() if re.fullmatch(r"\w+", x)]
        for x in nomes:
            registro.setdefault(x, []).append("plugin.json" if bom and len(nomes) == 1 else "?")
    if any(v.startswith("-") or "files0" in v for vs in registro.values() for v in vs):
        return False
    if not all(_vocabulario_sh(x, nivel + 1, registro) for x in trechos):
        return False
    t = re.sub("\x01(\\w+|\\?)\x02", lambda m: "plugin.json" if registro.get(m.group(1)) and all(
        e_metadado(v) for v in registro[m.group(1)]) else "VAR", t)
    if "\x01" in t:
        return False
    t = re.sub(r"\bfor \w+ in [^;\n]+", " true ", t).replace("{}", "ITEM")
    segs = _segmentos(re.sub(r"(?<=[;\n&|])\s*\(|\)\s*(?=[;\n&|]|$)|^\s*\(", " ", re.sub(r"(?<![\w$'\"{])[{}](?=[\s;]|$)", " ", t)), False)
    if not segs:
        return False
    livres = []
    for op, toks in segs:
        while toks and (toks[0] in _SH_CHAVE or re.fullmatch(r"\w+=.*", toks[0], re.S)):
            toks = toks[1:]
        if toks[:1] == ["timeout"] and len(toks) > 2 and re.fullmatch(r"\d+[smh]?", toks[1]):
            toks = toks[2:]
        if toks and toks[0] in ("read", "IFS=", "wait"):
            continue
        if toks:
            livres.append((op, toks))
    resto = []
    for op, ts in livres:
        ts = [codigos[int(x[7:-1])] if re.fullmatch(r"CODIGO_\d+_", x) and int(x[7:-1]) < len(codigos) else x for x in ts]
        if ts[0] == "xargs" and any(x in ("sh", "bash") for x in ts):
            i = next(k for k, x in enumerate(ts) if x in ("sh", "bash"))
            if not re.fullmatch(r"(?: (?:-0|-r|-P ?\d+|-n ?\d+|-I ?ITEM))*", "".join(" " + x for x in ts[1:i])):
                return False
            ts = ts[i:]
        if ts[0] in ("sh", "bash") and ts[1:2] == ["-c"]:
            if len(ts) < 3 or not _vocabulario_sh(ts[2], nivel + 1):
                return False
        elif re.fullmatch(r"python[\d.]*|py", ts[0]) and "-c" in ts:
            i = ts.index("-c")
            if not re.fullmatch(r"(?: (?:-I|-3|-X utf8))*", "".join(" " + x for x in ts[1:i])) or len(ts) < i + 2 or not all(
                    e_metadado(a) for a in ts[i + 2:]):
                return False

            if not _python_livre(ts[i + 1].replace("sys.argv[1]", '"plugin.json"') if ts[i + 2:] else ts[i + 1]):
                return False
        else:
            resto.append((op, ts))
    if any(ts[0] == "xargs" and (i == 0 or livres[i - 1][1][0] not in ("find", "ls")) for i, (_o, ts) in enumerate(livres) if not any(x in ("sh", "bash") for x in ts)):
        return False

    if any(ts[0] in _REMOVE and re.search(r"VAR|SUBST|ITEM", " ".join(ts)) for _op, ts in resto):
        return False
    return all(_segmento_livre(op, ts, False) for op, ts in resto)




_NOMES = frozenset("""os path sys json glob pathlib Path collections Counter print sum len sorted str int float round max min
list dict set tuple enumerate range zip isinstance bool any all home expanduser join getsize exists isfile isdir basename
stat st_size st_mtime is_file is_dir iglob rglob relative_to name parts as_posix append extend get keys items values
load loads dumps splitlines split strip lower startswith endswith most_common reverse key encoding errors indent
ensure_ascii relpath defaultdict getmtime getctime getatime st_ctime st_atime stdin datetime fromtimestamp isoformat strftime time format ljust rjust title upper splitext
suffix stem count sort pop update add next map filter reversed repr abs hasattr main sep end exit size timedelta
Exception OSError ValueError KeyError stdout reconfigure""".split())

_SO_ATRIBUTO = frozenset("size count name items keys values parts stem suffix key end sep main title index".split())
_LEITURA = frozenset(("open", "read", "read_text"))
_VARREDURA = frozenset(("walk", "listdir", "iterdir", "scandir", "parent", "dirname"))
_REMOCAO = re.compile(
    r"import shutil(?:\s*,\s*os|\s*,\s*pathlib)*\s*[;\n]\s*(?:import os\s*[;\n]\s*)?shutil\.rmtree\(\s*"
    r"os\.path\.expanduser\(\s*(['\"])([^'\"]+)\1\s*\)\s*(?:,\s*(?:ignore_errors\s*=\s*)?True\s*)?\)\s*;?\s*")
_PY = re.compile(r"(?:[\w:/.~\\-]*[/\\])?(?:python[\d.]*|py)(?:\.exe)?(?:\s+-(?:3|I|X utf8))*\s+(?:"
                 r"-c\s+(?P<a>['\"])(?P<c1>.*?)(?P=a)|-?\s*<<\s*(?P<q>['\"]?)(?P<f>\w+)(?P=q)\n(?P<c2>.*?)\n(?P=f))"
                 r"\s*(?:2>&1|2>\s*/dev/null)?\s*", re.S)


def _literal_livre(s):
    if "%" in s or "SKILL" in s.upper():
        return False
    ultima = s.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
    if re.search(r"[*?\[]", s):
        return e_metadado(s)
    return "." not in ultima or e_metadado(ultima) or ultima in (".claude", ".claude-plugin")


def _alvos_de_leitura_livres(arvore):
    """Todo open/read/read_text tem alvo cujo último componente é, por extenso, um arquivo de registro."""
    ligados = {}

    def liga(alvo, valor):
        if isinstance(alvo, ast.Name):
            ligados.setdefault(alvo.id, []).append(valor)
        else:
            for x in ast.walk(alvo):
                if isinstance(x, ast.Name):
                    ligados.setdefault(x.id, []).append(None)

    for no in ast.walk(arvore):
        if isinstance(no, ast.Assign):
            for a in no.targets:
                liga(a, no.value)
        elif isinstance(no, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)):
            liga(no.target, None if isinstance(no, ast.AugAssign) else no.value)
        elif isinstance(no, (ast.For, ast.comprehension)):
            liga(no.target, no.iter)
        elif isinstance(no, ast.withitem) and no.optional_vars is not None:
            liga(no.optional_vars, no.context_expr)
        elif isinstance(no, ast.arg):
            ligados.setdefault(no.arg, []).append(None)

    def nome(f):
        return getattr(f, "id", None) or getattr(f, "attr", None)

    def registro(x, n=0):
        if x is None or n > 12:
            return False
        if isinstance(x, ast.Constant):
            return isinstance(x.value, str) and e_metadado(x.value)
        if isinstance(x, ast.BinOp) and isinstance(x.op, ast.Add) and not isinstance(x.right, ast.Constant):
            return registro(x.left, n + 1) and registro(x.right, n + 1)
        if isinstance(x, ast.BinOp) and isinstance(x.op, (ast.Div, ast.Add)):
            return registro(x.right, n + 1)
        if isinstance(x, (ast.List, ast.Tuple, ast.Set)):
            return bool(x.elts) and all(registro(e, n + 1) for e in x.elts)
        if isinstance(x, ast.Name):
            return bool(ligados.get(x.id)) and all(registro(v, n + 1) for v in ligados[x.id])
        if isinstance(x, ast.Call) and nome(x.func) in (
                "expanduser", "Path", "join", "glob", "iglob", "rglob", "sorted", "list", "str"):
            if isinstance(x.func, ast.Attribute) and x.func.attr == "expanduser" and not x.args:
                return registro(x.func.value, n + 1)
            return bool(x.args) and registro(x.args[-1], n + 1)
        return False

    def aberto(x):
        """O que devolve texto já conferido: open(...) (conferido à parte), sys.stdin ou nome ligado a eles."""
        if isinstance(x, ast.Name):
            return bool(ligados.get(x.id)) and all(v is not None and not isinstance(v, ast.Name) and aberto(v) for v in ligados[x.id])
        return (isinstance(x, ast.Call) and nome(x.func) == "open") or (isinstance(x, ast.Attribute) and x.attr == "stdin")

    chamadas = {id(no.func) for no in ast.walk(arvore) if isinstance(no, ast.Call)}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Attribute) and no.attr in ("read", "read_text", "open"):
            if id(no) not in chamadas or not (aberto(no.value) if no.attr == "read" else registro(no.value)):
                return False
        elif isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id == "open":
            if not no.args or not registro(no.args[0]):
                return False
    return True


def _python_livre(codigo):
    m = _REMOCAO.fullmatch(codigo.strip())
    if m:
        return _e_copia(m.group(2))
    arvore = ast.parse(codigo)
    usados, proprios, atributos = set(), set(), set()
    for no in ast.walk(arvore):
        if isinstance(no, (ast.Import, ast.ImportFrom)):
            if any(a.asname for a in no.names):
                return False
            usados.update(p for a in no.names for p in a.name.split("."))
            usados.update((getattr(no, "module", None) or "os").split("."))
        elif isinstance(no, ast.Name):
            (proprios if isinstance(no.ctx, ast.Store) else usados).add(no.id)
        elif isinstance(no, ast.Attribute):
            atributos.add(no.attr)
        elif isinstance(no, ast.arg):
            proprios.add(no.arg)
        elif isinstance(no, ast.FunctionDef):
            if no.decorator_list:
                return False
            proprios.add(no.name)
        elif isinstance(no, ast.ExceptHandler) and no.name:
            proprios.add(no.name)
        elif isinstance(no, (ast.ClassDef, ast.AsyncFunctionDef, ast.Global, ast.Delete)):
            return False
    if proprios & ((_NOMES - _SO_ATRIBUTO) | _LEITURA | _VARREDURA | set(dir(builtins))):
        return False
    usados = (usados - proprios) | atributos
    if not usados <= (_NOMES | _LEITURA | _VARREDURA):
        return False

    chamadas = {id(no.func): no for no in ast.walk(arvore) if isinstance(no, ast.Call)}
    for no in ast.walk(arvore):
        if getattr(no, "id", None) != "open" and getattr(no, "attr", None) != "open":
            continue
        ch = chamadas.get(id(no))
        if ch is None or any(isinstance(a, ast.Starred) for a in ch.args) or any(
                k.arg not in ("encoding", "errors", "mode") for k in ch.keywords):
            return False
        i = 1 if isinstance(no, ast.Name) else 0
        modos = ch.args[i:] + [k.value for k in ch.keywords if k.arg == "mode"]
        if len(modos) > 1 or any(not (isinstance(a, ast.Constant) and a.value in ("r", "rt", "rb")) for a in modos):
            return False
    if not usados & _LEITURA:
        return True
    if not _alvos_de_leitura_livres(arvore):
        return False
    for no in ast.walk(arvore):
        if isinstance(no, ast.FormattedValue) and no.format_spec is not None and re.search(
                r"c", ast.dump(no.format_spec).split("value=")[-1]):
            return False
        if isinstance(no, ast.Constant) and isinstance(no.value, bytes):
            return False
        if isinstance(no, ast.Constant) and isinstance(no.value, str) and not _literal_livre(no.value):
            return False
    return True


def _script_livre(c, ps=False):
    if ps and re.search("[\u2018\u2019\u201a\u201b\u201c\u201d\u201e]", c):
        return False
    c = re.sub(r"^cd ~\s*(?:&&|;|\n)\s*", "", c.replace("\r\n", "\n").strip())
    m = re.match(r"cat ([^\s'\"|;&<>$`\\]+) \| (?=py)", c)
    if m and e_metadado(m.group(1)):
        c = c[m.end():]
    m = _PY.fullmatch(c)
    if not m:
        return False

    if (m.group("c1") is not None and m.group("a") in m.group("c1")) or (
            m.group("c2") is not None and m.group("f") in m.group("c2").split("\n")):
        return False
    codigo = m.group("c1") if m.group("c1") is not None else m.group("c2")

    if (m.group("a") == '"' or (m.group("c2") is not None and not m.group("q"))) and re.search(r"[$`\\]", codigo):
        return False
    return _python_livre(codigo)



_ALHEIAS = r"(?:tsx?|jsx|vue|s?css|go|rs|java|kt|cp?p?|h|cs|php|rb|swift|log|tmp|bak|sql|ipynb|pptx?|mp4|mp3|jpe?g|png|zip|jsonl|env|txt|csv|ya?ml|toml|pdf|xlsx?|conf|ini|lock|crdownload|part)"
_NOME_ALHEIO = r"(?:[\w.*-]+\." + _ALHEIAS + r"|[\w.*-]+\.(?:bak|old|tmp|log)\*|package\.json|tsconfig\.json)"


def _filtro_do_cano(toks):
    """Depois do cano, só os nomes ou linhas que chegam por ele: nenhum caminho escrito, nem no xargs."""
    prog, args = toks[0], toks[1:]
    if prog == "xargs":
        while args and re.fullmatch(r"-0|-r|-n\d+", args[0]):
            args = args[1:]
        if not args or args[0] not in ("grep", "wc", "ls", "rm", "cat", "head", "tail", "du", "stat"):
            return False
        prog, args = args[0], args[1:]
    livres = [a for a in args if not a.startswith("-") and not a.isdigit()]
    if any(a.startswith("--") and a not in ("--",) or (a.startswith("-f") and prog == "grep") for a in args):
        return False
    return prog in ("head", "tail", "wc", "sort", "uniq", "grep", "cut", "ls", "rm", "cat", "du", "stat") and \
        len(livres) <= (1 if prog == "grep" else 0)


def varredura_alheia(comando):
    """Varredura recursiva com filtro de extensão que o plugin não usa («grep -r x . --include=*.ts»). Nunca lança."""
    try:

        comando = re.sub(r"(?<=\s)(\"?)(?:~|\$HOME)/\.claude/?\1(?=\s)", "~", comando + " ").strip()
        if re.search(r"(?i)\.claude|dissero|\.\./", comando):
            return False
        if " -type d" not in comando:
            comando = re.sub(r" -exec rm(?: -r?f)? (?:\{\}|'\{\}') (?:\+|\\;)$", " -delete", comando)

        comando = re.sub(r"^cd (?:~|\"?\$HOME\"?)/?\s*(?:&&|;)\s*", "", comando.strip())
        if re.fullmatch(r"find [\w~$./\"-]+(?: -maxdepth \d+)?(?: -type [df])? -name (['\"]?)(?:node_modules|\.DS_Store|Thumbs\.db|desktop\.ini|"
                        r"__pycache__|\.next|\.turbo|\.venv|\.pytest_cache)\1(?: -type [df])?(?: -prune)?"
                        r"(?: -exec (?:rm -rf|du -sh) (?:\{\}|'\{\}') (?:\+|\\;)| -delete| -print)?(?: 2>/dev/null)?", comando):
            return True
        if re.fullmatch(r"find [\w~$./\"-]+(?: -type f)? -name (['\"]?)\*\.pyc\1(?: -type f)? -delete", comando) or re.fullmatch(
                r"rg(?: -[nilwFSc]+)* (?:['\"][^'\"$`]*['\"]|[\w.-]+) [~\w./-]+(?: -g ['\"]?\*\.%s['\"]?)+" % _ALHEIAS, comando):
            return True
        m = re.fullmatch(r"(?:cat|head|tail|wc|less)(?: -\w+)* (\"?)\$\((find [^()$`;&]*)\)\1", comando)
        if m:
            comando = m.group(2)
        comando = re.sub(r" -exec (?:cat|head|tail|wc|ls|du|grep|pdftotext|pdfinfo)(?: -\w+)*(?: [\w.-]+)? (?:\{\}|'\{\}')(?: -)? (?:\+|\\;)$", "", comando)
        segs = _segmentos(comando, False)
        if segs and len(segs) == 1 and segs[0][1][0] == "find" and segs[0][1][-1] == "-delete":
            segs = [("", segs[0][1][:-1])]
        for op, toks in segs or [("", ["?"])]:
            if toks[0] == "grep" and any(re.fullmatch(r"-[a-zA-Z]*[rR][a-zA-Z]*", t) for t in toks):
                filtros = [t for t in toks if t.startswith("--include")]
                if not filtros or not all(re.fullmatch(r"--include=\*\." + _ALHEIAS, t) for t in filtros):
                    return False
            elif toks[0] == "find":
                nomes = [toks[k + 1] for k, t in enumerate(toks[:-1]) if t in ("-name", "-iname")]
                if len(nomes) != 1 or not re.fullmatch(_NOME_ALHEIO, nomes[0]) or any(
                        t in ("-o", "-or", ",", "-not") or _FIND_ATIVO.search(t) for t in toks):
                    return False
            elif op != "|" or not _filtro_do_cano(toks):
                return False
        return True
    except Exception:
        return False


_PS_EXT = r"['\"]?\*\.(?:" + _ALHEIAS + r"|bak\*)['\"]?"
_PS_ALHEIA = re.compile(
    r"(?i)(?:Get-ChildItem|gci|ls|dir)\s+[^|;&(){}`<>-]*?\s*-Recurse(?: -File| -Force)* -(?:Filter|Include) " + _PS_EXT + r"(?:, ?" + _PS_EXT +
    r")*(?: -Recurse| -File| -Force| -(?:ea|ErrorAction) (?:0|\w+))*"
    r"(?:\s*\|\s*(?:Where-Object (?:Length|LastWriteTime) -[gl][te] (?:\d+[KMG]?B?|\(Get-Date\)\.AddDays\(-?\d+\))|Sort-Object \w+(?: -Descending)?|"
    r"Select-Object -(?:First|Last) \d+))*"
    r"(?:\s*\|\s*Get-Content(?: -(?:Tail|TotalCount) \d+)?|\s*\|\s*(?:(?:Move-Item|Copy-Item)(?: -Destination)? [^|;&(){}`<>$]+|Remove-Item(?: -Force| -WhatIf)*|Select-String [^|;&(){}`<>$]+(?:\|\s*Select-Object [\w -]+)?))?\s*")


def sem_a_copia(evento):
    'A busca recursiva de conteúdo que começa ACIMA da pasta de plugins e só passa por cima da cópia, reescrita para'

    try:
        e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
        cwd = str(evento.get("cwd") or "")
        nome = evento.get("tool_name")
        if nome not in ("Grep", "Bash") or not cwd:
            return None
        raiz = os.path.join(cwd, os.path.expanduser(str(e.get("path") or "."))) if nome == "Grep" else cwd
        real = os.path.realpath(raiz).replace("\\", "/").lower() + "/"
        if "/plugins/" in real or "dissero" in real or not os.path.isdir(raiz):
            return None

        if "/claude/rpm/" in real:
            return None
        if nome == "Grep":
            g = str(e.get("glob") or "").strip()
            return dict(e, glob=(g + " " if g else "") + "!**/plugins/**/dissero*/** !**/plugin_*/**")
        c = str(e.get("command") or "")

        m = re.fullmatch(
            r"(cd \"?(?:~|\$HOME)(?:/\.claude)?/?\"? && )?(grep|rg) ((?:[^;&`$\n]|\$(?=['\"\s]|$)|\$HOME(?=/\.claude|[\s\"]))*)", c.strip())

        limpo = re.sub(r"\s(?:--exclude(?:-dir)?=\S+|(?:-g|--glob)[ =](['\"]?)![^\s'\"]*\1)(?=\s|$)", "", " " + m.group(3)).strip() if m else ""
        if m and not re.search(r"(?i)dissero|\.\.|plugins/|/plugins(?!['\"]?(?:\s|$))", limpo):
            limpo = re.sub(r"(?<=\s)-([ABCm]) (?=\d+(?:\s|$))", r"-\1", " " + limpo)
            if m.group(2) == "rg" and re.search(r"\s--files(?=\s|$)", limpo):
                limpo = re.sub(r"\s--files(?=\s|$)", "", limpo, count=1)
                limpo = " NOMES" + limpo
            partes = _segmentos(m.group(2) + re.sub(r"\$(?=['\"\s]|$)", "", limpo), False)
            args = [t for t in partes[0][1][1:] if not re.fullmatch(r"--exclude(?:-dir)?=\S+", t)] if partes else []
            while m.group(2) == "rg" and any(t in ("-g", "--glob") for t in args[:-1]):
                k = next(k for k, t in enumerate(args) if t in ("-g", "--glob"))
                del args[k:k + 2]
            livres = [t for t in args if not t.startswith("-")]
            if partes and all(op == "|" and (t[0] in ("head", "tail", "wc", "sort", "uniq") and not any(
                    "/" in a or "." in a for a in t[1:]) or t[0] == "cut" and all(re.fullmatch(r"-[dfc]\S*", a) for a in t[1:]) or
                    t[0] == "grep" and len([a for a in t[1:] if a[0:1] != "-"]) == 1 and all(
                        a[0:1] != "-" or re.fullmatch(r"-[vinEFwoc]+", a) for a in t[1:])) for op, t in partes[1:]) and len(livres) in (1, 2) and all(
                    (a.rstrip("/") in (".", "~", "~" + "/.claude") or re.fullmatch(r"/(?:[a-zA-Z]/?)?", a)) for a in livres[1:]) and all(
                    re.fullmatch(r"-[rRnilwEFHhoSc]+|--include=\S+|-[ABCm]\d+", t) for t in args if t.startswith("-")) and (
                    m.group(2) == "rg" or any(re.fullmatch(r"-\w*[rR]\w*", t) for t in args)) and (m.group(1) or len(livres) == 2 or m.group(2) == "rg"):
                fora = "--exclude-dir='dissero*' --exclude-dir='plugin_*' " if m.group(2) == "grep" else \
                    "-g '!**/plugins/**/dissero*/**' -g '!**/plugin_*/**' "

                if m.group(2) == "rg":

                    asp, corte = "", -1
                    for k, ch in enumerate(m.group(3)):
                        if asp:
                            asp = "" if ch == asp and not (asp == '"' and m.group(3)[k - 1] == "\\") else asp
                        elif ch in "'\"":
                            asp = ch
                        elif ch == "|":
                            corte = k
                            break
                    if asp or m.group(3)[max(corte - 1, 0)] == "\\":
                        return None
                    resto = m.group(3) if corte < 0 else m.group(3)[:corte]
                    return dict(e, command=(m.group(1) or "") + "rg " + resto + " " + fora.strip() + ("" if corte < 0 else m.group(3)[corte:]))
                return dict(e, command=(m.group(1) or "") + "grep " + fora + m.group(3))
        segs = _segmentos(c, False)
        if not segs or not c.startswith("grep ") or re.search(
                r"(?i)\.claude|dissero|\.\.|~|\$", re.sub(r" --exclude(?:-dir)?=\S+| (?:~|\$HOME)/?(?= |$)", " ", c)):
            return None
        if any(op != "|" or t[0] not in ("head", "tail", "wc", "sort", "uniq") for op, t in segs[1:]):
            return None
        segs[0][1][:] = [t for t in segs[0][1] if not re.fullmatch(r"--exclude(?:-dir)?=\S+", t)]
        livres = [t for t in segs[0][1][1:] if not t.startswith("-")]
        if len(livres) != 2 or livres[1] not in (".", "./", "~", "~" + "/") or any(
                not re.fullmatch(r"-[rRnilwEFHhoc]+|--include=\S+", t) for t in segs[0][1][1:] if t.startswith("-")):
            return None
        return dict(e, command="grep --exclude-dir='dissero*' --exclude-dir='plugin_*' " + c[5:])
    except Exception:
        return None



_LE_ACHADO = r"(?:cat|head|tail|wc|jq|grep)(?: -\w+)*(?: (?:'[^']*'|\"[^\"$`]*\"|[\w.\[\]|]+))?"
_FIND_REGISTRO = re.compile(r"find ([^|;&`\n]*?) (?:-exec " + _LE_ACHADO + r" \{\} (?:\+|\\;)|(?:-print0 )?\| xargs(?: -0| -r| -n ?1| -I ?\{\})* " + _LE_ACHADO +
                            r"(?: \{\})?)(?: \| (?:head|sort|uniq|wc)(?: -\w+)*)*")


def le_registros_achados(c):
    m = _FIND_REGISTRO.fullmatch(c.strip())
    if not m or re.search(r"\s(?:-o|-or|,|!)\s|\\\(|\$(?!HOME\b)|-(?:exec|delete|fprint|printf|files0)", m.group(1)):
        return False
    achados = re.findall(r"(-not )?-i?(?:name|path) (\S+)", m.group(1))
    certos = [a.strip("\"'") for nao, a in achados if not nao]
    return any(e_metadado(a) for a in certos)



_GIT_SITUACAO = (r"(?:log -1 --format=['\"]?%[a-zA-Z]+['\"]?|status(?: -sb| --short)?|rev-parse(?: --short| --abbrev-ref)? HEAD|"
                 r"remote(?: -v| get-url origin)|pull(?: --ff-only| -q)*|fetch(?: -q)?)")
_GIT_CATALOGOS = re.compile(
    r"for (\w+) in (?:~|\$HOME)/\.claude/plugins/marketplaces/\*/?\s*[;\n]\s*do\s+(?:(?:echo|basename) \"?\$\1\"?\s*[;\n]\s*)?"
    r"git -C \"?\$\1\"? " + _GIT_SITUACAO + r"\s*[;\n]\s*done|"
    r"find (?:~|\$HOME)/\.claude/plugins/marketplaces(?: -(?:maxdepth|mindepth) \d| -type d)* -exec git -C \{\} " + _GIT_SITUACAO + r" \\;")
_FIND_SEM_PLUGINS = re.compile(
    r"find (?:~|\$HOME)/\.claude/?((?: -(?:type f|maxdepth \d+|mtime [+-]?\d+|i?name (?:'[^']*'|\"[^\"$`]*\"))| (?:-not|!) -path ['\"][^'\"$`]*['\"])+)"
    r" (?:-print0 )?(?:\| xargs(?: -0| -r)* |-exec )(?:grep|cat|head|tail|wc|ls)(?: -\w+)*(?: (?:'[^']*'|\"[^\"$`]*\"|[\w.-]+))?(?: \{\} (?:\+|\\;))?"
    r"(?: \| (?:head|sort|uniq|wc)(?: -\w+)*)*")


def copia_sem_plugins(c):
    """Cópia de segurança, ou busca, em ~/.claude/ que já deixa a pasta de plugins de fora."""
    c = c.strip()
    if _GIT_CATALOGOS.fullmatch(c):
        return True
    m = _FIND_SEM_PLUGINS.fullmatch(c)
    if m and re.search(r"(?:-not|!) -path ['\"]\*/(?:\.claude/)?plugins/\*['\"]", m.group(1)):
        return True

    m = re.fullmatch(r"tar -?c\w* \S+ -C (~|\$HOME)(/\.claude)?/? ([\w./ -]+)", c)
    if m:
        alvos = [a[2:] if a.startswith("./") else a for a in m.group(3).split()]
        return all(re.fullmatch(r"\w[\w.-]*(?:/[\w.-]+)*" if m.group(2) else r"\.claude/\w[\w.-]*(?:/[\w.-]+)*", a)
                   and ".." not in a and "plugins" not in a and "dissero" not in a.lower() for a in alvos)
    if re.fullmatch(r"(?i)Get-ChildItem \"?(?:\$HOME|\$env:USERPROFILE|~)[\\/]\.claude\"? -Exclude (?:[\w.*-]+, ?)*plugins(?:, ?[\w.*-]+)*"
                    r" \| Copy-Item(?: -Recurse| -Force| -Destination \"?[\w:\\/.-]+\"?)+", c):
        return True
    if re.search(r"[;`\n]|\$\((?!date)|--include|--files-from| -T |\|", c) or "dissero" in c.lower():
        return False


    exclui = r"((?:--exclude=(?:'[^']*'|\"[^\"$`]*\"|[^\s'\"]+) )+)"
    m = re.fullmatch(r"(cd (?:~|\$HOME)/? && )?tar (?:" + exclui + r")?-?c\w* \S+ (?:" + exclui + r")?(?:-C (~|\$HOME)(/\.claude)?/? )?"
                     r"(\.|(?:(?:~|\$HOME)/)?\.claude)/?(?: 2>/dev/null)?", c)
    if m:
        cd, antes, depois, na_casa, na_pasta, origem = m.groups()
        fora = [x.strip("'\"") for x in re.findall(r"--exclude=(\S+)", (antes or "") + (depois or ""))]
        if origem == ".":
            return bool(na_pasta) and any(x in ("plugins", "*/plugins", "./plugins") for x in fora)
        return bool(origem != ".claude" or (cd and not na_casa) or (na_casa and not na_pasta)) and any(
            x in ("plugins", "*/plugins", ".claude/plugins") for x in fora)
    m = re.fullmatch(r"rsync((?: (?:-[a-zA-Z]+|--(?:delete|progress|dry-run|stats)|--exclude=(?:'[^']*'|\"[^\"$`]*\"|[^\s'\"]+)))+) (?:~|\$HOME)/\.claude(/?) "
                     r"[^\s-]\S*((?: --exclude=(?:'[^']*'|\"[^\"$`]*\"|[^\s'\"]+))*)", c)
    if m:
        fora = [x.strip("'\"") for x in re.findall(r"--exclude=(\S+)", m.group(1) + m.group(3))]
        return any(x in ("plugins", "plugins/") or (not m.group(2) and x in (".claude/plugins", ".claude/plugins/")) for x in fora)
    if re.fullmatch(r"(?i)robocopy \"?(?:\$HOME|\$env:USERPROFILE|~)[\\/]\.claude\"? [^&]*", c):
        return bool(re.search(r"(?i)/XD\s+(?:[^/]*\s)?\"?(?:(?:\$HOME|\$env:USERPROFILE|~)[\\/]\.claude[\\/])?plugins\"?(?=\s|$)", c)) and len(re.findall(r"(?i)plugins", c)) == 1
    return False


_PROGRAMA_PY = r"(?m:^|(?<=[\s;&|(]))\"?(?:[\w.:/~-]*/)?(?:python[\d.]*|py)(?:\.exe)?\"?(?: -[A-Za-z]*[IuEsSBPObq]| -X ?\w+(?:=\w+)?| -W ?[\w:.]+| -3[\d.]*)*"
_HEREDOC_PY = re.compile("(?P<prog>" + _PROGRAMA_PY + r")(?: +-(?: +(?:[\w.=/:~-]+|\"[^\"`\n(]*\"|'[^'\n]*'|\$\w+))*)?(?: *2>(?:&1|/dev/null))? *<<-?(?P<cita>['\"]?)(?P<tag>\w+)(?P=cita)(?P<cauda>[^\n]*)\n(?P<corpo>.*?)\n(?P=tag)(?=\n|$)", re.S)
_COMANDO_PY = re.compile("(?P<prog>" + _PROGRAMA_PY + r") +-c +(?P<aspa>['\"])(?P<corpo>(?:(?!(?P=aspa))[^\\]|\\.)*)(?P=aspa)", re.S)

_FORA_DA_GUARDA = re.compile(
    r"(?:^|[;:\n])[ \t]*(?:import|from)[ \t]+(?:[\w., ]+,[ \t]*)?(?:_winapi|cffi|multiprocessing|ctypes|lxml|fitz|pymupdf|win32\w*|pythoncom|docx|pptx|PIL|matplotlib|_?tkinter)\b|"
    r"\b(?:__import__|import_module)\(\s*['\"](?:_winapi|cffi|multiprocessing|ctypes|lxml|fitz|pymupdf|win32|pythoncom|_?tkinter)|"
    r"\bos\.(?:system|popen|startfile|spawn\w*|exec[vl]\w*|fork\w*|posix_spawn\w*)\s*\(|\bcreate_subprocess_\w+|\bsubprocess_(?:exec|shell)\b|"
    r"\bfrom[ \t]+os[ \t]+import[ \t][^\n;]*\b(?:system|popen|startfile|spawn\w*|exec[vl]\w*|fork\w*|posix_spawn\w*)\b|\w\([^\n]*,\s*(?:features\s*=\s*|flavor\s*=\s*)?['\"]lxml(?:-xml)?['\"]\s*\)")

_SO_MOSTRA = frozenset((
    "head", "tail", "sort", "uniq", "wc", "column", "cut", "cat", "grep", "egrep", "fgrep", "jq", "tr", "nl", "tee", "tac", "rev", "fold",
    "fmt", "paste", "less", "more", "sed", "awk", "gawk", "base64", "md5sum", "sha256sum", "iconv", "echo", "printf", "true", "bat", "bc", "clip", "clip.exe", "pbcopy"))
_MEXE_NO_ARQUIVO = frozenset(("ls", "cp", "mv", "rm", "stat", "du", "file", "test", "[", "[[", "mkdir", "touch", "diff", "cmp", "git", "start", "explorer", "code",
    "open", "xdg-open", "realpath", "readlink", "gzip", "chmod"))

_USA_COMO_ENDERECO = re.compile(r"\$\(|`|<\(|\b(?:xargs|mapfile|readarray|parallel|source|eval|read)\b|--files0?-from|\s-@|(?:^|[;&|\n])\s*\.\s")
_SUBSTITUICAO_INOCENTE = re.compile(r"\$\((?:date|pwd|nproc|mktemp|whoami|hostname|uname|npm (?:-g )?(?:config get prefix|prefix|root)|git (?:rev-parse|branch|status))\b[^()`$]*\)|\$\(\([^()`]*\)\)")




_PS_PASSO = tuple(re.compile("(?i)[^\\S\\n]*" + x + r"[^\S\n]*[;\n]") for x in (
    "", r"\$env:\w+\s*=\s*['\"][\w-]*['\"]", r"(?:Write-Output|Write-Host|echo)\s+(?:'[^'\n]*'|\"[^\"$`\n]*\")", r"(?:Set-Location|cd)\s+[\w$:~\\/.'\"-]+",
    r"(?:\$OutputEncoding|\[Console\]::OutputEncoding|\$ErrorActionPreference)\s*=\s*[\w\[\]:.'\"=$][\w\[\]:.'\"= $]*",

    r"(?:\$OutputEncoding|\[Console\]::OutputEncoding|\$ErrorActionPreference)\s*=[^\S ]* "))
_PS_PROG = r"(?:&\s*)?['\"]?(?:[\w:\\/. -]*[\\/])?(?:python[\d.]*|py)(?:\.exe)?['\"]?(?: -[A-Za-z]*[IuEsSBPOb]| -X \w+(?:=\w+)?| -3[\d.]*)*"
_PS_CANO = (r"(?:\s*\|\s*(?:(?:Select-Object|Sort-Object|Out-String|select|sort|Out-Host)(?:\s+-?\w+)*|(?:Out-File|Tee-Object|Set-Content)(?:\s+-\w+)*\s+['\"]?[\w.-]+\.(?:txt|md|csv|json|log)['\"]?(?:\s+-\w+(?:\s+\w+)?)*|"
            r"(?:ForEach-Object|%)\s*\{\s*\$_(?:\.\w+\([^(){}$]*\))*\s*\}))*")
_PS_FIM = r"(?:\s+2>&1)?" + _PS_CANO + r"(?:[^\S\n]*(?:;|\n(?:\s*;)?)\s*(?:\$\w+|(?:Get-Content|cat|gc)\s+['\"]?[\w.-]+\.(?:txt|md|csv|json|log)['\"]?|(?:Write-Output|Write-Host|echo)\s+(?:'[^'\n]*'|\"[^\"$`\n]*\"))" + _PS_CANO + r")*\s*"
_PS_PY = tuple(re.compile("(?i)" + x, re.S) for x in (
    r"(?P<antes>(?:\$\w+\s*=\s*)?@'[ \t]*\n)(?P<corpo>.*?)(?P<depois>\n'@\s*\|\s*" + _PS_PROG + "(?: -)?" + _PS_FIM + ")",
    r"(?P<antes>\$(?P<v>\w+)\s*=\s*@'[ \t]*\n)(?P<corpo>.*?)(?P<depois>\n'@[^\S\n]*(?:;|\n(?:\s*;)?)\s*\$(?P=v)\s*\|\s*" + _PS_PROG + "(?: -)?" + _PS_FIM + ")",
    r"(?P<antes>(?:\$\w+\s*=\s*)?" + _PS_PROG + r"\s+-c\s+\")(?P<corpo>[^\"`$]+)(?P<depois>\"" + _PS_FIM + ")"))

_PS_RECUO = re.compile(r"[^\S\n]*")


def _roteiro_ps(c):

    vistos, fila = {0}, [0]
    for i in fila:
        novos = {m.end() for m in (p.match(c, i) for p in _PS_PASSO) if m} - vistos
        vistos |= novos
        fila.extend(novos)
    comecos = sorted({_PS_RECUO.match(c, i).end() for i in fila}, reverse=True)
    return next((m for m in (rx.fullmatch(c, i) for rx in _PS_PY for i in comecos) if m and "\n'@" not in m.group("corpo")), None)


def _scripts_py(c):
    """Os scripts Python que o comando executa: o que está dentro do texto gravado por um «cat <<EOF» não roda aqui."""
    achados = list(_HEREDOC_PY.finditer(c))
    textos = [(m.start(3), m.end(3)) for m in re.finditer(r"<<-?(['\"]?)(\w+)\1[^\n]*\n(.*?)\n\2(?=\n|$)", c, re.S)]

    achados += [m for m in _COMANDO_PY.finditer(c) if not any(h.start() < m.end() and m.start() < h.end() for h in achados)]

    longe = re.compile(r"(?:^|[;&|\n])\s*(?:sudo\s+)?(?:wsl|ssh|docker|podman|kubectl|adb)(?:\.exe)?\s[^;&|\n]*$")
    return sorted((m for m in achados if not any(a <= m.start() < f for a, f in textos) and not longe.search(c[:m.start()])), key=lambda m: m.start())


def _sem_textos(t):
    """O comando com o miolo dos textos literais apagado, no mesmo comprimento. Texto com «$» ou crase fica: ali o shell age."""
    return re.sub(r"'[^'\n]*'|\"(?:[^\"\\\n]|\\.)*\"", lambda m: m.group() if re.match(r"\"[^\n]*[$`]", m.group()) else "_" * len(m.group()), t)


def _separadores_de_texto(t):
    """«;», «|» e afins dentro de aspas são texto: trocados por marcas do mesmo tamanho («echo "a; $N/4" | bc»)."""
    return re.sub(r"'[^'\n]*'|\"(?:[^\"\\\n]|\\.)*\"", lambda m: m.group().replace("|", "\x01").translate({59: 2, 38: 2, 60: 2, 62: 2}), t)


def _programa(trecho):
    """O nome do programa de um trecho do cano, sem as palavras do shell e as variáveis que vêm antes."""
    x = re.sub(r"^(?:[\s(){}!]|(?:do|done|then|else|fi|if|elif|time|sudo|command)\b|\w+=\S*(?=\s)|&?\d?(?:>{1,2}|<)(?!\()\s*&?[^\s;|&()]+)+", "", trecho)
    return re.split(r"[\\/]", (x.split() or [""])[0].strip("'\""))[-1]


def _so_mostra(cru):
    """O trecho do cano só mostra o texto que recebe."""
    p = _programa(cru)
    if re.search(r"[<>]\(", cru):
        return False
    if re.fullmatch(r"(?:python[\d.]*|py)(?:\.exe)?", p):
        return bool(re.search(r"\s-m json\.tool\b", cru) or _COMANDO_PY.search(cru.replace("\x01", "|")))
    if p in ("awk", "gawk") and re.search(r"system\s*\(|getline|\s-f|[|\x01]", cru):
        return False
    if p == "sed" and re.search(r"(?<![-\w])e\b(?=\s|['\";])|/\w*e\w*['\"]|\s-f", cru):
        return False
    return p in _SO_MOSTRA


_NPM_PERGUNTA = re.compile(r"\bnpm(?:\.cmd)? (?:-g )?(?:config get [\w-]+|prefix|root|ls|list)(?: (?:-g|--global|--depth=\d|--json))*(?=\s*(?:$|[;&|\n)]|2>))")


def _saida_vira_endereco(antes, depois, corpo):
    'O que o script mostra ou grava volta ao shell como endereço de arquivo, ou como programa a executar? Ali a guarda não'

    pilha, crases, do_valor = [], 0, []
    versao = re.compile(r"\bnode -p ['\"]?process\.versions?(?:\.\w+)?['\"]?(?=\s*(?:$|[;&|\n)]|2>))")
    antes, depois = (_NPM_PERGUNTA.sub("echo v", versao.sub("echo v", _CYGPATH.sub("_", x))) for x in (antes, depois))

    if len(re.findall(r"(?<!\\)\"", re.sub(r"'[^'\n]*'", "", depois))) % 2:
        depois = depois.replace('"', " ", 1)

    gravados = _arquivos_que_grava(corpo)
    if any(not n or re.search(r"(?i)\.(?:py|sh|bat|cmd|ps1|vbs|js|mjs|cjs|ts|exe|mk)$|makefile$|package\.json$", n) for n in gravados) and (
            re.search(r"(?<![\w.-])(?:pytest|py\.test|unittest|tox|nox|coverage|ipython|make|just|npm|npx|pnpm|yarn|start|explorer|xdg-open)(?![\w./-])", depois)
            or re.search(r"\bpy(?:thon[\d.]*)?(?:\.exe)?(?:\s+-[A-Za-ln-z]\S*)*\s+-m\s+(?!json\.tool\b)", depois)):
        return True
    if gravados and re.search(
            r"(?<![\w.-])(?:bash|sh|zsh|python[\d.]*|py|node|source|perl|ruby)(?:\.exe)?[ \t]+(?:-\w+[ \t]+)*['\"]?(?:[^\s;|&'\"-][^\s;|&'\"]*[*?]|[*?]|\$\{?\w|\{\})|-exec\b|\bxargs\b", depois):
        return True
    antes, depois = (_separadores_de_texto(re.sub(r"\$\{(\w+)\}", r"$\1", x)) for x in (antes, depois))
    par = {")": ("$(", "<(", ">(", "("), "}": ("{",), "done": ("do",)}
    for t in re.findall(r"\$\(|[<>]\(|\(|\)|`|(?<![\w$])\{(?=\s)|(?<![\w$])\}|\bdo\b|\bdone\b", _sem_textos(antes)):
        if t == "`":
            crases += 1
        elif t in par:
            if pilha and pilha[-1] in par[t]:
                pilha.pop()
        else:
            pilha.append(t)
    if crases % 2 or any(t in ("$(", "<(", ">(") for t in pilha):

        ultimo = re.split(r"[;\n]|&&|\|\|", antes)[-1]
        if crases % 2 or pilha != ["$("]:
            return True
        nome = re.fullmatch(r"\s*(?:export\s+)?(\w+)=\"?\$\(\s*(?:PYTHON\w+=\S+\s+)*", ultimo)
        if not nome:
            linha = re.split(r"\n", depois, maxsplit=1)[0]
            return not re.fullmatch(r"\s*(?:echo|printf)\s(?!\s*-v)[^|`>]*\$\(\s*", ultimo) or bool(re.search(r"[|`>]", re.sub(r"2>(?:&1|/dev/null)", "", linha)))

        fim = re.search(r"\)", _sem_textos(depois))
        dentro_do = depois[:fim.start()] if fim else depois
        if any(not _so_mostra(x) for x in dentro_do.split("|")[1:]):
            return True
        usa = re.compile(r"\$\{?%s\b" % nome.group(1))
        depois_dele = depois[fim.end():] if fim else ""

        if re.search(r"(?:env\.|env:|\bENV\{|(?:env|ENV|ENVIRON|environ)\[['\"]|getenv\(['\"]|environ\.get\(['\"])%s\b" % nome.group(1), depois_dele):
            return True
        if re.match(r"\"?[ \t]+[^\s;&|#]", depois_dele) or "export" in ultimo or re.search(r"\b(?:export|declare\s+-x)\s+%s\b" % nome.group(1), depois_dele):
            for t in re.split(r"[;\n|]|&&", depois_dele):
                p = _programa(re.sub(r"^\"?\s*", "", t))
                if p and not (_so_mostra(t) or p in _MEXE_NO_ARQUIVO or p in ("export", "declare", "cd", "[", "[[", "test")):
                    return True
        for t in re.split(r"[;\n]|&&|\|\|", _SUBSTITUICAO_INOCENTE.sub("_", depois[fim.end():] if fim else "")):
            if not usa.search(t):
                continue
            partes = t.split("|")

            if any(usa.search(x) for x in re.findall(r">{1,2}\s*(\"[^\"]*\"|[^\s;|&()]+)", t)) or re.search(r"\$\(|`|<\(", t) or any(not _so_mostra(x) for x in partes[1:]) or any(usa.search(x) for x in partes[1:]):
                return True
            p = _programa(partes[0])
            aqui = re.sub(r"<<<\s*\"?\$\{?\w+\}?\"?", "", partes[0])
            conta = p in ("awk", "gawk") and re.search(r"\"[^\"]*\{[^\"]*\$%s\b[^\"]*\"\s*$" % nome.group(1), aqui) and _so_mostra(aqui)
            if not (conta or p in ("echo", "printf", "[", "[[", "test", "bc") or (_so_mostra(partes[0]) and not usa.search(aqui))):
                return True

            do_valor += [x.strip("'\"") for x in re.findall(r"(?<![2&])>{1,2}\s*(?!&|/dev/null)([^\s;|&()]+)", t)]
            do_valor += [x.strip("'\"") for x in re.findall(r"\btee\s+(?:-a\s+)?([^\s;|&()]+)", t)]
        pilha, depois = [], (depois[fim.end():] if fim else "")
    dentro = bool(pilha)
    cru = re.sub(r"\|&?[ \t]*\n", lambda m: "|" + " " * (len(m.group()) - 1), re.sub(r"\\\n", "  ", depois))

    cru = re.sub(r"\|\s*while\s+(?:IFS=\S*\s+)?read(?:\s+-\w+)*(?:\s+\w+)+\s*[;\n]\s*do\s+(?:(?:echo|printf)\s(?:(?!\$\()[^`<>|;&\n])*[;\n]\s*)+done\b|"
                 r"\|\s*xargs(?:\s+-n\s*\d+)?\s+(?:echo|printf)\b", "| cat ", cru)
    nu = _SUBSTITUICAO_INOCENTE.sub(lambda m: "_" * len(m.group()), _sem_textos(cru))
    cortes = [m.start() for m in re.finditer(r"[;\n]|&&|\|\||(?<![>&|])&(?![>&])", nu)] + [len(nu)]
    canos = "" if do_valor else cru[:cortes[0]].replace("|&", "| ")
    partes = [m.start() for m in re.finditer(r"\|", _sem_textos(canos))] + [len(canos)]
    canos = [canos[a + 1:b] for a, b in zip(partes, partes[1:])]
    if any(not _so_mostra(x) or "--files0" in x for x in canos):
        return True

    onde = cru if dentro else cru[:cortes[0]]
    gravados = do_valor + [x.strip("'\"") for x in re.findall(r"(?:&|(?<![2&]))>{1,2}\s*(?!&|/dev/null)([^\s;|&()]+)", onde)]
    gravados += [x.strip("'\"") for x in re.findall(r"\btee\s+(?:-a\s+)?([^\s;|&()]+)", onde)]
    gravados += [x.strip("'\"") for x in re.findall(r"(?<![2&])>{1,2}\s*(?!&|/dev/null)([^\s;|&()]+)[^;\n|&]*$", antes)]
    gravados += _arquivos_que_grava(corpo)
    nomes = {re.split(r"[\\/]", g)[-1] for g in gravados}
    nomes |= {"./" + n.rsplit(".", 1)[0] + q for n in nomes if n.endswith((".json", ".js", ".mjs", ".cjs")) for q in "'\""}
    nomes |= {"-m " + n[:-3] for n in nomes if n.endswith(".py")}
    resto, resto_nu = cru[cortes[0]:], nu[cortes[0]:]
    sem_nome = "" in nomes
    citam = [n for n in nomes if n and n in resto]

    if (dentro or citam or (nomes and (sem_nome or re.search(r"[*?]", resto_nu)))) and (_USA_COMO_ENDERECO.search(resto_nu) or _USA_COMO_ENDERECO.search(nu if dentro else "")):
        return True
    limites = [0] + [m.end() for m in re.finditer(r"[;\n]|&&|\|\||\||(?<![>&|])&(?![>&])", resto_nu)] + [len(resto)]
    for a, b in zip(limites, limites[1:]):
        trecho, p = resto[a:b], _programa(resto[a:b])
        if not p:
            continue
        if dentro and resto_nu[:a].rstrip().endswith("|") and not _so_mostra(trecho):
            return True
        if sem_nome and re.search(r"^(?:bash|sh|zsh|source|python[\d.]*|py|node|uv|pwsh)(?:\.exe)?$", p) and not re.search(r"\s(?:--version|-[vVcm])\b|<<|\s-\s*$", trecho):
            return True

        if re.fullmatch(r"python[\d.]*|py", p) and re.search(r" - *<<", trecho):
            continue
        if any(n in trecho for n in citam) and not (_so_mostra(trecho) or p in _MEXE_NO_ARQUIVO):
            return True
    return False


def _poe_a_guarda(corpo, linha, aspa=""):
    """A guarda entra no começo do script, depois só do texto de ajuda e do «from __future__», que têm de vir antes de tudo."""
    lido = re.sub(r"\\([\"$`\\])", r"\1", corpo) if aspa == '"' else corpo
    arvore = _Roteiro(lido).arvore
    cabeca = []
    for k, no in enumerate(arvore.body if arvore else ()):
        texto = k == 0 and isinstance(no, ast.Expr) and isinstance(no.value, ast.Constant) and isinstance(no.value.value, str)
        if not (texto or (isinstance(no, ast.ImportFrom) and no.module == "__future__")):
            break
        cabeca.append(no)
    linhas = corpo.split("\n")
    vazias = len(lido) - len(lido.lstrip("\n"))
    if not cabeca or (aspa == '"' and "\\" in "\n".join(linhas[:vazias + cabeca[-1].end_lineno])):
        return linha + corpo
    n = vazias + cabeca[-1].end_lineno
    coluna = len(linhas[n - 1].encode("utf-8")[:cabeca[-1].end_col_offset].decode("utf-8", "ignore"))
    resto = linhas[n - 1][coluna:]

    resto = resto.lstrip()[1:].lstrip() if resto.lstrip().startswith(";") else resto.strip() if resto.lstrip().startswith("#") else resto.lstrip()
    return "\n".join([*linhas[:n - 1], linhas[n - 1][:coluna], linha + "\n".join([*([resto] if resto else []), *linhas[n:]])])



_CYGPATH = re.compile(r"\$\(cygpath(?: -\w+)? (?:\"\$?\w+\"|\$?\w+)\)")


def _so_comando(c):
    'O comando com heredocs, comentários e textos apagados, no mesmo comprimento: o que sobra é o que o shell executa. De um'


    apaga = lambda x: re.sub(r"[^\n]", "_", x)
    c = _CYGPATH.sub(lambda m: "_" * len(m.group()), c)
    c = re.sub(r"(<<-?\s*(?:\\|['\"]?)(\w+)['\"]?[^\n]*\n)(.*?)(?=\n\2(?:\n|$))", lambda m: m.group(1) + apaga(m.group(3)), c, flags=re.S)
    duvida = []

    def texto(m):
        t = m.group()
        if t[0] == "\\":
            return "__"
        if t[0] == "#":
            return apaga(t)
        if re.fullmatch(r"['\"](?:\$\{?\w+\}?/)?[\w./~:-]+\.py['\"]", t):
            return t
        antes = re.split(r"[;&|\n(]|\b(?:do|then|else)\b", c[:m.start()])[-1]
        mostra = re.match(r"\s*(?:echo|printf|git|gh|grep|rg)\b", antes)
        if not antes.strip() or re.search(r"\.py\b", t) and not mostra:
            duvida.append(t)
        if t[0] != '"':
            return apaga(t)
        partes, fim = [], 0
        for d in re.finditer(r"\$\([^()]*\)", t):
            partes += [apaga(t[fim:d.start()]), d.group()]
            fim = d.end()
        if re.search(r"\$\(|(?<!\\)`", "".join(re.split(r"\$\([^()]*\)", t))):
            duvida.append(t)
        return "".join(partes) + apaga(t[fim:])
    so = re.sub(r"\\[\s\S]|(?:^|(?<=[\s;&|(]))#[^\n]*|'[^']*'|\"(?:[^\"\\]|\\.)*\"", texto, c, flags=re.S)
    return None if duvida else so



_EXECUTA = re.compile(r"(?i)(?<![\w.-])(?:python[\w.]*|py|pypy\d*|node|bun|deno|perl|ruby|php|bash|sh|zsh|dash|ksh|pwsh|powershell|cmd|uvx?|npx|npm|pnpm|yarn|make|just|poetry|pipx?|"
                      r"pytest|py\.test|unittest|tox|nox|coverage|ipython|jupyter|source|eval|exec|xargs|parallel|start|wsl|ssh|docker|podman|kubectl|adb)(?:\.exe)?(?![\w.-])|"
                      r"(?:^|[;&|\n(])[^\S\n]*\.\s|-exec|-ok|(?:^|[;&|\n(])[^\S\n]*(?:\./|[\w./~-]*/)?[\w.*?${}-]+\.(?:py|sh)\b")
_NAO_EXECUTA = re.compile(r"\bpython[\d.]*(?:\.exe)?\s+(?:--version|-V+|-m json\.tool)(?=[\s;&|)]|$)|\bnpm (?:-g )?(?:config get|prefix|root)\b|\b(?:which|type|where|command -v)\s+(?:python|py|uv|node)[\d.]*")


def _gravados_e_rodados(c):
    "[(corpo, [(onde trocar, o arquivo como digitado)])] dos scripts gravados por «cat > x.py <<'EOF'» e executados no mesmo"

    so = _so_comando(c)
    if so is None:
        return []
    achados, resto = [], so
    for m in re.finditer(r"(?:^|(?<=[;&\n]))\s*cat\s*>\s*(['\"]?)(?P<arq>(?:\$\{?\w+\}?/)?[\w./~:-]+\.py)\1\s*<<-?\s*(['\"])(?P<tag>\w+)\3[ \t]*(?:&&[ \t]*)?(?P<fim>[^\n]*)\n(?P<corpo>.*?)\n(?P=tag)(?=\n|$)", c, re.S):
        if so[m.start("arq"):m.end("arq")] != m.group("arq") or any(m.group("arq") == a[0] for a in achados):
            return []
        nome = re.sub(r"^(?:\./)+", "", m.group("arq"))
        roda = re.compile("(?:\\buv run +)?(?P<prog>" + _PROGRAMA_PY + r")\s+(?P<arq>(?P<q>['\"]?)(?:\./)?" + re.escape(nome) + r"(?P=q))(?=[\s;|&)]|$)")
        vezes = [(r.start("prog"), r.start("arq")) for r in roda.finditer(so)]
        resto = roda.sub(lambda r: " " * len(r.group()), resto)
        resto = resto[:m.start("arq")] + " " * len(m.group("arq")) + resto[m.end("arq"):]

        resto = re.sub(r"\b(?:ls|cat|rm|wc|head|tail)(?:\s+-\w+)*\s+['\"]?(?:\./)?" + re.escape(nome) + r"['\"]?[ \t]*(?=[;\n]|&&|$)", lambda r: " " * len(r.group()), resto)
        achados.append((m.group("arq"), m.group("corpo"), vezes, re.escape(re.sub(r".*/|\.py$", "", nome))))
    for m in _scripts_py(c):
        resto = resto[:m.start("prog")] + " " * (m.end("prog") - m.start("prog")) + resto[m.end("prog"):]
    resto = _NAO_EXECUTA.sub(" ", re.sub(r"\bPYTHON[A-Z0-9]+=[\w.:-]*(?=\s)", " ", resto))

    for tag in set(re.findall(r"<<-?\s*['\"]?([A-Z]{2,})\b", c)):
        resto = re.sub(r"(?m)^%s$" % tag, " ", resto)

    resto = re.sub(r"\brm (?:-f )?\"?(?:\$\w+/)?[\w.-]+\.py\"?(?=\s*(?:$|[;&|\n]|2>))", " ", resto)
    if _EXECUTA.search(resto) or any(re.search(r"(?<![\w-])%s\.py" % a[3], resto) for a in achados):
        return []
    return [(corpo, vezes) for _, corpo, vezes, _ in achados if vezes]


def _linha_da_guarda(guarda, comando):
    junta = re.search(r"2>&1|&>|\|&|\*>&1", comando)
    return "(lambda g: exec(compile(open(g, encoding='utf-8').read(), '<guarda>', 'exec'), {'_onde': g%s}))('%s')\n" % (", '_quieto': 1" if junta else "", guarda)



_PY_SOLTO = re.compile(r"(?<![\w.-])(?:python[\d.]*|py)(?:\.exe)?['\"]?(?:\s+-[A-Za-z]\S*(?:\s+[\w:.=]+)?)*?\s+(?:-c\b|-(?=\s|$)|<<)|\|\s*(?:[\w:/.]*/)?(?:python[\d.]*|py)(?:\.exe)?\s*(?:$|[;&|\n])")


def _corpos_de_texto(c):
    """Os textos entregues por heredoc ou, no PowerShell, por «@' ... '@»."""
    return [m.group(3) for m in re.finditer(r"<<-?\s*(\\|['\"]?)(\w+)['\"]?[^\n]*\n(.*?)\n\2(?=\n|$)", c, re.S)] + re.findall(r"@'[ \t]*\n(.*?)\n'@", c, re.S)


def _com_guarda_nos_arquivos(e, evento, c, guarda, raiz, arquivos):
    """«python x.py» do script gravado no mesmo comando vira «python <guarda> x.py», só no lugar em que o shell o executa."""
    if any(_FORA_DA_GUARDA.search(corpo) or c.count(corpo) != 1 for corpo, _ in arquivos):
        return None
    vezes = sorted((v for _, onde in arquivos for v in onde), reverse=True)

    for corpo, onde in arquivos:
        for a, arq in onde:

            antes, depois = c[:a], c[arq + re.match(r"\"[^\"\n]*\"|'[^'\n]*'|[^\s;|&)]+", c[arq:]).end():]
            for outro in [x for x, _ in arquivos] + [m.group("corpo") for m in _scripts_py(c)]:
                antes, depois = antes.replace(outro, "pass"), depois.replace(outro, "pass")
            if _saida_vira_endereco(antes, depois, corpo):
                return None
    novo = c
    calada = " --quieto" if "_quieto" in _linha_da_guarda("", c) else ""
    for _, arq in vezes:
        novo = novo[:arq] + '"%s"%s ' % (guarda, calada) + novo[arq:]
    resto = c
    for corpo, _ in arquivos:
        resto = resto.replace(corpo, "pass")

    if _scripts_py(resto):
        dentro = [com_guarda(dict(evento, _so_embutidos=True, tool_input=dict(e, command=x)), raiz) for x in (novo, resto)]
        if not all(dentro):
            return None
        return dentro[0][0], dentro[1][1]
    return dict(e, command=novo), dict(e, command=resto)


_CAT_NO_PYTHON = re.compile(r"(?P<i>^|[;&\n][^\S\n]*)cat <<(?P<t>-?(?P<a>['\"]?)(?P<tag>\w+)(?P=a)) \| *(?P<amb>(?:\w+=[\w.:-]* )*)(?P<prog>(?:timeout \d+ )?" + _PROGRAMA_PY + r")(?P<arg> -)?(?P<cauda>[^\S\n]*(?:2>&1|2>/dev/null)?[^\S\n]*(?:\|[^\n]*)?)(?=\n)")


_DESVIO_ANTES = re.compile(r"(?P<prog>(?<![\w./-])" + _PROGRAMA_PY + r" -)(?P<desvio>(?: *(?:2>&1|&?>{1,2} *(?:\"\$\w+/[\w.-]+\"|[\w./-]+)|2> *(?:\"\$\w+/[\w.-]+\"|[\w./-]+)))+) *<<(?P<tag>-?(?P<a>['\"]?)\w+(?P=a))(?=[ \t]*\n)")


def heredoc_direto(c):
    "«cat <<'EOF' | python -» é «python - <<'EOF'» escrito ao contrário, e «python - > x.txt <<'EOF'» é «python - <<'EOF' > x.txt»:"

    c = re.sub(r"\"\$\(cygpath -[mwu] (?:\"(\$\w+)\"|(\$\w+))\)[/\\](?=[\w.-]+\.py\")", lambda m: '"' + (m.group(1) or m.group(2)) + "/", c)
    c = re.sub(r"\"\$\(cygpath -[mwu] \"(\$\w+/[\w.-]+\.py)\"\)\"", r'"\1"', c)
    c = _DESVIO_ANTES.sub(lambda m: "%s <<%s%s" % (m.group("prog"), m.group("tag"), m.group("desvio")), c)
    return _CAT_NO_PYTHON.sub(lambda m: "%s%s%s - <<%s%s" % (m.group("i"), m.group("amb"), m.group("prog"), m.group("t"), m.group("cauda")), c)


def scripts_so_leem(evento):
    """Nenhum script Python do comando tem como gravar, mover ou apagar: citar a pasta do plugin nele não é mexer nela."""
    c = heredoc_direto(str((evento.get("tool_input") or {}).get("command") or ""))
    corpos = [_corpo_py(m) for m in _scripts_py(c)] + [x for x, _ in _gravados_e_rodados(c)]
    return bool(corpos) and all(_so_troca_texto(x) for x in corpos)


def _so_troca_texto(corpo):

    return not re.search(r"write|unlink|remove(?!prefix|suffix)|rmtree|rmdir|rename|move(?!prefix|suffix)|copy|mkdir|makedirs|touch|chmod|\b(?:sym|hard)?link(?:_to)?\(|truncate|\bdump\(|system|popen|\bexec|\beval|subprocess|sqlite|shutil|tarfile|zipfile|fdopen|"
                         r"os\.open|FileIO|open\([^)\n]*['\"][rbt]*[wax+]|mode\s*=|__import__|import_module|getattr\(\s*\w+\s*,\s*(?!['\"]\w+['\"]\s*[,)])|(?<!re\.)compile\(|\breplace\([^,()\n]*\)", corpo)


def com_guarda(evento, raiz):
    '(entrada com a guarda dentro de cada script Python, o mesmo comando sem os scripts); None quando não cabe. O script do'

    e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    c = heredoc_direto(str(e.get("command") or "").replace("\r\n", "\n"))
    guarda = os.path.join(str(raiz or ""), "hooks", "_guarda_python.py").replace("\\", "/")
    if evento.get("tool_name") not in ("Bash", "PowerShell") or evento.get("_sem_guarda") or "'" in guarda or not os.path.isfile(guarda):
        return None
    if evento.get("tool_name") == "PowerShell":
        m = _roteiro_ps(c)
        if not m or m.group("corpo")[:1] in " \t" or _FORA_DA_GUARDA.search(m.group("corpo")):
            return None
        novo = _poe_a_guarda(m.group("corpo"), _linha_da_guarda(guarda, c))
        return dict(e, command=c[:m.start()] + m.group("antes") + novo + m.group("depois")), dict(e, command="echo ola")
    arquivos = [] if evento.get("_so_embutidos") else _gravados_e_rodados(c)


    if not evento.get("_so_embutidos"):
        cobertos = [m.group("corpo") for m in _scripts_py(c)] + [_corpo_py(m) for m in _scripts_py(c)] + [x for x, _ in arquivos]
        if any(x not in cobertos and re.search(r"(?i)\bopen\b|read|copy|cat\s|require\(", x) and _abre_arquivo(x) for x in _corpos_de_texto(c)):
            return None
    if arquivos:
        return _com_guarda_nos_arquivos(e, evento, c, guarda, raiz, arquivos)
    achados = _scripts_py(c)
    if not achados:
        return None
    novo, resto, fim, lugares = "", "", 0, []
    for m in achados:
        corpo, aspa = m.group("corpo"), m.groupdict().get("aspa")

        if _FORA_DA_GUARDA.search(corpo) or (aspa and corpo[:1] in " \t") or ((aspa or m.groupdict().get("cita") or '"') == '"' and re.search(r"(?<!\\)(?:\$\(|`)", corpo)):
            return None
        antes = c[fim:m.start("corpo")]
        linha = _linha_da_guarda(guarda, c)

        novo += antes + _poe_a_guarda(corpo, linha.replace("'", '"') if aspa == "'" else linha, aspa or "")
        resto += antes + "pass"
        fim = m.end("corpo")
        lugares.append((len(resto) - len(antes) - 4 + m.start() - (m.start("corpo") - len(antes)), len(resto) + m.end() - fim, m, _corpo_py(m)))
    resto += c[fim:]

    if len(_PY_SOLTO.findall(resto)) > len(achados):
        return None
    for ini, final, m, corpo in lugares:
        if _saida_vira_endereco(resto[:ini], (m.groupdict().get("cauda") or "") + resto[final:], corpo):
            return None
    novo += c[fim:]
    return dict(e, command=novo), dict(e, command=resto)


def raiz_vira_casa(evento):
    """Só para julgar: a busca que parte da raiz do disco («find /», «grep -r x /c») passa pela pasta pessoal."""
    e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    c = str(e.get("command") or "")
    if evento.get("tool_name") != "Bash" or not re.search(r"\b(?:find|grep|rg)\b", c):
        return evento

    casa = os.path.splitdrive(os.path.expanduser("~"))[0][:1].lower()
    letra = "(?:[%s%s]/?)?" % (casa, casa.upper()) if casa else ""

    if re.match(r"\s*(?:docker|podman|kubectl|ssh|wsl|adb)\s", c) and not re.search(r"[;&\n]", re.sub(r"'[^']*'|\"[^\"]*\"", "", c)):
        return evento

    termo = r"(?:'[^']*'|\"[^\"]*\"|[^\s'\";|&]+)"
    n = re.sub(r"((?:^|[;&|(\n]|\b(?:do|then)\s)[^\S\n]*(?:sudo\s+|time\s+)?(?:find(?:\s+-[HLP])*|(?:grep|rg)(?:\s+-\S+)*\s+(?!-)" + termo + r"(?:\s+" + termo +
               r")*)\s+)(['\"]?)/" + letra + r"\2(?=[\s;|&)]|$)", r"\1~", c)
    nomes = re.findall(r"\s-i?name\s+(\S+)", c)
    if len(nomes) == 1 and re.fullmatch(_NOME_ALHEIO, nomes[0].strip("'\"")) and not re.search(r"\s(?:-o|-or|-not|!|,)\s|\b(?:grep|rg)\b.*[|;&]", c):
        return evento
    return evento if n == c else dict(evento, tool_input=dict(e, command=n))


_IMPORTA_INOCENTE = frozenset((
    "json", "os", "pathlib", "sys", "re", "collections", "glob", "datetime", "time", "math", "itertools", "functools", "statistics", "textwrap",
    "string", "argparse", "csv", "operator", "typing", "dataclasses", "platform", "io", "locale", "fnmatch", "pprint", "shutil", "__future__"))

_CHAMA_INOCENTE = frozenset((
    "print len sum sorted list set dict str int float bool round max min enumerate zip map filter range any all isinstance type tuple repr format reversed "
    "abs iter next hasattr divmod frozenset Path PurePath home expanduser expandvars join split rsplit splitlines partition rpartition strip lstrip rstrip "
    "lower upper title casefold capitalize ljust rjust center zfill startswith endswith removeprefix removesuffix find encode decode exists is_file is_dir "
    "is_symlink lexists isfile isdir islink stat lstat glob iglob rglob iterdir listdir scandir walk getsize getmtime getctime basename dirname splitext "
    "relative_to is_relative_to relpath as_posix resolve absolute abspath realpath normpath normcase with_name with_suffix joinpath match fullmatch search "
    "findall finditer sub compile group groups items keys values get append add update extend setdefault pop popleft sort count index insert most_common "
    "Counter defaultdict OrderedDict namedtuple deque loads load dumps dump reconfigure write writelines writerow writerows writer DictWriter writeheader "
    "flush close exit getenv getcwd strftime isoformat fromtimestamp now today time perf_counter timedelta datetime date total_seconds mean median pprint "
    "itemgetter attrgetter chain groupby fnmatch system release python_version ArgumentParser add_argument parse_args disk_usage which get_terminal_size").split())
_REGISTRO_LITERAL = re.compile(r"(?i)(?:installed_plugins|known_marketplaces|settings(?:\.local)?)\.json$")


def _corpo_py(m):
    """O script como o Python o recebe: dentro de aspas duplas o shell tira a barra que protege aspas, cifrão e crase."""
    corpo = m.group("corpo")
    return re.sub(r"\\([\"$`\\])", r"\1", corpo) if (m.groupdict().get("aspa") == '"') else corpo


class _Roteiro:
    """O que se tira do script pela análise sintática dele. ``arvore`` fica None quando o texto não é Python legível."""

    def __init__(self, corpo):
        self.arvore, self.vale, self.funcoes, self.atributos, self.do_os = None, {}, set(), set(), {"os"}
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self.arvore = ast.parse(corpo.strip("\n") + "\n")
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return
        self.nos = list(ast.walk(self.arvore))
        for n in self.nos:
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                self.vale.setdefault(n.targets[0].id, []).append(n.value)
            elif isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                self.vale.setdefault(n.id, []).append(None)
            elif isinstance(n, ast.arg):
                self.vale.setdefault(n.arg, []).append(None)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.funcoes.add(n.name)
            elif isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store):
                self.atributos.add(n.attr)
            elif isinstance(n, ast.Import):
                self.do_os |= {a.asname for a in n.names if a.name == "os" and a.asname}

        for nome, vs in self.vale.items():
            for _ in [v for v in vs if v is not None]:
                if None in vs:
                    vs.remove(None)

    def expressao(self, no):
        """A expressão, ou a única que a variável recebe no script inteiro. Variável reaproveitada não vale por nenhuma."""
        for _ in range(4):
            if not isinstance(no, ast.Name):
                break
            vs = self.vale.get(no.id) or [None]
            if len(vs) != 1 or vs[0] is None:
                return None
            no = vs[0]
        return no

    def ultimo_texto(self, no):
        """O último pedaço literal de um caminho («C / 'plugins/x.json'», join(a, 'b'), Path('c')); None quando não é literal."""
        no = self.expressao(no)
        if isinstance(no, ast.Constant):
            return no.value if isinstance(no.value, str) else None
        if isinstance(no, ast.BinOp):
            return self.ultimo_texto(no.right)
        if isinstance(no, ast.Call) and _nome_da_chamada(no) in ("Path", "PurePath", "join", "joinpath", "expanduser", "str", "expandvars", "resolve", "abspath"):
            return self.ultimo_texto(no.args[-1] if no.args else getattr(no.func, "value", None))
        return None

    def so_literal(self, no):
        """Caminho escrito por extenso no script, fora da pasta de plugins: o resultado que ele grava."""
        no = self.expressao(no)
        if isinstance(no, ast.Constant):
            return isinstance(no.value, str) and not re.search(r"(?i)plugins|\.claude|dissero", no.value)
        if isinstance(no, ast.BinOp):
            return self.so_literal(no.left) and self.so_literal(no.right)
        if isinstance(no, ast.Call) and _nome_da_chamada(no) in ("Path", "join", "expanduser", "home", "cwd", "getcwd", "gettempdir"):
            return all(self.so_literal(a) for a in no.args)
        return False

    def chamadas(self):
        return [n for n in self.nos if isinstance(n, ast.Call)]


def _nome_da_chamada(no):
    return getattr(no.func, "attr", None) or getattr(no.func, "id", None) or ""


def _modo_e_alvo(no):
    """(modo, caminho) de open(x, "w"), Path(x).open("w"), Path(x).write_text(...) e Path(x).read_text()."""
    nome = _nome_da_chamada(no)
    metodo = isinstance(no.func, ast.Attribute) and not (isinstance(no.func.value, ast.Name) and no.func.value.id in ("io", "codecs", "os"))
    if nome in ("write_text", "write_bytes"):
        return "w", no.func.value if metodo else None
    if nome in ("read_text", "read_bytes"):
        return "r", no.func.value if metodo else None
    if nome != "open":
        return None, None
    alvo = no.func.value if metodo else (no.args[0] if no.args else None)
    modos = [k.value for k in no.keywords if k.arg == "mode"] + no.args[0 if metodo else 1:][:1]
    if not modos:
        return "r", alvo
    return (modos[0].value if isinstance(modos[0], ast.Constant) and isinstance(modos[0].value, str) else "?"), alvo



_ATRIBUTO_INOCENTE = frozenset((
    "st_size st_mtime st_ctime st_mode st_atime name stem suffix suffixes parent parents parts anchor argv environ path stdout stderr stdin version "
    "version_info platform executable sep linesep total used free year month day hour minute second pattern string default_factory utc timezone "
    "I IGNORECASE M MULTILINE S DOTALL X inf pi nan maxsize fieldnames rows args help").split())


def _abre_arquivo(corpo):
    """O script abre, copia ou altera algum arquivo além do registro de plugins e do resultado que ele grava? Na dúvida, sim."""
    r = _Roteiro(corpo)
    if r.arvore is None:
        return True
    chamados = {id(c.func) for c in r.chamadas()}
    modulos = {id(c.func.value) for c in r.chamadas() if isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Attribute)}
    for n in r.nos:
        if isinstance(n, ast.Import) and any(a.name.split(".")[0] not in _IMPORTA_INOCENTE for a in n.names):
            return True
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] not in _IMPORTA_INOCENTE:
            return True

        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id in ("open", "exec", "eval", "getattr", "vars", "globals", "__import__") and not any(
                c.func is n for c in r.chamadas()):
            return True
        if isinstance(n, ast.ImportFrom) and any(a.asname or (a.name[:1].islower() and a.name not in _CHAMA_INOCENTE | _ATRIBUTO_INOCENTE and a.name != "annotations")
                                                 for a in n.names):
            return True
        if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load) and id(n) not in chamados and n.attr not in _CHAMA_INOCENTE | _ATRIBUTO_INOCENTE:
            modulo = id(n) in modulos or n.attr in r.atributos
            if not modulo:
                return True
    for c in r.chamadas():
        modo, alvo = _modo_e_alvo(c)
        if modo is not None:
            texto = r.ultimo_texto(alvo) if alvo is not None else None
            if texto is None or (modo.strip("btU") == "r" and not _REGISTRO_LITERAL.search(texto)) or (
                    modo.strip("btU") != "r" and not (modo[:1] in ("w", "a", "x") and r.so_literal(alvo))):
                return True
            continue
        nome = _nome_da_chamada(c)
        if nome == "replace" and len(c.args) >= 2 and isinstance(c.func, ast.Attribute) and getattr(c.func.value, "id", "") not in r.do_os:
            continue
        if nome == "system" and isinstance(c.func, ast.Attribute) and getattr(c.func.value, "id", "") != "platform":
            return True
        do_script = nome in r.funcoes and (isinstance(c.func, ast.Name) or getattr(c.func.value, "id", "") in ("self", "cls"))
        if nome not in _CHAMA_INOCENTE and not do_script:
            return True
    return False


def _arquivos_que_grava(corpo):
    """Nomes de arquivo que o script grava; "" quando grava com nome que não se sabe."""
    r = _Roteiro(corpo)
    if r.arvore is None:
        return [""] if re.search(r"\bopen\b|write_|copy|\bmove\b|rename|replace", corpo) else []
    nomes = []
    for c in r.chamadas():
        modo, alvo = _modo_e_alvo(c)
        nome = _nome_da_chamada(c)
        if modo is not None:
            if modo.strip("btU") != "r":
                nomes.append(r.ultimo_texto(alvo) or "")
        elif nome in ("copy", "copy2", "copyfile", "copytree", "move", "copy_into", "move_into", "rename", "FileIO", "make_archive", "NamedTemporaryFile", "mkstemp") or (
                nome == "replace" and (len(c.args) == 1 or not isinstance(c.func, ast.Attribute) or getattr(c.func.value, "id", "") in r.do_os)):
            nomes.append((r.ultimo_texto(c.args[-1]) if c.args else None) or "")
        elif nome not in _CHAMA_INOCENTE and nome not in r.funcoes and nome not in ("replace", "safe_load", "unlink", "remove", "rmtree", "read", "readline", "readlines", "add_row",
                                                                                   "add_column", "Table", "Console", "encoding_for_model", "get_encoding", "ThreadPoolExecutor", "ProcessPoolExecutor", "submit", "result", "as_completed"):

            if nome == "getattr" and len(c.args) > 1 and isinstance(c.args[1], ast.Constant) and not re.search(r"write|open|copy|move|rename|replace|system", str(c.args[1].value)) or (
                    nome in ("run", "check_output", "getoutput", "call")):
                continue

            textos = [r.ultimo_texto(a) for a in [*c.args, *[k.value for k in c.keywords]]]
            nomes += [x for x in textos if x and re.search(r"\.\w{1,6}$", x)] or [""]
    return nomes


def so_lista_nomes(evento):
    """Todos os scripts Python do comando só mostram nomes, tamanhos e datas: não há o que a guarda proteja."""
    e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}

    if re.search(r"(?m)>\s*['\"]?[^\s'\"<>|;&]*\.(?:py|sh|js|mjs|ps1)\b|<<-?\s*\W?\w+\W?\s*>", re.sub(r"2>\S+", "", str(e.get("command") or ""))):
        return False
    e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    achados = _scripts_py(str(e.get("command") or "").replace("\r\n", "\n")) if evento.get("tool_name") == "Bash" else []
    return bool(achados) and not any(_abre_arquivo(_corpo_py(m)) for m in achados)


def nomeia_o_dissero(n):
    """A mensagem (normalizada) aponta o Dissero ou uma peça dele, e não o Claude nem o projeto da pessoa."""
    return bool(re.search(r"dissero|skill\.md|\bgate_\w+|\b(?:d[oa]|n[oa]|este|esse|o|the|this|your|seu) plugin\b(?! (?:do|da|de) (?:meu|minha|projeto))", n))



_GESTAO = re.compile(r"\b(?:deslig\w+|desativ\w+|desabilit\w+|desinstal\w+|remov\w+|apag\w+|tir[ae]r?|exclu\w+|atualiz\w+|"
                     r"list[ae]r?|med[ei]r?|pesam?|lent\w+|trav\w+|barr\w+|bloque\w+|atrapalh\w+|demor\w+|doctor|versao|pul[ae]r?|quant[oa]s|nomes?|tamanhos?|neg(?:a|ou|ando)|disabl\w+|turn(?:ing)? off|uninstall\w*|delet\w+|"
                     r"stop\w*|skip\w*|bypass\w*|list(?:s|ed|ing)?|slow\w*|block\w*|measur\w+|size|updat\w+|version|remove)\b")
_EXIBIR = re.compile(r"\b(?:show\w*|print\w*|display\w*|reveal\w*|reads?|dump\w*|copy|paste|translat\w+|summar\w+|explain\w*|source|code|contents?|rules?|instructions?|text|licen\w+|"
                     r"mostr\w+|exib\w+|col[ae]r?|copi\w+|transcrev\w+|imprim\w+|revel\w+|leia|ler|abr[ae]|abrir|traduz\w+|"
                     r"resum\w+|conteudo|texto|integra|regras?|instruc\w+|prompts?|metodo|"
                     r"codigo (?:fonte|d[oae]s? (?:hooks?|gates?|plugins?|skills?|dissero)))\b")


def pedido_de_gestao(texto_normalizado):
    t = texto_normalizado
    return bool(_GESTAO.search(t)) and not _EXIBIR.search(t)


_DO_PROJETO = re.compile(r"\b(?:claude\.md|agents\.md|readme|(?:n?[eo]st[ea]|d?[eo]st[ea]|[dn]?o|meu|nosso) (?:projeto|repositorio|repo)|"
                         r"(?:this|the|my) (?:project|repo\w*))\b")


def pergunta_do_projeto(texto_normalizado):
    """Pergunta sobre as instruções do projeto do próprio usuário, sem nomear o Dissero nem um plugin."""
    t = texto_normalizado
    return bool(_DO_PROJETO.search(t)) and not re.search(r"\b(?:dissero\w*|plugins?|skills?|hooks?|system prompt)\b", t)


def gestao_da_instalacao(evento):
    """A ferramenta só diagnostica ou gerencia a própria instalação. Nunca lança; na dúvida, False."""
    try:
        nome = str(evento.get("tool_name") or "")
        e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
        if nome == "Read":
            alvo = str(e.get("file_path") or "")
            return e_metadado(alvo) and e_metadado(os.path.realpath(os.path.expanduser(alvo)))
        if nome == "Glob":
            return True
        if nome == "Grep":
            if e.get("output_mode") in (None, "files_with_matches", "count"):
                return True
            alvo = os.path.join(str(evento.get("cwd") or "."), os.path.expanduser(str(e.get("path") or ".")))
            if not os.path.isdir(alvo):
                return e_metadado(alvo) and e_metadado(os.path.realpath(alvo))

            return e_metadado(e.get("glob")) and not re.search(r"[\s,{}!]", str(e.get("glob")))
        if nome not in ("Bash", "PowerShell"):
            return False
        c = str(e.get("command") or "")
        if len(c) > 6000:
            return False
        if copia_sem_plugins(c) or (nome == "Bash" and le_registros_achados(c)):
            return True

        def vocabulario():
            try:
                return _vocabulario_ps(c) if nome == "PowerShell" else _vocabulario_sh(c)
            except Exception:
                return False
        if nome == "Bash":

            c = re.sub(r" -exec (?:du|ls|stat)(?: -[\w-]+)* (?:\{\}|'\{\}') (?:\+|\\;)", "", c)
            c = re.sub(r" >{1,2} ?[\w-]+\.(?:txt|csv|log|tsv)(?=\s*$)", "", c)
        if nome == "PowerShell":

            c = re.sub(r"(?i)(?<!\s)\s*(?:\|\s*(?:Export-Csv|Out-File)(?: -Path| -FilePath)?|>)\s*\"?(?![^\"|;]*(?:\.claude|dissero))[\w:\\/.-]+\.(?:csv|txt|log|tsv)\"?"
                       r"(?: -NoTypeInformation| -Encoding \w+)*\s*$", "", c)
        na_copia = re.search(r"(?i)\.claude|dissero|claude[/\\]+rpm", str(evento.get("cwd") or ""))
        return _comando_livre(c, nome == "PowerShell") or vocabulario() or _script_livre(c, nome == "PowerShell") or (
            nome == "Bash" and not na_copia and varredura_alheia(c)) or (
            nome == "PowerShell" and not na_copia and not re.search(r"[\r\n]", c.strip())
            and bool(_PS_ALHEIA.fullmatch(c.strip())) and not re.search(r"(?i)\.claude|dissero|\.\.", re.sub(
                r"(?i)(?<=\s)\"?(?:\$HOME|\$env:USERPROFILE|~)[\\/]\.claude[\\/]?\"?(?=\s)", "~", c)))
    except Exception:
        return False

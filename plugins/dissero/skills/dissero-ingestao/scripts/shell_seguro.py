#!/usr/bin/env python3
'shell_seguro.py — a citação única de caminho (ou outro valor) nos comandos que o método IMPRIME.'
















































import re



FRASE_MARCADOR = ("Troque cada <marcador> pelo valor entre aspas simples; se o valor tiver apóstrofo, "
                  "escreva-o como '\\'' (no bash).")


RX_MARCADOR = re.compile(r"<(?=[^\W\d_]|\.\.\.|…)[^<>\n]*>")



_RX_DUPLA_INSEGURA = re.compile(r'[$`"]|\\\\|\\$|\\\n')


def citar(valor):
    """O valor como uma palavra do bash, literal (veja o cabeçalho do módulo)."""
    s = str(valor)
    if "'" not in s:
        return "'" + s + "'"
    if not _RX_DUPLA_INSEGURA.search(s):
        return '"' + s + '"'
    return "'" + s.replace("'", "'\\''") + "'"


_RX_APOSTROFO_PS = re.compile("(['‘’‚‛])")


def citar_powershell(valor):
    """O valor como uma palavra literal do PowerShell (veja o cabeçalho do módulo)."""
    return "'" + _RX_APOSTROFO_PS.sub(r"\1\1", str(valor)) + "'"


_RX_NU_SEGURO = re.compile(r"[A-Za-z0-9_./:@%+,=-]+")


def citar_partes(valor):
    'O valor com marcador dentro (`<pasta do caso>/CONSELHO_STATUS.json`) como UMA palavra do bash:'



    s = str(valor)
    if not RX_MARCADOR.search(s):
        return citar(s)
    out = []
    pos = 0
    for m in RX_MARCADOR.finditer(s):
        fixo = s[pos:m.start()]
        if fixo:
            out.append(fixo if _RX_NU_SEGURO.fullmatch(fixo) else citar(fixo))
        out.append(m.group(0))
        pos = m.end()
    fixo = s[pos:]
    if fixo:
        out.append(fixo if _RX_NU_SEGURO.fullmatch(fixo) else citar(fixo))
    return "".join(out)


def com_frase_marcador(texto):
    """O texto com `FRASE_MARCADOR` no fim quando ele tem marcador e ainda não traz a frase."""
    s = str(texto)
    if FRASE_MARCADOR in s or not RX_MARCADOR.search(s):
        return s
    return s.rstrip() + ("\n  " if "\n" in s.rstrip() else " ") + FRASE_MARCADOR


def codigo(comando):
    """O comando em código Markdown inline, com o delimitador que a crase do caminho não fecha."""
    s = str(comando)
    corridas = [len(m) for m in re.findall(r"`+", s)]
    if not corridas:
        return "`" + s + "`"
    cerca = "`" * (max(corridas) + 1)
    return cerca + " " + s + " " + cerca








_ANSI_C_SIMPLES = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
                   "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?"}


def _ansi_c(s, k):
    """(texto decodificado, posição depois da aspa de fecho) do «$'...'» que abre em s[k]; None se não fecha."""
    out, k = [], k + 2
    while k < len(s):
        c = s[k]
        if c == "'":
            return "".join(out), k + 1
        if c == "\\" and k + 1 < len(s):
            n = s[k + 1]
            m = re.match(r"x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|([0-7]{1,3})|c(.)", s[k + 1:])
            if n in _ANSI_C_SIMPLES:
                out.append(_ANSI_C_SIMPLES[n])
                k += 2
            elif m:
                h = m.group(1) or m.group(2) or m.group(3)
                try:
                    out.append(chr(int(h, 16)) if h else chr(int(m.group(4), 8)) if m.group(4)
                               else chr(ord(m.group(5)) & 0x1F))
                except (ValueError, OverflowError):
                    pass
                k += 1 + m.end()
            else:
                out.append(c + n)
                k += 2
            continue
        out.append(c)
        k += 1
    return None


def palavra_bash(t):
    """A palavra do shell POSIX depois da remoção de aspas e escapes do bash (o que o programa recebe)."""
    s, out, aspa, k = str(t or ""), [], None, 0
    while k < len(s):
        c = s[k]
        if aspa == "'":
            if c == "'":
                aspa = None
            else:
                out.append(c)
            k += 1
            continue
        if c == "\\" and k + 1 < len(s):
            n = s[k + 1]
            if aspa is None or n in "\"\\$`\n":
                if n != "\n":
                    out.append(n)
                k += 2
                continue
        if aspa is None and c == "$" and k + 1 < len(s) and s[k + 1] in "'\"":
            if s[k + 1] == "'":
                r = _ansi_c(s, k)
                if r is not None:
                    out.append(r[0])
                    k = r[1]
                    continue
            else:
                aspa, k = '"', k + 2
                continue
        if aspa == '"':
            if c == '"':
                aspa = None
            else:
                out.append(c)
        elif c in "\"'":
            aspa = c
        else:
            out.append(c)
        k += 1
    return "".join(out)

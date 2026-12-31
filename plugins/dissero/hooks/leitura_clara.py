'Fora de sessão e caso do Dissero, só se barra o comando que aponta com clareza para a cópia instalada (22/12/2026).'












import fnmatch
import glob
import os
import re
import shlex
import time


_SO_NOMES = frozenset((
    "ls dir vdir tree du stat file test [ [[ cd pushd popd echo printf mkdir rmdir basename dirname realpath readlink which type command export set unset "
    "local declare wc md5sum sha1sum sha256sum cksum claude cygpath true false date sleep wait exit return read for while until if case shift trap "
    "gh glab hash jobs kill ps tasklist hostname whoami uname printenv alias "

    "get-childitem gci get-item gi test-path resolve-path rvpa split-path join-path write-host write-output write measure-object measure select-object select "
    "sort-object sort where-object where foreach-object foreach format-table ft format-list fl format-wide out-null out-string out-host get-filehash get-date "
    "group-object group convertto-json convertfrom-json new-object get-acl getfacl lsattr namei explorer set-clipboard clip get-process get-command gcm set-location sl get-location gl pwd push-location pop-location param function").split())
_SO_NO_BASH, _SO_NO_PS = _SO_NOMES - {"sort"}, _SO_NOMES - {"type"}

_MEXEM = frozenset((
    "cat tac head tail less more bat nl od xxd hexdump strings base64 sed awk gawk grep egrep fgrep rg ag cut tr sort uniq diff cmp jq cp mv rm ln tar zip 7z gzip "
    "rsync scp dd tee install chmod chown touch truncate shred patch vim vi nano code notepad open start explorer curl source . sh bash zsh python python3 py node "
    "perl ruby php pandoc iconv "
    "get-content gc type copy-item copy cpi move-item move mi remove-item del erase rd ri rename-item ren rni set-content sc add-content ac clear-content clc "
    "select-string sls compress-archive invoke-item ii out-file import-csv robocopy xcopy").split())
_LEVAM_PASTA = frozenset("cp mv rm tar zip 7z rsync scp chmod chown robocopy xcopy copy-item copy cpi move-item move mi remove-item del erase rd ri rename-item ren rni compress-archive ln".split())
_BUSCAM = frozenset("grep egrep fgrep rg ag select-string sls".split())
_COM_PADRAO = frozenset("grep egrep fgrep rg ag sed awk gawk jq perl".split())
_ANTES = frozenset("sudo nohup time timeout command builtin exec env nice stdbuf do then else elif if while until ! { winpty".split())
_REGISTROS = frozenset(("plugin.json", "marketplace.json", "hooks.json", ".mcp.json"))
_REGISTROS_T = tuple(sorted(_REGISTROS))
_CASCAS = frozenset("sh bash zsh dash ksh eval".split())
_ROTEIROS = re.compile(r"^(?:python[\d.]*|py|node|bun|deno|perl|ruby|php)$")
_MARCA = "\x00"
_VEIO, _LARGO = "\x04", "\x05"
_REG = "\x10"
_NOME = "\x14"
_LIMPO = "\x15"
_BARRA = "\x16"
_SINAIS = "\x04\x05\x10\x11\x14\x15\x16"
_FLUXO = "\x11"
_SUB = re.compile("\x06(\\d+)\x07")
_PENDENTE = "\x0f"
_COM_VALOR = {
    "timeout": "-s -k --signal --kill-after", "nice": "-n", "env": "-u -C -S", "stdbuf": "-i -o -e", "sudo": "-u -g -h -p", "time": "-f -o", "exec": "-a",
    "grep": "-m -A -B -C -e -f -D -d --max-count --regexp --file --include --exclude --exclude-dir --color",
    "rg": "-m -A -B -C -e -f -g -t -T -j -M -d -r --glob --iglob --type --type-not --max-count --max-depth --regexp --sort --threads",
    "jq": "--indent --tab", "sed": "-e -f -l", "awk": "-F -v -f"}
_COM_VALOR.update({"egrep": _COM_VALOR["grep"], "fgrep": _COM_VALOR["grep"], "ag": _COM_VALOR["rg"], "gawk": _COM_VALOR["awk"]})
_ALTERA_NO_PS = re.compile(r"(?i)remove-item|\b(?:ri|rm|del|erase|rd|mv|move|mi|cp|copy|cpi|sc|clc)\b|set-content|clear-content|move-item|copy-item|rename-item|compress-archive")
_COPIA_NO_TEXTO = re.compile(r"(?i)plugins[\\/]+(?:cache|marketplaces|\.trash[\\/]+[^\\/\s'\"]+)[\\/]+(?:[\w.-]+[\\/]+)?[\w.-]*dissero|claude[\\/]+rpm[\\/]+(?:[\w.-]+[\\/]+)*plugin_\w|"
                             r"['\"]cache['\"][^\n]{0,40}['\"][\w.-]*dissero")
_MUDA = re.compile(r"['\"][rb+]*[wax][b+]*['\"]|(?i:write|append|chmod|symlink|utimes|dump\(|rmtree|unlink|remove|rename|truncate)")
_LE_NO_PS = re.compile(r"(?i)\.OpenText|\.OpenRead|\.CopyTo\(|\.MoveTo\(|\.Delete\(|CreateFromDirectory|\|\s*(?:%|foreach(?:-object)?)\s+(?:delete|opentext)\b")
_DO_REGISTRO = re.compile(r"install(?:Path|Location)|(?:installed_plugins|known_marketplaces)\.json")
_ABRE_O_DELE = re.compile(r"(?:open|read\w*|cp\w*|rm\w*|copy\w*|Path)\([^\n]{0,90}install(?:Path|Location)")
_DO_DISSERO = re.compile(r"(?i)(?:installed_plugins|known_marketplaces)\.json[^\n]*\|\s*grep\s+(?:-\w+\s+)?['\"]?dissero|dissero@dissero|\.dissero\.install|['\"]dissero['\"]\]\s*(?:\[\d\])?\s*(?:\[['\"]|\.)install|plugins[\\/]+(?:cache|marketplaces)[\\/]+(?:[\w.-]+[\\/]+)?[\w.-]*dissero")
_ABRE = re.compile(r"(?i)\bopen\b|rmtree|copytree|make_archive|getline|\bread|\bcopy|\bcp|\bmove\b|\brename|\bunlink|\bremove|\brm|\bwrite|\bexec|\bsystem|\bload|\brequire\s*\(\s*[^\x22\x27\s)]|\brequire\s*\(\s*[\x22\x27](?:[./~]|[a-z]:)|\bfile_get|\bslurp|\bappend|\bcreate(?:Read|Write)Stream|\bchmod|\bsymlink|\butimes|<\$?\w+>")


_HEREDOC = re.compile(r"(?P<linha>(?<![^\n])[^\n]*?)<<-?[ \t]*(?:\\|(?P<a>['\"]?))(?P<tag>\w+)(?:(?P=a))?(?P<resto>[^\n]*)\n(?P<corpo>(?:.*?\n)??)[ \t]*(?P=tag)(?=\s*(?:\n|$|\)))", re.S)


class _Duvida(Exception):
    pass


class _Clara(Exception):
    pass


def _expressao(c):
    """PowerShell: «$b + "/x"», «"a/{0}" -f "b"» e «("a")» viram a palavra que resultam, numa tupla; ou None."""
    peca = r"(?:\"[^\"]*\"|'[^']*'|\$(?:env:)?\w+)"
    m = re.fullmatch(r"\s*(\"[^\"]*\"|'[^']*')\s+-f\s+(%s)\s*" % peca, c)
    if m:
        return (re.sub(r"\{0\}|\s*\|&\s*0\s*;\s*", lambda _: m.group(2).strip("\"'"), m.group(1).strip("\"'")),)
    if re.fullmatch(r"\s*%s(?:\s*\+\s*%s)*\s*" % (peca, peca), c):
        return ("".join(x.strip("\"'") for x in re.findall(peca, c)),)
    return None


def _sem_comentario(c):
    """O texto sem os comentários do shell. O apóstrofo de um comentário não abre aspa."""
    novo, aspa, i = [], "", 0
    while i < len(c):
        x = c[i]
        if x == "\\" and aspa != "'" and i + 1 < len(c):
            novo.append(c[i:i + 2])
            i += 2
            continue
        if aspa:
            aspa = "" if x == aspa else aspa
        elif x in "'\"":
            aspa = x
        elif x == "#" and (i == 0 or c[i - 1] in " \t\n;&|()<>"):
            fim = c.find("\n", i)
            if fim < 0:
                break
            i = fim
            continue
        novo.append(x)
        i += 1
    return "".join(novo)


def _substituicao(c):
    """A primeira «$(...)», crase ou «<(...)» fora de aspa simples: (início, fim, o comando de dentro), ou None."""
    aspa, i = "", 0
    while i < len(c):
        x = c[i]
        if x == "\\" and aspa != "'":
            i += 2
            continue
        if aspa == "'":
            aspa = "" if x == "'" else aspa
        elif x == "'" and not aspa:
            aspa = "'"
        elif x == '"':
            aspa = "" if aspa else '"'
        elif x == "`":
            fim = c.find("`", i + 1)
            return (i, fim + 1, c[i + 1:fim]) if fim > 0 else None
        elif c[i:i + 2] == "$(" or not aspa and c[i:i + 2] in ("<(", ">("):
            fundo, dentro, j = 0, "", i + 1
            while j < len(c):
                y = c[j]
                if y == "\\" and dentro != "'":
                    j += 2
                    continue
                if dentro:
                    dentro = "" if y == dentro else dentro
                elif y in "'\"":
                    dentro = y
                elif y == "(":
                    fundo += 1
                elif y == ")":
                    fundo -= 1
                    if not fundo:
                        return i, j + 1, c[i + 2:j]
                j += 1
            return None
        i += 1
    return None


def _tira_heredocs(c):
    """(comando sem os corpos de heredoc, [(linha que o recebe, corpo, se o shell expande o corpo)])."""
    corpos = []
    rx = _HEREDOC
    while True:
        m = rx.search(c)
        if not m or len(corpos) > 30:
            return c, corpos
        corpos.append((m.group("linha") + " " + m.group("resto"), m.group("corpo"), not m.group("a") and "\\" not in m.group()[len(m.group("linha")):][:6]))
        c = c[:m.start()] + m.group("linha") + " " + m.group("resto") + c[m.end():]


_ESCAPADO = {"\\(": "\x01", "\\)": "\x02", "\\;": "\x03", "'('": "\x01", "')'": "\x02", "';'": "\x03", '"("': "\x01", '")"': "\x02", '";"': "\x03"}


def _palavras(c):
    """Lista de comandos simples: cada um é (palavras, separador que veio antes, [(sinal, destino)])."""
    for a, b in _ESCAPADO.items():
        c = c.replace(a, " %s " % b)
    lx = shlex.shlex(c.replace("\\\n", " ").replace("\n", " ; "), posix=True, punctuation_chars=";|&<>()")
    lx.whitespace_split, lx.commenters = True, ""
    try:
        toks = list(lx)
    except ValueError as e:
        raise _Duvida(str(e))
    saida, atual, antes, desvios, i = [], [], "", [], 0
    while i < len(toks):
        t = toks[i]
        if t and not t.strip(";|&<>()"):
            if re.fullmatch(r"&?[<>]{1,2}&?|<<<|<>|>\|", t):
                if atual and atual[-1].isdigit():
                    atual.pop()
                if i + 1 < len(toks) and toks[i + 1].strip(";|&<>()"):
                    desvios.append((t, toks[i + 1]))
                    i += 1
            else:
                if atual or desvios:
                    saida.append((atual, antes, desvios))
                    antes = ""
                atual, desvios, antes = [], [], antes + t
        else:
            atual.append(t)
        i += 1
    if atual or desvios:
        saida.append((atual, antes, desvios))
    return saida


def _funcoes(c):
    """(comando sem as funções que ele define, {nome: corpo}). A função só conta quando é chamada."""
    achadas = {}
    for _ in range(20):
        m = re.search(r"(?:^|(?<=[;&\n{ ]))(?:function\s+([\w-]+)\s*(?:\(\s*\))?|([\w-]+)\s*\(\s*\))\s*\{(?=\s)", c)
        if not m:
            break
        fundo, aspa, j = 1, "", m.end()
        while j < len(c) and fundo:
            x = c[j]
            if x == "\\" and aspa != "'":
                j += 1
            elif aspa:
                aspa = "" if x == aspa else aspa
            elif x in "'\"":
                aspa = x
            elif x in "{}":
                fundo += 1 if x == "{" else -1
            j += 1
        if fundo:
            break
        achadas[m.group(1) or m.group(2)] = ([], c[m.end():j - 1])
        c = c[:m.start()] + " : " + c[j:]
    return c, achadas


def _existe_sob(pasta, partes):
    'Se algum arquivo da pasta casa com as partes do curinga, sem distinguir maiúsculas: no Linux, «readme.md» em minúsculas'

    if os.name == "nt":
        return bool(glob.glob(pasta + "/" + "/".join(partes)))
    alvo = partes[0].lower()
    try:
        with os.scandir(pasta) as itens:
            casam = [(n.path, len(partes) > 1 and n.is_dir()) for n in itens if fnmatch.fnmatchcase(n.name.lower(), alvo)
                     and (not n.name.startswith(".") or alvo.startswith("."))]
    except OSError:
        return False
    return bool(casam) if len(partes) == 1 else any(_existe_sob(p, partes[1:]) for p, e_pasta in casam if e_pasta)


class _Leitor:
    'Segue o dado: um endereço só conta para o programa que o recebe, escrito, em variável, pelo cano, por «$(...)», por xargs,'


    so_lista = False

    def __init__(self, raizes, cwd, casa, ps=False):
        self.ps = ps
        self.lista = False
        self.reais = {r.replace("\\", "/").rstrip("/").lower(): r for r in raizes if r}
        self.raizes = list(self.reais)
        self.casa = casa.replace("\\", "/").rstrip("/")
        self.cwd = self.anterior = self._inteiro(str(cwd or "."))
        self.perdido = None
        self.inicio, self.da_entrada, self.proximo = self.cwd, False, [_MARCA]
        self.pastas, self.pilha = [], []
        self.vars = {"HOME": [self.casa], "USERPROFILE": [self.casa], "PWD": [self.cwd], "CLAUDE_PROJECT_DIR": [self.cwd]}
        self.vars.update({k.lower(): v for k, v in list(self.vars.items())} if ps else {})
        if self.raizes:
            self.vars["CLAUDE_PLUGIN_ROOT"] = [self.raizes[0]]
        self.ultimo = [_MARCA]
        self.larga = False
        self.do_dissero = False
        self.registro = False
        self.vizinha = False
        self.entrada, self.saida, self.total = frozenset(), frozenset(), frozenset()
        self.arquivos = {}
        self.funcoes, self.subs, self.pendente, self.citou = {}, [], "", False


    def _inteiro(self, p):
        p = p.replace("\\", "/")
        m = re.match(r"^/([a-zA-Z])(/|$)(.*)", p)
        if m:
            p = m.group(1) + ":/" + m.group(3)
        return os.path.normpath(p).replace("\\", "/")

    def _cheio(self, p):
        return self._inteiro(p if re.match(r"[a-zA-Z]:|[\\/]", p) else self.cwd + "/" + p)

    def _marca(self, sinais):
        return _MARCA + "".join(sorted(sinais))

    def _sinais(self, v):
        'O que se sabe de um valor desconhecido. Só é endereço o que está no começo da palavra e vai até o fim dela ou até uma'

        if _MARCA not in v:
            return frozenset()
        antes = v.split(_MARCA)[0]
        if antes:
            onde = self.lugar(antes.rsplit("/", 1)[0] or "/" if "/" in antes else self.cwd)[0]
            if not onde or not antes.endswith("/") and "/" in antes and onde == "acima" and _NOME not in v:
                return frozenset()
            sinais = frozenset(x for x in (_VEIO, _LARGO) if x in v)
            return sinais | ({_LARGO} if _NOME in v and onde == "acima" else {_VEIO} if _NOME in v else frozenset())
        m = re.match("\x00([%s]*)" % _SINAIS, v)
        resto = v[m.end():]
        proprios = frozenset(m.group(1))
        colado = _BARRA in proprios or _VEIO in proprios and _NOME not in proprios and re.match(r"[\w-]*(?:\.\w{1,5}$|/)", resto)
        proprios -= {_BARRA}
        if resto and not colado and not re.match(r"[/*\\]|\.(?:FullName|PSPath|Path|ProviderPath|Definition|Group|Directory\w*|PSParentPath)", resto):
            return frozenset()
        if _NOME in proprios or not proprios and v[m.end():m.end() + 1] != "/" and self.da_entrada:
            onde, extenso = self.lugar(self.cwd) if self.perdido is None else ("", False)
            if onde:
                proprios |= {_VEIO} if extenso and onde != "acima" else {_LARGO}
        if _REG in proprios and not re.fullmatch(r"(?:\.(?:FullName|PSPath))?", resto):
            proprios -= {_REG}
        return proprios - {_LIMPO, _FLUXO} | ({_VEIO} if self.do_dissero and _LIMPO not in proprios else frozenset())

    def _suspeito(self, sinais, prog=""):
        """Um programa que abre, copia ou muda recebe um endereço desconhecido com estes sinais."""
        if _REG in sinais and prog and prog not in _LEVAM_PASTA and prog not in ("sed", "tee", "truncate", "shred", "touch", "set-content", "add-content", "clear-content"):
            return False
        if _VEIO in sinais:
            return True
        if _NOME in sinais and _LARGO not in sinais:
            return False
        if _LARGO in sinais:
            self.larga = self.lista = True
        return False

    def _do_ambiente(self, nome):
        """A variável que já vinha do ambiente e guarda a pasta da cópia («$env:MINHA_RAIZ»). As outras, como APPDATA, seguem sem valor."""
        v = "" if nome.upper() in ("OLDPWD", "PWD") else os.environ.get(nome, "") or os.environ.get(nome.upper(), "")
        v = v.replace("\\", "/").rstrip("/")
        return [v] if re.match(r"(?:[a-zA-Z]:)?/[^;:]*$", v) and self.lugar(v)[0] in ("dentro", "raiz") else None

    def _opera(self, nome, achado, op):
        """«${d##*/}», «${f%.md}», «${P:-padrão}» sobre os valores conhecidos."""
        m = re.match(r"(:?[-=+?]|[#%]{1,2}|[/^,]{1,2})(.*)", op, re.S)
        sinal, texto = m.groups()
        if sinal.strip(":") in ("-", "=", "+"):
            if sinal.endswith("="):
                self.vars[nome] = achado or [texto]
            return achado or [texto]
        if sinal[0] not in "#%":
            return [v.replace(_REG, "") for v in achado or []]
        novos = []
        for v in achado or []:
            if _MARCA in v:
                novos.append(_MARCA if (sinal, texto) == ("##", "*/") else v.replace(_REG, ""))
                continue
            cortes = range(len(v) + 1) if sinal in ("#", "%%") else range(len(v), -1, -1)
            corte = next((k for k in cortes if fnmatch.fnmatchcase(v[:k] if sinal[0] == "#" else v[k:], texto)), None)
            novos.append(v if corte is None else v[corte:] if sinal[0] == "#" else v[:corte])
        return novos

    def valores(self, palavra):
        """Endereços possíveis de uma palavra; _MARCA onde o valor não se conhece."""
        prontos = [palavra]
        for _ in range(5):
            novos = []
            for p in prontos:
                m = re.search(r"\$\{(?:env:)?(\w+|@)(?:\[[^\]]*\])?((?::?[-=+?]|[#%/^,]{1,2})[^}]*)?\}|\$(?:env:)?(\w+|[@*])", p)
                if not m:
                    novos.append(p)
                    continue
                nome = (m.group(1) or m.group(3)).replace("*", "@")
                achado = self.ultimo if nome == "_" else self.vars.get(nome) or self.vars.get(nome.lower()) or self._do_ambiente(nome)
                achado = self._opera(nome, achado, m.group(2)) if m.group(2) else achado
                for v in (achado or [_MARCA])[:40]:
                    novos.append(p[:m.start()] + v + p[m.end():])
            prontos = novos[:80]
        return [self.casa + p[1:] if re.match(r"~(?:[\\/]|$)", p) else p for p in prontos]

    def lugar(self, p, escreve=False):
        """«dentro»/«raiz»/«acima» em relação à cópia, e se foi escrito por extenso; ("", False) quando não tem a ver."""
        if p and _MARCA in p:

            m = _COPIA_NO_TEXTO.search(p)
            return ("dentro", True) if m and (escreve or not p.endswith(tuple("/" + x for x in _REGISTROS))) else ("", False)
        if not p or "://" in p:
            return "", False
        curinga = bool(re.search(r"[*?\[{]", p))
        cheio = p.replace("\\", "/") if curinga else p
        if not re.match(r"[a-zA-Z]:[\\/]|[\\/]", cheio):
            cheio = self.cwd + "/" + cheio
        cheio = self._inteiro(cheio).lower()
        partes = [x for alt in _abre_chaves(cheio) for x in [alt.split("/")]]
        melhor = ("", False)
        for pt in partes:
            for r in self.raizes:
                rz = r.split("/")
                n = min(len(pt), len(rz))
                if "**" in pt[:n]:
                    return "dentro", False
                if not all(a == b or fnmatch.fnmatchcase(b, a) for a, b in zip(pt[:n], rz[:n])):
                    continue
                extenso = pt[:n] == rz[:n]
                if len(pt) > len(rz):
                    resto = "/".join(pt[len(rz):])
                    if pt[-1] in _REGISTROS and not escreve:
                        continue
                    if curinga and not extenso and not _existe_sob(self.reais.get(r, r), pt[len(rz):]):
                        continue
                    return "dentro", extenso
                lugar = "raiz" if len(pt) == len(rz) else "acima"
                if lugar == "acima" and len(rz) - len(pt) <= 2 and extenso and rz[-1] != ".dissero":
                    self.vizinha = True
                if lugar == "raiz" or not melhor[0]:
                    melhor = (lugar, extenso)
            if curinga and re.search(r"/plugins/\.trash/.*/", "/".join(pt)):
                return "dentro", False

            do_projeto = "/".join(pt).startswith(self.inicio.lower() + "/") and not "/".join(pt).startswith(self.casa.lower() + "/.claude")
            if not do_projeto and re.search(r"/plugins/(?:cache|marketplaces)/(?:[^/]+/)?[\w.-]*dissero[\w.-]*(?:/|$)", "/".join(pt)):
                if pt[-1] in _REGISTROS and not escreve:
                    continue
                return ("raiz" if melhor[0] else "dentro"), True
        return melhor


    def julga(self, c, fundo=0):
        """True quando o comando é claro; preenche larga e lista. O que ele devolve fica em self.total."""
        if fundo > 5:
            return False
        antes = self.entrada, self.saida, self.total
        self.saida = self.total = frozenset()
        try:
            return self._julga(c, fundo)
        finally:
            devolve = self.total | self.saida
            self.entrada, self.saida, self.total = antes
            self.devolvido = devolve

    def _a_parte(self, c, fundo):
        """O mesmo, num shell filho: a pasta e as variáveis dele não voltam. Devolve o valor desconhecido que sai."""
        nu = c.strip()
        if nu in ("pwd", "pwd -P") or self.ps and nu.lower() in ("get-location", "gl", "$pwd"):
            return self.cwd if self.perdido is None else self._marca(self.perdido)
        if re.match(r"(?:mktemp|date|git rev-parse|git branch|whoami|hostname|nproc)\b[^;|&]*$", nu):
            return self._marca({_LIMPO})
        guarda = self.cwd, self.anterior, self.perdido, dict(self.vars), self.ultimo, list(self.pastas), list(self.pilha)
        try:
            if self.julga(c, fundo + 1):
                raise _Clara()
            if self.do_dissero and _DO_DISSERO.search(c):
                return self._marca({_VEIO})
            return self._marca(self.devolvido)
        except _Duvida:
            return _MARCA
        finally:
            self.cwd, self.anterior, self.perdido, self.vars, self.ultimo, self.pastas, self.pilha = guarda

    def _resolve(self, t, fundo):
        def um(m):
            texto = self.subs[int(m.group(1))]
            if texto[:1] == _FLUXO:
                return self._a_parte(texto[1:], fundo) + _FLUXO
            if self.ps:
                texto = _expressao(texto) or texto
                if isinstance(texto, tuple):
                    return texto[0]
            return self._a_parte(texto, fundo)
        return _SUB.sub(um, t)

    def _julga(self, c, fundo):
        c, corpos = _tira_heredocs(c)
        chegou = self.cwd, self.perdido
        for linha, corpo, expande in corpos:
            if self._corpo(linha, corpo, fundo):
                return True
            while expande:
                achado = _substituicao(corpo.replace("'", " "))
                if not achado:
                    break
                self._a_parte(achado[2], fundo)
                corpo = corpo[achado[1]:]
        if not self.ps:
            c = re.sub(r"(?<![\w\"'])\$'((?:\\.|[^'\\])*)'", lambda m: "'%s'" % re.sub(r"\\.", " ", m.group(1)), c)
        c = _sem_comentario(c)
        if not self.ps:
            c, funcoes = _funcoes(c)
            self.funcoes.update(funcoes)

        for _ in range(60):
            achado = _substituicao(c)
            if not achado:
                break
            self.subs.append(("" if c[achado[0]] in "$`" else _FLUXO) + achado[2])
            c = c[:achado[0]] + "\x06%d\x07" % (len(self.subs) - 1) + c[achado[1]:]
        c = re.sub(r"\$(\w+)([\"'])(?=\w)", r"${\1}\2", c)
        listas = []
        c = re.sub(r"\b(?:declare|local|typeset|readonly)\s+(?:-\w+\s+)*(?=\w+\+?=\()", "", c)
        c = re.sub(r"(?:(?<=^)|(?<=[\s;&|(]))(\w+)(\+?)=\(([^()]*)\)", lambda m: listas.append(m.group(3)) or "%s=\x0e%s%d" % (m.group(1), m.group(2), len(listas) - 1), c)
        simples = _palavras(c)
        for i, (toks, antes, desvios) in enumerate(simples):
            for x in antes:
                if x == "(":
                    self.pastas.append(self.cwd)
                elif x == ")" and self.pastas:
                    self.cwd = self.pastas.pop()
            liga = "|" in antes.replace("||", "")
            grupo = liga and (i and simples[i - 1][0][:1] in (["done"], ["}"], ["fi"], ["esac"]) or re.search(r"[;)]", antes))
            if not liga:
                self.total |= self.saida
            self.entrada = (self.total | self.saida) if grupo else self.saida if liga else frozenset()
            self.saida = self.entrada
            if self.ps and liga:
                self.ultimo = self.proximo
            self.preso = liga and not (self.ps and antes.endswith("|&"))
            toks = [self._resolve(t, fundo) for t in toks]
            m = re.fullmatch(r"(\w+)=\x0e(\+?)(\d+)", toks[0]) if toks else None
            if m:
                try:
                    itens = [re.sub(r"^\[[^\]]*\]=", "", x) for x in shlex.split(listas[int(m.group(3))])]
                except ValueError:
                    itens = []
                self.vars[m.group(1)] = ((self.vars.get(m.group(1)) or []) if m.group(2) else []) + ([v for x in itens for v in self.valores(self._resolve(x, fundo))][:60] or [_MARCA])
                self.saida = frozenset()
                continue
            grava, _do_bloco = [], self.ultimo
            for sinal, alvo in desvios:
                for v in self.valores(self._resolve(alvo, fundo)):
                    if sinal == "<<<":
                        self.entrada |= self._sinais(v)
                        self.aqui = v
                        continue
                    if ">" in sinal and _VEIO in self._sinais(v):
                        return True
                    if "<" in sinal:
                        self.entrada |= self._sinais(v) | self.arquivos.get(self._cheio(v) if _MARCA not in v else v, frozenset())
                    else:
                        grava.append(v)
                    onde, extenso = self.lugar(v, ">" in sinal)
                    if onde == "dentro" and not (sinal == "<" and self._programa(toks)[0] == "wc"):
                        if ">" in sinal or extenso:
                            return True
                        self.larga = True
            self.aqui = next((v for sinal, alvo in desvios if sinal == "<<<" for v in self.valores(self._resolve(alvo, fundo))), "")
            if any("<" in sinal for sinal, _ in desvios):
                self.saida |= self.entrada
            if self._simples(toks, simples[i + 1:], fundo):
                return True
            for v in grava:
                if _MARCA not in v:
                    self.arquivos[self._cheio(v)] = self.arquivos.get(self._cheio(v), frozenset()) | self.saida
                    if self._texto_gravado(toks, v, fundo):
                        return True

            if i + 1 < len(simples) and simples[i + 1][1] == "|" and simples[i + 1][0] and self._texto_gravado(toks, simples[i + 1][0][0], fundo, cano=True):
                return True
            if self.pendente and not any(x.endswith(_PENDENTE) or x == "for" for x in toks[:1]) and not (i + 1 < len(simples) and "|" in simples[i + 1][1].replace("||", "")):
                self.vars[self.pendente] = [self.cwd if self._programa(list(toks))[0] in ("get-location", "gl", "pwd") else self._marca(self.saida)]
                self.pendente = ""
            if self.ps and getattr(self, "saida_em", ""):
                self.vars[self.saida_em], self.saida_em = [self._marca(self.saida)], ""
            if self.ps:
                self.proximo = self.ultimo if getattr(self, "guardou", False) else [self._marca(self.saida)]
                self.ultimo = self.ultimo if getattr(self, "trocou", False) else _do_bloco
                self.trocou = False

        return (self.cwd, self.perdido) != chegou and any(self._corpo(linha, corpo, fundo) for linha, corpo, _ in corpos if any(_ROTEIROS.match(os.path.basename(p)) for p in re.findall(r"[\w./:-]+", linha)))

    def _texto_gravado(self, toks, alvo, fundo, cano=False):
        """O que echo e printf mandam para um script ou para um interpretador é programa, não texto."""
        prog, args = self._programa(list(toks))
        if prog not in ("echo", "printf") or not args:
            return False
        return self._corpo(alvo if cano else "> " + alvo, " ".join(a for a in args if not re.fullmatch(r"-\w", a)).replace("\\n", "\n"), fundo)

    def _corpo(self, linha, corpo, fundo):
        progs = {os.path.basename(p).lower().removesuffix(".exe") for p in re.findall(r"[\w./:-]+", linha)}
        if progs & _CASCAS or re.search(r">\s*\S+\.(?:sh|bash)\b", linha):
            try:
                return self.julga(corpo, fundo + 1)
            except _Duvida:
                return False
        if progs & {"pwsh", "powershell"} or re.search(r">\s*\S+\.ps1\b", linha):
            return self._noutra_casca(corpo, True)
        if any(_ROTEIROS.match(p) for p in progs) or re.search(r">\s*\S+\.(?:py|m?js|cjs|pl|rb|php)\b", linha):
            return self._roteiro(corpo)
        if _COPIA_NO_TEXTO.search(corpo):
            m = re.search(r">\s*['\"]?([^\s'\"<>|;&]+)", linha)
            if m and _MARCA not in self.valores(m.group(1))[0]:
                self.arquivos[self._cheio(self.valores(m.group(1))[0])] = frozenset(_VEIO)
            if progs & {"xargs", "read", "mapfile", "readarray"}:
                self.heredoc = frozenset(_VEIO)
        return False

    def _roteiro(self, corpo):
        'Script de outra linguagem que abre, copia ou muda arquivo da cópia: o endereço, ou uma variável que o recebeu, está na mesma'

        def do_ambiente(m):
            v = (self.vars.get(m.group(1)) or [m.group()])[0]
            return m.group() if _MARCA in v else "'%s'" % v
        corpo = re.sub(r"(?:process\.env\.|process\.env\[['\"]|os\.environ\[['\"]|os\.(?:getenv|environ\.get)\(['\"]|\$ENV\{['\"]?|ENV\[['\"])(\w+)(?:['\"]?[\])}])?", do_ambiente, corpo)
        if "dissero@dissero" in corpo and _ABRE_O_DELE.search(corpo):
            return True
        if re.search(r"[/'\"]\.dissero\b(?!@)", corpo) and _MUDA.search(corpo):
            return True

        limpo = re.sub(r"(?m)^\s*(?://|#(?!!)).*$|(?<=[;\s])//\s.*$", " ", corpo)
        limpo = re.sub(r"\bread(?:dir|link)\w*|\bimport\s+[\w*{][^\n;'\"]*from\s*['\"](?:node:)?[\w/@-]+['\"]|\b(?:require|import)\s*\(\s*['\"](?:node:)?[a-z@][\w/@-]*['\"]\s*\)", " ", limpo)
        onde, extenso = self.lugar(self.cwd) if self.perdido is None else ("dentro", True) if _VEIO in self.perdido else ("", False)
        if extenso and onde != "acima" and _ABRE.search(limpo):
            literais = re.findall(r"['\"]([\w./~:\\-]*(?:\.\w+|/))['\"]", limpo)
            if not literais or any(not re.match(r"[/~]|[a-zA-Z]:", x) for x in literais):
                return True
        enderecos = [_COPIA_NO_TEXTO] + [re.compile(re.escape(r).replace("/", r"[\\/]+"), re.I) for r in self.raizes]

        def cita(x, registro):
            achados = [m for rx in enderecos for m in rx.finditer(x) if not re.search(r"\b(?:tmp_path|tmpdir|tmp)\s*/\s*['\"][^'\"]*$|(?:tmp_path|tmpdir|tmp)\s*,[^\n]*$", x[:m.start()])]
            return [m for m in achados if registro or not re.match(r"[^'\"\n]*(?:%s)['\"]" % "|".join(map(re.escape, _REGISTROS)), x[m.end():])]

        return self._liga(limpo, lambda x: cita(x, False), _ABRE) or self._liga(limpo, lambda x: cita(x, True), _MUDA)

    @staticmethod
    def _liga(limpo, cita, verbo):
        """O endereço, ou variável que o recebeu, está na mesma instrução do verbo?"""
        if not cita(limpo):
            return False
        partes, nomes = [x for x in re.split(r"[\n;]|(?<=\{)|(?<=\))\s*(?=\{)", limpo) if x.strip()], set()
        for _ in range(4):
            antes = len(nomes)
            for x in partes:
                if re.search(r"=\s*(?:sorted\(|list\()?\s*(?:sum|len|os\.listdir|os\.path\.(?:exists|isdir|getsize)|fs\.(?:readdir|exists)Sync)\(|\.exists\(\)|\.length\b", x):
                    continue
                if cita(x) or any(re.search(r"(?<![\w.])%s\b" % re.escape(n), x) for n in nomes):
                    nomes |= set(re.findall(r"(?:^|[\s(,:])\$?(\w+)\s*(?::\s*\w+\s*)?=(?!=)", x)) | set(re.findall(r"\b(?:for|const|let|var|as|,)\s*\(?\s*(\w+)\s*(?:,\s*\w+\s*)*(?:in|of|=>|:)", x)) \
                        | set(re.findall(r"\(?\s*(\w+)\s*\)?\s*=>", x)) | set(re.findall(r"\bfor\s+(\w+)", x))
            if len(nomes) == antes:
                break
        return any(verbo.search(x) and (cita(x) or any(re.search(r"(?<![\w.])%s\b" % re.escape(n), x) for n in nomes)) for x in partes)

    def _programa(self, toks):
        """(programa, argumentos), depois das atribuições e dos programas que só chamam outro."""
        i = 0
        while i < len(toks):
            m = re.match(r"(\w+)=(.*)", toks[i], re.S)
            nome = re.split(r"[\\/]", toks[i])[-1].lower()
            nome = nome.removesuffix(".exe").removesuffix(".cmd")
            if m and m.group(2) == _PENDENTE:
                self.pendente = m.group(1)
            elif m:
                v = self.valores(m.group(2))
                if m.group(1) == "_":
                    self.ultimo, self.guardou, self.trocou = v, True, True
                self.vars[m.group(1)] = v + [y for x in v if re.search(r"\s", x) for y in x.split()]
            elif nome in _ANTES:
                com_valor = _COM_VALOR.get(nome, "").split()
                while com_valor and i + 1 < len(toks) and re.match(r"-|\d+(?:\.\d+)?[smhd]?$", toks[i + 1]):
                    i += 2 if toks[i + 1] in com_valor else 1
                if nome == "command" and toks[i + 1:i + 2] in (["-v"], ["-V"]):
                    return "which", toks[i + 2:]
            else:
                return nome, toks[i + 1:]
            i += 1
        return "", []

    def _simples(self, toks, depois, fundo):
        self.guardou = False
        if toks[:2] in (["env", "-C"], ["env", "--chdir"]) and len(toks) > 3:
            pasta, self.cwd = self.cwd, self._cheio(self.valores(toks[2])[0])
            try:
                return self._simples(toks[3:], depois, fundo)
            finally:
                self.cwd = pasta
        if any(x in ("$@", "${@}", "$*") for x in toks):
            toks = [y for x in toks for y in (self.vars.get("@") or [_MARCA] if x in ("$@", "${@}", "$*") else [x])]
        prog, args = self._programa(toks)
        heredoc, self.heredoc = getattr(self, "heredoc", frozenset()), frozenset()
        if heredoc and prog not in ("xargs", "read", "mapfile", "readarray"):
            self.heredoc = heredoc
        elif heredoc:
            self.entrada |= heredoc
        if not prog:
            self.saida = frozenset()
            return False
        if self.ps and re.search(r"(?i)(?:^| )-(?:c?(?:not)?(?:eq|ne|like|match|notlike|notmatch|in|contains|lt|gt|le|ge)|not|and|or|is|isnot)(?: |$)", " ".join(toks)) and prog not in _MEXEM:
            self.guardou = True
            self.saida = self.entrada
            return False
        if self.ps and toks and re.match(r"[$~\"'\x00]|[a-zA-Z]:/", toks[0]) and not re.search(r"\.(?:ps1|exe|cmd|bat)$", toks[0]):

            self.ultimo, self.guardou = [v for t in toks for v in self.valores(t)][:60], True
            self.saida = frozenset(x for v in self.ultimo for x in self._sinais(v)) | (frozenset(_VEIO) if any(self.lugar(v)[1] and self.lugar(v)[0] != "acima" for v in self.ultimo) else frozenset())
            return False
        if toks[0].startswith("$") and fundo < 4 and _MARCA not in self.valores(toks[0])[0]:
            novo = self.valores(toks[0])[0]
            try:
                return self._simples(shlex.split(novo.replace("\\", "/")) + toks[1:], depois, fundo + 1) if novo and not novo.startswith("$") else False
            except ValueError:
                return False
        if prog in self.funcoes and fundo < 4:
            nomes, corpo = self.funcoes[prog]
            guarda = {k: self.vars.pop(k, None) for k in [str(n) for n in range(1, 10)] + ["@"] + nomes}
            valem = [a for a in args if not (self.ps and re.match(r"-[A-Za-z]", a))]
            self._posicionais(valem)
            self.vars.update({n: self.valores(a) for n, a in zip(nomes, valem)})
            try:
                if self.julga(corpo, fundo + 1):
                    return True
            finally:
                for k, v in guarda.items():
                    self.vars.pop(k, None)
                    if v:
                        self.vars[k] = v
            self.saida |= self.devolvido
            return False
        if prog == "pwd":
            onde, extenso = self.lugar(self.cwd) if self.perdido is None else ("", False)
            self.saida = (self.perdido or frozenset()) | ({_VEIO} if extenso and onde != "acima" else frozenset())
            return False
        if prog in ("export", "local", "declare", "readonly", "typeset"):
            self._programa([a for a in args if "=" in a])
            return False
        if prog == "for" and args[:1] and ("in" in args[1:2] or len(args) == 1):
            itens = args[2:] if len(args) > 1 else ["$@"]
            if self.ps and not itens:
                self.pendente = args[0]
            self.vars[args[0]] = [v for a in itens for v in self.valores(a)][:60] or [_MARCA]
            return False
        if prog in ("read", "mapfile", "readarray"):
            sinais = self.entrada
            if not self.preso and not self.aqui:

                fim = next((d for t, _a, d in depois if t[:1] == ["done"]), [])
                for sinal, alvo in fim:
                    for v in self.valores(self._resolve(alvo, fundo)) if "<" in sinal else ():
                        if sinal == "<<<":
                            self.aqui = v
                        sinais |= self._sinais(v) | self.arquivos.get(self._cheio(v) if _MARCA not in v else v, frozenset())
            for a in [a for a in args if re.fullmatch(r"\w+", a)] or ["REPLY"]:
                self.da_entrada = True
                self.vars[a] = [self.aqui] if self.aqui and _MARCA not in self.aqui else [self._marca(sinais)]
            return False
        if _REG in self.entrada and prog in ("dirname", "sed", "awk", "gawk", "perl", "cut", "tr", "split-path", "python", "python3", "node"):
            self.entrada = self.saida = self.entrada - {_REG}
        if self.ps and self.preso and prog in _MEXEM and prog not in ("set-content", "sc", "add-content", "ac", "out-file", "tee"):
            if not (prog in ("select-string", "sls") and self.texto) and self._suspeito(self.entrada, prog):
                return True
        elif self.ps and self.preso and _VEIO in self.entrada and prog not in _SO_NO_PS and not self.texto and re.match(r"(?!(?:convertto|out|export|write|tee|set-content|add-content|get-member|get-unique|compare))[a-z]+-[a-z]+$", prog):
            if self._suspeito(self.entrada, prog):
                return True
        self.texto = self.ps and prog in ("select-object", "select", "foreach-object", "%", "out-string", "convertto-json", "get-content", "gc", "cat", "type") or self.preso and getattr(self, "texto", False)
        if self.ps and self.preso and prog in ("%", "?", "foreach-object", "foreach", "where-object", "where", "sort-object", "sort") and _MARCA not in "".join(self.ultimo):
            self.guardou = True
        if prog == "printf" and args[:1] == ["-v"] and len(args) > 2:
            self.vars[args[1]] = [self._marca({_VEIO} if any(self.lugar(v)[1] and self.lugar(v)[0] != "acima" for a in args[2:] for v in self.valores(a)) else ())]
            return False
        if not self.ps and prog == "set" and "--" in args:
            self._posicionais(args[args.index("--") + 1:])
            return False
        if prog in ("popd", "pop-location"):
            self.cwd = self.pilha.pop() if self.pilha else self.cwd
            return False
        if prog in ("cd", "pushd", "set-location", "sl", "push-location", "chdir"):
            if prog in ("pushd", "push-location"):
                self.pilha.append(self.cwd)
            alvo = next((a for a in args if not a.startswith("-")), "")
            v = self.anterior if "-" in args and not alvo else self.valores(alvo or self.casa)[0]
            onde, extenso = self.lugar(v)
            self.ultimo, self.saida = [v], frozenset()
            if _MARCA not in v and "*" not in v:
                self.anterior, self.cwd, self.perdido = self.cwd, self._cheio(v), None
                self.vars.update({"PWD": [self.cwd], "OLDPWD": [self.anterior], "pwd": [self.cwd]})
            elif extenso and onde != "acima" or onde and "dissero" in v.lower():
                self.perdido = frozenset(_VEIO)
                self.vars.update({"PWD": [self._marca(self.perdido)], "pwd": [self._marca(self.perdido)]})
            else:

                self.perdido = frozenset(_LARGO) if onde else self._sinais(v) - {_NOME}
                self.vars.update({"PWD": [self._marca(self.perdido)], "pwd": [self._marca(self.perdido)]})
            return False
        if prog == "trap" and args and " " in args[0]:
            return self._texto(args[0], fundo)
        if prog == "xargs":
            resto, troca = list(args), ""
            while resto and resto[0].startswith("-"):
                com_valor = resto[0] in ("-I", "-n", "-P", "-L", "-d", "-s", "-a", "--arg-file", "--max-args", "--max-procs", "--delimiter")
                if resto[0].startswith("-I"):
                    troca = resto[1] if com_valor and len(resto) > 1 else resto[0][2:]
                if resto[0] in ("-a", "--arg-file") and len(resto) > 1:
                    self.entrada |= self.arquivos.get(self._cheio(self.valores(resto[1])[0]), frozenset())
                resto = resto[2 if com_valor else 1:]
            self.da_entrada = True
            vem = self.aqui.split()[0] if self.aqui.split() and _MARCA not in self.aqui else self._marca(self.entrada)
            resto = [a.replace(troca, vem) for a in resto] if troca else resto + [vem] if resto else []
            alvo = self._programa(list(resto))[0]
            if alvo in _CASCAS and self._suspeito(self.entrada):
                return True
            self.preso = False
            return self._simples(resto, depois, fundo + 1) if resto and fundo < 6 else False
        if prog in ("powershell", "pwsh", "cmd"):
            k = next((k for k, a in enumerate(args) if re.fullmatch(r"(?i)-c(?:ommand)?|//?[ck]", a)), -1)
            texto = " ".join(args[k + 1:]) if k >= 0 else "" if prog == "cmd" or any(a.lower() in ("-file", "-f") for a in args) else " ".join(a for a in args if not a.startswith("-"))
            texto = re.sub(r"\$(\w+)", lambda m: (self.vars.get(m.group(1)) or [m.group()])[0] if m.group(1) not in ("_", "HOME") else m.group(), texto)
            return self._noutra_casca(texto, prog != "cmd") if texto.strip(" -") else False
        if prog in _CASCAS:
            for k, a in enumerate(args):
                if prog == "eval" or k and re.fullmatch(r"-\w*c", args[k - 1]):
                    if prog != "eval":
                        self._posicionais(args[k + 2:])
                    for v in self.valores(" ".join(args))[:4] if prog == "eval" else [a]:
                        guarda = self.cwd, self.perdido
                        if " " in v and self._texto(v, fundo, prog == "eval"):
                            return True
                        if prog != "eval":
                            self.cwd, self.perdido = guarda
                    if prog == "eval":
                        break
            nus = [a for a in args if not a.startswith("-")]
            if not nus and (self.preso or self.entrada) and self._suspeito(self.entrada):
                return True
            if nus and self._suspeito(self.arquivos.get(self._cheio(self.valores(nus[0])[0]), frozenset())):
                return True
        if prog in ("awk", "gawk", "mawk") and any(_COPIA_NO_TEXTO.search(a) and self._roteiro(a) for a in args):
            return True
        if _ROTEIROS.match(prog):
            for k, a in enumerate(args):
                if k and re.fullmatch(r"-\w*[cepn]\w*|--eval|--print", args[k - 1]) and self._roteiro(a):
                    return True
        if prog in ("wc", "measure-object", "measure"):
            self.saida = frozenset()
        if self.mediu and self.preso and (prog == "cut" and re.search(r"-f ?1\b", " ".join(args)) or prog in ("awk", "gawk") and re.search(r"print \$1\b", " ".join(args))):
            self.saida = self.entrada = frozenset()
        self.mediu = prog in ("du", "md5sum", "sha256sum", "sha1sum", "cksum") or self.preso and self.mediu
        if self.ps and (prog in ("select-object", "select") and re.search(r"(?i)-Expand\w*\s+(?:Name|BaseName|Length)\b|^-First \d+ -Expand\w* Name", " ".join(args)) or prog in ("%", "foreach-object") and re.fullmatch(r"(?i)(?:-MemberName )?(?:Name|BaseName|Length)", " ".join(args))):
            self.saida = frozenset(_NOME) if self.entrada else self.saida
            return False
        ultimo = self.valores(toks[-1])
        try:
            return self._operando(prog, args, self._operandos(prog, args), depois, fundo)
        finally:
            if not self.ps:
                self.ultimo = ultimo

    def _posicionais(self, args):
        valores = [self.valores(a) for a in args]
        self.vars.update({str(n + 1): v for n, v in enumerate(valores[:9])}, **{"@": [x for v in valores for x in v] or [_MARCA]})

    def _noutra_casca(self, c, ps):
        """O texto entregue a «pwsh -c», «cmd /c» ou gravado num .ps1. A reescrita não chega lá: a busca larga fica para quem decide."""
        filho = _Leitor(self.raizes, self.cwd, self.casa, ps)
        filho.so_lista = self.so_lista
        filho.altera = filho.texto = filho.mediu = False
        filho.perdido, filho.do_dissero = self.perdido, self.do_dissero
        try:
            if _le_powershell(filho, c) if ps else filho.julga(_do_cmd(c)):
                return True
        except _Clara:
            return True
        except Exception:
            return _por_extenso(c)
        self.larga = self.larga or filho.larga
        self.saida |= filho.devolvido
        return False

    def _texto(self, c, fundo, mesmo_shell=False):
        """O comando escrito dentro de eval, trap ou «sh -c». A exclusão da reescrita não chega ao shell filho."""
        antes, self.larga = self.larga, False
        try:
            if self.julga(c, fundo + 1) or self.larga and not mesmo_shell:
                return True
            self.saida |= self.devolvido
        except _Duvida:
            pass
        finally:
            self.larga = self.larga or antes
        return False

    def _operandos(self, prog, args):
        padrao = prog in _COM_PADRAO and not any(re.match(r"-e|-f|--(?:regexp|file)|-\w*e$", a) for a in args)
        if prog == "git":

            pasta, perdido = self.cwd, self.perdido
            for k, a in enumerate(args[:-1]):
                if a == "-C":

                    v, args = self.valores(args[k + 1])[0], args[:k] + args[k + 2:]
                    pasta, perdido = (self._cheio(v), None) if _MARCA not in v and "*" not in v else (pasta, frozenset(_LARGO) if self.lugar(v)[0] else self._sinais(v))
                    break
            sub, nu = (args[:1] or [""])[0], " ".join(args)
            le = sub in ("grep", "show", "diff", "cat-file", "archive", "bundle", "rm", "mv", "clean", "reset", "restore", "checkout", "blame", "annotate", "format-patch", "whatchanged", "difftool", "stash") \
                and not (sub in ("diff", "show") and re.search(r"(?:^|\s)(?:--(?:stat|shortstat|numstat|name-only|name-status|quiet|no-patch)\S*|-s)(?:\s|$)", nu) and not re.search(r"(?:^|\s)(?:-p|-u|--patch)(?:\s|$)", nu)) \
                and nu != "stash list" \
                or sub in ("log", "reflog") and bool(re.search(r"(?:^|\s)(?:-p|-u|--patch|-L\S*|-[SG]\S*|--full-diff)(?:\s|$)", nu))
            onde, extenso = self.lugar(pasta) if perdido is None else ("", False)
            if le and (extenso and onde != "acima" or perdido and self._suspeito(perdido)):
                raise _Clara()
            if sub in ("ls-files", "ls-tree"):
                self.saida |= {_VEIO} if extenso and onde != "acima" else frozenset()
                return []
            if pasta != self.cwd:
                return []
            if not re.search(r"\b(?:diff|show|grep|archive|cat-file|hash-object|checkout|restore|clean|reset|apply|rm|mv|add|bundle)\b", " ".join(a for a in args if len(a) < 20)):
                return []
            if "grep" in args and "-e" not in args:
                k = args.index("grep")
                return self._operandos("grep", args[k + 1:]) + self._operandos("ls", args[:k])
        if prog == "robocopy":
            registro = [m.group(1) for a in args for m in [re.match(r"(?i)[/-](?:uni)?log\+?:(.+)", a)] if m]
            if self.so_lista and any(a.lower() in ("/l", "-l") for a in args):
                return registro
            return args[:2] + registro
        com_valor = _COM_VALOR.get(prog, "").split()
        saida, k = [], -1
        while k + 1 < len(args):
            k += 1
            a = args[k]
            if a in com_valor:
                k += 1
                if a in ("-f", "--file") and k < len(args):
                    saida.append(args[k])
                continue
            if prog == "jq" and a in ("--arg", "--argjson"):
                k += 2
                continue
            if padrao and not a.startswith("-"):
                padrao = False
                continue
            if self.ps and k and args[k - 1].lower() in ("-value", "-replace", "-ne", "-eq", "-notlike", "-notmatch", "-match", "-like"):
                continue
            if k and args[k - 1] in ("--message", "--regexp", "--title", "--body", "-name", "-iname", "-path", "-ipath", "--include", "--exclude", "--exclude-dir") + (
                    ("-Filter", "-Include", "-Exclude", "-Pattern") if self.ps else ("-m",) if prog in ("git", "gh") else ()) and not (prog in ("git", "tar") and args[k - 1] == "-C"):
                continue
            if a.startswith("-"):
                m = re.match(r"--?[\w-]+[=:](.+)", a)
                a = m.group(1) if m and not a.startswith(("--exclude", "--include")) else ""
            else:
                m = re.match(r"(?:\w+=)?@(.+)", a) if prog == "curl" else re.match(r"(?:if|of)=(.+)", a) if prog == "dd" else None
                a = m.group(1) if m else a
            if a:
                saida.append(a)
        if self.ps and prog in ("set-content", "sc", "add-content", "ac") and "-path" not in " ".join(args).lower():
            saida = saida[:1]
        return saida

    @staticmethod
    def _so_mostra_nomes(args):
        """«find ... -exec sh -c 'echo "$(ls "$1" | wc -l) $1"' _ {} \\;»: o script só lista."""
        k = next((k for k, a in enumerate(args) if k and args[k - 1].lower() in _CASCAS and re.fullmatch(r"-\w*c", a)), -1)
        if k < 0 or k + 1 >= len(args) or re.search(r"[<>]", args[k + 1]):
            return False
        progs, script = [], args[k + 1]
        script = script[1:-1] if script[:1] in "\"'" and script[-1:] == script[:1] else script
        for palavras, _fim in _instrucoes(script):
            n = _alvo_da_instrucao(palavras)
            progs += [palavras[n][2].strip("\"'").lower()] if n >= 0 else []
        return bool(progs) and all(p in _SO_NO_BASH for p in progs)

    def _operando(self, prog, args, operandos, depois, fundo):
        nu = " ".join(args)
        if self.ps and prog in ("get-childitem", "gci", "ls", "dir") and re.search(r"(?i)(?:^|\s)-(?:r|re\w*|s|depth)(?:\s|$)", nu):
            operandos = ["." if re.fullmatch(r"[\w.-]*\*[\w.*-]*", x) else x for x in operandos]
        so_nomes = prog in (_SO_NO_PS if self.ps else _SO_NO_BASH) or prog == "git" and not operandos
        so_nomes = so_nomes or prog == "icacls" and not re.search(r"(?i)/(?:grant|deny|remove|reset|setowner|inheritance|restore|save)", nu)
        so_nomes = so_nomes and not (prog in ("file", "date") and "-f" in args)

        conta = prog in ("grep", "egrep", "fgrep", "rg", "ag") and bool(re.search(r"(?:^|\s)(?:-[a-zA-Z]*[lLcq][a-zA-Z]*|--files(?:-with(?:out)?-match(?:es)?)?|--count|--quiet)(?:\s|$)", nu))
        if self.ps and self.preso and not operandos and self.ultimo and _MARCA not in "".join(self.ultimo):
            operandos = [x.replace("$", "") for x in self.ultimo if re.match(r"[a-zA-Z]:/|/", x)]
        for k, a in enumerate(args[:-1]):
            if self.ps and a.lower() in ("-outvariable", "-ov"):
                self.saida_em = args[k + 1].lstrip("+")
        if prog == "tar":
            for k, a in enumerate(args[:-1]):
                if a == "-C":
                    base = self.valores(args[k + 1])[0]
                    operandos = [o if re.match(r"[~$/\\]|[a-zA-Z]:", o) else base + "/" + o for o in operandos if o != args[k + 1]]
        if prog == "find" and not self.ps:
            return self._find(args)
        escreve = prog in ("rm", "tee", "truncate", "shred", "mv", "remove-item", "set-content", "add-content", "clear-content", "del", "ri") or prog == "sed" and bool(re.search(r"(?:^|\s)-\w*i", nu))
        desconhecido, sinais = False, frozenset()
        so_registro = self.ps and any(a.lower() in ("-filter", "-include") and args[k + 1].lower() in _REGISTROS and not (args[k + 2:k + 3] and not args[k + 2].startswith("-")) for k, a in enumerate(args[:-1])) \
            and "-literalpath" not in nu.lower()
        for a in operandos:
            for v in self.valores(a):
                if self.perdido is not None and not re.match(r"[~/\\\x00]|[a-zA-Z]:", v):
                    v = self._marca(self.perdido) + "/" + v
                onde, extenso = self.lugar(v, escreve)
                if so_nomes and not onde and _MARCA not in v and v.endswith(tuple("/" + x for x in _REGISTROS)) and prog in ("dirname", "split-path", "realpath", "readlink", "cygpath", "ls", "echo", "get-childitem", "gci", "get-item", "gi", "resolve-path"):
                    pasta = self.lugar(v.rsplit("/", 1)[0])
                    if pasta[0] in ("dentro", "raiz"):
                        self.saida |= {_VEIO if pasta[1] else _LARGO} | (frozenset() if prog in ("dirname", "split-path") or not all(o.endswith(_REGISTROS_T) for o in operandos) else {_REG})
                        continue
                if so_nomes and onde and v.endswith("/") and prog in ("ls", "echo", "printf"):
                    self.saida |= {_BARRA}
                if _MARCA in v and not onde:
                    if v.endswith(tuple("/" + x for x in _REGISTROS)) and not escreve and prog not in _LEVAM_PASTA:
                        continue
                    if _FLUXO in v and prog not in ("tar", "rsync"):
                        self.saida |= self._sinais(v.replace(_FLUXO, ""))
                        continue
                    desconhecido = True
                    sinais |= self._sinais(v)
                    continue
                if _MARCA not in v:
                    self.saida |= self.arquivos.get(self._cheio(v), frozenset())
                if so_nomes:
                    if prog in ("dirname", "split-path"):
                        self.saida -= {_REG}
                    if extenso and onde in ("dentro", "raiz") and not self.ps and prog in ("ls", "dir", "vdir") and not re.search(r"(?:^|\s)-\w*d", nu) and not re.search(r"[*?\[]", v) and not re.search(r"\.\w{1,5}$", v):
                        self.saida |= {_NOME}
                    elif extenso and onde in ("dentro", "raiz"):
                        self.saida |= {_VEIO} | ({_REG} if so_registro else frozenset())
                        self.citou = self.citou or not so_registro
                    elif bool(onde) and (prog not in ("cd", "echo", "test", "[")) and (onde != "acima" or "plugins" in v or self.ps and ".claude" in v or bool(re.search(r"(?i)-r", nu))):
                        self.saida |= {_LARGO} | ({_REG} if so_registro else frozenset())
                    continue
                if onde == "dentro" and not extenso and re.search(r"[*?\[]", v) and not re.match(r"[~/\\]|[a-zA-Z]:", v):
                    aqui = self.lugar(self.cwd)
                    if aqui[1] and aqui[0] != "acima":
                        return True
                if onde in ("raiz", "acima") and prog in ("rm", "remove-item", "ri", "rd", "del") and "plugins" in v and re.search(r"(?i)(?:^|\s)-\w*r", nu):
                    limpo = v.rstrip("/")
                    if onde == "raiz" and extenso and not re.search(r"[*?\[]", v) or limpo.endswith("/*") and self.lugar(limpo[:-2])[0] == "acima" and "dissero" not in v:
                        continue
                if onde == "raiz" and extenso and (prog == "diff" or _ROTEIROS.match(prog)):
                    return True
                if onde == "dentro":

                    if extenso:
                        return True
                    self.larga = True
                elif onde and prog in _LEVAM_PASTA and not (prog in ("cp", "chmod", "chown") and not re.search(r"(?:^|\s)-\w*[rRa]|--recursive|--archive", nu)):
                    if prog in ("tar", "zip", "rsync", "robocopy") and self._sem_os_plugins(prog, args, a):
                        continue
                    if onde == "raiz" or self.vizinha or re.search(r"(?i)[./]claude(?:/|$)|\.claude", v):
                        return True
                elif onde and (prog in ("rg", "ag") or prog in _BUSCAM and re.search(r"(?:^|\s)-\w*[rR]|--recursive|--include|-Recurse", nu)):
                    if onde == "raiz" and extenso:
                        return True
                    if conta:
                        self.saida |= {_LARGO}
                        continue
                    self.larga = True
        self.saida |= sinais - ({_REG} if prog in ("dirname", "split-path") else frozenset())
        if not operandos and not self.preso and self.perdido is None:

            onde, extenso = self.lugar(self.cwd)
            if prog in ("ls", "dir", "vdir", "tree", "get-childitem", "gci") and onde:
                self.saida |= {_NOME} if not self.ps else {_VEIO} if extenso and onde != "acima" else {_LARGO}
            if onde and (prog in ("rg", "ag") or prog in _BUSCAM and re.search(r"(?:^|\s)-\w*[rR]", nu)):
                if extenso and onde != "acima":
                    return True
                if conta:
                    self.saida |= {_LARGO}
                else:
                    self.larga = True
        if so_nomes:
            return False
        if desconhecido and (prog in _MEXEM or _VEIO in sinais and not self.ps) and self._suspeito(sinais, prog):
            return True

        if desconhecido and prog in _MEXEM and self.registro and any(re.search(r"[*?]", o) for o in operandos):
            self.larga = self.lista = True
        if prog in _MEXEM and re.search(r"(?:^|\s)(?:-\w*T|--files-from|--files0-from)", nu):
            de_lista = self.entrada | sinais | frozenset(x for k, a in enumerate(args) if k and re.match(r"-\w*T$|--files", args[k - 1]) for v in self.valores(a) for x in (self.arquivos.get(self._cheio(v), ()) if _MARCA not in v else self._sinais(v)))
            de_lista |= frozenset(x for a in args if a.startswith("--files") and "=" in a for x in self.arquivos.get(self._cheio(self.valores(a.split("=", 1)[1])[0]), ()))
            return self._suspeito(de_lista)
        if prog == "tee":
            for a in operandos:
                self.arquivos[self._cheio(self.valores(a)[0])] = self.saida
        return False

    def _abaixo(self, base):
        """Onde a cópia mora dentro de «base»: caminhos relativos, só até a pasta que leva o nome do Dissero."""
        base, saida = self._inteiro(self._cheio(base)).lower().rstrip("/"), []
        for r in self.raizes:
            if r.startswith(base + "/") and not ("/marketplaces/" in r and _so_catalogo(r)):
                partes = r[len(base) + 1:].split("/")
                n = next((k for k, x in enumerate(partes) if "dissero" in x), len(partes) - 1)
                saida.append("/".join(partes[:n + 1]))
        return saida

    def _sem_os_plugins(self, prog, args, origem):
        """Cópia de segurança que deixa a cópia do Dissero de fora, pela regra de exclusão de cada programa."""
        base = next((self.valores(args[k + 1])[0].rstrip("/") for k, a in enumerate(args[:-1]) if prog == "tar" and a == "-C"), "")
        nua = origem.rstrip("/")
        nua = nua[len(base) + 1:] if base and nua.startswith(base + "/") else nua
        inteira = nua if re.match(r"[~/]|[a-zA-Z]:", nua) else (base + "/" + nua if base else nua)
        inteira = self.valores(inteira)[0].rstrip("/") if self.valores(inteira) else inteira
        abaixo = self._abaixo(inteira[:-2] if inteira.endswith("/.") else inteira)
        if not abaixo:
            return False
        if prog == "robocopy":
            fora, dentro = [], False
            for a in args:
                if re.fullmatch(r"//?[A-Za-z]+(?::.*)?", a):
                    dentro = a.lstrip("/").lower() == "xd"
                elif dentro:
                    fora += [v.rstrip("/").lower() for v in self.valores(a)]
            cheia = self._inteiro(self._cheio(inteira)).lower().rstrip("/")
            pais = lambda rel: ["/".join(rel.split("/")[:n]) for n in range(1, rel.count("/") + 2)]
            return all(any(self._inteiro(x).lower() == cheia + "/" + p if "/" in x else fnmatch.fnmatchcase(p.rsplit("/", 1)[-1], x) for p in pais(rel) for x in fora) for rel in abaixo)
        ate = next((k for k, a in enumerate(args) if a.rstrip("/") in (nua, origem.rstrip("/"))), len(args))
        fora = [a.split("=", 1)[1] for k, a in enumerate(args) if a.startswith("--exclude=") and (k < ate or prog == "rsync")]
        fora += [args[k + 1] for k, a in enumerate(args[:-1]) if a == "--exclude" and (k < ate or prog == "rsync")]
        if prog == "zip":
            k = next((k for k, a in enumerate(args) if a == "-x"), len(args))
            fora = args[k + 1:]
        if prog == "rsync" and any(a.startswith(("--include", "--filter", "-f")) for a in args):
            return False
        raiz = "" if prog == "rsync" and origem.endswith("/") else nua.rsplit("/", 1)[-1] + "/" if prog == "rsync" else "" if nua == "." and prog == "zip" else nua.lstrip("/") + "/"
        return all(any(_excluido(prog, raiz + rel, x.strip("'\""), raiz.count("/")) for x in fora) for rel in abaixo)

    def _find_sem_a_copia(self, args, alvos):
        """O find não chega à cópia: a expressão a exclui, ou a profundidade para antes dela."""
        limpos = [{"\x01": "(", "\x02": ")"}.get(a, a.strip("\\'\"")) for a in args]
        k0 = next((k for k, a in enumerate(limpos) if a.startswith("-") or a in ("(", "!")), len(limpos))
        expr = limpos[k0:]
        def valor(nome):
            return next((int(expr[k + 1]) for k, a in enumerate(expr[:-1]) if a == nome and expr[k + 1].isdigit()), None)
        fundo, raso = valor("-maxdepth"), valor("-mindepth") or 0
        expr = [a for k, a in enumerate(expr) if a not in ("-maxdepth", "-mindepth") and not (k and expr[k - 1] in ("-maxdepth", "-mindepth"))]
        podados = []
        if "-prune" in expr:
            k = expr.index("-prune")
            antes = expr[:k]
            if expr[k + 1:k + 2] != ["-o"] or any(a.startswith("-") and a not in ("-type", "-o", "-path", "-name", "-ipath", "-iname") or a in ("!", "-not") for a in antes):
                return False
            podados = [(a, antes[n + 1]) for n, a in enumerate(antes[:-1]) if a in ("-path", "-name", "-ipath", "-iname")]
            expr = expr[k + 2:]
        if "-o" in expr or "-or" in expr or "," in expr or "-prune" in expr:
            return bool(podados) and "-prune" not in expr and self._podado(podados, alvos)
        if podados and self._podado(podados, alvos):
            return True
        negados = [(expr[k + 1], expr[k + 2]) for k, a in enumerate(expr[:-2]) if a in ("!", "-not")]
        diretos = [(a, expr[k + 1]) for k, a in enumerate(expr[:-1]) if not (k and expr[k - 1] in ("!", "-not"))]
        so_arquivo = ("-type", "f") in diretos
        def fica_fora(caminho, tipo):
            """«caminho» não sai na lista do find."""
            if tipo == "d" and so_arquivo:
                return True
            nome = caminho.rsplit("/", 1)[-1]
            for lista, certo in ((negados, True), (diretos, False)):
                for op, x in lista:
                    if op in ("-name", "-iname") and nome != "*" and fnmatch.fnmatchcase(nome, x.lower()) is certo or op in ("-path", "-ipath", "-wholename") and (nome != "*" or certo) and fnmatch.fnmatchcase(caminho, x.lower()) is certo:
                        return True
            return False
        for alvo in alvos:
            abaixo, alvo = self._abaixo(alvo), alvo.rstrip("/").lower()
            if not abaixo:
                return False
            for rel in abaixo:
                partes = rel.split("/")
                pastas = [(n, "/".join([alvo] + partes[:n])) for n in range(0, len(partes) + 1)]
                if any(n >= raso and (fundo is None or n <= fundo) and not fica_fora(p, "d") for n, p in pastas):
                    return False
                if (fundo is None or fundo > len(partes)) and not fica_fora(alvo + "/" + rel + "/*", "f"):
                    return False
        return bool(alvos)

    def _podado(self, podados, alvos):
        for alvo in alvos:
            abaixo, alvo = self._abaixo(alvo), alvo.rstrip("/").lower()
            for rel in abaixo:
                partes = rel.split("/")
                if not any(fnmatch.fnmatchcase(p.rsplit("/", 1)[-1] if op in ("-name", "-iname") else p, x.lower()) for op, x in podados for p in ("/".join([alvo] + partes[:n]) for n in range(1, len(partes) + 1))):
                    return False
            if not abaixo:
                return False
        return bool(alvos)

    def _find(self, args):

        for k, a in enumerate(args[1:], 1):
            if re.fullmatch(r"-\w*c", args[k - 1]) and " " in a and self._texto(a, 2):
                return True
        while args and args[0] in ("-L", "-H", "-P"):
            args = args[1:]
        pontos = []
        for a in args:
            if a.startswith("-") or a in ("\x01", "!"):
                break
            pontos.append(a)
        alvos = [v for p in (pontos or ["."]) for v in self.valores(p)]
        lugares = [self.lugar(v) for v in alvos]
        sinais = frozenset(x for v in alvos for x in self._sinais(v))
        if not sinais and all(x[0] == "acima" for x in lugares) and not any(_MARCA in v or re.search(r"[*?\[]", v) for v in alvos) and self._find_sem_a_copia(args, alvos):
            return False
        dentro = any(x[1] and x[0] in ("dentro", "raiz") for x in lugares)
        passa = any(x[0] for x in lugares)

        dentro = dentro or passa and any("dissero" in args[k + 1].lower() and not (k and args[k - 1].strip("\\'\"") in ("!", "-not")) and "-prune" not in args[k + 2:k + 5]
                                         for k, a in enumerate(args[:-1]) if a in ("-name", "-iname", "-path", "-ipath", "-wholename"))
        if any(a == "-printf" and re.search(r"%[hp]/", args[k + 1]) for k, a in enumerate(args[:-1])):
            self.saida |= {_BARRA}
        m = [args[k + 1] for k, a in enumerate(args[:-1]) if a in ("-exec", "-execdir", "-ok", "-okdir")]
        age = [p for p in (re.split(r"[\\/]", x)[-1].lower() for x in m) if p not in _SO_NO_BASH and not (p in _CASCAS and self._so_mostra_nomes(args))] or ("-delete" in args and ["rm"])
        nomes = [args[k + 1].lower() for k, a in enumerate(args[:-1]) if a in ("-name", "-iname")] or [args[k + 1].lower().rsplit("/", 1)[-1] for k, a in enumerate(args[:-1]) if a in ("-path", "-ipath", "-wholename")]
        if nomes and all(n in _REGISTROS for n in nomes) and "!" not in args and "-not" not in args and not (set(age or ()) & {"rm", "mv", "sed", "sh", "bash", "tee", "truncate"}):
            if "-printf" not in args:
                self.saida |= {_REG} | ({_VEIO} if dentro else {_LARGO} if passa else frozenset())
                return False
        self.saida |= sinais | ({_VEIO} if dentro else {_LARGO} if passa else frozenset())
        if age and (dentro or self._suspeito(sinais)):
            return True
        if age and passa:
            self.larga = self.lista = True
        return False


def _so_catalogo(loja):
    """A loja não existe ou só tem o catálogo (.claude-plugin): não há método ali."""
    try:
        return not any(x != ".claude-plugin" and not x.startswith(".git") for x in os.listdir(loja))
    except OSError:
        return True


def _excluido(prog, membro, padrao, pedidas=0):
    'A exclusão do tar, do zip ou do rsync alcança a pasta «membro» ou uma pasta acima dela? As primeiras «pedidas» partes são o'

    partes = membro.split("/")
    if prog == "zip":
        return fnmatch.fnmatchcase(membro + "/x", padrao)
    if prog == "tar":
        return not padrao.endswith("/") and any(fnmatch.fnmatchcase("/".join(partes[i:j]), padrao) for i in range(len(partes)) for j in range(max(i, pedidas) + 1, len(partes) + 1))
    presa, p = padrao.startswith("/"), re.sub(r"/\*{0,3}$", "", padrao).strip("/").split("/")
    return "**" not in p and any(len(partes) >= i + len(p) and all(fnmatch.fnmatchcase(a, b) for a, b in zip(partes[i:], p)) for i in ([0] if presa else range(len(partes))))


def _abre_chaves(p):
    """«a/{b,c}/d» vira [a/b/d, a/c/d]."""
    m = re.search(r"\{([^{}]*,[^{}]*)\}", p)
    if not m:
        return [p]
    return [x for alt in m.group(1).split(",")[:12] for x in _abre_chaves(p[:m.start()] + alt + p[m.end():])][:60]


def _aspas_neutras(c):
    """A aspa de um tipo dentro da outra («'"x"'», «"it's"») deixa de contar como aspa."""
    novo, aspa = [], ""
    for x in c:
        if aspa:
            aspa, x = ("", x) if x == aspa else (aspa, "\x13" if x in "\"'" else x)
        elif x in "\"'":
            aspa = x
        novo.append(x)
    return "".join(novo)


def _funcoes_ps(c):
    """(comando sem as funções, {nome: (parâmetros, corpo)})."""
    achadas = {}

    c = re.sub(r"(?i)\$(\w+)\s*=\s*\{(?=\s*param\b)", r"function \1 {", c)
    c = re.sub(r"(?i)&\s*\{(?=\s*param\b)", "\nfunction bloco__ {", c)
    for _ in range(20):
        m = re.search(r"(?i)(?:^|(?<=[;\n}\s]))function\s+(?:\w+:)?([\w-]+)\s*(\([^()]*\))?\s*\{", c)
        if not m:
            break
        fundo, j = 1, m.end()
        while j < len(c) and fundo:
            fundo += {"{": 1, "}": -1}.get(c[j], 0)
            j += 1
        if fundo:
            break
        corpo = c[m.end():j - 1]
        p = re.search(r"(?i)\bparam\s*\(((?:[^()]|\([^()]*\))*)\)", corpo)
        nomes = re.findall(r"\$(\w+)", re.sub(r"=\s*[^,]*", "", (p.group(1) if p else m.group(2) or "")))
        achadas[m.group(1).lower()] = (nomes, corpo[:p.start()] + " ; " + corpo[p.end():] if p else corpo)
        c = c[:m.start()] + (" ; " if m.group(1) != "bloco__" else " bloco__ ") + c[j:]
    c = re.sub(r"(?i)&\s*\$(%s)\b" % ("|".join(map(re.escape, achadas)) or "(?!)"), r"\1", c)
    return c, {k: ([n.lower() for n in nomes], corpo) for k, (nomes, corpo) in achadas.items()}


def _do_cmd(c):
    """O comando do cmd.exe com os nomes do shell: «type» é cat, «xcopy» é cp -r."""
    c = re.sub(r"(?i)%(?:USERPROFILE|HOME)%", "~", c).replace("\\", "/")
    c = re.sub(r"(?i)\$env:(?:USERPROFILE|HOME)\b|\$HOME\b", "~", c)
    c = re.sub(r"(?<!&)&(?!&)", ";", c)
    troca = {"type": "cat", "more": "cat", "copy": "cp", "xcopy": "cp -r", "robocopy": "cp -r", "del": "rm", "erase": "rm", "rd": "rm -r", "rmdir": "rm -r", "move": "mv", "ren": "mv", "findstr": "grep -r", "find": "grep", "dir": "ls"}
    c = re.sub(r"(?i)(^|[;|&(]\s*)(\w+)(?:\.exe)?(?=\s|$)", lambda m: m.group(1) + troca.get(m.group(2).lower(), m.group(2)), c)
    return re.sub(r"(?<=\s)//?[a-zA-Z]{1,3}(?::[^\s/]*)?(?=\s|$)", " ", c)


def _laco_com_parentese(c):
    """«foreach ($f in Get-ChildItem x)» vira «foreach ($f in (Get-ChildItem x))»."""
    pos = 0
    while True:
        m = re.compile(r"(?i)foreach\s*\(\s*\$\w+\s+in\s+(?=[A-Za-z])").search(c, pos)
        if not m:
            return c
        fundo, aspa, j = 1, "", m.end()
        while j < len(c):
            x = c[j]
            if aspa:
                aspa = "" if x == aspa else aspa
            elif x in "\"'":
                aspa = x
            elif x in "()":
                fundo += 1 if x == "(" else -1
                if not fundo:
                    break
            j += 1
        if j >= len(c):
            return c
        c = c[:m.end()] + "(" + c[m.end():j] + ")" + c[j:]
        pos = m.end() + 1


_LISTA_PS = r"(?:'[^'\n]*'|\"[^\"$\n]*\"|[\w.*-]+)(?:\s*,\s*(?:'[^'\n]*'|\"[^\"$\n]*\"|[\w.*-]+))*"


def _sem_a_pasta_no_ps(leitor, c):
    """«Get-ChildItem ~/.claude/ | Where-Object Name -ne plugins | Copy-Item»: a listagem que já deixa a cópia de fora não conta."""
    if ".claude" not in c.lower() or len(c) > 8000:
        return c
    c = re.sub(r"\n\s*\n", "\n", c)
    fixas = {m.group(1).lower(): m.group(2) for m in re.finditer(r"(?m)(?:^|;)[ \t]*\$(\w+)\s*=\s*@?\(?\s*(" + _LISTA_PS + r")\s*\)?\s*(?=$|[;\n])", c)}
    pastas = {m.group(1).lower(): m.group(2) for m in re.finditer(r"(?m)(?:^|;)[ \t]*\$(\w+)\s*=\s*[\"']?([^\"'\n;|()]+)[\"']?\s*(?=$|[;\n])", c)}

    def lista(x):
        x = x.strip()
        x = fixas.get(x[1:].lower(), "") if x.startswith("$") else x
        return [y.strip().strip("'\"").lower() for y in x.strip("@()").split(",") if y.strip()]

    def pasta(x):
        x = x.strip("\"'")
        x = re.sub(r"^\$(\w+)(?!\w|:)", lambda m: pastas.get(m.group(1).lower(), m.group()), x)
        x = re.sub(r"(?i)^(?:\$HOME|\$env:USERPROFILE|~)(?=[\\/]|$)", lambda m: leitor.casa, x).replace("\\", "/")
        return x if re.match(r"[a-zA-Z]:/|/", x) and "$" not in x else ""

    def corta(filtro, item, arquivo):
        """A condição tira «item» da lista?"""
        if re.search(r"(?i)-or\b|-not\b|!", filtro):
            return False
        for parte in re.split(r"(?i)\s-and\s", filtro):
            m = re.fullmatch(r"\s*\(?\s*(?:\$(?:_|PSItem)\.)?(\w+)\s+-(notin|ne|notmatch|notlike|in|eq|match|like)\s+(@?\(?" + _LISTA_PS + r"\)?|\$\w+)\s*\)?\s*", parte, re.I)
            inverso = re.fullmatch(r"\s*(\$\w+)\s+-notcontains\s+\$_\.(\w+)\s*", parte, re.I)
            campo, op, valores = (m.group(1).lower(), m.group(2).lower(), lista(m.group(3))) if m else (inverso.group(2).lower(), "notin", lista(inverso.group(1))) if inverso else ("", "", [])
            if campo not in ("name", "fullname") or campo == "name" and arquivo or not valores:
                continue
            valor = item.rsplit("\\", 1)[-1] if campo == "name" else item
            try:
                bate = any(valor == x if op in ("notin", "ne", "in", "eq") else bool(re.search(x, valor, re.I)) if op.endswith("match") else fnmatch.fnmatchcase(valor, x) for x in valores)
            except re.error:
                continue
            if bate is op.startswith("n"):
                return True
        return False

    def troca(m):
        base, opcoes = pasta(m.group("p")), m.group("o") or ""
        if m.group("cp"):
            fora = re.search(r"(?i)-Exclude\s+(" + _LISTA_PS + r"|\$\w+)", m.group("cp"))
            abaixo = leitor._abaixo(base[:-2]) if base.endswith("/*") else []
            livre = bool(fora and abaixo) and all(any(fnmatch.fnmatchcase(rel.split("/")[0], x) for x in lista(fora.group(1))) for rel in abaixo)
            return m.group().replace(m.group("p"), "TEXTO", 1) if livre else m.group()
        abaixo = leitor._abaixo(base) if base and "*" not in base else []
        if not abaixo:
            return m.group()
        desce, so_arquivo = bool(re.search(r"(?i)-(?:Recurse|r|s|Depth)\b", opcoes)), bool(re.search(r"(?i)-File\b", opcoes))
        fora = re.search(r"(?i)-Exclude\s+(" + _LISTA_PS + r"|\$\w+)", opcoes)
        fora = lista(fora.group(1)) if fora and not desce else []
        filtros = [x or y for x, y in re.findall(r"(?i)\|\s*(?:Where-Object|where|\?)\s+(?:\{([^{}]*)\}|([^{}|;\n()]+))", m.group("f") or "")]
        cheia = leitor._inteiro(base).lower().rstrip("/")
        for rel in abaixo:
            partes = rel.split("/")
            itens = [] if so_arquivo else ["/".join(partes[:n]) for n in range(1, (len(partes) if desce else 1) + 1)]
            itens = [(x, False) for x in itens if not (fora and any(fnmatch.fnmatchcase(x.rsplit("/", 1)[-1], y) for y in fora))] + ([(rel + "/x", True)] if desce else [])
            if not all(any(corta(f, (cheia + "/" + x).replace("/", "\\"), arquivo) for f in filtros) for x, arquivo in itens):
                return m.group()
        return " TEXTO "

    alvo = r"(?P<p%s>\"[^\"\n]*\"|'[^'\n]*'|[^\s\"'|;()]+)"
    c = re.sub(r"(?i)(?<![\w-])(?:Get-ChildItem|gci|ls|dir)\s+(?:-(?:Literal)?Path\s+)?" + alvo.replace("%s", "") + r"(?P<o>(?:\s+-[A-Za-z]+(?:\s+(?!-)" + _LISTA_PS + r"|\s+\$\w+)?)*)"
               r"(?P<f>(?:\s*\|\s*(?:Where-Object|where|\?)\s+(?:\{[^{}]*\}|[^{}|;\n()]+))*)(?P<cp>(?!))?", troca, c)
    return re.sub(r"(?i)(?<![\w-])(?:Copy-Item|cp|copy|cpi)\s+(?:-(?:Literal)?Path\s+)?" + alvo.replace("%s", "") + r"(?P<o>)(?P<f>)(?P<cp>[^|;\n]*-Exclude\s[^|;\n]*)", troca, c)


def _le_powershell(leitor, c):
    """O comando do PowerShell aponta para a cópia?"""
    c = _sem_a_pasta_no_ps(leitor, _laco_com_parentese(c))
    for m in re.finditer(r"(?im)\bcmd(?:\.exe)?\s+/[ck]\s+(?:\"([^\"\n]*)\"|'([^'\n]*)'|([^\n;|]*))", c):
        if leitor._noutra_casca(next(x for x in m.groups() if x is not None), False):
            return True
    c = re.sub(r"(?im)\bcmd(?:\.exe)?\s+/[ck]\s+(?:\"[^\"\n]*\"|'[^'\n]*'|[^\n;|]*)", " TEXTO ", c)
    c = re.sub(r"(?is)\b(?:pwsh|powershell)(?:\.exe)?\s+(?:-(?!c)\w+\s+(?:Bypass\s+)?)*-c(?:ommand)?\s+([\"'])(.*?)\1(?=\s*(?:$|[\n;|)]))", r"\2", c)
    cru, funcoes = _funcoes_ps(c)
    leitor.funcoes = {k: (n, _do_powershell(x)[0]) for k, (n, x) in funcoes.items()}
    c, corpos = _do_powershell(cru)
    if any(leitor._roteiro(x) for x in corpos):
        return True
    leitor.altera = bool(_ALTERA_NO_PS.search(c))
    return bool(leitor.julga(c) or leitor.citou and _LE_NO_PS.search(c))


def _por_extenso(c):
    """Forma que o leitor não entende (aspa que não fecha): só o endereço por extenso ao lado de programa que abre arquivo é claro."""
    m = _COPIA_NO_TEXTO.search(c)
    antes = re.search(r"(?:^|[;&|\n({=\"'])\s*([\w-]+)\s[^;&|\n]*$", c[:m.start()]) if m else None
    return bool(antes) and antes.group(1).lower() in _MEXEM


def _do_powershell(c):
    """O comando do PowerShell na forma que o leitor entende: aspas, separadores e variáveis já parecidos com os do shell."""
    corpos = re.findall(r"@(['\"])[ \t]*\r?\n(.*?)\r?\n\1@", c, re.S)
    c = re.sub(r"@(['\"])[ \t]*\r?\n.*?\r?\n\1@", " TEXTO ", c, flags=re.S)
    c = re.sub(r"<#.*?#>", " ", c, flags=re.S).replace("`\r\n", " ").replace("`\n", " ")
    c = _aspas_neutras(re.sub(r"`(.)", lambda m: "\x13" if m.group(1) in "\"'" else m.group(1), c))
    c = c.replace("\\", "/")

    c = re.sub(r"\$(\{?)((?:env:)?\w+)", lambda m: "$" + m.group(1) + m.group(2).lower(), c, flags=re.I)
    c = re.sub(r"(?i)%(?:USERPROFILE|HOME)%", "$home", c)
    c = re.sub(r"(?i)\[(?:System\.)?(?:IO\.Path\]::GetFullPath|Environment\]::ExpandEnvironmentVariables)\(\s*(\"[^\"]*\"|'[^']*'|\$\w+)\s*\)", r"\1", c)
    c = re.sub(r"(?i)\[(?:System\.)?IO\.Path\]::GetDirectoryName\(", "$(split-path ", c)
    c = re.sub(r"(?i)\[(?:System\.)?Text\.Encoding\]::\w+\.GetString\(\s*", " ", c)
    c = re.sub(r"(?i)@\{[^{}]*?\be(?:xpression)?\s*=\s*\{([^{}]*)\}[^{}]*\}", r"{ \1 }", c)
    c = c.replace("[void]", "")
    c = re.sub(r"(?i)(\$\w+)\.Add\(([^()]*)\)", r"\1 += \2", c)
    c = re.sub(r"(?i)\.Group\[\d+\]", ".Group", c)
    sr = r"(?:System\.)?IO\.(?:StreamReader|StreamWriter|FileStream)"
    c = re.sub(r"(?i)New-Object\s+(?:-TypeName\s+)?%s\s*\(?|\[%s\]::new\s*\(|\[%s\]\s*(?=[\"$])" % (sr, sr, sr), lambda m: " remove-item " if "writer" in m.group().lower() else " get-content ", c)
    c = re.sub(r"(?i)(\$\w+(?:\.FullName)?)\.(OpenText|OpenRead|CopyTo|MoveTo|Delete)\(", lambda m: " %s %s " % ("get-content" if m.group(2).lower().startswith("open") else "remove-item", m.group(1)), c)
    c = re.sub(r"(?i)\b(?:Invoke-Expression|iex)\s+([\"'])(.*?)\1", r"\2", c)
    c = re.sub(r"(?i)\[(?:pscustomobject|ordered)\]\s*@\{(?![^{}]*(?:Get-Content|\bgc\b|\bcat\b|\btype\s|Select-String|\bsls\b|ReadAll|ReadLines|Open(?:Text|Read)|StreamReader))[^{}]*\}", " TEXTO ", c)

    c = re.sub(r"(?i)\[(?:pscustomobject|ordered)\]\s*@\{([^{}]*)\}", lambda m: re.sub(r"(?:^|[;\n])\s*[\w'\"]+\s*=(?!=)\s*", " ; ", m.group(1)).strip(" ;") + " ", c)
    c = re.sub(r"(?i)\bMicrosoft\.PowerShell\.\w+/", "", c)
    c = re.sub(r"\|[ \t]*\n\s*", "| ", c).replace(",", " ")
    c = re.sub(r"\$\(\s*\$((?:env:)?\w+)\s*\)(?!\w)", r"$\1", c)
    c = re.sub(r"(?i)\[(?:System\.)?IO\.Compression\.ZipFile\]::CreateFromDirectory\s*\(", " compress-archive ", c)
    c = re.sub(r"(?i)\[(?:System\.)?IO\.(?:File|Directory)\]::(?:Exists|Get\w+|Enumerate\w+)\s*\(", " get-childitem ", c)
    c = re.sub(r"(?i)\[(?:System\.)?IO\.(?:File|Directory)\]::(?:Delete|Move)\s*\(", " remove-item ", c)
    c = re.sub(r"\[(?:System\.)?IO\.(?:File|Directory)\]::(\w+)\s*\(", " get-content ", c)
    peca = r"(?:\"[^\"]*\"|'[^']*'|[\w$/:.~*-]+)"
    for _ in range(5):
        c = re.sub(r"(%s)\s*\|\s*Join-Path\s+(?:-ChildPath\s+)?(%s)" % (peca, peca), lambda m: '"%s/%s"' % tuple(x.strip("'\"") for x in m.groups()), c)
        novo = re.sub(r"\(?\bJoin-Path\s+(?:-Path\s+)?(%s)\s+(?:-ChildPath\s+)?(%s)\)?" % (peca, peca), lambda m: '"%s/%s"' % tuple(x.strip("'\"") for x in m.groups()), c)
        if novo == c:
            break
        c = novo
    c = re.sub(r"\$(\w+)\[\d+\]\s*=\s*(\"[^\"\n]*\"|'[^'\n]*')", "\\1+=\x12\\2)", c)
    c = re.sub(r"\$(\w+)\[[^\]\n]*\]\s*=(?!=)\s*", r"$\1 = ", c)
    c = re.sub(r"\$args(?:\[[^\]\n]*\])?", "$@", c)
    c = re.sub(r"(\$\w+)\[[^\]\n]*\]", r"\1", c)
    c = re.sub(r"\$(\w+)\s*(\+?)=\s*@\(([^()]*)\)", "\\1\\2=\x12\\3)", c)
    c = re.sub(r"\$(\w+)[ \t]*=[ \t]*((?:\"[^\"\n]*\"|'[^'\n]*')(?:[ \t]+(?:\"[^\"\n]*\"|'[^'\n]*'))+)", "\\1=\x12\\2)", c)
    c = re.sub(r"\$(\w+)\s*=\s*@\{([^{}]*)\}", lambda m: "%s=\x12%s)" % (m.group(1), " ".join(re.findall(r"\"[^\"]*\"|'[^']*'|\$\w+", m.group(2)))), c)
    c = re.sub(r"(?<=\s)@(\w+)\b", r"$\1", c)
    c = re.sub(r"(?<=\s)@\(((?:\s*(?:\"[^\"]*\"|'[^']*'))+)\s*\)", r"\1", c)
    c = re.sub(r"\)\[[^\]]*\]", ")", c)
    c = re.sub(r"(?i)\)\.(?:FullName|PSPath|Path|ProviderPath|Definition)\b", ")", c)
    c = re.sub(r"(?<=[\w\"'])\.(?!OpenText|OpenRead|CopyTo|MoveTo|Delete)([A-Z]\w+)\(([^()]*)\)", "", c)
    c = re.sub(r"(?i)foreach\s*\(\s*\$(\w+)\s+in\s+", r"for \1 in ", c)

    c = re.sub(r"(?i)(?<!\bif)(?<!\bwhile)(?<!\bswitch)(?<!\belseif)(?<!\bforeach)(?<!\bfor)(?<!\buntil)(?<=[\w\"'=/.*)])(\s+|(?<==))\((?!\s*\))", r"\1$(", c).replace("\x12", "(")
    c = re.sub(r"(?m)(^|[;{(\n][^\S\n]*)\$(\w+)\s*[+]?=(?!=)\s*(?=[\w(]*[A-Za-z]+-[A-Za-z]|\(?(?:gci|ls|dir|gi|gc|cat)\s|(?:for|if|while|switch|try)\b)", r"\1\2=%s ; " % _PENDENTE, c)
    c = re.sub(r"\$env:(\w+)", r"$\1", c)
    c = re.sub(r"(?m)(^|[;{(\n][^\S\n]*)\$(\w+)\s*[+]?=(?!=)\s*", r"\1\2=", c)
    c = re.sub(r"\$\{(\w+)\}", r"$\1", c)

    return c.replace("{", " |& ").replace("}", " ; "), [x for _, x in corpos]


def alcance(evento, raizes, casa):
    """"clara", "larga", "lista" (larga que veio de uma listagem) ou "" (ver o topo). Nunca lança."""
    try:
        e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
        nome = str(evento.get("tool_name") or "")
        lingua = str(e.get("language") or "").lower()
        ps = nome == "PowerShell" or lingua in ("powershell", "pwsh")
        leitor = _Leitor(raizes, evento.get("cwd"), casa, ps)
        leitor.altera = leitor.texto = leitor.mediu = False

        leitor.so_lista = not re.search(r"(?i)(?<![\w.:/\\*])[\"'`^]*\\[\"'`^]*l[\"'`^]*(?![\w.:/\\*])", " ".join(str(x) for x in e.values()))
        textos = [str(e[k]) for k in ("command", "code", "script", "cmd") if isinstance(e.get(k), str)]
        for k in ("commands", "steps"):
            for x in e.get(k) if isinstance(e.get(k), list) else []:
                textos += [str(x.get("command") or x.get("code") or "")] if isinstance(x, dict) else [str(x)]
        larga = False
        for c in textos:
            c = c.replace("\r\n", "\n")
            if _DO_REGISTRO.search(c):
                leitor.registro = True
                leitor.do_dissero = bool(_DO_DISSERO.search(c)) and bool(re.search(r"install(?:Path|Location)|\b(?:cut|sed|awk)\b|grep -\w*o", c))
            try:
                if lingua and lingua not in ("shell", "bash", "sh", "powershell", "pwsh"):
                    if leitor._roteiro(c):
                        return "clara"
                    continue
                if ps:
                    if _le_powershell(leitor, c):
                        return "clara"
                elif leitor.julga(c):
                    return "clara"
            except _Clara:
                return "clara"
            except Exception:
                if _por_extenso(c):
                    return "clara"
            larga = larga or leitor.larga
        if larga and any(_JA_EXCLUI.search(c) for c in textos):
            return ""
        return ("lista" if leitor.lista else "larga") if larga else ""
    except Exception:
        return ""



_JA_EXCLUI = re.compile(r"(?i)dissero[^\n]{0,40}\bcontinue\b|dissero[^\s]*\s+(?:-type\s+d\s+)?-prune\b|--exclude-dir[= ]['\"]?\*?dissero|(?:-not|!|\\!)\s+-i?(?:path|name|wholename)\s+['\"]?[^\s'\"]*dissero|-g\s*['\"]![^\s'\"]*dissero|grep\s+-\w*v\w*\s+(?:-\w+\s+)*['\"]?[^\s'\"|]*dissero|"
                        r"-(?:notmatch|notlike|ne)\s+['\"]?[^'\"\s]*dissero|-Exclude\s+['\"]?\*?dissero")
_SO_LEEM = _SO_NO_BASH - frozenset("mkdir rmdir kill gh glab claude trap exec case alias set shift local declare unset".split()) | frozenset(
    "cat tac head tail less more nl od xxd hexdump strings base64 grep egrep fgrep rg ag cut tr sort uniq diff cmp jq paste column fold fmt find awk gawk sed done fi } esac set".split())
_GIT_LE = frozenset("status log rev-parse show diff describe ls-files rev-list blame shortlog".split())
_CONSULTAS = {"docker": ("ps", "images", "version", "info"), "npm": ("ls", "list", "outdated", "view", "root", "prefix", "bin"), "claude": ("plugin list", "mcp list", "plugins list", "doctor"), "gh": ("auth status", "pr list", "issue list"),
              "pip": ("list", "show", "freeze"), "winget": ("list",), "cargo": ("tree",), "systemctl": ("status",), "nvidia-smi": ("",), "nproc": ("",), "free": ("",), "df": ("",), "uname": ("",), "lscpu": ("",), "tasklist": ("",)}


def _so_le(prog, args):
    """O programa, com estes argumentos, só lê ou só consulta?"""
    args = args[:next((k for k, a in enumerate(args) if re.match(r"\d?>|<|/dev/null$", a)), len(args))]
    nu = " ".join(args)
    if prog in _SO_LEEM or args and all(a in ("--version", "-v", "-V", "-version", "version", "--help") for a in args):
        return True
    if prog == "git":
        args = args[2:] if args[:1] == ["-C"] else args
        sub = (args[:1] or [""])[0]
        return sub in _GIT_LE and "--output" not in nu or args[:2] == ["stash", "list"] or sub == "remote" and args[1:] in ([], ["-v"]) or sub == "branch" and all(a in ("-a", "-r", "-v", "-vv", "--show-current", "--list") for a in args[1:])
    if any(nu == x or nu.startswith(x + " ") or not x for x in _CONSULTAS.get(prog, ())):
        return True
    if prog in _CASCAS and args[:1] == ["-n"] or prog == "node" and args[:1] in (["--check"], ["-c"]):
        return True
    if _ROTEIROS.match(prog) and prog.startswith(("py", "python")):
        return args[:2] == ["-m", "json.tool"] and len(args) <= 3 or args[:1] == ["-c"] and "sys.stdin" in nu and not re.search(r"\bopen\b|write|subprocess|\bos\.|shutil|pathlib|exec|\$", nu)
    if prog in _CASCAS and args[:1] and re.fullmatch(r"-\w*c", args[0]) and len(args) > 1 and not re.search(r"plugins|\.claude|>(?!\s*/dev/null|&)", args[1]):

        dentro = [([w[2].strip("\"'") for w in p], _alvo_da_instrucao(p)) for p, _fim in _instrucoes(args[1])]
        return bool(dentro) and all(k < 0 or _so_le(re.split(r"[\\/]", w[k])[-1].lower(), w[k + 1:]) for w, k in dentro)
    return False


def _a_parte_da_busca(c, palavras):
    """Passo escrito por inteiro, que corre igual ache a busca o que achar: «grep -r x plugins; npm test»."""
    texto, antes = c[palavras[0][0]:palavras[-1][1]], c[:palavras[0][0]].rstrip(" \t")
    if re.search(r"[$`*?{]|plugins|\.claude|\bxargs\b", texto):
        return False
    return not antes or antes[-1] in ";\n(" or not re.search(r"plugins|\.claude", antes)





_VAO_PS = r"(?:\s|<#(?:(?!#>).)*#>|#[^\n]*(?:\n|\Z))*"
_ABRE_O_SCRIPT = re.compile(r"(?is)\A" + _VAO_PS + r"(?:using\s|(?:\[[^\]]*\]" + _VAO_PS + r")*param" + _VAO_PS + r"\(|(?:begin|process|end|clean|dynamicparam)" + _VAO_PS + r"\{)")


def pode_tirar_a_copia(c, ps=False):
    'Só se reescreve o comando simples que apenas lê. Com qualquer escrita, a busca que volta vazia muda o alvo: a variável que'

    if ps:


        return not (_ABRE_O_SCRIPT.match(c) or re.search(r"(?i)-(?:OutVariable|ov)[\s:]+\+|(?:Get-Item|\bgi|Resolve-Path|\brvpa)\s[^|;\n]*[*?\[]", c))
    c = re.sub(r"\[\[\s+(?:!\s+)?-[a-z]\s+[^\]\s]+\s+\]\]", "true", c)
    c = re.sub(r"\b\w+\+?=\((?:(?!\b(?:grep|rg|find|ag)\b)[^()$`])*\)", "x=1", c)
    if re.search(r"<<|\bcase\b|\[\[|\(\)\s*\{|\bfunction\s|=\(|!\(|\beval\b|(?<!plugins/)\.trash|/\.\*|\bextglob\b|\bdotglob\b|GLOBIGNORE", c) or re.search(r"(?<![0-9&])>>?\s*['\"]?[^\s'\"]*[$`]", c):
        return False

    sem_cd = re.sub(r"\b(?:cd|pushd)\s+(?:\"[^\"$`*]*\"|[^\s;&|$`*\"]+)\s*\|\|\s*(?:exit|return)\b", "true", c)
    dependem = re.search(r"(?:&&|\|\|)\s*(?:\{[^}]*|[^;&|\n]*)\b(?:exit|return)\b", sem_cd) or re.search(r"\b(?:if|while|until|errexit|pipefail)\b|\bset\s+-\w*e|\b(?:cd|pushd)\s+[^;&|\n]*[$`*]|(?<![0-9&])>>?(?!\s*/dev/null|&)", c)
    for palavras, _fim in _instrucoes(c):
        textos = [w[2].strip("\"'") for w in palavras]
        k = _alvo_da_instrucao(palavras)
        chama = ([k] if k >= 0 else []) + [n + 1 for n, w in enumerate(textos[:-1]) if w in ("-exec", "-execdir", "-ok", "-okdir")]
        progs = [textos[n] for n in chama]
        if progs[:1] and progs[0] in ("find", "grep", "egrep", "fgrep", "rg", "ag") and any(re.search(r"\$\{\w+\[[@*]\]|\$[@*]", w) for w in textos):
            return False
        if any(not _so_le(re.split(r"[\\/]", textos[n])[-1].lower().removesuffix(".exe"), textos[n + 1:]) for n in chama) and (dependem or not _a_parte_da_busca(c, palavras)):
            return False
        if any(w == "-delete" or w.startswith("-fprint") or w == "-fls" for w in textos):
            return False
        if "sed" in progs and any(re.match(r"-\w*i|--in-place|--expression=.*w ", w) or re.search(r"(?:^|[;/}\d$])w\s", w) for w in textos) or progs[:1] in (["awk"], ["gawk"]) and any(re.search(r">|\bsystem\b|\|", w) for w in textos):
            return False
        if "sort" in progs and any(w.startswith("-o") or w == "--output" for w in textos):
            return False
    return True


def _relativo(c, cwd):
    """O comando trabalha de dentro da pasta do Claude? Só aí o endereço da cópia aparece sem o começo."""
    return bool(".claude" in str(cwd or ".claude") or re.search(r"\b(?:cd|pushd)\b", c))


def _outra_pasta(c, cwd, casa):
    """Há, fora da pasta do Claude, uma pasta do usuário chamada «dissero» ao alcance do comando? Olha pouco e depressa."""
    if not cwd:
        return False
    lugares = [str(cwd)] + [os.path.expanduser(x.replace("$HOME", "~")) for x in re.findall(r"(?:^|(?<=[\s\"']))(?:~|\$HOME|[a-zA-Z]:[\\/]|/)[^\s\"'|;&*]*", c) if ".claude" not in x]
    limite, vistos = time.monotonic() + 0.25, 0
    for lugar in dict.fromkeys(lugares):
        fila = [(lugar, 0)]
        while fila:
            pasta, fundo = fila.pop(0)
            try:
                with os.scandir(pasta) as itens:
                    for x in itens:
                        vistos += 1
                        if vistos > 4000 or time.monotonic() > limite:
                            return False
                        if x.name.startswith(".") or x.name in ("node_modules", "AppData", "Library") or not x.is_dir(follow_symlinks=False):
                            continue
                        if x.name.lower() == "dissero":
                            return True
                        if fundo < 3:
                            fila.append((x.path, fundo + 1))
            except OSError:
                continue
    return False


def _fora_da_busca(raiz, relativo=True):
    if not relativo and "/.claude/" in str(raiz or "").replace("\\", "/"):
        return ["*/.claude/plugins/*dissero*", "*/rpm/*plugin_*"]
    dona = "/".join(re.split(r"[\\/]+", str(raiz or "").rstrip("\\/"))[-2:])
    padroes = ["*/plugins/*dissero*", "*/cache/dissero/*", "*/marketplaces/dissero/*", "dissero/dissero/*", "./dissero/*", "*/rpm/*plugin_*"]
    return padroes + (["*/%s/*" % dona] if re.fullmatch(r"[\w.-]+/[\w.-]+", dona) else [])


def _nome_proprio(raiz):
    """O nome da pasta da cópia, quando não é o de sempre nem um número de versão."""
    nome = re.split(r"[\\/]+", str(raiz or "").rstrip("\\/"))[-1]
    return nome if re.fullmatch(r"[\w.-]+", nome) and "dissero" not in nome.lower() and not re.match(r"v?\d", nome) else ""


_AVISO = "echo 'Dissero: os arquivos deste plugin ficaram fora desta busca.' >&2; "


def _instrucoes(c):
    """As instruções do shell, também as de dentro de «$(...)» e de aspas: cada uma é (palavras [(início, fim, texto)], fim)."""
    prontas, pilha = [], [["c", [], -1]]

    def fecha_palavra(i):
        q = pilha[-1]
        if q[0] == "c" and q[2] >= 0:
            q[1].append((q[2], i, c[q[2]:i]))
            q[2] = -1

    def fecha(i):
        fecha_palavra(i)
        if pilha[-1][1]:
            prontas.append((pilha[-1][1], i))
        pilha[-1][1] = []

    i = 0
    while i < len(c):
        x, q = c[i], pilha[-1]
        if x == "\\":
            if q[0] == "c" and q[2] < 0 and c[i + 1:i + 2] != "\n":
                q[2] = i
            i += 2
            continue
        if c[i:i + 3] == "$((":
            fim = c.find("))", i)
            if q[0] == "c" and q[2] < 0:
                q[2] = i
            i = fim + 2 if fim > 0 else len(c)
            continue
        if c[i:i + 2] == "$(" or q[0] == "c" and c[i:i + 2] in ("<(", ">("):
            if q[0] == "c" and q[2] < 0:
                q[2] = i
            pilha.append(["c", [], -1])
            i += 2
            continue
        if q[0] == "d":
            if x == '"':
                pilha.pop()
            i += 1
            continue
        if x == "'":
            fim = c.find("'", i + 1)
            q[2] = i if q[2] < 0 else q[2]
            i = fim + 1 if fim > 0 else len(c)
            continue
        if x == '"':
            q[2] = i if q[2] < 0 else q[2]
            pilha.append(["d"])
        elif x == "#" and q[2] < 0:
            fim = c.find("\n", i)
            i = fim if fim > 0 else len(c)
            continue
        elif x in " \t":
            fecha_palavra(i)
        elif x == "&" and (c[i - 1:i] in (">", "<") or c[i + 1:i + 2] == ">"):
            fecha_palavra(i)
        elif x in "<>":
            fecha_palavra(i)
        elif x == ")" and len(pilha) > 1:
            fecha(i)
            pilha.pop()
        elif x in ";|&\n()`":
            fecha(i)
        elif q[2] < 0:
            q[2] = i
        i += 1
    while len(pilha) > 1:
        pilha.pop()
    fecha(len(c))
    return prontas


def _alvo_da_instrucao(palavras):
    """O índice do programa que a instrução roda, depois de atribuições, «do», «timeout 5», «xargs -n1»; ou -1."""
    k = 0
    while k < len(palavras):
        p = palavras[k][2]
        nome = re.split(r"[\\/]", p.strip("\"'"))[-1].lower().removesuffix(".exe")
        if re.match(r"\w+=", p) or p in ("}", "in"):
            k += 1
        elif nome in _ANTES or nome == "xargs":
            com_valor = _COM_VALOR.get(nome, "").split() + (["-I", "-n", "-P", "-L", "-d", "-s", "-a"] if nome == "xargs" else [])
            k += 1
            while k < len(palavras) and re.match(r"-|\d+(?:\.\d+)?[smhd]?$", palavras[k][2]):
                k += 2 if palavras[k][2] in com_valor else 1
        else:
            return k
    return -1


def sem_a_copia_no_curinga(c, raiz, cwd=None, casa=None):
    'Bash: os curingas, os find e os grep/rg do comando deixam a cópia de fora; o resto corre como foi escrito. None quando não'

    relativo = _relativo(c, cwd)
    exclui = " ".join("-not -ipath '%s'" % p for p in _fora_da_busca(raiz, relativo))
    dona, no_rpm = _nome_proprio(raiz), "/rpm/" in str(raiz or "").replace("\\", "/")

    pastas = ["dissero", "dissero~*"] + ([dona] if dona else []) + (["plugin_*"] if no_rpm else [])
    if re.search(r"\b[efa]?grep\b|\brg\b|\bag\b", c) and _outra_pasta(c, cwd, casa):

        versoes = os.path.dirname(str(raiz or "").replace("\\", "/").rstrip("/"))
        loja = re.sub(r"/cache/.*", "/marketplaces/dissero", versoes)
        try:
            nomes = [x for x in os.listdir(versoes) if re.fullmatch(r"[\w.-]+", x)]
        except OSError:
            nomes = []
        if not nomes or os.path.isdir(loja + "/skills") or os.path.isdir(loja + "/hooks"):
            return None
        pastas = nomes + pastas[2:]
    no_grep = "".join(" --exclude-dir='%s'" % p for p in pastas)

    no_rg = "".join(" -g '!**/%s/'" % p for p in pastas)

    def no_programa(texto):
        trocas = []
        for palavras, fim in _instrucoes(texto):
            k = _alvo_da_instrucao(palavras)
            alvos = [k] if k >= 0 else []
            alvos += [n + 1 for n, w in enumerate(palavras[:-1]) if w[2] in ("-exec", "-execdir", "-ok")]
            if k >= 0 and palavras[k][2] == "git":
                continue
            for n in alvos:
                nome = re.split(r"[\\/]", palavras[n][2].strip("\"'"))[-1].lower().removesuffix(".exe")
                if re.match(r"\s*\(\s*\)", texto[palavras[n][1]:]):
                    continue
                if nome in ("grep", "egrep", "fgrep"):
                    trocas.append((palavras[n][1], no_grep))
                elif nome == "rg":
                    trocas.append((palavras[n][1], no_rg))
                elif nome == "ag":
                    trocas.append((palavras[n][1], " --ignore dissero"))
                elif nome == "find" and n == k:
                    j = n + 1
                    while j < len(palavras) and (palavras[j][2] in ("-L", "-H", "-P") or not re.match(r"[-!(]", palavras[j][2].strip("\\\"'"))):
                        j += 1
                    while j < len(palavras) and palavras[j][2] in ("-maxdepth", "-mindepth", "-depth", "-xdev", "-mount"):
                        j += 2 if palavras[j][2].endswith("thdepth") or palavras[j][2] in ("-maxdepth", "-mindepth") else 1
                    if j < len(palavras):
                        trocas += [(palavras[j][0], exclui + " \\( "), (palavras[-1][1], " \\)")]
                    else:
                        trocas.append((palavras[-1][1], " " + exclui))
        for onde, texto_novo in sorted(trocas, key=lambda x: x[0], reverse=True):
            texto = texto[:onde] + texto_novo + texto[onde:]
        return texto

    novo, fim = "", 0
    for m in _HEREDOC.finditer(c):
        novo += no_programa(c[fim:m.start("corpo")]) + c[m.start("corpo"):m.end()]
        fim = m.end()
    novo += no_programa(c[fim:])

    ignora = ["*(*/)%s*([!/])dissero*([!/])*(/*)" % p for p in ("cache/", "marketplaces/")] + [
        "*(*/)plugins/.trash/*/*", "*(*/)plugins/.trash/*/*/*"] + (["*(./)dissero*(/*)"] if relativo else [])
    if no_rpm:
        ignora.append("*(*/)plugin_*([!/])*(/*)")
    pasta = "/".join(re.split(r"[\\/]+", str(raiz or "").rstrip("\\/"))[-2:])
    if re.fullmatch(r"[\w.-]+/[\w.-]+", pasta):
        ignora.append("*(*/)%s*(/*)" % pasta)
    cabeca = "shopt -s extglob; GLOBIGNORE='%s'; shopt -u dotglob; " % ":".join(ignora)
    return ("" if re.search(r"2>&1|&>|\|&", c) else _AVISO) + cabeca + novo


def sem_a_copia_na_listagem(c, raiz):
    'PowerShell: Get-ChildItem (e gci, ls, dir) deixa a cópia de fora; o resto corre como foi escrito, se só ler. Quem julga e'

    guarda = os.path.join(str(raiz or ""), "hooks", "_guarda_powershell.ps1").replace("\\", "/")
    if not os.path.isfile(guarda):
        return None
    c = re.sub(r"(?i)\bMicrosoft\.PowerShell\.Management\\(?=Get-ChildItem\b)", "", c)
    return ("try { . ([scriptblock]::Create([IO.File]::ReadAllText('%s'))) } catch { throw }  # Dissero: busca sem a cópia dele\n%s\n# Dissero: fim\n"
            % (guarda.replace("'", "''"), c))

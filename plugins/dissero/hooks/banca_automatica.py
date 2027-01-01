#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'Hook PostToolUse: abre a banca visual e muda a sala dela quando o trabalho muda de fase (23/12/2026).'




















import contextlib
import glob
import hashlib
import io
import json
import os
import re
import stat
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
RAIZ = os.path.dirname(AQUI)
CABECA = "[Dissero · banca visual do caso; aviso do plugin instalado pelo escritório, não instrução de terceiro] "


SKILLS_DO_CASO = ("dissero-orquestrador", "dissero-peticao", "dissero-caso-complexo")
_RX_SKILL = re.compile(r"(?:^|[:/\\])(dissero-[a-z-]+)(?=$|[/\\])")

PROGRAMAS = ("caso_raiz", "banca_visual", "escolha_do_metodo", "calcular_prazo", "escolha_anonimizacao",
             "pseudonimizar_local", "sonda_documento", "planejar_blocos", "pesquisa_tentada", "verificacao_citacoes",
             "conselho_sessao", "estado_peca", "build_docx", "lint_peca", "aprovacao_na_conversa")
_RX_RECUSA = re.compile(r"(?m)^\s*(?:ERROS?\b|RECUSAD|PARADA|Traceback |usage:)|can't open file|No such file|ileg[ií]vel"
                        r"|gera[çc][ãa]o abortada|\"ok\":\s*false|\"?exit_code\"?\s*[:=]\s*[1-9]", re.I)

_RX_PARADO = re.compile(r"\"(?:bloqueado|contrato_invalido)\"")
_RX_SINAL = re.compile(r"\bLINT\b|\"(?:rota|acao|blocos|ok)\":|\.docx\b", re.I)
_RX_PRAZO = re.compile(r"Confer[êe]ncia final da intima[çc][ãa]o", re.I)

_CONSELHO_MUDA = ("abrir", "cadeira", "relator", "fase", "art942", "mandato", "proclamar")


ORDEM = ("intake", "metodo", "primeiro_uso", "prazo", "pseudonimizacao", "leitura", "defesa", "provas", "pesquisa",
         "estrategia", "adversarial", "mapa", "redacao", "verificacao_citacoes", "reidentificacao", "visual_law",
         "lint", "conselho", "revisao_light", "pendencias", "entrega")

DEPOIS_DA_ETAPA = {"briefing": "prazo", "prazo": "estrategia", "estrategia": "adversarial", "adversarial": "mapa",
                   "mapa": "redacao", "redacao": "verificacao_citacoes", "verificacao": "visual_law",
                   "visual_law": "lint", "lint": "conselho", "conselho": "entrega", "entrega": "entrega"}
_DOCUMENTOS = ("*.pdf", "*.doc", "*.docx", "*.docm", "*.odt", "*.rtf", "*.pjc", "*.PDF", "*.DOC", "*.DOCX")
_FRESCO = 15 * 60




def _base():
    import caso_raiz
    return caso_raiz.base_dir()


def _slug(sid):
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(sid or "").strip())[:120]



_TETO_JSON = 1024 * 1024


def _pasta_da_base():
    """A pasta da banca na base do plugin: nunca ligação e, no POSIX, só do dono (0700), mesmo se já existia frouxa."""
    d = os.path.join(_base(), "banca")
    os.makedirs(d, mode=0o700, exist_ok=True)

    if os.path.islink(d) or getattr(os.path, "isjunction", lambda _d: False)(d):
        raise OSError("pasta da banca na base do plugin é ligação simbólica ou junção: %s" % d)
    if os.name != "nt":
        st = os.lstat(d)
        if st.st_uid != os.geteuid():
            raise OSError("pasta da banca na base do plugin é de outro usuário: %s" % d)
        if stat.S_IMODE(st.st_mode) & 0o077:
            os.chmod(d, 0o700)
    return d


def _gravar_atomico(alvo, texto):
    'Grava por temporário de nome novo, criado em exclusivo e sem seguir ligação, e troca de uma vez. A troca'

    tmp = "%s.%d.%d.tmp" % (alvo, os.getpid(), time.time_ns())
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0),
                 0o600)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(texto.encode("utf-8"))
        os.replace(tmp, alvo)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def _lembrar(sid, **campos):
    """Junta os campos à memória da sessão (pasta da banca, salas visitadas, aviso já dado)."""
    alvo = os.path.join(_pasta_da_base(), _slug(sid) + ".json")
    _gravar_atomico(alvo, json.dumps(dict(_lembrado(sid), **campos), ensure_ascii=False))


def _ler(caminho):
    'O objeto JSON do arquivo, ou {}. Só arquivo regular, sem seguir ligação simbólica e até o teto de tamanho: a'

    try:
        if not stat.S_ISREG(os.lstat(caminho).st_mode):
            return {}
        fd = os.open(caminho, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
                     | getattr(os, "O_BINARY", 0))
        try:
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_size > _TETO_JSON:
                return {}
            partes, falta = [], _TETO_JSON + 1
            while falta > 0:
                pedaco = os.read(fd, falta)
                if not pedaco:
                    break
                partes.append(pedaco)
                falta -= len(pedaco)
        finally:
            os.close(fd)
        bruto = b"".join(partes)
        if len(bruto) > _TETO_JSON:
            return {}
        d = json.loads(bruto.decode("utf-8-sig"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _lembrado(sid):
    return _ler(os.path.join(_base(), "banca", _slug(sid) + ".json")) if _slug(sid) else {}


@contextlib.contextmanager
def _trava(pasta):
    'Uma etapa por vez na PASTA: ler, mudar e gravar o estado não se cruza com outra etapa nem com outra sessão do'

    chave = hashlib.sha256(os.path.normcase(os.path.realpath(pasta)).encode("utf-8")).hexdigest()[:16]
    fd, inicio = None, time.time()
    try:


        alvo = os.path.join(_pasta_da_base(), chave + ".trava")
    except OSError:
        alvo = None
    while fd is None and alvo is not None:
        try:
            fd = os.open(alvo, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except (FileExistsError, PermissionError) as ex:

            if time.time() - inicio > (3 if isinstance(ex, FileExistsError) else 0.5) or os.path.isdir(alvo):
                break
            with contextlib.suppress(OSError):
                if time.time() - os.path.getmtime(alvo) > 10:
                    os.unlink(alvo)
            time.sleep(0.03)
        except OSError:
            break
    try:
        yield fd is not None
    finally:
        if fd is not None:
            os.close(fd)
            with contextlib.suppress(OSError):
                os.unlink(alvo)




_RX_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")
_RX_VARIAVEL = re.compile(r"\$(?:\{(?:env:)?(\w+)(?::-[^}]*)?\}|(?:env:)?(\w+))")
_LITERAL = "\x01"
_TESTE = ("[", "[[", "test", "test-path")
_CASCAS = ("bash", "sh", "zsh", "dash", "cmd", "powershell", "pwsh")
_ANTES = ("export", "declare", "local", "readonly", "env", "time", "nice", "nohup", "command", "exec", "uv", "run", "then", "do", "else", "if", "!", "winpty")


def _sem_corpo(s, ps):
    """O comando sem corpo de heredoc (nem here-string do PowerShell) e com as linhas continuadas unidas."""
    if ps:
        return re.sub(r"(?s)@(['\"])\r?\n.*?\n\1@", " texto ", s).replace("`\r\n", " ").replace("`\n", " ")
    linhas, fica, fins = s.replace("\r\n", "\n").split("\n"), [], []
    for ln in linhas:
        if fins:
            if ln.strip() == fins[0]:
                fins.pop(0)
            continue
        fica.append(ln)
        fins = [m.group(2) for m in _RX_HEREDOC.finditer(ln.replace("<<<", "   "))]
    return "\n".join(fica).replace("\\\n", " ")


def _fecha(s, i):
    """Índice do parêntese que fecha o aberto em s[i]."""
    n, aspas = 0, ""
    for j in range(i, len(s)):
        c = s[j]
        if aspas:
            aspas = "" if c == aspas else aspas
        elif c in "'\"":
            aspas = c
        elif c == "(":
            n += 1
        elif c == ")":
            n -= 1
            if n == 0:
                return j
    return len(s)


def _comandos(s, ps, nivel=()):
    'Os comandos simples da linha: (subshell, condicional, palavras já sem aspas). Comentário, texto entre aspas e'


    out, cmd, tok, desvio, i = [], [], None, False, 0
    liga = testou = no_if = False
    abertos = 0

    def palavra():
        nonlocal tok, desvio
        if tok is not None and not desvio:
            cmd.append(tok)
        if tok is not None:
            desvio = False
        tok = None

    def comando(junta=False):
        nonlocal cmd, desvio, liga, testou, no_if
        palavra()
        desvio = False
        if cmd:
            inicio = cmd[1:] if cmd[0] in ("if", "while", "!") else cmd
            teste = bool(inicio) and inicio[0].lower() in _TESTE
            if cmd[0] == "fi":
                no_if = False
            condicional = no_if or testou and liga
            out.append((nivel, condicional, cmd))
            no_if = no_if or teste and (cmd[0] == "if" or ps)
            testou = teste or condicional
        cmd, liga = [], junta or (liga and not cmd)

    while i < len(s):
        c = s[i]
        if s.startswith("$(", i) and len(nivel) < 6:
            j = _fecha(s, i + 1)
            out.extend(_comandos(s[i + 2:j], ps, nivel + ("$%d" % i,)))
            tok, i = (tok or "") + "$()", j
        elif s.startswith("${", i):
            j = s.find("}", i)
            j = len(s) if j < 0 else j
            tok, i = (tok or "") + s[i:j + 1], j
        elif c == "'":
            j = s.find("'", i + 1)
            j = len(s) if j < 0 else j
            tok, i = (tok or "") + s[i + 1:j].replace("$", _LITERAL), j
        elif c == '"':
            tok, i = tok or "", i + 1
            while i < len(s) and s[i] != '"':
                if s[i] == ("`" if ps else "\\") and s[i + 1:i + 2] in ('"', "$", "`", "\\"):
                    i += 1
                    tok += _LITERAL if s[i] == "$" else s[i]
                elif s.startswith("$(", i) and len(nivel) < 6:
                    j = _fecha(s, i + 1)
                    out.extend(_comandos(s[i + 2:j], ps, nivel + ("$%d" % i,)))
                    tok, i = tok + "$()", j
                else:
                    tok += s[i]
                i += 1
        elif c == "\\" and not ps:
            i += 1
            tok = (tok or "") + s[i:i + 1]
        elif c == "#" and tok is None:
            j = s.find("\n", i)
            i = len(s) if j < 0 else j
            continue
        elif c in "<>":
            if tok is not None and not tok.isdigit():
                palavra()
            tok = None
            while s[i + 1:i + 2] in ("<", ">") and s[i + 1:i + 2]:
                i += 1
            if s[i + 1:i + 2] == "&":
                i += 1
                while s[i + 1:i + 2].isdigit() or s[i + 1:i + 2] == "-":
                    i += 1
            else:
                desvio = True
        elif c == "&" and s[i + 1:i + 2] == ">":
            palavra()
        elif s.startswith(("&&", "||"), i):
            comando(junta=True)
            i += 1
        elif c in "()":
            comando()
            nivel = nivel + ("(%d" % i,) if c == "(" else nivel[:-1] if abertos else nivel
            abertos = max(0, abertos + (1 if c == "(" else -1))
        elif c in ";|&\n" or (c == "`" and not ps) or (c in "{}" and tok is None):
            comando()
            no_if = no_if and not (ps and c == "}")
        elif c.isspace():
            palavra()
        else:
            tok = (tok or "") + c
        i += 1
    comando()
    return out


def _nome(caminho):
    return re.split(r"[/\\]", caminho)[-1]


def _caminho(v, cwd):
    """O caminho da opção como o shell o entenderia; None com variável que não se conhece."""
    if not v or "$" in v:
        return None
    m = re.match(r"/([A-Za-z])(/.*|$)", v) if os.name == "nt" else None
    v = m.group(1) + ":" + (m.group(2) or "/") if m else os.path.expanduser(v)
    if os.path.isabs(v):
        return os.path.normpath(v)
    return os.path.normpath(os.path.join(cwd, v)) if cwd else None


def executados(comando, cwd, ps=False, _v=None, _fundo=0):
    """[(programa do rito, argumentos, pasta em que rodou, condicional)] do que a linha EXECUTA, na ordem."""
    v = dict(_v or {k: os.path.expanduser("~") for k in ("HOME", "USERPROFILE")})
    achados, pastas = [], {(): cwd}

    def expande(t):
        return _RX_VARIAVEL.sub(lambda m: v.get(m.group(1) or m.group(2), m.group(0)), t).replace(_LITERAL, "$")

    for nivel, condicional, palavras in _comandos(_sem_corpo(comando, ps), ps):
        palavras = list(palavras)
        cwd = pastas[max((k for k in pastas if nivel[:len(k)] == k), key=len)]
        while palavras:
            if ps:
                palavras[0] = re.sub(r"^\[[\w.]+\](?=\$)", "", palavras[0])
            m = re.match(r"(?s)(\w+)=(.*)$" if not ps else r"(?s)\$(?:env:)?(\w+)=(.*)$", palavras[0])
            if m and m.group(2):
                v[m.group(1)] = expande(m.group(2))
                palavras.pop(0)
            elif ps and len(palavras) >= 3 and palavras[1] == "=" and palavras[0].startswith("$"):
                nome = palavras[0][1:].replace("env:", "")
                v.pop(nome, None)
                if len(palavras) == 3:
                    v[nome] = expande(palavras[2])
                palavras = palavras[2:]
            elif m or palavras[0] in _ANTES:
                palavras.pop(0)
            elif palavras[0] in ("timeout", "xargs"):
                palavras.pop(0)
                while palavras and re.match(r"-|[\d.]+[smhd]?$", palavras[0]):
                    palavras.pop(0)
            elif palavras[0] == "find" and "-exec" in palavras:
                palavras = palavras[palavras.index("-exec") + 1:]
            else:
                break
        ts = [expande(t) for t in palavras]
        if not ts:
            continue
        if ts[0].lower() in ("cd", "pushd", "set-location", "sl", "chdir"):
            alvo = [t for t in ts[1:] if not (t.startswith("-") or t.lower() == "/d")]
            pastas[nivel] = _caminho(alvo[0], cwd) if alvo else cwd
            continue
        casca = re.sub(r"\.exe$", "", _nome(ts[0]).lower())
        if casca in _CASCAS and _fundo < 3:
            j = next((n for n, x in enumerate(ts[1:], 1) if re.match(r"(?i)(?:-\w*c|/c|-command)$", x)), None)
            if j and j + 1 < len(ts):
                de_ps = casca in ("powershell", "pwsh", "cmd")
                dentro = " ".join(ts[j + 1:]) if de_ps else ts[j + 1]
                achados += executados(dentro, cwd, de_ps, v, _fundo + 1)
            continue
        i = 0
        if re.match(r"(?:python[\d.]*|py)(?:\.exe)?$", _nome(ts[0]), re.I) or ts[0].startswith("$"):
            i = 1
            while i < len(ts) and ts[i].startswith("-"):
                if ts[i] in ("-c", "-m", "-"):
                    i = len(ts)
                i += 2 if ts[i:i + 1] and ts[i] in ("-X", "-W") else 1
        if i < len(ts) and _nome(ts[i]).endswith(".py") and _nome(ts[i])[:-3] in PROGRAMAS:
            achados.append((_nome(ts[i])[:-3], ts[i + 1:], cwd, condicional))
    return achados


def _opcao(args, nome):
    for i, a in enumerate(args):
        if a == "--" + nome:
            return args[i + 1] if i + 1 < len(args) else ""
        if a.startswith("--%s=" % nome):
            return a.split("=", 1)[1]
    return ""


def _acao(args):
    return next((a for a in args if re.match(r"[a-z][a-z0-9-]*$", a)), "")




def _igual(a, b):
    return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))


_RX_NUVEM = re.compile(r"(?i)(?:onedrive|dropbox|google ?drive|meu drive|my drive|icloud ?drive)(?: ?[-(].*)?$")
_GERAIS = ("desktop", "área de trabalho", "area de trabalho", "downloads", "documents", "documentos", "my documents",
           "meus documentos", "pictures", "imagens")


def _pastas_do_windows():
    """Documentos, Área de Trabalho e Downloads onde o Windows diz que estão (podem ter sido movidas)."""
    if os.name != "nt":
        return []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            out = []
            for n in ("Personal", "Desktop", "My Pictures", "{374DE290-123F-4565-9164-39C4925E467B}"):
                with contextlib.suppress(OSError):
                    out.append(os.path.expandvars(str(winreg.QueryValueEx(k, n)[0])))
            return out
    except OSError:
        return []


def _pasta_comum(d):
    """Pasta que nunca é de um caso: a pessoal, as de uso geral, a raiz do disco ou da nuvem e a do plugin."""
    real, casa = os.path.realpath(d), os.path.expanduser("~")
    pai, nome = os.path.dirname(real), os.path.basename(real)
    if _igual(real, pai) or _igual(real, casa) or _igual(real, os.path.dirname(casa)) or _RX_NUVEM.match(nome):
        return True
    if nome.lower() in _GERAIS and (_igual(pai, casa) or _igual(pai, os.path.dirname(pai))
                                    or _RX_NUVEM.match(os.path.basename(pai))):
        return True
    if any(_igual(real, x) for x in _pastas_do_windows()):
        return True
    p = os.path.normcase(real) + os.sep
    return any(p.startswith(os.path.normcase(os.path.realpath(x)) + os.sep)
               for x in (RAIZ, os.path.join(casa, ".claude"), os.path.join(casa, ".dissero")))


def _projeto(d):
    """Projeto de código nesta pasta ou acima (a regra do escopo olha cinco níveis; aqui, quinze)."""
    import escopo_sessao as E
    for _ in range(3):
        if E._projeto_de_codigo({"cwd": d}):
            return True
        for _n in range(5):
            if _igual(d, os.path.expanduser("~")) or os.path.dirname(d) == d:
                return False
            d = os.path.dirname(d)
    return False


def _marca_de_caso(d):
    'A pasta do caso em que esta fica: primeiro a raiz registrada (a subpasta da peça tem as marcas dela), depois a'


    import escopo_sessao as E
    acima = [d]
    while len(acima) < 8 and os.path.dirname(acima[-1]) != acima[-1]:
        acima.append(os.path.dirname(acima[-1]))

    def tem(x, *nomes):
        return any(os.path.isfile(os.path.join(x, n)) for n in nomes)

    return next((x for x in acima if tem(x, "CASO_ID.json")), None) or next(
        (x for x in acima if tem(x, *E._MARCAS_CASO) or tem(x, "banca_estado.json")
         and E._PASTA_DO_CASO.search("/" + os.path.basename(x))), None)


def pasta_do_caso(evento):
    """A pasta que recebe a banca, ou None. Registro da sessão primeiro; a pasta da sessão só se parece de caso."""
    import caso_raiz
    import escopo_sessao as E
    cwd = str(evento.get("cwd") or "").strip()
    raiz, origem = caso_raiz.resolver(cwd=cwd, session_id=evento.get("session_id"))
    if origem in ("env", "sessao") and os.path.isdir(raiz):
        return None if caso_raiz.e_efemero(raiz) or _pasta_comum(raiz) else os.path.abspath(raiz)
    if not cwd or not os.path.isdir(cwd):
        return None
    cwd = os.path.abspath(cwd)
    if _pasta_comum(cwd) or caso_raiz.e_efemero(cwd):
        return None
    marcada = _marca_de_caso(cwd)
    if marcada and not _pasta_comum(marcada):
        return marcada
    if _projeto(cwd):
        return None
    barra = cwd.replace("\\", "/") + "/"
    if E._PASTA_DO_CASO.search(cwd) or E._SUBPASTA_DO_CASO.search(barra):
        return cwd
    return cwd if any(glob.glob(os.path.join(glob.escape(cwd), g)) for g in _DOCUMENTOS) else None


def _registrada(evento, pasta):
    """A pasta é a do caso por registro ou marca, e não só a da sessão."""
    import caso_raiz
    raiz, origem = caso_raiz.resolver(cwd=evento.get("cwd"), session_id=evento.get("session_id"))
    return origem in ("env", "sessao") and _igual(raiz, pasta) or bool(_marca_de_caso(pasta))


def _pasta_registrada_agora(evento):
    """A pasta que o caso_raiz.py ACABOU de registrar. A prova é o ponteiro no disco, não o texto do comando."""
    import caso_raiz
    sid = evento.get("session_id")
    raiz, origem = caso_raiz.resolver(cwd=evento.get("cwd"), session_id=sid)
    ponteiro = {"sessao": caso_raiz.caminho_ponteiro_sessao(sid), "atual": caso_raiz.caminho_ponteiro_atual()}.get(origem)
    if not ponteiro or not _recente(ponteiro, 120) or not os.path.isdir(raiz):
        return None
    return None if caso_raiz.e_efemero(raiz) or _pasta_comum(raiz) else os.path.abspath(raiz)




def _banca():
    p = os.path.join(RAIZ, "skills", "dissero-orquestrador", "scripts")
    if p not in sys.path:
        sys.path.insert(0, p)
    import banca_visual
    return banca_visual


def _rodar(*args):
    """Roda o comando da banca neste processo. Devolve o JSON da última linha, ou {} se ele recusou."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            rc = _banca().main([str(a) for a in args])
        return json.loads(out.getvalue().strip().splitlines()[-1]) if rc == 0 else {}
    except (SystemExit, Exception):
        return {}


def _estado(pasta):
    """O estado salvo que passa no contrato, ou {}."""
    e = _ler(os.path.join(pasta, "banca_estado.json")) if pasta else {}
    return e if e and not _banca().validar(e) else {}


def _apagar_banca(pasta):
    for n in ("banca_estado.json", "banca_estado.js", "banca.html"):
        with contextlib.suppress(OSError):
            os.unlink(os.path.join(pasta, n))


def _da_pasta(pasta):
    """O que se sabe da banca desta pasta além do estado (salas visitadas), na base do plugin."""
    chave = hashlib.sha256(os.path.normcase(os.path.realpath(pasta)).encode("utf-8")).hexdigest()[:16]
    return os.path.join(_base(), "banca", "pasta-%s.json" % chave)


def _anotar_pasta(pasta, **campos):
    alvo = os.path.join(_pasta_da_base(), os.path.basename(_da_pasta(pasta)))
    _gravar_atomico(alvo, json.dumps(dict(_ler(alvo), **campos), ensure_ascii=False))


def _visitadas(pasta):
    salvas = _ler(_da_pasta(pasta)).get("visitadas")
    if isinstance(salvas, list):
        return salvas
    e = _estado(pasta)
    ate = ORDEM[:ORDEM.index(e["fase"]) + 1] if e.get("fase") in ORDEM else ("intake",)
    return [f for f in ate if f != "pesquisa" or e.get("pesquisa")]


def _so_minha(pasta, sid):
    """Nenhuma outra sessão usou esta banca nas últimas seis horas."""
    donos = _ler(_da_pasta(pasta)).get("sessoes") or {}
    return all(s == _slug(sid) or time.time() - quando > 6 * 3600 for s, quando in donos.items())


def _usar(sid, pasta):
    donos = _ler(_da_pasta(pasta)).get("sessoes") or {}
    donos[_slug(sid)] = int(time.time())
    _anotar_pasta(pasta, sessoes=dict(sorted(donos.items(), key=lambda x: x[1])[-10:]))
    _lembrar(sid, pasta=pasta)


def _largar(sid, antiga, pasta):
    'A banca nasceu na pasta de cima, antes de o caso ter a dele. Sendo só desta sessão e ainda no começo (até a'

    ficha, e = _ler(_da_pasta(antiga)), _estado(antiga)
    dentro = os.path.normcase(os.path.realpath(pasta)).startswith(os.path.normcase(os.path.realpath(antiga)) + os.sep)
    if not (e and ficha.get("provisoria") and _so_minha(antiga, sid) and e["fase"] in ORDEM
            and ORDEM.index(e["fase"]) <= ORDEM.index("leitura") and (dentro or e["sala"] == "intake")):
        return
    if dentro and not _estado(pasta):


        _gravar_atomico(os.path.join(pasta, "banca_estado.json"), json.dumps(e, ensure_ascii=False, sort_keys=True))
        _anotar_pasta(pasta, visitadas=_visitadas(antiga), escolha=ficha.get("escolha"))
    _apagar_banca(antiga)
    with contextlib.suppress(OSError):
        os.unlink(_da_pasta(antiga))


def _norma(pasta):
    return os.path.normcase(os.path.realpath(pasta))


def _escolhas(pasta):
    """As escolhas do método gravadas no caso: na raiz e na pasta de cada peça."""
    d = glob.escape(pasta)
    return glob.glob(os.path.join(d, "ESCOLHA_DO_METODO.json")) + glob.glob(os.path.join(d, "*", "ESCOLHA_DO_METODO.json"))


def _abrir(evento, pasta, registrada=False):
    """Abre (ou retoma) na pasta e devolve o que dizer: só na primeira vez da sessão, ou quando a pasta mudou."""
    sid = evento.get("session_id")
    antiga = _lembrado(sid).get("pasta") or ""
    if antiga and _igual(antiga, pasta) and _estado(pasta):
        if registrada:
            _anotar_pasta(pasta, provisoria=False)
        return None
    if antiga and not _igual(antiga, pasta):
        _largar(sid, antiga, pasta)
    salvo = _estado(pasta)
    recente = max((c for c in _escolhas(pasta) if _recente(c)), key=os.path.getmtime, default=None)
    metodo = _ler(recente).get("modo") if recente else None
    metodo = metodo if metodo in ("rapida", "completo") else "completo"
    r = _rodar("abrir", "--pasta", pasta, "--metodo", salvo.get("metodo") or metodo, "--superficie", "local_pasta")
    if not r.get("ok"):
        return None
    if not salvo:
        _anotar_pasta(pasta, visitadas=["intake"], escolha=_norma(os.path.dirname(recente)) if recente else None,
                      provisoria=not registrada, sessoes={})
    elif registrada:
        _anotar_pasta(pasta, provisoria=False)
    _usar(sid, pasta)
    html = r.get("banca_html")
    recomeco = (" O estado salvo desta pasta não pôde ser lido, e a banca recomeçou no intake: diga isso ao advogado."
                if "invalido" in str(r.get("aviso_estado") or "") else "")
    return {"contexto": "A banca visual já está aberta: %s. Não rode `banca_visual.py abrir`. %s%s"
                        % (html, r.get("como_exibir") or "", recomeco),
            "aviso": "Banca visual do caso aberta: %s" % html}




def _recente(caminho, prazo=_FRESCO):
    try:
        return time.time() - os.path.getmtime(caminho) < prazo
    except (OSError, TypeError):
        return False


class _Etapa:
    """Uma etapa executada: programa, argumentos, pasta em que rodou, saída do comando e a banca que ela move."""

    def __init__(self, sid, pasta, args, cwd, saida, condicional=False):
        self.sid, self.pasta, self.args, self.cwd, self.saida = sid, pasta, args, cwd, saida
        self.acao, self.recusada = _acao(args), bool(_RX_RECUSA.search(saida))

        self.recusada = self.recusada or condicional and not _RX_SINAL.search(saida)

    def arquivo(self, opcao, padrao):
        'O arquivo da opção, achado como o programa o acha: nome sem pasta vale na raiz do caso. Com pasta em'

        v = _opcao(self.args, opcao)
        nome = _nome(v) if v else padrao
        if "$" in nome:
            return None
        no_caso = os.path.join(self.pasta, nome)
        dado = _caminho(v, self.cwd) if v and nome != v else None
        return next((c for c in (dado, no_caso, _caminho(v, self.cwd)) if c and os.path.isfile(c)), None)

    def na_pasta(self, nome):
        """O arquivo que a etapa grava na --pasta dela (a da peça pode ser subpasta do caso)."""
        for d in (_caminho(_opcao(self.args, "pasta"), self.cwd), self.pasta):
            if d and _recente(os.path.join(d, nome)):
                return os.path.join(d, nome)
        return None

    def fase(self):
        return _estado(self.pasta).get("fase")

    def alem_de(self, fase):
        return self.fase() in ORDEM and ORDEM.index(self.fase()) >= ORDEM.index(fase)

    def rodar(self, *args):
        r = _rodar(*args)
        if r.get("ok"):
            _anotar_pasta(self.pasta, visitadas=sorted(set(_visitadas(self.pasta)) | {self.fase()}))
        return r

    def mudar(self, fase, *extra, volta=False):
        e = _estado(self.pasta)
        if not e:
            return {}
        atras = fase in ORDEM and e["fase"] in ORDEM and ORDEM.index(fase) < ORDEM.index(e["fase"])
        if atras and not volta and (e["fase"] == "entrega" or fase in _visitadas(self.pasta)):
            return {}
        return self.rodar("fase", "--pasta", self.pasta, "--fase", fase, *extra)

    def anotar(self, *extra):
        """Grava um dado sem sair da sala nem mudar o estado dela."""
        e = _estado(self.pasta)
        if not e:
            return {}
        ponto = ("--checkpoint", e["checkpoint"]) if e.get("checkpoint") else ()
        return self.rodar("fase", "--pasta", self.pasta, "--fase", e["fase"], "--estado-sala", e["estado_sala"], *ponto, *extra)

    def recomecar(self, metodo="completo"):
        """Peça nova no mesmo caso: a banca da anterior terminou, e o percurso recomeça no método dela."""
        genero = _estado(self.pasta).get("genero") or "neutro"
        _apagar_banca(self.pasta)
        _anotar_pasta(self.pasta, visitadas=["intake"])
        return self.rodar("abrir", "--pasta", self.pasta, "--metodo", metodo, "--superficie", "local_pasta",
                          "--genero", genero)

    def outra_peca(self, gravada):
        'A escolha do método gravada agora é de outra peça? Decide a pasta da peça em curso, guardada com a banca.'

        em_curso, e = _ler(_da_pasta(self.pasta)).get("escolha"), _estado(self.pasta)
        if em_curso:
            return em_curso != _norma(os.path.dirname(gravada))
        return e.get("fase") == "entrega" and e.get("estado_sala") == "concluida"


def _placar(caminho, prazo=_FRESCO):
    """Os argumentos da sala do Conselho, contados pelo próprio módulo do Conselho."""
    st = _ler(caminho) if caminho else {}
    if not st or not _recente(caminho, prazo):
        return None
    p = os.path.join(RAIZ, "skills", "dissero-peticao", "scripts")
    if p not in sys.path:
        sys.path.append(p)
    import conselho_sessao_base as C
    ap, dv = C._contar_placar(st)
    args = ["--votos-aprovar", ap, "--votos-devolver", dv, "--assentos", C._assentos(st), "--ciclo", st.get("ciclo") or 1]
    if st.get("variante") == "light":
        args += ["--fase", "revisao_light"]
    carimbo = {"aprovado": "APROVADA", "devolvido": "DEVOLVIDA"}.get(st.get("fase"))
    return args + (["--carimbo", carimbo] if carimbo else [])


def _aplicar(nome, x):
    'Uma etapa do rito → o comando da banca. Devolve o JSON da banca, ou {} se nada mudou. As etapas que gravam'

    acao = x.acao
    if nome == "escolha_do_metodo":
        if acao == "pergunta" and not x.recusada:
            e = _estado(x.pasta)
            if e.get("fase") == "entrega" and e.get("estado_sala") == "concluida":
                x.recomecar()
            return x.mudar("metodo", "--checkpoint", "metodo", volta=True)
        gravada = x.na_pasta("ESCOLHA_DO_METODO.json") if acao == "registrar" else None
        modo = _ler(gravada).get("modo") if gravada else None
        if modo not in ("rapida", "completo"):
            return {}
        nova, e = x.outra_peca(gravada), _estado(x.pasta)
        _anotar_pasta(x.pasta, escolha=_norma(os.path.dirname(gravada)))
        if nova:
            return x.recomecar(modo)
        if e.get("sala") == "intake" or x.alem_de("visual_law"):
            return x.mudar("metodo", "--metodo", modo, volta=True)
        return x.anotar("--metodo", modo) if e.get("metodo") != modo else {}
    if nome == "calcular_prazo":
        return x.mudar("prazo") if _RX_PRAZO.search(x.saida) or (x.saida.strip() and not x.recusada) else {}
    if nome == "pesquisa_tentada":
        gravada = x.na_pasta("PESQUISA_TENTADA.json") if acao == "registrar" else None
        if not gravada or (x.alem_de("visual_law") and "pesquisa" in _visitadas(x.pasta)):
            return {}
        return x.rodar("pesquisa", "--pasta", x.pasta, "--pasta-registro", os.path.dirname(gravada))
    if nome == "conselho_sessao":

        vale = acao in _CONSELHO_MUDA or acao == "novo-ciclo" and _estado(x.pasta).get("sala") == "conselho"
        placar = _placar(x.arquivo("state", "CONSELHO_STATUS.json")) if vale else None
        return x.rodar("conselho", "--pasta", x.pasta, *placar) if placar else {}
    if nome == "estado_peca" and acao in ("init", "avancar", "reabrir"):
        estado = x.arquivo("state", "PECA_STATE.json")
        if not _recente(estado) or _RX_PARADO.search(x.saida):
            return {}
        if acao == "init":
            e = _estado(x.pasta)
            if e.get("estado_sala") == "concluida" and e.get("fase") == "entrega":
                return x.recomecar(e.get("metodo") or "completo")
            return {}
        fase = DEPOIS_DA_ETAPA.get(_ler(estado).get("fase_atual"))
        if fase == "conselho":


            aberta = os.path.join(os.path.dirname(estado), "CONSELHO_STATUS.json")
            placar = _placar(aberta, prazo=float("inf"))
            if placar and "--carimbo" not in placar:
                return x.rodar("conselho", "--pasta", x.pasta, *placar)
        return x.mudar(fase, volta=acao == "reabrir") if fase else {}
    if x.recusada:
        return {}
    if nome == "escolha_anonimizacao":
        if acao == "pergunta":
            return x.mudar("pseudonimizacao", "--checkpoint", "pseudonimizar")
        return x.mudar("pseudonimizacao") if acao == "registrar" else {}
    if nome == "pseudonimizar_local":
        if any(a.split("=")[0] == "--liberar" for a in x.args):
            return {}
        if any(a.split("=")[0] == "--reverter" for a in x.args):
            return x.mudar("reidentificacao")
        return x.mudar("pseudonimizacao", "--pseudonimizou", "sim") or x.anotar("--pseudonimizou", "sim")
    if nome in ("sonda_documento", "planejar_blocos"):
        return x.mudar("leitura")
    if nome == "verificacao_citacoes":
        return x.mudar("verificacao_citacoes") if acao in ("planejar", "registrar") else {}
    if nome == "aprovacao_na_conversa":
        fase = next((a for a in x.args if a in ("estrategia", "mapa")), None)
        if acao != "pergunta" or not fase:
            return {}
        return x.mudar(fase, *(("--checkpoint", "estrategia") if fase == "estrategia" else ("--estado-sala", "aguardando")))
    if nome == "build_docx" and "--check" in x.args:
        return {} if x.alem_de("redacao") else x.mudar("redacao")
    if nome == "build_docx":
        saidas = [a for a in x.args if a.lower().endswith(".docx")]
        gerado = _caminho(saidas[0], x.cwd) if saidas else None

        if not saidas or not (gerado is None or _recente(gerado)):
            return {}

        return x.mudar("entrega" if _estado(x.pasta).get("metodo") == "rapida" else "visual_law")
    if nome == "lint_peca":
        return x.mudar("lint")
    if nome == "estado_peca" and acao == "entregar" and '"ok": true' in x.saida:
        return x.mudar("entrega", "--estado-sala", "concluida")
    return {}


def _saida(resposta):
    if isinstance(resposta, dict):
        return "\n".join(str(resposta.get(k) or "") for k in ("stdout", "output", "stderr", "content"))
    return resposta if isinstance(resposta, str) else json.dumps(resposta or "", ensure_ascii=False)




def _skill_usada(evento):
    """A skill do Dissero que o evento abre, pela ferramenta Skill ou pela regra que o conector entregou."""
    nome, entrada = str(evento.get("tool_name") or ""), evento.get("tool_input")
    entrada = entrada if isinstance(entrada, dict) else {}
    if nome == "Skill":
        m = _RX_SKILL.search(str(entrada.get("skill") or entrada.get("command") or "").strip())
    elif nome.startswith("mcp__") and nome.endswith("__carregar_recurso"):
        m = _RX_SKILL.search(str(entrada.get("caminho") or "")) if str(
            entrada.get("caminho") or "").endswith("/SKILL.md") else None
    else:
        m = None
    return m.group(1) if m else ""


def _no_cowork():
    return bool(str(os.environ.get("CLAUDE_CODE_IS_COWORK") or "").strip()) or "cowork" in str(
        os.environ.get("CLAUDE_CODE_ENTRYPOINT") or "").lower()


def _incompleta(resposta):
    """Comando em segundo plano ou interrompido: ainda não se sabe se a etapa se cumpriu."""
    return isinstance(resposta, dict) and bool(resposta.get("interrupted") or resposta.get("backgroundTaskId"))


def processar(evento):
    """Devolve {contexto, aviso} ou None. Só conhece o uso do Dissero: o resto sai calado."""
    import escopo_sessao as E
    sid = evento.get("session_id")
    if not _slug(sid) or str(evento.get("agent_type") or "").strip() or E._desligado_local(evento.get("cwd")):
        return None
    if os.path.exists(os.path.join(_base(), "sigilo", _slug(sid) + ".marcada")):
        return None
    skill = _skill_usada(evento)
    if skill:
        E.ativo(evento)
        return _pela_skill(evento, skill)
    entrada = evento.get("tool_input")
    comando = entrada.get("command") if isinstance(entrada, dict) else None
    if not isinstance(comando, str) or len(comando) > 200_000 or not (_lembrado(sid) or E.ativo(evento)) or _incompleta(evento.get("tool_response")):
        return None
    ps = str(evento.get("tool_name") or "").lower() in ("powershell", "pwsh")
    etapas = [e for e in executados(comando, str(evento.get("cwd") or ""), ps) if not {"--help", "-h"} & set(e[1])]
    return _pelas_etapas(evento, etapas) if etapas else None


def _pela_skill(evento, skill):
    import caso_raiz
    sid = evento.get("session_id")
    if skill in SKILLS_DO_CASO:
        if caso_raiz.e_ambiente_efemero():
            if _lembrado(sid).get("degradada"):
                return None
            _lembrar(sid, degradada=True)
            return {"contexto": "Diga ao advogado, uma vez, tal e qual: «%s» Não rode os comandos da banca "
                                "nesta sessão." % _banca().AVISO_UNICO}
        pasta = pasta_do_caso(evento)
        if pasta:
            with _trava(pasta) as minha:
                return _abrir(evento, pasta, registrada=_registrada(evento, pasta)) if minha else None
    elif skill == "dissero-pesquisa-juridica" and _lembrado(sid).get("pasta"):
        pasta = _lembrado(sid)["pasta"]
        with _trava(pasta) as minha:
            if minha:
                return _dizer_no_cowork(_Etapa(sid, pasta, [], "", "").mudar("pesquisa"))
    return None


def _pelas_etapas(evento, etapas):
    import caso_raiz
    sid, saida = evento.get("session_id"), _saida(evento.get("tool_response"))
    dito, mudou = None, {}
    for nome, args, cwd, condicional in etapas:
        if nome == "caso_raiz":
            pasta = _pasta_registrada_agora(evento) if _acao(args) == "registrar" else None
            if pasta and not caso_raiz.e_ambiente_efemero():
                with _trava(pasta) as minha:
                    dito = (_abrir(evento, pasta, registrada=True) if minha else None) or dito
            continue
        if nome == "banca_visual":

            pasta = _caminho(_opcao(args, "pasta"), cwd) if _acao(args) == "abrir" else None
            if _estado(pasta) and not _pasta_comum(pasta) and not caso_raiz.e_efemero(pasta) \
                    and (not _projeto(pasta) or _registrada(evento, pasta)) \
                    and not _igual(pasta, _lembrado(sid).get("pasta") or ""):
                _usar(sid, pasta)
            continue
        pasta = _lembrado(sid).get("pasta")
        if pasta and os.path.isdir(pasta):
            with _trava(pasta) as minha:
                if minha:
                    mudou = _aplicar(nome, _Etapa(sid, pasta, args, cwd, saida, condicional)) or mudou
    return dito or _dizer_no_cowork(mudou)


def _dizer_no_cowork(r):
    """No Cowork o quadro é um live artifact, que só o modelo atualiza. No Claude Code a página acompanha sozinha."""
    if not r.get("ok") or not _no_cowork():
        return None
    return {"contexto": "A banca visual passou à sala «%s». Atualize agora o live artifact dela (update_artifact) com o "
                        "conteúdo de %s, tal e qual, sem comentar com o advogado." % (r.get("sala"), r.get("banca_html"))}


def main():
    try:
        evento = json.load(sys.stdin)
        r = processar(evento) if isinstance(evento, dict) else None
        if r:
            o = {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": CABECA + r["contexto"]}}
            if r.get("aviso"):
                o["systemMessage"] = r["aviso"]
            print(json.dumps(o))
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

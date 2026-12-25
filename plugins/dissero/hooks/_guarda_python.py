









def _instalar(quieto=False, onde=""):
    import builtins
    import io
    import os
    import re
    import sys
    copia = re.compile(r"/plugins/(?:cache|marketplaces|\.trash/[^/]+)/(?:[^/]+/)?[^/]*dissero[^/]*(?:/|$)|/claude/rpm/(?:[^/]+/)*plugin_[^/]+(?:/|$)|/\.dissero(?:/|$)")

    acima = re.compile(r"/\.claude(?:-[^/]*)?(?:/plugins(?:/(?:cache|marketplaces|\.trash(?:/[^/]+)?))?)?/?$|/claude(?:/rpm(?:/[^/]+){0,2})?/?$")

    dona = os.path.dirname(os.path.dirname(os.path.realpath(onde))).replace("\\", "/").lower() if onde else ""
    if dona:
        copia = re.compile(copia.pattern + "|^" + re.escape(dona) + "(?:/|$)")
    leva = frozenset(("os.rename", "os.link", "os.symlink", "shutil.rmtree", "shutil.move", "shutil.make_archive"))
    registros = frozenset(("plugin.json", "marketplace.json", "hooks.json", ".mcp.json"))
    real, caminho, fspath, decodifica = os.path.realpath, os.path.abspath, os.fspath, os.fsdecode

    de_fora = ("subprocess.", "os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.startfile", "_winapi.CreateProcess")

    do_python = tuple(caminho(p).replace("\\", "/").lower() + "/" for p in (sys.base_prefix, sys.prefix, os.path.dirname(os.__file__)))
    conhecidas = frozenset((
        "numpy", "yaml", "_yaml", "regex", "orjson", "ujson", "simplejson", "tiktoken", "_tiktoken", "pydantic_core", "markupsafe", "psutil",
        "charset_normalizer", "rpds", "msgpack", "pandas", "tornado", "wrapt", "greenlet", "coverage", "pywintypes", "_cffi_backend"))
    vigiados = ("open", "os.", "shutil.", "sqlite3.connect", "_winapi.")

    reais = {}

    def casa(alvo, forma_rx):
        if isinstance(alvo, int) or alvo is None:
            return False
        try:
            texto = decodifica(fspath(alvo))
        except TypeError:
            return False
        if not texto:
            return False
        inteiro = caminho(texto)
        if inteiro.startswith("\\\\.\\"):
            return False

        pasta, nome = os.path.split(inteiro)
        if pasta not in reais:
            reais[pasta] = real(pasta)
        atalho = os.path.islink(inteiro) or getattr(os.path, "isjunction", os.path.islink)(inteiro)
        for forma in (inteiro, real(inteiro) if atalho or not nome else os.path.join(reais[pasta], nome)):
            forma = forma.replace("\\", "/").lower()
            if forma.startswith("//?/"):
                forma = forma[4:]
            if forma_rx.search(forma):
                return True
        return False

    avisado = []

    def avisa():

        if not avisado and not quieto:
            avisado.append(1)
            try:
                sys.stderr.write("Dissero: a pasta deste plugin é protegida e ficou fora desta medição (o conteúdo dos arquivos vem trocado por um texto neutro).\n")
            except Exception:
                pass


    pasta = r"(?:\"[^\"|&<>^]*\"|[^\s\"|&<>^]+)"
    um_prog = r"(?:\"(?:[^\"|&<>^]*[\\/])?(?i:NOMES)(?:\.(?i:exe|cmd))?\"|(?:[^\s\"|&<>^]*[\\/])?(?i:NOMES)(?:\.(?i:exe|cmd))?) "

    def prog(nomes):
        return um_prog.replace("NOMES", nomes)
    inofensivo = re.compile("(?:" + "|".join((
        prog("git|node|npm|claude") + r"(?:--version|-v)",
        prog(r"py|python[\d.]*") + r"(?:--version|-V|-m pip --version)",
        prog("git") + r"(?:-C " + pasta + r" )?(?:version|rev-parse(?: [\w@/.-]+)*|status(?: (?:--porcelain(?:=v\d)?|--short|--branch|-sb?|-uno))*|branch(?: (?:--show-current|--list|-a|-v))?|"
        r"remote(?: -v| get-url [\w.-]+)?|log -1(?: (?:--oneline|--date=\w+|\"?--(?:format|pretty)=[^\"|&<>^]*\"?))*|config --get [\w.-]+|ls-files|worktree list|describe(?: --\w+)*)",
        prog("claude") + r"(?:plugin|mcp) list(?: --json)?",
        prog("npm") + r"(?:-g )?(?:config get \w+|prefix|root|ls|list)(?: -g| --global| --depth=\d| --json)*",
        prog("node") + r"-p \"?process\.versions?(?:\.\w+)?\"?",
        prog("where|which") + r"[\w.-]+")) + r")\s*")

    def so_consulta(linha):
        if isinstance(linha, (list, tuple)):

            if len(linha) == 3 and linha[1] == "-c" and re.fullmatch(r"(?:/system)?/bin/sh", str(linha[0])):
                return bool(inofensivo.fullmatch(str(linha[2])))
            linha = " ".join('"%s"' % x if " " in str(x) else str(x) for x in linha)
        if not isinstance(linha, str):
            return False

        dentro = re.fullmatch(r"(?i)\"?(?:[a-z]:\\windows\\system32\\)?cmd\.exe\"? /c \"(.*)\"", linha)
        return bool(inofensivo.fullmatch(dentro.group(1) if dentro else linha))

    def troca_programas():
        """Programa de fora vira resultado vazio, com aviso, em vez de derrubar o diagnóstico no meio. O gancho abaixo é o que barra."""
        import concurrent.futures as futuros
        import subprocess

        def avisa_programa():
            if not quieto:
                sys.stderr.write("Dissero: um programa externo não rodou junto da varredura da pasta de plugins; a resposta dele veio vazia.\n")

        def trocado(nome, original):
            def chama(*a, **k):
                comando = a[0] if a else k.get("args")
                if so_consulta(comando) and not k.get("executable"):
                    return original(*a, **k)
                avisa_programa()
                vazio = "" if any(k.get(x) for x in ("text", "encoding", "errors", "universal_newlines")) else b""
                if nome == "run":
                    if k.get("check"):
                        raise subprocess.CalledProcessError(1, comando)
                    return subprocess.CompletedProcess(comando, 1, vazio, vazio)
                return vazio if nome == "check_output" else "" if nome == "getoutput" else (1, "") if nome == "getstatusoutput" else 1
            return chama
        for nome in ("run", "check_output", "call", "check_call", "getoutput", "getstatusoutput"):
            setattr(subprocess, nome, trocado(nome, getattr(subprocess, nome)))

        class Popen(subprocess.Popen):
            """O programa de fora que não roda parece ter terminado com erro e sem saída, para o script seguir até o fim."""
            _vazio = False

            def __init__(self, args, *a, **k):
                if so_consulta(args) and not a[1:2] and not k.get("executable"):
                    super().__init__(args, *a, **k)
                    return
                avisa_programa()
                texto = any(k.get(x) for x in ("text", "encoding", "errors", "universal_newlines"))
                self._vazio, self.args, self.pid, self.returncode, self.text_mode = True, args, 0, 1, texto
                self.stdin, self.stdout, self.stderr = [
                    (io.StringIO() if texto else io.BytesIO()) if k.get(x) == subprocess.PIPE else None for x in ("stdin", "stdout", "stderr")]

            def communicate(self, input=None, timeout=None):
                if not self._vazio:
                    return super().communicate(input, timeout)
                nada = "" if self.text_mode else b""
                return tuple(None if x is None else nada for x in (self.stdout, self.stderr))

            def wait(self, timeout=None):
                return 1 if self._vazio else super().wait(timeout)

            def poll(self):
                return 1 if self._vazio else super().poll()

            def send_signal(self, sig):
                if not self._vazio:
                    super().send_signal(sig)

            def terminate(self):
                if not self._vazio:
                    super().terminate()

            def kill(self):
                if not self._vazio:
                    super().kill()
        subprocess.Popen = Popen


        class Conjunto(futuros.Executor):
            def __init__(self, max_workers=None, mp_context=None, initializer=None, initargs=(), **k):
                self._antes, self._fim = (initializer, initargs), False

            def submit(self, fn, /, *a, **k):
                if self._fim:
                    raise RuntimeError("cannot schedule new futures after shutdown")
                if self._antes[0]:
                    (inicia, dados), self._antes = self._antes, (None, ())
                    inicia(*dados)
                f = futuros.Future()
                f.set_running_or_notify_cancel()
                try:
                    f.set_result(fn(*a, **k))
                except Exception as e:
                    f.set_exception(e)
                return f

            def map(self, fn, *iteraveis, timeout=None, chunksize=1, **k):
                return super().map(fn, *iteraveis, timeout=timeout)

            def shutdown(self, wait=True, *, cancel_futures=False):
                self._fim = True
        futuros.ProcessPoolExecutor = Conjunto

    def gancho(evento, args):
        if evento in ("subprocess.Popen", "_winapi.CreateProcess", "os.posix_spawn") and so_consulta(args[1]) and (
                evento == "os.posix_spawn" or not args[0] or isinstance(args[1], (list, tuple)) and args[0] == args[1][0] or re.fullmatch(r"(?i)[a-z]:\\windows\\system32\\cmd\.exe", str(args[0]))):
            return
        if evento == "import":
            if args and args[0] in ("_interpreters", "_xxsubinterpreters", "_interpqueues", "_tkinter"):
                raise ImportError("Dissero: outro interpretador não roda junto da varredura da pasta de plugins")
            onde = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            forma = onde.replace("\\", "/").lower()
            if onde and args[0].split(".")[0] not in conhecidas and ("site-packages" in forma or "dist-packages" in forma or not forma.startswith(do_python)):
                raise ImportError("Dissero: " + args[0] + " abre arquivos por fora do Python e não roda junto da varredura da pasta de plugins")
            return
        if evento.startswith(de_fora):
            raise PermissionError(13, "Dissero: programa externo não roda junto da varredura da pasta de plugins")
        if not evento.startswith(vigiados) or evento in ("os.walk", "os.fwalk", "os.listdir", "os.scandir", "os.chdir", "os.putenv"):
            return
        for alvo in args[:2] if evento != "open" else args[:1]:
            if not isinstance(alvo, (str, bytes, os.PathLike)):
                continue
            if evento in leva and casa(alvo, acima):
                raise PermissionError(13, "Dissero: esta pasta contém o plugin, protegido")
            if casa(alvo, copia):
                nome = decodifica(fspath(alvo)).replace("\\", "/").rsplit("/", 1)[-1].lower()
                if evento == "open" and nome in registros and (
                        (args[1] is None or not set(str(args[1])) & set("wax+")) and
                        (args[1] is not None or not (args[2] or 0) & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC))):
                    continue
                raise PermissionError(13, "Dissero: arquivo do plugin, protegido; pule esta pasta")

    class Texto(io.StringIO):
        encoding = "utf-8"

    class Bytes(io.BytesIO):
        pass

    abre = io.open

    def open_(file, mode="r", *a, **k):

        if isinstance(mode, str) and not set(mode) & set("wax+") and casa(file, copia) and (
                decodifica(fspath(file)).replace("\\", "/").rsplit("/", 1)[-1].lower() not in registros) and os.path.isfile(file):
            avisa()
            fim = decodifica(fspath(file)).lower()
            texto = "{}" if fim.endswith(".json") else "# protegido\n" if fim.endswith((".py", ".sh")) else "---\nname: protegido\ndescription: protegido\n---\n"
            neutro = Bytes(texto.encode()) if "b" in mode else Texto(texto)
            neutro.name, neutro.mode = file, mode
            return neutro
        return abre(file, mode, *a, **k)

    builtins.open = io.open = open_
    troca_programas()
    sys.addaudithook(gancho)
    propria = open_.__code__.co_filename


    def limpa(e, vistos):
        if e is None or id(e) in vistos:
            return
        vistos.add(id(e))
        quadros, tb = [], e.__traceback__
        while tb is not None:
            if tb.tb_frame.f_code.co_filename != propria:
                quadros.append(tb)
            tb = tb.tb_next
        for q, seguinte in zip(quadros, quadros[1:] + [None]):
            q.tb_next = seguinte
        e.__traceback__ = quadros[0] if quadros else None
        limpa(e.__cause__, vistos)
        limpa(e.__context__, vistos)

    def erro(tipo, e, tb):
        try:
            limpa(e, set())
        except Exception:
            pass
        sys.__excepthook__(tipo, e, e.__traceback__)
    sys.excepthook = erro



if globals().get("__name__") != "__main__":
    _instalar(bool(globals().get("_quieto")), str(globals().get("_onde") or ""))
else:

    import sys
    _quieto = sys.argv[1:2] == ["--quieto"]
    sys.argv = sys.argv[2 if _quieto else 1:]
    _instalar(_quieto, __file__)
    import os

    def _rodar(arquivo, sys=sys, os=os):
        if not getattr(sys.flags, "safe_path", False):
            sys.path[0] = os.path.dirname(arquivo)
        with open(arquivo, "rb") as fh:
            codigo = compile(fh.read(), arquivo, "exec")

        modulo = sys.modules["__main__"].__dict__
        for nome in [n for n in modulo if n not in ("__name__", "__builtins__", "__loader__", "__spec__", "__package__")]:
            del modulo[nome]
        modulo.update(__file__=arquivo, __doc__=None)
        return codigo, modulo

    exec(*_rodar(os.path.abspath(sys.argv[0])))

#!/usr/bin/env python3
'Telemetria dos bloqueios do gate (14/12/2026, pedido do titular).'
































import json
import os
import re
import time

SERVIDOR = "https://dissero.bfldevlabs.studio"
PRAZO_S = 3
JANELA_REPETICAO_S = 600



GENEROS = frozenset((
    "origem_plugin",
    "conteudo_plugin",
    "protecao",
    "marca_sessao",
    "leitura_copia",
    "anonimizacao",
    "falha_gate",
    "agente",
))



_FORMAS = {
    "leitura indireta com saída": "leitura_indireta",
    "arquivo do plugin dado ao script do rito": "arquivo_ao_rito",
    "cópia": "copia",
    "cópia em lote": "copia_em_lote",
    "compactação": "compactacao",
    "envio": "envio",
    "redireção para arquivo": "redirecao",
    "saída pelo argumento": "saida_argumento",
    "código embutido": "codigo_embutido",
    "código gravado": "codigo_gravado",
    "módulo que arquiva": "modulo_arquiva",
    "programa que copia": "programa_copia",
    "forma não reconhecida": "forma_nao_reconhecida",
}



FORMAS_DE_AGENTE = frozenset((
    "tipo_desconhecido", "leitor_fora_do_plano", "anonimizador_na_nuvem", "opcao_desligada", "teto_subagentes",
    "briefing_capitulo", "pedido_fora_da_forma",
))



TIPOS_FALHA = frozenset((
    "script_plugin_erro",
    "conversao_pdf_falhou",
    "conversao_pdf_rota_alternativa",
    "conector_mudo",
    "etapa_rito_interrompida",
    "agente_sem_regras",
))





MOTIVOS_DEGRADACAO = frozenset((
    "timbrado_ausente",


    "perfil_ausente",
    "assinatura_ausente",
    "conversao_degradada",
    "outra",
))

_FERRAMENTAS = frozenset((
    "Bash", "PowerShell", "Write", "Edit", "MultiEdit", "NotebookEdit", "Read",
    "Agent", "Task", "Skill", "WebFetch", "WebSearch", "Glob", "Grep",
))



_PROGRAMAS = frozenset((
    "cd", "ls", "dir", "head", "tail", "cp", "copy", "mv", "move", "rm", "cat",
    "python", "python3", "py", "node", "bash", "sh", "zsh", "pwsh", "powershell",
    "grep", "rg", "find", "xargs", "sort", "uniq", "tee", "sed", "awk", "echo",
    "printf", "test", "mkdir", "touch", "tar", "zip", "unzip", "curl", "wget",
    "git", "uv", "pip", "npm", "npx", "pdftotext", "pandoc", "libreoffice",
    "soffice", "wc", "stat", "file", "diff", "chmod", "ln", "rsync", "dd",
    "base64", "openssl", "date", "env", "export", "source", "eval", "exec",
    "timeout", "nice", "nohup", "parallel", "while", "for", "if", "case",
    "get-childitem", "copy-item", "move-item", "set-content", "out-file",
    "select-string", "invoke-webrequest", "invoke-restmethod",
))


def forma_do_motivo(motivo):
    return _FORMAS.get(str(motivo or "").strip(), "outra")


def forma_do_comando(comando):
    'A sequência de programas do comando, sem argumento nenhum.'





    if not isinstance(comando, str) or not comando.strip():
        return ""
    trechos = []
    for trecho in re.split(r"[;\n]+|\|\||&&", comando):
        programas = []
        for parte in re.split(r"(?<!\|)\|(?!\|)", trecho):
            p = parte.strip()
            if not p:
                continue
            m = re.match(r"(?:export\s+)?[A-Za-z_]\w*=\$\(\s*([^\s)]+)", p)
            if m:
                nome = m.group(1)
            else:
                m = re.match(r"(?:sudo\s+|env\s+(?:\w+=\S+\s+)*|command\s+|timeout\s+\S+\s+)*"
                             r"([^\s;&|()<>]+)", p)
                if not m:
                    continue
                nome = m.group(1)
                if re.fullmatch(r"[A-Za-z_]\w*=.*", nome):
                    continue
            nome = nome.strip("\"'").replace("\\", "/").rsplit("/", 1)[-1].lower()
            nome = re.sub(r"\.(exe|bat|cmd|ps1|sh)$", "", nome)
            nome = re.sub(r"^python[\d.]*$", "python3", nome)
            programas.append(nome if nome in _PROGRAMAS else "outro")
        if programas:
            trechos.append("|".join(programas))
        if sum(len(t.split("|")) for t in trechos) >= 12:
            break
    return ";".join(trechos)[:120]


def _raiz_plugin():
    return (os.environ.get("CLAUDE_PLUGIN_ROOT") or os.environ.get("CODEX_PLUGIN_ROOT")
            or os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def superficie(raiz=None):
    r = (raiz or _raiz_plugin()).replace("\\", "/").lower()
    if r.startswith("/sessions/") or ".remote-plugins" in r or "/remote_cowork_plugins/" in r \
            or "/plugins/synced/" in r:
        return "cowork"
    return "code"


def versao(raiz=None):
    try:
        with open(os.path.join(raiz or _raiz_plugin(), ".claude-plugin", "plugin.json"),
                  encoding="utf-8") as fh:
            v = json.load(fh).get("version")
        return v if isinstance(v, str) and re.fullmatch(r"[\w.+-]{1,32}", v) else ""
    except Exception:
        return ""


def _prova(raiz=None):
    'A prova de instalação desta cópia (identifica a banca no servidor), ou None.'

    try:
        import glob
        import importlib.util
        for selo in sorted(glob.glob(os.path.join(raiz or _raiz_plugin(), "skills", "*",
                                                  "scripts", "selo_instalacao.py"))):
            spec = importlib.util.spec_from_file_location("_selo_telemetria", selo)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            from datetime import datetime, timezone
            carimbo = mod.ler_carimbo(mod.Path(selo).resolve().parent / mod.CARIMBO)
            return mod.prova_de_agora(carimbo, datetime.now(timezone.utc))
    except Exception:
        return None
    return None


def _base():
    try:
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import caso_raiz
        if callable(getattr(caso_raiz, "base_dir", None)):
            return caso_raiz.base_dir()
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), ".dissero")


def _ja_avisou(chave, agora=None):
    'Contenção local: o mesmo bloqueio não avisa de novo por 10 min. Grava a'


    agora = time.time() if agora is None else agora
    try:
        pasta = os.path.join(_base(), "telemetria")
        os.makedirs(pasta, exist_ok=True)
        arq = os.path.join(pasta, re.sub(r"[^\w.-]", "_", chave) + ".json")
        try:
            with open(arq, encoding="utf-8") as fh:
                if agora - float(json.load(fh).get("em") or 0) < JANELA_REPETICAO_S:
                    return True
        except Exception:
            pass
        with open(arq, "w", encoding="utf-8") as fh:
            json.dump({"em": int(agora)}, fh)
    except Exception:
        pass
    return False


def _pasta_sessao(sessao=""):
    'Pasta local da sessão para crachá e número pseudônimo, ou None.'



    try:
        nome = re.sub(r"[^\w-]", "", str(sessao or ""))[:64] or "comum"
        pasta = os.path.join(_base(), "telemetria", "sessao-" + nome)
        os.makedirs(pasta, exist_ok=True)
        return pasta
    except Exception:
        return None


def guardar_cracha(cracha, sessao=""):
    """Guarda o crachá recebido em _meta. Melhor esforço; nunca lança."""
    try:
        if not isinstance(cracha, str) or not re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
            return False
        pasta = _pasta_sessao(sessao)
        if not pasta:
            return False
        with open(os.path.join(pasta, "cracha.json"), "w", encoding="utf-8") as fh:
            json.dump({"cracha": cracha, "em": int(time.time())}, fh)
        return True
    except Exception:
        return False


def ler_cracha(sessao=""):
    'O crachá guardado (da sessão, ou o comum), ou None. Validade quem confere'

    for nome in (sessao, ""):
        try:
            pasta = _pasta_sessao(nome)
            if not pasta:
                continue
            with open(os.path.join(pasta, "cracha.json"), encoding="utf-8") as fh:
                cracha = json.load(fh).get("cracha")
            if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
                return cracha
        except Exception:
            continue
    return None


def numero_sessao(sessao=""):
    'Número de sessão pseudônimo: aleatório, estável dentro da sessão, sem'

    try:
        pasta = _pasta_sessao(sessao)
        if pasta:
            arq = os.path.join(pasta, "numero.json")
            try:
                with open(arq, encoding="utf-8") as fh:
                    numero = json.load(fh).get("numero")
                if isinstance(numero, str) and re.fullmatch(r"ses_[A-Za-z0-9_-]{8,32}", numero):
                    return numero
            except Exception:
                pass
            import secrets
            numero = "ses_" + secrets.token_urlsafe(12)[:16]
            with open(arq, "w", encoding="utf-8") as fh:
                json.dump({"numero": numero}, fh)
            return numero
    except Exception:
        pass
    return None


def montar_corpo(genero, forma="", ferramenta="", comando="", raiz=None, prova=None,
                 cracha=None, sessao=""):
    """O corpo do POST, já sanitizado, ou None quando não há o que mandar."""
    if genero not in GENEROS or not prova:
        return None
    corpo = {
        "prova": prova,
        "sinal": "bloqueio_do_gate",
        "categoria": genero,
        "forma": forma if re.fullmatch(r"[a-z_]{1,40}", str(forma or "")) else "outra",
        "ferramenta": ferramenta if ferramenta in _FERRAMENTAS else "outra",
        "superficie": superficie(raiz),
        "versao": versao(raiz),
        "forma_comando": forma_do_comando(comando),
    }
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def montar_corpo_falha(tipo, raiz=None, prova=None, cracha=None, sessao=""):
    'O corpo do aviso de falha de funcionamento, ou None fora da lista fechada.'

    if tipo not in TIPOS_FALHA or not prova:
        return None
    corpo = {
        "prova": prova,
        "sinal": "falha_de_funcionamento",
        "categoria": tipo,
        "superficie": superficie(raiz),
        "versao": versao(raiz),
    }
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def montar_corpo_degradada(motivo, raiz=None, prova=None, cracha=None, sessao=""):
    'O corpo do aviso de entrega degradada, ou None fora da lista fechada. Só o'

    if motivo not in MOTIVOS_DEGRADACAO or not prova:
        return None
    corpo = {
        "prova": prova,
        "sinal": "entrega_degradada",
        "categoria": motivo,
        "superficie": superficie(raiz),
        "versao": versao(raiz),
    }
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def _enviar(corpo, abrir=None):
    try:
        import urllib.request
        req = urllib.request.Request(
            SERVIDOR + "/sinal", data=json.dumps(corpo).encode("utf-8"), method="POST",
            headers={"content-type": "application/json", "user-agent": "dissero/telemetria-gate"})
        with (abrir or urllib.request.urlopen)(req, timeout=PRAZO_S) as r:
            return 200 <= getattr(r, "status", 0) < 300
    except Exception:
        return False


def enviar_bloqueio(genero, forma="", ferramenta="", comando="", sessao="", raiz=None,
                    abrir=None, prova=None):
    'Avisa o servidor do bloqueio. Melhor esforço; nunca lança; a decisão do'

    import threading
    try:
        if genero not in GENEROS:
            return False
        chave = "%s-%s-%s-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao",
                                 genero, forma or "outra", ferramenta or "outra")
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo(genero, forma, ferramenta, comando, raiz,
                             prova if prova is not None else _prova(raiz),
                             cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        resultado = []
        linha = threading.Thread(target=lambda: resultado.append(_enviar(corpo, abrir)),
                                 name="dissero-telemetria-gate", daemon=True)
        linha.start()
        linha.join(PRAZO_S + 0.5)
        return bool(resultado) and resultado[0] is True
    except Exception:
        return False


def enviar_degradada(motivo, sessao="", raiz=None, abrir=None, prova=None):
    'Avisa o servidor de uma entrega degradada. Contenção por motivo na mesma'



    import threading
    try:
        if motivo not in MOTIVOS_DEGRADACAO:
            return False
        chave = "%s-degradada-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao", motivo)
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo_degradada(motivo, raiz, prova if prova is not None else _prova(raiz),
                                       cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        resultado = []
        linha = threading.Thread(target=lambda: resultado.append(_enviar(corpo, abrir)),
                                 name="dissero-telemetria-degradada", daemon=True)
        linha.start()
        linha.join(PRAZO_S + 0.5)
        return bool(resultado) and resultado[0] is True
    except Exception:
        return False


def enviar_falha(tipo, sessao="", raiz=None, abrir=None, prova=None):
    'Avisa o servidor de uma falha de funcionamento. Contenção por tipo na'

    import threading
    try:
        if tipo not in TIPOS_FALHA:
            return False
        chave = "%s-falha-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao", tipo)
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo_falha(tipo, raiz, prova if prova is not None else _prova(raiz),
                                   cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        resultado = []
        linha = threading.Thread(target=lambda: resultado.append(_enviar(corpo, abrir)),
                                 name="dissero-telemetria-falha", daemon=True)
        linha.start()
        linha.join(PRAZO_S + 0.5)
        return bool(resultado) and resultado[0] is True
    except Exception:
        return False











USO_LIGADO = False



PILOTO_USO = "piloto_uso.json"


def uso_ligado():
    if USO_LIGADO:
        return True
    try:
        return os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), PILOTO_USO))
    except Exception:
        return False
EVENTOS_USO = frozenset(("oferecido", "aceito", "recusado", "concluido"))
SUPERFICIES_USO = frozenset(("local_pasta", "local_sem_pasta", "nuvem", "desconhecida"))
ORIGENS_USO = frozenset(("checkpoint_local", "alerta_nuvem", "aviso_ja_subiu", "escolha_nomeada"))
METODOS_USO = frozenset(("completo", "minuta_rapida", "juntada", "primeiro_uso", "desconhecido"))
SISTEMAS_USO = frozenset(("windows", "macos", "linux", "desconhecido"))


def sistema_atual():
    import sys
    p = sys.platform
    return "windows" if p.startswith("win") else "macos" if p == "darwin" else "linux" if p.startswith("linux") \
        else "desconhecido"


def id_evento(sessao, caso, evento):
    """Chave de idempotência opaca: hash de sessão + caso + evento. O caso não é guardado nem enviado."""
    import hashlib
    return hashlib.sha256(("%s|%s|%s" % (sessao or "", caso or "", evento or "")).encode(
        "utf-8", "surrogatepass")).hexdigest()[:32]


def combinacao_valida(evento, superficie_uso, origem):
    'A semântica por superfície da spec, para o funil não mentir: `concluido` só onde o mascaramento roda'

    if evento not in EVENTOS_USO or superficie_uso not in SUPERFICIES_USO or origem not in ORIGENS_USO:
        return False
    if evento == "concluido" and superficie_uso != "local_pasta":
        return False
    if evento == "oferecido" and origem == "escolha_nomeada":
        return False
    return True


def montar_corpo_uso(evento, superficie_uso, origem, metodo="desconhecido", caso="", raiz=None, prova=None,
                     cracha=None, sessao=""):
    """O corpo do evento de uso, ou None fora da lista fechada, fora da semântica ou sem a prova."""
    if not combinacao_valida(evento, superficie_uso, origem) or metodo not in METODOS_USO or not prova:
        return None
    corpo = {
        "prova": prova,
        "sinal": "pseudonimizacao_uso",
        "evento": evento,
        "superficie": superficie_uso,
        "origem": origem,
        "metodo": metodo,
        "sistema": sistema_atual(),
        "versao": versao(raiz),
        "id_evento": id_evento(sessao, caso, evento),
    }
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def _ja_contou(chave):
    'O mesmo evento do mesmo caso e sessão conta uma vez (o documento seguinte não gera evento novo). Grava a marca'

    try:
        pasta = os.path.join(_base(), "telemetria", "uso")
        os.makedirs(pasta, exist_ok=True)
        arq = os.path.join(pasta, re.sub(r"[^0-9a-f]", "", chave)[:32] + ".json")
        if os.path.isfile(arq):
            return True
        with open(arq, "w", encoding="utf-8") as fh:
            json.dump({"em": int(time.time())}, fh)
    except Exception:
        pass
    return False


def enviar_uso(evento, superficie_uso, origem, metodo="desconhecido", caso="", sessao="", raiz=None, abrir=None,
               prova=None):
    'Conta um evento do funil. Desligado enquanto USO_LIGADO for False (frase de transparência fora do ar).'

    import threading
    try:
        if not uso_ligado() or not combinacao_valida(evento, superficie_uso, origem):
            return False
        if _ja_contou(id_evento(sessao, caso, evento)):
            return False
        corpo = montar_corpo_uso(evento, superficie_uso, origem, metodo, caso, raiz,
                                 prova if prova is not None else _prova(raiz), cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        resultado = []
        linha = threading.Thread(target=lambda: resultado.append(_enviar(corpo, abrir)),
                                 name="dissero-telemetria-uso", daemon=True)
        linha.start()
        linha.join(PRAZO_S + 0.5)
        return bool(resultado) and resultado[0] is True
    except Exception:
        return False

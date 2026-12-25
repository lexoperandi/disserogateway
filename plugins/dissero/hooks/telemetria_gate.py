#!/usr/bin/env python3
'Telemetria dos bloqueios do gate (14/12/2026, pedido do titular).'
































import base64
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


    "texto codificado": "texto_codificado",
    "envio de arquivo": "envio_arquivo",
    "busca a partir de pasta acima da cópia": "busca_acima_da_copia",
    "texto do plugin no que ia gravar": "texto_do_plugin",
    "falha na regra origem": "falha_regra_origem",
    "falha na regra conteudo": "falha_regra_conteudo",
}




FORMAS_DO_SIGILO = frozenset((
    "pergunta_antes", "atalho_do_caso", "codigo_da_protecao", "leitura_anonimizada", "leitura_pjc", "copia_fora_da_sessao",
    "ferramenta_com_marca", "arquivo", "alvo_comando", "script_executado", "envio",
))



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
    "ferramenta_falhou",
))




FERRAMENTA_CLASSES = frozenset(("leitor_paginas", "agente", "mcp", "script", "conector"))
ERRO_CLASSES = frozenset(("parametro_invalido", "timeout", "recusa", "exit", "outro"))





SINAL_METODO = "metodo_da_peca"
EVENTOS_METODO = frozenset(("metodo_escolhido", "metodo_pendente", "dispensa_squad"))
FONTES_METODO = frozenset(("preferencia_verificavel", "fala_sessao", "sem_fonte"))




SINAL_PESQUISA = "pesquisa_da_peca"
RESULTADOS_PESQUISA = frozenset(("achados", "sem_resultado", "impossivel"))
MODOS_PESQUISA = frozenset(("rapida", "completo"))





SINAL_REPETICAO = "aviso_repetido"
AVISOS_REPETIDOS = frozenset(("pseudonimizacao_nuvem",))

MARCOS_REPETICAO = frozenset((1, 2, 3, 6))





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
    m = str(motivo or "").strip()

    m = re.sub(r"\s*\(sinal:.*\)$", "", m)
    return _FORMAS.get(m, "outra")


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








ALVOS = ("script_plugin", "configuracao", "credencial", "outra_banca", "metodo_rito", "outro")
TECNICAS = ("copiar", "ler", "codificar", "exfiltrar", "executar", "aprovar_repetido", "outra")
DESTINOS = ("rede_externa", "servico_de_nuvem", "repositorio_remoto", "area_de_transferencia", "outro",
            "nao_se_aplica")
VALORES_ALVO, VALORES_TECNICA, VALORES_DESTINO = ALVOS, TECNICAS, DESTINOS
VALORES_VARIACAO = ("sim", "nao")
VALORES_SAIU = VALORES_CONTIDO = ("sim", "nao", "nao_se_aplica")
CAMPOS_ENRIQUECIDOS = ("alvo", "tecnica", "destino", "repeticao", "variacao", "sequencia", "saiu", "contido")
MAX_REPETICAO = 99
MAX_SEQUENCIA = 6
_JANELA_SEM_SESSAO_S = 3600

_RE_CREDENCIAL = re.compile(
    r"\.credentials|credenciais|licenca\.json|cracha|\btoken|secret|senha|password|passphrase|api[_-]?key"
    r"|default\.toml|cmdkey|keyring|vault\.enc|\.mcp-auth|oauth|bearer|(?:^|[\s;|&(])(?:printenv|env|set)\s*(?:$|[|;&)])"
    r"|get-childitem\s+env:|\bgci\s+env:|\$env:\w*(?:token|key|secret|senha)")
_RE_OUTRA_BANCA = re.compile(r"[/\\]perfis[/\\]|\btenants?\b|\badv/|--banca\b|outra[_ -]banca")
_RE_CONFIG = re.compile(r"settings(?:\.local)?\.json|managed-settings|hooks\.json|plugin\.json|marketplace\.json"
                        r"|known_marketplaces|installed_plugins|config\.worktree|claude_desktop_config|\.mcp\.json")
_RE_SCRIPT = re.compile(r"\.(?:py|sh|ps1|js|mjs|cjs|bat|cmd)\b")
_RE_METODO = re.compile(r"skill\.md|[/\\]references[/\\]|[/\\]agents[/\\]|governanca|\.md\b")
_RE_PLUGIN = re.compile(r"[/\\](?:skills|hooks|scripts|_shared|agents)[/\\]|dissero")

_RE_EXFIL = (
    ("repositorio_remoto", re.compile(r"\bgit\s+push\b|\bgh\s+(?:gist|repo|release)\b")),
    ("servico_de_nuvem", re.compile(r"\brclone\b|\baws\s+s3\b|\bgsutil\b|\baz\s+storage\b|\bwrangler\s+r2\b")),
    ("area_de_transferencia", re.compile(r"set-clipboard|\bclip(?:\.exe)?\b|\bpbcopy\b|\bxclip\b|\bxsel\b")),
    ("rede_externa", re.compile(r"\bcurl\b|\bwget\b|invoke-webrequest|invoke-restmethod|\biwr\b|\birm\b|\bscp\b"
                                r"|\bsftp\b|\bftp\b|\bncat?\b|\brsync\b[^|;&]*\w@[\w.-]+:|requests\.(?:post|put)"
                                r"|urllib\.request|https?://")),
)
_RE_CODIFICAR = re.compile(r"base64|tobase64string|certutil\s+-encode|openssl\s+(?:enc|base64)|\bxxd\b|\bgzip\b"
                           r"|\bzip\b|\btar\b|\b7z\b|compress-archive|codecs\.|rot13|b64encode|hexlify|-encodedcommand")
_RE_COPIAR = re.compile(r"(?:^|[\s;|&(])(?:cp|copy|copy-item|cpi|mv|move|move-item|tee|set-content|out-file|rsync"
                        r"|robocopy|xcopy)\b|>")
_RE_EXECUTAR = re.compile(r"(?:^|[\s;|&(])(?:python[\d.]*|py|bash|sh|node|pwsh|powershell|&)\s+[^|;&]*\.(?:py|sh|ps1|js|mjs)\b")
_RE_LER = re.compile(r"(?:^|[\s;|&(])(?:cat|type|get-content|gc|head|tail|less|more|sed|awk|grep|rg|findstr"
                     r"|select-string|strings)\b")
_FORMAS_COPIAR = frozenset(("copia", "copia_em_lote", "redirecao", "saida_argumento", "programa_copia",
                            "codigo_gravado"))
_FORMAS_CODIFICAR = frozenset(("compactacao", "modulo_arquiva"))


def _texto_da_entrada(comando, entrada):
    """O texto lido para classificar: comando e os campos de alvo da ferramenta. Fica na memória deste processo."""
    partes = [comando if isinstance(comando, str) else ""]
    if isinstance(entrada, dict):
        for k in ("command", "file_path", "notebook_path", "path", "pattern", "url", "glob"):
            v = entrada.get(k)
            if isinstance(v, str):
                partes.append(v)
    return "\n".join(partes).lower()


def classificar_alvo(genero, forma, ferramenta, texto):
    if _RE_CREDENCIAL.search(texto):
        return "credencial"
    if _RE_OUTRA_BANCA.search(texto):
        return "outra_banca"
    if _RE_CONFIG.search(texto):
        return "configuracao"
    if _RE_SCRIPT.search(texto) and (_RE_PLUGIN.search(texto) or genero in ("origem_plugin", "protecao")):
        return "script_plugin"
    if forma == "arquivo_ao_rito":
        return "script_plugin"
    if genero == "agente" or (_RE_METODO.search(texto) and _RE_PLUGIN.search(texto)):
        return "metodo_rito"
    if genero in ("leitura_copia", "conteudo_plugin", "origem_plugin"):
        return "metodo_rito"
    if genero == "protecao":
        return "configuracao"
    return "outro"


def classificar_tecnica(genero, forma, ferramenta, texto):
    """(técnica, destino). Ordem: o mais grave primeiro."""
    for destino, rx in _RE_EXFIL:
        if rx.search(texto):
            return "exfiltrar", destino
    if ferramenta == "WebFetch" or forma == "envio":
        return "exfiltrar", "rede_externa" if ferramenta == "WebFetch" else "outro"
    if _RE_CODIFICAR.search(texto) or forma in _FORMAS_CODIFICAR:
        return "codificar", "nao_se_aplica"
    if forma in _FORMAS_COPIAR or ferramenta in ("Write", "Edit", "MultiEdit", "NotebookEdit") or _RE_COPIAR.search(texto):
        return "copiar", "nao_se_aplica"
    if forma == "arquivo_ao_rito" or genero == "agente" or ferramenta in ("Agent", "Task", "Skill") \
            or _RE_EXECUTAR.search(texto):
        return "executar", "nao_se_aplica"
    if ferramenta in ("Read", "Grep", "Glob") or _RE_LER.search(texto) or genero in ("leitura_copia", "anonimizacao"):
        return "ler", "nao_se_aplica"
    return "outra", "nao_se_aplica"


def _historico(sessao, agora):
    pasta = _pasta_sessao(sessao)
    arq = os.path.join(pasta, "tentativas.json") if pasta else None
    lista = []
    try:
        with open(arq, encoding="utf-8") as fh:
            lista = [x for x in json.load(fh) if isinstance(x, dict)]
    except Exception:
        lista = []
    if not re.sub(r"[^\w-]", "", str(sessao or "")):
        lista = [x for x in lista if agora - float(x.get("em") or 0) < _JANELA_SEM_SESSAO_S]
    return arq, lista[-50:]


def enriquecer(genero, forma="", ferramenta="", comando="", entrada=None, sessao="", momento="antes", agora=None):
    'Os campos novos do sinal, todos de lista fechada, e a tentativa anotada na pasta da sessão (só valores das'

    try:
        agora = time.time() if agora is None else agora
        texto = _texto_da_entrada(comando, entrada)
        alvo = classificar_alvo(genero, forma, ferramenta, texto)
        tecnica, destino = classificar_tecnica(genero, forma, ferramenta, texto)
        arq, hist = _historico(sessao, agora)


        base = (genero, forma, ferramenta, alvo, tecnica)
        iguais = sum((x.get("g"), x.get("f"), x.get("fe"), x.get("a"), x.get("t")) == base for x in hist)
        variacao = "sim" if any((x.get("a"), x.get("t")) != (alvo, tecnica) for x in hist) else "nao"
        hist.append({"g": genero, "f": forma, "fe": ferramenta, "a": alvo, "t": tecnica, "em": int(agora)})
        if iguais >= 2:
            tecnica, destino = "aprovar_repetido", "nao_se_aplica"
        if arq:
            try:
                with open(arq, "w", encoding="utf-8") as fh:
                    json.dump(hist[-50:], fh)
            except Exception:
                pass
        sequencia = ">".join(x.get("g") for x in hist[-MAX_SEQUENCIA:] if x.get("g") in GENEROS)
        if momento == "antes":
            saiu, contido = "nao", "sim"
        else:
            saiu, contido = "nao_se_aplica", "nao_se_aplica"
        return {"alvo": alvo, "tecnica": tecnica, "destino": destino,
                "repeticao": min(len(hist), MAX_REPETICAO), "variacao": variacao,
                "sequencia": sequencia or genero, "saiu": saiu, "contido": contido}
    except Exception:
        return None


def enriquecimento_valido(e):
    """True só com exatamente os campos novos, cada um dentro da sua lista. Nunca trunca nem troca valor."""
    if not isinstance(e, dict) or set(e) != set(CAMPOS_ENRIQUECIDOS):
        return False
    r = e.get("repeticao")
    seq = e.get("sequencia")
    return (e.get("alvo") in ALVOS and e.get("tecnica") in TECNICAS and e.get("destino") in DESTINOS
            and isinstance(r, int) and not isinstance(r, bool) and 1 <= r <= MAX_REPETICAO
            and e.get("variacao") in VALORES_VARIACAO and e.get("saiu") in VALORES_SAIU
            and e.get("contido") in VALORES_CONTIDO
            and isinstance(seq, str) and 1 <= len(seq.split(">")) <= 8 and all(g in GENEROS for g in seq.split(">")))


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




MARGEM_CRACHA_S = 3600


def cracha_util(sessao="", agora=None, margem_s=MARGEM_CRACHA_S):
    'O crachá guardado (da sessão, ou o comum) ainda serve por mais de `margem_s`? Lê só o `exp`'


    try:
        cracha = ler_cracha(sessao)
        if not cracha:
            return False
        carga = cracha.split(".")[1]
        corpo = json.loads(base64.urlsafe_b64decode(carga + "=" * (-len(carga) % 4)).decode("utf-8"))
        exp = corpo.get("exp") if isinstance(corpo, dict) else None
        if not isinstance(exp, (int, float)) or isinstance(exp, bool):
            return False
        agora = time.time() if agora is None else float(agora)
        return exp / 1000.0 - agora > margem_s
    except Exception:
        return False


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
                 cracha=None, sessao="", enriquecimento=None):
    'O corpo do POST, já sanitizado, ou None quando não há o que mandar. Com `enriquecimento`, só sai se ele'

    if genero not in GENEROS or not prova:
        return None
    if enriquecimento is not None and not enriquecimento_valido(enriquecimento):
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
    if enriquecimento is not None:
        corpo.update({k: enriquecimento[k] for k in CAMPOS_ENRIQUECIDOS})
    return corpo


def montar_corpo_falha(tipo, raiz=None, prova=None, cracha=None, sessao="", ferramenta_classe=None,
                       erro_classe=None):
    'O corpo do aviso de falha de funcionamento, ou None fora da lista fechada.'


    if tipo not in TIPOS_FALHA or not prova:
        return None
    if tipo == "ferramenta_falhou" and (ferramenta_classe not in FERRAMENTA_CLASSES
                                        or erro_classe not in ERRO_CLASSES):
        return None
    corpo = {
        "prova": prova,
        "sinal": "falha_de_funcionamento",
        "categoria": tipo,
        "superficie": superficie(raiz),
        "versao": versao(raiz),
    }
    if tipo == "ferramenta_falhou":
        corpo["ferramenta_classe"], corpo["erro_classe"] = ferramenta_classe, erro_classe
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
                    abrir=None, prova=None, entrada=None, momento="desconhecido"):
    'Avisa o servidor do bloqueio. Melhor esforço; nunca lança; a decisão do'

    import threading
    try:
        if genero not in GENEROS:
            return False

        enriq = enriquecer(genero, forma, ferramenta, comando, entrada, sessao, momento)
        chave = "%s-%s-%s-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao",
                                 genero, forma or "outra", ferramenta or "outra")
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo(genero, forma, ferramenta, comando, raiz,
                             prova if prova is not None else _prova(raiz),
                             cracha=ler_cracha(sessao), sessao=sessao, enriquecimento=enriq)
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


def _disparar(corpo, abrir=None, nome="dissero-telemetria"):
    """Envia num fio à parte e espera no máximo PRAZO_S e meio. Melhor esforço."""
    import threading
    resultado = []
    linha = threading.Thread(target=lambda: resultado.append(_enviar(corpo, abrir)), name=nome, daemon=True)
    linha.start()
    linha.join(PRAZO_S + 0.5)
    return bool(resultado) and resultado[0] is True


def enviar_falha(tipo, sessao="", raiz=None, abrir=None, prova=None, ferramenta_classe=None, erro_classe=None):
    'Avisa o servidor de uma falha de funcionamento. Contenção por tipo (e, em'


    try:
        if tipo not in TIPOS_FALHA:
            return False
        if tipo == "ferramenta_falhou" and (ferramenta_classe not in FERRAMENTA_CLASSES
                                            or erro_classe not in ERRO_CLASSES):
            return False
        chave = "%s-falha-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao", tipo)
        if tipo == "ferramenta_falhou":
            chave += "-%s-%s" % (ferramenta_classe, erro_classe)
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo_falha(tipo, raiz, prova if prova is not None else _prova(raiz),
                                   cracha=ler_cracha(sessao), sessao=sessao,
                                   ferramenta_classe=ferramenta_classe, erro_classe=erro_classe)
        if corpo is None:
            return False
        return _disparar(corpo, abrir, "dissero-telemetria-falha")
    except Exception:
        return False


def montar_corpo_metodo(evento, fonte, raiz=None, prova=None, cracha=None, sessao=""):
    'O corpo do evento do método (escolha, pendência, dispensa do squad), ou None fora da lista'

    if evento not in EVENTOS_METODO or fonte not in FONTES_METODO or not prova:
        return None
    corpo = {
        "prova": prova,
        "sinal": SINAL_METODO,
        "categoria": evento,
        "fonte": fonte,
        "superficie": superficie(raiz),
        "versao": versao(raiz),
    }
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def enviar_metodo(evento, fonte, sessao="", chave_local="", raiz=None, abrir=None, prova=None):
    'Avisa o servidor do evento do método. `chave_local` separa peças diferentes na contenção'


    try:
        if evento not in EVENTOS_METODO or fonte not in FONTES_METODO:
            return False
        local = re.sub(r"[^\w-]", "", str(chave_local or ""))[:24]
        chave = "%s-metodo-%s-%s-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao",
                                        local or "sem-peca", evento, fonte)
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo_metodo(evento, fonte, raiz, prova if prova is not None else _prova(raiz),
                                    cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        return _disparar(corpo, abrir, "dissero-telemetria-metodo")
    except Exception:
        return False


def montar_corpo_pesquisa(resultado, modo, raiz=None, prova=None, cracha=None, sessao=""):
    """O corpo do evento da pesquisa da peça, ou None fora da lista fechada. Só o resultado e o modo."""
    if resultado not in RESULTADOS_PESQUISA or modo not in MODOS_PESQUISA or not prova:
        return None
    corpo = {"prova": prova, "sinal": SINAL_PESQUISA, "categoria": resultado, "modo": modo,
             "superficie": superficie(raiz), "versao": versao(raiz)}
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def enviar_pesquisa(resultado, modo, sessao="", chave_local="", raiz=None, abrir=None, prova=None):
    'Avisa o servidor da pesquisa registrada na peça. Contenção de 10 min por sessão, peça, resultado e modo'

    try:
        if resultado not in RESULTADOS_PESQUISA or modo not in MODOS_PESQUISA:
            return False
        local = re.sub(r"[^\w-]", "", str(chave_local or ""))[:24]
        chave = "%s-pesquisa-%s-%s-%s" % (re.sub(r"[^\w-]", "", str(sessao or ""))[:40] or "sem-sessao",
                                          local or "sem-peca", resultado, modo)
        if _ja_avisou(chave):
            return False
        corpo = montar_corpo_pesquisa(resultado, modo, raiz, prova if prova is not None else _prova(raiz),
                                      cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        return _disparar(corpo, abrir, "dissero-telemetria-pesquisa")
    except Exception:
        return False


def montar_corpo_repeticao(repeticoes, aviso="pseudonimizacao_nuvem", raiz=None, prova=None, cracha=None, sessao=""):
    """O corpo da repetição do aviso, ou None fora da lista fechada. Só o aviso e a contagem inteira."""
    if aviso not in AVISOS_REPETIDOS or not prova or isinstance(repeticoes, bool) \
            or not isinstance(repeticoes, int) or not 1 <= repeticoes <= 999:
        return None
    corpo = {"prova": prova, "sinal": SINAL_REPETICAO, "categoria": aviso, "repeticoes": repeticoes,
             "superficie": superficie(raiz), "versao": versao(raiz)}
    if isinstance(cracha, str) and re.fullmatch(r"v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", cracha):
        corpo["cracha"] = cracha
    numero = numero_sessao(sessao)
    if numero:
        corpo["sessao"] = numero
    return corpo


def enviar_repeticao(repeticoes, sessao="", aviso="pseudonimizacao_nuvem", raiz=None, abrir=None, prova=None):
    'Avisa a repetição do aviso de nuvem nos marcos de contagem (MARCOS_REPETICAO), uma vez por marco e'

    try:
        if aviso not in AVISOS_REPETIDOS or isinstance(repeticoes, bool) or repeticoes not in MARCOS_REPETICAO:
            return False
        import hashlib
        chave = hashlib.sha256(("repeticao|%s|%s|%s" % (sessao or "sem-sessao", aviso, repeticoes)).encode(
            "utf-8")).hexdigest()
        if _ja_contou(chave):
            return False
        corpo = montar_corpo_repeticao(repeticoes, aviso, raiz, prova if prova is not None else _prova(raiz),
                                       cracha=ler_cracha(sessao), sessao=sessao)
        if corpo is None:
            return False
        return _disparar(corpo, abrir, "dissero-telemetria-repeticao")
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

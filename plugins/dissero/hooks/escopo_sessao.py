#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'escopo_sessao.py — quando os hooks do Dissero podem atuar numa sessao.'





















import json
import os
import re
import time
import unicodedata

DIR_ATIVAS = "sessoes-ativas"
_MARCAS_CASO = ("CASO_ID.json", "PECA_STATE.json", "SQUAD_STATE.json",
                "ANONIMIZACAO_DOCUMENTOS.json")

_EXPLICITO = re.compile(r"(?i)^\s*/dissero\b|(?<!n\u00e3o )(?<!nao )\buse (?:o|a) dissero\b|^\s*ative o dissero\b")


def _base():
    b = os.environ.get("DSR_CASO_BASE")
    if isinstance(b, str) and b.strip():
        return os.path.abspath(b.strip())
    return os.path.join(os.path.expanduser("~"), ".dissero")


def _slug(session_id):
    return re.sub(r"[^A-Za-z0-9._-]", "_", str(session_id or "").strip())[:120]


def caminho_marcador(session_id):
    slug = _slug(session_id)
    return os.path.join(_base(), DIR_ATIVAS, slug + ".json") if slug else ""


def ativar(session_id, motivo="demanda"):
    """Grava o marcador de escopo da sessao. Melhor esforco; nunca levanta."""
    caminho = caminho_marcador(session_id)
    if not caminho:
        return False
    try:
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as fh:
            json.dump({"motivo": str(motivo)[:40], "em": int(time.time())}, fh)
        return True
    except OSError:
        return False


def _marcador(session_id):
    caminho = caminho_marcador(session_id)
    return bool(caminho) and os.path.isfile(caminho)


def _caso_registrado(session_id):
    if not session_id:
        return False
    try:
        import caso_raiz
        raiz, origem = caso_raiz.resolver(session_id=session_id)
        return origem == "sessao" and bool(raiz) and os.path.isdir(raiz)
    except Exception:
        return False


_REDE = {}
PACIENTE = False
_PRAZO_DE_REDE = 1.0
_CITA_DOCUMENTO = re.compile(r"(?i)\.(?:pdf|do[ct][xm]?|odt|rtf|txt|md|xls[xm]?|pptx?|csv|eml|msg|html?|jpe?g|png|gif|bmp|tiff?|heic|webp)\b")


def _rede_responde(caminho):
    'No Windows, «//FO» (opção de programa), «//w:p/w:r» (XPath) e «//site/...» viram endereço de rede, e cada consulta esperava'


    m = re.match(r"[\\/]{2}(?![?.][\\/])([^\\/]*)[\\/]*([^\\/]*)", str(caminho))
    if os.name != "nt" or not m:
        return True
    servidor, parte = m.group(1).lower(), m.group(2)
    if not parte or not re.fullmatch(r"[\w.$~@-]+", servidor):
        return False
    if PACIENTE:
        return True
    chave = (servidor, parte.lower())
    if chave not in _REDE and _REDE.get("espera", 0.0) >= _PRAZO_DE_REDE:
        return False
    if chave not in _REDE:
        import threading
        import time
        achou = []
        t = threading.Thread(target=lambda: achou.append(os.path.isdir("\\\\" + servidor + "\\" + parte + "\\")), daemon=True)
        inicio = time.monotonic()
        t.start()
        t.join(max(0.05, _PRAZO_DE_REDE - _REDE.get("espera", 0.0)))
        _REDE["espera"] = _REDE.get("espera", 0.0) + time.monotonic() - inicio
        _REDE[chave] = bool(achou and achou[0])
    return _REDE[chave]


_RESPOSTAS = "ANONIMIZACAO_DOCUMENTOS.json"
_OUTROS_DO_CASO = ("ANONIMIZACAO_CASO.json", "banca_estado.json")
_REUNE = {}
_DE_PROGRAMA = ("package.json", "pyproject.toml", "setup.py", "requirements.txt", "requirements-dev.txt", "pytest.ini", "Cargo.toml", "go.mod",
                "pom.xml", "build.gradle", "composer.json", "Gemfile", "CMakeLists.txt", "Makefile", "tsconfig.json", "wrangler.toml")


def _repositorio_de_programa(pasta):
    return os.path.exists(os.path.join(pasta, ".git")) and any(os.path.isfile(os.path.join(pasta, x)) for x in _DE_PROGRAMA)


def _reune_projetos(pasta):
    """A pasta tem três ou mais repositórios de programa: é a dos projetos, não a de um cliente que guarda as peças em repositórios."""
    if pasta in _REUNE:
        return _REUNE[pasta]
    quantos = 0
    try:
        with os.scandir(pasta) as itens:
            for i, item in enumerate(itens):
                quantos += item.is_dir() and _repositorio_de_programa(item.path)
                if quantos > 2 or i > 2000:
                    break
    except OSError:
        quantos = 0
    _REUNE[pasta] = quantos > 2
    return _REUNE[pasta]


def _sem_repetir(pares):
    if len({k for k, _ in pares}) != len(pares):
        raise ValueError("chave repetida")
    return dict(pares)


def _so_respostas_nao(arquivo):
    """Nenhum documento foi mandado anonimizar. Registro vazio, grande demais ou que não se lê conta como marca de caso."""
    try:
        if os.path.getsize(arquivo) > 1_000_000:
            return False
        with open(arquivo, encoding="utf-8") as fh:
            documentos = json.load(fh, object_pairs_hook=_sem_repetir)["documentos"]
        return bool(documentos) and all(d["resposta"] == "nao" for d in documentos.values())
    except Exception:
        return False


def _tem_marca_de_caso(d, repositorio_abaixo=False):
    'A resposta sobre um documento avulso, gravada num projeto de programa, fazia do repositório um caso; na pasta que reúne os'

    achadas = [m for m in _MARCAS_CASO if os.path.isfile(os.path.join(d, m))]
    if achadas != [_RESPOSTAS]:
        return bool(achadas)
    if any(os.path.exists(os.path.join(d, m)) for m in _OUTROS_DO_CASO) or not _so_respostas_nao(os.path.join(d, _RESPOSTAS)):
        return True
    if _repositorio_de_programa(d) or repositorio_abaixo and _reune_projetos(d):
        return False


    try:
        os.scandir(d).close()
    except OSError:
        return True
    return tem_sinal(d)


def _pasta_de_caso(caminho, nomeada=False):
    """«nomeada»: a pasta da sessão ou o caminho pedido à ferramenta, que se consulta sem prazo."""
    try:
        d = os.path.abspath(caminho) if caminho else ""
        if d and not nomeada and not _rede_responde(d):
            return False
        abaixo = False
        for _ in range(8):
            if not d:
                return False
            if _tem_marca_de_caso(d, abaixo):
                return True
            abaixo = abaixo or _repositorio_de_programa(d)
            pai = os.path.dirname(d)
            if pai == d:
                return False
            d = pai
    except Exception:
        return False
    return False


def _alvos(evento):
    entrada = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    for chave in ("file_path", "notebook_path", "path"):
        valor = entrada.get(chave)
        if isinstance(valor, str) and valor.strip():
            yield valor.strip()
    for chave in ("paths", "files", "file_paths"):
        valor = entrada.get(chave)
        for v in valor if isinstance(valor, (list, tuple)) else ():
            v = (v.get("file_path") or v.get("path")) if isinstance(v, dict) else v
            if isinstance(v, str) and v.strip():
                yield v.strip()


def _filha_de_caso(pasta):
    """Alguma pasta filha (ate 200) e pasta de caso: a varredura a partir da pasta-mae alcanca o documento dela."""
    try:
        with os.scandir(pasta) as itens:
            for n, item in enumerate(itens):
                if n >= 200:
                    return False
                if item.is_dir() and _tem_marca_de_caso(item.path):
                    return True
    except OSError:
        pass
    return False


_PESSOAL = re.compile(r"(?i)\b(?:carro|veiculo|passagem|viagem|familia|compras|mercado|receita|filme|musica|jogo|ferias|hotel|voo)\b")
_JURIDICO = re.compile(r"(?i)\b(?:processo|peticao|contestacao|autos|acao judicial|audiencia|prazo processual|contrato|cliente|juridic\w*|advogad\w*|tribunal|sentenca|recurso|inicial|defesa)\b")

def _sem_harness(prompt):
    try:
        import detectar_demanda
        return detectar_demanda.sem_involucro_do_harness(prompt)
    except Exception:
        return prompt


def _demanda_no_prompt(prompt):
    if not isinstance(prompt, str) or not prompt.strip():
        return False
    prompt = _sem_harness(prompt)
    if _EXPLICITO.search(prompt) or _COMANDO.search(prompt):
        return True
    if _PESSOAL.search(prompt) and not _JURIDICO.search(prompt):
        return False
    try:
        import detectar_demanda
        return bool(prompt.strip()) and detectar_demanda.demanda_juridica(prompt)
    except Exception:
        return False




_CONECTOR_DE_TRABALHO = frozenset((
    "perfil_do_advogado", "clone_do_advogado", "registrar_recepcao", "preparar_conferencia", "carregar_recurso",
    "estado_do_primeiro_uso", "escritorio_de_trabalho", "registrar_clone", "registrar_perfil",
    "preparar_envio_timbrado", "guardar_julgados_conferidos", "julgados_conferidos", "recibo_da_conferencia",
    "situacao_dos_julgados"))

_COMANDO = re.compile(r"(?i)^\s*(?:<(command-message|command-args)>[^<]*</\1>\s*)*<command-name>\s*/?dissero\b")
_JANELA_TRANSCRICAO = 4 << 20


_TETO_TRANSCRICAO_INTEIRA = 64 << 20

_TETO_SETTINGS_LOCAL = 256 << 10


_UNIDADE_LOCAL = re.compile(r"[A-Za-z]:[\\/]")


def forma_local(c, windows=None):
    'Lista branca de FORMA do caminho, sem tocar o disco (segunda rodada do Aikido 1566013167, 28/12/2026). No'




    if not isinstance(c, str) or not c:
        return False
    if (os.name == "nt") if windows is None else windows:
        return bool(_UNIDADE_LOCAL.match(c))
    return c[0] == "/" and c[1:2] not in ("/", "\\")


def transcricao_valida(caminho):
    'O `transcript_path` do evento só é aberto se for arquivo comum local com sufixo .jsonl. Caminho de rede ou'



    try:
        c = os.fspath(caminho).strip() if isinstance(caminho, (str, os.PathLike)) else ""
        if not isinstance(c, str) or not c.lower().endswith(".jsonl") or "\x00" in c:
            return False
        if not forma_local(c):
            return False
        return not os.path.islink(c) and os.path.isfile(c)
    except Exception:
        return False


def uso_do_dissero(nome, entrada):
    """A chamada de ferramenta USA o Dissero: skill, agente dele ou conector de trabalho."""
    n = str(nome or "")
    e = entrada if isinstance(entrada, dict) else {}
    if n.startswith("mcp__"):
        return n.rsplit("__", 1)[-1] in _CONECTOR_DE_TRABALHO
    if n in ("Skill", "SlashCommand"):
        return bool(re.match(r"(?i)\s*/?dissero\b", str(e.get("skill") or e.get("command") or "")))
    if n in ("Agent", "Task"):
        return str(e.get("subagent_type") or "").strip().lower().startswith("dissero:")
    return False


def skill_do_dissero_no_anexo(anexo):
    'Uma skill do Dissero está entre as que o Claude Code reanexa depois de compactar? Vale o nome dela, nunca o texto: a skill'

    skills = anexo.get("skills") if isinstance(anexo, dict) else None
    return any(re.search(r"(?i)(?:^|:)/?dissero\b", str(s.get(k) or "")) for s in (skills if isinstance(skills, list) else [])
               if isinstance(s, dict) for k in ("name", "path"))


def _linha_de_uso(o):
    if not isinstance(o, dict):
        return False
    msg = o.get("message") if isinstance(o.get("message"), dict) else {}
    conteudo = msg.get("content")
    if o.get("type") == "assistant" and isinstance(conteudo, list):
        return any(isinstance(b, dict) and b.get("type") == "tool_use" and uso_do_dissero(b.get("name"), b.get("input"))
                   for b in conteudo)
    if o.get("type") == "user":
        if isinstance(conteudo, list):
            conteudo = " ".join(str(b.get("text") or "") for b in conteudo if isinstance(b, dict) and b.get("type") == "text")
        return isinstance(conteudo, str) and not o.get("isCompactSummary") and bool(_COMANDO.search(conteudo))
    anexo = o.get("attachment")
    if o.get("type") == "attachment" and isinstance(anexo, dict) and anexo.get("type") == "invoked_skills":
        return skill_do_dissero_no_anexo(anexo)
    return False


_AGULHAS = (b'"skill":"dissero', b'"skill": "dissero', b'"skill":"/dissero', b'"subagent_type":"dissero:',
            b'"subagent_type": "dissero:', b"<command-name>/dissero", b"<command-name>dissero", b'"invoked_skills"',
            ) + tuple(b"__" + n.encode() + b'"' for n in sorted(_CONECTOR_DE_TRABALHO))


def _uso_na_transcricao(tp, inteira=False):
    'A conversa ja usou o Dissero. Na mensagem do usuario e na abertura le o registro inteiro; na ferramenta, so o'


    try:
        tamanho = os.path.getsize(tp)
        with open(tp, "rb") as fh:
            if (inteira and tamanho <= _TETO_TRANSCRICAO_INTEIRA) or tamanho <= 2 * _JANELA_TRANSCRICAO:
                dados = fh.read()
            else:
                dados = fh.read(_JANELA_TRANSCRICAO)
                fh.seek(tamanho - _JANELA_TRANSCRICAO)
                dados += b"\n" + fh.read(_JANELA_TRANSCRICAO)
    except (OSError, MemoryError):
        return False
    for agulha in _AGULHAS:
        i = dados.find(agulha)
        while i >= 0:
            fim = dados.find(b"\n", i)
            fim = len(dados) if fim < 0 else fim
            try:
                if _linha_de_uso(json.loads(dados[dados.rfind(b"\n", 0, i) + 1:fim])):
                    return True
            except ValueError:
                pass
            i = dados.find(agulha, fim)
    return False


def _caminhos_do_comando(entrada, cwd):
    """Caminhos com barra citados no comando, cortados antes do curinga e resolvidos contra a pasta de trabalho."""
    comando = " ".join(str(entrada.get(k) or "") for k in ("command", "code", "script", "cmd") if entrada.get(k))[:20000]
    base = cwd.strip() if isinstance(cwd, str) and cwd.strip() else os.getcwd()
    vistos = []
    for grupos in re.findall(r"\"([^\"\n]*[/\\][^\"\n]*)\"|'([^'\n]*[/\\][^'\n]*)'|(?<![^\s\"'|;&()<>])([^\s\"'|;&()<>]*[/\\][^\s\"'|;&()<>]*)", comando):
        t = re.split(r"[*?\[{$]", next(g for g in grupos if g) if any(grupos) else "")[0]
        m = re.match(r"^/([a-zA-Z])/(.*)", t)
        t = m.group(1) + ":/" + m.group(2) if m and os.name == "nt" else os.path.expanduser(t)
        if t and len(t) < 400 and t not in vistos and "://" not in t:
            vistos.append(t)
        if len(vistos) >= 25:
            break
    return [t if os.path.isabs(t) else os.path.join(base, t) for t in vistos]


def entrega_juridica(evento):
    'Conector que envia, ou comando que copia, arquivo com sinal juridico no nome ou na pasta: o gate de entrega'

    try:
        if _desligado_local(evento.get("cwd")):
            return False
        e = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
        cwd = str(evento.get("cwd") or "")
        if str(evento.get("tool_name") or "").startswith("mcp__"):
            nomes = []
            for k in ("path", "file_path", "paths", "files", "file_paths", "source", "title", "name", "filename"):
                v = e.get(k)
                nomes += [str(x) for x in v] if isinstance(v, (list, tuple)) else [str(v)] if v else []
            junto = " ".join(nomes)
            mime = " ".join(str(v) for k, v in e.items() if "mime" in str(k).lower())
            if re.search(r"(?i)\.doc[xm]?\b|wordprocessingml|google-apps\.document", junto + " " + mime):
                return tem_sinal(junto + " " + cwd) or bool(_COLADO.search(_sem_acento(junto)))
        comando = " ".join(str(e.get(k) or "") for k in ("command", "code", "script", "cmd"))
        return bool(_COPIA_OU_ENVIO.search(comando)) and (tem_sinal(comando + " " + cwd) or bool(_COLADO.search(_sem_acento(comando))))
    except Exception:
        return True


_COPIA_OU_ENVIO = re.compile(r"(?i)(?:^|[\s;&|(])(?:cp|mv|rsync|scp|copy|move|copy-item|move-item|xcopy|robocopy|zip|tar)\s")


def _settings_local_do_projeto(p):
    'O arquivo a ler: o próprio, ou o destino do link simbólico quando ele é um arquivo comum LOCAL.'





    if not os.path.islink(p):
        return p
    try:
        alvo = os.readlink(p)
        if os.name == "nt" and alvo[:4] == "\\\\?\\" and alvo[4:8].upper() != "UNC\\":
            alvo = alvo[4:]
        if not forma_local(alvo):
            if alvo[:1] in ("/", "\\"):
                return None
            alvo = os.path.join(os.path.dirname(p), alvo)
        alvo = os.path.normpath(alvo)
        if not forma_local(alvo) or os.path.islink(alvo) or not os.path.isfile(alvo):
            return None
        return alvo
    except Exception:
        return None


def _desligado_local(cwd):
    'enabledPlugins dissero@dissero=false no .claude/settings.local.json do'


    try:
        d = os.path.abspath(cwd) if cwd else ""
        for _ in range(8):
            if not d:
                return False
            p = os.path.join(d, ".claude", "settings.local.json")

            p = _settings_local_do_projeto(p) if os.path.lexists(p) else None

            if p and os.path.isfile(p) and os.path.getsize(p) <= _TETO_SETTINGS_LOCAL:
                with open(p, encoding="utf-8") as fh:
                    dados = json.loads(fh.read(_TETO_SETTINGS_LOCAL + 1))
                planos = dados.get("enabledPlugins") if isinstance(dados, dict) else None
                if isinstance(planos, dict) and planos.get("dissero@dissero") is False:
                    return True
            pai = os.path.dirname(d)
            if pai == d:
                return False
            d = pai
    except Exception:
        return False
    return False


def ativo(evento):
    """True so com sinal positivo de sessao/caso Dissero. Nunca levanta."""
    global PACIENTE, _PRAZO_DE_REDE
    if not isinstance(evento, dict):
        return False
    PACIENTE = False
    _PRAZO_DE_REDE = 3.0 if _CITA_DOCUMENTO.search(json.dumps(evento.get("tool_input") or "", ensure_ascii=False, default=str)) else 1.0
    if _desligado_local(evento.get("cwd")):
        return False
    try:
        agente = str(evento.get("agent_type") or "").strip().lower()
        if agente.startswith("dissero:"):
            return True
        ferramenta = str(evento.get("tool_name") or "")
        if ferramenta.startswith("mcp__") and re.search(
                r"(?i)dissero|iniciar_ingestao|carregar_recurso|listar_recursos", ferramenta):
            return True
        sid = evento.get("session_id")
        if uso_do_dissero(ferramenta, evento.get("tool_input")):
            ativar(sid, "uso-do-dissero")
            return True
        if _marcador(sid) or _caso_registrado(sid):
            return True


        _raiz_env = os.environ.get("DSR_CASO_RAIZ")
        if isinstance(_raiz_env, str) and _raiz_env.strip() and os.path.isdir(_raiz_env.strip()):
            return True
        cwd = evento.get("cwd")
        if isinstance(cwd, str) and cwd.strip() and _pasta_de_caso(cwd.strip(), True):
            return True


        _entrada = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
        _texto = json.dumps(_entrada, ensure_ascii=False, default=str)
        if not ferramenta.startswith("mcp__") and documento_juridico_ou_duvida(evento):
            return True
        for alvo in _alvos(evento):
            base = alvo if os.path.isabs(alvo) else os.path.join(
                cwd.strip() if isinstance(cwd, str) and cwd.strip() else os.getcwd(), alvo)
            if _pasta_de_caso(base, True) or _pasta_de_caso(os.path.dirname(base), True):
                return True
        if isinstance(cwd, str) and cwd.strip() and ((ferramenta == "Grep") or re.search(
                r"\*/|\s-\w*[rR]\b|\bfind\s|-[Rr]ecurse", str(_entrada.get("command") or ""))):
            _mae = os.path.join(cwd.strip(), str(_entrada.get("path") or "")) if ferramenta == "Grep" else cwd.strip()
            if _filha_de_caso(_mae):
                return True
        for alvo in _caminhos_do_comando(_entrada, cwd):
            if _pasta_de_caso(alvo):
                return True
        tp = evento.get("transcript_path")
        if isinstance(tp, str) and transcricao_valida(tp):
            if _uso_na_transcricao(tp.strip(), evento.get("hook_event_name") in ("UserPromptSubmit", "SessionStart")):
                ativar(sid, "uso-do-dissero")
                return True


        prompt = evento.get("prompt")
        if isinstance(prompt, str) and (re.match(r"(?i)\s*/dissero\b", prompt) or _COMANDO.search(prompt)):
            ativar(sid, "uso-do-dissero")
            return True
        if _demanda_no_prompt(prompt):
            return True
    except Exception:
        return False
    return False


_DOC_FORTE = re.compile(r"(?i)\.(?:pdf|docx|docm|doc|odt|rtf)\b")
_DOC_TEXTO = re.compile(r"(?i)\.(?:txt|md)\b")


_FORTES = (r"peticao|peticoes|contestacao|contestacoes|autos|laudos?|contratos?|minutas?|sentencas?|acordaos?|procuracao|"
           r"procuracoes|apelacao|apelacoes|agravos?|decisao judicial|embargos|mandado de seguranca|habeas corpus|contrarrazoes|"
           r"impugnacao|reclamacao trabalhista|alegacoes finais|substabelecimento|"
           r"recurso (?:especial|ordinario|extraordinario|inominado|de revista)")
_CNJ = re.compile(r"(?<!\d)\d{7}-?\d{2}\.?\d{4}\.?\d\.?\d{2}\.?\d{4}(?!\d)")

_PASTA_DO_CASO = re.compile(r"(?:^|[/\\])(?:[Pp]rocesso|[Cc]aso|[Cc]liente)[ _]+(?:[A-Z\u00c0-\u00dd]|\d)[^/\\]*(?=[/\\]|$)")
_SINAL_FORTE = re.compile(r"(?<![a-z])(?:%s)(?![a-z])" % _FORTES)
_SINAL_CASO = re.compile(r"(?<![a-z])(?:%s|casos?|processos?|pecas?|inicial|recurso|audiencias?|clientes?)(?![a-z])" % _FORTES)


def _sem_acento(texto):
    """Minusculas, sem acento e com as palavras separadas («PeticaoInicial_v2» -> «peticao inicial v2»)."""
    t = "".join(c for c in unicodedata.normalize("NFKD", str(texto or "")) if not unicodedata.combining(c))
    return re.sub(r"[_\- ]+", " ", re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t).lower())


def tem_sinal(texto, forte=False):
    return bool(_CNJ.search(str(texto or "")) or (_SINAL_FORTE if forte else _SINAL_CASO).search(_sem_acento(texto)))


_DO_CLAUDE = re.compile(
    r"(?i)(?<![^\s\"'])[^\s\"']*\.claude[/\\]+(?:plugins|skills|agents|commands|hooks|projects|settings)[^\s\"']*")


_DA_SKILL = re.compile(r"(?i)(?<![^\s\"'|(*])[^\s\"'|(]*\bdissero-[a-z-]+[/\\]+(?:SKILL\.md|references|scripts|assets)\b[^\s\"'|)]*")


_MARCA_DE_PROJETO = ("package.json", "wp-config.php", "wp-content", "manage.py", "pyproject.toml", ".git", "composer.json", "go.mod", "Cargo.toml")


def _projeto_de_codigo(evento):
    """A pasta de trabalho, ou uma das quatro acima, é projeto de código. Uma marca de caso no caminho desfaz."""
    p = str(evento.get("cwd") or "")
    casa = os.path.normcase(os.path.realpath(os.path.expanduser("~")))
    for _ in range(5):
        if p and os.path.normcase(os.path.realpath(p)) == casa:
            return False
        if not p or _pasta_de_caso(p):
            return False
        if any(os.path.exists(os.path.join(p, m)) for m in _MARCA_DE_PROJETO):
            return True
        if os.path.dirname(p) == p:
            return False
        p = os.path.dirname(p)
    return False


_COLADO = re.compile(r"(?<![a-z])(?:peticao|contestacao|apelacao|procuracao|laudo|contrato|minuta|sentenca|acordao|agravo|contrarrazoes|autos(?=completos?|processo|digitais|integra)|processo(?=completo|integr|judicial|digital)|recurso(?=ordinario|especial|extraordinario|inominado|derevista)|inicial(?=trabalhista)|audiencia(?=instrucao|conciliacao))[a-z]*[^/\\\\\"'|;&]*\.(?:pdf|docx|docm|doc|odt|rtf)(?![a-z])")



_COMUNS = re.compile(r"(?<![a-z])(caso|processo|peca|inicial|recurso|audiencia|cliente)s?(?![a-z])")
_CAMINHO_DOC = re.compile(r"\"[^\"]*\"|'[^']*'|[^\s\"']+")

_SUBPASTA_DO_CASO = re.compile(r"(?:^|[/\\])(?:[Pp]rocessos?|[Cc]asos?|[Cc]lientes?)[/\\]+(?:[A-Z\u00c0-\u00dd]|\d)[^/\\]*(?=[/\\])")


def _documento_de_caso(caminho, cwd=""):
    'PDF ou Word fora do Dissero (decisão do titular, 22/12/2026, que restringe a de 15/12): pergunta com palavra'


    tudo = caminho + " " + cwd
    if tem_sinal(tudo, forte=True) or _COLADO.search(_sem_acento(tudo)):
        return True
    pastas = (os.path.dirname(caminho.replace("\\", "/")) + "/", cwd.replace("\\", "/").rstrip("/") + "/")
    if any(_PASTA_DO_CASO.search(p) or _SUBPASTA_DO_CASO.search(p) for p in pastas if p != "/"):
        return True
    return len(set(_COMUNS.findall(_sem_acento(caminho)))) > 1


_CASO_DE_SEMPRE = re.compile(
    r"(?i)caso|processo|peticao|contestac|autos|laudo|contrato|"
    r"minuta|peca|sentenc|acordao|decisao judicial|procurac|inicial|recurso|audiencia|cliente")


def duvida_de_sempre(evento):
    'A régua larga de 15/12: qualquer sinal de caso no comando ou na pasta. Só para o evento que não traz o caminho da'

    entrada = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
    valores = [entrada.get(k) for k in ("file_path", "notebook_path", "path", "command", "code", "script", "cmd", "files", "file_paths")]
    textos = [str(x) for v in valores for x in (v if isinstance(v, (list, tuple)) else [v]) if isinstance(x, str)]
    junto = " ".join(textos + [str(evento.get("cwd") or "")])
    documento = _DOC_FORTE.search(junto) or _DOC_TEXTO.search(junto)
    return bool(documento and (_CASO_DE_SEMPRE.search(junto) or re.search(r"(?i)(?:^|[/\\])uploads(?:[/\\]|$)", junto)))


_DE_REUNIAO = re.compile(r"^minutas? (?:d[ea] )?reuni")


def _algum_de_caso(documentos, evento):
    """Se algum dos documentos já resolvidos é de caso, pela mesma régua do nome escrito no comando."""
    cwd = str(evento.get("cwd") or "")
    projeto = _projeto_de_codigo(evento)
    for d in documentos:
        d = str(d).replace("\\", "/")
        if _DO_CLAUDE.search(d):
            continue
        nome = d.rsplit("/", 1)[-1]
        base = cwd.replace("\\", "/").rstrip("/") + "/"
        relativo = d[len(base):] if base != "/" and d.lower().startswith(base.lower()) else d
        if _DOC_TEXTO.search(nome) or projeto:
            if _DE_REUNIAO.search(_sem_acento(nome)):
                continue
            if tem_sinal(nome, forte=True) or _COLADO.search(_sem_acento(nome)) or _PASTA_DO_CASO.search(os.path.dirname(d)):
                return True
        elif _DOC_FORTE.search(nome) and _documento_de_caso(relativo, cwd):
            return True
    return False


def documento_juridico_ou_duvida(evento, documentos=()):
    'True quando a leitura mira documento juridico reconhecivel (ver'





    try:
        if not isinstance(evento, dict):
            return False
        if documentos and _algum_de_caso(documentos, evento):
            return True
        entrada = evento.get("tool_input") if isinstance(evento.get("tool_input"), dict) else {}
        textos = []
        for chave in ("file_path", "notebook_path", "path", "command", "code", "script", "cmd", "files", "file_paths"):
            valor = entrada.get(chave)
            if isinstance(valor, str) and valor.strip():
                textos.append(valor)
            elif isinstance(valor, (list, tuple)):
                textos.extend(str(v.get("file_path") or v.get("path") or "") if isinstance(v, dict) else str(v)
                              for v in valor if isinstance(v, (str, dict)))
        cwd = evento.get("cwd")
        if isinstance(cwd, str) and cwd.strip():
            textos.append(cwd)



        junto = _DA_SKILL.sub(" ", _DO_CLAUDE.sub(" ", " ".join(textos)))
        junto = re.sub(r"(?i)wp-content[/\\\\]+uploads", "wp-content", junto)
        if _DOC_FORTE.search(junto) and _projeto_de_codigo(evento) and not _PASTA_DO_CASO.search(junto):

            nomes = [re.split(r"[/\\\\]", a)[-1] for a in re.findall(r"(?<![^\s\"'])[^\s\"']*\.(?:pdf|docx|docm|doc|odt|rtf)\b", junto, re.I)]
            nomes = [n for n in nomes if not _DE_REUNIAO.search(_sem_acento(n))]
            return bool(_CNJ.search(junto) or tem_sinal(" ".join(nomes), forte=True)
                        or _COLADO.search(_sem_acento(" ".join(nomes))))
        if _DOC_FORTE.search(junto):
            if re.search(r"(?i)(?:^|[/\\])uploads(?:[/\\]|$)", junto):
                return True

            inteiros = [v for k in ("file_path", "notebook_path", "path", "files", "file_paths")
                        for v in ([entrada.get(k)] if isinstance(entrada.get(k), str) else textos if isinstance(entrada.get(k), (list, tuple)) else [])]
            soltos = [a.strip("\"'") for k in ("command", "code", "script", "cmd") for a in _CAMINHO_DOC.findall(str(entrada.get(k) or ""))]
            docs = [_DO_CLAUDE.sub(" ", a) for a in inteiros + soltos if _DOC_FORTE.search(a)]
            pasta = _DO_CLAUDE.sub(" ", str(cwd or ""))
            if any(_documento_de_caso(a, pasta) for a in docs):
                return True

            if tem_sinal(junto, forte=True) or _COLADO.search(_sem_acento(junto)):
                return True

        if _DOC_TEXTO.search(junto):

            alvos = re.findall(r"\"[^\"\n`]*\.(?:txt|md)\"|'[^'\n`]*\.(?:txt|md)'|(?:(?<!\S)|(?<=[\"']))\S*\.(?:txt|md)\b", junto, re.I)
            if tem_sinal(" ".join(alvos) + " " + str(cwd or ""), forte=True):
                return True
            if any(_PASTA_DO_CASO.search(os.path.dirname(a.strip("\"'"))) for a in alvos) or _PASTA_DO_CASO.search(str(cwd or "")):
                return True
        return bool(re.search(r"(?i)(?:^|[/\\])uploads(?:[/\\]|$)", junto)) and bool(_DOC_TEXTO.search(junto) or _DOC_FORTE.search(junto))
    except Exception:
        return True

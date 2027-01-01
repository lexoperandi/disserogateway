#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'escolha_anonimizacao.py — a PERGUNTA de anonimizar, por documento, antes de qualquer leitura (3.6.0, F77).'





































import argparse
import hashlib
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import caso_raiz
except Exception:
    caso_raiz = None
try:
    import falas_do_advogado
except Exception:
    falas_do_advogado = None
try:
    import semaforo_sigilo
except Exception:
    semaforo_sigilo = None
try:
    import textos_pseudonimizacao as _T
except Exception:
    _T = None
try:
    import superficie as _S
except Exception:
    _S = None

NOME = "ANONIMIZACAO_DOCUMENTOS.json"
RESPOSTAS = ("sim", "nao")

PERGUNTA = _T.com_opcoes(_T.TEXTO_3, _T.OPCOES_3) if _T else (
    "Antes da leitura, cabe a pseudonimização dos identificadores desta peça, executada localmente, na sua máquina.")
NOME_CASO = "ANONIMIZACAO_CASO.json"
ESCOLHAS_DO_CASO = ("pseudonimizar", "sem_pseudonimizar")
ESCOLHAS_DA_SESSAO = ("seguir_ciente", "migrar")
MOMENTOS = ("antes_da_juntada", "ja_subiu")

MIGRAR = ("Para a sessão local, com a pasta do caso conectada:\n"
          "1. Abra o Claude no computador e escolha a aba Code (não o modo de conversa).\n"
          "2. Em Pasta, escolha a pasta do caso no seu computador.\n"
          "3. Peça a análise pelo Dissero citando o arquivo pelo nome.\n"
          "A pseudonimização, então, ocorre antes da leitura, na sua máquina.")







ENV_RAIZ_SEGURA = "DSR_PSEUDONIMIZACAO_LOCAL_ROOT"
VERSAO_AUTORIZACAO = "dsr.pseudonimizacao.autorizacao.v1"


def raiz_segura():
    """A mesma raiz local segura do pseudonimizar_local.py (paridade provada no teste)."""
    if os.environ.get(ENV_RAIZ_SEGURA):
        base = os.environ[ENV_RAIZ_SEGURA]
    elif os.environ.get("LOCALAPPDATA"):
        base = os.path.join(os.environ["LOCALAPPDATA"], "Dissero", "pseudonimizacao")
    else:
        base = os.path.join(os.path.expanduser("~"), ".local", "share", "dissero", "pseudonimizacao")
    return os.path.realpath(os.path.abspath(base))


def caminho_autorizacao(chave, session_id=None):
    caso = None
    if caso_raiz is not None:
        try:
            caso, _origem, _erro = caso_raiz.caso_id_vigente(session_id=session_id, criar=True)
        except Exception:
            caso = None
    partes = [raiz_segura()] + ([caso] if isinstance(caso, str) and caso.startswith("caso-") else [])
    return os.path.join(*partes, "autorizacao", chave + ".json")


def gravar_autorizacao(chave, session_id=None):
    path = caminho_autorizacao(chave, session_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    dados = {"schema_version": VERSAO_AUTORIZACAO, "authorized_by_lawyer": True,
             "scope": "anonimizar o documento %s para leitura e minuta; resposta do advogado registrada em %s"
                      % (chave, time.strftime("%Y-%m-%dT%H:%M:%S")),
             "expires_at": time.strftime("%Y-%m-%d")}
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(dados, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return path


def apagar_autorizacao(chave, session_id=None):
    try:
        os.remove(caminho_autorizacao(chave, session_id))
    except OSError:
        pass


def _saida(payload, code=0):
    print(json.dumps(payload, ensure_ascii=False))
    return code


def _remota():
    try:
        return bool(caso_raiz.superficie_remota()) if caso_raiz is not None else False
    except Exception:
        return False


def _caminho(raiz=None, session_id=None):
    if raiz and raiz.strip():
        return os.path.join(os.path.abspath(raiz.strip()), NOME)
    if caso_raiz is not None:
        try:
            return caso_raiz.arquivo(NOME, session_id=session_id)
        except Exception:
            pass
    return os.path.join(os.getcwd(), NOME)


def _avulsa(chave):
    return os.path.join(pasta_marcas(), "avulsas", chave + ".json")


def _onde(a, chave):
    'Onde se grava a resposta de um documento. Fora de caso registrado, o «não» não vai para a pasta da sessão (31/12/2026): ali ele'


    path = _caminho(a.raiz, a.session_id)
    if a.resposta == "sim" or (a.raiz or "").strip() or caso_raiz is None:
        return path
    if caso_raiz.resolver(None, a.session_id)[1] != "cwd":
        return path
    pasta = os.path.dirname(os.path.abspath(path))
    if any(os.path.exists(os.path.join(pasta, m)) for m in ("CASO_ID.json", "PECA_STATE.json", "SQUAD_STATE.json",
                                                            "ANONIMIZACAO_CASO.json", "banca_estado.json")):
        return path
    try:
        if chave in _ler(path)["documentos"]:
            return path
    except ValueError:
        pass
    return _avulsa(chave)


def _registrada(a, chave):
    'A resposta já dada para o documento: a da pasta ou do caso; na falta dela, a avulsa, que vale também depois de a pasta virar'

    if os.path.isfile(_avulsa(chave)) and not marcado(a.documento):
        try:
            r = _ler(_caminho(a.raiz, a.session_id))["documentos"].get(chave)
        except (OSError, ValueError):
            r = None
        if not isinstance(r, dict):
            r = _ler(_avulsa(chave))["documentos"].get(chave)
    else:
        r = _ler(_caminho(a.raiz, a.session_id))["documentos"].get(chave)
    return r if isinstance(r, dict) else {}


def impressao(documento):
    h = hashlib.sha256()
    with open(documento, "rb") as fh:
        for bloco in iter(lambda: fh.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()[:16]






PASTA_MARCAS = "anonimizacao"
IMPRESSAO_DO_VAZIO = "e3b0c44298fc1c14"


def pasta_marcas():
    base = None
    if caso_raiz is not None:
        try:
            base = caso_raiz.base_dir()
        except Exception:
            base = None
    return os.path.join(base or os.path.join(os.path.expanduser("~"), ".dissero"), PASTA_MARCAS)


def marcar(impressoes, sim, liberar=None):
    'A decisão do advogado por impressão, na pasta base: `<imp>.sim` tranca a leitura (anonimizar) e `<imp>.nao`'



    d = pasta_marcas()
    liberar = set(impressoes if liberar is None else liberar)
    tocadas = []
    for imp in impressoes:
        if not (isinstance(imp, str) and len(imp) == 16 and all(c in "0123456789abcdef" for c in imp)):
            continue
        if imp == IMPRESSAO_DO_VAZIO:
            continue
        os.makedirs(d, exist_ok=True)
        sim_p, nao_p = os.path.join(d, imp + ".sim"), os.path.join(d, imp + ".nao")
        if sim:
            open(sim_p, "w").close()
            if os.path.isfile(nao_p):
                os.remove(nao_p)
        else:
            if imp in liberar and os.path.isfile(sim_p):
                os.remove(sim_p)
            if not os.path.isfile(sim_p):
                open(nao_p, "w").close()
        tocadas.append(imp)
    return tocadas


def _saida_do_rito(caminho):
    """O arquivo é saída do próprio rito (a minuta do build_docx): marca `<impressão>.saida` na pasta das marcas."""
    try:
        return os.path.isfile(os.path.join(pasta_marcas(), "saidas", impressao(caminho) + ".saida"))
    except OSError:
        return False


def decisao(caminho):
    """"sim", "nao" ou None: a decisão do advogado sobre o arquivo (pela impressão), na pasta base."""
    try:
        if not os.path.isfile(caminho):
            return None
        imp = impressao(caminho)
        d = pasta_marcas()
        if os.path.isfile(os.path.join(d, imp + ".sim")):
            return "sim"
        if os.path.isfile(os.path.join(d, imp + ".nao")):
            return "nao"
    except OSError:
        return None
    return None


def marcado(caminho):
    """True quando o arquivo tem a marca da anonimização (o advogado respondeu sim para ele)."""
    try:
        return os.path.isfile(caminho) and os.path.isfile(os.path.join(pasta_marcas(), impressao(caminho) + ".sim"))
    except OSError:
        return False







TRECHOS_DA_PERGUNTA = ("antes da leitura, cabe a pseudonimizacao", "pseudonimizar antes de ler", "ler sem pseudonimizar")

TRECHOS_DO_ALERTA = (("antes da juntada, registro tecnico necessario", "prosseguir nesta sessao, ciente",
                      "migrar para sessao local"),
                     ("o documento ja foi transmitido a esta sessao em nuvem", "prosseguir neste caso, ciente",
                      "migrar para sessao local"))
_SIM = frozenset(("sim", "s", "pode", "quero", "anonimize", "anonimizar", "anonimiza", "pseudonimize", "pseudonimizar",
                  "pseudonimiza", "claro", "ok"))
_NAO = frozenset(("nao", "n", "dispenso", "negativo"))


_NOMEADA_SEM = ("sem anonimizar", "sem anonimizacao", "sem pseudonimizar", "sem pseudonimizacao", "nao anonimize",
                "nao pseudonimize", "nao precisa anonimizar", "nao precisa pseudonimizar", "ler o original",
                "leia o original", "ler sem pseudonimizar", "ler sem anonimizar", "pode ler o original")
_NOMEADA_COM = ("pseudonimize antes", "pseudonimizar antes", "anonimize antes", "anonimizar antes",
                "com pseudonimizacao", "com anonimizacao", "pseudonimize a peca", "anonimize a peca")


_NEGACAO = frozenset(("nao", "nunca", "jamais"))
_SEM_OU_NAO = frozenset(("sem", "nao", "nunca", "jamais", "dispenso", "dispensa", "precisa"))


def escolha_nomeada(falas):
    '"sem_pseudonimizar", "pseudonimizar" ou None: a escolha que o advogado disse com as palavras dele. As duas'




    import unicodedata

    def norm(t):
        t = "".join(c for c in unicodedata.normalize("NFKD", str(t or "")) if not unicodedata.combining(c))
        return " ".join("".join(c if c.isalnum() else " " for c in t.casefold()).split())

    def antes(t, i, n=3):
        return t[:i].split()[-n:]
    achou = set()
    for f in falas or []:
        t = norm(f)
        for p in _NOMEADA_SEM:
            for m in re.finditer(r"(?:^|\s)" + re.escape(p) + r"(?=\s|$)", t):
                achou.add("sem_pseudonimizar")

                if _NEGACAO & set((t[:m.start()] + " " + t[m.end():]).split()):
                    achou.add("pseudonimizar")
        for p in _NOMEADA_COM:
            if re.search(r"(?:^|\s)" + re.escape(p) + r"(?=\s|$)", t):
                achou.add("pseudonimizar")
        for m in re.finditer(r"(?:^|\s)((?:pseudonimiz|anonimiz)\w*)(?=\s|$)", t):
            if not (_SEM_OU_NAO & set(antes(t, m.start(1)))):
                achou.add("pseudonimizar")
    return achou.pop() if len(achou) == 1 else None







def _dentro(caminho, base):
    try:
        c, b = os.path.normcase(os.path.realpath(caminho)), os.path.normcase(os.path.realpath(base))
        return os.path.commonpath([c, b]) == b
    except (ValueError, OSError):
        return False


def raiz_do_caso(session_id=None, documento=None):
    """(raiz, None) da raiz REGISTRADA do caso que contém o documento, ou (None, motivo)."""
    if caso_raiz is None:
        return None, "o registro da pasta do caso não está nesta cópia"
    try:
        raiz, origem = caso_raiz.resolver(None, session_id)
    except Exception:
        return None, "a pasta do caso não se resolveu"
    if not raiz or origem == "cwd":
        return None, "a pasta do caso não está registrada (caso_raiz.py registrar)"
    if documento and not _dentro(documento, raiz):
        return None, "o documento está fora da pasta do caso registrada"
    return os.path.realpath(raiz), None


def _chave_do_caso(raiz):
    if _S is not None and callable(getattr(_S, "chave_do_caso", None)):
        return _S.chave_do_caso(raiz)
    r = os.path.normcase(os.path.realpath(str(raiz)))
    return hashlib.sha256(r.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def caminho_do_caso(raiz):
    return os.path.join(pasta_marcas(), "casos", _chave_do_caso(raiz) + ".json")


def gravar_escolha_do_caso(raiz, escolha, origem, session_id, conferencia=None):
    """Grava a escolha do CASO (vale para os documentos seguintes dele; caso novo pergunta de novo)."""
    if escolha not in ESCOLHAS_DO_CASO or origem not in ("checkpoint", "nomeada", "herdada"):
        raise ValueError("escolha ou origem fora da lista")
    d = {"schema": "dsr.anonimizacao.caso.v2", "escolha": escolha, "origem": origem,
         "raiz": os.path.normcase(os.path.realpath(raiz)), "session_id": str(session_id or ""),
         "registrado_em": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if conferencia:
        d["conferencia"] = conferencia
    p = caminho_do_caso(raiz)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(d, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, p)
    return d


def ler_escolha_do_caso(raiz):
    'A escolha do caso, ou None. Ilegível, de outra raiz ou de esquema antigo vale como ausente, nunca como'

    if not raiz:
        return None
    try:
        with open(caminho_do_caso(raiz), encoding="utf-8") as fh:
            d = json.load(fh)
        if not (isinstance(d, dict) and d.get("schema") == "dsr.anonimizacao.caso.v2"
                and d.get("raiz") == os.path.normcase(os.path.realpath(raiz))):
            return None
        e = d.get("escolha")
        return e if e in ESCOLHAS_DO_CASO else None
    except (OSError, ValueError, TypeError):
        return None


def caminho_da_sessao(session_id):
    """A escolha em nuvem, na pasta base protegida (revisão de 15/12: em `<base>/sessoes` ela se forjava por shell)."""
    sid = re.sub(r"[^A-Za-z0-9_-]", "", str(session_id or ""))[:80]
    if not sid:
        return None
    return os.path.join(pasta_marcas(), "sessoes", sid + ".json")


def caso_da_sessao(session_id=None):
    'A chave do caso aberto nesta sessão (raiz registrada, ou a pasta de trabalho na nuvem), ou "" quando não se sabe.'

    try:
        raiz, _origem = caso_raiz.resolver(None, session_id) if caso_raiz is not None else (os.getcwd(), "cwd")
        return _chave_do_caso(raiz) or ""
    except Exception:
        return ""


def gravar_escolha_da_sessao(session_id, escolha, momento, conferencia="nao_conferida", caso=None):
    """A escolha em NUVEM: só nesta sessão, nesta máquina (ou VM); nunca no servidor, nunca na telemetria."""
    p = caminho_da_sessao(session_id)
    if not p or escolha not in ESCOLHAS_DA_SESSAO or momento not in MOMENTOS:
        raise ValueError("sessão, escolha ou momento inválidos")
    d = {"schema": "dsr.anonimizacao.sessao.v2", "escolha": escolha, "momento": momento, "alerta_exibido": True,
         "conferencia": conferencia, "caso": caso_da_sessao(session_id) if caso is None else caso,
         "registrado_em": time.strftime("%Y-%m-%dT%H:%M:%S")}
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(d, fh, ensure_ascii=False)
    os.replace(tmp, p)
    return d


def ler_escolha_da_sessao(session_id, caso=None):
    """A escolha CONFERIDA da sessão (e do caso, quando `caso` vem), ou None."""
    p = caminho_da_sessao(session_id)
    try:
        with open(p, encoding="utf-8") as fh:
            d = json.load(fh)
        if d.get("schema") != "dsr.anonimizacao.sessao.v2" or d.get("conferencia") != "conferida":
            return None
        if caso is not None and d.get("caso") != caso:
            return None
        return d.get("escolha")
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def conferir_escolha_da_sessao(escolha, palavras, env=None):
    '"conferida" quando a escolha sai do que o advogado DIGITOU em resposta ao alerta (texto 1 ou 2), senão'

    if falas_do_advogado is None or not (palavras or "").strip():
        return "nao_conferida"
    alvo = falas_do_advogado.normalizar(palavras).strip(" .,;!")
    quer = "migrar" if escolha == "migrar" else "prosseguir"
    if quer not in alvo:
        return "nao_conferida"
    for marca in TRECHOS_DO_ALERTA:
        try:
            falas, fonte, _m = falas_do_advogado.falas_da_sessao(env, marca, _ancora_sessao)
        except Exception:
            falas = None
        if not falas:
            continue
        if fonte == "transcript":
            resp, _p = falas_do_advogado.resposta_a_pergunta(falas, lambda f: quer in falas_do_advogado.normalizar(f))
            if resp is not None and alvo in falas_do_advogado.normalizar(resp):
                return "conferida"
        else:
            if any(alvo in falas_do_advogado.normalizar(str(f)) for f in falas):
                return "conferida"
    return "nao_conferida"


def _ancora_sessao(entrada):
    cmd = entrada.get("command") if isinstance(entrada, dict) else None
    return isinstance(cmd, str) and "escolha_anonimizacao" in cmd and "sessao" in cmd


def superficie_do(documento=None):
    """local_pasta, local_sem_pasta, nuvem ou desconhecida (sinais positivos; na dúvida, como nuvem)."""
    if _S is not None:
        try:
            return _S.da_sessao(documento=documento)
        except Exception:
            return "desconhecida"
    return "nuvem" if _remota() else "local_pasta"


def alerta(superficie, session_id=None, ja_subiu=False):
    'O alerta da superfície sem pseudonimização prévia: texto 4 depois da escolha da sessão; senão texto 2 (já subiu)'

    if ler_escolha_da_sessao(session_id, caso=caso_da_sessao(session_id) or None) == "seguir_ciente":
        return {"alerta": _T.TEXTO_4 if _T else "", "opcoes": [], "momento": "seguinte"}
    if ja_subiu or superficie == "local_sem_pasta":
        return {"alerta": _T.TEXTO_2 if _T else "", "opcoes": list(_T.OPCOES_2) if _T else [], "momento": "ja_subiu"}
    return {"alerta": _T.TEXTO_1 if _T else "", "opcoes": list(_T.OPCOES_1) if _T else [], "momento": "antes_da_juntada"}


class Recusa(Exception):
    pass


class SemRegistro(Recusa):
    """Não há registro legível da conversa para conferir a resposta (não é discordância: é falta de prova)."""


def resposta_dita(texto):
    """"sim", "nao" ou None: a resposta com que o texto ABRE (a primeira palavra)."""
    import unicodedata
    t = "".join(c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c)).casefold()
    palavras = [p for p in "".join(c if c.isalnum() else " " for c in t).split()]
    if not palavras:
        return None
    if palavras[:3] == ["ler", "sem", "pseudonimizar"] or palavras[:3] == ["ler", "sem", "anonimizar"]:
        return "nao"
    return "sim" if palavras[0] in _SIM else "nao" if palavras[0] in _NAO else None


def _ancora_registrar(entrada):
    cmd = entrada.get("command") if isinstance(entrada, dict) else None
    return isinstance(cmd, str) and "escolha_anonimizacao" in cmd and "registrar" in cmd


def conferir_nao(palavras, env=None):
    """Levanta Recusa quando o «não» não sai da resposta do advogado à pergunta, nesta sessão."""
    if resposta_dita(palavras) != "nao":
        raise Recusa("--palavras leva a resposta do advogado à pergunta, como ele a escreveu (abrindo por «não»)")
    if falas_do_advogado is None:
        raise SemRegistro("o leitor das mensagens do advogado não está nesta cópia")
    falas, fonte, motivo = falas_do_advogado.falas_da_sessao(env, TRECHOS_DA_PERGUNTA, _ancora_registrar)
    if falas is None:
        raise SemRegistro(motivo or "sem registro legível da conversa")
    resp, porque = falas_do_advogado.resposta_a_pergunta(falas, lambda f: resposta_dita(f) is not None)
    if resp is None or fonte == "livro_de_falas":
        raise Recusa(f"{porque or 'a pergunta não está no registro'}: mostre ao advogado o texto 3 da pseudonimização "
                     "(pseudonimizacao-superficie.md), literal, com as opções, e grave a resposta dele")
    if resposta_dita(resp) != "nao":
        raise Recusa("a resposta do advogado à pergunta é «Pseudonimizar antes de ler»: o documento continua "
                     "pseudonimizado")
    alvo = falas_do_advogado.normalizar(palavras).strip(" .,;!")
    if alvo not in falas_do_advogado.normalizar(resp):
        raise Recusa("as palavras gravadas não saem da resposta dele; grave a resposta como ele a escreveu")


def _semaforo(texto):
    """A cor, as categorias e a recomendação do semáforo para o texto extraído, ou None (sem texto, sem módulo)."""
    if not (texto and os.path.isfile(texto)) or semaforo_sigilo is None:
        return None
    try:
        r = semaforo_sigilo.avaliar_arquivo(texto)
    except Exception:
        return None
    return {"cor": r["cor"], "recomendacao": r["recomendacao"],
            "categorias": [{"rotulo": c["rotulo"], "cor": c["cor"], "ocorrencias": c["ocorrencias"],
                            "paginas": c["paginas"]} for c in r["categorias"]]}


def _ler(path):
    if not os.path.isfile(path):
        return {"documentos": {}}
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    if not isinstance(d, dict) or not isinstance(d.get("documentos"), dict):
        return {"documentos": {}}
    return d


def _chave_caso(raiz):
    try:
        import hashlib
        return hashlib.sha256(os.path.normcase(os.path.realpath(str(raiz))).encode("utf-8", "surrogatepass")).hexdigest()[:16] \
            if raiz else ""
    except Exception:
        return ""


def _contar_uso(evento, superficie, origem, caso, sessao):
    'O funil de uso (spec de 15/12/2026 20:45): conta a escolha, nunca a guarda. Contador desligado até a frase de'

    try:
        import uso_pseudonimizacao
        uso_pseudonimizacao.contar(evento, superficie, origem, caso=caso, sessao=str(sessao or ""))
    except Exception:
        pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="escolha de pseudonimização, por documento, caso e sessão")
    ap.add_argument("acao", choices=("pergunta", "registrar", "consultar", "sessao"))
    ap.add_argument("--escolha", choices=ESCOLHAS_DA_SESSAO)
    ap.add_argument("--momento", choices=MOMENTOS)
    ap.add_argument("--ja-subiu", action="store_true")
    ap.add_argument("--herdar", action="store_true", help="no registrar: a escolha que o CASO já tem, sem repergunta")
    ap.add_argument("--nomeada", action="store_true",
                    help="no registrar: a escolha que o advogado disse com as palavras dele nesta sessão")
    ap.add_argument("--documento")
    ap.add_argument("--resposta", choices=RESPOSTAS)
    ap.add_argument("--session-id")
    ap.add_argument("--raiz")
    ap.add_argument("--texto")
    ap.add_argument("--palavras", help="no registrar com --resposta nao: a resposta do advogado, como ele a escreveu")
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 0 if e.code in (0, None) else 2
    if a.acao == "sessao":
        if not (a.palavras or "").strip():
            return _saida({"ok": False, "codigo": "USO_INVALIDO", "orientacao": "sessao exige --palavras com a resposta "
                           "do advogado ao alerta, como ele a escreveu"}, 2)
        try:
            conf = conferir_escolha_da_sessao(a.escolha, a.palavras)
            d = gravar_escolha_da_sessao(a.session_id, a.escolha, a.momento, conferencia=conf)
        except (ValueError, OSError) as e:
            return _saida({"ok": False, "codigo": "USO_INVALIDO", "orientacao": "sessao exige --escolha, --momento, "
                           "--palavras e --session-id (%s)" % type(e).__name__}, 2)
        out = {"ok": True, "escolha": d["escolha"], "momento": d["momento"], "conferencia": d["conferencia"]}
        _contar_uso("aceito" if a.escolha == "migrar" else "recusado", superficie_do(a.documento),
                    "aviso_ja_subiu" if a.momento == "ja_subiu" else "alerta_nuvem", "", a.session_id)
        if d["conferencia"] != "conferida":
            out["aviso"] = ("a escolha não saiu do que o advogado escreveu em resposta ao alerta: fica registrada, mas o "
                            "alerta se repete no próximo documento")
        out["proximo"] = (_T.TEXTO_4 if _T else "") if a.escolha == "seguir_ciente" else MIGRAR
        return _saida(out)
    if a.acao == "pergunta":
        sup = superficie_do(a.documento)
        if _remota() or sup in ("nuvem", "desconhecida", "local_sem_pasta"):
            al = alerta(sup, a.session_id, a.ja_subiu or (sup == "local_sem_pasta"))
            out = {"ok": True, "disponivel": False, "perguntar": False, "superficie": sup, **al,
                   "registrar_com": "sessao --escolha seguir_ciente|migrar --palavras <o que ele respondeu> --momento %s" % (
                       al["momento"] if al["momento"] in MOMENTOS else "ja_subiu")}
            if al["momento"] == "seguinte":
                out.pop("registrar_com")
            return _saida(out)
        resposta = None
        if a.documento and os.path.isfile(a.documento):
            try:
                resposta = _registrada(a, impressao(a.documento)).get("resposta")
            except (OSError, ValueError):
                resposta = None
        herdada = None
        if resposta is None:
            try:
                herdada = ler_escolha_do_caso(raiz_do_caso(a.session_id, a.documento)[0])
            except Exception:
                herdada = None
        out = {"ok": True, "disponivel": True, "superficie": sup,
               "perguntar": resposta is None and herdada is None, "resposta_registrada": resposta,
               "pergunta": PERGUNTA if resposta is None and herdada is None else None, "opcoes":
               (list(_T.OPCOES_3) if _T else []) if resposta is None and herdada is None else []}
        if herdada:
            out["herdada"] = herdada
            out["orientacao"] = ("o advogado já escolheu neste caso: registre este documento com --herdar, sem "
                                 "perguntar de novo")
        sem = _semaforo(a.texto)
        if sem:
            out["semaforo"] = sem
        return _saida(out)
    if not (a.documento and os.path.isfile(a.documento)):
        return _saida({"ok": False, "codigo": "DOCUMENTO_AUSENTE"}, 2)
    try:
        chave = impressao(a.documento)
        r = _registrada(a, chave) if a.acao == "consultar" else {}
    except (OSError, ValueError) as e:
        return _saida({"ok": False, "codigo": "LEITURA_FALHOU", "erro": type(e).__name__}, 1)
    if a.acao == "consultar":
        return _saida({"ok": True, "documento": chave, "resposta": r.get("resposta") or "pendente"})


    if _remota() or superficie_do(a.documento) == "nuvem":
        return _saida({"ok": False, "codigo": "PSEUDONIMIZACAO_INDISPONIVEL_REMOTA",
                       "mensagem": "Em nuvem não há pseudonimização prévia: use `sessao` para registrar a ciência.",
                       **alerta("nuvem", a.session_id)}, 2)
    origem = "checkpoint"
    raiz_caso, porque_sem_raiz = raiz_do_caso(a.session_id, a.documento)
    if a.herdar:
        if not raiz_caso:
            return _saida({"ok": False, "codigo": "CASO_SEM_RAIZ", "motivo": porque_sem_raiz,
                           "orientacao": "sem a pasta do caso registrada não há escolha do caso: faça a pergunta "
                                         "(texto 3) para este documento"}, 2)
        if _saida_do_rito(a.documento):
            return _saida({"ok": False, "codigo": "SAIDA_DO_RITO",
                           "orientacao": "a minuta gerada pelo rito não se pseudonimiza nem herda a escolha do caso"}, 2)
        herdada = ler_escolha_do_caso(raiz_caso)
        if not herdada:
            return _saida({"ok": False, "codigo": "CASO_SEM_ESCOLHA",
                           "orientacao": "o caso ainda não tem escolha: faça a pergunta (texto 3)"}, 2)
        a.resposta, origem = ("sim" if herdada == "pseudonimizar" else "nao"), "herdada"
    elif a.nomeada:
        falas = None
        if falas_do_advogado is not None:
            try:
                falas, _fonte, _m = falas_do_advogado.falas_da_sessao(None, None, _ancora_registrar)
            except Exception:
                falas = None
        if falas is None:
            return _saida({"ok": False, "codigo": "NOMEADA_SEM_REGISTRO",
                           "orientacao": "sem registro legível da conversa: faça a pergunta (texto 3)"}, 1)
        digitadas = [f for f in falas if getattr(f, "origem", "digitada") == "digitada"
                     and not getattr(f, "do_livro", False)]
        nomeada = escolha_nomeada([falas_do_advogado.digitado(str(f)) or "" for f in digitadas])
        if not nomeada:
            return _saida({"ok": False, "codigo": "NOMEADA_NAO_ACHADA",
                           "orientacao": "o advogado não disse a escolha nesta conversa: faça a pergunta (texto 3)"}, 1)
        a.resposta, origem = ("sim" if nomeada == "pseudonimizar" else "nao"), "nomeada"
    if not a.resposta or not a.session_id:
        return _saida({"ok": False, "codigo": "USO_INVALIDO",
                       "orientacao": "registrar exige a resposta do advogado (sim ou nao) e o id da sessão"}, 2)
    try:
        path = _onde(a, chave)
        reg = _ler(path)
    except (OSError, ValueError) as e:
        return _saida({"ok": False, "codigo": "LEITURA_FALHOU", "erro": type(e).__name__}, 1)
    anterior = reg["documentos"].get(chave)
    anterior = anterior if isinstance(anterior, dict) else {}
    conferencia = None
    if a.resposta == "nao" and origem == "checkpoint":




        destravar = anterior.get("resposta") == "sim" or marcado(a.documento)
        try:
            conferir_nao(a.palavras or "")
            conferencia = "conferida"
        except SemRegistro as e:
            if destravar:
                return _saida({"ok": False, "codigo": "NAO_CONFERIDO", "motivo": f"{e}: o documento continua pseudonimizado"}, 1)
            conferencia = "nao_conferida"
        except Recusa as e:
            return _saida({"ok": False, "codigo": "NAO_CONFERIDO", "motivo": str(e)}, 1)
    reg["documentos"][chave] = {"resposta": a.resposta, "session_id": a.session_id,
                                "respondido_em": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if conferencia:
        reg["documentos"][chave]["conferencia"] = conferencia
    impressoes, liberar = [chave], [chave]
    texto_imp = None
    if a.texto and os.path.isfile(a.texto):
        try:
            texto_imp = impressao(a.texto)
        except OSError:
            texto_imp = None
    if texto_imp:
        impressoes.append(texto_imp)
        reg["documentos"][chave]["texto_extraido"] = texto_imp
    if a.resposta == "nao" and anterior.get("texto_extraido"):

        impressoes.append(anterior["texto_extraido"])
        liberar.append(anterior["texto_extraido"])
    try:
        marcar(impressoes, a.resposta == "sim", liberar=liberar)
    except OSError as e:
        return _saida({"ok": False, "codigo": "MARCA_FALHOU", "erro": type(e).__name__}, 1)
    try:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(reg, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    except OSError as e:
        return _saida({"ok": False, "codigo": "GRAVACAO_FALHOU", "erro": type(e).__name__}, 1)
    if a.resposta == "sim":
        try:
            os.remove(_avulsa(chave))
        except OSError:
            pass
    out = {"ok": True, "documento": chave, "resposta": a.resposta, "origem": origem}
    if origem != "herdada":
        _contar_uso("aceito" if a.resposta == "sim" else "recusado", superficie_do(a.documento),
                    "escolha_nomeada" if origem == "nomeada" else "checkpoint_local",
                    _chave_caso(raiz_caso) or chave, a.session_id)


    caso_ok = bool(raiz_caso) and origem != "herdada" and (
        a.resposta == "sim" or origem == "nomeada" or conferencia == "conferida")
    try:
        if caso_ok:
            gravar_escolha_do_caso(raiz_caso, "pseudonimizar" if a.resposta == "sim" else "sem_pseudonimizar",
                                   origem, a.session_id, conferencia=conferencia)
            out["escolha_do_caso"] = "gravada"
        elif origem != "herdada":
            out["escolha_do_caso"] = "nao_gravada: " + (porque_sem_raiz or "o «não» não foi conferido na resposta dele")
    except (OSError, ValueError) as e:
        return _saida({"ok": False, "codigo": "GRAVACAO_DO_CASO_FALHOU", "erro": type(e).__name__}, 1)
    try:
        if a.resposta == "sim":
            out["autorizacao"] = gravar_autorizacao(chave, a.session_id)
        else:
            apagar_autorizacao(chave, a.session_id)
    except OSError as e:
        return _saida({"ok": False, "codigo": "AUTORIZACAO_FALHOU", "erro": type(e).__name__}, 1)
    return _saida(out)


if __name__ == "__main__":
    for _fluxo_utf8 in (sys.stdout, sys.stderr):
        try:
            _fluxo_utf8.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main())

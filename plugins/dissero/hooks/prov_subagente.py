#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'prov_subagente.py — hook SubagentStart: grava a proveniência REAL do subagente.'























import sys, os, json, re, time
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
RAIZ_PLUGIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
try:
    import caso_raiz
except Exception:
    caso_raiz = None






DIR_CONTABIL = "subagentes"
PRAZO_RESERVA_S = 120
ESPERA_TRAVA_S = 3.0
TRAVA_VELHA_S = 30.0


class ContabilidadeIndisponivel(Exception):
    """A contabilidade de subagentes da sessão não pôde ser lida, gravada ou travada."""


def caminho_contabil(session_id):
    base = os.environ.get("DSR_CASO_BASE")
    base = os.path.abspath(base.strip()) if isinstance(base, str) and base.strip() \
        else os.path.join(os.path.expanduser("~"), ".dissero")
    slug = "".join(c if c.isascii() and (c.isalnum() or c in "_-") else "_" for c in str(session_id or "").strip())[:120]
    return os.path.join(base, DIR_CONTABIL, (slug or "sem-sessao") + ".jsonl")


def ler_contabil(caminho):
    'Linhas (dict) da contabilidade da sessão. Ausente → []. Existe e não abre → ContabilidadeIndisponivel:'

    if not os.path.lexists(caminho):
        return []
    try:
        with open(caminho, encoding="utf-8", errors="replace") as fh:
            bruto = fh.read()
    except Exception as e:
        raise ContabilidadeIndisponivel("leitura: " + type(e).__name__) from None
    linhas = []
    for linha in bruto.splitlines():
        try:
            d = json.loads(linha)
        except Exception:
            continue
        if isinstance(d, dict):
            linhas.append(d)
    return linhas


def anotar_contabil(caminho, linha):
    """Acrescenta uma linha. Não gravou → ContabilidadeIndisponivel."""
    try:
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(linha, ensure_ascii=False) + "\n")
    except Exception as e:
        raise ContabilidadeIndisponivel("gravação: " + type(e).__name__) from None







FIM_TRANSCRICAO = 4 * 1024 * 1024
_ID_FERRAMENTA = re.compile(r"[A-Za-z0-9_-]{6,128}")


def id_ferramenta(valor):
    """O `tool_use_id` do evento, se tiver a forma de um; senão None."""
    return valor if isinstance(valor, str) and _ID_FERRAMENTA.fullmatch(valor) else None


def encerrados_com_erro(transcricao, ids):
    'Dos `ids` (tool_use_id de reservas pendentes), os que o registro da conversa mostra ENCERRADOS COM ERRO.'





    try:
        ids = {i for i in ids if id_ferramenta(i)}
        if not ids:
            return set()
        import escopo_sessao
        if not escopo_sessao.transcricao_valida(transcricao):
            return set()
        with open(transcricao, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - FIM_TRANSCRICAO))
            bruto = fh.read()
        achados = set()
        for linha in bruto.decode("utf-8", errors="replace").splitlines():
            if '"tool_result"' not in linha or not any(i in linha for i in ids):
                continue
            try:
                d = json.loads(linha)
            except Exception:
                continue
            msg = d.get("message") if isinstance(d, dict) and d.get("type") == "user" else None
            conteudo = msg.get("content") if isinstance(msg, dict) and msg.get("role") == "user" else None
            if not isinstance(conteudo, list):
                continue
            for b in conteudo:
                if isinstance(b, dict) and b.get("type") == "tool_result" and b.get("is_error") is True \
                        and b.get("tool_use_id") in ids:
                    achados.add(b["tool_use_id"])
        return achados
    except Exception:
        return set()


class TravaContabil:
    'Trava entre processos por arquivo criado com O_EXCL, ao lado da contabilidade. Espera curta, com teto; trava'



    def __init__(self, caminho, espera_s=ESPERA_TRAVA_S, velha_s=TRAVA_VELHA_S):
        self._trava = str(caminho) + ".trava"
        self._espera, self._velha, self._fd = espera_s, velha_s, None

    def __enter__(self):
        limite = time.monotonic() + self._espera
        try:
            os.makedirs(os.path.dirname(self._trava), exist_ok=True)
        except Exception as e:
            raise ContabilidadeIndisponivel("pasta: " + type(e).__name__) from None
        while True:
            try:
                self._fd = os.open(self._trava, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self._trava) > self._velha:
                        os.unlink(self._trava)
                        continue
                except OSError:
                    pass
            except OSError:
                pass
            if time.monotonic() >= limite:
                raise ContabilidadeIndisponivel("trava ocupada")
            time.sleep(0.02)

    def __exit__(self, *exc):
        for passo in (lambda: os.close(self._fd), lambda: os.unlink(self._trava)):
            try:
                passo()
            except Exception:
                pass
        return False


def versao_plugin(raiz):
    'A versão do plugin que produziu esta entrada. None quando não der para saber.'


    try:
        return json.loads((Path(raiz) / ".claude-plugin" / "plugin.json")
                          .read_text(encoding="utf-8"))["version"]
    except Exception:
        return None


def montar_linha(d, raiz=None):
    'A linha do ledger. Separada de main() para ter teste próprio.'



    agent_id = d.get("agent_id")
    return {
        "agent_id": agent_id.strip() if isinstance(agent_id, str) else None,
        "agent_type": d.get("agent_type") if isinstance(d.get("agent_type"), str) else None,
        "session_id": d.get("session_id") if isinstance(d.get("session_id"), str) else None,
        "ts": int(time.time()),
        "evento": "SubagentStart",
        "plugin_versao": versao_plugin(raiz or RAIZ_PLUGIN),
    }


def main():
    try:
        raw = sys.stdin.read()
    except Exception:
        raw = ""
    try:
        d = json.loads(raw) if raw and raw.strip() else {}
    except Exception:
        d = {}
    if not isinstance(d, dict):
        return 0

    agent_id = d.get("agent_id")

    if not (isinstance(agent_id, str) and agent_id.strip()):
        return 0



    try:
        import escopo_sessao as _escopo
        if not _escopo.ativo(d):
            return 0
    except Exception:
        pass

    cwd = d.get("cwd") if isinstance(d.get("cwd"), str) and d.get("cwd").strip() else os.getcwd()
    session_id = d.get("session_id") if isinstance(d.get("session_id"), str) else None
    ledger = os.environ.get("DSR_PROV_LEDGER")
    if not (isinstance(ledger, str) and ledger.strip()):
        if caso_raiz is not None:
            try:
                ledger = caso_raiz.arquivo("PROVENIENCIA.jsonl", cwd=cwd, session_id=session_id)
            except Exception:
                ledger = os.path.join(cwd, "PROVENIENCIA.jsonl")
        else:
            ledger = os.path.join(cwd, "PROVENIENCIA.jsonl")

    rec = montar_linha(d)
    try:
        with open(ledger, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except Exception:
        pass


    try:
        if isinstance(session_id, str) and session_id.strip():
            anotar_contabil(caminho_contabil(session_id), rec)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())

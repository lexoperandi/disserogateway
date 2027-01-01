#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'reserva_cota.py — reserva ATÔMICA de cota no ledger do caso (governança §14).'

































import errno
import json
import os
import re
import time

OK = "ok"
ESGOTADO = "esgotado"
FALHA = "falha"

LEDGER_INDISPONIVEL = "LEDGER_INDISPONIVEL"
TRAVA_OCUPADA = "TRAVA_OCUPADA"
GRAVACAO_NAO_CONFIRMADA = "GRAVACAO_NAO_CONFIRMADA"


PRAZO_TRAVA = 3.0
_POS_TRAVA = 1 << 30
_PEDACO = 1 << 20

NATIVA = "nativa"
SUFIXO_SENTINELA = ".trava"
VALIDADE_SENTINELA = 60.0


_ERROS_DE_OCUPADA = frozenset(
    getattr(errno, nome) for nome in ("EAGAIN", "EWOULDBLOCK", "EACCES", "EDEADLK", "EDEADLOCK",
                                      "EINTR", "EBUSY") if hasattr(errno, nome))
_BOM = b"\xef\xbb\xbf"
_RX_EVENTO = re.compile(rb'"evento"\s*:\s*"([^"\\]*)"')
_RX_SESSAO = re.compile(rb'"session_id"\s*:\s*"([^"\\]*)"')


def _trava_nativa(fd):
    """A trava do sistema, sem esperar. Levanta OSError quando não consegue."""
    if os.name == "nt":
        import msvcrt
        os.lseek(fd, _POS_TRAVA, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


def _travar_sentinela(caminho, fim):
    """Trava por criação exclusiva de arquivo. Devolve o caminho da sentinela, ou ""."""
    while True:
        try:
            sfd = os.open(caminho, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
            try:
                os.write(sfd, str(os.getpid()).encode("ascii"))
            except OSError:
                pass
            finally:
                os.close(sfd)
            return caminho
        except (FileExistsError, PermissionError):
            try:
                if time.time() - os.stat(caminho).st_mtime > VALIDADE_SENTINELA:
                    os.unlink(caminho)
                    continue
            except OSError:
                pass
        except OSError:
            return ""
        if time.monotonic() >= fim:
            return ""
        time.sleep(0.02)


def _travar(fd, prazo, ledger_path=None):
    """Devolve o modo da trava obtida: NATIVA, o caminho da sentinela, ou "" (não travou)."""
    fim = time.monotonic() + max(0.0, float(prazo))
    while True:
        try:
            _trava_nativa(fd)
            return NATIVA
        except OSError as e:
            if (ledger_path and e.errno is not None and e.errno not in _ERROS_DE_OCUPADA):
                return _travar_sentinela(ledger_path + SUFIXO_SENTINELA, fim)
            if time.monotonic() >= fim:
                return ""
            time.sleep(0.02)


def _destravar(fd, modo=NATIVA):
    try:
        if modo != NATIVA:
            if modo:
                os.unlink(modo)
        elif os.name == "nt":
            import msvcrt
            os.lseek(fd, _POS_TRAVA, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_UN)
    except Exception:
        pass


def _ler_tudo(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    partes = []
    while True:
        b = os.read(fd, _PEDACO)
        if not b:
            break
        partes.append(b)
    return b"".join(partes)


def _peso_da_ilegivel(linha, evento, session_id):
    'Quantas unidades da cota uma linha ilegível consome. Sem `evento`, sempre 1 (leitura'


    if not (isinstance(evento, str) and evento):
        return 1
    eventos = _RX_EVENTO.findall(linha)
    if not eventos:
        return 1
    nossos = sum(1 for e in eventos if e == evento.encode("utf-8"))
    if not nossos:
        return 0
    if isinstance(session_id, str) and session_id.strip():
        sessoes = [s.strip() for s in _RX_SESSAO.findall(linha)]
        if sessoes and session_id.strip().encode("utf-8") not in sessoes:
            return 0
    return nossos


def _contar(dados, conta, evento=None, session_id=None):
    """(linhas que consomem a cota, unidades de linha ilegível) num ledger já lido."""
    n = ilegiveis = 0
    if dados.startswith(_BOM):
        dados = dados[len(_BOM):]
    for bruta in dados.split(b"\n"):
        linha = bruta.strip()
        if not linha:
            continue
        try:
            d = json.loads(linha.decode("utf-8"))
        except Exception:
            ilegiveis += _peso_da_ilegivel(linha, evento, session_id)
            continue
        if not isinstance(d, dict):
            ilegiveis += 1
            continue
        try:
            if conta(d):
                n += 1
        except Exception:
            ilegiveis += 1
    return n, ilegiveis


def contar(ledger_path, conta, evento=None, session_id=None):
    'Só leitura: (consumidas, ilegíveis). Ledger que NÃO EXISTE vale (0, 0); ledger que'


    if not isinstance(ledger_path, str) or not ledger_path.strip():
        raise OSError("caminho do ledger vazio")
    if not os.path.lexists(ledger_path):
        return 0, 0
    with open(ledger_path, "rb") as fh:
        return _contar(fh.read(), conta, evento, session_id)


def reservar(ledger_path, linha, conta, teto, prazo=PRAZO_TRAVA, evento=None, session_id=None):
    'Conta, compara com `teto` e grava `linha`, tudo sob a trava.'





    saida = {"estado": FALHA, "ja": 0, "ilegiveis": 0, "codigo": LEDGER_INDISPONIVEL}
    fd = None
    try:
        if not isinstance(ledger_path, str) or not ledger_path.strip():
            return saida
        if not isinstance(teto, int) or isinstance(teto, bool):
            teto = 0
        try:
            os.makedirs(os.path.dirname(ledger_path) or ".", exist_ok=True)
            fd = os.open(ledger_path,
                         os.O_RDWR | os.O_CREAT | os.O_APPEND | getattr(os, "O_BINARY", 0), 0o666)
        except OSError:
            return saida
        modo = _travar(fd, prazo, ledger_path)
        if not modo:
            saida["codigo"] = TRAVA_OCUPADA
            return saida
        try:
            try:
                dados = _ler_tudo(fd)
            except OSError:
                return saida
            n, ilegiveis = _contar(dados, conta, evento, session_id)
            ja = n + ilegiveis
            saida.update(ja=ja, ilegiveis=ilegiveis)
            if ja >= teto:
                saida.update(estado=ESGOTADO, codigo="")
                return saida
            texto = json.dumps(linha, ensure_ascii=False) + "\n"
            if dados and not dados.endswith(b"\n"):
                texto = "\n" + texto
            carga = texto.encode("utf-8")
            saida["codigo"] = GRAVACAO_NAO_CONFIRMADA
            try:
                if os.write(fd, carga) != len(carga):
                    return saida
            except OSError:
                return saida
            try:
                os.fsync(fd)
            except OSError:
                pass
            saida.update(estado=OK, codigo="")
            return saida
        finally:
            _destravar(fd, modo)
    except Exception:
        return {"estado": FALHA, "ja": saida.get("ja", 0), "ilegiveis": saida.get("ilegiveis", 0),
                "codigo": saida.get("codigo") or LEDGER_INDISPONIVEL}
    finally:
        if fd is not None:
            try:
                os.close(fd)
            except Exception:
                pass

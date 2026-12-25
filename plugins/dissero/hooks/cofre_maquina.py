#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'cofre_maquina.py — o token de máquina do canal Dissero no cofre do sistema (24/10/2026).'






































from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

ALVO = "dissero-canal"





def _alvo(alvo=None) -> str:
    return alvo or os.environ.get("DSR_COFRE_ALVO") or ALVO


def _pasta(pasta=None) -> Path:
    'A pasta dos comandos e do arquivo de reserva: ~/.dissero, ou `DSR_COFRE_PASTA` (a suíte de'

    return Path(pasta or os.environ.get("DSR_COFRE_PASTA") or PASTA_PADRAO)
CONTA = "maquina"
AQUI = Path(__file__).resolve().parent
PASTA_PADRAO = Path.home() / ".dissero"
ARQUIVO_RESERVA = "maquina.token"
ARQUIVO_CIFRADO = "maquina.cofre"
SCRIPT_MODULO = "cofre_maquina.py"
SCRIPT_PS1 = "cabecalho.ps1"
SCRIPT_SH = "cabecalho.sh"


TOKEN_RX = re.compile(r"^[A-Za-z0-9_-]{20,200}$")
TIMEOUT_S = 10



COMANDO_WINDOWS = ('powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File '
                   '"%USERPROFILE%\\.dissero\\cabecalho.ps1"')
COMANDO_POSIX = 'sh "$HOME/.dissero/cabecalho.sh"'


class CofreIndisponivel(RuntimeError):
    """Nenhum cofre aceitou o token. A mensagem diz por quê, sem o token."""


def token_valido(token) -> bool:
    return bool(TOKEN_RX.match(str(token or "")))



def _win():
    import ctypes
    from ctypes import wintypes

    class FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class CREDENTIALW(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
                    ("Comment", wintypes.LPWSTR), ("LastWritten", FILETIME),
                    ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                    ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR),
                    ("UserName", wintypes.LPWSTR)]

    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.CredWriteW.argtypes = [ctypes.POINTER(CREDENTIALW), wintypes.DWORD]
    adv.CredWriteW.restype = wintypes.BOOL
    adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                              ctypes.POINTER(ctypes.POINTER(CREDENTIALW))]
    adv.CredReadW.restype = wintypes.BOOL
    adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    adv.CredDeleteW.restype = wintypes.BOOL
    adv.CredFree.argtypes = [ctypes.c_void_p]
    return ctypes, CREDENTIALW, adv


CRED_TYPE_GENERIC = 1
CRED_PERSIST_LOCAL_MACHINE = 2


def _win_gravar(alvo, token):
    ctypes, CREDENTIALW, adv = _win()
    blob = token.encode("utf-16-le")
    buf = (ctypes.c_ubyte * len(blob)).from_buffer_copy(blob)
    c = CREDENTIALW()
    c.Type = CRED_TYPE_GENERIC
    c.TargetName = alvo
    c.Comment = "Dissero: token de maquina do canal de atualizacao"
    c.CredentialBlobSize = len(blob)
    c.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
    c.Persist = CRED_PERSIST_LOCAL_MACHINE
    c.UserName = CONTA
    if not adv.CredWriteW(ctypes.byref(c), 0):
        raise CofreIndisponivel(f"o Gerenciador de Credenciais recusou a gravacao (erro {ctypes.get_last_error()})")


def _win_ler(alvo) -> str:
    ctypes, CREDENTIALW, adv = _win()
    p = ctypes.POINTER(CREDENTIALW)()
    if not adv.CredReadW(alvo, CRED_TYPE_GENERIC, 0, ctypes.byref(p)):
        return ""
    try:
        c = p.contents
        bruto = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
        return bruto.decode("utf-16-le", errors="replace").strip()
    finally:
        adv.CredFree(p)


def _win_apagar(alvo) -> bool:
    _ctypes, _c, adv = _win()
    return bool(adv.CredDeleteW(alvo, CRED_TYPE_GENERIC, 0))











VOLTAS_WINDOWS = 4
ESPERA_WINDOWS_S = 0.5


PREFIXO_ALVO_TESTE = "dissero-canal-teste"


def _espera_windows(alvo) -> float:
    v = os.environ.get("DSR_COFRE_ESPERA_MS", "")
    if str(alvo).startswith(PREFIXO_ALVO_TESTE) and v.isdigit():
        return int(v) / 1000
    return ESPERA_WINDOWS_S


def _win_gravar_conferido(alvo, token, dormir=None) -> int:
    'Grava, relê na hora e de novo depois de ESPERA_WINDOWS_S; o que não voltar igual é gravado'


    for volta in range(1, VOLTAS_WINDOWS + 1):
        _win_gravar(alvo, token)
        if _win_ler(alvo) != token:
            continue
        (dormir or time.sleep)(_espera_windows(alvo))
        if _win_ler(alvo) == token:
            return volta
    raise CofreIndisponivel(f"o cofre (windows) aceitou a gravação, mas não devolveu o token na releitura "
                            f"em {VOLTAS_WINDOWS} tentativas")



def _rodar(executar, cmd, entrada=None):
    try:
        return executar(cmd, input=entrada, capture_output=True, text=True, timeout=TIMEOUT_S)
    except Exception:
        return None


def _mac_gravar(alvo, token, executar):

    r = _rodar(executar, ["security", "-i"],
               f"add-generic-password -U -a {CONTA} -s {alvo} -l Dissero -w {token}\n")
    if r is None or r.returncode != 0:
        raise CofreIndisponivel("o Keychain recusou a gravacao (security add-generic-password)")


def _mac_ler(alvo, executar) -> str:
    r = _rodar(executar, ["security", "find-generic-password", "-a", CONTA, "-s", alvo, "-w"])
    return (r.stdout or "").strip() if r is not None and r.returncode == 0 else ""


def _mac_apagar(alvo, executar) -> bool:
    r = _rodar(executar, ["security", "delete-generic-password", "-a", CONTA, "-s", alvo])
    return r is not None and r.returncode == 0


def _linux_gravar_chaveiro(alvo, token, executar) -> bool:
    if not shutil.which("secret-tool"):
        return False
    r = _rodar(executar, ["secret-tool", "store", "--label=Dissero canal", "service", alvo, "account", CONTA],
               token)
    return r is not None and r.returncode == 0


def _linux_ler_chaveiro(alvo, executar) -> str:
    if not shutil.which("secret-tool"):
        return ""
    r = _rodar(executar, ["secret-tool", "lookup", "service", alvo, "account", CONTA])
    return (r.stdout or "").strip() if r is not None and r.returncode == 0 else ""


def _linux_apagar_chaveiro(alvo, executar) -> bool:
    if not shutil.which("secret-tool"):
        return False
    r = _rodar(executar, ["secret-tool", "clear", "service", alvo, "account", CONTA])
    return r is not None and r.returncode == 0


def _arquivo_apagar(pasta: Path) -> bool:
    """Apaga o arquivo de reserva em texto puro de versões anteriores, se existir."""
    try:
        (pasta / ARQUIVO_RESERVA).unlink()
        return True
    except OSError:
        return False


def _cifrado_apagar(pasta: Path) -> bool:
    """Apaga o arquivo legado maquina.cofre (reserva cifrada removida no lote 4 / 69680036)."""
    try:
        (pasta / ARQUIVO_CIFRADO).unlink()
        return True
    except OSError:
        return False



MSG_SEM_COFRE = ("o cofre do sistema não está disponível nesta máquina (Keychain desbloqueado no macOS, "
                 "Secret Service/secret-tool no Linux ou Gerenciador de Credenciais/DPAPI no Windows). "
                 "O plugin não persiste o bearer em disco nem deriva chave de identificador da máquina")


def gravar(token, *, alvo=None, pasta=None, plataforma=None, executar=subprocess.run) -> str:
    "Grava o token no cofre do sistema, confere relendo, e devolve onde: 'windows', 'keychain'"


    if not token_valido(token):
        raise CofreIndisponivel("token com formato inesperado; nada foi gravado")
    alvo = _alvo(alvo)
    pasta = _pasta(pasta)
    plataforma = plataforma or sys.platform
    if plataforma == "win32":
        _win_gravar_conferido(alvo, token)
        _cifrado_apagar(pasta)
        _arquivo_apagar(pasta)
        return "windows"
    try:
        if plataforma == "darwin":
            _mac_gravar(alvo, token, executar)
            onde = "keychain"
        elif _linux_gravar_chaveiro(alvo, token, executar):
            onde = "chaveiro"
        else:
            raise CofreIndisponivel(MSG_SEM_COFRE)
        if ler(alvo=alvo, pasta=pasta, plataforma=plataforma, executar=executar) != token:
            raise CofreIndisponivel(MSG_SEM_COFRE)
    except CofreIndisponivel:
        _cifrado_apagar(pasta)
        _arquivo_apagar(pasta)
        raise CofreIndisponivel(MSG_SEM_COFRE) from None
    _cifrado_apagar(pasta)
    _arquivo_apagar(pasta)
    return onde


def ler(*, alvo=None, pasta=None, plataforma=None, executar=subprocess.run) -> str:
    """O token do cofre do sistema, ou ''. Apaga maquina.cofre/maquina.token legados e nunca os lê."""
    alvo = _alvo(alvo)
    p = _pasta(pasta)
    _cifrado_apagar(p)
    _arquivo_apagar(p)
    plataforma = plataforma or sys.platform
    try:
        if plataforma == "win32":
            t = _win_ler(alvo)
        elif plataforma == "darwin":
            t = _mac_ler(alvo, executar)
        else:
            t = _linux_ler_chaveiro(alvo, executar)
    except Exception:
        t = ""
    return t if token_valido(t) else ""


def apagar(*, alvo=None, pasta=None, plataforma=None, executar=subprocess.run) -> bool:
    """Tira o token do cofre (revogação, limpeza). True se algo foi apagado. NUNCA levanta."""
    alvo = _alvo(alvo)
    plataforma = plataforma or sys.platform
    try:
        if plataforma == "win32":
            return _win_apagar(alvo)
        c = _cifrado_apagar(_pasta(pasta))
        a = _arquivo_apagar(_pasta(pasta))
        s = _mac_apagar(alvo, executar) if plataforma == "darwin" else _linux_apagar_chaveiro(alvo, executar)
        return s or c or a
    except Exception:
        return False


def comando(plataforma=None) -> str:
    """O comando do headersHelper para o settings desta plataforma."""
    return COMANDO_WINDOWS if (plataforma or sys.platform) == "win32" else COMANDO_POSIX


def _validar_pasta_segura(pasta: Path, criar: bool = False) -> None:
    'Garante que a pasta helper não é symlink, pertence ao usuário atual e tem modo 0700 (POSIX).'

    if os.path.islink(pasta):
        raise CofreIndisponivel(f"pasta helper recusada por ser link simbólico: {pasta}")
    if criar:
        os.makedirs(pasta, mode=0o700, exist_ok=True)
        if os.path.islink(pasta):
            raise CofreIndisponivel(f"pasta helper recusada por ser link simbólico: {pasta}")
    st = os.lstat(pasta)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise CofreIndisponivel(f"pasta helper inválida: {pasta}")
    if os.name == "posix":
        if st.st_uid != os.getuid():
            raise CofreIndisponivel(f"pasta helper pertence a outro usuário: {pasta}")
        if stat.S_IMODE(st.st_mode) != 0o700:
            os.chmod(pasta, 0o700)


def _modo_auxiliar(nome: str) -> int:
    return 0o700 if nome == SCRIPT_SH else 0o600


def _gravar_por_cima(destino: Path, novo: bytes, modo: int = 0o600) -> None:
    'Grava `novo` em `destino` via arquivo temporário criado com O_EXCL + rename atômico,'

    if os.path.islink(destino):
        raise PermissionError(f"destino auxiliar é link simbólico: {destino}")
    if os.name == "posix" and destino.exists():
        st = os.lstat(destino)
        if st.st_uid != os.getuid():
            raise PermissionError(f"destino auxiliar pertence a outro usuário: {destino}")
    tmp = destino.parent / f".{destino.name}.{os.getpid()}.{time.time_ns()}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(tmp), flags, modo)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(novo)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        if os.name == "posix":
            os.chmod(tmp, modo)
        if os.path.islink(destino):
            raise PermissionError(f"destino auxiliar virou link simbólico: {destino}")
        try:
            os.replace(tmp, destino)
        except PermissionError:
            if os.name == "nt":
                os.chmod(destino, stat.S_IWRITE | stat.S_IREAD)
            else:
                os.chmod(destino, stat.S_IMODE(os.lstat(destino).st_mode) | stat.S_IWUSR)
            os.replace(tmp, destino)
        if os.name == "posix":
            os.chmod(destino, modo)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass


def _aplicar_acl_windows(caminho: Path, eh_pasta: bool) -> None:
    """Aplica ACL só-usuário + SYSTEM (SIDs independentes de idioma) no Windows via icacls.exe."""
    if os.name != "nt":
        return
    try:
        ps = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "[System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value"],
            capture_output=True, text=True, timeout=10,
        )
        sid = (ps.stdout or "").strip()
        if ps.returncode != 0 or not sid.startswith("S-1-"):
            return
        permissao = f"*{sid}:(OI)(CI)F" if eh_pasta else f"*{sid}:F"
        sistema = "*S-1-5-18:(OI)(CI)F" if eh_pasta else "*S-1-5-18:F"
        subprocess.run(["icacls.exe", str(caminho), "/inheritance:r", "/grant:r", permissao, sistema],
                       capture_output=True, timeout=10)
    except Exception:
        pass


def instalar_auxiliares(pasta=None, origem=AQUI) -> list:
    'Copia cabecalho.ps1, cabecalho.sh e cofre_maquina.py para `pasta` (~/.dissero) com modo'


    pasta = _pasta(pasta)
    _validar_pasta_segura(pasta, criar=True)
    _cifrado_apagar(pasta)
    _arquivo_apagar(pasta)
    if os.name == "nt":
        _aplicar_acl_windows(pasta, eh_pasta=True)
    feitos = []
    for nome in (SCRIPT_PS1, SCRIPT_SH, SCRIPT_MODULO):
        fonte = Path(origem) / nome
        if not fonte.is_file():
            continue
        destino = pasta / nome
        if os.path.islink(destino):
            raise CofreIndisponivel(f"arquivo auxiliar é link simbólico: {destino}")
        modo = _modo_auxiliar(nome)
        novo = fonte.read_bytes()
        precisa = (not destino.is_file()) or destino.read_bytes() != novo
        if precisa:
            _gravar_por_cima(destino, novo, modo=modo)
            if os.name == "nt":
                _aplicar_acl_windows(destino, eh_pasta=False)
            feitos.append(destino)
        elif os.name == "posix":
            st = os.lstat(destino)
            if st.st_uid != os.getuid():
                raise CofreIndisponivel(f"arquivo auxiliar pertence a outro usuário: {destino}")
            if stat.S_IMODE(st.st_mode) != modo:
                os.chmod(destino, modo)
    return feitos


def auxiliares_presentes(pasta=None, origem=AQUI) -> bool:
    'True quando o script do comando desta plataforma está em `pasta`, sem symlink, com dono e'

    nomes = (SCRIPT_PS1,) if sys.platform == "win32" else (SCRIPT_SH, SCRIPT_MODULO)
    pasta = _pasta(pasta)
    try:
        if os.path.islink(pasta):
            return False
        stp = os.lstat(pasta)
        if not stat.S_ISDIR(stp.st_mode):
            return False
        if os.name == "posix":
            if stp.st_uid != os.getuid() or (stat.S_IMODE(stp.st_mode) & 0o077) != 0:
                return False
        for n in nomes:
            destino = pasta / n
            if os.path.islink(destino):
                return False
            st = os.lstat(destino)
            if not stat.S_ISREG(st.st_mode):
                return False
            if os.name == "posix":
                if st.st_uid != os.getuid() or (stat.S_IMODE(st.st_mode) & 0o077) != 0:
                    return False
            if destino.read_bytes() != (Path(origem) / n).read_bytes():
                return False
        return True
    except OSError:
        return False


def bloco_marketplace(origem: str, plataforma=None) -> dict:
    'A declaração da loja SEM o token: o cabeçalho sai do headersHelper, que lê o cofre.'

    return {"source": {"source": "url", "url": f"{origem.rstrip('/')}/marketplace.json",
                       "headersHelper": comando(plataforma)},
            "autoUpdate": True}



def dir_config_claude(ambiente=None) -> Path:
    """A pasta de configuração do Claude Code: `CLAUDE_CONFIG_DIR`, senão `~/.claude`."""
    amb = os.environ if ambiente is None else ambiente
    v = amb.get("CLAUDE_CONFIG_DIR")
    return Path(v) if v else Path.home() / ".claude"


def servicos_keychain_claude(ambiente=None) -> list:
    'Os nomes possíveis do item do login no Keychain, pela regra do Claude Code 2.1.310: sem'



    amb = os.environ if ambiente is None else ambiente
    base = "Claude Code-credentials"
    seguro = amb.get("CLAUDE_SECURESTORAGE_CONFIG_DIR")
    if seguro is not None:
        pastas = [seguro] if seguro else []
    elif amb.get("CLAUDE_CONFIG_DIR"):
        pastas = [amb["CLAUDE_CONFIG_DIR"]]
    else:
        return [base]
    nomes = []
    for p in pastas:
        for forma in (p, os.path.abspath(os.path.expanduser(p))):
            sufixo = hashlib.sha256(unicodedata.normalize("NFC", forma).encode("utf-8")).hexdigest()[:8]
            n = f"{base}-{sufixo}"
            if n not in nomes:
                nomes.append(n)
    return nomes or [base]


def _json_do_keychain(texto: str):
    """O `security -w` devolve o texto, ou hex quando o valor foi gravado como dado. Aceita os dois."""
    t = (texto or "").strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    if re.fullmatch(r"[0-9a-fA-F]+", t or "x") and len(t) % 2 == 0:
        try:
            return json.loads(bytes.fromhex(t).decode("utf-8"))
        except Exception:
            pass
    return None


def ler_store_claude(ambiente=None, plataforma=None, executar=subprocess.run):
    'O store de login do Claude Code (o JSON com `mcpOAuth`), ou None. No macOS lê o Keychain'


    plataforma = plataforma or sys.platform
    if plataforma == "darwin":
        for servico in servicos_keychain_claude(ambiente):
            r = _rodar(executar, ["security", "find-generic-password", "-a", "claude-code-user", "-w",
                                  "-s", servico])
            if r is not None and r.returncode == 0:
                d = _json_do_keychain(r.stdout)
                if isinstance(d, dict):
                    return d
    try:
        d = json.loads((dir_config_claude(ambiente) / ".credentials.json").read_text(encoding="utf-8-sig"))
        return d if isinstance(d, dict) else None
    except Exception:
        return None









if __name__ == "__main__":
    for _fluxo_utf8 in (sys.stdout, sys.stderr):
        try:
            _fluxo_utf8.reconfigure(encoding="utf-8")
        except Exception:
            pass
    if sys.argv[1:] in (["-h"], ["--help"]):
        print("uso: cofre_maquina.py\n"
              "O plugin não mantém reserva cifrada em arquivo nem entrega token pela linha de comando.")
        sys.exit(0)
    sys.exit(1)

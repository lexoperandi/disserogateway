#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'docx_para_pdf.py — converte um .docx do padrão Dissero em PDF, preservando hiperlinks.'




























import argparse
import glob
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass


PS_WORD = r"""
$ErrorActionPreference = 'Stop'
$src = $args[0]; $dst = $args[1]
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
  $doc = $word.Documents.Open($src, $false, $true)   # ReadOnly
  try { $doc.ExportAsFixedFormat($dst, 17, $false, 0, 0, 0, 0, 0, $true, $true, 0) }
  finally { $doc.Close($false) }
} finally {
  $word.Quit()
  [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($word)
}
"""


DIAGNOSTICO = []


AUSENTES = []


def _ausente(motivo):
    DIAGNOSTICO.append(motivo)
    AUSENTES.append(motivo)


def _powershell():
    return shutil.which("pwsh") or shutil.which("powershell")


def via_word(src, dst):
    ps = _powershell()
    if not ps or os.name != "nt":
        _ausente("Word: fora do Windows ou sem PowerShell no PATH")
        return None
    script = os.path.join(tempfile.gettempdir(), "dsr_docx_pdf.ps1")
    with open(script, "w", encoding="utf-8") as f:
        f.write(PS_WORD)
    proc = subprocess.run([ps, "-NoProfile", "-NonInteractive",
                           "-ExecutionPolicy", "Bypass", "-File", script, src, dst],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode == 0 and os.path.isfile(dst):
        return "Word (COM)"
    DIAGNOSTICO.append("Word: " + ((proc.stderr or proc.stdout or "").strip().splitlines() or
                                   ["exportação não produziu o PDF"])[0][:300])
    return None























OSA_WORD = r"""
on run argv
  set origem to item 1 of argv
  set destino to item 2 of argv
  set nome to item 3 of argv
  set espera to (item 4 of argv) as integer
  set estavaAberto to application "Microsoft Word" is running
  set inicio to my agora()
  do shell script "/usr/bin/open -g -a 'Microsoft Word' " & quoted form of origem
  with timeout of 170 seconds
    tell application "Microsoft Word"
      set achou to (exists document nome)
      set limite to (my agora()) + espera
      if limite > inicio + 150 then set limite to inicio + 150
      repeat while (not achou) and ((my agora()) < limite)
        delay 1
        set achou to (exists document nome)
      end repeat
    end tell
  end timeout
  if not achou then
    error "DSR-SEM-DOCUMENTO: o Word não abriu a peça em " & espera & " s" number -1712
  end if
  with timeout of 170 seconds
    tell application "Microsoft Word"
      set doc to document nome
      try
        save as doc file name destino file format format PDF
      on error msg number n
        try
          close doc saving no
        end try
        my fecharWord(estavaAberto)
        error msg number n
      end try
      try
        close doc saving no
      end try
    end tell
  end timeout
  my fecharWord(estavaAberto)
end run

on agora()
  return current date
end agora

-- Fechar o Word é cortesia, não parte da conversão: aberto do zero, ele pode mostrar uma janela da
-- assinatura (renovação, privacidade) que recusa o pedido com -128. O PDF já foi gravado e vale.
on fecharWord(estavaAberto)
  if estavaAberto then return
  try
    with timeout of 15 seconds
      tell application "Microsoft Word" to quit saving no
    end timeout
  end try
end fecharWord
"""




TEMPO_WORD_MAC = 180



TEMPO_ABRIR_WORD_MAC = 45




MEMORIA_SEM_DOCUMENTO = 60 * 60
MARCA_SEM_DOCUMENTO = ".word-sem-documento"




VELHICE_WORD_MAC = 15 * 60


def _casa_real():
    'A pasta pessoal da CONTA, lida do cadastro de usuários, e não de $HOME: um $HOME trocado'



    try:
        import importlib
        return importlib.import_module("pwd").getpwuid(os.getuid()).pw_dir
    except (ImportError, KeyError, AttributeError):
        return os.path.expanduser("~")


def pasta_word_mac(casa=None):
    'A pasta fixa onde o Word grava o PDF, concedida a ele uma vez. Nunca é apagada: apagar a pasta'

    return os.path.join(casa or _casa_real(), "Library", "Application Support", "Dissero", "word-pdf")


def _sessao_grafica():
    'O Word só serve dentro da sessão gráfica do usuário (Aqua): é nela que aparecem, uma vez, o'


    try:
        proc = subprocess.run(["/bin/launchctl", "managername"], capture_output=True, text=True,
                              timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and proc.stdout.strip() == "Aqua"


def _motivo_sem_word_mac():
    'Por que a rota do Word para Mac fica desligada nesta execução, ou None. Medido na matriz de'


    if os.environ.get("DSR_WORD_MAC", "").strip() == "0":
        return "desligada por DSR_WORD_MAC=0"
    if os.path.realpath(os.path.expanduser("~")) != os.path.realpath(_casa_real()):
        return "$HOME não é a pasta pessoal da conta (ambiente de teste); a pasta concedida ao Word não vale aqui"
    if not _sessao_grafica():
        return "fora da sessão gráfica do Mac (SSH ou serviço): o Word pediria permissões que ninguém vê"
    return None





OSA_FECHAR = r"""
on run argv
  set nome to item 1 of argv
  if application "Microsoft Word" is not running then return
  with timeout of 20 seconds
    tell application "Microsoft Word"
      if (exists document nome) then close document nome saving no
    end tell
  end timeout
end run
"""


def _fechar_no_word(osa, nome):
    try:
        subprocess.run([osa, "-", nome], input=OSA_FECHAR, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=30)
    except (OSError, subprocess.SubprocessError):
        pass


def _word_mac_app(casa=None):
    casa = casa or _casa_real()
    for base in ("/Applications", os.path.join(casa, "Applications")):
        app = os.path.join(base, "Microsoft Word.app")
        if os.path.isdir(app):
            return app
    return None


def _primeira_linha(texto, reserva):
    return ((texto or "").strip().splitlines() or [reserva])[0][:300]


def _varrer_sobras_word_mac(base, agora=None):
    agora = agora or time.time()
    for nome in os.listdir(base):
        if not (nome.startswith("dsr-") or nome.startswith("~$r-")):
            continue
        arq = os.path.join(base, nome)
        try:
            if os.path.isfile(arq) and agora - os.path.getmtime(arq) > VELHICE_WORD_MAC:
                os.remove(arq)
        except OSError:
            pass


def via_word_mac(src, dst, plataforma=None, casa=None):
    plataforma = plataforma or sys.platform
    if plataforma != "darwin":
        _ausente("Word (Mac): fora do macOS")
        return None
    if casa is None:
        motivo = _motivo_sem_word_mac()
        if motivo:
            _ausente("Word (Mac): " + motivo)
            return None
        casa = _casa_real()
    osa = shutil.which("osascript") or ("/usr/bin/osascript" if os.path.isfile("/usr/bin/osascript") else None)
    if not _word_mac_app(casa) or not osa:
        _ausente("Word (Mac): Microsoft Word não instalado em /Applications"
                 if osa else "Word (Mac): osascript ausente")
        return None
    base = pasta_word_mac(casa)
    marca = os.path.join(base, MARCA_SEM_DOCUMENTO)
    try:
        idade = time.time() - os.path.getmtime(marca)
    except OSError:
        idade = None
    if idade is not None and 0 <= idade < MEMORIA_SEM_DOCUMENTO:
        DIAGNOSTICO.append("Word (Mac): há %d min o Word não abriu a peça (provável tela de entrada do Microsoft 365, "
                           "Word sem conta ativa); até %d min depois daquela tentativa, a conversão vai direto ao "
                           "LibreOffice. Entrando na conta no Word, a rota volta sozinha no fim desse prazo"
                           % (idade // 60, MEMORIA_SEM_DOCUMENTO // 60))
        return None
    copia = gerado = nome = None
    convertido = False
    try:
        os.makedirs(base, exist_ok=True)
        _varrer_sobras_word_mac(base)
        fd, copia = tempfile.mkstemp(prefix="dsr-", suffix=".docx", dir=base)
        os.close(fd)
        nome = os.path.basename(copia)
        gerado = os.path.splitext(copia)[0] + ".pdf"
        shutil.copyfile(src, copia)
        try:
            proc = subprocess.run([osa, "-", copia, gerado, nome, str(TEMPO_ABRIR_WORD_MAC)], input=OSA_WORD,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace",
                                  timeout=TEMPO_WORD_MAC)
        except subprocess.TimeoutExpired:
            proc = None
        erro = "" if proc is None else (proc.stderr or proc.stdout or "")
        if proc is not None and proc.returncode == 0 and os.path.isfile(gerado):
            shutil.copy2(gerado, dst)
            convertido = True
            try:
                os.remove(marca)
            except OSError:
                pass
            return "Word (Mac)"
        if "DSR-SEM-DOCUMENTO" in erro:
            try:
                with open(marca, "w", encoding="utf-8") as fh:
                    fh.write(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
            except OSError:
                pass
            DIAGNOSTICO.append("Word (Mac): o Word abriu mas não abriu a peça em %d s. Provável tela de entrada do "
                               "Microsoft 365 (Word sem conta ativa) ou outra janela do Word esperando na tela, que "
                               "ficou aberta. Para o PDF sair pelo Word, entre na conta no Word; nas próximas %d min, "
                               "a conversão vai direto ao LibreOffice" % (TEMPO_ABRIR_WORD_MAC, MEMORIA_SEM_DOCUMENTO // 60))
        elif proc is None or "-1712" in erro:
            DIAGNOSTICO.append("Word (Mac): o Word não respondeu a tempo. Provável janela esperando na tela: "
                               "a permissão de Automação, a primeira abertura do Word, a tela de assinatura de um "
                               "Word sem licença ativa ou o pedido de acesso à "
                               "pasta %s (na primeira vez, o Word pede: clique em Selecionar e em Conceder Acesso, e repita)" % base)
        elif "-1743" in erro:
            DIAGNOSTICO.append("Word (Mac): sem permissão de Automação. Em Ajustes do Sistema > Privacidade e "
                               "Segurança > Automação, deixe o app que roda o Claude controlar o Microsoft Word")
        else:
            DIAGNOSTICO.append("Word (Mac): " + _primeira_linha(erro, "exportação não produziu o PDF"))
        return None
    except OSError as e:
        DIAGNOSTICO.append("Word (Mac): pasta de trabalho inacessível (%s)" % _primeira_linha(str(e), "erro"))
        return None
    finally:
        if nome and not convertido:
            _fechar_no_word(osa, nome)


        trava = copia and os.path.join(os.path.dirname(copia), "~$" + os.path.basename(copia)[2:])
        for arq in (copia, gerado, trava):
            if arq and os.path.exists(arq):
                try:
                    os.remove(arq)
                except OSError:
                    pass


def _chave_versao(caminho):
    'Ordena pelo NÚMERO da versão, não pelo texto: por texto, `libreoffice7.6` passaria à frente'

    return [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", caminho)]


def _soffice_fora_do_path(plataforma=None, achar=glob.glob):
    'Instalações típicas do LibreOffice fora do PATH.'










    plataforma = plataforma or sys.platform
    for var in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "LOCALAPPDATA"):
        base = os.environ.get(var)
        if base:
            yield os.path.join(base, "LibreOffice", "program", "soffice.exe")
    if plataforma == "darwin":
        for base in ("/Applications", os.path.join(os.path.expanduser("~"), "Applications")):
            yield os.path.join(base, "LibreOffice.app", "Contents", "MacOS", "soffice")
    elif plataforma != "win32":
        yield from sorted(achar("/opt/libreoffice*/program/soffice"), key=_chave_versao, reverse=True)
        yield "/snap/bin/libreoffice"






TEMPO_SOFFICE = 300


def _matar_arvore(proc):
    'Encerra o processo e os filhos dele: o soffice lança oosplash e soffice.bin, e matar só o'

    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def _executar(args, tempo):
    'Roda o conversor com teto de tempo. Devolve (código, saída, erro, estourou). Estourado o teto,'

    extra = {} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, encoding="utf-8", errors="replace", **extra)
    try:
        out, err = proc.communicate(timeout=tempo)
        return proc.returncode, out, err, False
    except subprocess.TimeoutExpired:
        _matar_arvore(proc)
        try:
            proc.communicate(timeout=15)
        except (OSError, subprocess.SubprocessError):
            pass
        return None, "", "", True
    except BaseException:


        _matar_arvore(proc)
        raise


def _nome_do_snap(exe, ler_link=os.readlink):
    'O nome do snap por trás do executável: segue os atalhos um a um até o próximo ser o programa'



    atual = str(exe).replace("\\", "/")
    for _ in range(10):
        try:
            alvo = ler_link(atual)
        except (OSError, ValueError, NotImplementedError):
            break
        alvo = str(alvo).replace("\\", "/")
        if not alvo.startswith("/"):
            alvo = os.path.dirname(atual).rstrip("/") + "/" + alvo
        if os.path.basename(alvo) == "snap":
            break
        atual = alvo
    return os.path.basename(atual).split(".")[0] or "libreoffice"


def _base_snap(exe, casa=None, ler_link=os.readlink):
    'Pasta de trabalho para o LibreOffice do Snap, ou None fora dele.'





    try:
        real = os.path.realpath(exe)
    except OSError:
        real = exe
    caminho = str(exe).replace("\\", "/")
    if not (caminho.startswith("/snap/") or os.path.basename(real) == "snap"):
        return None
    return os.path.join(casa or _casa_real(), "snap", _nome_do_snap(exe, ler_link), "common", "dissero-pdf")


def via_soffice(src, dst):
    exe = (shutil.which("soffice") or shutil.which("soffice.exe")
           or shutil.which("libreoffice"))
    for cand in _soffice_fora_do_path():
        if not exe and os.path.isfile(cand):
            exe = cand
    if not exe:
        _ausente("LibreOffice: soffice não encontrado")
        return None
    base = _base_snap(exe)
    saida = perfil = None
    try:
        try:
            if base:
                os.makedirs(base, exist_ok=True)
            saida = tempfile.mkdtemp(prefix="dsr_pdf_", dir=base)



            perfil = tempfile.mkdtemp(prefix="dsr_lo_perfil_", dir=base)
            origem = src
            if base:

                origem = os.path.join(saida, os.path.basename(src))
                shutil.copy2(src, origem)
        except OSError as erro:
            DIAGNOSTICO.append("LibreOffice: pasta de trabalho inacessível (%s)" % _primeira_linha(str(erro), "erro"))
            return None
        cod, out, err, estourou = _executar(
            [exe, "-env:UserInstallation=" + pathlib.Path(perfil).as_uri(),
             "--headless", "--norestore", "--convert-to", "pdf", "--outdir", saida, origem], TEMPO_SOFFICE)
        gerado = os.path.join(saida, os.path.splitext(os.path.basename(origem))[0] + ".pdf")
        if not estourou and cod == 0 and os.path.isfile(gerado):
            shutil.copy2(gerado, dst)
            return "LibreOffice"
        if estourou:
            DIAGNOSTICO.append("LibreOffice: passou de %d s sem terminar; a conversão foi interrompida"
                               % TEMPO_SOFFICE)
        else:
            DIAGNOSTICO.append("LibreOffice: " + ((err or out or "").strip()
                                                  .splitlines() or ["conversão falhou"])[0][:300])
        return None
    finally:
        for pasta in (perfil, saida):
            if pasta:
                shutil.rmtree(pasta, ignore_errors=True)


def converter(src_docx, out_pdf=None):
    """Devolve (caminho_pdf, rota) ou (None, None) se nenhuma rota estiver disponível."""
    src = os.path.abspath(src_docx)
    if not os.path.isfile(src):
        raise FileNotFoundError(src)
    dst = os.path.abspath(out_pdf or os.path.splitext(src)[0] + ".pdf")
    if os.path.exists(dst):
        os.remove(dst)
    falhas_antes = len(DIAGNOSTICO) - len(AUSENTES)
    for rota in (via_word, via_word_mac, via_soffice):
        nome = rota(src, dst)
        if nome:
            if len(DIAGNOSTICO) - len(AUSENTES) > falhas_antes:

                _sinal_da_conversao("conversao_pdf_rota_alternativa")
            return dst, nome
    _sinal_da_conversao("conversao_pdf_falhou")
    return None, None


def _sinal_da_conversao(tipo):
    'Sinal da esteira de autocorreção (19/12/2026): só o tipo, nunca o diagnóstico, o caminho nem o nome da'

    try:
        import telemetria_rito
        if tipo == "conversao_pdf_falhou":
            telemetria_rito.registrar_falha("conversao_pdf_falhou")
        else:
            telemetria_rito.registrar_falha("conversao_pdf_rota_alternativa")
    except Exception:
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Converte .docx do padrão Dissero em PDF.")
    ap.add_argument("docx")
    ap.add_argument("-o", "--out", default=None)
    a = ap.parse_args()
    pdf, rota = converter(a.docx, a.out)
    if not pdf:
        print("ERRO: nenhuma rota de conversão disponível (Word no Windows ou no Mac, ou LibreOffice). "
              "O .docx foi mantido; instale o LibreOffice ou converta pelo Word.")
        for d in DIAGNOSTICO:
            print("  ·", d)
        sys.exit(2)
    print(f"OK → {pdf} | rota: {rota}")

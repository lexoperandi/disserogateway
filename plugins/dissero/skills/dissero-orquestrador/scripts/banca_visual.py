#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'banca_visual.py — o ESTADO da banca visual, conferido antes de chegar ao artefato.'




















































import argparse
import json
import os
import stat
import sys
import tempfile
import time

try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

AQUI = os.path.dirname(os.path.abspath(__file__))

MODELO = os.path.join(AQUI, "banca_visual_modelo.html")
MARCA_PONTE = "<!-- dissero: ponte do estado -->"
LUGAR_ESTADO = "/*BANCA_ESTADO*/ null"
LUGAR_CAMINHO = "/*BANCA_CAMINHO*/ null"


SALAS = ("abertura", "intake", "prazo", "pseudonimizacao", "leitura", "defesa", "provas", "outro",
         "biblioteca", "estrategia", "reidentificacao", "redacao", "conselho", "conferencia", "entrega")


FASES = {
    "abertura": "abertura",
    "intake": "intake", "metodo": "intake", "primeiro_uso": "intake",
    "prazo": "prazo",
    "pseudonimizacao": "pseudonimizacao",
    "leitura": "leitura",
    "defesa": "defesa",
    "provas": "provas",
    "adversarial": "outro",
    "pesquisa": "biblioteca", "verificacao_citacoes": "biblioteca",
    "estrategia": "estrategia", "mapa": "estrategia",
    "reidentificacao": "reidentificacao",
    "redacao": "redacao",
    "conselho": "conselho", "revisao_light": "conselho",
    "lint": "conferencia", "visual_law": "conferencia", "pendencias": "conferencia",
    "entrega": "entrega",
}


CHECKPOINTS = {
    "intake": ("metodo",),
    "pseudonimizacao": ("pseudonimizar", "ciencia_nuvem"),
    "estrategia": ("estrategia",),
    "reidentificacao": ("reidentificar",),
    "conselho": ("conselho_ou_revisor", "vogais"),
    "conferencia": ("pendencias",),
}



PULAVEIS = {"completo": frozenset(), "rapida": frozenset({"defesa", "provas", "outro"})}

ESTADOS_SALA = ("trabalhando", "aguardando", "concluida", "devolvida", "ajuste")
METODOS = ("completo", "rapida")
SUPERFICIES = ("local_pasta", "local_sem_pasta", "nuvem")

GENEROS = ("masculino", "feminino", "neutro")
CARIMBOS = ("APROVADA", "DEVOLVIDA")
CONTADORES = ("paginas_lidas", "paginas_total", "marcadores", "citacoes_conferidas", "citacoes_total",
              "consultas", "achados_total", "precedentes_verificaveis",
              "votos_aprovar", "votos_devolver", "assentos", "ciclo", "pendencias", "capitulos_feitos",
              "capitulos_total", "dias_uteis")
TETO_CONTADOR = 100_000
CAMPOS = {"v", "fase", "sala", "estado_sala", "metodo", "superficie", "pseudonimizou", "checkpoint",
          "contadores", "carimbo", "genero", "salas_puladas", "percorridas", "pesquisa"}


PESQUISA_RESULTADOS = ("achados", "sem_resultado", "conector_ausente", "conector_falhou", "sigilo")
PESQUISA_CAMPOS = {"resultado", "consultas", "achados_total", "precedentes_verificaveis"}
OBRIGATORIOS = {"v", "fase", "sala", "estado_sala", "metodo", "superficie", "genero"}

ARQ_ESTADO = "banca_estado.json"
ARQ_DOCUMENTO = "banca.html"

ARQ_ESTADO_JS = "banca_estado.js"




AVISO_UNICO = ("A banca visual não pode ser exibida nesta superfície: ela precisa de uma pasta do caso "
               "neste computador que dure entre as sessões, e aqui não há uma (ou não há pasta, ou o "
               "ambiente é na nuvem e se apaga ao fim da sessão). O trabalho segue normalmente aqui na "
               "conversa, com as mesmas etapas e as mesmas decisões na lista de opções.")



COMO_EXIBIR = (
    "Apresente a banca ao advogado agora, uma vez, antes da primeira pergunta do intake, pelo mesmo "
    "mecanismo do painel do Conselho. No Cowork no Desktop, crie o live artifact uma vez "
    "(create_artifact) com o conteúdo de banca.html, tal e qual, e atualize-o (update_artifact) quando a "
    "fase mudar, com o banca.html que o comando fase ou conselho deixou na pasta; nunca desenhe HTML "
    "próprio. No Claude Code, entregue o arquivo banca.html na conversa e diga uma vez onde ele está e "
    "que, aberto no navegador, ele acompanha as fases; se a tela não mudar, basta reabri-lo ou recarregar "
    "a página. Gerar o arquivo e não mostrá-lo é proibido. Apresente UMA vez por sessão. Daqui em diante, "
    "o plugin muda a sala sozinho a cada etapa cumprida; rode o comando fase (ou conselho) só para o que a "
    "sala não tiver mostrado.")



COMO_EXIBIR_RETOMADA = (
    "Banca retomada do estado salvo na pasta do caso. Se ela já foi apresentada nesta sessão (por "
    "exemplo, aberta pelo orquestrador antes da escolha do método), não a apresente de novo e não crie "
    "outro live artifact: só atualize o que já está na tela (update_artifact no Cowork; no Claude Code, "
    "o banca.html regravado na mesma pasta). Se esta sessão ainda não a mostrou, apresente-a uma vez: "
    + COMO_EXIBIR)


def _fechado(valor, conjunto):
    return isinstance(valor, str) and valor in conjunto


def validar(e):
    """Lista de motivos de recusa (vazia = estado válido). Os motivos nunca carregam o valor recusado."""
    if not isinstance(e, dict):
        return ["estado_nao_e_objeto"]
    motivos = []
    for k in e:
        if k not in CAMPOS:
            motivos.append("campo_fora_do_contrato")
            break
    faltam = OBRIGATORIOS - set(e)
    if faltam:
        motivos.append("faltam_campos: " + ", ".join(sorted(faltam)))
    if e.get("v") != 1 or isinstance(e.get("v"), bool):
        motivos.append("versao_do_estado")
    fase, sala = e.get("fase"), e.get("sala")
    if not _fechado(fase, FASES):
        motivos.append("fase_desconhecida")
    if not _fechado(sala, SALAS):
        motivos.append("sala_desconhecida")
    elif _fechado(fase, FASES) and FASES[fase] != sala:
        motivos.append("sala_fora_da_fase: a fase %s acende a sala %s" % (fase, FASES[fase]))
    for campo, conjunto in (("estado_sala", ESTADOS_SALA), ("metodo", METODOS), ("superficie", SUPERFICIES),
                            ("genero", GENEROS)):
        if campo in e and not _fechado(e[campo], conjunto):
            motivos.append("valor_fora_da_lista: " + campo)
    if "pseudonimizou" in e and not isinstance(e["pseudonimizou"], bool):
        motivos.append("valor_fora_da_lista: pseudonimizou")
    cp = e.get("checkpoint")
    if cp is not None:
        if not (_fechado(sala, SALAS) and _fechado(cp, CHECKPOINTS.get(sala, ()))):
            motivos.append("checkpoint_fora_da_lista")
        elif e.get("estado_sala") not in ("aguardando", None):
            motivos.append("checkpoint_sem_espera: a sala com decisão pendente fica em aguardando")
    car = e.get("carimbo")
    if car is not None and not (_fechado(car, CARIMBOS) and sala == "conselho"):
        motivos.append("valor_fora_da_lista: carimbo")
    cont = e.get("contadores", {})
    if not isinstance(cont, dict):
        motivos.append("valor_fora_da_lista: contadores")
    else:
        for k, n in cont.items():
            if k not in CONTADORES:
                motivos.append("contador_fora_da_lista")
                break
            if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= TETO_CONTADOR:
                motivos.append("contador_invalido")
                break
        else:
            motivos.extend(_placar_incoerente(cont, car))
            if (cont.get("citacoes_conferidas") or 0) > (cont.get("citacoes_total") or 0):
                motivos.append("citacoes_acima_do_total")
    if "pesquisa" in e:
        motivos.extend(_pesquisa_incoerente(e.get("pesquisa")))
    per = e.get("percorridas", [])
    if not isinstance(per, list) or not all(_fechado(s, SALAS) for s in per):
        motivos.append("valor_fora_da_lista: percorridas")
    pul = e.get("salas_puladas", [])
    if not isinstance(pul, list) or not all(_fechado(s, SALAS) for s in pul):
        motivos.append("valor_fora_da_lista: salas_puladas")
    else:
        pode = set(PULAVEIS.get(e.get("metodo"), frozenset()))
        if e.get("pseudonimizou") is False:
            pode.add("reidentificacao")
        for s in pul:
            if s not in pode:
                motivos.append("sala_nao_pulavel: %s" % s)
        if _fechado(sala, SALAS) and sala in pul:
            motivos.append("sala_atual_pulada")
    return motivos


def _placar_incoerente(cont, carimbo):
    'O placar do conselho na banca não mente: votos não passam dos assentos, e o carimbo segue o'


    motivos = []
    ap, dv, ass = cont.get("votos_aprovar"), cont.get("votos_devolver"), cont.get("assentos")
    if ass is not None and (ap or 0) + (dv or 0) > ass:
        motivos.append("placar_acima_dos_assentos")
    if carimbo in CARIMBOS:
        ap, dv = ap or 0, dv or 0
        if ap + dv == 0:
            motivos.append("carimbo_sem_votos")
        elif (carimbo == "APROVADA") != (ap > dv):
            motivos.append("carimbo_contra_o_placar")
    return motivos


def _pesquisa_incoerente(p):
    'O resumo da pesquisa não mente: resultado da lista fechada, números com teto e coerência'


    if not isinstance(p, dict) or set(p) != PESQUISA_CAMPOS:
        return ["pesquisa_fora_do_contrato"]
    if not _fechado(p.get("resultado"), PESQUISA_RESULTADOS):
        return ["pesquisa_fora_do_contrato"]
    for k in ("consultas", "achados_total", "precedentes_verificaveis"):
        n = p.get(k)
        if isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= TETO_CONTADOR:
            return ["pesquisa_fora_do_contrato"]
    r = p["resultado"]
    if p["precedentes_verificaveis"] > p["achados_total"]:
        return ["pesquisa_incoerente: verificaveis acima dos achados"]
    if r == "achados" and p["achados_total"] < 1:
        return ["pesquisa_incoerente: achados sem achado"]
    if r == "sem_resultado" and (p["consultas"] < 1 or p["achados_total"] or p["precedentes_verificaveis"]):
        return ["pesquisa_incoerente: sem resultado pede consultas e nenhum achado"]
    if r not in ("achados", "sem_resultado") and (p["consultas"] or p["achados_total"]
                                                 or p["precedentes_verificaveis"]):
        return ["pesquisa_incoerente: impossibilidade sem numero positivo"]
    return []


TETO_ESTADO_BYTES = 1 << 20
TETO_MODELO_BYTES = 8 << 20
_ETIQUETAS_DE_LINK = frozenset({
    getattr(stat, "IO_REPARSE_TAG_SYMLINK", 0xA000000C),
    getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", 0xA0000003),
})


def _info_eh_link(info):
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", None) in _ETIQUETAS_DE_LINK


def _ler(caminho):
    'O JSON do estado, ou None. Só arquivo regular (link, junção e dispositivo não são lidos:'

    try:
        info = os.lstat(caminho)
        if _info_eh_link(info) or not stat.S_ISREG(info.st_mode) or info.st_size > TETO_ESTADO_BYTES:
            return None
        with open(caminho, "rb") as fh:
            bruto = fh.read(TETO_ESTADO_BYTES + 1)
        if len(bruto) > TETO_ESTADO_BYTES:
            return None
        return json.loads(bruto.decode("utf-8-sig"))
    except (OSError, ValueError):
        return None


def _gravar_atomico(caminho, texto):
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=pasta, prefix=".banca_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(texto)
        for resta in range(5, -1, -1):
            try:
                os.replace(tmp, caminho)
                break
            except PermissionError:
                if not resta:
                    raise
                time.sleep(0.05)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def documento(e, modelo=MODELO, caminho_estado=None):
    """O HTML do modelo com o estado embutido. Levanta ValueError se o modelo não tem a ponte."""
    with open(modelo, "rb") as fh:
        bruto = fh.read(TETO_MODELO_BYTES + 1)
    if len(bruto) > TETO_MODELO_BYTES:
        raise ValueError("modelo acima do teto de tamanho")
    html = bruto.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if MARCA_PONTE not in html or html.count(LUGAR_ESTADO) != 1 or html.count(LUGAR_CAMINHO) != 1:
        raise ValueError("modelo sem a ponte do estado")
    estado = json.dumps(e, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    cam = json.dumps(caminho_estado) if caminho_estado else "null"
    return html.replace(LUGAR_ESTADO, estado, 1).replace(LUGAR_CAMINHO, cam, 1)


def _recusa(motivos, cabeca="banca_visual: estado recusado; a cena fica na sala anterior."):
    print(cabeca, file=sys.stderr)
    for m in motivos:
        print("  - " + m, file=sys.stderr)
    return 1


def _json_final(obj):
    """A última linha da saída é JSON (quem chama lê só ela)."""
    print(json.dumps(obj, ensure_ascii=False, sort_keys=True))


def _gravar_banca(pasta, e, modelo=MODELO):
    'Grava o estado e o documento do modelo (o script refaz o documento, nunca o modelo de linguagem).'

    if "percorridas" in e and e["sala"] not in e["percorridas"]:
        e["percorridas"] = e["percorridas"] + [e["sala"]]
    html = documento(e, modelo, ARQ_ESTADO)
    _gravar_atomico(os.path.join(pasta, ARQ_ESTADO), json.dumps(e, ensure_ascii=False, sort_keys=True))
    _gravar_estado_js(pasta, e)
    alvo = os.path.join(pasta, ARQ_DOCUMENTO)
    try:
        _gravar_atomico(alvo, html)
    except PermissionError:

        if not os.path.isfile(alvo):
            raise


def _gravar_estado_js(pasta, e):
    _gravar_atomico(os.path.join(pasta, ARQ_ESTADO_JS), "window.dsrBancaEstado && window.dsrBancaEstado(%s);\n"
                    % json.dumps(e, ensure_ascii=True, sort_keys=True))


def _modelo_indisponivel(ex, modelo=MODELO):
    if isinstance(ex, OSError) and os.path.isfile(modelo or ""):
        print("banca_visual: a pasta do caso não aceitou a gravação da banca (%s). Siga o rito em texto e diga ao "
              "advogado, uma vez, que a banca visual não pôde ser gravada nessa pasta." % type(ex).__name__,
              file=sys.stderr)
        return 2
    print("banca_visual: modelo da banca indisponível (%s). Não desenhe uma banca própria: siga o rito "
          "em texto e diga ao advogado, uma vez: %s" % (type(ex).__name__, AVISO_UNICO), file=sys.stderr)
    return 2


def _estado_salvo(pasta):
    """O estado gravado na pasta do caso, ou (None, motivo nomeado)."""
    if not pasta or not os.path.isdir(pasta):
        return None, "pasta_do_caso_inexistente"
    caminho = os.path.join(pasta, ARQ_ESTADO)
    if not os.path.isfile(caminho):
        return None, "banca_nao_aberta: rode 'banca_visual.py abrir' no intake antes"
    e = _ler(caminho)
    if e is None or validar(e):
        return None, "banca_estado_invalido: o estado salvo não passa no contrato; rode 'abrir' de novo"
    return e, None


def cmd_abrir(a):
    faltam = [n for n, v in (("--pasta", a.pasta), ("--metodo", a.metodo), ("--superficie", a.superficie))
              if not v]
    if faltam:
        print("banca_visual: abrir exige " + ", ".join(faltam), file=sys.stderr)
        return 2
    for campo, valor, conjunto in (("metodo", a.metodo, METODOS), ("superficie", a.superficie, SUPERFICIES),
                                   ("genero", a.genero or "neutro", GENEROS)):
        if not _fechado(valor, conjunto):
            return _recusa(["valor_fora_da_lista: " + campo])
    if a.superficie != "local_pasta":

        _json_final({"ok": True, "degradado": True, "aviso": AVISO_UNICO})
        return 0
    if not os.path.isdir(a.pasta):
        return _recusa(["pasta_do_caso_inexistente: registre a pasta do caso ou use --superficie "
                        "local_sem_pasta"], "banca_visual: a banca não foi aberta.")
    caminho_salvo = os.path.join(a.pasta, ARQ_ESTADO)
    salvo = _ler(caminho_salvo)
    retomada = isinstance(salvo, dict) and not validar(salvo)

    aviso_estado = ("estado_salvo_invalido_reiniciado: o banca_estado.json da pasta não passava no "
                    "contrato e a banca recomeça no intake" if os.path.exists(caminho_salvo) and not retomada
                    else None)
    metodo_trocado = False
    if retomada and salvo.get("metodo") != a.metodo:
        if salvo.get("sala") == "intake":

            salvo = dict(salvo, metodo=a.metodo)
            if validar(salvo):
                return _recusa(validar(salvo))
            metodo_trocado = True
        else:
            aviso_estado = ("metodo_do_estado_salvo_mantido: a banca já passou do intake; para trocar o "
                            "método, rode 'fase' com --metodo")
    genero_trocado = retomada and a.genero is not None and salvo.get("genero") != a.genero
    if genero_trocado:
        salvo = dict(salvo, genero=a.genero)
    e = salvo if retomada else {
        "v": 1, "fase": "intake", "sala": "intake", "estado_sala": "trabalhando", "metodo": a.metodo,
        "superficie": a.superficie, "genero": a.genero or "neutro", "checkpoint": None, "contadores": {},
        "carimbo": None, "salas_puladas": [], "percorridas": ["abertura", "intake"]}
    try:

        _gravar_banca(a.pasta, e, a.modelo)
    except (OSError, ValueError) as ex:
        return _modelo_indisponivel(ex, a.modelo)
    saida = {"ok": True, "degradado": False, "retomada": retomada, "sala": e["sala"], "metodo": e["metodo"],
             "banca_html": os.path.abspath(os.path.join(a.pasta, ARQ_DOCUMENTO)),
             "banca_estado": os.path.abspath(os.path.join(a.pasta, ARQ_ESTADO)),
             "como_exibir": COMO_EXIBIR_RETOMADA if retomada else COMO_EXIBIR}
    if metodo_trocado:
        saida["metodo_trocado"] = True
    if aviso_estado:
        saida["aviso_estado"] = aviso_estado
    _json_final(saida)
    return 0


def _contadores_da_linha(a):
    return {k: getattr(a, k) for k in CONTADORES if getattr(a, k, None) is not None}


def cmd_fase(a):
    e, motivo = _estado_salvo(a.pasta)
    if e is None:
        return _recusa([motivo], "banca_visual: fase não registrada.")
    if not _fechado(a.fase, FASES):
        return _recusa(["fase_desconhecida"])
    novo = dict(e)
    if a.metodo is not None:

        if not _fechado(a.metodo, METODOS):
            return _recusa(["valor_fora_da_lista: metodo"])
        novo["metodo"] = a.metodo
    sala = FASES[a.fase]
    novo["fase"], novo["sala"] = a.fase, sala
    novo["checkpoint"] = a.checkpoint
    novo["estado_sala"] = a.estado_sala or ("aguardando" if a.checkpoint else "trabalhando")

    cont = dict(e.get("contadores") or {}) if sala == e.get("sala") else {}
    cont.update(_contadores_da_linha(a))
    novo["contadores"] = cont
    if sala != "conselho":
        novo["carimbo"] = None
    if a.pseudonimizou is not None:
        novo["pseudonimizou"] = a.pseudonimizou == "sim"
    pul = list(e.get("salas_puladas") or [])
    for s in a.pular or []:
        if s not in pul:
            pul.append(s)
    novo["salas_puladas"] = pul
    motivos = validar(novo)
    if motivos:
        return _recusa(motivos)
    try:
        _gravar_banca(a.pasta, novo, a.modelo)
    except (OSError, ValueError) as ex:
        return _modelo_indisponivel(ex)
    _json_final({"ok": True, "sala": sala, "fase": a.fase, "metodo": novo["metodo"],
                 "banca_html": os.path.abspath(os.path.join(a.pasta, ARQ_DOCUMENTO))})
    return 0


def _pesquisa_tentada_vizinha():
    'O módulo do registro da pesquisa, da skill vizinha (a Visual Law primeiro: o critério da'

    import importlib.util
    for skill in ("dissero-visual-law", "dissero-pesquisa-juridica", "dissero-peticao"):
        caminho = os.path.normpath(os.path.join(AQUI, "..", "..", skill, "scripts",
                                                "pesquisa_tentada.py"))
        if not os.path.isfile(caminho):
            continue
        try:
            spec = importlib.util.spec_from_file_location("pesquisa_tentada_banca", caminho)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "resumo_para_banca"):
                return mod
        except Exception:
            continue
    return None


def cmd_pesquisa(a):
    'A sala de pesquisa ligada ao registro: o resultado e os números vêm do PESQUISA_TENTADA.json'



    e, motivo = _estado_salvo(a.pasta)
    if e is None:
        return _recusa([motivo], "banca_visual: sala de pesquisa não registrada.")
    mod = _pesquisa_tentada_vizinha()
    if mod is None:
        return _recusa(["pesquisa_sem_registro_valido: modulo_do_registro_ausente"],
                       "banca_visual: sala de pesquisa não registrada.")
    resumo, causa = mod.resumo_para_banca(a.pasta_registro or a.pasta)
    if resumo is None:
        return _recusa(["pesquisa_sem_registro_valido: " + str(causa or "sem_registro")
                        + "; registre a pesquisa antes (pesquisa_tentada.py registrar)"],
                       "banca_visual: sala de pesquisa não registrada.")
    novo = dict(e)
    novo["fase"], novo["sala"] = "pesquisa", "biblioteca"
    novo["checkpoint"] = None
    novo["carimbo"] = None
    novo["estado_sala"] = "ajuste" if resumo["resultado"] not in ("achados", "sem_resultado") \
        else "concluida"
    cont = {"achados_total": resumo["achados_total"],
            "precedentes_verificaveis": resumo["precedentes_verificaveis"],
            "citacoes_conferidas": 0, "citacoes_total": resumo["precedentes_verificaveis"]}
    if resumo["resultado"] == "sem_resultado":
        cont["consultas"] = resumo["consultas"]
    novo["contadores"] = cont
    novo["pesquisa"] = resumo
    motivos = validar(novo)
    if motivos:
        return _recusa(motivos)
    try:
        _gravar_banca(a.pasta, novo, a.modelo)
    except (OSError, ValueError) as ex:
        return _modelo_indisponivel(ex)
    _json_final({"ok": True, "sala": "biblioteca", "fase": "pesquisa",
                 "resultado": resumo["resultado"], "contadores": cont,
                 "banca_html": os.path.abspath(os.path.join(a.pasta, ARQ_DOCUMENTO))})
    return 0


def cmd_conselho(a):
    e, motivo = _estado_salvo(a.pasta)
    if e is None:
        return _recusa([motivo], "banca_visual: placar do conselho não registrado.")
    faltam = [n for n in ("votos_aprovar", "votos_devolver", "assentos", "ciclo") if getattr(a, n) is None]
    if faltam:
        print("banca_visual: conselho exige " + ", ".join("--" + n.replace("_", "-") for n in faltam),
              file=sys.stderr)
        return 2
    fase = a.fase or "conselho"
    if fase not in ("conselho", "revisao_light"):
        return _recusa(["fase_fora_do_conselho: use conselho ou revisao_light"])
    novo = dict(e)
    novo["fase"], novo["sala"] = fase, "conselho"
    novo["contadores"] = {k: getattr(a, k) for k in ("votos_aprovar", "votos_devolver", "assentos", "ciclo")}
    novo["carimbo"] = a.carimbo
    novo["checkpoint"] = a.checkpoint
    novo["estado_sala"] = ("aguardando" if a.checkpoint else
                           {"APROVADA": "concluida", "DEVOLVIDA": "devolvida"}.get(a.carimbo, "trabalhando"))
    motivos = validar(novo)
    if motivos:
        return _recusa(motivos)
    try:
        _gravar_banca(a.pasta, novo, a.modelo)
    except (OSError, ValueError) as ex:
        return _modelo_indisponivel(ex)
    _json_final({"ok": True, "sala": "conselho", "fase": fase, "carimbo": a.carimbo,
                 "banca_html": os.path.abspath(os.path.join(a.pasta, ARQ_DOCUMENTO))})
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="estado da banca visual do Dissero")
    ap.add_argument("acao", choices=("abrir", "fase", "pesquisa", "conselho", "validar", "estado", "documento"))
    ap.add_argument("--estado", help="obrigatório em validar, estado e documento")
    ap.add_argument("--gravar")
    ap.add_argument("--pasta-registro", dest="pasta_registro",
                    help="pesquisa: pasta do PESQUISA_TENTADA.json, se não for a do caso (a subpasta da peça)")
    ap.add_argument("--saida")
    ap.add_argument("--caminho-estado")
    ap.add_argument("--modelo", default=MODELO)
    ap.add_argument("--pasta", help="pasta do caso (abrir, fase, conselho)")
    ap.add_argument("--metodo")
    ap.add_argument("--superficie")
    ap.add_argument("--genero")
    ap.add_argument("--fase")
    ap.add_argument("--estado-sala", choices=ESTADOS_SALA)
    ap.add_argument("--checkpoint")
    ap.add_argument("--carimbo", choices=CARIMBOS)
    ap.add_argument("--pular", action="append", help="sala que o método pula (repetível)")
    ap.add_argument("--pseudonimizou", choices=("sim", "nao"))
    for k in CONTADORES:
        ap.add_argument("--" + k.replace("_", "-"), dest=k, type=int)
    a = ap.parse_args(argv)
    if a.acao == "abrir":
        return cmd_abrir(a)
    if a.acao == "fase":
        if not a.fase:
            print("banca_visual: fase exige --fase", file=sys.stderr)
            return 2
        return cmd_fase(a)
    if a.acao == "pesquisa":
        return cmd_pesquisa(a)
    if a.acao == "conselho":
        return cmd_conselho(a)
    if not a.estado:
        print("banca_visual: %s exige --estado" % a.acao, file=sys.stderr)
        return 2
    e = _ler(a.estado)
    if e is None:
        print("banca_visual: estado ilegível (JSON)", file=sys.stderr)
        return 1
    motivos = validar(e)
    if motivos:
        return _recusa(motivos)
    if a.acao == "validar":
        print("banca_visual: estado válido (sala %s)" % e["sala"])
        return 0
    if a.acao == "estado":
        if not a.gravar:
            print("banca_visual: falta --gravar", file=sys.stderr)
            return 2
        _gravar_atomico(a.gravar, json.dumps(e, ensure_ascii=False, sort_keys=True))
        print("banca_visual: estado gravado (sala %s)" % e["sala"])
        return 0
    if not a.saida:
        print("banca_visual: falta --saida", file=sys.stderr)
        return 2
    try:
        html = documento(e, a.modelo, a.caminho_estado)
    except (OSError, ValueError) as ex:
        return _modelo_indisponivel(ex)
    _gravar_atomico(a.saida, html)
    print("banca_visual: documento gravado (sala %s)" % e["sala"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

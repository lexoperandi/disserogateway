#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'banca_visual.py — o ESTADO da banca visual, conferido antes de chegar ao artefato.'

























import argparse
import json
import os
import sys
import tempfile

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
GENEROS = ("masculino", "feminino")
CARIMBOS = ("APROVADA", "DEVOLVIDA")
CONTADORES = ("paginas_lidas", "paginas_total", "marcadores", "citacoes_conferidas", "citacoes_total",
              "votos_aprovar", "votos_devolver", "assentos", "ciclo", "pendencias", "capitulos_feitos",
              "capitulos_total", "dias_uteis")
TETO_CONTADOR = 100_000
CAMPOS = {"v", "fase", "sala", "estado_sala", "metodo", "superficie", "pseudonimizou", "checkpoint",
          "contadores", "carimbo", "genero", "salas_puladas"}
OBRIGATORIOS = {"v", "fase", "sala", "estado_sala", "metodo", "superficie", "genero"}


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


def _ler(caminho):
    try:
        with open(caminho, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _gravar_atomico(caminho, texto):
    pasta = os.path.dirname(os.path.abspath(caminho))
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=pasta, prefix=".banca_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(texto)
        os.replace(tmp, caminho)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def documento(e, modelo=MODELO, caminho_estado=None):
    """O HTML do modelo com o estado embutido. Levanta ValueError se o modelo não tem a ponte."""
    with open(modelo, encoding="utf-8") as fh:
        html = fh.read()
    if MARCA_PONTE not in html or html.count(LUGAR_ESTADO) != 1 or html.count(LUGAR_CAMINHO) != 1:
        raise ValueError("modelo sem a ponte do estado")
    estado = json.dumps(e, ensure_ascii=False, sort_keys=True).replace("</", "<\\/")
    cam = json.dumps(caminho_estado) if caminho_estado else "null"
    return html.replace(LUGAR_ESTADO, estado, 1).replace(LUGAR_CAMINHO, cam, 1)


def main(argv=None):
    ap = argparse.ArgumentParser(description="estado da banca visual do Dissero")
    ap.add_argument("acao", choices=("validar", "estado", "documento"))
    ap.add_argument("--estado", required=True)
    ap.add_argument("--gravar")
    ap.add_argument("--saida")
    ap.add_argument("--caminho-estado")
    ap.add_argument("--modelo", default=MODELO)
    a = ap.parse_args(argv)
    e = _ler(a.estado)
    if e is None:
        print("banca_visual: estado ilegível (JSON)", file=sys.stderr)
        return 1
    motivos = validar(e)
    if motivos:
        print("banca_visual: estado recusado; a cena fica na sala anterior.", file=sys.stderr)
        for m in motivos:
            print("  - " + m, file=sys.stderr)
        return 1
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
        print("banca_visual: modelo da banca indisponível (%s). Não desenhe uma banca própria: siga o rito "
              "em texto e diga ao advogado que a banca não pode ser exibida." % type(ex).__name__, file=sys.stderr)
        return 2
    _gravar_atomico(a.saida, html)
    print("banca_visual: documento gravado (sala %s)" % e["sala"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

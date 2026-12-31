#!/usr/bin/env python3
'Fases da Peça: o andamento da peça, para o advogado ver na conversa (decisão do titular, 14/12/2026).'



















import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)

import estado_peca as EP
import etapas_da_peca as ED
import vocabulario_interno as VI

try:
    import escolha_do_metodo as EM
except Exception:
    EM = None

CALCULADORA = os.path.join(AQUI, "calcular_prazo.py")
GATE_CONSELHO = os.path.normpath(os.path.join(AQUI, "..", "..", "dissero-caso-complexo", "scripts",
                                              "conselho_gate.py"))
PLANO = "PLANO_DO_CASO.md"
ESTADO = "PECA_STATE.json"
NOMES_PRAZO = ("PRAZO.json", "prazo.json")
URGENTE_ATE = 3
LARGURA = 90



NOME_FASE = ED.NOME
FASES_COM_APROVACAO = ED.FASES_COM_APROVACAO


_CIENCIA_POR_OPCAO = (
    ("--disponibilizacao", "Disponibilizada no Diário da Justiça eletrônico"),
    ("--publicacao", "Publicada"),
    ("--intimacao", "Intimação ou ciência"),
    ("--confirmacao-citacao", "Confirmação do recebimento da citação eletrônica"),
    ("--envio-domicilio", "Envio ao Domicílio Judicial Eletrônico"),
    ("--consulta-domicilio", "Consulta ao teor no Domicílio"),
)
_DIAS_SEMANA = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
_ROMANOS = ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
            (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"))


class Recusa(Exception):
    """Saída com resíduo de vocabulário interno: não se mostra."""




def _data(iso):
    try:
        return datetime.date.fromisoformat(str(iso))
    except Exception:
        return None


def _br(iso, dia_semana=False):
    d = _data(iso)
    if d is None:
        return "?"
    return f"{d:%d/%m/%Y}" + (f" ({_DIAS_SEMANA[d.weekday()]})" if dia_semana else "")


def _plural(n, um, varios):
    return um if abs(n) == 1 else varios


def _faltam(n):
    return f"{'falta' if n == 1 else 'faltam'} {n} {_plural(n, 'dia útil', 'dias úteis')}"


def _quebrar(texto, recuo):
    """Linha longa quebrada em até LARGURA colunas, com o recuo nas continuações."""
    return textwrap.wrap(texto, width=LARGURA, subsequent_indent=" " * recuo,
                         break_long_words=False, break_on_hyphens=False) or [texto]


def _romano(n):
    s = ""
    for v, r in _ROMANOS:
        while n >= v:
            s += r
            n -= v
    return s


def _arabico(r):
    tabela = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    r = r.upper()
    if not r or any(c not in tabela for c in r):
        return None
    total = 0
    for i, c in enumerate(r):
        v = tabela[c]
        total += -v if i + 1 < len(r) and tabela[r[i + 1]] > v else v
    return total


def _ids_do_capitulo(cap):
    """As grafias com que o capítulo aparece nos nomes de arquivo: «II» e «2»."""
    cap = cap.strip()
    ids = {cap}
    if cap.isdigit():
        ids.add(_romano(int(cap)))
    else:
        n = _arabico(cap)
        if n:
            ids.add(str(n))
    return ids




def _ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as fh:
            dado = json.load(fh)
        return dado if isinstance(dado, dict) else None
    except Exception:
        return None


def _registro_prazo(pasta, st):
    """O registro da calculadora: o arquivo da fase prazo, senão PRAZO.json/prazo.json da pasta."""
    candidatos = []
    if st:
        art = (st.get("fases", {}).get("prazo") or {}).get("artefato")
        if isinstance(art, str) and art.strip():
            c = os.path.expanduser(art.strip())
            if not os.path.isabs(c):
                c = os.path.join(pasta, c)
            candidatos.append(c)
    candidatos += [os.path.join(pasta, n) for n in NOMES_PRAZO]
    for c in candidatos:
        reg = _ler_json(c) if os.path.isfile(c) else None
        if reg and reg.get("gerado_por") == "calcular_prazo.py":
            return reg
    return None


def _sem_opcoes(argumentos, nomes):
    saida, pular = [], False
    for a in argumentos:
        if pular:
            pular = False
            continue
        if a in nomes:
            pular = True
            continue
        if any(a.startswith(n + "=") for n in nomes):
            continue
        saida.append(a)
    return saida


def _recontar(reg, hoje):
    """O registro recalculado pela própria calculadora na data de hoje, ou None se não der."""
    args = reg.get("argumentos")
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        return None
    base = _sem_opcoes(args, ("--registrar", "--hoje"))
    fd, tmp = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        r = subprocess.run([sys.executable, CALCULADORA, *base, "--hoje", hoje.isoformat(),
                            "--registrar", tmp],
                           capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60)
        if r.returncode != 0:
            return None
        novo = _ler_json(tmp)
        return novo if novo and novo.get("gerado_por") == "calcular_prazo.py" else None
    except Exception:
        return None
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _marcos_da_ciencia(reg):
    marcos = reg.get("ciencia")
    if isinstance(marcos, list) and marcos:
        return [(m.get("marco"), m.get("data")) for m in marcos if isinstance(m, dict)]
    args = reg.get("argumentos") or []
    saida = []
    for opcao, rotulo in _CIENCIA_POR_OPCAO:
        if opcao in args:
            i = args.index(opcao)
            if i + 1 < len(args):
                saida.append((rotulo, args[i + 1]))
    return saida


def _feriados_locais_verificados(reg):
    if "feriados_locais_verificados" in reg:
        return bool(reg["feriados_locais_verificados"])
    return not any(str(a).startswith("feriados ESTADUAIS") for a in reg.get("avisos") or [])


def prazo(pasta, st, hoje):
    """Dicionário do prazo para a tela, ou None quando não há registro."""
    reg = _registro_prazo(pasta, st)
    if reg is None:
        return None
    atual = _recontar(reg, hoje) or reg
    restam = atual.get("dias_uteis_restantes")
    a_conferir = []
    if not _feriados_locais_verificados(reg):
        a_conferir.append("feriados do estado e do município não informados")
    if atual.get("vencimento_a_conferir"):
        a_conferir.append("se o processo estiver em tribunal superior, o vencimento pode ser mais tarde")

    if atual.get("vencimento_fora_do_judicial"):
        a_conferir.insert(0, "a data acima só vale para processo judicial; prazo administrativo ou de cartório pode "
                             f"vencer já em {_br(atual['vencimento_fora_do_judicial'])}")
    return {
        "marcos": _marcos_da_ciencia(reg),
        "termo_inicial": atual.get("termo_inicial"),
        "vencimento": atual.get("vencimento_legal"),
        "leitura_longa": atual.get("vencimento_leitura_longa"),
        "alvo": atual.get("data_alvo_D2"),
        "margem": atual.get("margem_uteis"),
        "natureza": atual.get("natureza"),
        "restam": restam if isinstance(restam, int) else None,
        "recontado": atual is not reg,
        "referencia": atual.get("referencia"),
        "a_conferir": a_conferir,
        "processo": reg.get("processo"),
    }


def _alerta_prazo(p, hoje):
    """URGENTE/VENCIDO numa linha, ou None."""
    if not p or p["restam"] is None:
        return None
    venc = _data(p["vencimento"])
    if p["restam"] < 0:
        return f"VENCIDO em {_br(p['vencimento'])} · leve ao advogado antes de qualquer outra etapa"
    if p["restam"] <= URGENTE_ATE:
        quando = ("vence hoje, " + _br(p["vencimento"]) if venc == hoje else
                  f"vence em {_br(p['vencimento'])}, {_faltam(p['restam'])}")
        alvo = _data(p["alvo"])
        extra = (f" · a data de protocolo com folga já passou ({_br(p['alvo'])})"
                 if alvo and alvo < hoje else "")
        return f"URGENTE · {quando}{extra}"
    return None


def _bloco_prazo(p, hoje):
    if p is None:
        return ["PRAZO", "  Prazo ainda não calculado."]
    linhas = ["PRAZO"]
    pares = [(rotulo, _br(data)) for rotulo, data in p["marcos"] if rotulo and data]
    pares.append(("Começo da contagem", _br(p["termo_inicial"])))
    if p["alvo"]:
        folga = p["margem"]
        pares.append((f"Protocolar até (folga de {folga} {_plural(folga or 0, 'dia útil', 'dias úteis')})"
                      if folga else "Protocolar até", _br(p["alvo"])))
    pares.append(("Vencimento", _br(p["vencimento"], dia_semana=True)))
    if p["leitura_longa"]:
        pares.append(("Vencimento pela leitura mais longa", _br(p["leitura_longa"], dia_semana=True)))
    if p["restam"] is not None:
        if p["restam"] < 0:
            pares.append(("Situação", f"vencido há {-p['restam']} "
                                      f"{_plural(-p['restam'], 'dia útil', 'dias úteis')}"))
        else:
            pares.append(("Falta" if p["restam"] == 1 else "Faltam",
                          f"{p['restam']} {_plural(p['restam'], 'dia útil', 'dias úteis')}"))
    largura = max(len(r) for r, _ in pares) + 2
    for rotulo, valor in pares:
        linhas.append(f"  {rotulo} {'.' * (largura - len(rotulo))} {valor}")
    if p["natureza"] in ("decadencial", "prescricional"):
        linhas.append(f"  Prazo {p['natureza']}.")
    if not p["recontado"] and p["referencia"]:
        linhas.append(f"  Dias contados em {_br(p['referencia'])}; não foi possível recontar hoje.")
    if p["a_conferir"]:
        linhas += _quebrar("  A conferir: " + "; ".join(p["a_conferir"]) + ".", 14)
    alerta = _alerta_prazo(p, hoje)
    if alerta:
        linhas[1:1] = _quebrar("  " + alerta, 4)
    return linhas




def _estado(pasta):
    caminho = os.path.join(pasta, ESTADO)
    if not os.path.isfile(caminho):
        return None, caminho
    try:
        return EP.carregar(caminho), caminho
    except Exception:
        return None, caminho


def _fases_do_rito(st):
    return [f for f in EP.ORDEM if f != "adversarial" or EP._exige_adversarial(st)]


def _status(st, f):
    return (st["fases"].get(f) or {}).get("status", "pendente")


def _modo(pasta):
    if EM is None:
        return None
    try:
        reg, _ = EM.ler(pasta)
    except Exception:
        return None
    return (reg or {}).get("modo")


def pendencias(st, rapida=False):
    """As pendências em português de advogado, com as frases fixas do registro da peça."""
    motivos = []
    if EP._exige_squad(st):
        try:
            ok, motivo = EP._leitura_pelo_squad(st)
        except Exception:
            ok, motivo = True, None
        if not ok:
            motivos.append("squad: " + str(motivo or ""))
    for f in _fases_do_rito(st):
        if f == "entrega":
            continue
        s = _status(st, f)
        if s == "bloqueada" or (rapida and s != "concluida"):
            motivos.append(f"fase {f} não concluída / sem artefato")
    return EP.pendencias_do_advogado(motivos)


def fases(st):
    """(feitas, atual, depois, total): nomes na tela do advogado."""
    rito = _fases_do_rito(st)
    feitas = [f for f in rito if _status(st, f) == "concluida"]
    resto = [f for f in rito if _status(st, f) != "concluida"]
    atual = resto[0] if resto else None
    return feitas, atual, resto[1:], len(rito)


def _nome_atual(st, f):
    nome = NOME_FASE.get(f, f)
    if _status(st, f) == "bloqueada":
        return nome + " (tentada, não concluída)"
    if f in FASES_COM_APROVACAO:
        return nome + " (precisa da sua aprovação)"
    return nome


def _bloco_fases(st):
    feitas, atual, depois, total = fases(st)
    if atual is None:
        return [f"FASES · as {total} concluídas"]
    n = len(feitas) + 1
    linhas = [f"FASES · fase {n} de {total}"]
    if feitas:
        linhas += _quebrar("  feito    " + " · ".join(NOME_FASE[f] for f in feitas), 11)
    linhas.append("  agora    " + _nome_atual(st, atual))
    if depois:
        linhas += _quebrar("  depois   " + " · ".join(NOME_FASE[f] for f in depois), 11)
    return linhas




def _linhas_da_tabela(texto):
    return [ln for ln in texto.splitlines() if ln.strip().startswith("|")]


def capitulos_do_plano(pasta):
    """[(cap, título, marcado_pronto)] da tabela «Arquitetura de capítulos», na ordem."""
    try:
        with open(os.path.join(pasta, PLANO), encoding="utf-8") as fh:
            texto = fh.read()
    except Exception:
        return []
    linhas = _linhas_da_tabela(texto)
    if not linhas:
        return []
    cabec = [c.strip().lower() for c in linhas[0].strip().strip("|").split("|")]
    i_status = next((i for i, c in enumerate(cabec) if c.startswith("status")), None)
    i_titulo = 1 if len(cabec) > 1 else None
    saida = []
    for ln in linhas[1:]:
        cel = [c.strip() for c in ln.strip().strip("|").split("|")]
        if not cel or set(cel[0]) <= set("-: "):
            continue
        cap = cel[0]
        titulo = cel[i_titulo] if i_titulo is not None and i_titulo < len(cel) else ""
        status = cel[i_status] if i_status is not None and i_status < len(cel) else ""
        saida.append((cap, titulo, "✅" in status))
    return saida


def _conselho_aprovou(caminho):
    """True/False pelo gate do Conselho (que só lê); None se o gate não respondeu."""
    try:
        r = subprocess.run([sys.executable, GATE_CONSELHO, caminho], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
        saida = json.loads(r.stdout.strip().splitlines()[-1]) if r.stdout.strip() else {}
        return bool(saida.get("liberado")) if isinstance(saida, dict) else None
    except Exception:
        return None


def _arquivo_do_capitulo(pasta, ids):
    for cid in ids:
        for padrao in (f"*_v*.{cid}.docx", os.path.join("*", f"*_v*.{cid}.docx")):
            if glob.glob(os.path.join(glob.escape(pasta), padrao)):
                return True
    return False


def situacao_dos_capitulos(pasta):
    """[{cap, titulo, situacao, aprovado, marcado_pronto}] na ordem do plano."""
    saida = []
    for cap, titulo, marcado in capitulos_do_plano(pasta):
        ids = _ids_do_capitulo(cap)
        revisao = next((os.path.join(pasta, f"CONSELHO_STATUS_{c}.json") for c in sorted(ids)
                        if os.path.isfile(os.path.join(pasta, f"CONSELHO_STATUS_{c}.json"))), None)
        aprovado = False
        if revisao:
            aprovado = _conselho_aprovou(revisao) is True
            situacao = "aprovado pelo Conselho" if aprovado else "em revisão pelo Conselho"
            if not aprovado and _arquivo_do_capitulo(pasta, ids):
                situacao = "redigido, em revisão pelo Conselho"
        elif _arquivo_do_capitulo(pasta, ids):
            situacao = "redigido, ainda sem revisão do Conselho"
        else:
            situacao = "por fazer"
        saida.append({"cap": cap, "titulo": titulo, "situacao": situacao, "aprovado": aprovado,
                      "marcado_pronto": marcado})
    return saida


def _pendencias_dos_capitulos(caps):
    return [f"O plano marca o capítulo {c['cap']} como pronto, mas o Conselho ainda não o aprovou."
            for c in caps if c["marcado_pronto"] and not c["aprovado"]]


def _bloco_capitulos(caps, unificacao):
    aprovados = sum(1 for c in caps if c["aprovado"])
    linhas = [f"CAPÍTULOS · {aprovados} de {len(caps)} {_plural(aprovados, 'aprovado', 'aprovados')}"]
    if not caps:
        return ["CAPÍTULOS", "  O plano do caso ainda não lista os capítulos."]
    prox = next((c for c in caps if not c["aprovado"]), None)
    larg_cap = max(len(c["cap"]) for c in caps)
    larg_tit = min(max(len(c["titulo"]) for c in caps) + 2, 40)
    for c in caps:
        tit = c["titulo"] if len(c["titulo"]) <= larg_tit - 2 else c["titulo"][:larg_tit - 3] + "…"
        marca = "  ← próximo" if c is prox and not unificacao else ""
        linhas.append(f"  {c['cap'].ljust(larg_cap)}  {tit} {'.' * (larg_tit - len(tit))} "
                      f"{c['situacao']}{marca}")
    if not unificacao:
        linhas.append("  depois: juntar os capítulos e revisar a peça inteira")
    return linhas




def _cabecalho(st, p, caso_em_capitulos, modo):
    peca = (st or {}).get("peca") or ""
    partes = ["FASES DA PEÇA"]
    if peca:
        partes.append(str(peca).strip())
    if caso_em_capitulos:
        partes.append("caso em capítulos")
    if modo == "rapida":
        partes.append("minuta rápida")
    elif st is not None and st.get("is_minuta", True):
        partes.append("minuta")
    processos = (st or {}).get("processos") or []
    numero = processos[0] if processos else (p or {}).get("processo")
    if numero:
        partes.append(str(numero))
    return " · ".join(partes)


def _conferir_vocabulario(texto):
    if VI.residuos(texto):
        raise Recusa()
    return texto


def quadro(pasta, hoje, sem_pasta=False):
    pasta = os.path.abspath(pasta)
    st, _ = _estado(pasta)
    caso_em_capitulos = os.path.isfile(os.path.join(pasta, PLANO))
    if st is None and not caso_em_capitulos:
        return _conferir_vocabulario("Não há peça registrada nesta pasta.")
    modo = _modo(pasta)
    p = prazo(pasta, st, hoje)
    linhas = [_cabecalho(st, p, caso_em_capitulos, modo), ""]
    linhas += _bloco_prazo(p, hoje)
    pend = []
    if caso_em_capitulos:
        caps = situacao_dos_capitulos(pasta)
        linhas += [""] + _bloco_capitulos(caps, unificacao=st is not None)
        pend += _pendencias_dos_capitulos(caps)
    if st is not None:
        if modo == "rapida":
            pend += pendencias(st, rapida=True)
        else:
            linhas += [""] + _bloco_fases(st)
            pend += pendencias(st)
    if pend:
        linhas += ["", "PENDÊNCIAS"]
        for x in pend:
            linhas += _quebrar("  " + x, 4)
    if sem_pasta:
        linhas += ["", "Este quadro vale só enquanto esta conversa estiver aberta."]
    return _conferir_vocabulario("\n".join(linhas))


def linha(pasta, hoje):
    """Uma linha, para o fim de cada fase ou capítulo."""
    pasta = os.path.abspath(pasta)
    st, _ = _estado(pasta)
    caso_em_capitulos = os.path.isfile(os.path.join(pasta, PLANO))
    if st is None and not caso_em_capitulos:
        return _conferir_vocabulario("Não há peça registrada nesta pasta.")
    p = prazo(pasta, st, hoje)
    partes = []
    if caso_em_capitulos and st is None:
        caps = situacao_dos_capitulos(pasta)
        aprovados = [c for c in caps if c["aprovado"]]
        if aprovados:
            ult = aprovados[-1]
            partes.append(f"Capítulo {ult['cap']} aprovado ({len(aprovados)} de {len(caps)})")
        prox = next((c for c in caps if not c["aprovado"]), None)
    else:
        feitas, atual, _depois, total = fases(st)
        if feitas:
            partes.append(f"Fase {len(feitas)} de {total} concluída ({NOME_FASE[feitas[-1]]})")
        prox = atual
    alerta = _alerta_prazo(p, hoje)
    if alerta:
        partes.insert(0, alerta)
    elif p and p["restam"] is not None:
        partes.append(_faltam(p["restam"]))
    elif p is None:
        partes.append("prazo ainda não calculado")
    if caso_em_capitulos and st is None:
        if prox:
            partes.append(f"próximo: capítulo {prox['cap']}" + (f", {prox['titulo']}" if prox["titulo"] else ""))
        else:
            partes.append("próximo: juntar os capítulos")
    elif prox:
        partes.append(f"próxima: {NOME_FASE.get(prox, prox)}")
    else:
        partes.append("todas as fases concluídas")
    return _conferir_vocabulario(" · ".join(partes))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Fases da Peça: o andamento da peça, só leitura.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nome in ("quadro", "linha"):
        s = sub.add_parser(nome)
        s.add_argument("--pasta", required=True, help="pasta da peça, ou raiz do caso em capítulos")
        s.add_argument("--hoje", help="data de referência AAAA-MM-DD (padrão: a do sistema)")
        if nome == "quadro":
            s.add_argument("--sem-pasta", action="store_true",
                           help="Cowork remoto: o registro vale só enquanto a conversa estiver aberta")
    a = ap.parse_args(argv)
    hoje = _data(a.hoje) if a.hoje else datetime.date.today()
    if hoje is None:
        print("Data de referência inválida; use AAAA-MM-DD.", file=sys.stderr)
        return 2
    try:
        texto = quadro(a.pasta, hoje, a.sem_pasta) if a.cmd == "quadro" else linha(a.pasta, hoje)
    except Recusa:
        print("O quadro das fases não pôde ser mostrado: o texto trazia termo interno do plugin.",
              file=sys.stderr)
        return 2
    sys.stdout.write(texto + "\n")
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

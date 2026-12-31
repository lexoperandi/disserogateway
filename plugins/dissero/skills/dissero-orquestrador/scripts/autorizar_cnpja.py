#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'autorizar_cnpja.py — REGISTRA o aval do advogado para GASTAR em diligência cadastral (§14).'







































import sys, os, json, time, argparse, re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    import caso_raiz
except Exception:
    caso_raiz = None

NOME = "AUTORIZACAO_CNPJA.json"


PADRAO_CONSULTAS = 0

ROTA_LIVRE = "consultar_estabelecimento_cnpj_publico"



FERRAMENTAS_COM_AVAL = (
    "consultar_estabelecimento_cnpj", "consultar_cep_cnpja",
    "consultar_empresa_cnpja", "consultar_receita_federal_cnpj", "consultar_ccc",
    "consultar_simples_mei", "consultar_suframa", "consultar_pessoa_cnpja",
    "buscar_estabelecimentos_cnpj", "buscar_pessoas_cnpja",
    "emitir_comprovante_rfb", "emitir_comprovante_ccc", "emitir_comprovante_simples_mei",
    "emitir_comprovante_suframa", "gerar_mapa_estabelecimento", "gerar_visao_rua_estabelecimento",
)
FERRAMENTAS_DE_VOLUME = ("buscar_estabelecimentos_cnpj", "buscar_pessoas_cnpja")


def _s(x):
    return isinstance(x, str) and bool(x.strip())


def _saida(payload, code=0):
    print(json.dumps(payload, ensure_ascii=False))
    return code


def normalizar_ferramenta(nome):
    """Sufixo da ferramenta (sem `mcp__<servidor>__`), ou "" se não é ferramenta cobrada."""
    if not _s(nome):
        return ""
    t = nome.strip()
    t = t.rsplit("__", 1)[-1] if "__" in t else t
    return t if t in FERRAMENTAS_COM_AVAL else ""


def normalizar_alvo(valor):
    'Forma que o gate compara: CNPJ (14), raiz (8) ou CPF (11) só com letras e dígitos;'

    if not _s(valor):
        return ""
    v = valor.strip()
    baixo = v.lower()
    if baixo.startswith("pessoa:"):
        resto = v[7:].strip()
        return ("pessoa:" + resto) if resto else ""
    if baixo.startswith("cep:"):
        d = re.sub(r"\D", "", v[4:])
        return ("cep:" + d) if len(d) == 8 else ""
    limpo = re.sub(r"[^0-9A-Za-z]", "", v).upper()
    return limpo if len(limpo) in (8, 11, 14) else ""


def destino(raiz=None, session_id=None):
    if _s(raiz):
        return os.path.join(os.path.abspath(raiz.strip()), NOME)
    if caso_raiz is not None:
        try:
            return caso_raiz.arquivo(NOME, session_id=session_id)
        except Exception:
            pass
    return os.path.join(os.getcwd(), NOME)


def montar(session_id, max_consultas, max_registros, escopo, ts=None, ferramentas=None, alvos=None):
    if not _s(session_id):
        raise ValueError("--session-id obrigatório: o aval é POR SESSÃO (id do harness, não inventado)")
    if not _s(escopo):
        raise ValueError("--escopo obrigatório: registre O QUE o advogado autorizou consultar "
                         "(ex.: 'qualificação da ré — CNPJ 00.000.000/0001-00')")
    if not isinstance(max_consultas, int) or isinstance(max_consultas, bool) or max_consultas < 1:
        raise ValueError("--max-consultas deve ser inteiro ≥ 1")
    if max_registros is not None and (not isinstance(max_registros, int)
                                      or isinstance(max_registros, bool) or max_registros < 1):
        raise ValueError("--max-registros deve ser inteiro ≥ 1 (ou ausente, para teto não declarado)")
    lista_f = []
    for f in (ferramentas or []):
        n = normalizar_ferramenta(f)
        if not n:
            raise ValueError(f"--ferramenta {f!r} não é ferramenta cobrada do conector cadastral "
                             f"(a rota gratuita não pede aval); use uma de: {', '.join(FERRAMENTAS_COM_AVAL)}")
        if n not in lista_f:
            lista_f.append(n)
    if not lista_f:
        raise ValueError("--ferramenta obrigatória: o aval vale para a ferramenta que o advogado "
                         "aprovou (ex.: --ferramenta emitir_comprovante_rfb); repita a opção para mais de uma")
    lista_a = []
    for a in (alvos or []):
        n = normalizar_alvo(a)
        if not n:
            raise ValueError("--alvo inválido: informe CNPJ (14), raiz do CNPJ (8) ou CPF (11), com ou "
                             "sem pontuação, `cep:<CEP>` ou `pessoa:<id>`")
        if n not in lista_a:
            lista_a.append(n)
    if any(f not in FERRAMENTAS_DE_VOLUME for f in lista_f) and not lista_a:
        raise ValueError("--alvo obrigatório para consulta por identificador: registre QUEM o advogado "
                         "autorizou consultar (ex.: --alvo 00.000.000/0001-00)")
    if any(f in FERRAMENTAS_DE_VOLUME for f in lista_f) and max_registros is None:
        raise ValueError("--max-registros obrigatório para busca em massa: o gasto escala com "
                         "limite × max_paginas, e o advogado precisa aprovar o teto")
    return {
        "session_id": session_id.strip(),
        "max_consultas": max_consultas,
        "max_registros": max_registros,
        "ferramentas": lista_f,
        "alvos": lista_a,
        "escopo": escopo.strip(),
        "concedido_em": ts.strip() if _s(ts) else time.strftime("%Y-%m-%dT%H:%M:%S"),
    }


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Registra o aval de gasto em diligência cadastral (Dissero §14)")
    ap.add_argument("--session-id", dest="session_id", required=True)
    ap.add_argument("--max-consultas", dest="max_consultas", type=int, default=1)
    ap.add_argument("--max-registros", dest="max_registros", type=int, default=None)
    ap.add_argument("--escopo")
    ap.add_argument("--ferramenta", dest="ferramentas", action="append", default=[],
                    help="ferramenta paga que o advogado aprovou (repetível)")
    ap.add_argument("--alvo", dest="alvos", action="append", default=[],
                    help="CNPJ, raiz ou CPF aprovado; cep:<CEP>; pessoa:<id> (repetível)")
    ap.add_argument("--raiz")
    ap.add_argument("--ts")
    ap.add_argument("--mostrar", action="store_true",
                    help="não grava: mostra o aval vigente e se ele vale para esta sessão")
    args = ap.parse_args(argv)

    alvo = destino(args.raiz, args.session_id)

    if args.mostrar:
        if not os.path.isfile(alvo):
            return _saida({"ok": True, "existe": False, "caminho": alvo,
                           "consultas_autorizadas": PADRAO_CONSULTAS,
                           "rota_gratuita": ROTA_LIVRE,
                           "nota": "sem aval registrado — consulta cadastral PAGA bloqueada (§14); "
                                   f"a rota gratuita `{ROTA_LIVRE}` segue liberada e é a primeira "
                                   "tentativa que o rito manda fazer"})
        try:
            d = json.loads(open(alvo, encoding="utf-8").read())
        except Exception as e:
            return _saida({"ok": False, "caminho": alvo, "erro": f"aval ilegível: {e}"}, 1)
        vale = _s(d.get("session_id")) and d["session_id"].strip() == args.session_id.strip()
        return _saida({"ok": True, "existe": True, "caminho": alvo, "autorizacao": d,
                       "vale_para_esta_sessao": bool(vale),
                       "consultas_autorizadas": (d.get("max_consultas") if vale else PADRAO_CONSULTAS),
                       "rota_gratuita": ROTA_LIVRE,
                       "nota": "" if vale else "aval de OUTRA sessão: o gate o ignora (consulta paga "
                                               "segue bloqueada)"})

    try:
        reg = montar(args.session_id, args.max_consultas, args.max_registros, args.escopo, args.ts,
                     ferramentas=args.ferramentas, alvos=args.alvos)
    except ValueError as e:
        return _saida({"ok": False, "erro": str(e)}, 2)

    try:
        os.makedirs(os.path.dirname(alvo) or ".", exist_ok=True)
        open(alvo, "w", encoding="utf-8").write(json.dumps(reg, ensure_ascii=False, indent=2))
    except OSError as e:
        return _saida({"ok": False, "caminho": alvo, "erro": f"falha ao gravar: {e}"}, 1)

    return _saida({"ok": True, "caminho": alvo, "autorizacao": reg,
                   "nota": "aval REGISTRADO — vale só para esta sessão, para "
                           f"{reg['max_consultas']} consulta(s) PAGA(s), nas ferramentas e alvos "
                           "listados; outra ferramenta, outro alvo ou nova rodada exige novo aval"})


if __name__ == "__main__":
    sys.exit(main())

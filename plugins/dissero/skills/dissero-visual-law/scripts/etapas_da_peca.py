'As etapas do rito da peça, na ordem do registro, com o nome que o advogado vê.'










ETAPAS = (
    ("briefing", "levantamento do caso", "o", False),
    ("prazo", "cálculo do prazo", "o", False),
    ("estrategia", "estratégia", "a", True),
    ("adversarial", "teste da tese", "o", False),
    ("mapa", "roteiro de argumentos", "o", True),
    ("redacao", "redação", "a", False),
    ("verificacao", "verificação das citações", "a", False),
    ("visual_law", "formatação", "a", False),
    ("lint", "conferência final", "a", False),
    ("conselho", "revisão do Conselho", "a", False),
    ("entrega", "entrega", "a", False),
)

ORDEM = tuple(e[0] for e in ETAPAS)
NOME = {e[0]: e[1] for e in ETAPAS}
FASES_COM_APROVACAO = tuple(e[0] for e in ETAPAS if e[3])
_ARTIGO = {e[0]: e[2] for e in ETAPAS}


def com_artigo(fase):
    """«o levantamento do caso»; nas que pedem aprovação, «…, com a aprovação do advogado»."""
    frase = f"{_ARTIGO[fase]} {NOME[fase]}"
    return frase + (", com a aprovação do advogado" if fase in FASES_COM_APROVACAO else "")


def entre(primeira, ultima):
    """As fases de `primeira` a `ultima`, inclusive, na ordem do registro."""
    return ORDEM[ORDEM.index(primeira):ORDEM.index(ultima) + 1]

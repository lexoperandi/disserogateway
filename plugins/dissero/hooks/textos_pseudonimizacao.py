# -*- coding: utf-8 -*-
'textos_pseudonimizacao.py — os textos APROVADOS pelo titular para o alerta e a pergunta de pseudonimização (15/12/2026).'











SHA256_DA_FONTE = 'f75ce1681efb391b5f4ebe0e7c10d94ebc472ca80312829be10affbcdb524938'


EMENDAS = {'TEXTO_3': ('É uma medida que ajuda a observar os princípios da necessidade e da segurança da Lei 13.709/2018 e a cautela',
                       'É a medida que atende aos princípios da necessidade e da segurança da Lei 13.709/2018 e à cautela')}

TEXTO_1 = 'Antes da juntada, registro técnico necessário.\n\nEsta sessão opera em nuvem. Documento aqui juntado é transmitido e processado fora da sua máquina, com os identificadores que contiver. Não há pseudonimização posterior capaz de desfazer essa transmissão.\n\nO tratamento de dados pessoais de clientes, inclusive dados sensíveis na acepção do art. 5º, II, da Lei 13.709/2018, submete-se aos princípios da finalidade, da necessidade e da segurança (art. 6º), e o sigilo profissional impõe cautela adicional: a Recomendação 001/2024 do Conselho Federal da OAB orienta atenção especial a dado que torne o cliente identificável e transparência prévia sobre propósito, limitações e medidas de confidencialidade da ferramenta.\n\nNa sessão local, com a pasta do caso conectada, a pseudonimização ocorre antes da leitura, na sua máquina, e o mapa de correspondência entre pseudônimos e identificadores permanece sob seu controle exclusivo. É a configuração que melhor atende à necessidade e à segurança.\n\nA decisão é sua, como controlador dos dados do seu cliente. Se optar por prosseguir nesta sessão, prosseguimos, com a ciência registrada apenas para este caso. No próximo, o aviso se repete.'

OPCOES_1 = [
    "Prosseguir nesta sessão, ciente",
    "Migrar para sessão local"
]

TEXTO_2 = 'Registro técnico: o documento já foi transmitido a esta sessão em nuvem, com os identificadores que contém. Não é possível pseudonimizar retroativamente o que já foi transmitido, nem assegurar que a exclusão nesta conversa desfaça a transmissão.\n\nÀ luz dos princípios da finalidade, da necessidade e da segurança da Lei 13.709/2018 e da Recomendação 001/2024 do Conselho Federal da OAB, restam duas condutas: migrar para sessão local com pasta conectada, onde a pseudonimização precede a leitura, ou prosseguir neste caso, com ciência registrada apenas para ele.'

OPCOES_2 = [
    "Prosseguir neste caso, ciente",
    "Migrar para sessão local"
]

TEXTO_3 = 'Antes da leitura, cabe a pseudonimização dos identificadores desta peça, executada localmente, na sua máquina. É uma medida que ajuda a observar os princípios da necessidade e da segurança da Lei 13.709/2018 e a cautela com dado identificável da Recomendação 001/2024 do Conselho Federal da OAB.\n\nO mapa de correspondência fica sob seu controle exclusivo, e a reidentificação, se houver, ocorre somente antes da redação e com sua autorização. A escolha vale apenas para este caso.'

OPCOES_3 = [
    "Pseudonimizar antes de ler",
    "Ler sem pseudonimizar"
]

TEXTO_4 = 'Prosseguindo em nuvem neste caso, conforme sua decisão registrada.'

REGRAS = [
    "Escolha nomeada pelo advogado nunca é reperguntada no caso.",
    "Caso novo pergunta de novo; nenhuma preferência permanente é gravada.",
    "Nunca prometer pseudonimizar documento que já subiu, nem que apagar desfaz o envio.",
    "O texto não afirma violação de LGPD; fundamenta a recomendação na Lei 13.709/2018 e na Recomendação 001/2024 da OAB e deixa a decisão com o advogado, controlador dos dados do cliente."
]

DEFESA = 'É pseudonimização, e o nome é de propósito. Anonimização, na Lei 13.709/2018, é o tratamento pelo qual o dado perde a possibilidade de associação ao titular (art. 5º, III e XI). Aqui não é isso que acontece: os identificadores são substituídos por pseudônimos e o mapa de correspondência continua existindo, sob seu controle exclusivo, para a reidentificação antes da redação. Dado pseudonimizado continua sendo dado pessoal (art. 13, § 4º; dado anonimizado só sai da lei pelo art. 12), e é exatamente por isso que o produto não promete anonimato: promete redução de exposição com reversibilidade controlada pelo advogado. Chamar de anonimização seria prometer mais do que a técnica entrega.'


def com_opcoes(texto, opcoes):
    """O texto seguido das opções em lista, como o advogado as vê."""
    return texto + "\n\nOpções:\n" + "\n".join("- " + o for o in opcoes)

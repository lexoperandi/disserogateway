# Segunda checagem gratuita de segurança

Decisão de Bruno em 2026-12-26: segunda checagem gratuita no CI, além da
existente, nos 7 repos relevantes. Piloto provado no hub#11; replicação para disserogateway.

## O que roda

`bash scripts/segunda-checagem.sh .` — três ferramentas públicas, sem
conta, sem chave, sem gasto:

| Ferramenta | Papel | Versão pinada |
|---|---|---|
| Opengrep | código (SAST), regras locais em `.opengrep/regras.yml` | v2.2.0 |
| Trivy | dependência vulnerável + configuração, HIGH/CRITICAL | v0.77.0 |
| Gitleaks | segredo no código, sempre redigido | v8.30.1 |

Versões conferidas à mão em 2026-12-26 contra os assets oficiais; o
script baixa o binário pinado e **recusa executar se o sha256 divergir**.
Atualizar versão é código novo: conferir hash de novo antes de valer.
Regra do Opengrep é local e pinada no repo; nada de baixar regra de
registro, que muda sem revisão.

Log nunca imprime segredo: Gitleaks roda com `--redact=100` e o resumo
mostra só regra, arquivo e linha. Saída: 0 limpo, 1 achado, 2 erro de
ferramenta/download.

## Quando roda

Piloto dormente: o workflow só tem `workflow_dispatch`, respeitando a
contenção do GitHub Actions até 01/01/2027 e o CircleCI sem créditos até
11/01/2027. Promoção a `pull_request` só após a virada do ciclo, sob o
teto de minutos por repo/dia da vigia, ou ao CircleCI quando ele voltar
como primário — um CI ativo por função, nunca dois.

## Replicação

Provado o piloto (achado plantado pego, log sem segredo), replicar os
quatro arquivos — script, regras, workflow, este documento — nos demais
repos, ajustando só as regras ao idioma de cada um. Merge e deploy
seguem gates de Bruno.

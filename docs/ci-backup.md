# Backup de CI — disserogateway

Reserva de CI implantada em 2026-12-21, na política de backup dos 7 repos
da esteira (CircleCI sem créditos até 2027-01-11): um CI ativo por função,
reserva dormente provada antes da crise, teto duro de franquia. Este
documento registra a classificação deste repo, como ativar a reserva e
como voltar atrás.

## Natureza confirmada do repo (2026-12-21)

**Este repo não é um Worker e não tem deploy automatizado.** Conferido na
`main`: não há `wrangler.toml`/`wrangler.jsonc`, `package.json`,
`.circleci/` nem suíte de testes. É o **catálogo público de distribuição
do plugin Dissero** (marketplace do Claude): `plugins/dissero/` contém os
arquivos gerados da distribuição (versão 3.8.4 na conferência), mais
`.claude-plugin/marketplace.json`, `README.md`, `LICENSE`, `SECURITY.md`
e a política de domínios em `.dominios/`. A "entrega" é a publicação dos
arquivos na `main` — merge é gate humano, nenhum workflow publica nada.

Consequência para a política: **Cloudflare Workers Builds não serve para
nenhuma função deste repo** (não há Worker para build/deploy) e não deve
ser conectado. Não há comando de build/deploy do Workers Builds a
configurar aqui; se um dia este repo ganhar um Worker, a classificação é
refeita pela árvore de decisão da política antes de conectar qualquer
coisa à Cloudflare.

## Função → reserva

| Função | Primário hoje | Reserva | Estado da reserva |
|---|---|---|---|
| Conferência de domínios (`.dominios/verificar.mjs`) | GitHub Actions `dominios.yml`, ativo em push na `main`, PR e `workflow_dispatch` | O próprio Actions já é o primário; não há CircleCI neste repo | — |
| Verificação de integridade do catálogo (manifestos, versão, fileset) | Nenhum CI (conferência manual na origem da distribuição) | GitHub Actions `ci-backup.yml` | **Dormente**: só `workflow_dispatch` |
| Publicação da distribuição | Merge humano na `main` (gate) | Nenhuma — reserva nunca publica | — |
| Build/deploy de Worker | Não existe neste repo | Workers Builds **não se aplica** | Não conectar |

Um CI ativo por função: o `ci-backup.yml` não dispara em push/PR, então
não duplica o `dominios.yml`; ele repete a conferência de domínios apenas
quando acionado manualmente como reserva/simulado, junto das conferências
de catálogo que o workflow ativo não faz.

## O que a reserva verifica

`.github/workflows/ci-backup.yml`, job único em `ubuntu-latest`
(só Linux), `timeout-minutes: 10`, `concurrency` com cancelamento de
execução superada na mesma ref, `permissions: contents: read` e checkout
fixado por SHA com `persist-credentials: false` (mesmo pin do
`dominios.yml`). Sem segredo algum: nenhum passo precisa de credencial.

1. `node .dominios/verificar.mjs` — a verificação real já existente
   neste repo, idêntica à do workflow ativo.
2. Manifestos JSON válidos (`.claude-plugin/marketplace.json`,
   `.dominios/politica.json` e, no plugin, `casca.json`, `fileset.json`,
   `plugin.json`, `.mcp.json`, `hooks/hooks.json`), versão do
   marketplace igual à do `plugin.json`, `source` apontando para
   `plugins/dissero`, e `fileset.json` correspondendo exatamente aos
   arquivos presentes em `plugins/dissero/` (sem faltante, sem extra,
   sem duplicado).

O workflow **não executa código do plugin** (hooks/skills): são arquivos
gerados da distribuição e a suíte deles vive na origem, fora deste repo.
Sem dependências para instalar (não há `package.json`/lockfile), não há
cache de dependências a configurar — cache sem dependência só queimaria
minutos; se um dia houver dependência, o cache entra junto dela.

## Ativação

A reserva já nasce dormente e a ativação não exige gate novo dentro da
política (crise de CI, simulado mensal de paridade ou conferência de uma
publicação). Merge deste workflow e qualquer publicação continuam gates
humanos, como sempre.

```bash
# Disparar a verificação de reserva na main:
gh workflow run ci-backup.yml --repo lexoperandi/disserogateway --ref main

# Acompanhar a execução:
gh run list --repo lexoperandi/disserogateway --workflow ci-backup.yml --limit 5
gh run watch --repo lexoperandi/disserogateway
```

Observação: workflow só com `workflow_dispatch` só aparece para disparo
depois de estar na branch padrão — a primeira execução de prova é,
portanto, logo após o merge, e é ela que fecha o critério de paridade
desta reserva. Antes disso, a verificação é a conferência local do YAML
e do script embutido, registrada no PR que implantou este documento.

Se a reserva precisar virar verificação de PR por um período (por
exemplo, `dominios.yml` quebrado), a troca é: adicionar o gatilho
`pull_request` ao `ci-backup.yml` em PR próprio **e** desligar/ajustar o
workflow que ela substitui na mesma mudança, para nunca haver dois CIs
ativos na mesma função nem check obrigatório esperando um CI morto.

## Checks obrigatórios

Conferido em 2026-12-21 via API: a `main` é protegida, mas **não há
required status check** configurado — nenhum PR fica travado esperando
check de CI, e ativar/desativar a reserva não exige trocar check
obrigatório. Se um check obrigatório for criado no futuro, ele deve
nomear o workflow ativo da função (`dominios.yml` hoje), e a troca para
a reserva passa a incluir a troca do check exigido, na mesma mudança.

## Orçamento

- GitHub Actions: franquia de 2.000 min/mês da política, teto duro,
  alerta em 70%/90%, excedente só com gate. Este workflow é um job Linux
  curto (timeout de 10 min, sem instalação de dependência): cada disparo
  consome poucos minutos, e dormente ele consome zero.
- Workers Builds: 6.000 min/mês incluídos no Workers Paid — **não
  consumidos por este repo**, porque não há Worker aqui. Nada a
  configurar nem a vigiar nesta frente.
- Prioridade em escassez (política): entrega de produção > verificação
  de PR de correção > verificação de rotina/simulado. O simulado mensal
  deste repo é o primeiro a esperar se os minutos apertarem.

## Rollback

- Reserva não serve mais ou deu problema: reverter o PR que a implantou
  (remove `ci-backup.yml` e este documento) ou desabilitar o workflow em
  Actions → "CI backup (verificação)" → Disable workflow. Como ela é
  dormente e só lê o repo, não há entrega no meio para perder nem estado
  para desfazer.
- Voltar ao estado anterior não envolve CircleCI (nunca houve neste
  repo) nem Cloudflare (nada foi conectado): o primário continua sendo o
  `dominios.yml` ativo e o merge humano como publicação.
- Nenhum segredo foi criado para esta reserva, então não há segredo a
  revogar no rollback.

## Lacunas conhecidas

- **Sem suíte de testes neste repo**: a reserva verifica domínios e
  integridade do catálogo; comportamento do plugin (hooks/skills) só é
  provado na origem da distribuição, fora daqui. Não inventar suíte
  neste repo para "completar" o backup.
- **Prova de execução pendente do merge**: `workflow_dispatch` só roda
  após o workflow estar na `main`; a primeira execução verde pós-merge é
  o fechamento da paridade, não este PR.
- **Publicação sem automação**: se a publicação da distribuição um dia
  for automatizada, ela nasce com a própria classificação função →
  reserva e aprovação humana embutida — fora do escopo desta reserva,
  que nunca publica.

## Frente B — pesado na VPS, hosted só leve (2026-12-29)

Redesenho de CI aprovado por Bruno: a verificação pesada deste repo
(`ci-backup.yml`) passa a mirar o runner efêmero isolado da VPS, label
`disserogateway-suites-vps` (JIT de uso único mintado fora da VPS, workspace destruído,
sem token residente, egresso por allowlist, sem rota para
hospedeiro/tailnet — mesmo rito provado do Fons/OpenWA). Hosted fica
só com check leve; sem runner da VPS o job espera, nunca cai para
hospedado sozinho.

Allowlist fechada, sem dispatch solto: só `workflow_dispatch` pelo
orquestrador da esteira (fila única, Frente A no lexops-alerts),
repo `lexoperandi/disserogateway`, workflow `ci-backup.yml`, ator `brunoflma` e SHA
exato (`expected_sha` obrigatório, conferido contra `github.sha` no
job). PR e fork nunca ganham runner; nenhum segredo novo, nenhum
deploy, nenhum gasto, nenhum check obrigatório alterado por esta
mudança.

Gates antes de valer (Bruno): merge deste PR; habilitar a entrada
deste repo na allowlist do orquestrador/validador da VPS com a
allowlist de egresso própria conferida; prova de isolamento e um run
real verde no SHA exato com runners de volta a zero; religar o
workflow (hoje `disabled_manually` na contenção do Actions).
Rollback: voltar `runs-on` para hospedado por PR (merge é gate) ou
desabilitar a entrada na allowlist — o job volta a esperar sem
executar na VPS.

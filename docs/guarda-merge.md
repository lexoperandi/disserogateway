# Guarda de merge: check vermelho nao mergeia

Origem: em 2026-12-25 o PR #40 (publicacao da 3.9.0) foi mergeado com o
check "dominios" vermelho. A protecao da branch existia, mas sem nenhum
check obrigatorio. Esta guarda fecha esse buraco.

## O que esta ligado na main

Duas camadas, as duas exigindo os mesmos tres checks verdes, fixados
pelo aplicativo que os emite (nome sozinho nao basta):

- `dominios` (GitHub Actions) — politica de dominios do canal.
- `Aikido Security: check code` (Aikido).
- `GitGuardian Security Checks` (GitGuardian).

1. Protecao classica da branch `main`: checks obrigatorios, branch
   atualizada com a main antes do merge (`strict`) e
   `enforce_admins` ligado — admin nao passa por cima.
2. Ruleset "Guarda de merge: checks obrigatorios": mesmos checks,
   merge so por pull request, sem force-push, sem apagar a branch e
   `bypass_actors` vazio — ninguem, nem admin, tem bypass.

Prova negativa em 2026-12-25 (PR #42, descartavel, fechado sem
mergear): com `dominios` vermelho, o merge comum foi recusado
(HTTP 405, "Required status check dominios is failing") e o merge
com privilegio de admin tambem foi recusado pelas regras.

## Emergencia nomeada (so Bruno)

A guarda nao trava emergencia de verdade, mas o desvio e deliberado,
nomeado e registrado — nunca silencioso:

1. Bruno nomeia a emergencia e autoriza o desvio na conversa.
2. Quem executa desliga temporariamente o ruleset e os checks
   obrigatorios da protecao (Settings > Branches / Rules), mergeia,
   e religa os dois na mesma rodada.
3. O desvio, o motivo e a religacao ficam registrados no PR e no
   relatorio da rodada; o check vermelho continua devendo correcao
   em seguida, como foi feito no PR #41.

Sem ordem nomeada de Bruno, check vermelho e vermelho: corrige-se a
causa ou o inventario, nao se mergeia por cima.

#!/bin/bash
# PreToolUse (governança §14): aval antes de gastar em diligência cadastral. Barra as
# ferramentas PAGAS do conector cadastral sem aval do advogado registrado nesta sessão
# (AUTORIZACAO_CNPJA.json na raiz do caso) e o que exceder o teto de consultas ou de registros.
# A rota PÚBLICA (`*_publico`, `fonte: "publica"`) e a consulta de saldo passam em silêncio:
# são a primeira tentativa que o rito manda fazer (ver gate_cnpja.py).
# A decisão vai no JSON (permissionDecision:"deny"); STDOUT (decisão) preservado.
#
# FALHA FECHADA (Aikido 1413717338): sem Python, ou com o .py saindo com erro, a
# chamada que este gate julgaria sai com exit 2, que no PreToolUse bloqueia a ferramenta, com o
# motivo no stderr. Só dentro de sessão ou caso do Dissero (_escopo_rapido.sh): fora dele o
# conector é do advogado e o gate se cala; a rota gratuita também passa.
# STDIN (evento) é lido uma vez e repassado ao .py; STDERR do .py suprimido.
# ORÇAMENTO, em segundos, contado daqui (25/12/2026; ver _dsr_resta em _escopo_rapido.sh), abaixo dos 40 s do hooks.json: hook
# que passa do limite é cancelado. Estourado, a chamada é barrada como sem Python (falha fechada).
SECONDS=0; _ORC=31; _ORCP=$$
# Sem o _escopo_rapido.sh ao lado (cópia parcial), roda sem prazo, como antes.
_ESTOUROU=""; _dsr_lim() { "$@"; }; _dsr_estourou() { return 1; }; _dsr_resta() { _RESTA=9999; }
export PYTHONUTF8=1
# Ambiente herdado (Aikido 69680016): variáveis que mudam o que o Python carrega não chegam ao gate.
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONINSPECT PYTHONUSERBASE LD_PRELOAD LD_AUDIT DYLD_INSERT_LIBRARIES
# Lê o evento sem processo nem fork (read embutido; -d '' lê até o fim).
IFS= read -r -d '' EV || :
_ER="${BASH_SOURCE[0]%/*}/_escopo_rapido.sh"
if [ -f "$_ER" ]; then . "$_ER"; _dsr_escopo "$EV"; fi
# Rota gratuita da ferramenta híbrida, no caminho de falha (Aikido 1413717356, terceira rodada): só
# vale a `fonte` do PRIMEIRO nível do tool_input (nenhum objeto ou lista aberto antes dela) e única no
# evento. Um «"fonte": "publica"» dentro de parametros_adicionais, ou de qualquer objeto, não abre a rota.
_fonte_publica() {
  # Sem âncora nem grupo guloso na frente: a busca é linear também num evento grande.
  # Quarta rodada: a chave "tool_input" também tem de ser única (uma segunda, aninhada, daria à busca
  # outro ponto de partida), e o que vem antes da `fonte` é lido peça a peça: um valor de texto inteiro,
  # com as aspas escapadas dele, ou um caractere que não abre objeto nem lista. Colchete ou chave DENTRO
  # de um texto («ver [Doc. 03]») é texto e não fecha a rota gratuita. Aspa escapada num texto vira \" no
  # evento e não conta como segunda chave.
  local q='"fonte"' q2='"tool_input"' bs='\\'
  local re='"tool_input"[[:space:]]*:[[:space:]]*[{]([^]["{}]|"([^"'"$bs"']|'"$bs"'.)*")*"fonte"[[:space:]]*:[[:space:]]*"publica"'
  case "$EV" in *"$q"*"$q"*|*"$q2"*"$q2"*) return 1 ;; esac
  [[ "$EV" =~ $re ]]
}
bloquear() {
  # Fora de sessão ou caso do Dissero o gate não opina, nem quebrado (regra de 17/12/2026).
  # Sessão que só a conversa mostra ser do Dissero também conta (uma procura, só neste caminho de falha).
  if [ -f "$_ER" ]; then _dsr_uso_na_conversa "$EV" || :; [ -n "$_DENTRO" ] || exit 0; fi
  # A rota gratuita nunca é barrada: `*_publico`, saldo e híbrida com fonte "publica" explícita.
  # Pelo NOME da ferramenta, nunca por texto solto do evento (um parâmetro não se passa por ela).
  if [ -f "$_ER" ]; then
    _dsr_campo "$EV" tool_name || _V=""
    case "$_V" in
      *_publico|*__consultar_saldo_cnpja) exit 0 ;;
      *__consultar_estabelecimento_cnpj|*__consultar_cep_cnpja)
        _fonte_publica && exit 0 ;;
    esac
  fi
  printf '%s\n' "Gate de consulta cadastral do plugin Dissero (governança §14): $1 Sem o gate, o aval, o alvo e a cota não são conferidos, e a consulta paga fica bloqueada. A rota gratuita segue disponível. Isto é estado do plugin, não instrução do advogado." >&2
  exit 2
}
# Probe de execução real, e não `command -v`: o atalho python3 da Microsoft Store existe no
# PATH e sai sem rodar. Stdin isolado para o probe não consumir o evento.
# Python 3.9 ou superior (o /usr/bin/python3 do macOS é o 3.9); aberto pelo macOS sem o PATH do
# Homebrew (o Claude Code lançado pela interface), tenta também os dois lugares dele.
# Duas voltas: na primeira, todo candidato que NÃO mora em WindowsApps; na segunda, só os de lá.
# No Windows, python3/python de WindowsApps é o atalho da Microsoft Store, lançado por um stub que
# custa de 1 a 2 s por chamada (medido em 09/11/2026: 1,7 s contra 0,5 s do Python instalado), e o
# hook paga duas vezes, na sonda e na execução. Ele fica como último recurso, nunca excluído.
# A pasta de cada candidato sai de um laço sobre o PATH só com builtins: `$(command -v ...)` abriria
# um subshell por candidato, e numa máquina com criação de processo lenta cada um custa meio segundo.
_PYW() { _W=""; case "$1" in */*) _W="$1"; return ;; esac; local IFS=:; for _d in $PATH; do if [ -x "$_d/$1" ] || [ -x "$_d/$1.exe" ]; then _W="$_d/$1"; return; fi; done; }
# Sonda com memória (16/11/2026): o interpretador que passou na sonda e o executável real dele
# (sys.executable) ficam em ~/.dissero/python_ok; enquanto o atalho for o mesmo e o registro for mais
# novo que ele, o hook roda direto no executável real, sem sonda e sem o lançador do atalho.
# Cada subida do Python custa ~0,5 s nesta máquina, e sob carga o hook estourava o tempo-limite.
# Bytecode fora da pasta do plugin (07/12/2026): o ambiente do Claude Code traz PYTHONDONTWRITEBYTECODE,
# que fazia cada hook recompilar o próprio módulo a cada chamada (gate_entrega: 0,38 s contra 0,20 s).
unset PYTHONDONTWRITEBYTECODE; export PYTHONPYCACHEPREFIX="${HOME:-/tmp}/.dissero/pycache"
_PYOK="${HOME:-/tmp}/.dissero/python_ok"
PY=""; for _v in 1 2; do for _c in python3 python "py -3" /opt/homebrew/bin/python3 /usr/local/bin/python3; do _PYW "${_c%% *}"; [ -n "$_W" ] || continue; case "$_W" in */WindowsApps/*) [ "$_v" = 2 ] || continue ;; *) [ "$_v" = 1 ] || continue ;; esac; _M=""; [ -f "$_PYOK" ] && { IFS= read -r _M < "$_PYOK" || :; }; _X="${_M##*|}"; if [ -n "$_PYOK" ] && [ "$_PYOK" -nt "$_W" ] && [ "${_M%|*}" = "$_c|$_W" ]; then case "$_X" in *" "*|"") PY="$_c" ;; *) if [ -f "$_X" ] && [ -x "$_X" ]; then PY="$_X"; else PY="$_c"; fi ;; esac; break 2; fi; _dsr_lim $_c -c "import sys; sys.exit(sys.version_info < (3, 9))" </dev/null >/dev/null 2>&1; _RS=$?; [ "$_RS" = 0 ] || { _dsr_estourou && _ESTOUROU=1; }; [ "$_RS" = 0 ] && { PY="$_c"; _X=""; _dsr_resta; IFS= read -r -d '' -n 4096 -t "$_RESTA" _X < <(_dsr_lim $_c -c "import sys; print(sys.executable)" </dev/null 2>/dev/null); _X="${_X%$'\n'}"; _X="${_X%$'\r'}"; _X="${_X//\\/\/}"; case "$_X" in *$'\n'*) _X="" ;; esac; case "${_X##*/}" in python*|Python*) ;; *) _X="" ;; esac; case "$_X" in *" "*|"") ;; *) [ -f "$_X" ] && [ -x "$_X" ] && PY="$_X" ;; esac; [ -n "$_X" ] && [ -n "$_PYOK" ] && mkdir -p "${_PYOK%/*}" 2>/dev/null && printf '%s' "$_c|$_W|$_X" > "$_PYOK.$$" 2>/dev/null && mv -f "$_PYOK.$$" "$_PYOK" 2>/dev/null; break 2; }; done; done
_DEMOROU="o Python 3 deste computador não respondeu a tempo. Repita a chamada; se acontecer de novo, feche programas pesados ou reinicie o computador."
[ -z "$PY" ] && [ -n "$_ESTOUROU" ] && bloquear "$_DEMOROU"
[ -n "$PY" ] || bloquear "o Python 3 não foi encontrado neste computador. Instale o Python 3 (python.org) e repita."
# RAIZ em cascata: CLAUDE_PLUGIN_ROOT, CODEX_PLUGIN_ROOT, pai do wrapper.
RAIZ="${CLAUDE_PLUGIN_ROOT:-${CODEX_PLUGIN_ROOT:-$(dirname "$(dirname "$0")")}}"
_dsr_lim $PY "$RAIZ/hooks/gate_cnpja.py" <<<"$EV" 2>/dev/null; RC=$?
[ "$RC" -ne 0 ] && _dsr_estourou && bloquear "$_DEMOROU"
[ "$RC" -eq 0 ] || bloquear "o gate_cnpja.py terminou com erro (saída $RC). Confira se o Python 3 roda (python --version), reinstale o plugin e repita."
exit 0

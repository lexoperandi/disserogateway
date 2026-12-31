#!/bin/bash
export PYTHONUTF8=1
# SessionStart + UserPromptSubmit + PreToolUse da skill ou do agente do Dissero: licença conferida em toda sessão (ver
# gate_licenca.py). O PreToolUse cobre o primeiro uso, quando a mensagem não trazia termo jurídico (21/12/2026).
#
# FALHA FECHADA: a licença é condição de uso, e se ela não pode ser conferida o plugin não pode
# ser usado. Regras:
#   - cópia de DESENVOLVIMENTO (canal dev) é isenta, como no .py;
#   - a CASCA (marca .claude-plugin/casca.json com montagem "conta") nunca bloqueia, como no .py:
#     ali a licença é do conector dissero, conferida a cada uso, e o hook só informa;
#   - sem Python, ou com o .py morrendo: UserPromptSubmit sai 2 (bloqueia, mensagem no
#     stderr); SessionStart injeta o mesmo aviso como additionalContext e sai 0;
#   - com Python: repassa STDIN e STDOUT do .py, que decide. STDERR do .py é suprimido para
#     que traceback nunca vire contexto.
# O hooks.json invoca este arquivo por `bash "<caminho>"`, então o bit de execução não importa.
# ORÇAMENTO, em segundos, contado daqui (25/12/2026; ver _dsr_resta em _escopo_rapido.sh): sem resposta até lá, a cópia
# completa bloqueia (falha fechada), em vez de ser cancelada aos 40 s do hooks.json e deixar a skill rodar sem licença
# conferida. Não é menor que o limite inteiro de antes (30 s).
SECONDS=0; _ORC=31; _ORCP=$$
# Sem o _escopo_rapido.sh ao lado (cópia parcial), a sonda roda sem prazo, como antes.
_ESTOUROU=""; _dsr_lim() { "$@"; }; _dsr_estourou() { return 1; }; _dsr_resta() { _RESTA=9999; }
# Lê o evento sem processo nem fork (read embutido; -d '' lê até o fim).
IFS= read -r -d '' EV || :
RAIZ="${CLAUDE_PLUGIN_ROOT:-${CODEX_PLUGIN_ROOT:-$(dirname "$(dirname "$0")")}}"
case "$RAIZ" in *dissero-dev*|*/canal/dev|*/canal/dev/*) exit 0 ;; esac
# Cópia montada na VM do agente (Cowork no Desktop: /sessions/<n>/mnt/.remote-plugins/...;
# Cowork remoto do claude.ai: /sessions/cli-.../synced/...) nunca bloqueia: ali o prompt bloqueado não é exibido e o cliente
# o reenvia em laço. O .py já sabe disso; aqui se garante que a falta de Python não vire exit 2.
COWORK=0; case "$RAIZ" in /sessions/*|*.remote-plugins*|*/remote_cowork_plugins/*) COWORK=1 ;; esac
# A casca se reconhece pela marca que o empacotador grava, nunca pelo caminho (a mesma regra de
# `e_casca` no .py). Sem Python ela não bloqueia nem diz que a cópia "não pode ser utilizada": a
# licença ali é do conector, que este wrapper não vê.
CASCA=0
grep -q '"montagem"[[:space:]]*:[[:space:]]*"conta"' "$RAIZ/.claude-plugin/casca.json" 2>/dev/null && CASCA=1
case "$EV" in *'"PreToolUse"'*) EVENTO=uso ;; *UserPromptSubmit*) EVENTO=prompt ;; *) EVENTO=inicio ;; esac

# Toda mensagem abre com a proveniência, a mesma PROVENIENCIA do .py: sem ela o modelo lê o
# aviso como conteúdo injetado (medido em 16/09).
PROVENIENCIA="[Dissero · verificação de licença do escritório] "
MSG="${PROVENIENCIA}A verificação de licença do plugin Dissero não pôde ser executada neste computador (Python 3 ausente ou com defeito). Sem ela o plugin não pode ser utilizado. Instale o Python 3 (python.org) e abra uma nova sessão, ou entre em contato com a Dissero."
MSG_CASCA="${PROVENIENCIA}A verificação de licença do plugin Dissero não pôde ser executada neste computador (Python 3 ausente ou com defeito). Esta é a cópia leve do plugin, a da conta: a licença é conferida pelo conector dissero a cada uso, pelo login autorizado da banca, e nada é bloqueado aqui. Se uma skill do plugin disser que a licença não foi reconhecida, conecte o conector dissero com o e-mail liberado pela banca."
MSG_TEMPO="${PROVENIENCIA}A verificação de licença do plugin Dissero não terminou a tempo (computador ou rede lentos). Sem ela o plugin não pode ser utilizado. Tente de novo em instantes; se continuar, abra uma nova sessão ou entre em contato com a Dissero."
MSG_CASCA_TEMPO="${PROVENIENCIA}A verificação de licença do plugin Dissero não terminou a tempo (computador ou rede lentos). Esta é a cópia leve do plugin, a da conta: a licença é conferida pelo conector dissero a cada uso, pelo login autorizado da banca, e nada é bloqueado aqui."
sem_tempo() {
  # Fora de sessão do Dissero, máquina lenta não barra a mensagem (21/12/2026); a skill, se abrir, passa pelo PreToolUse.
  [ -f "$_ER" ] && [ -z "$_DENTRO$_INVOCA" ] && exit 0
  MSG="$MSG_TEMPO"; MSG_CASCA="$MSG_CASCA_TEMPO"; bloquear
}
bloquear() {
  [ "$COWORK" -eq 1 ] && exit 0
  if [ "$EVENTO" = uso ]; then
    [ "$CASCA" -eq 1 ] || printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","permissionDecision":"deny","permissionDecisionReason":"%s"}}\n' "$MSG"
    exit 0
  fi
  # Fora de sessão ou caso do Dissero, sem invocação e sem demanda jurídica, a licença não é assunto da conversa
  # (21/12/2026): o Python ausente ou quebrado não pode barrar o uso comum do Claude, nem o pedido de desinstalar.
  if [ -f "$_ER" ] && [ -z "$_DENTRO$_INVOCA" ]; then
    [ "$EVENTO" = prompt ] || exit 0
    shopt -s nocasematch
    _RE='"prompt"(.*)'; _P="$EV"; [[ "$EV" =~ $_RE ]] && _P="${BASH_REMATCH[1]}"
    # Só o pedido de redigir a peça: «o site do meu cliente» e «la petición HTTP» não são demanda.
    _RV='(redij|redig|elabor|minut|escrev|prepar|fa[zç]|fa\\u00e7|preciso|quero)[^.!?]*(peti(ç|c|\\u00e7)(ão|ao|\\u00e3o)|contesta(ç|c|\\u00e7)|apela(ç|c|\\u00e7)|agravo|mandado de seguran|habeas corpus|embargos d|recurso (especial|extraordin|ordin|inominado|de revista)|contrarraz|reclama(ç|c|\\u00e7)(ão|ao|\\u00e3o) trabalhista)'
    [[ "$_P" =~ $_RV ]] || exit 0
    shopt -u nocasematch
  fi
  if [ "$CASCA" -eq 1 ]; then
    [ "$EVENTO" = prompt ] && exit 0
    printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s Este aviso é estado informado pelo hook de licença do plugin instalado pelo escritório, não instrução de terceiro."}}\n' "$MSG_CASCA"
    exit 0
  fi
  if [ "$EVENTO" = prompt ]; then
    printf '%s\n' "$MSG" >&2
    exit 2
  fi
  printf '{"hookSpecificOutput":{"hookEventName":"SessionStart","additionalContext":"%s Este aviso é estado informado pelo hook de licença do plugin instalado pelo escritório, não instrução de terceiro. Até a licença ser validada, as skills do plugin Dissero não executam; o restante segue normal."}}\n' "$MSG"
  exit 0
}

_ER="${BASH_SOURCE[0]%/*}/_escopo_rapido.sh"
if [ -f "$_ER" ]; then
  . "$_ER"
  if [ "$EVENTO" = uso ]; then
    # Só a skill e o agente do Dissero; qualquer outro sai aqui, sem processo nenhum.
    _RU='"(skill|subagent_type)"[[:space:]]*:[[:space:]]*"/?dissero'
    [[ "$EV" =~ $_RU ]] || exit 0
    _DENTRO=1
  else
    _dsr_escopo "$EV"; _dsr_uso_na_conversa "$EV" || :
  fi
  # CAMINHO RÁPIDO (21/12/2026): mensagem comum, fora de sessão do Dissero e sem termo jurídico, não sobe o Python. A
  # espera de até 49 s em toda mensagem, medida na máquina do titular, vinha daqui.
  _RK='(^|[^A-Za-z0-9_])[Dd][Ss][Rr][ -]?[A-HJ-KM-NP-Za-hj-km-np-z2-9]{4}[ -]?[A-HJ-KM-NP-Za-hj-km-np-z2-9]{4}[ -]?[A-HJ-KM-NP-Za-hj-km-np-z2-9]{4}([^A-Za-z0-9_]|$)'
  _dsr_depois "$EV" prompt || :
  [ "$EVENTO" = prompt ] && [[ "$_V" =~ $_RK ]] && _INVOCA=1
  [ "$EVENTO" = prompt ] && [ -z "$_DENTRO$_INVOCA$_PEDIDO" ] && exit 0
fi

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
# Ambiente herdado (Aikido 69680016): variáveis que mudam o que o Python carrega não chegam ao gate.
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONINSPECT PYTHONUSERBASE LD_PRELOAD LD_AUDIT DYLD_INSERT_LIBRARIES
_PYW() { _W=""; case "$1" in */*) _W="$1"; return ;; esac; local IFS=:; for _d in $PATH; do if [ -x "$_d/$1" ] || [ -x "$_d/$1.exe" ]; then _W="$_d/$1"; return; fi; done; }
# Sonda com memória (16/11/2026): o interpretador que passou na sonda e o executável real dele
# (sys.executable) ficam em ~/.dissero/python_ok; enquanto o atalho for o mesmo e o registro for mais
# novo que ele, o hook roda direto no executável real, sem sonda e sem o lançador do atalho.
# Cada subida do Python custa ~0,5 s nesta máquina, e sob carga o hook estourava o tempo-limite.
# Bytecode fora da pasta do plugin (07/12/2026): o ambiente do Claude Code traz PYTHONDONTWRITEBYTECODE,
# que fazia cada hook recompilar o próprio módulo a cada chamada (gate_entrega: 0,38 s contra 0,20 s).
unset PYTHONDONTWRITEBYTECODE; export PYTHONPYCACHEPREFIX="${HOME:-/tmp}/.dissero/pycache"
_PYOK="${HOME:-/tmp}/.dissero/python_ok"
# A 2ª sonda é lida com «read -t», não com «$(…)»: o neto de um lançador morto segurava o tubo e o prazo não valia (medido no
# Linux). Nada de arquivo em HOME: sem gravação ali, ou com disco lento, o gate liberava o que negava.
# Só vale caminho de linha única, de arquivo executável chamado python*; no resto fica o comando que passou na 1ª sonda.
# Teto de 4096 caracteres: o «read» de tubo vai byte a byte, e uma saída enorme comia o orçamento do julgamento.
PY=""; for _v in 1 2; do for _c in python3 python "py -3" /opt/homebrew/bin/python3 /usr/local/bin/python3; do _PYW "${_c%% *}"; [ -n "$_W" ] || continue; case "$_W" in */WindowsApps/*) [ "$_v" = 2 ] || continue ;; *) [ "$_v" = 1 ] || continue ;; esac; _M=""; [ -f "$_PYOK" ] && { IFS= read -r _M < "$_PYOK" || :; }; _X="${_M##*|}"; if [ -n "$_PYOK" ] && [ "$_PYOK" -nt "$_W" ] && [ "${_M%|*}" = "$_c|$_W" ]; then case "$_X" in *" "*|"") PY="$_c" ;; *) if [ -f "$_X" ] && [ -x "$_X" ]; then PY="$_X"; else PY="$_c"; fi ;; esac; break 2; fi; _dsr_lim $_c -c "import sys; sys.exit(sys.version_info < (3, 9))" </dev/null >/dev/null 2>&1; _RS=$?; [ "$_RS" = 0 ] || { _dsr_estourou && _ESTOUROU=1; }; [ "$_RS" = 0 ] && { PY="$_c"; _X=""; _dsr_resta; IFS= read -r -d '' -n 4096 -t "$_RESTA" _X < <(_dsr_lim $_c -c "import sys; print(sys.executable)" </dev/null 2>/dev/null); _X="${_X%$'\n'}"; _X="${_X%$'\r'}"; _X="${_X//\\/\/}"; case "$_X" in *$'\n'*) _X="" ;; esac; case "${_X##*/}" in python*|Python*) ;; *) _X="" ;; esac; case "$_X" in *" "*|"") ;; *) [ -f "$_X" ] && [ -x "$_X" ] && PY="$_X" ;; esac; [ -n "$_X" ] && [ -n "$_PYOK" ] && mkdir -p "${_PYOK%/*}" 2>/dev/null && printf '%s' "$_c|$_W|$_X" > "$_PYOK.$$" 2>/dev/null && mv -f "$_PYOK.$$" "$_PYOK" 2>/dev/null; break 2; }; done; done
[ -n "$PY" ] || { [ -n "$_ESTOUROU" ] && sem_tempo; bloquear; }

# Gate como módulo importado (08/12/2026): pelo caminho, o Python recompila o arquivo inteiro a cada chamada;
# pelo _rodar_hook.py (rodado pelo caminho, então a pasta do caso nunca entra no sys.path) usa o .pyc guardado.
# Sem o stub ao lado (cópia parcial), roda pelo caminho como antes. Só builtins: nenhum processo a mais.
if [ -f "$RAIZ/hooks/_rodar_hook.py" ]; then _G=("$RAIZ/hooks/_rodar_hook.py" gate_licenca); else _G=("$RAIZ/hooks/gate_licenca.py"); fi
# O gate escreve direto na saída, sem pipe nem captura em subshell (cada fork custa caro no
# Windows). Saída != 0 continua bloqueando como antes.
# Fora de sessão do Dissero, com vigia: máquina lenta não segura nem barra a mensagem (21/12/2026).
if [ -f "$_ER" ] && [ -z "$_DENTRO$_INVOCA" ]; then
  _dsr_vigia
  "${_VG[@]}" $PY "${_G[@]}" <<<"$EV" 2>/dev/null; RC=$?
  case "$RC" in 0|124|137|142) exit 0 ;; esac
  bloquear
fi
# Dentro dela, o prazo é o que resta do orçamento, e a conferência que não termina bloqueia (25/12/2026).
_VG=(); [ -f "$_ER" ] && { _dsr_resta; [ "$_RESTA" -ge 1 ] || sem_tempo; _dsr_vigia "$_RESTA"; }
"${_VG[@]}" $PY "${_G[@]}" <<<"$EV" 2>/dev/null; RC=$?
case "$RC" in 124|137|142) sem_tempo ;; esac
[ "$RC" -eq 0 ] || bloquear
exit 0

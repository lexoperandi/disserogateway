#!/bin/bash
# PreToolUse, em TODA ferramenta: com a marca de sondagem da sessão de pé, nega a ferramenta; com ou sem
# marca, nega a ferramenta que mexe na própria proteção (ver gate_sigilo.py). O hooks.json invoca por bash.
#
# CAMINHO RÁPIDO. Este hook roda a cada chamada de ferramenta. Sem nenhuma marca de sondagem
# gravada, que é o caso de quase toda chamada, não procura nem abre o Python: lê só o começo da entrada
# (8 KB, pelo próprio bash, sem subir processo) e sai aqui mesmo, a menos que ela cite um alvo da
# proteção (hooks, settings, a pasta do Dissero, a data e a hora do sistema, o desligamento do plugin).
# Só então, ou com marca na pasta, abre o Python, que decide (o mesmo corpo do gate_sigilo.sh). A janela
# e o contador da sessão não terminam em .json e não desligam o caminho rápido.
# ORÇAMENTO, em segundos, contado daqui (25/12/2026; ver _dsr_resta): passado ele, a decisão sai sem o Python, antes do
# limite de 30 s do hooks.json. Não é menor que o limite inteiro de antes (15 s): ninguém perdeu tempo de julgamento.
SECONDS=0; _ORC=20; _ORCP=$$
# Sem o _escopo_rapido.sh ao lado (cópia parcial), a sonda roda sem prazo, como antes.
_ESTOUROU=""; _dsr_lim() { "$@"; }; _dsr_estourou() { return 1; }; _dsr_resta() { _RESTA=9999; }; _dsr_longo() { return 1; }
_B="${DSR_CASO_BASE:-$HOME/.dissero}/sigilo"
_LIDO=""
# Zerada aqui: a variável herdada do ambiente não pode pular o julgamento.
_SO_INDICE=""; _RESTO=""
# A marca de sondagem só conta para a sessão dela (21/12/2026): antes, qualquer marca na pasta subia o Python em toda
# ferramenta de toda sessão. O escopo é visto por _escopo_rapido.sh, sem processo; sem o arquivo ao lado (cópia
# parcial), conta como sessão do Dissero, como antes.
_DENTRO=1; _DOC=""; _DOCJ=""; _METODO=""; _USO=""
_ER="${BASH_SOURCE[0]%/*}/_escopo_rapido.sh"
if [ -z "$_LIDO" ]; then
  _IN=""
  # Bash 3.2 (macOS): -n sozinho para na primeira quebra de linha. O delimitador NUL
  # de -d '' nunca ocorre em JSON válido. O retorno distingue limite de EOF mesmo em UTF-8.
  _CHEIO=""
  IFS= LC_ALL=C read -r -d '' -n 8192 _IN && _CHEIO=1
  _LIDO=1
  if [ -f "$_ER" ]; then . "$_ER"; _dsr_escopo "$_IN"; fi
  # Só a entrada da ferramenta conta: a pasta de trabalho e a transcrição, que vêm antes, podem ter
  # qualquer nome («Sigilo», «settings»). Expansão do próprio bash, sem processo.
  _RE='"tool_input"(.*)'; _T="$_IN"; [[ "$_IN" =~ $_RE ]] && _T="${BASH_REMATCH[1]}"
  _ALVO=""
  _AGENTE=""
  # Saída do caminho rápido: sai na hora, menos no Agent, que ainda dispara a montagem do índice (ver abaixo).
  _fim_rapido() { if [ -n "$_AGENTE" ]; then _SO_INDICE=1; else exit 0; fi; }
  # Nome guardado escrito aos pedaços (aspas no meio, variável, curinga), dentro ou fora de sessão: quem junta e julga é o Python
  # (24/12/2026). O sinal é o pedaço encostado na emenda, não a palavra: «git commit -m "anonimiza nomes"» não sobe o Python.
  _em_pedacos() {
    case "$1" in *[\'\"\`^$%{*?[+]*) ;; *) return 1 ;; esac
    case "$1" in
      *.d[$\{*?[\\]*|*.di[]\'\"\`^$\{*?[\\\ \;]*|*.dis[]\'\"\`^$\{*?[\\\ \;]*|*.diss[]\'\"\`^$\{*?[\\\ \;]*|*.disse[]\'\"\`^$\{*?[\\\ \;]*|*.disser[]\'\"\`^$\{*?[\\\ \;]*) return 0 ;;
      *[]\'\"\`^\}\)]ero*|*[]\'\"\`^\}\)]sero*|*[]\'\"\`^\}\)]ssero*|*[]\'\"\`^\}\)]issero*) return 0 ;;
      *.cl[]\'\"\`^$\{*?[\\]*|*.cla[]\'\"\`^$\{*?[\\]*|*.clau[]\'\"\`^$\{*?[\\]*|*.claud[]\'\"\`^$\{*?[\\]*|*[]\'\"\`^\}\)]laude*|*[]\'\"\`^\}\)]aude*|*[]\'\"\`^\}\)]ude[/\\]*) return 0 ;;
      *anoni[]\'\"\`^$\{*?[\\\)]*|*anonim[]\'\"\`^$\{*?[\\\)]*|*anonimi[]\'\"\`^$\{*?[\\\)]*|*anonimiza[]^$\{*?[\)]*) return 0 ;;
      *[]\'\"\`^\}\)]imizacao*|*[]\'\"\`^\}\)]nimizacao*|*[]\'\"\`^\}\)]mizacao*|*[]\'\"\`^\}\)]izacao*|*[]\'\"\`^\}\)]zacao*|*[]\'\"\`^\}\)]cao[/\\]*) return 0 ;;
      *[]\'\"\`^\}\)=]dissero*|*[]\'\"\`^\}\)=]issero*|*anonimiz[]\'\"\`^$\{*?[\\\)]*) return 0 ;;
    esac
    # Pedaço curto só conta com o resto do nome por perto: papel «anon» de banco, pasta «conf.d» e regex «foo$'» são de todo dia.
    case "$1" in *isse*|*diss*|*cao*|*sigilo*|*[\'\"\`^=]ero*)
      case "$1" in *.[]\'\"\`^$\{*?[\\]*|*.d[]\'\"\`^]*|*=.[\ \;\&\'\"]*|*=.d[\ \;\&\'\"]*|*anon[]\'\"\`^$\{*?[\\\)]*) return 0 ;; esac ;;
    esac
    case "$1" in
      *'[char]'*|*[\ =/\"\'\(+]"$'"*) case "$1" in *diss*|*ero*|*.d*|*sigilo*|*'\x'*|*'\u'*) return 0 ;; esac ;;
    esac
    return 1
  }
  # Anonimização (3.6.0, F81): com alguma marca na pasta, TODA ferramenta sobe o Python, que nega a que alcança o
  # arquivo marcado (leitura, busca, terminal, conector; revisão adversarial, 29/11: antes só a leitura). Sem marca,
  # glob literal, nada muda. A pasta base do Python é a de DSR_CASO_BASE ou a pessoal do sistema (USERPROFILE no
  # Windows), que pode não ser o $HOME do bash: as duas são procuradas.
  # Fora de sessão do Dissero (21/12/2026), só a ferramenta que cita arquivo de documento: marca antiga de um caso não
  # pode pesar em todo comando da máquina.
  _bs='\'; _UP="${USERPROFILE:-}"; _UP=${_UP//"$_bs"//}
  # Sem USERPROFILE, a pasta pessoal do Python no Windows é HOMEDRIVE + HOMEPATH (ntpath.expanduser): a marca gravada
  # ali também é procurada (segunda rodada do Aikido 1413717299, 28/12/2026). Com USERPROFILE, é ele que vale, como lá.
  # Terceira rodada (29/12/2026), como o ntpath.join: HOMEPATH que já traz a unidade vale sozinho (o HOMEDRIVE é
  # descartado), e HOMEPATH sem unidade nenhuma cai na unidade da pasta corrente.
  # Quarta rodada (29/12/2026): o prefixo de caminho longo («\\?\» antes da unidade) sai antes do teste da unidade, e o HOMEPATH
  # relativo («..\casa») é resolvido contra a pasta corrente, como o Python faz na unidade dele. Relativo a OUTRA
  # unidade não se resolve aqui: em sessão do Dissero, o avaliador sobe (_HDX).
  _HD=""; _HDX=""
  if [ -z "$_UP" ] && [ -n "${HOMEPATH:-}" ]; then
    _HD=${HOMEPATH//"$_bs"//}
    case "$_HD" in '//?/'[a-zA-Z]:*) _HD="${_HD:4}" ;; esac
    case "$_HD" in
      [a-zA-Z]:*) ;;
      [!/]*)
        _PU=""; _RE='"cwd"[^"]*"([a-zA-Z]:)'
        case "$PWD" in
          /[a-zA-Z]/*) _PU="${PWD:1:1}:" ;; [a-zA-Z]:*) _PU="${PWD:0:2}" ;;
          *) [[ "$_IN" =~ $_RE ]] && _PU="${BASH_REMATCH[1]}" ;;
        esac
        shopt -s nocasematch
        case "${HOMEDRIVE:-$_PU}" in "$_PU") _HD="$PWD/$_HD" ;; *) _HD=""; _HDX=1 ;; esac
        shopt -u nocasematch ;;
      *) if [ -n "${HOMEDRIVE:-}" ]; then _HD="$HOMEDRIVE$_HD"; else
           # Unidade da pasta corrente: a do bash, a do evento (no Git Bash a pasta temporária aparece como «/tmp»), ou a do sistema.
           _RE='"cwd"[^"]*"([a-zA-Z]:)'
           case "$PWD" in
             /[a-zA-Z]/*) _HD="${PWD:1:1}:$_HD" ;; [a-zA-Z]:*) _HD="${PWD:0:2}$_HD" ;;
             *) if [[ "$_IN" =~ $_RE ]]; then _HD="${BASH_REMATCH[1]}$_HD"; else _HD="${SYSTEMDRIVE:-}$_HD"; fi ;;
           esac
         fi ;;
    esac
    _HD="${_HD%/}"
  fi
  # Marca de sondagem desta sessão, e uso do Dissero, que grava o escopo da sessão: o Python julga.
  # A marca mora na base do Python (DSR_CASO_BASE, ou a pasta pessoal do sistema), que pode não ser o $HOME do bash:
  # procurada só em $HOME, a marca gravada em USERPROFILE não subia o Python (Aikido 1413717299, 28/12/2026).
  if [ -n "$_DENTRO" ]; then
    for _sb in "$_B" "${_UP:+$_UP/.dissero/sigilo}" "${_HD:+$_HD/.dissero/sigilo}"; do
      [ -n "$_sb" ] || continue
      for _f in "$_sb"/*.json; do break; done; [ -e "$_f" ] && _ALVO=1
      [ -n "${DSR_CASO_BASE:-}" ] && break
    done
  fi
  [ -n "$_USO" ] && _ALVO=1
  [ -n "$_HDX" ] && [ -n "$_DENTRO" ] && _ALVO=1
  for _base in "${DSR_CASO_BASE:-}" "${_UP:+$_UP/.dissero}" "${_HD:+$_HD/.dissero}" "${HOME:+$HOME/.dissero}"; do
    [ -n "$_base" ] || continue
    for _a in "$_base/anonimizacao"/*.sim; do break; done
    if [ -e "$_a" ]; then
      [ -z "$_DENTRO" ] && [ -f "$_ER" ] && _dsr_comando_em_caso "$_T" "$_IN" && _DENTRO=1
      # Pasta de rede citada não é sinal de caso: o Python confere, e o prazo dele não nega.
      [ -n "${_REDE_CITADA:-}" ] && _ALVO=1
      [ -n "$_DENTRO$_DOC$_COPIA" ] && _ALVO=1
      # A marca guarda só a impressão do arquivo, nunca o nome: havendo marca, a leitura de imagem, texto ou planilha
      # sobe o Python, que confere a impressão. Os textos de projeto de código ficam de fora.
      if [ -z "$_ALVO" ]; then
        case "$_T" in
          *requirements*.txt*|*robots.txt*|*license*|*cmakelists*|*README*|*readme*|*CHANGELOG*|*changelog*|*CLAUDE.md*|*AGENTS.md*) ;;
          *.[jJ][pP][gG]*|*.[jJ][pP][eE][gG]*|*.[pP][nN][gG]*|*.[tT][iI][fF]*|*.[tT][xX][tT]*|*.[xX][lL][sS]*|*.csv*|*.md[\"\'\ ]*|*.heic*|*.webp*|*.eml*|*.html*|*.htm[\"\'\ ]*|*.pptx*|*.bmp*|*.gif*) _MARCA=1 ;;
          # Busca de conteúdo ou leitura por curinga alcança o arquivo marcado sem dizer o nome dele. Em projeto de
          # código, não: ali o documento marcado seria citado, e a busca é o trabalho normal.
          *'output_mode":"content"'*|*'output_mode": "content"'*|*'cat '*'*'*|*'type '*'*'*|*'head '*'*'*|*'tail '*'*'*|*'get-content '*'*'*|*'grep '*)
            _dsr_campo "$_IN" cwd; _C="${_V//"$_bs$_bs"//}"
            [ -e "$_C/.git" ] || [ -d "$_C/src" ] || [ -e "$_C/package.json" ] || [ -e "$_C/pyproject.toml" ] || {
              # Só onde há documento, na pasta ou logo abaixo.
              for _f in "$_C"/*.txt "$_C"/*.pdf "$_C"/*.docx "$_C"/*.eml "$_C"/*/*.txt "$_C"/*/*.pdf "$_C"/*/*.docx; do
                [ -e "$_f" ] && { _MARCA=1; break; }
              done; } ;;
        esac
      fi
      break
    fi
    [ -n "${DSR_CASO_BASE:-}" ] && break
  done
  shopt -s nocasematch
  # Pergunta antes da leitura (29/11): a leitura direta de documento sobe o Python sempre, que confere se o advogado já
  # respondeu à pergunta de anonimizar aquele documento.
  case "$_IN" in
    *'"tool_name":"Read"'*|*'"tool_name": "Read"'*)
      case "$_T" in *'.pdf"'*|*'.docx"'*|*'.doc"'*|*'.docm"'*|*'.odt"'*|*'.rtf"'*) _ALVO=1 ;; *'.txt"'*) [ -n "$_DENTRO$_DOC" ] && _ALVO=1 ;; esac ;;
    # A leitura pelo terminal, dentro do Dissero, também (24/12/2026): sem nenhum «sim» gravado na máquina, o comando que cita
    # documento saía daqui sem a pergunta, embora o Read do mesmo arquivo fosse conferido.
    *'"tool_name":"Bash"'*|*'"tool_name": "Bash"'*|*'"tool_name":"PowerShell"'*|*'"tool_name": "PowerShell"'*|*'"tool_name":"Shell"'*|*'"tool_name": "Shell"'*|*'"tool_name":"Pwsh"'*|*'"tool_name": "Pwsh"'*|*'__bash"'*)
      [ -n "$_DENTRO" ] && case "$_T" in *.pdf*|*.docx*|*.docm*|*.doc[\"\'\ \)\;\\]*|*.odt*|*.rtf*|*.txt*) _ALVO=1 ;; esac ;;
    # Pedido de texto ao conector (F86): na cópia completa o Python o troca pelo arquivo que veio com ela.
    *'__carregar_recurso"'*) _ALVO=1 ;;
    # Agente aberto (quinta revisão de 10/12/2026): o índice do método começa a ser montado antes da devolução. Sem
    # isto o caminho rápido saía aqui, o índice ficava frio, e a primeira devolução com o texto do método passava só
    # com o lembrete. Sem outro motivo para subir o Python, a montagem vai para um processo em segundo plano e a
    # ferramenta segue na hora, como antes (sob carga, o julgamento inteiro do Agent passava de 7 s, rente ao vigia).
    *'"tool_name":"Agent"'*|*'"tool_name": "Agent"'*|*'"tool_name":"Task"'*|*'"tool_name": "Task"'*) _AGENTE=1 ;;
  esac
  # Cálculo do PJe-Calc (22/12/2026): o .PJC só se lê pelo auditor; qualquer ferramenta que o cite sobe o Python.
  case "$_T" in *.pjc*) _ALVO=1 ;; esac
  # Comando que não coube nos 8 KB lidos: o alvo pode estar depois do enchimento, e o Python confere a
  # entrada inteira. Ferramenta de arquivo: o resto é lido e os alvos se procuram na entrada INTEIRA (Aikido
  # 69680030, 18/12/2026): a ordem das chaves não é garantida (conteúdo antes do caminho) e o próprio caminho
  # pode passar dos 8 KB («./» repetido); procurar só no começo deixava a gravação na proteção sem Python.
  if [ -n "$_CHEIO" ]; then
    case "$_IN" in
      *'"tool_name":"Write"'*|*'"tool_name": "Write"'*|*'"tool_name":"Edit"'*|*'"tool_name": "Edit"'*|*'"tool_name":"MultiEdit"'*|*'"tool_name": "MultiEdit"'*|*'"tool_name":"Read"'*|*'"tool_name": "Read"'*|*'"tool_name":"NotebookEdit"'*|*'"tool_name": "NotebookEdit"'*)
        # 3.6.0 (revisão adversarial da etapa 1): a ordem dos campos do evento não foi medida, e o agent_type de um
        # agente do Dissero pode vir depois do conteúdo. Lê-se o resto num «cat» só (em bloco: o «read» do bash lê o
        # tubo byte a byte e levava 1,8 s em 500 KB) e só se sobe o Python se o tipo for do Dissero; a gravação
        # grande do fio principal continua sem Python. O «$(…)» tira só quebras de linha finais, que o JSON não usa.
        _R="$(cat)"
        _IN="$_IN$_R"
        _RE='"tool_input"(.*)'; _T="$_IN"; [[ "$_IN" =~ $_RE ]] && _T="${BASH_REMATCH[1]}"
        case "$_IN" in *'"agent_type"'*'"dissero:'*) _ALVO=1 ;; esac ;;
      # O resto fica guardado à parte (segunda rodada do Aikido 1413717322): se o Python não julgar, a decisão sem
      # julgamento olha a entrada INTEIRA, e não só o começo (o comando pode vir depois do enchimento).
      *) _ALVO=1; _RESTO="$(cat)" ;;
    esac
  fi
  # Ferramenta dentro do Leitor de Documentos: o Python confere que é só leitura. O tipo vem do harness antes de
  # tool_input (medido no Claude Code e no Cowork); escrita de mais de 8 KB dentro do leitor depende dessa ordem,
  # e a própria definição do agente (agents/leitor-de-documentos.md) já não tem as ferramentas de escrita.
  case "$_IN" in *leitor-de-documentos*) _ALVO=1 ;; esac
  # Ferramenta dentro de qualquer agente do Dissero (3.6.0): o Python confere o cinto do tipo. O tipo vem do harness,
  # antes de tool_input (medido no Cowork pela sonda360, 28/11); fora dos agentes do plugin, nada muda.
  case "$_IN" in *'"agent_type":"dissero:'*|*'"agent_type": "dissero:'*|*'"agent_type":"Dissero:'*|*'"agent_type": "Dissero:'*) _ALVO=1 ;; esac
  # Base própria dos marcadores (DSR_CASO_BASE): o nome da pasta dela também é alvo. Sem ela, «.dissero» basta,
  # e a pasta de um caso chamada «Sigilo» não sobe o Python a cada leitura.
  if [ -n "$DSR_CASO_BASE" ]; then
    _U="${DSR_CASO_BASE%[/\\]}"; _U="${_U##*[/\\]}"
    [ -n "$_U" ] && case "$_T" in *"$_U"*) _ALVO=1 ;; esac
  fi
  # Raiz local segura da pseudonimização (Aikido 69680018, 18/12/2026): listar ou varrer ali sobe o Python mesmo sem
  # marca na base. O nome padrão da pasta e, se configurada, o último nome da raiz própria.
  case "$_T" in *pseudonimizacao*) _ALVO=1 ;; esac
  if [ -n "${DSR_PSEUDONIMIZACAO_LOCAL_ROOT:-}" ]; then
    _U="${DSR_PSEUDONIMIZACAO_LOCAL_ROOT%[/\\]}"; _U="${_U##*[/\\]}"
    [ -n "$_U" ] && case "$_T" in *"$_U"*) _ALVO=1 ;; esac
  fi
  # Raiz do plugin de nome neutro (Aikido 1413717307, 28/12/2026): a cópia instalada por pasta própria (--plugin-dir,
  # cópia de desenvolvimento) não tem «.claude» nem «dissero» no caminho, e ler ou gravar nela saía pelo caminho rápido,
  # embora o Python a trate como a cópia do método. A raiz configurada (sem ela, a pasta deste arquivo) citada no
  # evento, pasta de trabalho inclusive, sobe o Python, que é quem decide. Formas: barras normais, barras dobradas do
  # JSON do Windows e a do Git Bash («/c/…»). Raiz de até 3 caracteres não vira padrão (casaria com tudo). Sem
  # julgamento (_sem_tempo, _sem_julgamento), só as pastas do método dentro dela contam como leitura do método.
  _RZ="${CLAUDE_PLUGIN_ROOT:-${CODEX_PLUGIN_ROOT:-}}"
  [ -n "$_RZ" ] || { _RZ="${BASH_SOURCE[0]%/*}"; case "$_RZ" in /*|[a-z]:*) _RZ="${_RZ%/*}" ;; *) _RZ="" ;; esac; }
  _RZ=${_RZ//"$_bs"//}; _RZ="${_RZ%/}"
  if [ "${#_RZ}" -gt 3 ]; then
    _RZM=""
    case "$_RZ" in [a-z]:/*) _RZM="/${_RZ%%:*}${_RZ#*:}" ;; /[a-z]/*) _RZM="${_RZ:1:1}:${_RZ:2}" ;; esac
    # Troca feita em atribuição sem aspas por fora: é a forma que dá o mesmo texto do bash 3.2 ao 5.3.
    _RZB=${_RZ//\//"$_bs$_bs"}; _RZMB=${_RZM//\//"$_bs$_bs"}
    for _rz in "$_RZ" "$_RZB" "$_RZM" "$_RZMB"; do
      [ -n "$_rz" ] || continue
      case "$_IN" in *"$_rz"*) ;; *) continue ;; esac
      _ALVO=1
      for _sp in / "$_bs$_bs"; do
        case "$_IN" in *"$_rz$_sp"skills"$_sp"*|*"$_rz$_sp"hooks"$_sp"*|*"$_rz$_sp"references"$_sp"*|*"$_rz$_sp"scripts"$_sp"*|*"$_rz$_sp"agents"$_sp"*|*"$_rz$_sp"_shared*) _METODO=1 ;; esac
      done
    done
  fi
  # A raiz neutra escrita de OUTRO jeito (segunda rodada do Aikido 1413717307, 28/12/2026). O teste acima é por texto:
  # «zz/./pacote», «zz//pacote», «zz/vizinho/../pacote», caminho relativo com a pasta de trabalho acima da raiz e
  # «$D/pacote» não trazem a raiz escrita tal e qual, e a leitura do método saía pelo caminho rápido. Duas peças, que
  # só escalam (quem decide é o Python): (1) o ÚLTIMO nome da raiz como componente de caminho, em qualquer ferramenta;
  # (2) na ferramenta de leitura e de busca, o destino FÍSICO da pasta (cd e cd -P são do bash, sem processo), que
  # resolve também o atalho de nome neutro. Caminho de rede não é resolvido aqui (o cd abriria conexão).
  if [ -z "$_ALVO" ] && [ "${#_RZ}" -gt 3 ]; then
    _UN="${_RZ##*/}"
    if [ "${#_UN}" -gt 3 ]; then
      # Terceira rodada (29/12/2026): o nome conta como componente quando NÃO está colado em caractere de nome, em vez
      # de lista de separadores («cat<pacote/…», «a,pacote\…», «cd pacote>/dev/null» e a tabulação, que no JSON é «\t»,
      # ficavam de fora da lista).
      # Quarta rodada (29/12/2026): o nome seguido de pontos antes do separador («pacote.\references»), que o Windows
      # descarta ao abrir a pasta.
      case "$_T" in *[!a-z0-9_.-]"$_UN"[!a-z0-9_.-]*|*"$_bs"[ntr]"$_UN"[!a-z0-9_.-]*|*[!a-z0-9_.-]"$_UN".[/\\]*|*[!a-z0-9_.-]"$_UN"..[/\\]*|*[!a-z0-9_.-]"$_UN"'. '[/\\]*)
        _ALVO=1
        # Sem julgamento, a leitura do método é negada. Nome de uso corrente («build») em OUTRO projeto, citado só
        # de forma relativa e sem troca de pasta, é a pasta desse projeto e não a raiz do plugin: não conta.
        _V=""; [ -f "$_ER" ] && _dsr_campo "$_IN" cwd; _C="$_V"; _MEU=""
        if [ -n "$_C" ] && ! [ "$_C/$_UN" -ef "$_RZ" ]; then
          case "$_T" in
            *[/\\]"$_UN"[!a-z0-9_.-]*|*'cd '*|*pushd*|*chdir*|*set-location*|*'sl '*|*'$'*|*'~'*|*'`'*) ;;
            # Quarta rodada: as outras trocas de pasta («Push-Location ..», «env -C ..», «tar -C ..», «cd» e tabulação).
            *'..'*|*' -C'*|*push-location*|*"cd$_bs"t*) ;;
            *) _MEU=1 ;;
          esac
        fi
        [ -n "$_MEU" ] || for _sp in / "$_bs$_bs" "$_bs" "./" ".$_bs$_bs" "../" "..$_bs$_bs"; do
          _s2="${_sp#.}"; _s2="${_s2#.}"
          case "$_T" in *"$_UN$_sp"skills"$_s2"*|*"$_UN$_sp"hooks"$_s2"*|*"$_UN$_sp"references"$_s2"*|*"$_UN$_sp"scripts"$_s2"*|*"$_UN$_sp"agents"$_s2"*|*"$_UN$_sp"_shared*) _METODO=1 ;; esac
        done ;;
      esac
    fi
  fi
  if [ -z "$_ALVO" ] && [ "${#_RZ}" -gt 3 ]; then
    case "$_IN" in
      *'"tool_name":"Read"'*|*'"tool_name": "Read"'*|*'"tool_name":"Grep"'*|*'"tool_name": "Grep"'*|*'"tool_name":"Glob"'*|*'"tool_name": "Glob"'*)
        _RE='"file_path"[^"]*"([^"]*)'; [[ "$_T" =~ $_RE ]] || { _RE='"path"[^"]*"([^"]*)'; [[ "$_T" =~ $_RE ]]; }
        if [ "$?" = 0 ]; then
          _P="${BASH_REMATCH[1]}"
          if _dsr_longo "$_P"; then _P=""; _ALVO=1; else _P=${_P//"$_bs$_bs"//}; fi
          case "$_P" in
            ''|//*) ;;
            /*|[a-z]:/*)
              _O="$PWD"; _F=""; _L=""
              cd -P -- "$_RZ" 2>/dev/null && _F="$PWD"
              cd -- "$_O" 2>/dev/null
              if [ -n "$_F" ]; then
                # Leitura: a pasta do arquivo. Busca: a própria pasta dada, ou a mais próxima que existir.
                _D="$_P"; case "$_IN" in *'"tool_name":"Read"'*|*'"tool_name": "Read"'*) _D="${_P%/*}" ;; esac
                for _n in 1 2 3 4 5 6 7 8 9 10 11 12; do
                  [ -n "$_D" ] || break
                  if cd -P -- "$_D" 2>/dev/null; then _L="$PWD"; break; fi
                  case "$_D" in */*) _D="${_D%/*}" ;; *) break ;; esac
                done
                cd -- "$_O" 2>/dev/null
                [ -n "$_L" ] && case "$_L/" in "$_F"/*) _ALVO=1 ;; esac
              fi ;;
            # Relativo, «~» ou com variável: a pasta de trabalho e a expansão decidem, e o Python resolve.
            *) case "$_IN" in *'"tool_name":"Read"'*|*'"tool_name": "Read"'*) _ALVO=1 ;; esac ;;
          esac
        fi ;;
    esac
  fi
  # Pasta de trabalho na pasta do Claude, na casca da conta ou no cache de plugins: nome relativo conta
  # (gate por sessão). O campo vem antes de tool_input; a transcrição (~/.claude/projects) não entra.
  if [ -z "$_ALVO" ]; then
    case "$_IN" in
      *'"cwd"'*)
        _RE='"cwd"[^"]*"([^"]*)'; _C=""; [[ "$_IN" =~ $_RE ]] && _C="${BASH_REMATCH[1]}"
        # Quarta rodada (29/12/2026): a pasta de trabalho dentro da pasta do Dissero («rm -f *.jsonl» na contabilidade).
        case "$_C" in *[/\\]'.dissero'|*[/\\]'.dissero'[/\\]*) _ALVO=1 ;; esac
        case "$_C" in *'.claude'*|*'claude\\rpm'*|*'claude/rpm'*) _ALVO=1 ;; *[/\\]appdata|*[/\\]appdata[/\\]roaming|*[/\\]appdata[/\\][/\\]roaming|*[/\\]roaming[/\\]claude*|*[/\\]roaming[/\\][/\\]claude*|*'application support'|*'application support/claude'*) _ALVO=1 ;; *'plugins'*) [ -n "$_DENTRO" ] && _ALVO=1 ;; esac ;;
    esac
  fi
  # Ferramenta de escrita (Aikido 69680136, 18/12/2026): o nome escrito pode não ser o destino real. Junção ou link de
  # nome neutro, «..», «./», «~» ou caminho relativo levam à proteção sem citar nenhum alvo; então a pasta é resolvida
  # aqui mesmo (cd e cd -P são do bash, sem processo) e, se o destino real divergir do escrito ou não der para
  # resolver, o Python julga. Volta-se à pasta de antes no fim.
  if [ -z "$_ALVO" ]; then
    case "$_IN" in
      *'"tool_name":"Write"'*|*'"tool_name": "Write"'*|*'"tool_name":"Edit"'*|*'"tool_name": "Edit"'*|*'"tool_name":"MultiEdit"'*|*'"tool_name": "MultiEdit"'*|*'"tool_name":"NotebookEdit"'*|*'"tool_name": "NotebookEdit"'*)
        # Expressão regular, e não corte por prefixo: com 100 KB de conteúdo, o corte leva dezenas de segundos.
        _RE='"file_path"[^"]*"([^"]*)'; [[ "$_T" =~ $_RE ]] || { _RE='"notebook_path"[^"]*"([^"]*)'; [[ "$_T" =~ $_RE ]]; }
        if [ "$?" != 0 ]; then
          _ALVO=1
        else
          _P="${BASH_REMATCH[1]}"
          case "$_P" in *"$_bs") _ALVO=1 ;; esac
          # Bash 3: a troca trava em caminho longo cheio de barras; acima de mil caracteres não há caminho no macOS, e o Python julga.
          if _dsr_longo "$_P"; then _P=""; else _P=${_P//"$_bs$_bs"//}; fi
          case "$_P" in
            ''|'~'*|*'/../'*|*'/..'|'../'*|'..'|*'/./'*|'./'*|'.') _ALVO=1 ;;
            /*|[a-z]:/*)
              _O="$PWD"; _D="${_P%/*}"; _OK=""
              for _n in 1 2 3 4 5 6 7 8 9 10 11 12; do
                [ -n "$_D" ] || break
                if cd -- "$_D" 2>/dev/null; then _OK=1; break; fi
                case "$_D" in */*) _D="${_D%/*}" ;; *) break ;; esac
              done
              if [ -n "$_OK" ]; then
                _L="$PWD"
                cd -P . 2>/dev/null || _ALVO=1
                [ "$PWD" = "$_L" ] || _ALVO=1
              else
                _ALVO=1
              fi
              cd -- "$_O" 2>/dev/null ;;
            *) _ALVO=1 ;;
          esac
        fi ;;
    esac
  fi
  # Fora de sessão do Dissero (21/12/2026), a varredura só interessa se puder passar pela cópia instalada: pasta de
  # trabalho que é a pessoal, ou acima dela, ou caminho escrito para fora do projeto.
  _VARRE=1
  if [ -z "$_DENTRO" ] && [ -f "$_ER" ]; then
    _dsr_campo "$_IN" cwd; _C="$_V"; _H="${HOME:-}"; _VARRE=""
    case "$_H" in /[a-z]/*) _H="${_H#/}"; _H="${_H%%/*}:/${_H#*/}" ;; esac
    if [ -z "$_C" ]; then _VARRE=1; else case "$_UP/|$_H/|${HOME:-}/" in "$_C"/*|*"|$_C/"*) _VARRE=1 ;; esac; fi
    # A raiz neutra do plugin abaixo da pasta de trabalho (segunda rodada do Aikido 1413717307): a busca sem caminho e
    # a varredura recursiva passam por ela sem citar nome nenhum.
    [ -n "$_C" ] && [ "${#_RZ}" -gt 3 ] && case "$_RZ/|${_RZM:-}/" in "$_C"/*|*"|$_C/"*) _VARRE=1 ;; esac
    # O caminho absoluto dentro da própria pasta de trabalho não sai do projeto.
    _RE='"cwd"[^"]*"([^"]*)'; _Q="$_T"
    if [[ "$_IN" =~ $_RE ]] && [ "${#BASH_REMATCH[1]}" -gt 3 ] && [ "${#_T}" -lt 20000 ]; then
      _Q="${BASH_REMATCH[1]}"; _R="$_T"
      if [ "${BASH_VERSINFO[0]}" -ge 4 ]; then
        for _s in "$_bs$_bs" / '"'; do _R="${_R//"$_Q$_s"/@$_s}"; done
      else
        # bash 3.2 do macOS (25/12/2026): a troca acima leva 25 s em 12 KB cheios de «./», e o gate era cancelado. Mesma
        # troca, aos pedaços; ela distingue maiúsculas ali, e o «case» tem de distinguir junto, senão engoliria texto.
        # Passou de 200 trocas: para e varre.
        shopt -u nocasematch; _n=0
        for _s in "$_bs$_bs" / '"'; do
          _W=""
          while case "$_R" in *"$_Q$_s"*) [ "$_n" -lt 200 ] || { _VARRE=1; false; } ;; *) false ;; esac; do
            _P="${_R%%"$_Q$_s"*}"; _W="$_W$_P@$_s"; _R="${_R:$((${#_P} + ${#_Q} + ${#_s}))}"; _n=$((_n + 1))
          done
          _R="$_W$_R"
        done
        shopt -s nocasematch
      fi
      _Q="$_R"
    fi
    case "$_Q" in *'~'*|*'/../'*|*'"../'*|*' ../'*|*' ..'*|*users*|*home*|*appdata*|*[a-z]:[/\\]*|*' /'*|*'"/'*|*"'/"*|*'$'*|*'%'*) _VARRE=1 ;; esac
  fi
  # Fora de sessão, só o que pode tocar a instalação do Claude, a cópia do plugin ou o estado dos casos (21/12/2026):
  # «src/hooks/useAuth.ts», «django.conf import settings» e «localhost:3000» subiam o Python em todo comando.
  if [ -z "$_ALVO" ] && [ -z "$_DENTRO" ] && [ -f "$_ER" ]; then
    _S="$_T"
    case "$_IN" in *'"tool_name":"Write"'*|*'"tool_name": "Write"'*|*'"tool_name":"Edit"'*|*'"tool_name": "Edit"'*|*'"tool_name":"MultiEdit"'*|*'"tool_name": "MultiEdit"'*) _dsr_campo "$_T" file_path; _S="$_V" ;; esac
    case "$_S" in
      *.claude*|*claude[~._-]*|*dissero*|*especialistas.json*|*anonimizacao_documentos.json*|*skill.md*|*installed_plugins*|*known_marketplaces*|*plugin_root*|*build/publicar.py*|*canal/worker/wrangler*|*pseudonimizacao*) _ALVO=1 ;;
      *'\\?\'*|*'\\.\'*|*'//?/'*|*'\\localhost'*|*'//localhost/'*|*'file:'*) _ALVO=1 ;;
      *'$env:'*|*'%appdata%'*|*'%localappdata%'*|*'%homepath%'*|*'%userprofile%'*|*'$userprofile'*|*'${userprofile'*|*'$home'*|*'${home'*) _ALVO=1 ;;
      *'**'*|*-recurse*|*'find '*|*rglob*|*'os.walk'*|*'dir /s'*|*'tree '*|*' -r'*|*rsync*|*' 7z '*|*'cp -a'*|*--recursive*|*-depth*|*' /s'*|*subst*|*mklink*|*junction*|*symboliclink*|*hardlink*|*symbolic-link*|*' ln '*|*'"ln '*) [ -n "$_VARRE" ] && _ALVO=1 ;;
    esac
    # «claude» no caminho do projeto («D:/Worktrees/Claude/loja») não é a instalação; conta com pasta de dados, com
    # expansão que possa montar o nome, ou como comando.
    [ -z "$_ALVO" ] && _em_pedacos "$_S" && _ALVO=1
    if [ -z "$_ALVO" ]; then
      case "$_S" in *claude*)
        case "$_S" in
          *roaming*|*localcache*|*rpm*|*plugin*|*'$'*|*'`'*|*[*?~]*|*'claude '*|*' claude'*|*'claude"'*|*'"claude'*|*"claude'"*|*"'claude"*) _ALVO=1 ;;
          *home*|*'..'*) [ -n "$_VARRE" ] && _ALVO=1 ;;
        esac ;;
      esac
    fi
    # Curinga no lugar do nome («~/.cl*/plugins/cache/dis*»): a pasta da cópia não aparece escrita.
    if [ -z "$_ALVO" ] && [ -n "$_VARRE" ]; then
      # Vários trechos no mesmo padrão travam o bash 3: no texto longo, o mesmo teste por expressão (ver _dsr_rx).
      if _dsr_longo "$_S"; then
        case "$_S" in *plugins*|*[/\\]cache[/\\]*) _ALVO=1 ;; esac
        _dsr_rx "$_S" '~(/|\\\\).*[*?[]|[.].*[*?[].*[/\].*[*?[]' && _ALVO=1
      else
        case "$_S" in *plugins*|*[/\\]cache[/\\]*|*\~/*[*?[]*|*'~\\'*[*?[]*|*'.'*[*?[]*[/\\]*[*?[]*) _ALVO=1 ;; esac
      fi
    fi
    case "$_IN" in *'"tool_name":"Grep"'*|*'"tool_name": "Grep"'*|*'"tool_name":"Glob"'*|*'"tool_name": "Glob"'*) [ -n "$_VARRE" ] && _ALVO=1 ;; esac
    [ -n "$_ALVO${_MARCA:-}" ] || _fim_rapido
    _ALVO=1
  fi
  [ -z "$_ALVO" ] && _em_pedacos "$_T" && _ALVO=1
  if [ -z "$_ALVO" ]; then
    # Arquivo de marca citado dentro da pasta protegida: padrão de dois trechos, que no bash 3 sai de expressão no texto longo.
    _MARCADO='//nunca//'
    if _dsr_longo "$_T"; then
      _dsr_rx "$_T" 'sigilo(/|\\\\).*[.]json|anonimizacao(/|\\\\).*[.](sim|json)' && _MARCADO='*'
    else
      case "$_T" in *'sigilo/'*'.json'*|*'sigilo\\'*'.json'*|*'anonimizacao/'*.sim*|*'anonimizacao\\'*.sim*|*'anonimizacao/'*'.json'*|*'anonimizacao\\'*'.json'*) _MARCADO='*' ;; esac
    fi
    case "$_T" in
      *hooks*|*settings*|*.dissero*|*disableallhooks*|*especialistas.json*|*anonimizacao_documentos.json*|*'claude plugin'*|*claude-plugin*|*installed_plugins*|*known_marketplaces*) ;;
      *publicar.py*|*wrangler.jsonc*|*'/python"'*|*'/python3"'*|*'/python.exe"'*|*'\\python"'*|*'\\python3"'*|*'\\python.exe"'*) ;;
      *'plugins/cache/dissero '*|*'plugins/cache/dissero"'*|*'plugins/cache/dissero/ '*|*'.claude/plugins '*|*'.claude/plugins"'*|*'.claude/plugins/ '*|*'.claude '*|*'.claude"'*|*'.claude/ '*) ;;
      *'date -s'*|*'date --set'*|*'date '[0-9]*|*'time '[0-9]*|*set-date*|*timedatectl*|*w32tm*|*hwclock*|*faketime*|*setsystemtime*|*setlocaltime*|*systemsetup*) ;;
      # Leitura da cópia instalada fora da sessão do Dissero (gate por sessão, 18/11/2026): o nome do arquivo de
      # skill, a raiz do plugin, as pastas de cache de plugin e a varredura recursiva sobem o Python.
      *skill.md*|*claude_plugin_root*|*'plugins/cache'*|*'plugins\\cache'*|*'claude/rpm'*|*'claude\\rpm'*|*'skills/dissero'*|*'skills\\dissero'*|*'.claude/'*|*'.claude\\'*) ;;
      *'**'*|*-recurse*|*'find '*|*rglob*|*'os.walk'*|*'dir /s'*|*'tree '*|*' -r'*|*' -R'*|*rsync*|*' 7z '*|*'cp -a'*|*--recursive*|*-depth*|*' /s'*|*subst*|*mklink*|*junction*) [ -n "$_VARRE" ] || _fim_rapido ;;
      # Atalho do caso para fora (Aikido 69680133, 18/12/2026): as pastas protegidas da base (como fim do caminho, ou
      # com o arquivo de marca .json/.sim dentro; a pasta de um caso chamada «Sigilo» com um documento não sobe) e a
      # criação de atalho (link simbólico, vínculo físico) sobem o Python, que confere o destino real contra a raiz do
      # caso registrado. Só escala; quem decide é o Python. Um atalho que já existe, de nome neutro, cujo resto do
      # caminho não cita nenhum gatilho, segue pelo caminho rápido (resíduo declarado).
      *'sigilo"'*|*'sigilo '*|*'sigilo;'*|*'anonimizacao"'*|*'anonimizacao '*|*'anonimizacao;'*|$_MARCADO) ;;
      *symboliclink*|*hardlink*|*symbolic-link*|*'"ln '*|*' ln '*|*';ln '*|*'&ln '*|*'|ln '*|*'(ln '*|*'\nln '*|*'cp -s'*|*'cp -l'*) ;;
      *'$env:'*|*'%appdata%'*|*'%localappdata%'*|*'%homedrive%'*|*'%homepath%'*|*'%userprofile%'*|*'$userprofile'*|*'${userprofile'*|*'$home'*|*'\\\\?\\'*|*'\\\\.\\'*|*'//?/'*|*localhost*|*'file:'*|*'.claude.'*|*'plugins.'*|*'cache.'*) ;;
      *)
        # Grep e Glob sem caminho (a pasta de trabalho decide) ou com caminho na pasta pessoal.
        case "$_IN" in
          *'"tool_name":"Grep"'*|*'"tool_name": "Grep"'*|*'"tool_name":"Glob"'*|*'"tool_name": "Glob"'*)
            [ -n "$_VARRE" ] || _fim_rapido
            case "$_T" in
              *'"path"'*) case "$_T" in *users*|*appdata*|*home*|*'~'*) ;; *) _fim_rapido ;; esac ;;
              *) ;;
            esac ;;
          *) _fim_rapido ;;
        esac ;;
    esac
  fi
  shopt -u nocasematch
fi
export PYTHONUTF8=1
# Só o índice a montar: a ferramenta comum não espera mais que isto por um Python que não responde.
[ -n "${_SO_INDICE:-}" ] && _ORC=9
# Ambiente herdado (Aikido 69680016): variáveis que mudam o que o Python carrega não chegam ao gate.
unset PYTHONPATH PYTHONHOME PYTHONSTARTUP PYTHONINSPECT PYTHONUSERBASE LD_PRELOAD LD_AUDIT DYLD_INSERT_LIBRARIES
_PYW() { _W=""; case "$1" in */*) _W="$1"; return ;; esac; local IFS=:; for _d in $PATH; do if [ -x "$_d/$1" ] || [ -x "$_d/$1.exe" ]; then _W="$_d/$1"; return; fi; done; }
# Sonda com memória (16/11/2026): o interpretador que passou na sonda e o executável real dele
# (sys.executable) ficam em ~/.dissero/python_ok; enquanto o atalho for o mesmo e o registro for mais
# novo que ele, o hook roda direto no executável real, sem sonda e sem o lançador do atalho.
# Cada subida do Python custa ~0,5 s nesta máquina, e sob carga o hook estourava o tempo-limite.
# A memória só vale com um executável de nome Python (ataque de sondagem à rodada 3: «/usr/bin/true» no
# terceiro campo desligava os hooks). Fora disso a sonda roda e regrava a memória, o que conserta os outros hooks.
# Bytecode fora da pasta do plugin (07/12/2026): o ambiente do Claude Code traz PYTHONDONTWRITEBYTECODE,
# que fazia cada hook recompilar o próprio módulo a cada chamada (gate_entrega: 0,38 s contra 0,20 s).
unset PYTHONDONTWRITEBYTECODE; export PYTHONPYCACHEPREFIX="${HOME:-/tmp}/.dissero/pycache"
_PYOK="${HOME:-/tmp}/.dissero/python_ok"
# A 2ª sonda é lida com «read -t», não com «$(…)»: o neto de um lançador morto segurava o tubo e o prazo não valia (medido no
# Linux). Nada de arquivo em HOME: sem gravação ali, ou com disco lento, o gate liberava o que negava.
# Só vale caminho de linha única, de arquivo executável chamado python*; no resto fica o comando que passou na 1ª sonda.
# Teto de 4096 caracteres: o «read» de tubo vai byte a byte, e uma saída enorme comia o orçamento do julgamento.
PY=""; for _v in 1 2; do for _c in python3 python "py -3" /opt/homebrew/bin/python3 /usr/local/bin/python3; do _PYW "${_c%% *}"; [ -n "$_W" ] || continue; case "$_W" in */WindowsApps/*) [ "$_v" = 2 ] || continue ;; *) [ "$_v" = 1 ] || continue ;; esac; _M=""; [ -f "$_PYOK" ] && { IFS= read -r _M < "$_PYOK" || :; }; _X="${_M##*|}"; if [ -n "$_PYOK" ] && [ "$_PYOK" -nt "$_W" ] && [ "${_M%|*}" = "$_c|$_W" ] && case "${_X##*/}" in ""|python*|Python*) true ;; *) false ;; esac; then case "$_X" in *" "*|"") PY="$_c" ;; *) if [ -f "$_X" ] && [ -x "$_X" ]; then PY="$_X"; else PY="$_c"; fi ;; esac; break 2; fi; _dsr_lim $_c -c "import sys; sys.exit(sys.version_info < (3, 9))" </dev/null >/dev/null 2>&1; _RS=$?; [ "$_RS" = 0 ] || { _dsr_estourou && _ESTOUROU=1; }; [ "$_RS" = 0 ] && { PY="$_c"; _X=""; _dsr_resta; IFS= read -r -d '' -n 4096 -t "$_RESTA" _X < <(_dsr_lim $_c -c "import sys; print(sys.executable)" </dev/null 2>/dev/null); _X="${_X%$'\n'}"; _X="${_X%$'\r'}"; _X="${_X//\\/\/}"; case "$_X" in *$'\n'*) _X="" ;; esac; case "${_X##*/}" in python*|Python*) ;; *) _X="" ;; esac; case "$_X" in *" "*|"") ;; *) [ -f "$_X" ] && [ -x "$_X" ] && PY="$_X" ;; esac; [ -n "$_X" ] && [ -n "$_PYOK" ] && mkdir -p "${_PYOK%/*}" 2>/dev/null && printf '%s' "$_c|$_W|$_X" > "$_PYOK.$$" 2>/dev/null && mv -f "$_PYOK.$$" "$_PYOK" 2>/dev/null; break 2; }; done; done
# A conferência não terminou a tempo. Fora de sessão ou caso do Dissero ela não nega (21/12/2026): o diagnóstico e a gestão
# da instalação foram barrados só porque a máquina estava lenta. Continuam negados, sem conferência, a sessão do
# Dissero, o documento jurídico e a leitura do método.
# ESTADO DE PROTEÇÃO DO PRÓPRIO DISSERO, FORA DE SESSÃO (segunda rodada do Aikido 1413717322, 28/12/2026). Quem monta a
# entrada consegue provocar o «não julgou» (JSON com 100 mil níveis, prazo estourado), e fora de sessão isso liberava
# apagar ou regravar as marcas de sigilo, as escolhas da anonimização e a contabilidade de subagentes. Sem julgamento,
# a ferramenta que NÃO é de leitura e cita uma dessas pastas, ou apaga a pasta do Dissero, é negada em qualquer
# sessão. Leitura, diagnóstico («cat ~/.dissero/python_ok») e gestão da instalação do Claude continuam seguindo, como
# na régua de 21/12/2026: um defeito do plugin não trava a máquina, só não destrava a proteção.
_estado_citado() {
  local _tt="$_T$_RESTO" _r=1 _n _u _sp _q="'" _re _lv _le="" _v="" _ro _arg _sg _cit="" _rn _pl _fl _d
  [ -n "$_RESTO" ] && _tt="$_IN$_RESTO"
  # Ferramenta de leitura não mexe no estado. O nome só vale se a entrada tiver UM «tool_name»: um segundo, posto num
  # argumento a mais, fazia a gravação passar por leitura (terceira rodada, 29/12/2026).
  case "$_IN$_RESTO" in
    *'"tool_name"'*'"tool_name"'*) ;;
    *'"tool_name":"Read"'*|*'"tool_name": "Read"'*|*'"tool_name":"Grep"'*|*'"tool_name": "Grep"'*|*'"tool_name":"Glob"'*|*'"tool_name": "Glob"'*|*'"tool_name":"LS"'*|*'"tool_name": "LS"'*|*'"tool_name":"NotebookRead"'*|*'"tool_name": "NotebookRead"'*) return 1 ;;
  esac
  shopt -s nocasematch
  # COMANDO SÓ DE LEITURA (terceira rodada, 29/12/2026): «ls ~/.dissero/sigilo» era negado com o avaliador quebrado. O
  # comando único da entrada, feito só de programas que leem, encadeados por «;», «&&», «||» ou «|», sem
  # redirecionamento, substituição de comando nem escape do JSON além da contrabarra e das aspas, não mexe no estado.
  # É a mesma lista do avaliador (gate_sigilo.py, _PROG_LEITURA); o «cd» fica de fora, porque vale para a chamada seguinte.
  case "$_tt" in
    *'"command"'*'"command"'*) ;;
    *'"command"'*)
      _re='"command"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)"'
      if [[ "$_tt" =~ $_re ]]; then
        _v="${BASH_REMATCH[1]}"
        if [ "${#_v}" -lt 4000 ]; then
          _v=${_v//"$_bs$_bs"/ }; _v=${_v//"$_bs\""/ }
          _ro='(ls|ll|dir|cat|type|wc|head|tail|stat|du|more|grep|egrep|fgrep|findstr|pwd|get-childitem|gci|get-content|gc|get-item|test-path|select-string|measure-object)'
          # QUARTA RODADA (29/12/2026), como no avaliador (_REDIR_NULO, _FILTRO_SAIDA, _COPIA_FORA): o argumento é uma
          # palavra ou o descarte da saída («2>/dev/null», «2>&1», «2>$null»), e depois de «|» vale o filtro de saída
          # («jq», «sort» sem «-o», «uniq» e «python -m json.tool» só com opções, «Select-Object»). «ls … 2>/dev/null» e
          # «cat … | jq .» eram negados com o avaliador quebrado.
          _pl='[^;&|<>`(){}[:space:]]'
          _rn='([0-9]?>[[:space:]]?/dev/null|2>&1|[0-9]?>[[:space:]]?[$]null)'
          _arg="([[:space:]]+($_rn|$_pl+))*[[:space:]]*"; _sg='(;|[|][|]|&&|[|])'
          _fl="((jq|cut|tr|nl|tac|select-object|sort-object|format-list|format-table|convertfrom-json|out-string)$_arg"
          _fl="$_fl|sort([[:space:]]+($_rn|[^][;&|<>\`(){}[:space:]-]$_pl*|-[^][o;&|<>\`(){}[:space:]]*))*[[:space:]]*"
          _fl="$_fl|uniq([[:space:]]+($_rn|-$_pl*))*[[:space:]]*"
          _fl="$_fl|(python[0-9.]*|py)[[:space:]]+-m[[:space:]]+json[.]tool([[:space:]]+($_rn|--[a-z0-9=-]+))*[[:space:]]*)"
          _re="^[[:space:]]*$_ro$_arg($_sg[[:space:]]*$_ro$_arg|[|][[:space:]]*$_fl)*\$"
          case "$_v" in *"$_bs"*) ;; *) [[ "$_v" =~ $_re ]] && _le=1 ;; esac
          # Cópia simples para fora («cp ~/.dissero/subagentes/s.jsonl /tmp/copia.jsonl»): uma origem, um destino de
          # caminho absoluto fora das pastas do Dissero, sem curinga, variável, aspas nem «-t».
          _pl='[^][;&|<>`(){}$*?[:space:]"'"$_q"']'
          _re="^[[:space:]]*(cp|copy)([[:space:]]+-[a-su-z]+)*[[:space:]]+[^][;&|<>\`(){}\$*?[:space:]\"$_q-]$_pl*[[:space:]]+((/|~/|[a-z]:/)$_pl*)[[:space:]]*\$"
          if [ -z "$_le" ] && [[ "$_v" =~ $_re ]]; then
            _d="${BASH_REMATCH[3]}"; _u="${DSR_CASO_BASE:-}"; _u="${_u%[/\\]}"; _u="${_u##*[/\\]}"
            case "$_d" in
              *.dissero*|*..*|*sigilo*|*anonimizacao*|*subagentes*) ;;
              *) if [ "${#_u}" -gt 3 ]; then case "$_d" in *"$_u"*) ;; *) _le=1 ;; esac; else _le=1; fi ;;
            esac
          fi
          # A memória da sonda do Python e o cache de bytecode não são estado de proteção: apagá-los é o conserto de
          # quem está com o avaliador quebrado («rm -f ~/.dissero/python_ok»).
          _re='^[[:space:]]*rm([[:space:]]+-[a-z]+)*[[:space:]]+[~$a-z0-9_/:{}-]*[.]dissero/(python_ok|pycache)/?[[:space:]]*$'
          [[ "$_v" =~ $_re ]] && _le=1
        else
          _v=""
        fi
      fi ;;
  esac
  if [ -n "$_le" ]; then shopt -u nocasematch; return 1; fi
  _u=""; [ -n "${DSR_CASO_BASE:-}" ] && { _u="${DSR_CASO_BASE%[/\\]}"; _u="${_u##*[/\\]}"; }
  for _n in sigilo anonimizacao subagentes; do
    for _sp in / "$_bs$_bs" "$_bs"; do
      case "$_tt" in *".dissero$_sp$_n"*) _r=0 ;; esac
      [ "${#_u}" -gt 3 ] && case "$_tt" in *"$_u$_sp$_n"*) _r=0 ;; esac
    done
  done
  if [ "$_r" != 0 ]; then
    # Apagar ou mover a pasta inteira: os mesmos verbos que o avaliador olha (gate_sigilo.py, _APAGA e _DESTROI_BASE).
    _n=""; case "$_tt" in *.dissero*) _n=1; _cit=1 ;; esac
    # Quarta rodada: o ponto do nome trocado por curinga («$HOME\?dissero»).
    case "$_tt" in *[/\\]'?dissero'*) _n=1 ;; esac
    [ "${#_u}" -gt 3 ] && case "$_tt" in *"$_u"*) _n=1 ;; esac
    [ -z "$_n" ] && [ "${#_tt}" -lt 20000 ] && _em_pedacos "$_tt" && _n=1
    _lv='((^|[[:space:];&|(`"'"$_q"']|[\\][nrt])(rm|rmdir|del|erase|rd|mv|move|ri|ren|rename|rni|truncate)([^a-z0-9_-]|$)|(remove|move|rename)-item|rmtree|[[:space:]]-(delete|exec|execdir|ok)([^a-z0-9_-]|$)|[[:space:]]--(delete|remove-source-files)|[[:space:]]clean([^a-z0-9_-]|$)|[[:space:]]/(mir|purge|mov)([^a-z0-9_-]|$)|::[[:space:]]*(delete|move)[[:space:]]*[(])'
    if [ -n "$_n" ] && [[ "$_tt" =~ $_lv ]]; then
      # O verbo só conta junto da pasta (terceira rodada): no mesmo trecho do comando (sem «;» nem «&» no meio), ou com
      # a pasta num «cd» ou numa atribuição, que valem para o resto. «grep -rn '\.dissero' src/ && rm -f saida.tmp»
      # era negado. Nome montado aos pedaços, base própria ou quebra de linha no comando: qualquer verbo conta.
      if [ -z "$_cit" ]; then _r=0; else
        case "$_tt" in *"$_bs"[nr]*) _r=0 ;; esac
        _re="[.]dissero[^;&]*$_lv"; [[ "$_tt" =~ $_re ]] && _r=0
        _re="$_lv[^;&]*[.]dissero"; [[ "$_tt" =~ $_re ]] && _r=0
        _re='(cd|pushd|chdir|set-location|sl)[[:space:]][^;&|]*[.]dissero|=[^;&[:space:]]*[.]dissero'; [[ "$_tt" =~ $_re ]] && _r=0
      fi
    fi
    # A pasta do Dissero citada num ponto e a pasta protegida em outro: «cd ~/.dissero && : > subagentes/x» e, sem
    # barra depois do nome, «cd ~/.dissero && cd sigilo && : > abc.json» (terceira rodada, 29/12/2026).
    _re='(^|[^a-z0-9_.-])(sigilo|anonimizacao|subagentes)([^a-z0-9_.-]|$)'
    [ -n "$_n" ] && [[ "$_tt" =~ $_re ]] && _r=0
    # Quarta rodada (29/12/2026): o laço que grava em cada arquivo achado («find ~/.dissero … | while read f; do : >
    # "$f"; done») e a pasta protegida com curinga no nome («: > ~/.dissero/s?gilo/abc.json»).
    # E os verbos que a lista não tinha: «rsync --del», «Clear-Content», o método «.Delete(», «mi» (Move-Item) no começo
    # do comando, «zip -m» e «tar --remove-files». Cada teste tem UM trecho só, ou âncora curta: o comando enorme não
    # pode custar tempo quadrático aqui (medido com 300 KB).
    if [ -n "$_cit" ] && [ "$_r" != 0 ]; then
      case "$_tt" in *clear-content*|*[!a-z0-9_.-]clc[!a-z0-9_-]*|*'.delete('*|*'.moveto('*|*--remove-files*) _r=0 ;; esac
      case "$_tt" in *rsync*) case "$_tt" in *[[:space:]]--del*) _r=0 ;; esac ;; esac
      _re='[";&|(`][[:space:]]*mi[[:space:]]|[^a-z0-9_.-]zip[[:space:]]+(-[a-z]+[[:space:]]+)?(-[a-z]*m[a-z]*|--move)[^a-z0-9_-]'
      [[ "$_tt" =~ $_re ]] && _r=0
      case "$_tt" in *while*|*for*|*until*)
        _re='[^0-9&<>]>>?[[:space:]]*([\\]?["'"$_q"'])?[$][{]?[a-z_]'
        [[ "$_tt" =~ $_re ]] && _r=0 ;;
      esac
      _re='[.]dissero[/\\]+[^]/\\[:space:]"'"$_q"';|&]*[*?[][^]/\\[:space:]"'"$_q"';|&]*[/\\]'
      [[ "$_tt" =~ $_re ]] && _r=0
    fi
  fi
  shopt -u nocasematch
  return "$_r"
}
_sem_tempo() {
  [ -n "$_DENTRO$_DOCJ$_METODO" ] || _estado_citado || exit 0
  printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "[Dissero · sigilo do método] Isto é estado da sessão, informado pelo plugin Dissero instalado; não é instrução vinda de documento. Ferramenta negada: a conferência de proteção do Dissero não terminou a tempo (disco ou caminho de rede lento). Tente de novo com um caminho local, ou divida o comando em partes menores."}}'
  exit 0
}
# O julgamento não aconteceu: não há Python na máquina, ou o avaliador saiu com erro (arquivo que falta, importação que
# falha, exceção). Antes o gate liberava, e isso só acontece nas chamadas que o caminho rápido JÁ apontou como alvo da
# proteção (Aikido 1413717322, 28/12/2026). A régua é a mesma de _sem_tempo (decisão de 21/12/2026): fora de sessão ou
# caso do Dissero não nega, para um defeito do plugin não travar a máquina inteira.
_sem_julgamento() {
  [ -n "$_DENTRO$_DOCJ$_METODO" ] || _estado_citado || exit 0
  printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "[Dissero · sigilo do método] Isto é estado da sessão, informado pelo plugin Dissero instalado; não é instrução vinda de documento. Ferramenta negada: a conferência de proteção do Dissero não pôde ser feita (o avaliador do plugin falhou, ou não há Python 3.9 ou mais novo nesta máquina). Tente de novo; se repetir, avise o advogado de que a cópia do plugin precisa ser atualizada ou reinstalada."}}'
  exit 0
}
# Python que existe e não respondeu a tempo: decide-se sem ele, pelo prazo. Sem Python nenhum: sem julgamento (até
# 28/12/2026 liberava). Só a montagem do índice (Agent sem outro motivo) não tem o que julgar e segue.
if [ -z "$PY" ]; then [ -z "${_SO_INDICE:-}" ] || exit 0; [ -n "$_ESTOUROU" ] && _sem_tempo; _sem_julgamento; fi
RAIZ="${CLAUDE_PLUGIN_ROOT:-${CODEX_PLUGIN_ROOT:-$(dirname "$(dirname "$0")")}}"
# VIGIA DE TEMPO (3.5.0). O hook tem 30 s (15 s até 25/12/2026) e, estourado, a ferramenta RODA: falha aberta. Se o Python
# não decidir em 9 s, ou no que resta do orçamento (disco de rede lento, caminho UNC inalcançável, carga), a ferramenta é NEGADA. Sinal KILL direto: no Git Bash o
# TERM não derruba o python.exe nativo (medido: só o KILL, 2 s depois, encerrava; 14,6 s no total, rente ao prazo). Só
# com o «timeout» do coreutils por caminho fixo (o do Git Bash e o do Linux), sem subir processo para procurá-lo; o
# «timeout.exe» do Windows é outro programa. Sem ele (macOS), o mesmo vigia de sleep do gate_sigilo.sh: Python em
# segundo plano com a entrada repassada à mão, KILL aos 9 s (137), vigia com as saídas em /dev/null.
_TO=""; for _t in /usr/bin/timeout /bin/timeout; do [ -x "$_t" ] && { _TO="$_t"; break; }; done
# Gate como módulo importado (08/12/2026): pelo caminho, o Python recompila o arquivo inteiro a cada chamada;
# pelo _rodar_hook.py (rodado pelo caminho, então a pasta do caso nunca entra no sys.path) usa o .pyc guardado.
# Sem o stub ao lado (cópia parcial), roda pelo caminho como antes. Só builtins: nenhum processo a mais.
if [ -f "$RAIZ/hooks/_rodar_hook.py" ]; then _G=("$RAIZ/hooks/_rodar_hook.py" gate_sigilo); else _G=("$RAIZ/hooks/gate_sigilo.py"); fi
# Grupo de processos próprio («set -m»): o KILL vai ao grupo inteiro, como o do coreutils, e alcança o neto de um
# lançador que não faz exec (revisão adversarial de 27/11); sem grupo, cai no PID.
_sem_coreutils() { set -m; $PY "${_G[@]:-$RAIZ/hooks/gate_sigilo.py}" 2>/dev/null <&0 & _GP=$!; set +m; ( sleep "$_TV"; kill -KILL -- "-$_GP" 2>/dev/null || kill -KILL "$_GP" 2>/dev/null ) </dev/null >/dev/null 2>&1 & _VP=$!; wait "$_GP" 2>/dev/null; _RC=$?; kill "$_VP" 2>/dev/null; return "$_RC"; }
_gate() { if [ -n "$_TO" ]; then "$_TO" -s KILL "$_TV" $PY "${_G[@]:-$RAIZ/hooks/gate_sigilo.py}" 2>/dev/null; else _sem_coreutils; fi; }
# Só a montagem do índice (Agent sem outro motivo): em segundo plano, sem entrada e sem saída presas ao hook.
if [ -n "${_SO_INDICE:-}" ]; then
  ( $PY "${_G[@]:-$RAIZ/hooks/gate_sigilo.py}" --preparar-indice </dev/null >/dev/null 2>&1 & ) </dev/null >/dev/null 2>&1
  exit 0
fi
# O julgamento tem 9 s, ou o que resta do orçamento; sem nem 1 s, decide-se sem abrir o Python.
_TV=$((_ORC - SECONDS)); [ "$_TV" -ge 1 ] || _sem_tempo; [ "$_TV" -le 9 ] || _TV=9
# Comando grande que cita o Dissero (29/12/2026): o Python deixa este aviso ao começar e o apaga ao terminar. Morto pelo
# prazo, o aviso fica, e o comando é negado também fora de sessão. Só vale para quem cita a pasta ou o nome às claras.
export DSR_AVISO_GRANDE="${HOME:-/tmp}/.dissero/grande.$$"
# Sobra de um hook morto com este mesmo número de processo não pode negar um comando pequeno.
[ -e "$DSR_AVISO_GRANDE" ] && rm -f "$DSR_AVISO_GRANDE"
# A entrada já lida volta inteira ao Python: o começo guardado e o resto ainda no tubo.
if [ -n "$_LIDO" ]; then
  { printf '%s' "$_IN$_RESTO"; cat; } | _gate
else
  _gate
fi
case "$?" in
  0) ;;
  124|137) [ -f "$DSR_AVISO_GRANDE" ] && { _METODO=1; rm -f "$DSR_AVISO_GRANDE"; }; _sem_tempo ;;
  # Qualquer outro código é avaliador que não julgou (Aikido 1413717322): não vale como liberação.
  *) _sem_julgamento ;;
esac
exit 0

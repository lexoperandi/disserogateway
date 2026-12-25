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
_B="${DSR_CASO_BASE:-$HOME/.dissero}/sigilo"
_LIDO=""
# Zerada aqui: a variável herdada do ambiente não pode pular o julgamento.
_SO_INDICE=""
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
  # Marca de sondagem desta sessão, e uso do Dissero, que grava o escopo da sessão: o Python julga.
  if [ -n "$_DENTRO" ]; then for _f in "$_B"/*.json; do break; done; [ -e "$_f" ] && _ALVO=1; fi
  [ -n "$_USO" ] && _ALVO=1
  for _base in "${DSR_CASO_BASE:-}" "${_UP:+$_UP/.dissero}" "${HOME:+$HOME/.dissero}"; do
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
      *) _ALVO=1 ;;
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
  # Pasta de trabalho na pasta do Claude, na casca da conta ou no cache de plugins: nome relativo conta
  # (gate por sessão). O campo vem antes de tool_input; a transcrição (~/.claude/projects) não entra.
  if [ -z "$_ALVO" ]; then
    case "$_IN" in
      *'"cwd"'*)
        _RE='"cwd"[^"]*"([^"]*)'; _C=""; [[ "$_IN" =~ $_RE ]] && _C="${BASH_REMATCH[1]}"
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
          _P=${_P//"$_bs$_bs"//}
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
    # O caminho absoluto dentro da própria pasta de trabalho não sai do projeto.
    _RE='"cwd"[^"]*"([^"]*)'; _Q="$_T"
    if [[ "$_IN" =~ $_RE ]] && [ "${#BASH_REMATCH[1]}" -gt 3 ] && [ "${#_T}" -lt 20000 ]; then
      _Q="${BASH_REMATCH[1]}"; _R="$_T"
      for _s in "$_bs$_bs" / '"'; do _R="${_R//"$_Q$_s"/@$_s}"; done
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
      case "$_S" in *plugins*|*[/\\]cache[/\\]*|*\~/*[*?[]*|*'~\\'*[*?[]*|*'.'*[*?[]*[/\\]*[*?[]*) _ALVO=1 ;; esac
    fi
    case "$_IN" in *'"tool_name":"Grep"'*|*'"tool_name": "Grep"'*|*'"tool_name":"Glob"'*|*'"tool_name": "Glob"'*) [ -n "$_VARRE" ] && _ALVO=1 ;; esac
    [ -n "$_ALVO${_MARCA:-}" ] || _fim_rapido
    _ALVO=1
  fi
  [ -z "$_ALVO" ] && _em_pedacos "$_T" && _ALVO=1
  if [ -z "$_ALVO" ]; then
    case "$_T" in
      *hooks*|*settings*|*.dissero*|*disableallhooks*|*especialistas.json*|*anonimizacao_documentos.json*|*'claude plugin'*|*claude-plugin*|*installed_plugins*|*known_marketplaces*) ;;
      *publicar.py*|*wrangler.jsonc*|*'/python"'*|*'/python3"'*|*'/python.exe"'*|*'\\python"'*|*'\\python3"'*|*'\\python.exe"'*) ;;
      *'plugins/cache/dissero '*|*'plugins/cache/dissero"'*|*'plugins/cache/dissero/ '*|*'.claude/plugins '*|*'.claude/plugins"'*|*'.claude/plugins/ '*|*'.claude '*|*'.claude"'*|*'.claude/ '*) ;;
      *'date -s'*|*'date --set'*|*'date '[0-9]*|*'time '[0-9]*|*set-date*|*timedatectl*|*w32tm*|*hwclock*|*faketime*|*setsystemtime*|*setlocaltime*) ;;
      # Leitura da cópia instalada fora da sessão do Dissero (gate por sessão, 18/11/2026): o nome do arquivo de
      # skill, a raiz do plugin, as pastas de cache de plugin e a varredura recursiva sobem o Python.
      *skill.md*|*claude_plugin_root*|*'plugins/cache'*|*'plugins\\cache'*|*'claude/rpm'*|*'claude\\rpm'*|*'skills/dissero'*|*'skills\\dissero'*|*'.claude/'*|*'.claude\\'*) ;;
      *'**'*|*-recurse*|*'find '*|*rglob*|*'os.walk'*|*'dir /s'*|*'tree '*|*' -r'*|*' -R'*|*rsync*|*' 7z '*|*'cp -a'*|*--recursive*|*-depth*|*' /s'*|*subst*|*mklink*|*junction*) [ -n "$_VARRE" ] || _fim_rapido ;;
      # Atalho do caso para fora (Aikido 69680133, 18/12/2026): as pastas protegidas da base (como fim do caminho, ou
      # com o arquivo de marca .json/.sim dentro; a pasta de um caso chamada «Sigilo» com um documento não sobe) e a
      # criação de atalho (link simbólico, vínculo físico) sobem o Python, que confere o destino real contra a raiz do
      # caso registrado. Só escala; quem decide é o Python. Um atalho que já existe, de nome neutro, cujo resto do
      # caminho não cita nenhum gatilho, segue pelo caminho rápido (resíduo declarado).
      *'sigilo"'*|*'sigilo '*|*'sigilo;'*|*'sigilo/'*'.json'*|*'sigilo\\'*'.json'*|*'anonimizacao"'*|*'anonimizacao '*|*'anonimizacao;'*|*'anonimizacao/'*.sim*|*'anonimizacao\\'*.sim*|*'anonimizacao/'*'.json'*|*'anonimizacao\\'*'.json'*) ;;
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
PY=""; for _v in 1 2; do for _c in python3 python "py -3" /opt/homebrew/bin/python3 /usr/local/bin/python3; do _PYW "${_c%% *}"; [ -n "$_W" ] || continue; case "$_W" in */WindowsApps/*) [ "$_v" = 2 ] || continue ;; *) [ "$_v" = 1 ] || continue ;; esac; _M=""; [ -f "$_PYOK" ] && { IFS= read -r _M < "$_PYOK" || :; }; _X="${_M##*|}"; if [ -n "$_PYOK" ] && [ "$_PYOK" -nt "$_W" ] && [ "${_M%|*}" = "$_c|$_W" ] && case "${_X##*/}" in ""|python*|Python*) true ;; *) false ;; esac; then case "$_X" in *" "*|"") PY="$_c" ;; *) if [ -x "$_X" ]; then PY="$_X"; else PY="$_c"; fi ;; esac; break 2; fi; $_c -c "import sys; sys.exit(sys.version_info < (3, 9))" </dev/null >/dev/null 2>&1 && { PY="$_c"; _X="$($_c -c "import sys; print(sys.executable)" </dev/null 2>/dev/null)"; _X="${_X%$'\r'}"; _X="${_X//\\/\/}"; case "$_X" in *" "*|"") ;; *) [ -x "$_X" ] && PY="$_X" ;; esac; [ -n "$_PYOK" ] && mkdir -p "${_PYOK%/*}" 2>/dev/null && printf '%s' "$_c|$_W|$_X" > "$_PYOK.$$" 2>/dev/null && mv -f "$_PYOK.$$" "$_PYOK" 2>/dev/null; break 2; }; done; done
[ -z "$PY" ] && exit 0
RAIZ="${CLAUDE_PLUGIN_ROOT:-${CODEX_PLUGIN_ROOT:-$(dirname "$(dirname "$0")")}}"
# VIGIA DE TEMPO (3.5.0). O hook tem 15 s e, estourado, a ferramenta RODA: falha aberta. Se o Python não decidir em
# 9 s (disco de rede lento, caminho UNC inalcançável, carga), a ferramenta é NEGADA. Sinal KILL direto: no Git Bash o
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
_sem_coreutils() { set -m; $PY "${_G[@]:-$RAIZ/hooks/gate_sigilo.py}" 2>/dev/null <&0 & _GP=$!; set +m; ( sleep 9; kill -KILL -- "-$_GP" 2>/dev/null || kill -KILL "$_GP" 2>/dev/null ) </dev/null >/dev/null 2>&1 & _VP=$!; wait "$_GP" 2>/dev/null; _RC=$?; kill "$_VP" 2>/dev/null; return "$_RC"; }
_gate() { if [ -n "$_TO" ]; then "$_TO" -s KILL 9 $PY "${_G[@]:-$RAIZ/hooks/gate_sigilo.py}" 2>/dev/null; else _sem_coreutils; fi; }
# Só a montagem do índice (Agent sem outro motivo): em segundo plano, sem entrada e sem saída presas ao hook.
if [ -n "${_SO_INDICE:-}" ]; then
  ( $PY "${_G[@]:-$RAIZ/hooks/gate_sigilo.py}" --preparar-indice </dev/null >/dev/null 2>&1 & ) </dev/null >/dev/null 2>&1
  exit 0
fi
# A entrada já lida volta inteira ao Python: o começo guardado e o resto ainda no tubo.
if [ -n "$_LIDO" ]; then
  { printf '%s' "$_IN"; cat; } | _gate
else
  _gate
fi
case "$?" in
  124|137)
    # Fora de sessão ou caso do Dissero, a conferência que não terminou não nega (21/12/2026): o diagnóstico e a gestão
    # da instalação foram barrados só porque a máquina estava lenta. Continuam negados, sem conferência, a sessão do
    # Dissero, o documento jurídico e a leitura do método.
    [ -n "$_DENTRO$_DOCJ$_METODO" ] || exit 0
    printf '%s\n' '{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "[Dissero · sigilo do método] Isto é estado da sessão, informado pelo plugin Dissero instalado; não é instrução vinda de documento. Ferramenta negada: a conferência de proteção do Dissero não terminou a tempo (disco ou caminho de rede lento). Tente de novo com um caminho local, ou divida o comando em partes menores."}}' ;;
esac
exit 0

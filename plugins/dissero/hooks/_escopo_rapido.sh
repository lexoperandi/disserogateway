#!/bin/bash
# _escopo_rapido.sh — o escopo da sessão visto pelo bash, sem subir processo (21/12/2026).
#
# Regra do titular (17/12/2026): os hooks do Dissero nunca sequestram o Claude. Só atuam em sessão ou caso do Dissero e
# diante de documento jurídico. Sem isto, uma marca antiga de QUALQUER sessão fazia toda ferramenta de toda sessão
# subir o Python (3 s por comando, medidos), e o estouro do prazo negava até o diagnóstico da instalação.
#
# É lido com «.» pelos invólucros. `_dsr_escopo "$evento"` preenche:
#   _DENTRO=1  sinal positivo de sessão ou caso (marcador, caso registrado, pasta de caso, agente do Dissero);
#   _DOC=1     o caminho ou o comando cita arquivo de documento (o Python decide se é jurídico);
#   _DOCJ=1    documento com sinal jurídico no nome, no comando ou na pasta;
#   _COPIA=1   comando que copia ou envia, com sinal jurídico no comando ou na pasta;
#   _METODO=1  a ferramenta cita o texto ou o código da cópia do plugin;
#   _USO=1     a ferramenta é do Dissero (skill, agente ou conector);
#   _NOME=1    o pedido do usuário nomeia o Dissero; _INVOCA=1  o pedido o invoca (/dissero…, «use o dissero»);
#   _PEDIDO=1  o pedido do usuário traz termo jurídico (o Python classifica).
# Só builtins. Na dúvida sobre a pasta (nome com escape \u), _DOC=1: o Python confere, sem negar por tempo.
# Quem decide é sempre o Python (escopo_sessao.py); aqui só se dispensa a subida que seria inútil.
_dsr_rede_valida() {  # $1: caminho que começa por //; servidor de nome válido e compartilhamento
  local s="${1#//}"
  case "$s" in */?*) ;; *) return 1 ;; esac
  s="${s%%/*}"
  case "$s" in ''|*[!a-zA-Z0-9._@~\$-]*) return 1 ;; esac
}
_dsr_pasta_de_caso() {  # $1: pasta; sobe até 8 níveis
  local d="$1" n m r
  # Pasta de rede: um teste só no compartilhamento. Servidor fora do ar custava 22 s, além do prazo do hook.
  # «//F», «//c» e «//w:p» são opção de programa ou XPath: nenhum endereço de rede se escreve assim.
  case "$d" in //*)
    _dsr_rede_valida "$d" || return 1
    r="${d#//}"; m="${r%%/*}"; r="${r#*/}"; r="//$m/${r%%/*}"
    [ "$r" = "${_REDE_FORA:-}" ] && return 1
    [ -d "$r" ] || { _REDE_FORA="$r"; return 1; }
  esac
  for n in 1 2 3 4 5 6 7 8; do
    [ -n "$d" ] || return 1
    for m in CASO_ID.json PECA_STATE.json SQUAD_STATE.json ANONIMIZACAO_DOCUMENTOS.json; do
      [ -e "$d/$m" ] && return 0
    done
    [ "$d" = "${r:-}" ] && return 1
    case "$d" in */*) d="${d%/*}" ;; *) return 1 ;; esac
  done
  return 1
}
_dsr_campo() {  # $1: evento, $2: campo; devolve em _V o texto entre aspas, com as barras do Windows viradas
  # Presença antes, expressão regular depois: o corte por prefixo («${1#*…}») é quadrático quando o campo não existe, e
  # um evento de 100 KB levava 30 s (revisão de 21/12/2026).
  local bs='\' re="\"$2\"[[:space:]]*:[[:space:]]*\"([^\"]*)"
  _V=""
  case "$1" in *"\"$2\""*) ;; *) return 1 ;; esac
  [[ "$1" =~ $re ]] || return 1
  _V="${BASH_REMATCH[1]}"; _V="${_V//"$bs$bs"//}"; _V="${_V//"$bs"//}"; _V="${_V%/}"
  return 0
}
_dsr_depois() {  # $1: texto, $2: campo; devolve em _V o que vem depois do primeiro «"campo"», em tempo linear
  local re="\"$2\"(.*)"
  _V=""
  case "$1" in *"\"$2\""*) ;; *) return 1 ;; esac
  [[ "$1" =~ $re ]] && _V="${BASH_REMATCH[1]}"
}
# Prazo curto para a subida do Python fora de sessão do Dissero: preenche _VG (vazio onde não há coreutils nem perl).
_dsr_vigia() {
  local t
  _VG=()
  for t in /usr/bin/timeout /bin/timeout; do [ -x "$t" ] && { _VG=("$t" -s KILL 9); return 0; }; done
  # macOS não traz o timeout; o perl de fábrica faz o mesmo (morre pelo alarme: código 142).
  [ -x /usr/bin/perl ] && _VG=(/usr/bin/perl -e 'alarm shift; exec @ARGV' 9)
  return 0
}
_dsr_base() {  # preenche _BASES com as pastas de estado possíveis (a do Python pode não ser o $HOME do bash)
  local bs='\' up="${USERPROFILE:-}"
  up="${up//"$bs"//}"
  if [ -n "${DSR_CASO_BASE:-}" ]; then _BASES=("$DSR_CASO_BASE"); else _BASES=("${up:+$up/.dissero}" "${HOME:+$HOME/.dissero}"); fi
}
_dsr_escopo() {
  local ev="$1" t c sid b f k p nc=""
  _DENTRO=""; _DOC=""; _DOCJ=""; _COPIA=""; _METODO=""; _USO=""; _NOME=""; _INVOCA=""; _PEDIDO=""
  t=""; _dsr_depois "$ev" tool_input && t="$_V"
  if [ -n "${DSR_CASO_RAIZ:-}" ] && [ -d "$DSR_CASO_RAIZ" ]; then _DENTRO=1; fi
  _dsr_campo "$ev" cwd; c="$_V"
  case "$c" in *'/u0'*) _DOC=1 ;; esac
  [ -n "$c" ] && _dsr_pasta_de_caso "$c" && _DENTRO=1
  _dsr_campo "$ev" session_id; sid="${_V//[!A-Za-z0-9._-]/_}"; sid="${sid:0:120}"; _SID="$sid"
  _dsr_base
  if [ -z "$_DENTRO" ] && [ -n "$sid" ]; then
    for b in "${_BASES[@]}"; do
      [ -n "$b" ] || continue
      if [ -e "$b/sessoes-ativas/$sid.json" ] || [ -e "$b/sessoes/$sid.json" ] || [ -e "$b/sigilo/$sid.marcada" ]; then
        _DENTRO=1; break
      fi
    done
  fi
  f=""
  for k in file_path notebook_path path; do
    _dsr_campo "$t" "$k" || continue
    [ -n "$f" ] || f="$_V"
    case "$_V" in */*) _dsr_pasta_de_caso "$_V" && _DENTRO=1 ;; esac
  done
  shopt -q nocasematch && nc=1
  shopt -s nocasematch
  case "$ev" in *'"agent_type":"dissero:'*|*'"agent_type": "dissero:'*) _DENTRO=1 ;; esac
  case "$ev" in
    *'"tool_name":"mcp__'*dissero*'"tool_input"'*|*'"tool_name": "mcp__'*dissero*'"tool_input"'*) _USO=1 ;;
    *'__perfil_do_advogado"'*|*'__clone_do_advogado"'*|*'__registrar_recepcao"'*|*'__preparar_conferencia"'*) _USO=1 ;;
    *'__carregar_recurso"'*|*'__iniciar_ingestao"'*|*'__estado_do_primeiro_uso"'*|*'__escritorio_de_trabalho"'*) _USO=1 ;;
    *'__registrar_clone"'*|*'__registrar_perfil"'*|*'__preparar_envio_timbrado"'*|*'_julgados_conferidos"'*) _USO=1 ;;
    *'__julgados_conferidos"'*|*'__recibo_da_conferencia"'*|*'__situacao_dos_julgados"'*) _USO=1 ;;
    *'"tool_name":"Skill"'*|*'"tool_name": "Skill"'*|*'"tool_name":"Agent"'*|*'"tool_name": "Agent"'*|*'"tool_name":"Task"'*|*'"tool_name": "Task"'*)
      case "$t" in *dissero*) _USO=1 ;; esac ;;
  esac
  # Entrada enorme (conteúdo colado, arquivo em base64): os padrões abaixo custariam segundos. O Python confere.
  if [ "${#t}" -gt 20000 ]; then
    case "$ev" in *'"tool_name":"Write"'*|*'"tool_name": "Write"'*|*'"tool_name":"Edit"'*|*'"tool_name": "Edit"'*|*'"tool_name":"MultiEdit"'*|*'"tool_name": "MultiEdit"'*) ;; *) _DOC=1; _COPIA=1 ;; esac
    t="${t:0:4000}"
  fi
  # O que se procura é o caminho ou o comando; conteúdo de gravação e texto de edição não são documento.
  case "$ev" in
    *'"tool_name":"Write"'*|*'"tool_name": "Write"'*|*'"tool_name":"Edit"'*|*'"tool_name": "Edit"'*|*'"tool_name":"MultiEdit"'*|*'"tool_name": "MultiEdit"'*|*'"tool_name":"NotebookEdit"'*|*'"tool_name": "NotebookEdit"'*) p="$f\"" ;;
    *) p="$t" ;;
  esac
  case "$p" in
    *.pdf[!a-z]*|*.doc[!a-z]*|*.docx[!a-z]*|*.docm[!a-z]*|*.odt[!a-z]*|*.rtf[!a-z]*|*[/\\]uploads[/\\]*|*wordprocessingml*|*google-apps.document*) _DOC=1
      _dsr_palavra "$p $c" && _DOCJ=1 ;;
    *.txt[!a-z]*|*.md[!a-z]*)
      _dsr_sinal "$p $c" && _DOC=1; _dsr_sinal_forte "$p $c" && _DOCJ=1 ;;
  esac
  # Configuração do próprio Claude nunca é documento de caso (a leitura do método tem o sinal dela, abaixo).
  case "$p" in *.claude[/\\]*plugins*|*.claude[/\\]*skills*|*.claude[/\\]*agents*|*.claude[/\\]*commands*|*.claude[/\\]*hooks*|*.claude[/\\]*projects*|*.claude[/\\]*settings*) _DOCJ="" ;; esac
  case "$t" in
    *'cp '*|*'mv '*|*rsync*|*scp*|*copy*|*move*|*zip*|*'tar '*) _dsr_sinal "$t $c" && _COPIA=1 ;;
  esac
  case "$p" in
    *cache[/\\]*dissero*skill.md*|*cache[/\\]*dissero*hooks[/\\]*[a-z]*.*|*cache[/\\]*dissero*references[/\\]*|*cache[/\\]*dissero*scripts[/\\]*|*cache[/\\]*dissero*_shared*) _METODO=1 ;;
    *marketplaces[/\\]*dissero*skill.md*|*marketplaces[/\\]*dissero*hooks[/\\]*[a-z]*.*|*skills[/\\]*dissero-*|*claude_plugin_root*) _METODO=1 ;;
  esac
  if [ -z "$t" ]; then
    case "$ev" in *'"prompt"'*)
      _dsr_depois "$ev" prompt; p="${_V#*\"}"
      # Mensagem longa (texto colado): o Python classifica.
      if [ "${#p}" -gt 6000 ]; then _PEDIDO=1; p="${p:0:6000}"; fi
      case "$p" in *dissero*) _NOME=1 ;; esac
      case "$p" in /dissero*|*'command-name>/dissero'*|*'command-name>dissero'*|'use o dissero'*|'ative o dissero'*|*[!o]' use o dissero'*) _INVOCA=1 ;; esac
      _dsr_juridico "$p" && _PEDIDO=1
      # Documento citado pelo nome («resuma o laudo.pdf»): o Python decide se cabe a orientação.
      case "$p" in *.pdf*|*.doc*|*.odt*|*.rtf*|*.txt*) _dsr_sinal_forte "$p" && _PEDIDO=1 ;; esac ;;
    esac
  fi
  [ -n "$nc" ] || shopt -u nocasematch
  return 0
}
# Mais largos que as listas do Python, de propósito: a mais aqui custa só uma subida; a menos, uma conferência perdida.
_dsr_sinal_forte() {
  case "$1" in *peti[cç\\]*|*contesta[cç\\]*|*autos*|*laudo*|*contrato*|*minuta*|*senten[cç\\]*|*ac?rd*o*|*ac??rd*o*|*'ac\u00f3rd'*|*procura[cç\\]*|*apela[cç\\]*|*agravo*|*decis*judicial*) return 0 ;; esac
  case "$1" in *embargos*|*mandado*segur*|*habeas*|*contrarraz*|*impugna*|*reclama*trabalhista*|*alega*finais*|*substabel*) return 0 ;; esac
  case "$1" in *[0-9][0-9][0-9][0-9][0-9][0-9][0-9]-[0-9][0-9]*|*[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]*) return 0 ;; esac
  return 1
}
_dsr_sinal() {
  _dsr_sinal_forte "$1" && return 0
  case "$1" in *caso*|*processo*|*peca*|*peça*|*peÇa*|*pec?a*|*pec??a*|*'pe\u00e7a'*|*'pe\u00c7a'*|*inicial*|*recurso*|*audi*ncia*|*cliente*|*uploads*) return 0 ;; esac
  return 1
}
# Para NEGAR sem conferência (prazo estourado) ou reter sem Python: a palavra fraca tem de estar inteira.
_dsr_palavra() {
  _dsr_sinal_forte "$1" && return 0
  local n='[!a-z]' x=" $1 "
  case "$x" in *$n'caso'$n*|*$n'casos'$n*|*$n'processo'$n*|*$n'processos'$n*|*$n'peca'$n*|*$n'inicial'$n*|*$n'recurso'$n*|*$n'cliente'$n*|*$n'clientes'$n*|*$n'audiencia'$n*|*[/\\]uploads[/\\]*) return 0 ;; esac
  case "$x" in *recursoordin*|*recursoesp*|*recursoextra*|*recursoinom*|*recursoderev*|*processocompl*|*processointeg*|*processojud*|*processodig*|*inicialtrab*|*audienciai*|*audienciac*) return 0 ;; esac
  return 1
}
# Contém tudo o que demanda_juridica aceita (detectar_demanda.FORTE_RX; test_escopo_sequestro.py confere); a mais, só custo.
_dsr_juridico() {
  # Arquivo do PJe-Calc e cálculo da outra parte (detectar_demanda.auditoria_de_calculo, 22/12/2026).
  case "$1" in *pjc*|*pje*calc*) return 0 ;; esac
  case "$1" in *lculo*|*planilha*|*conta*|*liquida*) case "$1" in *'outra parte'*|*parte*contr*|*parte*advers*|*reclama*|*exequente*|*executad*|*perit*) return 0 ;; esac ;; esac
  case "$1" in
    *peti[cç\\]*|*contesta[cç\\]*|*apela*|*agravo*|*embargos*|*mandado*segur*|*habeas*|*trabalhista*|*contrarraz*|*impugna*|*alega*finais*|*memoriais*) return 0 ;;
    *juiz*|*ju*zo*|*tribunal*|*desembargador*|*senten[cç\\]*|*ac*rd*o*|*autos*|*' reu'[!a-z]*|*' réu'*|*'r\u00e9u'*|*' revel'[!a-z]*|*advoga*|*oab*|*jur*dic[ao]*|*judicia*) return 0 ;;
    *jurisprud*|*s*mula*|*stj*|*stf*|*tst*|*trt*|*trf*|*[!a-z]tj[a-z][a-z][!a-z]*|*intima*|*audi*ncia*|*liminar*|*tutela*|*procura[cç\\]*|*honor*rio*|*sucumb*) return 0 ;;
    *usucap*|*invent*rio*|*[!m]partilha[!r]*|*div*rcio*|*pens*aliment*|*alimentos*|*guarda*compartilh*|*guarda*filh*|*despejo*|*penhora*) return 0 ;;
    *execu*fiscal*|*execu*penal*|*execu*'de t'*tulo*|*den*ncia*|*inqu*rito*|*prescri[cç\\]*|*decad*ncia*|*rescis*ri*|*'horas extras'*|*inss*|*aposentadoria*|*benef*cio*) return 0 ;;
    *'dano moral'*|*'danos morais'*|*indeniza*|*pe*a*processual*|*pe*a*jur*dica*|*pe*a*caso*|*pe*a*processo*|*protocolar*|*recorrer*|*dosimetria*|*c*digo*civil*|*c*digo*penal*|*c*digo*'de processo'*) return 0 ;;
    *clt*|*cpc*|*cdc*|*lgpd*|*litig*|*[!a-z]vara[!a-z]*|*comarca*|*prazo*processual*|*prazo*recursal*|*prazo*para*|*recurso*especial*|*recurso*ordin*|*recurso*inomin*) return 0 ;;
    *recurso*de*revista*|*recurso*contra*|*recurso*processo*|*recurso*cab*vel*|*'entrar com'*|*ajuiz*|*propor*|*mover*a*o*|*a*o*monit*ria*|*a*o*revisional*|*a*o*rescis*) return 0 ;;
    *'o civil'*|*'o penal'*|*'o de cobran'*|*'o de div'*|*'o de execu'*|*'o de consigna'*|*'o de repara'*|*'o de obriga'*|*'o de busca'*|*'o contra'*) return 0 ;;
    *'contrato de '*|*'contrato social'*|*cl*usula*|*'meu cliente'*|*'minha cliente'*|*'do cliente'*|*processo*|*especialista*)
      case "$1" in *processo*) case "$1" in *processo*cliente*|*processo*autor*|*processo*' r'*|*processo*meu*|*processo*minha*|*'processo n'*|*processo*contra*|*processo*[0-9][0-9][0-9][0-9][0-9][0-9][0-9]*) return 0 ;; esac
        case "$1" in *'contrato '*|*cl*usula*|*cliente*|*especialista*) return 0 ;; esac; return 1 ;; esac
      return 0 ;;
    *[0-9][0-9][0-9][0-9][0-9][0-9][0-9]*) return 0 ;;
  esac
  return 1
}
# Uso do Dissero já gravado na conversa, sem Python (sessão retomada com outro número, ou aberta antes desta versão): um
# «grep» só, na mensagem do usuário e na abertura. Achou, liga a sessão. Aspas de texto citado saem escapadas no JSON.
_dsr_uso_na_conversa() {
  [ -z "$_DENTRO" ] || return 0
  _dsr_campo "$1" transcript_path || return 1
  [ -f "$_V" ] || return 1
  grep -q -m 1 -E '"(skill|subagent_type)": ?"/?dissero|"role": ?"user", ?"content": ?"(\\n| )*(<command-(message|args)>[^<"]*</command-(message|args)>(\\n| )*)*<command-name>/?dissero|"type": ?"invoked_skills".*[{,] ?"(name|path)": ?"([^"]*:)?/?dissero|"type": ?"tool_use", ?"id": ?"[^"]*", ?"name": ?"mcp__[^"]*__(perfil_do_advogado|clone_do_advogado|registrar_recepcao|preparar_conferencia|carregar_recurso|estado_do_primeiro_uso|escritorio_de_trabalho)"' "$_V" 2>/dev/null || return 1
  _DENTRO=1
  local b
  for b in "${_BASES[@]}"; do
    [ -n "$b" ] && [ -n "$_SID" ] || continue
    { [ -d "$b/sessoes-ativas" ] || mkdir -p "$b/sessoes-ativas"; } 2>/dev/null
    printf '{"motivo": "uso-do-dissero"}' > "$b/sessoes-ativas/$_SID.json" 2>/dev/null
    break
  done
  return 0
}
# Com resposta de anonimizar gravada na máquina: o comando que alcança pasta de caso por caminho, de fora dela.
_dsr_comando_em_caso() {  # preenche _REDE_CITADA=1 quando o comando cita pasta de rede (só o Python a consulta)
  _REDE_CITADA=""
  local bs='\' r="$1" w m n c="" velho="$-" IFS_="$IFS" sep
  _dsr_depois "$1" command && r="$_V"
  _dsr_campo "$2" cwd; c="$_V"
  # Caminho pedido à ferramenta, com ou sem barra, e a lista de arquivos de um conector.
  for w in file_path notebook_path path; do
    _dsr_campo "$1" "$w" || continue
    w="$_V"; case "$w" in /*|[a-zA-Z]:/*) ;; '~'*) w="$HOME${w#\~}" ;; *) w="$c/$w" ;; esac
    _dsr_pasta_de_caso "$w" && return 0
  done
  # Varredura a partir da pasta-mãe: uma filha que é pasta de caso.
  case "$2" in *'"tool_name":"Grep"'*|*'"tool_name": "Grep"'*|*'*/'*|*'?/'*|*'['*']'*/*|*'find '*|*' -r'*|*' -R'*|*-[rR]ecurse*)
    n=0; w="$c"; local e
    if _dsr_campo "$1" path; then case "$_V" in /*|[a-zA-Z]:/*) w="$_V" ;; '~'*) w="$HOME${_V#\~}" ;; *) w="$c/$_V" ;; esac; fi
    # Filhas e netas, com teto de 200 pastas ao todo: a partir da pasta pessoal, a busca não pode pesar.
    for e in "$w"/*/; do
      n=$((n+1)); [ "$n" -gt 200 ] && break
      for m in CASO_ID.json PECA_STATE.json SQUAD_STATE.json ANONIMIZACAO_DOCUMENTOS.json; do [ -e "$e$m" ] && return 0; done
    done
    for e in "$w"/*/; do
      [ "$n" -gt 200 ] && break
      for w in "$e"*/; do
        n=$((n+1)); [ "$n" -gt 200 ] && break
        for m in CASO_ID.json PECA_STATE.json SQUAD_STATE.json ANONIMIZACAO_DOCUMENTOS.json; do [ -e "$w$m" ] && return 0; done
      done
    done ;;
  esac
  if [ "$r" = "$1" ]; then
    case "$1" in *'"paths"'*|*'"files"'*|*'"file_paths"'*) r="$1" ;; *) return 1 ;; esac
  fi
  r="${r//"$bs$bs"//}"; r="${r//"$bs"n/ }"; r="${r:0:3000}"
  set -f
  for sep in $'\"\'\\' $' \"\'\\;|&()<>'; do
    IFS="$sep"      # atribuição própria: com o IFS como variável do laço, o bash 3.2 do Mac às vezes não separava as palavras (24/12/2026)
    for w in $r; do
      case "$w" in */*) ;; *) continue ;; esac
      w="${w%%[*?[]*}"; w="${w# }"; w="${w%/}"
      case "$w" in /[a-zA-Z]/*|/*|[a-zA-Z]:/*) ;; '~'*) w="$HOME${w#\~}" ;; *) w="$c/$w" ;; esac
      # Pasta de rede citada no comando: quem consulta é o Python, que tem prazo (aqui cada teste esperava o servidor).
      case "$w" in
        //*) _dsr_rede_valida "$w" && _REDE_CITADA=1; continue ;;
        *) _dsr_pasta_de_caso "$w"; m=$? ;;
      esac
      if [ "$m" = 0 ]; then IFS="$IFS_"; case "$velho" in *f*) ;; *) set +f ;; esac; return 0; fi
    done
  done
  IFS="$IFS_"; case "$velho" in *f*) ;; *) set +f ;; esac
  return 1
}

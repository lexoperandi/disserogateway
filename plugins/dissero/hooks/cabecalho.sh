#!/bin/sh
# cabecalho.sh - headersHelper do canal Dissero no macOS e no Linux (24/10/2026).
#
# O Claude Code roda este script antes de cada consulta a loja do plugin e de cada download
# (`headersHelper` em extraKnownMarketplaces.dissero.source, Claude Code 2.1.238 ou superior). Ele
# le o token desta maquina no cofre do sistema e imprime UM objeto JSON com o cabecalho
# Authorization. O token nunca fica no settings.json.
#   macOS  Keychain (servico dissero-canal, conta maquina);
#   Linux  chaveiro do sistema (secret-tool).
#   Sem cofre do SO: falha fechada (nunca le arquivo de reserva em disco).
#
# Sai com erro, sem imprimir nada, quando nao ha token ou o formato e inesperado: o Claude Code
# entao nao faz a consulta, e a copia instalada segue como esta.
# Copiado para ~/.dissero/ (caminho estavel); a fonte e _shared/cabecalho.sh.
if [ -L "$HOME/.dissero" ] || [ -L "$0" ]; then exit 1; fi
# O DESTINO. O Claude Code diz a este comando para onde vai o cabecalho: CLAUDE_CODE_MARKETPLACE_URL
# na consulta a loja e CLAUDE_CODE_PLUGIN_ARCHIVE_URL no download de um plugin. O token desta
# maquina so sai para o servidor do canal, por HTTPS, sem usuario no endereco e na porta padrao:
# outra loja que aponte para este comando (no settings do usuario, no de um projeto ou num
# marketplace.json de terceiro) nao o recebe. Variavel ausente ou vazia (chamada direta) nao barra.
for destino in "${CLAUDE_CODE_MARKETPLACE_URL:-}" "${CLAUDE_CODE_PLUGIN_ARCHIVE_URL:-}"; do
  if [ -z "$destino" ]; then continue; fi
  destino=$(printf '%s' "$destino" | LC_ALL=C tr 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' 'abcdefghijklmnopqrstuvwxyz')
  case "$destino" in
    *\\* | *[[:space:]]* | *[[:cntrl:]]*) exit 1 ;;
  esac
  case "$destino" in
    https://dissero.bfldevlabs.studio | https://dissero.bfldevlabs.studio:443) ;;
    https://dissero.bfldevlabs.studio[/?#]* | https://dissero.bfldevlabs.studio:443[/?#]*) ;;
    *) exit 1 ;;
  esac
done
alvo="${DSR_COFRE_ALVO:-dissero-canal}"
t=""
if [ "$(uname -s)" = "Darwin" ] && command -v security >/dev/null 2>&1; then
  t=$(security find-generic-password -a maquina -s "$alvo" -w 2>/dev/null) || t=""
fi
if [ -z "$t" ] && command -v secret-tool >/dev/null 2>&1; then
  t=$(secret-tool lookup service "$alvo" account maquina 2>/dev/null) || t=""
fi
case "$t" in
  "" | *[!A-Za-z0-9_-]*) exit 1 ;;
esac
n=${#t}
if [ "$n" -lt 20 ] || [ "$n" -gt 200 ]; then exit 1; fi
printf '{"Authorization":"Bearer %s"}' "$t"
exit 0

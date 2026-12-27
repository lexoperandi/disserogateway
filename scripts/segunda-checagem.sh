#!/usr/bin/env bash
# Segunda checagem gratuita de seguranca: Opengrep (codigo) + Trivy
# (dependencia/config) + Gitleaks (segredo). Versoes pinadas e sha256
# conferido a mao em 2026-12-26 contra os assets oficiais do GitHub;
# atualizar versao e codigo novo: conferir hash de novo antes de valer.
# Sem gasto: binarios publicos, sem conta, sem chave. Log nunca imprime
# segredo: Gitleaks roda com --redact=100 e os relatorios sao resumidos
# por regra/arquivo/linha, sem o valor encontrado.
#
# Uso: bash scripts/segunda-checagem.sh [diretorio-alvo]
# Saida 0 = limpo; 1 = achado; 2 = erro de ferramenta/download.
set -u

ALVO="${1:-.}"
# Cache fora de /tmp: binarios + banco do Trivy passam de 500 MB.
FERRAMENTAS="${SEGUNDA_CHECAGEM_TOOLS:-${XDG_CACHE_HOME:-$HOME/.cache}/segunda-checagem-tools}"
export TRIVY_CACHE_DIR="${TRIVY_CACHE_DIR:-$FERRAMENTAS/trivy-cache}"
RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
REGRAS="${SEGUNDA_CHECAGEM_REGRAS:-$RAIZ/.opengrep/regras.yml}"
mkdir -p "$FERRAMENTAS" || exit 2
RELATORIOS="$(mktemp -d)" || exit 2
trap 'rm -rf "$RELATORIOS"' EXIT

baixar() { # nome url sha256 destino
  if [ ! -f "$4" ]; then
    curl -fsSL -o "$4.tmp" "$2" || { echo "ERRO download $1"; exit 2; }
    mv "$4.tmp" "$4"
  fi
  echo "$3  $4" | sha256sum -c - >/dev/null 2>&1 || {
    echo "ERRO sha256 divergente: $1 (recusando executar)"; exit 2; }
}

baixar opengrep \
  https://github.com/opengrep/opengrep/releases/download/v2.2.0/opengrep_linux_x86 \
  c5c4eaa125fb86348107e90faedee4fb8dfcd69b02eede3d035a7dd798e73a74 \
  "$FERRAMENTAS/opengrep"
baixar trivy \
  https://github.com/aquasecurity/trivy/releases/download/v0.77.0/trivy_0.77.0_Linux-64bit.tar.gz \
  c9504e6ff8184b91e8e7266c84ad8538f76347f1e5488e07cb083855883cd9a6 \
  "$FERRAMENTAS/trivy.tar.gz"
baixar gitleaks \
  https://github.com/gitleaks/gitleaks/releases/download/v8.30.1/gitleaks_8.30.1_linux_x64.tar.gz \
  551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb \
  "$FERRAMENTAS/gitleaks.tar.gz"
[ -x "$FERRAMENTAS/trivy" ] || tar -xzf "$FERRAMENTAS/trivy.tar.gz" -C "$FERRAMENTAS" trivy || exit 2
[ -x "$FERRAMENTAS/gitleaks" ] || tar -xzf "$FERRAMENTAS/gitleaks.tar.gz" -C "$FERRAMENTAS" gitleaks || exit 2
chmod +x "$FERRAMENTAS/opengrep" "$FERRAMENTAS/trivy" "$FERRAMENTAS/gitleaks"

echo "== versoes pinadas"
echo "opengrep $("$FERRAMENTAS/opengrep" --version 2>/dev/null)"
"$FERRAMENTAS/trivy" --version 2>/dev/null | head -1 | sed 's/^/trivy /'
echo "gitleaks $("$FERRAMENTAS/gitleaks" version 2>/dev/null)"

falhas=0

echo "== gitleaks (segredo, redigido)"
"$FERRAMENTAS/gitleaks" dir "$ALVO" --no-banner --redact=100 \
  --report-format json --report-path "$RELATORIOS/gitleaks.json" \
  >"$RELATORIOS/gitleaks.log" 2>&1
rc=$?
if [ "$rc" -eq 1 ]; then
  falhas=1
  python3 - "$RELATORIOS/gitleaks.json" <<'PY'
import json, sys
try:
    achados = json.load(open(sys.argv[1]))
except Exception:
    achados = []
print(f"gitleaks: {len(achados)} segredo(s) (valor nunca impresso)")
for a in achados[:50]:
    print(f"  {a.get('RuleID')} {a.get('File')}:{a.get('StartLine')}")
PY
elif [ "$rc" -ne 0 ]; then
  echo "ERRO gitleaks rc=$rc"; sed -n '1,5p' "$RELATORIOS/gitleaks.log"; exit 2
else
  echo "gitleaks: limpo"
fi

echo "== opengrep (codigo, regras locais pinadas)"
"$FERRAMENTAS/opengrep" scan --config "$REGRAS" --json --quiet \
  --exclude node_modules --exclude .git "$ALVO" \
  >"$RELATORIOS/opengrep.json" 2>"$RELATORIOS/opengrep.log"
rc=$?
python3 - "$RELATORIOS/opengrep.json" >"$RELATORIOS/opengrep-resumo.txt" <<'PY'
import json, sys
try:
    dados = json.load(open(sys.argv[1]))
    resultados = dados.get("results", [])
    erros = dados.get("errors", [])
except Exception:
    resultados, erros = [], ["relatorio ilegivel"]
print(f"opengrep: {len(resultados)} achado(s), {len(erros)} erro(s)")
for r in resultados[:50]:
    print(f"  {r.get('check_id')} {r.get('path')}:{r.get('start', {}).get('line')}")
sys.exit(1 if resultados else (2 if erros else 0))
PY
rc_resumo=$?
cat "$RELATORIOS/opengrep-resumo.txt"
if [ "$rc_resumo" -eq 1 ]; then falhas=1;
elif [ "$rc_resumo" -ne 0 ]; then echo "ERRO opengrep rc=$rc"; exit 2; fi

echo "== trivy (dependencia/config, HIGH+CRITICAL)"
"$FERRAMENTAS/trivy" fs "$ALVO" --scanners vuln,misconfig \
  --severity HIGH,CRITICAL --format json --quiet \
  --skip-dirs node_modules --skip-dirs .git \
  --output "$RELATORIOS/trivy.json" >"$RELATORIOS/trivy.log" 2>&1
rc=$?
if [ "$rc" -ne 0 ] && [ ! -s "$RELATORIOS/trivy.json" ]; then
  echo "ERRO trivy rc=$rc"; sed -n '1,5p' "$RELATORIOS/trivy.log"; exit 2
fi
python3 - "$RELATORIOS/trivy.json" <<'PY' || falhas=1
import json, sys
try:
    dados = json.load(open(sys.argv[1]))
except Exception:
    print("trivy: relatorio ilegivel"); sys.exit(1)
total = 0
for alvo in dados.get("Results") or []:
    for v in alvo.get("Vulnerabilities") or []:
        total += 1
        print(f"  {v.get('VulnerabilityID')} {v.get('PkgName')} "
              f"{v.get('InstalledVersion')} -> {v.get('FixedVersion') or 'sem correcao'} "
              f"[{v.get('Severity')}] {alvo.get('Target')}")
    for m in alvo.get("Misconfigurations") or []:
        if m.get("Status") == "FAIL":
            total += 1
            print(f"  {m.get('ID')} [{m.get('Severity')}] {alvo.get('Target')}")
print(f"trivy: {total} achado(s) HIGH/CRITICAL")
sys.exit(1 if total else 0)
PY

if [ "$falhas" -ne 0 ]; then
  echo "SEGUNDA CHECAGEM: ACHADO (ver acima)"
  exit 1
fi
echo "SEGUNDA CHECAGEM: LIMPO"
exit 0

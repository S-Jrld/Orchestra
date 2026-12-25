#!/usr/bin/env bash
# ==============================================================================
# Orchestra Validator
# Checks link integrity, file existence, agent modes, and token footprints.
# ==============================================================================
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "=== 1. Validating Required Files ==="
REQUIRED_FILES=(
    "AGENTS.md"
    "ORCHESTRATOR.md"
    "README.md"
    "LICENSE"
    "protocols/TOKEN_ECONOMY.md"
    "protocols/ENGINEERING_STANDARDS.md"
    "protocols/SUBAGENT_DISPATCH.md"
    "protocols/CONTEXT_HANDOFF.md"
    "templates/HANDOFF.md"
    "schemas/handoff-record.json"
    "plugins/handoff/plugin.js"
    "plugins/handoff/package.json"
    "plugins/handoff/hook.py"
    "plugins/handoff/README.md"
    "plugins/handoff/hosts/claude-settings.snippet.json"
    "plugins/handoff/hosts/codex-hooks.json"
    "skills/caveman/SKILL.md"
    "skills/superpowers/SKILL.md"
    "skills/impeccable/SKILL.md"
    "skills/ui_ux_pro_max/SKILL.md"
    "skills/graphify/SKILL.md"
    "skills/understand_anything/SKILL.md"
    "skills/archify/SKILL.md"
    "skills/addy_osmani/SKILL.md"
    "skills/ponytail/SKILL.md"
    "skills/speckit/SKILL.md"
    "skills/agent_reach/SKILL.md"
    "skills/chrome_devtools/SKILL.md"
    "skills/humanizer/SKILL.md"
    "skills/modern_web_guidance/SKILL.md"
    "skills/orchestra/SKILL.md"
    "skills/orchestra/manifest.json"
    "skills/orchestra-router/SKILL.md"
    "skills/orchestra-router/manifest.json"
    "protocols/KERNEL_REFERENCE.md"
    "protocols/CLARIFY_GATE.md"
    "protocols/UX_PRINCIPLES.md"
    "docs/adr-0003-token-efficiency.md"
    "skills/prompt-translator/SKILL.md"
    "skills/prompt-translator/manifest.json"
    "templates/ACTIVE_TASK.md"
    "templates/ADR_TEMPLATE.md"
    "templates/EXECUTION_BRIEF.md"
    "templates/VERIFICATION_REPORT.md"
    "agents/orchestra.md"
    "agents/researcher.md"
    "agents/advisor.md"
    "agents/tester.md"
    "agents/reviewer.md"
    "scripts/install.sh"
)

ERRORS=0
for f in "${REQUIRED_FILES[@]}"; do
    if [ ! -f "$ROOT_DIR/$f" ]; then
        echo "❌ Missing required file: $f"
        ERRORS=$((ERRORS + 1))
    else
        echo "✓ Found: $f"
    fi
done

echo ""
echo "=== 2. Validating Agent Modes ==="
# orchestra.md must be mode: primary
if grep -q "^mode: primary" "$ROOT_DIR/agents/orchestra.md"; then
    echo "✓ agents/orchestra.md is configured as mode: primary (single entry point)"
else
    echo "❌ agents/orchestra.md must be configured as mode: primary"
    ERRORS=$((ERRORS + 1))
fi

# specialist agents must be mode: subagent
for subagent in "researcher" "advisor" "tester" "reviewer"; do
    file="$ROOT_DIR/agents/$subagent.md"
    if grep -q "^mode: subagent" "$file"; then
        echo "✓ agents/$subagent.md is configured as mode: subagent (hidden specialist)"
    else
        echo "❌ agents/$subagent.md must be configured as mode: subagent"
        ERRORS=$((ERRORS + 1))
    fi
done

echo ""
echo "=== 3. Validating Relative Links in Markdown Files ==="
while IFS= read -r md_file; do
    dir=$(dirname "$md_file")
    # Match markdown links: [text](path)
    links=$(grep -oP '\]\(\K[^)#]+(?=\))' "$md_file" || true)
    for link in $links; do
        # Ignore external URLs
        if [[ "$link" =~ ^https?:// ]] || [[ "$link" =~ ^mailto: ]]; then
            continue
        fi
        target="$dir/$link"
        if [ ! -e "$target" ]; then
            echo "❌ Broken link in $md_file -> $link (resolved: $target)"
            ERRORS=$((ERRORS + 1))
        fi
    done
done < <(find "$ROOT_DIR" -name "*.md" -not -path "*/.git/*" -not -path "*/.agents/*" -not -path "*/harness/*")

echo ""
echo "=== 4. Token Footprint & Line Counts ==="
tok4_of() { c=$(wc -c < "$1"); echo $((c / 4)); }
tok32_of() { c=$(wc -c < "$1"); echo $(((c * 10 + 31) / 32)); }
bytes_of() { wc -c < "$1" | tr -d ' '; }
for check_file in "AGENTS.md" "ORCHESTRATOR.md"; do
    lines=$(wc -l < "$ROOT_DIR/$check_file")
    bytes=$(bytes_of "$ROOT_DIR/$check_file")
    t4=$(tok4_of "$ROOT_DIR/$check_file")
    t32=$(tok32_of "$ROOT_DIR/$check_file")
    echo "  $check_file: $lines lines, ${bytes}B (~${t4}t @chars/4, ~${t32}t @chars/3.2)"
    if [ "$lines" -gt 90 ]; then
        echo "  ❌ $check_file exceeds 90 lines bound ($lines lines)"
        ERRORS=$((ERRORS + 1))
    fi
done

echo ""
echo "=== 4b. Per-Host Always-Loaded Byte Budgets (ADR-0004) ==="
# Host-agnostic byte caps (enforceable); dual-divisor token estimates reported.
# Derivation:
#   - agy surface: AGENTS.md (<=1600B) + AGY_GLOBAL_SKILLS frontmatter (max of desc/whole-FM)
#     Total cap: <=2250B (~703t @chars/3.2, matching <=700t target from 0->1->2 probe).
#   - OpenCode surface: AGENTS (<=1600B) + ORCHESTRATOR (<=1200B) + primary (<=1300B)
#     + CORE_SKILLS description bytes. Total cap: <=6200B.
AGENTS_B=$(bytes_of "$ROOT_DIR/AGENTS.md")
ORCH_B=$(bytes_of "$ROOT_DIR/ORCHESTRATOR.md")
PRIMARY_B=$(bytes_of "$ROOT_DIR/agents/orchestra.md")

if [ "$AGENTS_B" -gt 1600 ]; then
    echo "  ❌ AGENTS.md exceeds 1600B cap (${AGENTS_B}B); move detail to protocols/KERNEL_REFERENCE.md"
    ERRORS=$((ERRORS + 1))
fi
if [ "$ORCH_B" -gt 1200 ]; then
    echo "  ❌ ORCHESTRATOR.md exceeds 1200B stub cap (${ORCH_B}B); move table to skills/orchestra-router/"
    ERRORS=$((ERRORS + 1))
fi
if [ "$PRIMARY_B" -gt 1300 ]; then
    echo "  ❌ agents/orchestra.md exceeds 1300B cap (${PRIMARY_B}B)"
    ERRORS=$((ERRORS + 1))
fi

fm_bytes_of() {
    awk 'BEGIN{fm=0} /^---/{fm++; next} fm==1{print} fm==2{exit}' "$1" | wc -c | tr -d ' '
}
desc_bytes_of() {
    awk 'BEGIN{fm=0} /^---/{fm++; next} fm==1{print} fm==2{exit}' "$1" \
        | awk '/^description:/{sub(/^description:[[:space:]]*/, ""); grab=1; print; next} grab && /^[A-Za-z_-]+:/{grab=0} grab{print}' \
        | tr -d '\r' | wc -c | tr -d ' '
}

CORE_SKILLS=$(awk '/^CORE_SKILLS=\(/{flag=1; next} flag && /^\)/{flag=0} flag' "$ROOT_DIR/scripts/install.sh")
CORE_COUNT=$(echo "$CORE_SKILLS" | wc -w)
CORE_DESC_B=0
for s_name in $CORE_SKILLS; do
    s_file="$ROOT_DIR/skills/$s_name/SKILL.md"
    if [ ! -f "$s_file" ]; then
        echo "  ❌ Core skill missing SKILL.md: $s_name"
        ERRORS=$((ERRORS + 1))
        continue
    fi
    d_b=$(desc_bytes_of "$s_file")
    CORE_DESC_B=$((CORE_DESC_B + d_b))
    s_b=$(bytes_of "$s_file")
    s_t4=$((s_b / 4))
    s_t32=$(((s_b * 10 + 31) / 32))
    if [ "$s_b" -gt 10000 ]; then
        echo "  ❌ Core skill $s_name body ${s_b}B (~${s_t4}t @4 / ~${s_t32}t @3.2) exceeds 10000B cap"
        ERRORS=$((ERRORS + 1))
    elif [ "$s_b" -gt 4000 ]; then
        echo "  ⚠️ Core skill $s_name body ${s_b}B (~${s_t4}t @4 / ~${s_t32}t @3.2) > 4000B soft cap"
    fi
    d_words=$(awk 'BEGIN{fm=0} /^---/{fm++; next} fm==1{print} fm==2{exit}' "$s_file" | awk '/^description:/{grab=1} grab && /^[A-Za-z_-]+:/ && !/^description:/{grab=0} grab' | wc -w)
    if [ "$d_words" -gt 42 ]; then
        echo "  ❌ Core skill $s_name description ~${d_words} words exceeds 40-word catalog cap; shorten frontmatter"
        ERRORS=$((ERRORS + 1))
    fi
done

AGY_SKILLS=$(awk '/^AGY_GLOBAL_SKILLS=\(/{flag=1; next} flag && /^\)/{flag=0} flag' "$ROOT_DIR/scripts/install.sh")
AGY_COUNT=$(echo "$AGY_SKILLS" | wc -w)
AGY_DESC_B=0
AGY_FM_B=0
for s_name in $AGY_SKILLS; do
    s_file="$ROOT_DIR/skills/$s_name/SKILL.md"
    if [ ! -f "$s_file" ]; then
        echo "  ❌ AGY global skill missing SKILL.md: $s_name"
        ERRORS=$((ERRORS + 1))
        continue
    fi
    AGY_DESC_B=$((AGY_DESC_B + $(desc_bytes_of "$s_file")))
    AGY_FM_B=$((AGY_FM_B + $(fm_bytes_of "$s_file")))
done
AGY_CAT_B=$AGY_DESC_B
if [ "$AGY_FM_B" -gt "$AGY_CAT_B" ]; then AGY_CAT_B=$AGY_FM_B; fi
AGY_TOTAL_B=$((AGENTS_B + AGY_CAT_B))
OC_TOTAL_B=$((AGENTS_B + ORCH_B + PRIMARY_B + CORE_DESC_B))

echo "  [agy]      AGENTS ${AGENTS_B}B + AGY_GLOBAL_SKILLS (${AGY_COUNT}: desc=${AGY_DESC_B}B, fm=${AGY_FM_B}B, max=${AGY_CAT_B}B) = ${AGY_TOTAL_B}B (~$((AGY_TOTAL_B / 4))t @4 / ~$(((AGY_TOTAL_B * 10 + 31) / 32))t @3.2)"
if [ "$AGY_TOTAL_B" -gt 2250 ]; then
    echo "  ❌ agy budget exceeded: ${AGY_TOTAL_B}B > 2250B (ADR-0004)"
    ERRORS=$((ERRORS + 1))
else
    echo "  ✓ agy budget OK: ${AGY_TOTAL_B}B <= 2250B"
fi

echo "  [opencode] AGENTS ${AGENTS_B}B + ORCH ${ORCH_B}B + PRIMARY ${PRIMARY_B}B + CORE_SKILLS (${CORE_COUNT}: desc=${CORE_DESC_B}B) = ${OC_TOTAL_B}B (~$((OC_TOTAL_B / 4))t @4 / ~$(((OC_TOTAL_B * 10 + 31) / 32))t @3.2)"
if [ "$OC_TOTAL_B" -gt 6200 ]; then
    echo "  ❌ OpenCode budget exceeded: ${OC_TOTAL_B}B > 6200B (ADR-0004)"
    ERRORS=$((ERRORS + 1))
else
    echo "  ✓ OpenCode budget OK: ${OC_TOTAL_B}B <= 6200B"
fi

echo ""
echo "=== 5. Validating Context Handoff Artifacts ==="
if python3 -m json.tool "$ROOT_DIR/schemas/handoff-record.json" >/dev/null 2>&1 || node -e "JSON.parse(require('fs').readFileSync(process.argv[1],'utf8'))" "$ROOT_DIR/schemas/handoff-record.json" >/dev/null 2>&1; then
    echo "✓ schemas/handoff-record.json is valid JSON"
else
    echo "❌ schemas/handoff-record.json is not valid JSON"
    ERRORS=$((ERRORS + 1))
fi
for ptr_file in "ORCHESTRATOR.md" "protocols/TOKEN_ECONOMY.md"; do
    if grep -q "CONTEXT_HANDOFF" "$ROOT_DIR/$ptr_file"; then
        echo "✓ $ptr_file links CONTEXT_HANDOFF protocol"
    else
        echo "❌ $ptr_file does not link CONTEXT_HANDOFF protocol"
        ERRORS=$((ERRORS + 1))
    fi
done
if grep -q 'word `handoff`' "$ROOT_DIR/AGENTS.md"; then
    echo "✓ AGENTS.md stop rule references standalone handoff word"
else
    echo "❌ AGENTS.md stop rule missing handoff reference"
    ERRORS=$((ERRORS + 1))
fi
if grep -q "plugins/handoff/plugin.js" "$ROOT_DIR/scripts/install.sh"; then
    echo "✓ scripts/install.sh distributes handoff plugin"
else
    echo "❌ scripts/install.sh does not distribute handoff plugin"
    ERRORS=$((ERRORS + 1))
fi
if grep -q '\.gemini/AGENTS.md' "$ROOT_DIR/scripts/install.sh" && grep -q '\.gemini/AGENTS.md' "$ROOT_DIR/orchestra/cli.py"; then
    echo "✓ Antigravity global rules path is ~/.gemini/AGENTS.md (official standalone)"
else
    echo "❌ Antigravity path regressed to antigravity-cli/rules (ignored by agy 1.6.x)"
    ERRORS=$((ERRORS + 1))
fi

echo ""
if [ "$ERRORS" -eq 0 ]; then
    echo "✅ ALL CHECKS PASSED: Orchestra structure, single-agent suite, and links are 100% valid."
    exit 0
else
    echo "❌ VALIDATION FAILED: $ERRORS errors found."
    exit 1
fi

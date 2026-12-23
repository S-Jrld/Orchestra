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
tok_of() { c=$(wc -c < "$1"); echo $((c / 4)); }
for check_file in "AGENTS.md" "ORCHESTRATOR.md"; do
    lines=$(wc -l < "$ROOT_DIR/$check_file")
    tokens=$(tok_of "$ROOT_DIR/$check_file")
    echo "  $check_file: $lines lines (~$tokens tokens, chars/4)"
    if [ "$lines" -gt 90 ]; then
        echo "  ❌ $check_file exceeds 90 lines bound ($lines lines)"
        ERRORS=$((ERRORS + 1))
    fi
done

echo ""
echo "=== 4b. Always-Loaded Token Budget (ADR-0003) ==="
# Fixed per-session surface: L0 + L1 stub + primary agent + core skill catalog
# (35t/skill allowance for the host-injected name+description listing).
AGENTS_TOK=$(tok_of "$ROOT_DIR/AGENTS.md")
ORCH_TOK=$(tok_of "$ROOT_DIR/ORCHESTRATOR.md")
PRIMARY_TOK=$(tok_of "$ROOT_DIR/agents/orchestra.md")
CORE_SKILLS=$(awk '/^CORE_SKILLS=\(/{flag=1; next} flag && /^\)/{flag=0} flag' "$ROOT_DIR/scripts/install.sh")
CORE_COUNT=$(echo "$CORE_SKILLS" | wc -w)
CATALOG_TOK=$((CORE_COUNT * 35))
ALWAYS_TOK=$((AGENTS_TOK + ORCH_TOK + PRIMARY_TOK + CATALOG_TOK))
echo "  AGENTS.md ~${AGENTS_TOK}t + ORCHESTRATOR.md ~${ORCH_TOK}t + agents/orchestra.md ~${PRIMARY_TOK}t + catalog (${CORE_COUNT} core skills × 35t) ~${CATALOG_TOK}t = ~${ALWAYS_TOK}t"
if [ "$AGENTS_TOK" -gt 750 ]; then
    echo "  ❌ AGENTS.md exceeds 750t slim-kernel cap (${AGENTS_TOK}t); move detail to protocols/KERNEL_REFERENCE.md"
    ERRORS=$((ERRORS + 1))
fi
if [ "$ORCH_TOK" -gt 400 ]; then
    echo "  ❌ ORCHESTRATOR.md exceeds 400t stub cap (${ORCH_TOK}t); move table to skills/orchestra-router/"
    ERRORS=$((ERRORS + 1))
fi
if [ "$PRIMARY_TOK" -gt 550 ]; then
    echo "  ❌ agents/orchestra.md exceeds 550t cap (${PRIMARY_TOK}t)"
    ERRORS=$((ERRORS + 1))
fi
if [ "$ALWAYS_TOK" -gt 1800 ]; then
    echo "  ❌ Always-loaded budget exceeded: ~${ALWAYS_TOK}t > 1800t (ADR-0003); slim files or shrink CORE_SKILLS in install.sh"
    ERRORS=$((ERRORS + 1))
else
    echo "  ✓ Always-loaded budget OK: ~${ALWAYS_TOK}t ≤ 1800t"
fi
for s_name in $CORE_SKILLS; do
    s_file="$ROOT_DIR/skills/$s_name/SKILL.md"
    if [ ! -f "$s_file" ]; then
        echo "  ❌ Core skill missing SKILL.md: $s_name"
        ERRORS=$((ERRORS + 1))
        continue
    fi
    s_tok=$(tok_of "$s_file")
    if [ "$s_tok" -gt 2500 ]; then
        echo "  ❌ Core skill $s_name body ~${s_tok}t exceeds 2500t cap; split into references/ or drop from CORE_SKILLS"
        ERRORS=$((ERRORS + 1))
    elif [ "$s_tok" -gt 1000 ]; then
        echo "  ⚠️ Core skill $s_name body ~${s_tok}t > 1000t (split into references/ when touching it)"
    fi
    d_words=$(awk 'BEGIN{fm=0} /^---/{fm++; next} fm==1{print} fm==2{exit}' "$s_file" | awk '/^description:/{grab=1} grab && /^[A-Za-z_-]+:/ && !/^description:/{grab=0} grab' | wc -w)
    if [ "$d_words" -gt 42 ]; then
        echo "  ❌ Core skill $s_name description ~${d_words} words exceeds 40-word catalog cap; shorten frontmatter"
        ERRORS=$((ERRORS + 1))
    fi
done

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

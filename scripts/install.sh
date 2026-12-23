#!/usr/bin/env bash
# ==============================================================================
# Orchestra Installer
# Deploys Orchestra configuration to OpenCode, Antigravity, or project roots.
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

usage() {
    cat <<EOF
Usage: $(basename "$0") [target] [options]

Targets:
  opencode      Install Orchestra as the global OpenCode constitution and single primary agent
  skill <id> [target]  Install one additional skill on demand (opencode [default] or antigravity)
  antigravity   Install Orchestra rules to ~/.gemini/AGENTS.md (+ lazy protocols/templates) and subset skills to ~/.gemini/config/skills/
  project <dir> Install Orchestra into a specific project repository
  uninstall <opencode|antigravity>  Safely remove Orchestra configurations
  help          Show this message

Options:
  --dry-run     Simulate changes without modifying filesystem
  --opt-in      Install lazy scripts/templates only — zero ambient global load (default)
  --always-on   Also install global always-loaded AGENTS.md and default skills subset

Examples:
  ./scripts/install.sh opencode
  ./scripts/install.sh opencode --dry-run
  ./scripts/install.sh project /path/to/my-project
  ./scripts/install.sh uninstall opencode
EOF
    exit 0
}

# Core skills installed by default into the global OpenCode catalog.
# Catalog tax is paid every session, so the default set stays small (ADR-0003);
# all other repo skills install on demand via `skill <id>`.
# validate.sh parses this list to enforce the always-loaded token budget.
CORE_SKILLS=(
    caveman ponytail orchestra orchestra-router prompt-translator
    superpowers tdd domain-modeling impeccable
    ui_ux_pro_max chrome_devtools speckit handoff
)

# Antigravity global skills subset installed into ~/.gemini/config/skills/ (ADR-0004).
# Sized from 0->1->2 empirical probe (~64t/skill marginal, ~0t fixed header).
# Fills gaps vs agy builtins (routing, TDD, cross-host checkpoint handoff);
# stays <=200t @chars/3.2 (3 skills ~= 171-192t real).
AGY_GLOBAL_SKILLS=(
    orchestra-router tdd handoff
)

TARGET="${1:-help}"
DRY_RUN=false
INSTALL_MODE="opt-in"
ARG2="${2:-}"
ARG3="${3:-}"

for _arg in "$@"; do
    case "$_arg" in
        --dry-run) DRY_RUN=true ;;
        --always-on) INSTALL_MODE="always-on" ;;
        --opt-in) INSTALL_MODE="opt-in" ;;
    esac
done

safe_copy() {
    local src="$1"
    local dst="$2"
    if [ "$DRY_RUN" = true ]; then
        echo "[DRY-RUN] copy $src -> $dst"
    else
        cp "$src" "$dst"
    fi
}

safe_mkdir() {
    local dir="$1"
    if [ "$DRY_RUN" = true ]; then
        echo "[DRY-RUN] mkdir -p $dir"
    else
        mkdir -p "$dir"
    fi
}

case "$TARGET" in
    opencode)
        DEST_DIR="$HOME/.config/opencode"
        AGENTS_DIR="$DEST_DIR/agents"
        safe_mkdir "$DEST_DIR"
        safe_mkdir "$AGENTS_DIR"

        # 1. Back up and install constitution & router (--always-on only; default opt-in is 0 ambient tokens)
        if [ "$INSTALL_MODE" == "always-on" ]; then
            if [ -f "$DEST_DIR/AGENTS.md" ]; then
                BACKUP="$DEST_DIR/AGENTS.md.bak.$(date +%Y%m%d%H%M%S)"
                if [ "$DRY_RUN" = false ]; then
                    cp "$DEST_DIR/AGENTS.md" "$BACKUP"
                    echo "Backed up existing AGENTS.md to $BACKUP"
                else
                    echo "[DRY-RUN] would backup $DEST_DIR/AGENTS.md -> $BACKUP"
                fi
            fi
            safe_copy "$SCRIPT_DIR/AGENTS.md" "$DEST_DIR/AGENTS.md"
            echo "✓ Installed always-on AGENTS.md to $DEST_DIR"
        else
            echo "✓ Opt-in mode: skipped global AGENTS.md (0 ambient tokens)"
        fi
        safe_copy "$SCRIPT_DIR/ORCHESTRATOR.md" "$DEST_DIR/ORCHESTRATOR.md"
        echo "✓ Installed lazy ORCHESTRATOR.md to $DEST_DIR"

        # 2. Install Orchestra agent suite
        for a_file in "$SCRIPT_DIR"/agents/*.md; do
            safe_copy "$a_file" "$AGENTS_DIR/"
        done
        echo "✓ Installed Orchestra agent suite to $AGENTS_DIR"

        # 2b. Install protocols, templates, and portable skills (referenced by AGENTS.md/ORCHESTRATOR.md)
        safe_mkdir "$DEST_DIR/protocols"
        safe_mkdir "$DEST_DIR/templates"
        for p_file in "$SCRIPT_DIR"/protocols/*.md; do
            safe_copy "$p_file" "$DEST_DIR/protocols/"
        done
        for t_file in "$SCRIPT_DIR"/templates/*.md; do
            safe_copy "$t_file" "$DEST_DIR/templates/"
        done
        if [ "$INSTALL_MODE" == "always-on" ]; then
            safe_mkdir "$DEST_DIR/skills"
            # Copy core skills only (ADR-0003). Prune repo-shipped non-core skills
            # from prior full installs; user-authored skills (name not in repo) stay.
            for s_name in "${CORE_SKILLS[@]}"; do
                s_dir="$SCRIPT_DIR/skills/$s_name"
                if [ -d "$s_dir" ] && [ -f "$s_dir/SKILL.md" ]; then
                    if [ "$DRY_RUN" = false ]; then
                        rm -rf "$DEST_DIR/skills/$s_name"
                        cp -r "$s_dir" "$DEST_DIR/skills/"
                    else
                        echo "[DRY-RUN] copy core skill $s_name -> $DEST_DIR/skills/"
                    fi
                fi
            done
            for s_dir in "$SCRIPT_DIR"/skills/*; do
                if [ -d "$s_dir" ] && [ -f "$s_dir/SKILL.md" ]; then
                    s_name=$(basename "$s_dir")
                    case " ${CORE_SKILLS[*]} " in
                        *" $s_name "*) continue ;;
                    esac
                    if [ -d "$DEST_DIR/skills/$s_name" ]; then
                        if [ "$DRY_RUN" = false ]; then
                            rm -rf "$DEST_DIR/skills/$s_name"
                            echo "  pruned non-core skill $s_name (reinstall: $0 skill $s_name)"
                        else
                            echo "[DRY-RUN] prune non-core skill $s_name from $DEST_DIR/skills/"
                        fi
                    fi
                fi
            done
            echo "✓ Installed protocols/, templates/, and core skills/ to $DEST_DIR (others on demand: $0 skill <id>)"
        else
            echo "✓ Opt-in mode: skipped global CORE_SKILLS catalog (install on demand: $0 skill <id>)"
        fi

        # 2c. Context handoff artifacts (schema + plugin), then register plugin.
        safe_mkdir "$DEST_DIR/schemas"
        safe_mkdir "$DEST_DIR/plugins/handoff"
        safe_copy "$SCRIPT_DIR/schemas/handoff-record.json" "$DEST_DIR/schemas/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/plugin.js" "$DEST_DIR/plugins/handoff/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/package.json" "$DEST_DIR/plugins/handoff/"
        echo "✓ Installed handoff schema + plugin to $DEST_DIR"
        JSONC="$DEST_DIR/opencode.jsonc"
        if [ -f "$JSONC" ] && grep -q '\./plugins/handoff' "$JSONC"; then
            echo "✓ Handoff plugin already registered in opencode.jsonc"
        elif [ "$DRY_RUN" = true ]; then
            echo "[DRY-RUN] register ./plugins/handoff in $JSONC \"plugin\" list"
        elif [ -f "$JSONC" ] && python3 -c "import sys" >/dev/null 2>&1; then
            cp "$JSONC" "$JSONC.bak.$(date +%Y%m%d%H%M%S)"
            if python3 - "$JSONC" <<'PYEOF'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
if '"plugin"' in s:
    s = re.sub(r'"plugin"\s*:\s*\[', '"plugin": ["./plugins/handoff", ', s, count=1)
else:
    i = s.rstrip().rfind('}')
    head = s[:i].rstrip()
    sep = "" if head.endswith('{') else ","
    s = s[:i] + sep + '\n  "plugin": ["./plugins/handoff"]\n' + s[i:]
open(p, "w", encoding="utf-8").write(s)
PYEOF
            then
                echo "✓ Registered handoff plugin in opencode.jsonc (backup saved)"
            else
                echo "⚠️ Plugin registration failed; add \"./plugins/handoff\" to \"plugin\" in $JSONC manually"
            fi
        elif [ -f "$JSONC" ] && command -v node >/dev/null 2>&1; then
            cp "$JSONC" "$JSONC.bak.$(date +%Y%m%d%H%M%S)"
            if node - "$JSONC" <<'NODEEOF'
const fs = require('fs');
const p = process.argv[2];
let s = fs.readFileSync(p, 'utf8');
if (s.includes('"plugin"')) {
    s = s.replace(/"plugin"\s*:\s*\[/, '"plugin": ["./plugins/handoff", ');
} else {
    const i = s.replace(/\s+$/, '').lastIndexOf('}');
    const head = s.slice(0, i).replace(/\s+$/, '');
    const sep = head.endsWith('{') ? '' : ',';
    s = s.slice(0, i) + sep + '\n  "plugin": ["./plugins/handoff"]\n' + s.slice(i);
}
fs.writeFileSync(p, s);
NODEEOF
            then
                echo "✓ Registered handoff plugin in opencode.jsonc (backup saved)"
            else
                echo "⚠️ Plugin registration failed; add \"./plugins/handoff\" to \"plugin\" in $JSONC manually"
            fi
        else
            echo "⚠️ Add \"./plugins/handoff\" to \"plugin\" list in $JSONC manually (python3/node not found)"
        fi

        # 3. Demote legacy agents to mode: subagent to ensure clean UI
        if [ "$DRY_RUN" = false ]; then
            for legacy_agent in "$AGENTS_DIR"/worker.md "$AGENTS_DIR"/superpowers-orchestrator.md; do
                if [ -f "$legacy_agent" ]; then
                    sed -i 's/^mode: all/mode: subagent/' "$legacy_agent" || true
                fi
            done
        fi
        echo "✓ Ensured only @orchestra is primary; specialists set to mode: subagent."

        echo ""
        if [ "$DRY_RUN" = true ]; then
            echo "✅ Dry-run completed. No files modified."
        else
            echo "✅ Orchestra installed successfully! OpenCode now uses @orchestra as its single primary orchestrator."
        fi
        ;;

    skill)
        SKILL_ID="$ARG2"
        SKILL_TARGET="${ARG3:-opencode}"
        if [ "$SKILL_TARGET" == "--dry-run" ]; then
            SKILL_TARGET="opencode"
        fi
        if [ "$SKILL_TARGET" == "antigravity" ] || [ "$SKILL_TARGET" == "agy" ]; then
            DEST_DIR="$HOME/.gemini/config"
        else
            DEST_DIR="$HOME/.config/opencode"
        fi
        if [ -z "$SKILL_ID" ] || [ ! -f "$SCRIPT_DIR/skills/$SKILL_ID/SKILL.md" ]; then
            echo "Error: no such skill '$SKILL_ID'. Available: $(ls "$SCRIPT_DIR/skills" | tr '\n' ' ')"
            exit 1
        fi
        safe_mkdir "$DEST_DIR/skills"
        if [ "$DRY_RUN" = false ]; then
            rm -rf "$DEST_DIR/skills/$SKILL_ID"
            cp -r "$SCRIPT_DIR/skills/$SKILL_ID" "$DEST_DIR/skills/"
            echo "✓ Installed skill $SKILL_ID -> $DEST_DIR/skills/$SKILL_ID"
        else
            echo "[DRY-RUN] copy skill $SKILL_ID -> $DEST_DIR/skills/"
        fi
        ;;

    antigravity)
        # Official global standalone rules path (antigravity.google/docs/rules):
        # ~/.gemini/AGENTS.md — always-on, no frontmatter. The former
        # ~/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md path is ignored
        # by agy 1.6.x (verified empirically: +0 tokens), so migrate off it.
        DEST_DIR="$HOME/.gemini"
        GLOBAL_RULES="$DEST_DIR/AGENTS.md"
        safe_mkdir "$DEST_DIR"
        if [ "$INSTALL_MODE" == "always-on" ]; then
            if [ -f "$GLOBAL_RULES" ] && ! grep -q "ORCHESTRA KERNEL" "$GLOBAL_RULES"; then
                GLOBAL_BAK="$GLOBAL_RULES.bak.$(date +%Y%m%d%H%M%S)"
                if [ "$DRY_RUN" = false ]; then
                    cp "$GLOBAL_RULES" "$GLOBAL_BAK"
                    echo "Backed up existing ~/.gemini/AGENTS.md to $GLOBAL_BAK"
                else
                    echo "[DRY-RUN] would backup $GLOBAL_RULES -> $GLOBAL_BAK"
                fi
            fi
            safe_copy "$SCRIPT_DIR/AGENTS.md" "$GLOBAL_RULES"
        else
            echo "✓ Opt-in mode: skipped global $GLOBAL_RULES (0 ambient tokens)"
        fi
        safe_copy "$SCRIPT_DIR/ORCHESTRATOR.md" "$DEST_DIR/ORCHESTRATOR.md"
        safe_mkdir "$DEST_DIR/protocols"
        safe_mkdir "$DEST_DIR/templates"
        for p_file in "$SCRIPT_DIR"/protocols/*.md; do
            safe_copy "$p_file" "$DEST_DIR/protocols/"
        done
        for t_file in "$SCRIPT_DIR"/templates/*.md; do
            safe_copy "$t_file" "$DEST_DIR/templates/"
        done
        echo "✓ Lazy Orchestra files copied to $DEST_DIR (ORCHESTRATOR.md, protocols/, templates/)."

        if [ "$INSTALL_MODE" == "always-on" ]; then
            # Install probe-sized global skills subset into ~/.gemini/config/skills/ (ADR-0004).
            # Prune ONLY repo-shipped non-subset skills; user-authored skills stay.
            AGY_SKILLS_DIR="$HOME/.gemini/config/skills"
            safe_mkdir "$AGY_SKILLS_DIR"
            for s_name in "${AGY_GLOBAL_SKILLS[@]}"; do
                s_dir="$SCRIPT_DIR/skills/$s_name"
                if [ -d "$s_dir" ] && [ -f "$s_dir/SKILL.md" ]; then
                    if [ "$DRY_RUN" = false ]; then
                        rm -rf "$AGY_SKILLS_DIR/$s_name"
                        cp -r "$s_dir" "$AGY_SKILLS_DIR/"
                    else
                        echo "[DRY-RUN] copy agy global skill $s_name -> $AGY_SKILLS_DIR/"
                    fi
                fi
            done
            for s_dir in "$SCRIPT_DIR"/skills/*; do
                if [ -d "$s_dir" ] && [ -f "$s_dir/SKILL.md" ]; then
                    s_name=$(basename "$s_dir")
                    case " ${AGY_GLOBAL_SKILLS[*]} " in
                        *" $s_name "*) continue ;;
                    esac
                    if [ -d "$AGY_SKILLS_DIR/$s_name" ]; then
                        if [ "$DRY_RUN" = false ]; then
                            rm -rf "$AGY_SKILLS_DIR/$s_name"
                            echo "  pruned non-subset agy skill $s_name (reinstall: $0 skill $s_name antigravity)"
                        else
                            echo "[DRY-RUN] prune non-subset agy skill $s_name from $AGY_SKILLS_DIR/"
                        fi
                    fi
                fi
            done
            echo "✓ Installed AGY_GLOBAL_SKILLS (${AGY_GLOBAL_SKILLS[*]}) -> $AGY_SKILLS_DIR"
        else
            echo "✓ Opt-in mode: skipped global AGY_GLOBAL_SKILLS (install on demand: $0 skill <id> antigravity)"
        fi

        LEGACY_RULES="$HOME/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md"
        if [ -f "$LEGACY_RULES" ]; then
            if [ "$DRY_RUN" = false ]; then
                rm -f "$LEGACY_RULES"
                echo "✓ Removed legacy ignored rules file $LEGACY_RULES"
            else
                echo "[DRY-RUN] remove legacy ignored rules file $LEGACY_RULES"
            fi
        fi

        # Also stage core workspace skills if in an active git workspace (--always-on only)
        if [ "$INSTALL_MODE" == "always-on" ] && { [ -d "$SCRIPT_DIR/.agents/skills" ] || [ -d "$SCRIPT_DIR/.git" ]; }; then
            AGENTS_SKILLS="$SCRIPT_DIR/.agents/skills"
            safe_mkdir "$AGENTS_SKILLS"
            for s_name in "${CORE_SKILLS[@]}"; do
                s_dir="$SCRIPT_DIR/skills/$s_name"
                if [ -d "$s_dir" ] && [ -f "$s_dir/SKILL.md" ]; then
                    if [ "$DRY_RUN" = false ]; then
                        rm -rf "$AGENTS_SKILLS/$s_name"
                        cp -r "$s_dir" "$AGENTS_SKILLS/"
                    else
                        echo "[DRY-RUN] stage core skill $s_name into $AGENTS_SKILLS/"
                    fi
                fi
            done
            echo "✓ Staged core portable skills into $AGENTS_SKILLS."
        fi

        if [ "$DRY_RUN" = false ] && [ -x "$SCRIPT_DIR/ask-vault" ]; then
            "$SCRIPT_DIR/ask-vault" --sync >/dev/null 2>&1 || true
            echo "✓ Synced ask-vault local index."
        fi

        echo ""
        if [ "$DRY_RUN" = true ]; then
            echo "✅ Dry-run completed. No files modified."
        else
            echo "✅ Antigravity rules and skills deployed successfully."
        fi
        ;;

    project)
        PROJ_DIR="$ARG2"
        if [ -z "$PROJ_DIR" ] || [ ! -d "$PROJ_DIR" ]; then
            echo "Error: Please specify a valid project directory."
            exit 1
        fi
        safe_copy "$SCRIPT_DIR/AGENTS.md" "$PROJ_DIR/AGENTS.md"
        safe_copy "$SCRIPT_DIR/ORCHESTRATOR.md" "$PROJ_DIR/ORCHESTRATOR.md"
        safe_mkdir "$PROJ_DIR/protocols"
        safe_mkdir "$PROJ_DIR/templates"
        safe_mkdir "$PROJ_DIR/agents"
        safe_mkdir "$PROJ_DIR/schemas"
        safe_mkdir "$PROJ_DIR/plugins/handoff"
        safe_mkdir "$PROJ_DIR/plugins/handoff/hosts"
        safe_mkdir "$PROJ_DIR/.agents/skills"
        safe_mkdir "$PROJ_DIR/.agents/scripts"
        safe_mkdir "$PROJ_DIR/raw"
        safe_mkdir "$PROJ_DIR/wiki"
        safe_copy "$SCRIPT_DIR/ask-vault" "$PROJ_DIR/ask-vault"
        safe_copy "$SCRIPT_DIR/.agents/scripts/qa_cache.py" "$PROJ_DIR/.agents/scripts/qa_cache.py"
        safe_copy "$SCRIPT_DIR/.agents/scripts/wiki_ops.py" "$PROJ_DIR/.agents/scripts/wiki_ops.py"
        if [ ! -f "$PROJ_DIR/wiki/SCHEMA.md" ]; then
            safe_copy "$SCRIPT_DIR/templates/WIKI_SCHEMA.md" "$PROJ_DIR/wiki/SCHEMA.md"
        fi
        if [ "$DRY_RUN" = false ]; then
            chmod +x "$PROJ_DIR/ask-vault" "$PROJ_DIR/.agents/scripts/qa_cache.py"
            "$PROJ_DIR/ask-vault" --sync >/dev/null 2>&1 || true
        fi

        for p in "$SCRIPT_DIR"/protocols/*.md; do safe_copy "$p" "$PROJ_DIR/protocols/"; done
        for t in "$SCRIPT_DIR"/templates/*.md; do safe_copy "$t" "$PROJ_DIR/templates/"; done
        for a in "$SCRIPT_DIR"/agents/*.md; do safe_copy "$a" "$PROJ_DIR/agents/"; done
        safe_copy "$SCRIPT_DIR/schemas/handoff-record.json" "$PROJ_DIR/schemas/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/plugin.js" "$PROJ_DIR/plugins/handoff/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/package.json" "$PROJ_DIR/plugins/handoff/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/hook.py" "$PROJ_DIR/plugins/handoff/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/README.md" "$PROJ_DIR/plugins/handoff/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/hosts/claude-settings.snippet.json" "$PROJ_DIR/plugins/handoff/hosts/"
        safe_copy "$SCRIPT_DIR/plugins/handoff/hosts/codex-hooks.json" "$PROJ_DIR/plugins/handoff/hosts/"

        echo ""
        if [ "$DRY_RUN" = true ]; then
            echo "✅ Dry-run completed. No files modified."
        else
            echo "✓ Orchestra deployed to project $PROJ_DIR successfully."
        fi
        ;;

    uninstall)
        SUBTARGET="$ARG2"
        if [ "$SUBTARGET" == "opencode" ]; then
            DEST_DIR="$HOME/.config/opencode"
            rm -f "$DEST_DIR/ORCHESTRATOR.md"
            echo "✓ Removed ORCHESTRATOR.md from $DEST_DIR"
            echo "✓ Note: AGENTS.md backup retained. Restoring latest backup if present..."
            LATEST_BAK=$(find "$DEST_DIR" -name "AGENTS.md.bak.*" | sort | tail -n 1 || true)
            if [ -n "$LATEST_BAK" ] && [ -f "$LATEST_BAK" ]; then
                cp "$LATEST_BAK" "$DEST_DIR/AGENTS.md"
                echo "✓ Restored original AGENTS.md from $LATEST_BAK"
            fi
            echo "✅ Uninstalled Orchestra from OpenCode."
        elif [ "$SUBTARGET" == "antigravity" ]; then
            GLOBAL_RULES="$HOME/.gemini/AGENTS.md"
            if [ -f "$GLOBAL_RULES" ] && grep -q "ORCHESTRA KERNEL" "$GLOBAL_RULES"; then
                rm -f "$GLOBAL_RULES"
                echo "✓ Removed $GLOBAL_RULES"
                LATEST_BAK=$(find "$HOME/.gemini" -maxdepth 1 -name "AGENTS.md.bak.*" | sort | tail -n 1 || true)
                if [ -n "$LATEST_BAK" ] && [ -f "$LATEST_BAK" ]; then
                    cp "$LATEST_BAK" "$GLOBAL_RULES"
                    echo "✓ Restored original AGENTS.md from $LATEST_BAK"
                fi
            elif [ -f "$GLOBAL_RULES" ]; then
                echo "✓ Left $GLOBAL_RULES untouched (not Orchestra-owned)"
            fi
            rm -f "$HOME/.gemini/ORCHESTRATOR.md"
            for sub in protocols templates; do
                dst_sub="$HOME/.gemini/$sub"
                src_sub="$SCRIPT_DIR/$sub"
                if [ -d "$dst_sub" ] && [ -d "$src_sub" ]; then
                    for src_file in "$src_sub"/*.md; do
                        [ -f "$src_file" ] || continue
                        rm -f "$dst_sub/$(basename "$src_file")"
                    done
                    rmdir "$dst_sub" 2>/dev/null || true
                fi
            done
            AGY_SKILLS_DIR="$HOME/.gemini/config/skills"
            if [ -d "$AGY_SKILLS_DIR" ]; then
                for s_dir in "$SCRIPT_DIR"/skills/*; do
                    if [ -d "$s_dir" ] && [ -f "$s_dir/SKILL.md" ]; then
                        s_name=$(basename "$s_dir")
                        if [ -d "$AGY_SKILLS_DIR/$s_name" ]; then
                            rm -rf "$AGY_SKILLS_DIR/$s_name"
                            echo "✓ Removed Orchestra skill $s_name from $AGY_SKILLS_DIR"
                        fi
                    fi
                done
            fi
            rm -f "$HOME/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md"
            echo "✓ Removed legacy $HOME/.gemini/antigravity-cli/rules/ORCHESTRA_AGENTS.md"
            echo "✅ Uninstalled Orchestra from Antigravity."
        else
            echo "Usage: $0 uninstall <opencode|antigravity>"
            exit 1
        fi
        ;;

    help|*)
        usage
        ;;
esac

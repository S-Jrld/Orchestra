#!/usr/bin/env node
const { spawnSync } = require("child_process");
const path = require("path");

const root = path.resolve(__dirname, "..");
const args = process.argv.slice(2);
const cmd = args[0];

if (!cmd || cmd === "--help" || cmd === "-h") {
  console.log("Usage: orchestra <install|validate|ask-vault> [args...]");
  process.exit(0);
}

function runWithPython(pyArgs) {
  for (const py of ["python3", "python", "py"]) {
    const res = spawnSync(py, pyArgs, {
      stdio: "inherit",
      cwd: process.cwd(),
      env: { ...process.env, PYTHONUTF8: process.env.PYTHONUTF8 || "1", PYTHONPATH: root + path.delimiter + (process.env.PYTHONPATH || "") },
    });
    // 9009/127: interpreter stub or missing binary (e.g. WindowsApps python3 stub) — try next.
    if (!res.error && res.status !== 9009 && res.status !== 127) return res.status ?? 1;
  }
  return null;
}

function runBashScript(script, scriptArgs) {
  const target = path.join(root, "scripts", script);
  const res = spawnSync(target, scriptArgs, { stdio: "inherit", cwd: process.cwd() });
  if (res.error) {
    console.error(`Failed to run ${script}: ${res.error.message}`);
    return 1;
  }
  return res.status ?? 1;
}

// Python-first routing keeps install/validate working on Windows (no bash required);
// bash scripts remain as fallback when no Python interpreter is available.
let target, targetArgs;
if (cmd === "install" || cmd === "validate") {
  const status = runWithPython(["-m", "orchestra.cli", ...args]);
  if (status !== null) process.exit(status);
  process.exit(runBashScript(cmd === "install" ? "install.sh" : "validate.sh", args.slice(1)));
} else if (cmd === "ask-vault") {
  target = path.join(root, "ask-vault");
  const status = runWithPython([target, ...args.slice(1)]);
  if (status !== null) process.exit(status);
  const res = spawnSync(target, args.slice(1), { stdio: "inherit", cwd: process.cwd() });
  process.exit(res.status ?? 1);
} else {
  const status = runWithPython(["-m", "orchestra.cli", ...args]);
  process.exit(status ?? 1);
}

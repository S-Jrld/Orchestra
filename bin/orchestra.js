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

let target, targetArgs;
if (cmd === "install") {
  target = path.join(root, "scripts", "install.sh");
  targetArgs = args.slice(1);
} else if (cmd === "validate") {
  target = path.join(root, "scripts", "validate.sh");
  targetArgs = args.slice(1);
} else if (cmd === "ask-vault") {
  target = path.join(root, "ask-vault");
  targetArgs = args.slice(1);
} else {
  target = "python3";
  targetArgs = ["-m", "orchestra.cli", ...args];
}

const res = spawnSync(target, targetArgs, { stdio: "inherit", cwd: process.cwd() });
process.exit(res.status ?? 1);

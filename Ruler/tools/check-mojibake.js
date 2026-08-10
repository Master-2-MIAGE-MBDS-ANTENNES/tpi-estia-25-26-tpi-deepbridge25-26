#!/usr/bin/env node

/**
 * Check changed text files for invalid UTF-8 and common mojibake markers.
 *
 * Usage:
 *   node Ruler/tools/check-mojibake.js              # changed and untracked files
 *   node Ruler/tools/check-mojibake.js path/to.md   # explicit files or directories
 *   node Ruler/tools/check-mojibake.js --all        # all repository text files
 */

const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");

const repositoryRoot = path.resolve(__dirname, "..");
const ignoredDirectories = new Set([
  ".git",
  ".venv",
  "__pycache__",
  "artifacts",
  "data",
  "dataset",
  "datasets",
  "models",
  "node_modules",
  "outputs",
  "venv",
]);
const binaryExtensions = new Set([
  ".dcm",
  ".h5",
  ".nii",
  ".gz",
  ".mha",
  ".nrrd",
  ".onnx",
  ".pt",
  ".pth",
  ".png",
  ".jpg",
  ".jpeg",
  ".gif",
  ".pdf",
  ".svg",
  ".zip",
]);

function gitLines(args) {
  try {
    const output = execFileSync("git", args, {
      cwd: repositoryRoot,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    });
    return output.split(/\r?\n/).filter(Boolean);
  } catch {
    return [];
  }
}

function isIgnoredDirectory(name) {
  return ignoredDirectories.has(name) || name.startsWith(".");
}

function collectFiles(inputPath, output) {
  const absolutePath = path.resolve(repositoryRoot, inputPath);
  if (!fs.existsSync(absolutePath)) return;
  const stat = fs.statSync(absolutePath);
  if (stat.isFile()) {
    output.add(absolutePath);
    return;
  }
  for (const entry of fs.readdirSync(absolutePath, { withFileTypes: true })) {
    if (entry.isDirectory() && isIgnoredDirectory(entry.name)) continue;
    collectFiles(path.join(absolutePath, entry.name), output);
  }
}

function changedFiles() {
  const files = new Set();
  for (const file of gitLines(["diff", "--name-only"])) files.add(file);
  for (const file of gitLines(["diff", "--cached", "--name-only"])) files.add(file);
  for (const file of gitLines(["ls-files", "--others", "--exclude-standard"])) files.add(file);
  return files;
}

function shouldRead(filePath) {
  return !binaryExtensions.has(path.extname(filePath).toLowerCase());
}

function findIssues(filePath) {
  if (!shouldRead(filePath)) return [];
  const buffer = fs.readFileSync(filePath);
  if (buffer.includes(0)) return [];
  let text;
  try {
    text = new TextDecoder("utf-8", { fatal: true }).decode(buffer);
  } catch {
    return ["invalid UTF-8"];
  }
  const issues = [];
  if (text.includes("\uFFFD")) issues.push("Unicode replacement character U+FFFD");
  if (/[ÃÂâð][\u0080-\u00BF]/u.test(text)) issues.push("Latin-1 mojibake marker");
  const classicReplacementMarker = String.fromCodePoint(0x952f, 0x65a4, 0x62f7);
  if (text.includes(classicReplacementMarker)) issues.push("classic replacement mojibake marker");
  return issues;
}

const argumentsList = process.argv.slice(2);
const scanAll = argumentsList.includes("--all");
const requestedPaths = argumentsList.filter((value) => value !== "--all");
const files = new Set();

if (requestedPaths.length > 0) {
  for (const inputPath of requestedPaths) collectFiles(inputPath, files);
} else if (scanAll) {
  collectFiles(".", files);
} else {
  for (const inputPath of changedFiles()) collectFiles(inputPath, files);
}

const failures = [];
for (const filePath of [...files].sort()) {
  const issues = findIssues(filePath);
  if (issues.length > 0) failures.push({ filePath, issues });
}

if (failures.length > 0) {
  for (const failure of failures) {
    const relativePath = path.relative(repositoryRoot, failure.filePath);
    console.error(`${relativePath}: ${failure.issues.join(", ")}`);
  }
  console.error(`Mojibake check failed for ${failures.length} file(s).`);
  process.exit(1);
}

console.log(`Mojibake check passed for ${files.size} file(s).`);

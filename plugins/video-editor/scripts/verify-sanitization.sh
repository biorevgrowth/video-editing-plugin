#!/usr/bin/env bash
# verify-sanitization.sh: hygiene gate for the video-editor plugin repo.
# Scans text content AND filenames for forbidden internal identifiers, and
# validates relative Markdown links. Run before every commit.
#
# Usage:
#   verify-sanitization.sh              # scan only
#   verify-sanitization.sh --self-test  # prove detection with a positive control, then scan
#
# Scan scope: every git-tracked or untracked-not-ignored file in the repo.
# Exclusions (by design, reported on every run):
#   - .git and everything gitignored (node_modules, render output, staged media)
#   - this script itself (it declares the forbidden patterns)
#   - the declared binary fixture templates/fixtures/known-speech.wav (filename still checked)
# Allowance: the third-party project name "davinci-resolve-mcp" (also with
# underscores) is permitted ONLY in THIRD_PARTY_NOTICES.md and the video-editing
# skill's schemas/ directory (declared upstream provenance). Any other "davinci"
# occurrence is a violation.

set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$HERE/../../.." && pwd)"
SELF_REL="plugins/video-editor/scripts/verify-sanitization.sh"
FIXTURE_REL="plugins/video-editor/templates/fixtures/known-speech.wav"
NOTICES_REL="plugins/video-editor/THIRD_PARTY_NOTICES.md"
SCHEMAS_PREFIX="plugins/video-editor/skills/video-editing/schemas/"

cd "$REPO_ROOT" || exit 2

# Forbidden content patterns, case-insensitive. "davinci" is handled separately.
PATTERNS='memory/|experiences/|projects/|\.claude/skills/|second-brain|groysman|truista|shaunthresher|miniconda'
# Forbidden filename substrings, case-insensitive.
NAME_PATTERNS='groysman|truista|shaunthresher|second-brain|miniconda'

list_files() {
  git ls-files --cached --others --exclude-standard \
    | grep -v "^${SELF_REL}$" || true
}

scan() {
  local violations=0 f
  while IFS= read -r f; do
    [ -f "$f" ] || continue

    # Filename check (applies to every file, fixture included)
    if printf '%s\n' "$f" | grep -qiE "$NAME_PATTERNS"; then
      echo "FORBIDDEN FILENAME: $f"
      violations=$((violations + 1))
    fi
    if printf '%s\n' "$f" | grep -qi 'davinci' \
       && ! printf '%s\n' "$f" | grep -qiE 'davinci[-_]resolve[-_]mcp'; then
      echo "FORBIDDEN FILENAME (davinci outside allowed project name): $f"
      violations=$((violations + 1))
    fi

    # Content checks: text files only; the declared binary fixture is excluded
    [ "$f" = "$FIXTURE_REL" ] && continue
    if ! grep -qI '' "$f" 2>/dev/null; then
      continue # binary: filename already checked above
    fi

    if grep -qiE "$PATTERNS" "$f"; then
      grep -niE "$PATTERNS" "$f" | sed "s|^|VIOLATION $f:|"
      violations=$((violations + 1))
    fi

    # davinci allowance: only the third-party project name, only in declared files
    if grep -qi 'davinci' "$f"; then
      local bad
      bad=$(grep -ni 'davinci' "$f" | grep -viE 'davinci[-_]resolve[-_]mcp' || true)
      if [ -n "$bad" ]; then
        printf '%s\n' "$bad" | sed "s|^|VIOLATION $f (davinci outside allowed project name):|"
        violations=$((violations + 1))
      elif [ "$f" != "$NOTICES_REL" ] && [[ "$f" != ${SCHEMAS_PREFIX}* ]]; then
        echo "VIOLATION $f: davinci-resolve-mcp referenced outside declared provenance files"
        violations=$((violations + 1))
      fi
    fi
  done < <(list_files)

  # Relative Markdown link validation (unresolved links and links escaping the repo fail)
  local link_report
  link_report=$(list_files | grep -E '\.md$' | python3 -c '
import os, re, sys
root = os.path.realpath(".")
bad = 0
link_re = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
for rel in (l.strip() for l in sys.stdin):
    if not rel or not os.path.isfile(rel):
        continue
    text = open(rel, encoding="utf-8", errors="replace").read()
    for target in link_re.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "#")):
            continue
        if "$" in target:
            continue  # runtime-substituted path, validated at runtime
        if target.startswith(("/", "~")):
            print(f"BAD LINK {rel}: absolute or home path {target}"); bad += 1; continue
        target_path = os.path.realpath(os.path.join(os.path.dirname(rel), target.split("#")[0]))
        if not target_path.startswith(root):
            print(f"BAD LINK {rel}: escapes repo root: {target}"); bad += 1; continue
        if not os.path.exists(target_path):
            print(f"BAD LINK {rel}: unresolved: {target}"); bad += 1
sys.exit(1 if bad else 0)
' 2>&1)
  local link_status=$?
  if [ $link_status -ne 0 ]; then
    printf '%s\n' "$link_report"
    violations=$((violations + 1))
  fi

  # Code-path validation: backtick-quoted explicitly-relative paths (./ or ../).
  # Markdown link validation above only sees [text](target); a dead path written as
  # `../remotion/` shipped in 1.0.3 because nothing checked this form. Scoped to ./ and
  # ../ prefixes so runtime paths (`edit/final-edit.json`, `node_modules/.bin/remotion`,
  # `~/video-editor/...`, `{project-dir}/...`) are not treated as repo references.
  local path_report
  path_report=$(list_files | python3 -c '
import os, re, sys
root = os.path.realpath(".")
bad = 0
path_re = re.compile(r"`(\.\.?/[^`\s]+)`")
for rel in (l.strip() for l in sys.stdin):
    if not rel or not os.path.isfile(rel):
        continue
    try:
        text = open(rel, encoding="utf-8", errors="replace").read()
    except OSError:
        continue
    for target in path_re.findall(text):
        if "$" in target or "{" in target:
            continue  # runtime-substituted or placeholder path
        target_path = os.path.realpath(os.path.join(os.path.dirname(rel), target))
        if not target_path.startswith(root):
            print(f"BAD PATH {rel}: escapes repo root: {target}"); bad += 1; continue
        if not os.path.exists(target_path):
            print(f"BAD PATH {rel}: unresolved code path: {target}"); bad += 1
sys.exit(1 if bad else 0)
' 2>&1)
  local path_status=$?
  if [ $path_status -ne 0 ]; then
    printf '%s\n' "$path_report"
    violations=$((violations + 1))
  fi

  return $violations
}

if [ "${1:-}" = "--self-test" ]; then
  MARKER="$REPO_ROOT/.sanitize-selftest-marker.md"
  trap 'rm -f "$MARKER"' EXIT
  printf 'positive control: second-brain\n' > "$MARKER"
  if scan >/dev/null 2>&1; then
    echo "SELF-TEST FAILED: scanner did not detect the forbidden-pattern positive control"
    exit 2
  fi
  rm -f "$MARKER"
  echo "self-test: positive control detected OK"

  # Second control: a dead code path with NO forbidden pattern. Proves the code-path
  # check fires on its own rather than riding the pattern scan.
  printf 'see `../selftest-nonexistent-dir/` for details\n' > "$MARKER"
  if scan >/dev/null 2>&1; then
    echo "SELF-TEST FAILED: scanner did not detect the dead code path"
    exit 2
  fi
  rm -f "$MARKER"
  echo "self-test: dead code path detected OK"
fi

echo "scan scope: git-tracked + untracked-not-ignored files under $REPO_ROOT"
echo "exclusions: .git, gitignored paths (node_modules, render output, staged media), $SELF_REL (pattern declarations), $FIXTURE_REL (binary fixture; filename still checked)"

if scan; then
  echo "sanitization: CLEAN"
  exit 0
else
  echo "sanitization: VIOLATIONS FOUND"
  exit 1
fi

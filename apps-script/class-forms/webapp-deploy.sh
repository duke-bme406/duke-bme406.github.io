#!/bin/bash
# BME406 Class Forms (runs as duke.bme406@gmail.com, login in ~/.clasp-duke.bme406). Standalone web app behind the syllabus Forms button.
# First time: bash setup.sh "<Turnstile site key>". After that:
#   ./webapp-deploy.sh login           log clasp in as CLASP_ACCOUNT
#   ./webapp-deploy.sh --push-only     push src/ to HEAD only
#   ./webapp-deploy.sh "short note"    push, new version, move the web app deployment in .deployment_id to it (same /exec URL)
set -e
CLASP_ACCOUNT="duke.bme406@gmail.com"                  # account that runs this project
USER_HOME="$(eval echo "~$(id -un)")"                  # real home folder, even if HOME was already overridden
case "$CLASP_ACCOUNT" in
  chory.e@gmail.com) export HOME="$USER_HOME" ;;
  chorylab@gmail.com) export HOME="$USER_HOME/.clasp-chorylab" ;;
  *) export HOME="$USER_HOME/.clasp-${CLASP_ACCOUNT%%@*}"; mkdir -p "$HOME" ;;
esac
echo "[clasp] account: $CLASP_ACCOUNT" >&2             # shows which account is in use
cd "$(dirname "$0")"

c() { # clasp 2.x only, clasp 3 renamed the deploy commands
  if command -v clasp >/dev/null 2>&1 && clasp --version 2>/dev/null | grep -q '^2\.'; then clasp "$@"; else npx --yes @google/clasp@2.4.2 "$@"; fi
}
count() { ls src/*.js src/*.gs src/*.html src/appsscript.json 2>/dev/null | wc -l | tr -d " "; }

if [ "$1" = "login" ]; then echo "== clasp login as $CLASP_ACCOUNT"; c login; c login --status || true; exit 0; fi # ./webapp-deploy.sh login

S="$(c login --status 2>&1 || true)"
echo "Should be logged in as: $CLASP_ACCOUNT"; echo "Currently: $S"
[[ "$S" == *"$CLASP_ACCOUNT"* ]] || { echo "Wrong clasp account. Run: ./webapp-deploy.sh login   Nothing pushed."; exit 1; }

if [ ! -s .clasp.json ] || [ ! -f .min_files ]; then echo "Not set up yet. Run: bash setup.sh \"<Turnstile site key>\""; exit 1; fi
MIN_FILES="$(cat .min_files)"
N="$(count)"
echo "== $N local files to push (live had $MIN_FILES)"
if [ "$N" -lt "$MIN_FILES" ]; then echo "Fewer files than the last push, a push would delete online files. Nothing pushed."; exit 1; fi

echo "== push"; c push -f
if [ "$1" = "--push-only" ]; then echo "== pushed to HEAD only"; exit 0; fi
NOTE="${1:-update}"
DEPLOY_ID="$(tr -d '[:space:]' < .deployment_id)"
echo "== redeploy $DEPLOY_ID: $NOTE"; c deploy -i "$DEPLOY_ID" -d "$NOTE"
echo "== done"

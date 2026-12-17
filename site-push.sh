#!/bin/bash
# Push the BME406 site (duke-bme406.github.io) to GitHub as duke-bme406. GitHub Actions then rebuilds the site.
#   ./site-push.sh "short note"     pull, commit every change with the note, push
#   ./site-push.sh --status         show the account check and what would be committed, change nothing
set -e
GH_ACCOUNT="duke-bme406"                                                            # GitHub account that pushes this repo
REPO_URL="https://duke-bme406@github.com/duke-bme406/duke-bme406.github.io.git"   # username in the URL picks the duke-bme406 login
BRANCH="main"
ACTIONS_URL="https://github.com/duke-bme406/duke-bme406.github.io/actions"
cd "$(dirname "$0")"

echo "Should push as: $GH_ACCOUNT"
REMOTE="$(git remote get-url origin)"
echo "Remote:         $REMOTE"
[ "$REMOTE" = "$REPO_URL" ] || { echo "origin is not $REPO_URL. Nothing pushed."; exit 1; }
if command -v gh >/dev/null 2>&1; then
  gh auth status --hostname github.com 2>&1 | grep -q "account $GH_ACCOUNT" \
    || { echo "gh has no $GH_ACCOUNT login. Run: gh auth login   then: gh auth setup-git   Nothing pushed."; exit 1; }
  echo "gh login:       $GH_ACCOUNT found"
fi
echo "Commit author:  $(git config user.name) <$(git config user.email)>"

if [ "$1" = "--status" ]; then git status --short; exit 0; fi
NOTE="$1"
[ -n "$NOTE" ] || { echo 'Usage: ./site-push.sh "short note"'; exit 1; }

echo "== pull"; git pull --rebase --autostash origin "$BRANCH"
git add -A
if git diff --cached --quiet; then
  echo "== nothing new to commit"
else
  echo "== committing:"; git diff --cached --name-status
  git commit -q -m "$NOTE"
fi
echo "== push"; git push origin "HEAD:$BRANCH"
echo "== done. Build: $ACTIONS_URL"

#!/bin/sh
# already-checked.sh: "done=true" when this commit is a merge that holds exactly
# the files of its branch, and that branch's checks passed; else "done=false"
# (a squash, main moved meanwhile, GitHub does not answer). For ci.yml, on main.
#   GH_TOKEN=... GITHUB_REPOSITORY=owner/repo sh .github/already-checked.sh
set -u
branch=$(git rev-parse -q --verify 'HEAD^2') || { echo "done=false"; exit 0; }
if [ "$(git rev-parse 'HEAD^{tree}')" = "$(git rev-parse "$branch^{tree}")" ]; then
  passed=$(gh api "repos/$GITHUB_REPOSITORY/actions/workflows/ci.yml/runs?head_sha=$branch&event=pull_request&per_page=1" \
    -q '.workflow_runs[0].conclusion') || passed=
  if [ "$passed" = success ]; then
    echo "$branch: the same files, checked already" >&2
    echo "done=true"; exit 0
  fi
fi
echo "done=false"

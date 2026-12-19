# Windows Git integration — both accounts stay separate
1. Each teammate commits or stashes existing changes separately on their own branch. Do not discard or force-push anything. Team lead checks `git status`, `git remote -v`, `git branch -a`. If uncommitted work, stop and preserve it first.
2. Extract ZIP OUTSIDE the repo, e.g. Downloads. Only team lead installs overlay once on a shared foundation branch from updated main:
```powershell
cd D:\blanket-run
git status
git switch main
git pull --ff-only origin main
git switch -c chore/shared-contract
python "$HOME\Downloads\blanket-run-starter\install_overlay.py" --repo "D:\blanket-run"
```
Adjust extracted path to actual location. Installer never overwrites; any different existing file blocks all copying. Review and merge conflicts manually; never delete the existing React project. Inspect git diff and add only starter files. Append ignore rules from IGNORE_RULES.txt to existing .gitignore (never replace). Commit and push:
```powershell
git status
git add AGENTS.md docs scripts/build_blanket_contract.py backend/app/contracts backend/blanket-run.env.example frontend/src/blanket-run-contract frontend/blanket-run.env.example tests/test_blanket_contract.py requirements-contract.txt .gitignore
git diff --cached --stat
git commit -m "Add shared Blanket Run v1 contract and instructions"
git push -u origin chore/shared-contract
```
Open PR into main, review with friend, merge. Existing files with identical bytes are safe and skipped.
3. Each dev, on OWN branch, with clean working tree:
```powershell
git fetch origin
git switch feature/backend
git merge origin/main
```
Friend substitutes feature/frontend. If branch missing, use `git switch -c feature/frontend origin/main` (or track existing remote branch). Resolve conflicts together; no force push. Repeat fetch/merge after every main contract update.
4. Open their role-specific prompt in docs and paste into their own Codex. Use `git push -u origin feature/backend` or frontend, open PRs often. Review and integrate vertical slices. Both can run same backend locally after pulling merged work; localhost is per laptop. Never share account passwords.
5. Install local contract test dependencies inside a virtualenv and run tests from repo root:
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-contract.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_blanket_contract.py -v
```
Then backend starts Uvicorn using backend developer's README and frontend runs npm install/npm run dev from existing frontend. This package is not a runnable full-stack implementation. AWS owner must verify costs/permissions before resources are provisioned.

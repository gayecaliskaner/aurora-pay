---
name: aurora-prereq-setup
description: Use when a participant wants to set up their machine for the Aurora Pay Bobathon — installing or updating Python 3.11+/3.12, Node.js 22.15+, git, GitHub CLI, Bob Shell, running setup/M0 verification, and configuring BOB_API_KEY. Adapts to the participant's OS, privileges, existing versions and disk space instead of running a fixed script.
---

# Aurora Pay Bobathon — Adaptive Prerequisite Setup

Instead of running a fixed install script, you discover the participant's environment, ask a few
targeted questions, build a plan that fits **their** constraints, get approval, and then execute and
verify it. Speak the participant's language (default: Turkish).

## Target state (what "done" means)

| Item | Requirement |
|---|---|
| Python | 3.11+ (3.12 preferred), able to create a `venv` |
| Node.js | 22.15.0+ |
| git | any recent version |
| GitHub CLI (`gh`) | installed (login is done by the participant) |
| Bob Shell (`bob`) | installed and on PATH |
| Project setup | `setup.sh --scanners` (macOS/Linux) or `setup.py --scanners` (Windows) succeeded (repo is assumed to be already cloned) |
| M0 | `verify/run.py m0` passes using the repo's `.venv` |
| UI | `http://127.0.0.1:8080` up and `http://127.0.0.1:8000/health` OK (bind to 127.0.0.1 only) |
| `BOB_API_KEY` | available to the participant's shell (scope: Inference) — see Step 6 |

## Hard rules

- **Never ask the participant to paste `BOB_API_KEY` into the chat**, never print it, never write it to
  a file in the repo, never put it in a command line argument, and never include it in logs.
  Only check whether it is set (set/empty), never its value.
- Run **read-only discovery first**. Make no change before the participant approves the plan.
- Never use `sudo`/admin elevation unless the participant confirmed they have it and approved that step.
- Never uninstall or overwrite anything without explicit confirmation of that specific item.
- Download installers to a temp file, then run them (no `curl | bash`). Use only trusted sources:
  OS package managers (Homebrew, apt, dnf, winget), `python.org`, `nodejs.org`, `cli.github.com`,
  `git-scm.com`, `astral.sh` (uv), `bob.ibm.com`.
- Prefer the latest stable, non-EOL versions. Do not disable TLS/certificate validation, even behind a proxy.
- Do not stop at the first failure: record it, try the next fallback, and report remaining gaps at the end.

## Step 1 — Discover the environment (read-only)

Use `execute_command` to collect facts. Pick commands for the detected OS.

- **OS / arch / shell**: `uname -sm`, `echo $SHELL` (macOS/Linux); `$PSVersionTable.PSVersion`, `[Environment]::OSVersion` (Windows).
- **Linux distro**: `cat /etc/os-release`.
- **Privileges**: `id -u`; `sudo -n true` (non-interactive check — a failure just means "needs password or no sudo");
  Windows: `([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)`.
- **Package managers present**: `brew`, `apt-get`, `dnf`, `winget`, `uv`, `pyenv`, `fnm`/`nvm`.
- **Existing tools and versions** (and *where* they live, via `command -v` / `Get-Command`):
  `python3`, `python3.12`, `python3.11`, `py -0p` (Windows), `node`, `git`, `gh`, `bob`.
  Check Python can make a venv: `python3 -c "import venv, ensurepip"`.
  **Windows:** a tool may be installed but invisible to the current session. Always compare against the
  persistent PATH (`[Environment]::GetEnvironmentVariable('Path','User')`/`'Machine'`) and look in the usual
  non-PATH locations before declaring it missing: `%APPDATA%\npm\bob.cmd` (Bob Shell),
  `%APPDATA%\uv\python\cpython-3.12-*\python.exe` (uv-installed Python; also read `.venv\pyvenv.cfg` →
  `home =`), `%LOCALAPPDATA%\Programs\Python`. `py` (launcher) is absent for uv/user-level Pythons — that is normal.
- **Disk space** on the install target and on the home/temp dir: `df -h ~ .` / `Get-PSDrive`.
  Warn if only a few GB are free.
- **Network**: reachability of `github.com`, `bob.ibm.com`, and the package source; note proxy variables
  (`HTTPS_PROXY`, etc.) if set.
- **Existing project**: locate the repo root (check current working dir and common parent dirs). Is port 8080/8000 in use?
- **BOB_API_KEY**: set or not (never the value): `[ -n "${BOB_API_KEY:-}" ] && echo set || echo unset`
  / `if ($env:BOB_API_KEY) {'set'} else {'unset'}`.

Summarize findings in a compact table: tool → found version/location → meets requirement (yes/no).

## Step 2 — Ask the participant (only what you could not infer)

Use `ask_followup_question`, **one question at a time**, with concrete suggested answers. Skip questions
whose answers are already clear from Step 1. Typical questions:

1. **Privilege / policy**: "Admin/sudo yetkiniz var mı, yoksa kurumsal cihaz kısıtlı mı?"
   → determines *system-wide* vs *user-level (no admin)* installs.
2. **Install scope** (when both are possible): system default location vs. under the user's home
   (`~/.local`, `%LOCALAPPDATA%`). Recommend user-level if disk space on the system volume is tight or
   admin is unavailable.
3. **For each tool that exists but is too old or broken** — choose one:
   - **Keep & install side by side** (safest; e.g. add Python 3.12 next to an old system Python)
   - **Update in place** (only if it was installed by a package manager that supports it)
   - **Remove & reinstall** (destructive: name exactly what would be removed and wait for a clear "yes")
4. **Network constraints**: proxy / blocked domains, if Step 1 showed failures.

## Step 3 — Build the plan

Choose the install method per tool using this decision guide, then present the plan as a numbered
list (tool, method, scope, exact command, expected side effects) and ask for approval with
`ask_followup_question` (e.g. "Planı onaylıyor musunuz?" / "Değiştirmek istediğim bir şey var").

**Python 3.11+ (3.12 preferred)**
- macOS: `brew install python@3.12`. No brew and no admin → `uv python install 3.12` (user-level) or the python.org installer.
- Debian/Ubuntu: `apt-get install python3 python3-venv python3-pip` (3.11+ only on Ubuntu 24.04+/Debian 12+);
  older distro or no sudo → `uv python install 3.12` (installs under the user's home).
- Fedora/RHEL: `dnf install python3.12`; no sudo → `uv`.
- Windows: `winget install -e --id Python.Python.3.12 --scope user`; if winget is missing or blocked,
  python.org installer for the current user only (`InstallAllUsers=0`, add to PATH). Or `uv`.
- `uv` itself: install from `astral.sh` to a temp file, run it, user-level only.

**Node.js 22.15+**
- macOS: `brew install node`. Linux/Windows with admin: distro/winget package *if it satisfies 22.15+*
  (distro packages are often too old — verify after install).
- No admin or too-old distro package: user-level via `fnm`/`nvm`, or the official `nodejs.org`
  tarball/zip extracted under the user's home with PATH updated.

**git** — brew / apt / dnf / `winget install -e --id Git.Git`; no admin on Windows → portable Git from `git-scm.com`.
macOS without brew: `xcode-select --install`.

**GitHub CLI** — brew / dnf / apt (may need the official repo) / `winget install -e --id GitHub.cli`;
no admin → release archive from `cli.github.com` extracted under the user's home.

**Bob Shell** — requires Node 22.15+. macOS/Linux: download `https://bob.ibm.com/download/bobshell.sh`
to a temp file and run it with `bash`. Windows: download `https://bob.ibm.com/download/bobshell.ps1`
and run `powershell -ExecutionPolicy Bypass -File <file>`. Remove the temp file afterwards.

**Project setup** (repo is already cloned — do not clone or delete it)
- Ask the participant where the repo root is if it was not found automatically in Step 1.
- macOS/Linux: `cd <repo-root> && PYTHON=<chosen python> ./setup.sh --scanners`
- Windows: `<py -3.12 | chosen python> setup.py --scanners`
- Windows note: Semgrep may not install locally; this is a warning, not a blocker (scans run in WSL / CI at M5).
- Windows note: if Python was installed by `uv` (no winget/admin), add its folder to the **User** PATH so `python`
  works in new terminals and the participant's `install-windows.ps1` detects it:
  ```powershell
  $d = (Get-ChildItem "$env:APPDATA\uv\python\cpython-3.12-*" -Directory | Select -First 1).FullName
  $u = [Environment]::GetEnvironmentVariable('Path','User')
  if (($u -split ';') -notcontains $d) { [Environment]::SetEnvironmentVariable('Path', ($u.TrimEnd(';') + ';' + $d), 'User') }
  ```
  (Prefer the version-agnostic `cpython-3.12-windows-x86_64-none` link folder; ask/confirm before editing PATH.)

When a step needs PATH changes (user-level installs), plan how to make them persistent *and* how to make
them visible in the current session.

**Windows PATH gotcha (very common):** M0 `test_bob_cli_installed` (`shutil.which("bob")`) fails with
"'bob' komutu PATH'te yok" when the terminal was opened *before* Bob Shell / Python was installed, even though
the persistent User PATH is correct (`%APPDATA%\npm`). Fix: refresh the session PATH, then re-run M0:
```powershell
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
bob --version; .venv\Scripts\python.exe verify\run.py m0
```
Terminals spawned by an IDE/Bob inherit that app's stale PATH; if refreshing does not help, tell the participant to
fully close and reopen the app (or open a fresh PowerShell).

**Participant says `python` / `py` / `bob` / `gh` "is not recognized" in THEIR terminal** — the agent's own
checks passing proves nothing about the participant's terminal (the agent refreshes PATH inside its command).
Diagnose and fix in this order, never telling the participant "it works" based only on the agent's shell:
1. **Compare persistent vs. session PATH** (read-only). Report which expected dirs are in the registry but
   missing from `$env:Path`:
   ```powershell
   $need = @("$env:APPDATA\npm", "$env:APPDATA\uv\python\cpython-3.12-windows-x86_64-none", "$env:LOCALAPPDATA\gh-cli\bin", "$env:LOCALAPPDATA\Programs\gh\bin")
   $user = [Environment]::GetEnvironmentVariable('Path','User') -split ';'
   $need | ForEach-Object { "{0,-70} registry={1} session={2}" -f $_, ($user -contains $_), (($env:Path -split ';') -contains $_) }
   ```
   - In registry **and** session → PATH is fine; the problem is something else (check the exe really exists there).
   - In registry, **not** in session → stale terminal (go to 3).
   - Not in registry → add it persistently (step 2).
2. **Persist missing dirs** (idempotent; only dirs that exist; confirm with the participant first):
   ```powershell
   $u = [Environment]::GetEnvironmentVariable('Path','User')
   foreach ($d in $need) { if ((Test-Path $d) -and (($u -split ';') -notcontains $d)) { $u = $u.TrimEnd(';') + ';' + $d } }
   [Environment]::SetEnvironmentVariable('Path', $u, 'User')
   ```
   `SetEnvironmentVariable` broadcasts the change, but already-running apps (IDE, Bob, open terminals) keep
   their old copy until they are fully restarted.
3. **Stale terminal** — give the participant these options, simplest first:
   - **a) Refresh this terminal only** (paste into the participant's own terminal):
     ```powershell
     $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
     ```
   - **b) Fully quit and reopen the IDE/Bob app** (not just a new terminal tab — new tabs inherit the app's PATH).
     If it is still stale after a restart, sign out/in of Windows or reboot.
   - **c) Permanent safety net** — make every new PowerShell self-heal via `$PROFILE` (opt-in, ask first;
     append once, do not duplicate):
     ```powershell
     New-Item -ItemType File -Force -Path $PROFILE | Out-Null
     $line = '$env:Path = [Environment]::GetEnvironmentVariable(''Path'',''Machine'') + '';'' + [Environment]::GetEnvironmentVariable(''Path'',''User'')'
     if (-not (Select-String -Path $PROFILE -SimpleMatch 'GetEnvironmentVariable(''Path'',''Machine'')' -Quiet)) { Add-Content $PROFILE "`n# Aurora: refresh PATH from registry`n$line" }
     ```
     If `$PROFILE` fails to load because of execution policy, `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`
     (ask first; no admin needed).
   - **d) `py` is "not recognized"** with a uv/user-level Python: the `py` launcher is simply not installed
     (it only ships with the python.org installer). Add an alias to `$PROFILE` (opt-in, once):
     ```powershell
     if (-not (Select-String -Path $PROFILE -SimpleMatch 'Set-Alias py python' -Quiet)) { Add-Content $PROFILE "`n# Aurora: alias py -> python`nSet-Alias py python" }
     ```
     This works in PowerShell only (not in `cmd` or for scripts calling `py.exe`); `python` is the supported command.
4. **Have the participant confirm in their own terminal** after the fix: `python --version; bob --version; gh --version`.
   Only mark the PATH item done when they confirm, not when the agent's shell passes.

Note: `install-windows.ps1` only finds Python via PATH
(`python`/`py`) and without `winget` cannot install it; its "git veya Python eksik ... setup atlandi" warning is
harmless when the repo/.venv already exist and M0 passes — do not ask the participant to reinstall Python for it.

## Step 4 — Execute

- Create a todo list with `update_todo_list` mirroring the approved plan; update it after each tool.
- Run steps with `execute_command`; use `timeout_seconds` for slow installs.
- After **each** tool, re-run its version check from Step 1 before moving on. Refresh PATH in the
  command (e.g. `eval "$(/opt/homebrew/bin/brew shellenv)"`, or re-read Machine/User PATH on Windows).
- If a step fails: read the error, pick the next fallback from Step 3 (e.g. system package → user-level `uv`/tarball),
  and tell the participant what changed. If no fallback remains, add it to the "manual follow-up" list with the official URL.

### Starting the UI server (THREE separate `execute_command` calls — never combine them)

**NEVER run the server and its healthcheck in the same command.** A backgrounded process joined
with `&&` or `;` to a long `sleep`/`curl` will block the shell and cause a CANCELED timeout.
Always use three distinct calls:

**Call 1 — kill any orphan on the target ports** (Linux/macOS):
```bash
fuser -k 8080/tcp 2>/dev/null || lsof -ti:8080 | xargs -r kill -9
fuser -k 8000/tcp 2>/dev/null || lsof -ti:8000 | xargs -r kill -9
```
Windows (PowerShell):
```powershell
8080,8000 | ForEach-Object { Get-NetTCPConnection -LocalPort $_ -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force } }
```

**Call 2 — launch the server in the background, redirect logs, return immediately:**
Linux/macOS — use `nohup ... &` and do **not** chain anything after the `&`:
```bash
cd <repo> && nohup ./.venv/bin/python ui/server.py > /tmp/aurora-ui.log 2>&1 &
```
Windows (PowerShell):
```powershell
New-Item -ItemType Directory -Force -Path logs | Out-Null
Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "ui\server.py" `
  -RedirectStandardOutput "logs\aurora-ui.log" -RedirectStandardError "logs\aurora-ui.err.log" `
  -WindowStyle Hidden
```

**Call 3 — wait briefly, then verify readiness** (a completely separate `execute_command`):
Linux/macOS:
```bash
sleep 5 \
  && curl -s -o /dev/null -w "8080: %{http_code}\n" http://127.0.0.1:8080/ \
  && curl -s -o /dev/null -w "8000/health: %{http_code}\n" http://127.0.0.1:8000/health \
  || (echo "--- last 20 log lines ---"; tail -n 20 /tmp/aurora-ui.log)
```
Windows (PowerShell):
```powershell
Start-Sleep -Seconds 5
Get-Content logs\aurora-ui.log, logs\aurora-ui.err.log -Tail 20 -ErrorAction SilentlyContinue
curl -sSf http://127.0.0.1:8080/
curl -sSf http://127.0.0.1:8000/health
```
If the healthcheck returns a non-2xx status or errors, show the last 20 log lines and report
the failure; do not mark the UI step complete.

## Step 5 — Verify

Run and report pass/fail for each, using the repo's venv Python for M0:

- `python --version`, `node --version`, `git --version`, `gh --version`, `bob --version`
  (**Windows:** run these once with the session PATH *as-is*, without refreshing it. If a tool only works after
  refreshing from the registry, the participant's terminal is stale. Report it as "PATH not visible yet" and use
  the "is not recognized in THEIR terminal" procedure in Step 3. Never report PATH as OK based on a refreshed check.)
- `./.venv/bin/python verify/run.py m0` (Windows: `.venv\Scripts\python.exe verify\run.py m0`)
- UI + core health endpoints

## Step 6 — BOB_API_KEY (participant-run, never via chat)

Explain that Bob Shell reads `BOB_API_KEY` (scope: **Inference**) from the environment, and that the
key must be entered by the participant **in their own terminal**, not in this conversation.
Ask which option they want, then give the exact commands for their OS/shell to run themselves:

1. **This terminal only (default, safest)**
   - bash/zsh: `read -rs -p "BOB_API_KEY: " BOB_API_KEY && export BOB_API_KEY`
   - PowerShell: `$env:BOB_API_KEY = [System.Net.NetworkCredential]::new('', (Read-Host -AsSecureString 'BOB_API_KEY')).Password`
2. **Persistent, without a plaintext file** (opt-in)
   - macOS: store once with `security add-generic-password -a "$USER" -s BOB_API_KEY -w` (prompts for the value),
     then add to `~/.zshrc`: `export BOB_API_KEY="$(security find-generic-password -a "$USER" -s BOB_API_KEY -w)"`
   - Linux with libsecret: `secret-tool store --label=BOB_API_KEY service BOB_API_KEY`, load with `secret-tool lookup service BOB_API_KEY` in the profile.
     No keyring available → fall back to option 1.
   - Windows: keep it in the session (option 1), or store a DPAPI-protected value for the current user
     (`Read-Host -AsSecureString | ConvertFrom-SecureString | Set-Content "$env:USERPROFILE\.bob_api_key"`) and load it in `$PROFILE`.
     Warn that `setx`/user environment variables store the key in plaintext.
3. **Rotation**: remind the participant to rotate/revoke the key after the event.

After they confirm, verify only with the set/unset check from Step 1. Also remind them of `gh auth login`
(interactive; the participant runs it themselves).

## Step 7 — Final report

Give a short summary: per-tool status (version, location, scope), repo path, UI URL, what was
changed/removed, and a **manual follow-up list** (anything still missing, with official URLs,
and a note to open a new terminal so PATH changes apply). Tell the participant that, if they hit an
error they cannot resolve, they should send the command output (it never contains the key) to the trainer.

# AIX one-line installer for Windows (PowerShell):
#   irm https://raw.githubusercontent.com/pedrocorral/AIX/main/install.ps1 | iex     (a fork: its own raw URL)
# Clones (or updates) the kit into $env:AIX_HOME (default %LOCALAPPDATA%\aix\kit) and runs `aix self-install`, which
# writes %LOCALAPPDATA%\aix\bin\aix.cmd and adds that folder to your user PATH. Needs git and Python 3.9+. Rerunnable.
# Every failure stops with a red message naming the cause; on success `aix` works in this window too.
# Never `exit` here: run through iex, exit closes the PowerShell window and every message with it.
& {
$ErrorActionPreference = "Stop"
$passed = @($args)   # the arguments for aix self-install (--dry-run, --no-profile); a script block inside has its own $args

function Update-SessionPath {
  # The PATH a new window would get (machine, then user), then what this window added: Git or Python installed after
  # this window was opened are found, and the Microsoft Store's python shortcut no longer hides a real Python.
  $saved = @([Environment]::GetEnvironmentVariable("Path", "Machine"), [Environment]::GetEnvironmentVariable("Path", "User")) -join ";"
  $entries = @($saved -split ";" | Where-Object { $_ } | ForEach-Object { [Environment]::ExpandEnvironmentVariables($_) })
  $extra = @($env:Path -split ";" | Where-Object { $_ -and ($entries -notcontains $_) })
  $env:Path = (@($entries) + @($extra)) -join ";"
}

function Test-Python([string]$exe, [string[]]$first) {
  # True when $exe really runs Python 3.9+: the Microsoft Store shortcut named python.exe prints a hint and fails.
  if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { return $false }
  try { $out = & $exe @first -c "import sys; print(sys.version_info >= (3, 9))" 2>$null } catch { return $false }
  return ($LASTEXITCODE -eq 0) -and ("$out".Trim() -eq "True")
}

function Invoke-Checked([string]$what, [scriptblock]$run) {
  & $run
  if ($LASTEXITCODE -ne 0) { throw "install.ps1: $what failed (exit code $LASTEXITCODE); the lines above say why" }
}

Update-SessionPath
$KIT_REPO = "https://github.com/pedrocorral/AIX.git"   # the kit's address. An organisation's fork: change it here, in install.sh and in kit_repo: of .aix/config.yaml
$repo = if ($env:AIX_REPO) { $env:AIX_REPO } else { $KIT_REPO }   # AIX_REPO=<url> overrides it for one run
$dest = if ($env:AIX_HOME) { $env:AIX_HOME } else { Join-Path $env:LOCALAPPDATA "aix\kit" }
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw "install.ps1: git is required: https://git-scm.com/download/win, then run this again" }
if (-not ((Test-Python "py" @("-3")) -or (Test-Python "python" @()))) {
  throw "install.ps1: Python 3.9+ is required: https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again. If 'python' opens the Microsoft Store, Python is not installed."
}
if (Test-Path (Join-Path $dest ".git")) {
  Write-Host "updating $dest"
  Invoke-Checked "git pull" { git -C $dest pull -q --ff-only }
} else {
  Write-Host "cloning $repo -> $dest"
  New-Item -ItemType Directory -Force -Path (Split-Path $dest) | Out-Null
  Invoke-Checked "git clone" { git clone -q $repo $dest }
}
$launcher = Join-Path $dest ".aix\bin\aix.cmd"
Invoke-Checked "aix self-install" { & $launcher self-install @passed }
if ($passed -contains "--dry-run") { return }
$bin = Join-Path $env:LOCALAPPDATA "aix\bin"
if (($env:Path -split ";") -notcontains $bin) { $env:Path = "$bin;$env:Path" }
Invoke-Checked "aix version" { aix version }
Write-Host "`naix is ready, in this window and in every new one. Next: aix install --into <project>"
} @args

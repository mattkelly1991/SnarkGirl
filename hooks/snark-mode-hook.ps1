# PowerShell sibling of snark-mode-hook.sh.
#
# Claude Code runs hooks through PowerShell on Windows when Git Bash is absent,
# and Copilot CLI runs a hook's `powershell` command on Windows. Without this
# file those users silently get no reminder.
#
# Usage: snark-mode-hook.ps1 --mark|--inject <HookEventName>
# Fails open: no usable Python means exit 0, never a broken session.
#
# Double-firing with the bash variant is harmless by design: marking is
# idempotent, and injection clears the marker before emitting.
$ErrorActionPreference = 'SilentlyContinue'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $dir 'snark_mode_hook.py'
foreach ($p in @('python', 'python3', 'py')) {
  if (Get-Command $p -ErrorAction SilentlyContinue) {
    $input | & $p $script $args[0] $args[1]
    exit 0
  }
}
exit 0

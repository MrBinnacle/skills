<#
Sets up the merge-clearance issuer (scripts/clearance.py) on one Windows host, under its own
account, for one repository. MRB-309; first used on the disposable lab repository.

No file on disk is run elevated. The owner pastes a command (New-OwnerCommand) into an ordinary
64-bit PowerShell window. It starts System32 Windows PowerShell elevated with -NoProfile in
System32; the loader resets the module path, downloads this file from GitHub at the reviewed
commit into memory, refuses it unless its SHA-256 is the reviewed one, and runs those bytes.

The elevated part does only what needs an administrator, with OS components only:
  - Program Files\skills-clearance, which only administrators can create, anchors everything:
    it counts as this setup's only with exactly the descriptor setup gives it, and is checked
    before anything is written, stopped or removed; it holds account.sid, and a directory,
    local account or task folder with this setup's names that is not tied to it is refused,
    never adopted;
  - the local account skills-clearance, created through ADSI so no password reaches a cmdlet;
  - secret\ (the account reads), run\ and receipts\ (the account writes), each owned by
    Administrators with a protected ACL compared exactly after writing;
  - the App: asks for the code GitHub shows after creating it from clearance-app.html, redeems
    it with .NET, refuses other permissions, and writes the key with its final ACL;
  - the task \skills-clearance\issue, registered disabled with an exact owner and DACL
    (Administrators owner; SYSTEM and Administrators full; the owner's account read and start),
    enabled only after both descriptors and its principal and action read back; then one run,
    checked against a nonce written for it, and the task disabled again if that run fails.

The task runs the same loader as the issuer account (-Service), which refuses any other token.
It unpacks hash-pinned Python (embeddable) and MinGit into run\, fetches the issuer at the
reviewed commit with that Git, and runs clearance.py with an allowlisted environment and a
private temporary directory. Nothing the ordinary account can write is run by the account that
reads the key.

Tear down: the -Remove owner command, then delete the App on GitHub.

Limits: the owner's account is a UAC split-token administrator, and UAC is not a security
boundary. The elevated process inherits that account's environment and starts from its
session, so a process already running as that account can subvert the elevation (for example
through a .NET profiler variable) and then read the key. A repository administrator can still
change the repository's rules.
#>
param(
  [ValidatePattern('^[0-9a-f]{40}$')][string]$IssuerSha,
  [ValidatePattern('^[0-9a-f]{64}$')][string]$InstallerSha256,
  [ValidatePattern('^[\w.-]+/[\w.-]+$')][string]$Repo = 'MrBinnacle/skills-clearance-lab',
  [switch]$Remove,
  [switch]$Service
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3

$Pins = @{
  # python.org; python.exe and python313.dll in it carry a valid Python Software Foundation
  # Authenticode signature (checked 2026-12-02).
  Python = @{ Url = 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip'; Dir = 'python-3.13.17'
              Sha256 = '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38' }
  # git-for-windows v2.56.1.windows.2; GitHub's asset digest and the release notes agree.
  Git    = @{ Url = 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip'; Dir = 'mingit-2.56.1.2'
              Sha256 = 'e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28' }
}
$Source   = 'https://github.com/MrBinnacle/skills.git'
$Raw      = 'https://raw.githubusercontent.com/MrBinnacle/skills'
$Svc      = 'skills-clearance'
$Folder   = 'skills-clearance'
$TaskName = 'issue'
$SY = 'S-1-5-18'; $BA = 'S-1-5-32-544'; $BU = 'S-1-5-32-545'

function New-Loader([string]$Sha, [string]$Hash, [string]$Repo, [switch]$Remove, [switch]$Service, [string]$Sid) {
  # PowerShell source that runs the reviewed installer bytes and nothing else. The service
  # loader first refuses any token but the enrolled account's SID, unelevated.
  if ($Sha -notmatch '^[0-9a-f]{40}$' -or $Hash -notmatch '^[0-9a-f]{64}$' -or $Repo -notmatch '^[\w.-]+/[\w.-]+$') {
    throw 'a commit is 40 hex digits, a SHA-256 is 64, and a repository is OWNER/NAME'
  }
  if ($Service -and $Sid -notmatch '^S-1-5-21-\d+-\d+-\d+-\d+$') { throw 'the service loader needs the enrolled account SID' }
  $mode = if ($Remove) { ' -Remove' } elseif ($Service) { ' -Service' } else { '' }
  $close = if ($Service) { '' } else { " finally { [void](Read-Host 'Press Enter to close') }" }
  $who = if ($Service) { @"
  `$i = [Security.Principal.WindowsIdentity]::GetCurrent()
  if (`$i.User.Value -ne '$Sid' -or ([Security.Principal.WindowsPrincipal]`$i).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'refusing: not the enrolled issuer account, or elevated' }

"@ } else { '' }
  @"
`$env:PSModulePath = [Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\Modules'
try {
  `$ErrorActionPreference = 'Stop'
$who  [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
  `$b = (New-Object Net.WebClient).DownloadData('$Raw/$Sha/scripts/clearance-setup.ps1')
  `$h = -join ([Security.Cryptography.SHA256]::Create().ComputeHash(`$b) | ForEach-Object { `$_.ToString('x2') })
  if (`$h -ne '$Hash') { throw "refusing: the installer's SHA-256 is `$h, not the reviewed one" }
  & ([scriptblock]::Create([Text.Encoding]::UTF8.GetString(`$b))) -IssuerSha '$Sha' -InstallerSha256 '$Hash' -Repo '$Repo'$mode
} catch { [Console]::Error.WriteLine(`$_.Exception.Message); exit 1 }$close
"@
}

function New-OwnerCommand([string]$Sha, [string]$Hash, [string]$Repo = 'MrBinnacle/skills-clearance-lab', [switch]$Remove) {
  # The one line the owner pastes into an ordinary 64-bit PowerShell window.
  $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes((New-Loader $Sha $Hash $Repo -Remove:$Remove)))
  "if (-not [Environment]::Is64BitProcess) { 'Use 64-bit Windows PowerShell' } else { `$s = [Environment]::GetFolderPath('System'); Start-Process `"`$s\WindowsPowerShell\v1.0\powershell.exe`" -Verb RunAs -WorkingDirectory `$s -ArgumentList '-NoProfile -EncodedCommand $enc' }"
}

function New-Security([bool]$dir, [string]$owner, [string[]]$grants) {
  $sec = if ($dir) { New-Object Security.AccessControl.DirectorySecurity } else { New-Object Security.AccessControl.FileSecurity }
  $sec.SetAccessRuleProtection($true, $false)
  $sec.SetOwner((New-Object Security.Principal.SecurityIdentifier($owner)))
  $inherit = if ($dir) { 'ContainerInherit, ObjectInherit' } else { 'None' }
  foreach ($g in $grants) {
    $sid, $rights = $g -split '=', 2
    $sec.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
      (New-Object Security.Principal.SecurityIdentifier($sid)), $rights, $inherit, 'None', 'Allow')))
  }
  $sec
}

function Get-SdForm($sec) {
  # The owner and the raw DACL in SDDL, every ACE and control flag included.
  $sec.GetSecurityDescriptorSddlForm('Owner, Access')
}

function Read-Sd([string]$path) {
  $a = [IO.File]::GetAttributes($path)
  if ($a -band [IO.FileAttributes]::ReparsePoint) { throw "$path is a reparse point" }
  if ($a -band [IO.FileAttributes]::Directory) { [IO.Directory]::GetAccessControl($path, 'Owner, Access') }
  else { [IO.File]::GetAccessControl($path, 'Owner, Access') }
}

function Assert-Sd([string]$path, $want) {
  # Exact. One allowance, for directories only: one reset through SetAccessControl is stored with
  # the auto-inherited flag, D:PAI rather than D:P (probe 2026-12-03); it grants nothing.
  # A file is written once at creation and must match exactly.
  $sec = Read-Sd $path
  $have = Get-SdForm $sec
  $w = Get-SdForm $want
  $ok = $have -ceq $w -or ($sec -is [Security.AccessControl.DirectorySecurity] -and $have -ceq $w.Replace('D:P(', 'D:PAI('))
  if (-not $ok) { throw "$path does not carry the expected owner and ACL: $have" }
}

function Set-Dir([string]$path, $sec) {
  # Created with its final descriptor in one call, or reset; then compared exactly.
  if (Test-Path -LiteralPath $path) {
    [void](Read-Sd $path)   # refuses a reparse point before anything is written through it
    # A fresh copy each time: .NET writes only sections it marks modified, and a written object
    # is no longer marked. SetAccessControl writes owner and DACL; Set-Acl also wants the SACL.
    $copy = New-Object Security.AccessControl.DirectorySecurity
    $copy.SetSecurityDescriptorSddlForm($sec.GetSecurityDescriptorSddlForm('Owner, Access'), 'Owner, Access')
    [IO.Directory]::SetAccessControl($path, $copy)
  } else { [void][IO.Directory]::CreateDirectory($path, $sec) }
  Assert-Sd $path $sec
}

function Write-Secret([string]$path, [byte[]]$bytes, $sec) {
  # Written once under a temporary name with its final owner and ACL, then renamed.
  $tmp = "$path.tmp"
  if (Test-Path -LiteralPath $tmp) { [IO.File]::Delete($tmp) }
  $s = New-Object IO.FileStream($tmp, [IO.FileMode]::CreateNew, [Security.AccessControl.FileSystemRights]::Write,
    [IO.FileShare]::None, 4096, [IO.FileOptions]::None, $sec)
  try { $s.Write($bytes, 0, $bytes.Length) } finally { $s.Dispose() }
  [IO.File]::Move($tmp, $path)
  Assert-Sd $path $sec
}

function Remove-Tree([string]$path) {
  # Deletes a directory tree without following any link: a junction or symlink inside is
  # removed as a link, and its target is left alone.
  $a = [IO.File]::GetAttributes($path)
  if ($a -band [IO.FileAttributes]::ReparsePoint) { if ($a -band [IO.FileAttributes]::Directory) { [IO.Directory]::Delete($path) } else { [IO.File]::Delete($path) }; return }
  if (-not ($a -band [IO.FileAttributes]::Directory)) {
    if ($a -band [IO.FileAttributes]::ReadOnly) {
      # Clearing read-only changes every name of the file, so only for a file with one name.
      $names = @(& "$([Environment]::GetFolderPath('System'))\fsutil.exe" hardlink list $path)
      if ($LASTEXITCODE -or $names.Count -ne 1) { throw "$path is read-only and has other names; it was left alone" }
      [IO.File]::SetAttributes($path, $a -band -bnot [IO.FileAttributes]::ReadOnly)
    }
    [IO.File]::Delete($path); return
  }
  foreach ($c in [IO.Directory]::GetFileSystemEntries($path)) { Remove-Tree $c }
  [IO.Directory]::Delete($path)
}

function New-PrivateDir([string]$path, [string]$sid) {
  # A directory only $sid (its owner), SYSTEM and Administrators can open.
  $sec = New-Security $true $sid "$sid=FullControl", "$SY=FullControl", "$BA=FullControl"
  [void][IO.Directory]::CreateDirectory($path, $sec)
  Assert-Sd $path $sec
}

function Read-IssuerJson([string]$path) {
  # A small JSON file the issuer account wrote; never echoed, since its name may lead elsewhere.
  if (-not (Test-Path -LiteralPath $path)) { return $null }
  $a = [IO.File]::GetAttributes($path)
  if ($a -band ([IO.FileAttributes]::ReparsePoint -bor [IO.FileAttributes]::Directory) -or (Get-Item -LiteralPath $path).Length -gt 65536) { throw "$path is not a plain small file" }
  try { [IO.File]::ReadAllText($path) | ConvertFrom-Json } catch { throw "$path is not valid JSON" }
}

function Get-Anchor([string]$root, [string]$sidFile, $rootSd, $sidSd) {
  # Before anything is written or removed. The root counts as this setup's only as a real
  # directory with exactly the descriptor setup gives it (its first step), so an unrelated
  # directory of that name is never adopted, reset or deleted. $null: no root; '': no account yet.
  if (-not (Test-Path -LiteralPath $root)) { return $null }
  try { Assert-Sd $root $rootSd } catch { throw "$root exists but this setup did not make it ($($_.Exception.Message)); nothing was changed" }
  if (-not (Test-Path -LiteralPath $sidFile)) { return '' }
  Assert-Sd $sidFile $sidSd
  $sid = [IO.File]::ReadAllText($sidFile).Trim()
  if ($sid -notmatch '^S-1-5-21-\d+-\d+-\d+-\d+$') { throw "$sidFile does not hold a local account SID; nothing was changed" }
  $sid
}

function Test-TaskDefinition($def, [string]$sid, [string]$exe, [string]$arguments, [string]$dir) {
  # $null when the registered task, read back, is the reviewed one: run as $sid by password,
  # not elevated, one action exactly as built, no trigger.
  $p = $def.Principal
  $runAs = if ($p.UserId -match '^S-1-') { $p.UserId } else {
    try { (New-Object Security.Principal.NTAccount($p.UserId)).Translate([Security.Principal.SecurityIdentifier]).Value } catch { "unknown account $($p.UserId)" } }
  $acts = @($def.Actions)
  if ($runAs -ne $sid) { "it runs as $runAs" }
  elseif ($p.RunLevel -ne 0 -or $p.LogonType -ne 1) { "run level $($p.RunLevel), logon type $($p.LogonType)" }
  elseif ($acts.Count -ne 1 -or $acts[0].Type -ne 0 -or $acts[0].Path -cne $exe -or $acts[0].Arguments -cne $arguments -or $acts[0].WorkingDirectory -cne $dir) { 'its action is not the one built' }
  elseif ($def.Triggers.Count) { 'it has a trigger' }
}

function Invoke-FirstRun($task, [string]$status, [string]$readback, [string]$nonce, [string]$sha, [string]$repo, [double]$minutes = 35) {
  # The task is enabled for this run only if it succeeds; any failure disables it again. Only a
  # status that carries this setup's invocation nonce, written by a run started after this call
  # and ending with the task's own result, counts.
  foreach ($p in $status, $readback) { if (Test-Path -LiteralPath $p) { [IO.File]::Delete($p) } }
  $start = (Get-Date).AddSeconds(-1)
  try {
    $task.Enabled = $true
    [void]$task.Run($null)
    $deadline = (Get-Date).AddMinutes($minutes)
    do { Start-Sleep 3 } while ((Get-Date) -lt $deadline -and ($task.GetInstances(0).Count -or -not (Test-Path -LiteralPath $status)))
    if ($task.GetInstances(0).Count) { throw "the first run did not finish within $minutes minutes; see the log" }
    $st = Read-IssuerJson $status
    if (-not $st -or $st.invocation -ne $nonce -or $st.issuer -ne $sha -or $st.repo -ne $repo -or $task.LastRunTime -lt $start) { throw 'SETUP INCOMPLETE: no status from this run' }
    if ([int64]$task.LastTaskResult -ne [int64]$st.exit) { throw "SETUP INCOMPLETE: the task ended with $($task.LastTaskResult) but recorded exit $($st.exit)" }
    $rb = Read-IssuerJson $readback
    if (-not $rb) { throw 'SETUP INCOMPLETE: the run did not reach the App scope readback' }
    if ($rb.problems) { throw 'SETUP INCOMPLETE: the App scope readback found problems' }
    if ($st.exit -notin 0, 1, 3) { throw "SETUP INCOMPLETE: the issuer failed (exit $($st.exit); see the log)" }
    $st
  } catch { $task.Enabled = $false; throw }
}

function Test-TaskSd([string]$sddl, [string]$agentSid) {
  # $null when the descriptor is exactly: owner Administrators; protected DACL of plain allow
  # ACEs: SYSTEM and Administrators full, the agent read and execute (generic or mapped form).
  $sd = New-Object Security.AccessControl.RawSecurityDescriptor($sddl)
  if (-not $sd.Owner -or $sd.Owner.Value -ne $BA) { return "owner is $($sd.Owner)" }
  if (-not $sd.DiscretionaryAcl) { return 'no DACL' }
  if (-not ($sd.ControlFlags -band [Security.AccessControl.ControlFlags]::DiscretionaryAclProtected)) { return 'DACL is not protected' }
  $want = @{ $SY = @(0x1F01FFL, 0x10000000L); $BA = @(0x1F01FFL, 0x10000000L); $agentSid = @(0x1200A9L, 0xA0000000L) }
  $seen = @{}
  foreach ($ace in $sd.DiscretionaryAcl) {
    if ($ace.AceType -ne 'AccessAllowed' -or $ace -isnot [Security.AccessControl.CommonAce]) { return "unexpected ACE $($ace.AceType)" }
    if ($ace.AceFlags -ne 'None') { return "ACE flags $($ace.AceFlags)" }
    $sid = $ace.SecurityIdentifier.Value
    $mask = [int64]$ace.AccessMask -band 0xFFFFFFFFL
    if (-not $want.ContainsKey($sid) -or $mask -notin $want[$sid] -or $seen[$sid]) { return "unexpected grant to $sid, mask 0x$('{0:x}' -f $mask)" }
    $seen[$sid] = $true
  }
  if ($seen.Count -ne 3) { return "missing grants; has $(@($seen.Keys) -join ', ')" }
  return $null
}

function Invoke-Exe([string]$exe, [string]$arguments, [string]$temp, [string]$log) {
  # Runs with an allowlisted environment and a given temporary directory.
  $p = New-Object Diagnostics.ProcessStartInfo
  $p.FileName = $exe; $p.Arguments = $arguments
  $p.UseShellExecute = $false; $p.RedirectStandardOutput = $true; $p.RedirectStandardError = $true
  $p.WorkingDirectory = Split-Path $exe
  $p.EnvironmentVariables.Clear()
  foreach ($kv in @{ SystemRoot = [Environment]::GetFolderPath('Windows'); PATH = [Environment]::GetFolderPath('System'); TEMP = $temp; TMP = $temp
                     GIT_CONFIG_NOSYSTEM = '1'; GIT_CONFIG_GLOBAL = 'NUL'; GIT_ATTR_NOSYSTEM = '1'; GIT_TERMINAL_PROMPT = '0' }.GetEnumerator()) {
    $p.EnvironmentVariables[$kv.Key] = $kv.Value
  }
  $proc = [Diagnostics.Process]::Start($p)
  $err = $proc.StandardError.ReadToEndAsync()
  $out = $proc.StandardOutput.ReadToEnd()
  $proc.WaitForExit()
  if ($log) { [IO.File]::AppendAllText($log, $out + $err.Result) }
  [pscustomobject]@{ Code = $proc.ExitCode; Out = $out; Err = $err.Result }
}

function Get-Pinned([hashtable]$pin, [string]$parent, [string]$temp) {
  # The pinned archive under $parent, in a directory named for its digest: downloaded into
  # memory, refused unless it matches, unpacked into a temporary directory, renamed into place.
  $dest = Join-Path $parent "$($pin.Dir)-$($pin.Sha256.Substring(0, 16))"
  if (Test-Path -LiteralPath $dest) { return $dest }
  $b = (New-Object Net.WebClient).DownloadData($pin.Url)
  $h = -join ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') })
  if ($h -ne $pin.Sha256) { throw "$($pin.Url) has SHA-256 $h, not the pinned $($pin.Sha256)" }
  $tmp = Join-Path $temp ([guid]::NewGuid().ToString('N'))
  Add-Type -AssemblyName System.IO.Compression
  $zip = New-Object IO.Compression.ZipArchive((New-Object IO.MemoryStream(, $b)))
  try {
    $root = [IO.Path]::GetFullPath($tmp) + '\'
    foreach ($e in $zip.Entries) {
      $out = [IO.Path]::GetFullPath((Join-Path $tmp $e.FullName))
      if (-not $out.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { throw "zip entry $($e.FullName) leaves $dest" }
      if ($e.FullName.EndsWith('/')) { [void][IO.Directory]::CreateDirectory($out); continue }
      [void][IO.Directory]::CreateDirectory((Split-Path $out))
      $r = $e.Open(); $w = [IO.File]::Create($out)
      try { $r.CopyTo($w) } finally { $w.Dispose(); $r.Dispose() }
    }
  } finally { $zip.Dispose() }
  [IO.Directory]::Move($tmp, $dest)
  $dest
}

function Get-Issuer([string]$git, [string]$sha, [string]$source, [string]$parent, [string]$temp) {
  # A complete checkout of exactly $sha, Git checking every object, renamed into place.
  $dest = Join-Path $parent $sha
  if (Test-Path -LiteralPath $dest) { return $dest }
  $tmp = Join-Path $temp ([guid]::NewGuid().ToString('N'))
  $q = "`"$tmp`""
  $c = "-c safe.directory=* -c core.autocrlf=false -c core.attributesFile=NUL -c advice.detachedHead=false -C $q"
  foreach ($a in "init -q $q", "$c fetch -q --depth 1 --no-tags $source $sha", "$c checkout -q $sha",
                 "$c fsck --full --strict --no-dangling", "$c rev-parse HEAD") {
    $r = Invoke-Exe $git $a $temp
    if ($r.Code) { throw "git $a failed ($($r.Code)): $($r.Err)" }
  }
  if ($r.Out.Trim() -ne $sha) { throw "checked out $($r.Out.Trim()), not $sha" }
  [IO.Directory]::Move($tmp, $dest)
  $dest
}

function Test-NotFound($err) {
  # Task Scheduler reports a missing folder or task as HRESULT 0x80070002 or 0x80070003.
  $e = $err.Exception
  while ($e) { if ($e.HResult -in -2147024894, -2147024893) { return $true }; $e = $e.InnerException }
  $false
}

# ---------------------------------------------------------------------------------------------
$System = [Environment]::GetFolderPath('System')
$env:PSModulePath = "$System\WindowsPowerShell\v1.0\Modules"
$env:Path = "$System;$([Environment]::GetFolderPath('Windows'))"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if (-not [Environment]::Is64BitProcess) { throw 'run this in 64-bit PowerShell' }
if (-not $IssuerSha -or -not $InstallerSha256) { throw 'run this through the owner command' }
$Root     = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'skills-clearance'
$Secret   = "$Root\secret"
$RunDir   = "$Root\run"
$Receipts = "$Root\receipts"
$Config   = "$Secret\app.json"
$Status   = "$Receipts\last-run.json"
$Machine  = [Environment]::MachineName
$Identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$IsAdmin  = ([Security.Principal.WindowsPrincipal]$Identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$SidFile  = "$Root\account.sid"
$Invocation = "$Root\invocation"
$RootSd  = New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$BU=ReadAndExecute"
$SidSd   = New-Security $false $BA "$SY=FullControl", "$BA=FullControl", "$BU=Read"
# The recorded account, through a root this setup made; checked before any write or removal.
$recorded = Get-Anchor $Root $SidFile $RootSd $SidSd

if ($Service) {
  # As the issuer account, from the task; any other token is refused before anything is run.
  $enrolled = $recorded
  if (-not $enrolled -or $Identity.User.Value -ne $enrolled -or $IsAdmin -or $Identity.Groups.Value -contains $BA) {
    throw "service mode runs only as the enrolled issuer account without administrator rights, not as $($Identity.Name)"
  }
  $started = (Get-Date).ToUniversalTime().ToString('o')
  $log = "$Receipts\last-run.log"
  [IO.File]::WriteAllText($log, "run $started, issuer $IssuerSha, $Repo`r`n")
  $temp = "$RunDir\tmp-$([guid]::NewGuid().ToString('N'))"
  New-PrivateDir $temp $enrolled
  $code = 2
  try {
    $py  = Get-Pinned $Pins.Python $RunDir $temp
    $git = Get-Pinned $Pins.Git $RunDir $temp
    [void][IO.Directory]::CreateDirectory("$RunDir\issuer")
    $dir = Get-Issuer "$git\cmd\git.exe" $IssuerSha $Source "$RunDir\issuer" $temp
    $code = (Invoke-Exe "$py\python.exe" "-I -S `"$dir\scripts\clearance.py`" --git `"$git\cmd\git.exe`" issue --repo $Repo --all --issuer app --app-config `"$Config`" --receipts `"$Receipts`"" $temp $log).Code
  } catch { $code = 2; [IO.File]::AppendAllText($log, "service failed: $($_.Exception.Message)`r`n") }
  try { Remove-Tree $temp } catch { $code = 2; [IO.File]::AppendAllText($log, "cleanup failed: $($_.Exception.Message)`r`n") }
  # Published last, after every fallible step, with the code this process exits with.
  $nonce = if (Test-Path -LiteralPath $Invocation) { [IO.File]::ReadAllText($Invocation).Trim() }
  [IO.File]::WriteAllText($Status, (@{ started = $started; invocation = $nonce; issuer = $IssuerSha; repo = $Repo; exit = $code } | ConvertTo-Json))
  exit $code
}

if (-not $IsAdmin) { throw 'run this elevated, through the owner command' }
$Me = $Identity.User.Value
$sched = New-Object -ComObject Schedule.Service
$sched.Connect()
function Get-Account { try { Get-LocalUser -Name $Svc } catch [Microsoft.PowerShell.Commands.UserNotFoundException] { $null } }
function Get-TaskFolder { try { $sched.GetFolder("\$Folder") } catch { if (Test-NotFound $_) { $null } else { throw } } }
function Get-Task($f) { try { $f.GetTask($TaskName) } catch { if (Test-NotFound $_) { $null } else { throw } } }
function Stop-Issuer([string]$svcSid) {
  # No new start, the running instance stopped, and no process of the issuer account left.
  $f = Get-TaskFolder
  $t = if ($f) { Get-Task $f }
  if ($t) {
    $t.Enabled = $false
    $t.Stop(0)
    $deadline = (Get-Date).AddMinutes(2)
    while ($t.GetInstances(0).Count -and (Get-Date) -lt $deadline) { Start-Sleep 1 }
    if ($t.GetInstances(0).Count) { throw 'the issuer task did not stop' }
  }
  if (-not $svcSid) { return }
  # Each candidate is opened first; while that handle is open its process ID cannot be reused,
  # so the owner is checked again and the kill goes through the same handle. Rounds repeat
  # until one finds no issuer process; with the task disabled nothing else starts one.
  # Processes the debug privilege cannot open are protected ones, which the account cannot start.
  [Diagnostics.Process]::EnterDebugMode()
  $owner = { param($id) $w = Get-CimInstance Win32_Process -Filter "ProcessId=$id"; if ($w) { (Invoke-CimMethod -InputObject $w -MethodName GetOwnerSid -ErrorAction SilentlyContinue).Sid } }
  for ($round = 0; $round -lt 10; $round++) {
    $found = 0
    foreach ($w in Get-CimInstance Win32_Process) {
      # An unreadable owner is a process already gone, or System's.
      if ((Invoke-CimMethod -InputObject $w -MethodName GetOwnerSid -ErrorAction SilentlyContinue).Sid -ne $svcSid) { continue }
      try { $p = [Diagnostics.Process]::GetProcessById($w.ProcessId); [void]$p.Handle } catch { continue }   # already gone
      try {
        if ($p.HasExited -or (& $owner $p.Id) -ne $svcSid) { continue }
        $found++
        $p.Kill()
        if (-not $p.WaitForExit(30000)) { throw "issuer process $($p.Id) did not stop" }
      } finally { $p.Dispose() }
    }
    if (-not $found) { return }
  }
  throw 'issuer processes kept appearing; nothing more was changed'
}

# What exists, and whether it is tied to this setup's anchor. A task folder or account with
# this setup's names counts as this setup's only through the SID recorded in the anchor.
$acct = Get-Account
if ($acct -and $acct.SID.Value -ne $recorded) {
  throw "a local account named $Svc exists that this setup has not recorded; nothing was changed. If an earlier setup stopped right after creating it, delete it (Remove-LocalUser $Svc) and run again."
}
$taskDir = Get-TaskFolder
if ($taskDir) {
  $why = if (-not $recorded) { 'no installation is recorded' } else { Test-TaskSd $taskDir.GetSecurityDescriptor(5) $Me }
  if (-not $why) {
    $other = @($taskDir.GetTasks(1) | Where-Object Name -ne $TaskName)
    $t = Get-Task $taskDir
    $runAs = if ($t) { try { (New-Object Security.Principal.NTAccount($t.Definition.Principal.UserId)).Translate([Security.Principal.SecurityIdentifier]).Value } catch { 'an unknown account' } }
    $why = if ($other.Count) { "it holds other tasks" } elseif ($t -and $runAs -ne $recorded) { "its task runs as $runAs" }
  }
  if ($why) { throw "a task folder \$Folder exists that this setup did not create ($why); nothing was changed" }
}

if ($Remove) {
  if ($acct) { Disable-LocalUser -SID $acct.SID }
  Stop-Issuer $recorded
  if ($taskDir) {
    if (Get-Task $taskDir) { $taskDir.DeleteTask($TaskName, 0) }
    $sched.GetFolder('\').DeleteFolder($Folder, 0)
  }
  if ($acct) {
    Get-CimInstance Win32_UserProfile | Where-Object SID -eq $acct.SID.Value | Remove-CimInstance
    Remove-LocalUser -SID $acct.SID
  }
  # Without following links. Interrupted, a rerun finds the directory without account or task.
  if (Test-Path -LiteralPath $Root) { Remove-Tree $Root }
  if ((Get-TaskFolder) -or (Get-Account) -or (Test-Path -LiteralPath $Root)) { throw 'removal is incomplete; run it again' }
  'Removed the task, the account and its profile, and the directory with the App key.'
  'Now delete the App on GitHub: Settings > Developer settings > GitHub Apps > the App > Advanced > Delete GitHub App.'
  return
}

# 1. The anchor directory.
Set-Dir $Root $RootSd

# 2. The issuer account, recorded by SID in the anchor.
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 24
$rng.GetBytes($bytes)
$plain = [Convert]::ToBase64String($bytes) + 'aA1!'
if ($acct) { $u = [ADSI]"WinNT://$Machine/$Svc,user"; $u.SetPassword($plain); $u.SetInfo(); Enable-LocalUser -SID $acct.SID }   # an interrupted -Remove disabled it
else {
  $u = ([ADSI]"WinNT://$Machine").Create('user', $Svc)
  $u.SetPassword($plain)
  $u.Put('Description', 'Merge-clearance issuer: the only account that reads the GitHub App key')
  $u.Put('UserFlags', 0x10000 -bor 0x40 -bor 0x200)   # password never expires, cannot change, normal account
  $u.SetInfo()
  $acct = Get-Account
  if (Test-Path -LiteralPath $SidFile) { [IO.File]::Delete($SidFile) }
  Write-Secret $SidFile ([Text.Encoding]::ASCII.GetBytes($acct.SID.Value)) $SidSd
}
$SvcSid = $acct.SID.Value

# 3. Directories, each owned by Administrators with a protected ACL, compared exactly. run\ is
#    emptied every time: nothing in it is reused across a setup, whoever left it there.
Stop-Issuer $SvcSid
if (Test-Path -LiteralPath $RunDir) { Remove-Tree $RunDir }
$FileSd = New-Security $false $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Read"
Set-Dir $Secret (New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Read")
Set-Dir $RunDir (New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Modify", "$BU=ReadAndExecute")
Set-Dir $Receipts (New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Modify", "$BU=ReadAndExecute")

# 4. The task, registered disabled; its descriptors, principal and action read back. Before the
#    App exists, so every elevated readback has passed before anything is created on GitHub.
$TaskSddl = "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$Me)"
$taskDir = Get-TaskFolder
if ($taskDir) { $bad = Test-TaskSd $taskDir.GetSecurityDescriptor(5) $Me; if ($bad) { throw "the task folder changed during setup ($bad)" } }
else { $taskDir = $sched.GetFolder('\').CreateFolder($Folder, $TaskSddl) }
$def = $sched.NewTask(0)
$def.Settings.Enabled = $false
$def.Settings.ExecutionTimeLimit = 'PT30M'
$def.Settings.MultipleInstances = 2   # ignore a new start while one runs
$def.Settings.DisallowStartIfOnBatteries = $false
$def.Settings.StopIfGoingOnBatteries = $false
$def.Principal.RunLevel = 0
$action = $def.Actions.Create(0)
$exe = "$System\WindowsPowerShell\v1.0\powershell.exe"
$arguments = '-NoProfile -NonInteractive -EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes((New-Loader $IssuerSha $InstallerSha256 $Repo -Service -Sid $SvcSid)))
$action.Path = $exe
$action.Arguments = $arguments
$action.WorkingDirectory = $System
# 0x16: create or update, and do not add an entry for the run-as account.
[void]$taskDir.RegisterTaskDefinition($TaskName, $def, 0x16, "$Machine\$Svc", $plain, 1, $TaskSddl)
Remove-Variable plain, bytes
$task = Get-Task $taskDir
foreach ($o in $taskDir, $task) {
  $bad = Test-TaskSd $o.GetSecurityDescriptor(5) $Me
  if ($bad) { throw "the task's security descriptor: $bad; the task stays disabled" }
}
$bad = Test-TaskDefinition $task.Definition $SvcSid $exe $arguments $System
if ($bad) { throw "the registered task is not the one built ($bad); it stays disabled" }

# 5. The App key. app.json is written last, so it marks a finished enrollment; leftovers of an
#    interrupted one are discarded. Nothing from GitHub's answer reaches an error message.
if (-not (Test-Path -LiteralPath $Config)) {
  foreach ($f in [IO.Directory]::GetFiles($Secret)) { [IO.File]::Delete($f) }
  'Open scripts\clearance-app.html (from the repository) in your browser, press Continue, then'
  'Create GitHub App. GitHub then shows the lab repository with ?code=... in the address bar.'
  '(If an earlier run stopped after you created an App, delete that App on GitHub first.)'
  $codeSec = Read-Host 'Paste the code' -AsSecureString
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($codeSec)
  try { $code = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
  if ($code -notmatch '^[0-9A-Za-z_-]{1,100}$') { throw 'that is not a manifest code' }
  try {
    $req = [Net.HttpWebRequest]::Create("https://api.github.com/app-manifests/$code/conversions")
    $req.Method = 'POST'; $req.Accept = 'application/vnd.github+json'; $req.UserAgent = 'skills-clearance-setup'; $req.ContentLength = 0
    $resp = $req.GetResponse()
    $reader = New-Object IO.StreamReader($resp.GetResponseStream())
    try { $body = $reader.ReadToEnd() } finally { $reader.Dispose(); $resp.Dispose() }
    Add-Type -AssemblyName System.Web.Extensions
    $app = (New-Object Web.Script.Serialization.JavaScriptSerializer).DeserializeObject($body)
    $perms = (@($app['permissions'].Keys | Sort-Object | ForEach-Object { "$_=$($app['permissions'][$_])" })) -join ','
    $summary = "App $($app['slug']) (id $($app['id'])), owner $($app['owner']['login']), permissions [$perms], events [$(@($app['events']) -join ',')]"
    $pem = [string]$app['pem']
  } catch { throw 'GitHub did not return a usable App for that code (it is single-use and expires after an hour); no details are shown because the answer may hold the key' }
  finally { Remove-Variable code, body -ErrorAction SilentlyContinue }
  if ($perms -ne 'metadata=read,pull_requests=read,statuses=write' -or @($app['events']).Count -or $app['owner']['login'] -ne $Repo.Split('/')[0]) {
    throw "$summary is not the App this setup expects; nothing was stored. Delete it on GitHub."
  }
  Write-Secret "$Secret\app.pem" ([Text.Encoding]::ASCII.GetBytes($pem)) $FileSd
  Write-Secret $Config ([Text.Encoding]::UTF8.GetBytes((@{ app_id = $app['id']; slug = $app['slug']; key = "$Secret\app.pem" } | ConvertTo-Json))) $FileSd
  Remove-Variable pem, app
  "Created $summary."
  "Now open https://github.com/apps/$(($summary -split ' ')[1])/installations/new, choose 'Only select repositories', pick $($Repo.Split('/')[1]), and Install."
  [void](Read-Host 'Press Enter once it is installed')
}
foreach ($f in [IO.Directory]::GetFiles($Secret)) { Assert-Sd $f $FileSd }

# 6. One run, observed to its end; only evidence written by this run counts.
$nonce = [guid]::NewGuid().ToString('N')
if (Test-Path -LiteralPath $Invocation) { [IO.File]::Delete($Invocation) }
Write-Secret $Invocation ([Text.Encoding]::ASCII.GetBytes($nonce)) $SidSd
"Receipts and log (read them from your own window): $Receipts"
$st = Invoke-FirstRun $task $Status "$Receipts\app-readback.json" $nonce $IssuerSha $Repo
"Task \$Folder\$TaskName (issuer $IssuerSha, $Repo): enabled, startable by your account."
"SETUP OK: the App reads back as scoped; issuer exit $($st.exit) (0 all cleared, 1 some refused, 3 some moved)."

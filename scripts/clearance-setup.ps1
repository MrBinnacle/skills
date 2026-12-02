<#
Sets up the merge-clearance issuer (scripts/clearance.py) on one Windows host, under its own
account, for one repository. MRB-309; first used on the disposable lab repository.

Nothing here is run from a file. The owner pastes a command (New-OwnerCommand, below) into an
ordinary PowerShell window; it starts System32 Windows PowerShell elevated with -NoProfile,
which downloads this file from GitHub at the reviewed commit into memory, refuses it unless its
SHA-256 is the reviewed one, and runs those bytes. So no file a non-administrator can write is
executed elevated: not a checkout, not a profile, not a module (PSModulePath is reset first).

Elevated, it:
  1. resolves every location from the OS (never from environment variables the user controls);
  2. downloads pinned Python (embeddable) and MinGit into memory, refuses them unless their
     SHA-256 matches, and unpacks them into a fresh directory under Program Files; then
     fetches the issuer at the reviewed commit with that Git into another fresh directory,
     where Git verifies every object against the commit hash. Earlier copies are deleted, never
     reused. Python is never run elevated;
  3. creates the local account skills-clearance and records its SID; a later run refuses an
     account of that name that it did not create. A random password registers the task and is
     then dropped; it never appears on a command line or in a cmdlet parameter;
  4. creates secret\ (readable only by that account, SYSTEM and Administrators) and receipts\
     (written by that account, readable by users);
  5. if there is no App key yet: asks for the code GitHub shows after creating the App from
     clearance-app.html, redeems it, and writes the key with its final owner and ACL;
  6. registers \skills-clearance\issue with an exact security descriptor (SYSTEM and
     Administrators full; the owner's account read and start only), reads it back, runs the
     task once and checks the result and the App scope readback.

Tear down: the -Remove command (New-OwnerCommand -Remove), then delete the App on GitHub.

Limits: the owner's account is a UAC split-token administrator, and UAC is not a security
boundary; a process running as that account can wait for, or hijack, an elevation and then
read the key. A repository administrator can still change the repository's rules.
#>
param(
  [ValidatePattern('^[0-9a-f]{40}$')][string]$IssuerSha,
  [ValidatePattern('^[\w.-]+/[\w.-]+$')][string]$Repo = 'MrBinnacle/skills-clearance-lab',
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3

$Pins = @{
  # python.org; python.exe and python313.dll in it carry a valid Python Software Foundation
  # Authenticode signature (checked 2026-12-02).
  Python = @{ Url = 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip'
              Sha256 = '9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38' }
  # git-for-windows v2.56.1.windows.2; the hash GitHub reports for the asset and the release notes agree.
  Git    = @{ Url = 'https://github.com/git-for-windows/git/releases/download/v2.56.1.windows.2/MinGit-2.56.1.2-64-bit.zip'
              Sha256 = 'e9a9cad9be796c049d2bf709aadb728d85615011675b8e0c67548bda66f30d28' }
}
$Source = 'https://github.com/MrBinnacle/skills.git'
$Raw    = 'https://raw.githubusercontent.com/MrBinnacle/skills'
$Svc    = 'skills-clearance'
$Folder = 'skills-clearance'
$TaskName = 'issue'
$SY = 'S-1-5-18'; $BA = 'S-1-5-32-544'; $BU = 'S-1-5-32-545'
$TI = 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'; $CO = 'S-1-3-0'

function New-OwnerCommand([string]$Sha, [string]$InstallerSha256, [switch]$Remove) {
  # The one line the owner pastes into an ordinary PowerShell window.
  $arg = if ($Remove) { '-Remove' } else { "-IssuerSha '$Sha'" }
  $loader = @"
try {
  `$ErrorActionPreference = 'Stop'
  if (@([Environment]::GetEnvironmentVariables().Keys) -match '^(COR_|COMPLUS_|DOTNET_)') { throw 'refusing: a .NET runtime variable is set' }
  `$env:PSModulePath = [Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\Modules'
  [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
  `$b = (New-Object Net.WebClient).DownloadData('$Raw/$Sha/scripts/clearance-setup.ps1')
  `$h = -join ([Security.Cryptography.SHA256]::Create().ComputeHash(`$b) | ForEach-Object { `$_.ToString('x2') })
  if (`$h -ne '$InstallerSha256') { throw "refusing: the installer's SHA-256 is `$h, not the reviewed one" }
  & ([scriptblock]::Create([Text.Encoding]::UTF8.GetString(`$b))) $arg
} catch { Write-Host (`$_ | Out-String) -ForegroundColor Red } finally { [void](Read-Host 'Press Enter to close') }
"@
  $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($loader))
  "Start-Process ([Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\powershell.exe') -Verb RunAs -ArgumentList '-NoProfile -EncodedCommand $enc'"
}

function Test-WriteRights([int64]$rights) {
  # Any right that changes, deletes, renames or re-permissions the object or its children.
  $w = 0x2 -bor 0x4 -bor 0x10 -bor 0x40 -bor 0x100 -bor 0x10000 -bor 0x40000 -bor 0x80000 -bor 0x40000000 -bor 0x10000000
  return ($rights -band $w) -ne 0
}

function Assert-AdminOnly([string]$path) {
  # Owner and every Allow entry, inherit-only included, are SYSTEM, Administrators,
  # TrustedInstaller or CREATOR OWNER whenever the entry carries a write right.
  $item = Get-Item -LiteralPath $path -Force
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "$path is a reparse point" }
  $sidType = [Security.Principal.SecurityIdentifier]
  $acl = Get-Acl -LiteralPath $path
  if ($acl.GetOwner($sidType).Value -notin $SY, $BA, $TI) { throw "$path is owned by $($acl.Owner)" }
  foreach ($ace in $acl.GetAccessRules($true, $true, $sidType)) {
    if ($ace.AccessControlType -eq 'Allow' -and $ace.IdentityReference.Value -notin $SY, $BA, $TI, $CO -and (Test-WriteRights ([int64]$ace.FileSystemRights))) {
      throw "$path grants write access to $($ace.IdentityReference)"
    }
  }
}

function New-Security([bool]$dir, [string[]]$grants) {
  $sec = if ($dir) { New-Object Security.AccessControl.DirectorySecurity } else { New-Object Security.AccessControl.FileSecurity }
  $sec.SetAccessRuleProtection($true, $false)
  $sec.SetOwner((New-Object Security.Principal.SecurityIdentifier($BA)))
  $inherit = if ($dir) { 'ContainerInherit, ObjectInherit' } else { 'None' }
  foreach ($g in $grants) {
    $sid, $rights = $g -split '=', 2
    $sec.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
      (New-Object Security.Principal.SecurityIdentifier($sid)), $rights, $inherit, 'None', 'Allow')))
  }
  $sec
}

function Set-Protected([string]$path, [string[]]$grants) {
  # Creates the directory with its final ACL in one call, or replaces an existing one's.
  $sec = New-Security $true $grants
  if (Test-Path -LiteralPath $path) { Set-Acl -LiteralPath $path -AclObject $sec } else { [void][IO.Directory]::CreateDirectory($path, $sec) }
}

function Write-Secret([string]$path, [byte[]]$bytes, [string[]]$grants) {
  # Written once, under a temporary name, with its final owner and ACL; then renamed.
  $tmp = "$path.tmp"
  if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
  $s = New-Object IO.FileStream($tmp, [IO.FileMode]::CreateNew, [Security.AccessControl.FileSystemRights]::Write,
    [IO.FileShare]::None, 4096, [IO.FileOptions]::None, (New-Security $false $grants))
  try { $s.Write($bytes, 0, $bytes.Length) } finally { $s.Dispose() }
  [IO.File]::Move($tmp, $path)
}

function Assert-Exact([string]$path, [string[]]$grants) {
  # The object's owner is Administrators and its DACL, protected, holds exactly these grants.
  $sidType = [Security.Principal.SecurityIdentifier]
  $acl = Get-Acl -LiteralPath $path
  $have = @($acl.GetAccessRules($true, $true, $sidType) | ForEach-Object {
    "$($_.AccessControlType):$($_.IdentityReference.Value)=$([int64]$_.FileSystemRights)" }) | Sort-Object -Unique
  $want = @($grants | ForEach-Object { $sid, $r = $_ -split '=', 2
    "Allow:$sid=$([int64][Security.AccessControl.FileSystemRights]$r)" }) | Sort-Object -Unique
  if ($acl.GetOwner($sidType).Value -ne $BA -or -not $acl.AreAccessRulesProtected -or (Compare-Object $have $want)) {
    throw "$path does not carry the expected owner and ACL: $($have -join ', ')"
  }
}

function Test-TaskSddl([string]$sddl, [string]$agentSid) {
  # Allowed: SYSTEM and Administrators anything; the owner's account reading and starting only.
  $read = 0x80000000 -bor 0x20000000 -bor 0x120089 -bor 0x1200A0
  $sd = New-Object Security.AccessControl.RawSecurityDescriptor($sddl)
  if (-not $sd.DiscretionaryAcl) { return 'no DACL' }
  $agentCan = $false
  foreach ($ace in $sd.DiscretionaryAcl) {
    if ($ace -isnot [Security.AccessControl.CommonAce]) { return "unexpected ACE type $($ace.AceType)" }
    if ($ace.AceQualifier -ne 'AccessAllowed') { continue }
    $sid = $ace.SecurityIdentifier.Value
    $mask = [int64]$ace.AccessMask -band 0xFFFFFFFFL
    if ($sid -eq $agentSid -and -not ($mask -band -bnot [int64]$read -band 0xFFFFFFFFL)) { $agentCan = $true; continue }
    if ($sid -notin $SY, $BA) { return "grants $sid mask 0x$('{0:x}' -f $mask)" }
  }
  if (-not $agentCan) { return "does not let $agentSid start the task" }
  return $null
}

function Get-Pinned([hashtable]$pin, [string]$dest) {
  # Download into memory, refuse unless the bytes match the pin, unpack into a fresh directory.
  $b = (New-Object Net.WebClient).DownloadData($pin.Url)
  $h = -join ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') })
  if ($h -ne $pin.Sha256) { throw "$($pin.Url) has SHA-256 $h, not the pinned $($pin.Sha256)" }
  if (Test-Path -LiteralPath $dest) { throw "$dest already exists" }
  Add-Type -AssemblyName System.IO.Compression
  $zip = New-Object IO.Compression.ZipArchive((New-Object IO.MemoryStream(, $b)))
  try {
    $root = [IO.Path]::GetFullPath($dest) + '\'
    foreach ($e in $zip.Entries) {
      $out = [IO.Path]::GetFullPath((Join-Path $dest $e.FullName))
      if (-not $out.StartsWith($root, [StringComparison]::OrdinalIgnoreCase)) { throw "zip entry $($e.FullName) leaves $dest" }
      if ($e.FullName.EndsWith('/')) { [void][IO.Directory]::CreateDirectory($out); continue }
      [void][IO.Directory]::CreateDirectory((Split-Path $out))
      $r = $e.Open(); $w = [IO.File]::Create($out)
      try { $r.CopyTo($w) } finally { $w.Dispose(); $r.Dispose() }
    }
  } finally { $zip.Dispose() }
}

function Invoke-Git([string]$git, [string[]]$gitArgs) {
  # Pinned Git, with no system, global or environment configuration.
  foreach ($k in @([Environment]::GetEnvironmentVariables().Keys)) { if ($k -like 'GIT_*') { Remove-Item "env:$k" } }
  $env:GIT_CONFIG_NOSYSTEM = '1'; $env:GIT_CONFIG_GLOBAL = 'NUL'; $env:GIT_TERMINAL_PROMPT = '0'
  $out = & $git @gitArgs
  if ($LASTEXITCODE) { throw "git $($gitArgs -join ' ') failed with exit code $LASTEXITCODE" }
  $out
}

function Get-Issuer([string]$git, [string]$sha, [string]$source, [string]$dest) {
  # A fresh checkout of exactly $sha; Git checks every object against it.
  if (Test-Path -LiteralPath $dest) { throw "$dest already exists" }
  $safe = "safe.directory=$($dest -replace '\\', '/')"
  Invoke-Git $git @('init', '-q', $dest) | Out-Null
  Invoke-Git $git @('-c', $safe, '-C', $dest, 'fetch', '-q', '--depth', '1', '--no-tags', $source, $sha) | Out-Null
  Invoke-Git $git @('-c', $safe, '-C', $dest, '-c', 'advice.detachedHead=false', '-c', 'core.autocrlf=false', 'checkout', '-q', $sha) | Out-Null
  Invoke-Git $git @('-c', $safe, '-C', $dest, 'fsck', '--full', '--strict', '--no-dangling') | Out-Null
  $head = Invoke-Git $git @('-c', $safe, '-C', $dest, 'rev-parse', 'HEAD')
  if ($head -ne $sha) { throw "$dest checked out $head, not $sha" }
}

function Stop-Issuer($sched, [string]$root) {
  try { $t = $sched.GetFolder("\$Folder").GetTask($TaskName); $t.Stop(0) } catch { }
  Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase) } |
    Invoke-CimMethod -MethodName Terminate | Out-Null
}

# ---------------------------------------------------------------------------------------------
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw 'run this elevated, through the owner command'
}
if (-not $Remove -and -not $IssuerSha) { throw '-IssuerSha is required' }
$System = [Environment]::GetFolderPath('System')
$env:PSModulePath = "$System\WindowsPowerShell\v1.0\Modules"
$env:Path = "$System;$([Environment]::GetFolderPath('Windows'))"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root     = Join-Path ([Environment]::GetFolderPath('ProgramFiles')) 'skills-clearance'
$Secret   = "$Root\secret"
$Receipts = "$Root\receipts"
$SidFile  = "$Root\account.sid"
$Me       = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$Machine  = [Environment]::MachineName
$HideKey  = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
$sched = New-Object -ComObject Schedule.Service
$sched.Connect()

# The account this setup created, if any; an account of that name it did not create is refused.
$existing = Get-LocalUser -Name $Svc -ErrorAction SilentlyContinue
$recorded = if (Test-Path -LiteralPath $SidFile) { Assert-AdminOnly $Root; Assert-AdminOnly $SidFile; (Get-Content -LiteralPath $SidFile -Raw).Trim() }
if ($existing -and $existing.SID.Value -ne $recorded) { throw "a local account named $Svc exists that this setup did not create; nothing was changed" }

if ($Remove) {
  Stop-Issuer $sched $Root
  try { $sched.GetFolder("\$Folder").DeleteTask($TaskName, 0) } catch { }
  try { $sched.GetFolder('\').DeleteFolder($Folder, 0) } catch { }
  if ($existing) {
    Get-CimInstance Win32_UserProfile | Where-Object SID -eq $existing.SID.Value | Remove-CimInstance
    Remove-LocalUser -SID $existing.SID
  }
  Remove-ItemProperty -Path $HideKey -Name $Svc -ErrorAction SilentlyContinue
  if (Test-Path -LiteralPath $Root) { Remove-Item -LiteralPath $Root -Recurse -Force }
  "Removed the task, the account and its profile, and $Root with the App key."
  'Now delete the App on GitHub: Settings > Developer settings > GitHub Apps > the App > Advanced > Delete GitHub App.'
  return
}

# 1. Program Files and the setup root (the account's SID file lives there).
Assert-AdminOnly ([Environment]::GetFolderPath('ProgramFiles'))
Stop-Issuer $sched $Root
Set-Protected $Root "$SY=FullControl", "$BA=FullControl", "$BU=ReadAndExecute"
Assert-AdminOnly $Root

# 2. The issuer account.
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 24
$rng.GetBytes($bytes)
$plain = [Convert]::ToBase64String($bytes) + 'aA1!'
$sec = New-Object Security.SecureString
foreach ($c in $plain.ToCharArray()) { $sec.AppendChar($c) }
if ($existing) { Set-LocalUser -SID $existing.SID -Password $sec }
else {
  $existing = New-LocalUser -Name $Svc -Password $sec -PasswordNeverExpires -UserMayNotChangePassword `
    -Description 'Merge-clearance issuer; the only account that reads the GitHub App key'
}
$SvcSid = $existing.SID.Value
if (Test-Path -LiteralPath $SidFile) { Remove-Item -LiteralPath $SidFile -Force }
Write-Secret $SidFile ([Text.Encoding]::ASCII.GetBytes($SvcSid)) "$SY=FullControl", "$BA=FullControl", "$BU=Read"
if (-not (Test-Path $HideKey)) { New-Item -Path $HideKey -Force | Out-Null }
Set-ItemProperty -Path $HideKey -Name $Svc -Value 0 -Type DWord

# 3. Earlier tools and issuer copies are discarded; the account may read and run the new ones.
Set-Protected $Root "$SY=FullControl", "$BA=FullControl", "$BU=ReadAndExecute", "$SvcSid=ReadAndExecute"
Assert-AdminOnly $Root
foreach ($d in 'tools', 'issuer') { if (Test-Path -LiteralPath "$Root\$d") { Remove-Item -LiteralPath "$Root\$d" -Recurse -Force } }
[void](New-Item -ItemType Directory -Path "$Root\tools", "$Root\issuer")

# Pinned tools and the issuer at the reviewed commit.
Get-Pinned $Pins.Python "$Root\tools\python"
Get-Pinned $Pins.Git "$Root\tools\git"
$Py  = "$Root\tools\python\python.exe"
$Git = "$Root\tools\git\cmd\git.exe"
$Dir = "$Root\issuer\$IssuerSha"
Get-Issuer $Git $IssuerSha $Source $Dir

# 4. Key and receipt directories.
$SecretGrants = "$SY=FullControl", "$BA=FullControl", "$SvcSid=Read"
Set-Protected $Secret $SecretGrants
Set-Protected $Receipts "$SY=FullControl", "$BA=FullControl", "$SvcSid=Modify", "$BU=ReadAndExecute"
Assert-Exact $Secret $SecretGrants
$Pem = "$Secret\app.pem"
$Config = "$Secret\app.json"

# 5. The App key, from the manifest code straight into secret\. app.json is written last, so its
#    presence marks a finished enrollment; leftovers of an interrupted one are discarded.
if (-not (Test-Path -LiteralPath $Config)) {
  Get-ChildItem -LiteralPath $Secret -Force | Remove-Item -Force
  "Open $Dir\scripts\clearance-app.html in your browser, press Continue, then Create GitHub App."
  'GitHub then shows the lab repository with ?code=... in the address bar. (If an earlier run was'
  'interrupted after you created an App, delete that App on GitHub first.)'
  $codeSec = Read-Host 'Paste the code' -AsSecureString
  $code = [Runtime.InteropServices.Marshal]::PtrToStringBSTR([Runtime.InteropServices.Marshal]::SecureStringToBSTR($codeSec))
  if ($code -notmatch '^[0-9A-Za-z_-]+$') { throw 'that is not a manifest code' }
  $r = Invoke-RestMethod -Method Post -Uri "https://api.github.com/app-manifests/$code/conversions" `
    -Headers @{ Accept = 'application/vnd.github+json'; 'X-GitHub-Api-Version' = '2022-11-28' }
  Remove-Variable code, codeSec
  Write-Secret $Pem ([Text.Encoding]::ASCII.GetBytes($r.pem)) $SecretGrants
  Write-Secret $Config ([Text.Encoding]::UTF8.GetBytes((@{ app_id = $r.id; slug = $r.slug; key = $Pem } | ConvertTo-Json))) $SecretGrants
  "Created App $($r.slug) (id $($r.id)) owned by $($r.owner.login); permissions $($r.permissions | ConvertTo-Json -Compress); events [$($r.events -join ', ')]"
  "Now open https://github.com/apps/$($r.slug)/installations/new, choose 'Only select repositories', pick $($Repo.Split('/')[1]), and Install."
  Remove-Variable r
  [void](Read-Host 'Press Enter once it is installed')
}
foreach ($f in $Pem, $Config) { Assert-Exact $f $SecretGrants }

# 6. The task: the issuer as that account, with a PATH of System32 only.
$issuer = "`"$Py`" -I -S `"$Dir\scripts\clearance.py`" --git `"$Git`" issue --repo $Repo --all --issuer app --app-config `"$Config`" --receipts `"$Receipts`""
$def = $sched.NewTask(0)
$def.Settings.ExecutionTimeLimit = 'PT30M'
$def.Settings.MultipleInstances = 2   # ignore a new start while one runs
$def.Settings.DisallowStartIfOnBatteries = $false
$def.Settings.StopIfGoingOnBatteries = $false
$def.Principal.RunLevel = 0           # least privilege
$action = $def.Actions.Create(0)
$action.Path = "$System\cmd.exe"
$action.Arguments = "/d /s /c `"set `"PATH=$System`" && $issuer > `"$Receipts\last-run.log`" 2>&1`""
$action.WorkingDirectory = $Receipts
$TaskSddl = "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;GRGX;;;$Me)"
try { $folderObj = $sched.GetFolder("\$Folder") } catch { $folderObj = $sched.GetFolder('\').CreateFolder($Folder, $TaskSddl) }
$folderObj.SetSecurityDescriptor($TaskSddl, 0)
[void]$folderObj.RegisterTaskDefinition($TaskName, $def, 6, "$Machine\$Svc", $plain, 1, $TaskSddl)
Remove-Variable plain, sec, bytes
$task = $folderObj.GetTask($TaskName)
foreach ($o in $folderObj, $task) {
  $bad = Test-TaskSddl $o.GetSecurityDescriptor(4) $Me
  if ($bad) { throw "the task's security descriptor $bad; nothing was run" }
}

# 7. One run, checked.
$start = Get-Date
[void]$task.Run($null)
$deadline = $start.AddMinutes(10)
do { Start-Sleep 3; $task = $folderObj.GetTask($TaskName) } while ($task.State -eq 4 -and (Get-Date) -lt $deadline)
$readback = "$Receipts\app-readback.json"
$ok = $task.LastTaskResult -eq 0 -and (Test-Path $readback) -and (Get-Item $readback).LastWriteTime -ge $start -and
  -not (Get-Content $readback -Raw | ConvertFrom-Json).problems
''
"Issuer $IssuerSha for $Repo; task \$Folder\$TaskName, startable by your account; last result $($task.LastTaskResult)"
"Receipts and log: $Receipts"
if (Test-Path "$Receipts\last-run.log") { Get-Content -Tail 5 "$Receipts\last-run.log" }
if ($ok) { 'SETUP OK' } else { throw 'SETUP INCOMPLETE: the first run did not finish cleanly with a clean App scope readback (see the log above)' }

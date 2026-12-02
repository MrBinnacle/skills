<#
Sets up the merge-clearance issuer (scripts/clearance.py) on one Windows host, under its own
account, for one repository. MRB-309; first used on the disposable lab repository.

No file on disk is run. The owner pastes a command (New-OwnerCommand) into an ordinary 64-bit
PowerShell window. It starts System32 Windows PowerShell elevated with -NoProfile; the loader
resets the module path before anything else, downloads this file from GitHub at the reviewed
commit into memory, refuses it unless its SHA-256 is the reviewed one, and runs those bytes.

The elevated part does only what needs an administrator, with OS components only:
  - records what it creates under HKLM\SOFTWARE\skills-clearance (a nonce, the account SID,
    the directory and the task folder), and refuses an account, directory or task folder of
    the same name that it did not create;
  - creates the local account skills-clearance (through ADSI, so no password reaches a cmdlet);
  - creates, owned by Administrators with protected ACLs, secret\ (the account reads),
    run\ and receipts\ (the account writes) under Program Files\skills-clearance;
  - asks for the code GitHub shows after creating the App from clearance-app.html, redeems it
    with .NET (no cmdlet sees it), refuses an App with other permissions, and writes the key;
  - registers \skills-clearance\issue as that account, with an exact owner and DACL read back
    (SYSTEM and Administrators full; the owner's account read and start); runs it once.

The task runs the same loader as the issuer account (-Service): it unpacks hash-pinned Python
(embeddable) and MinGit into run\, fetches the issuer at the reviewed commit with that Git,
and runs clearance.py. Only that account and administrators can write run\, so nothing the
ordinary account can change is executed by the account that reads the key.

Tear down: the -Remove owner command, then delete the App on GitHub.

Limits: the owner's account is a UAC split-token administrator, and UAC is not a security
boundary; a process running as that account can hijack an elevation and read the key. A
repository administrator can still change the repository's rules.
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
$RegPath  = 'SOFTWARE\skills-clearance'
$SY = 'S-1-5-18'; $BA = 'S-1-5-32-544'; $BU = 'S-1-5-32-545'

function New-Loader([string]$Sha, [string]$Hash, [switch]$Remove, [switch]$Service) {
  # PowerShell source that runs the reviewed installer bytes and nothing else.
  if ($Sha -notmatch '^[0-9a-f]{40}$' -or $Hash -notmatch '^[0-9a-f]{64}$') { throw 'a commit is 40 hex digits and a SHA-256 is 64' }
  $mode = if ($Remove) { ' -Remove' } elseif ($Service) { ' -Service' } else { '' }
  $close = if ($Service) { '' } else { " finally { [void](Read-Host 'Press Enter to close') }" }
  @"
`$env:PSModulePath = [Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\Modules'
try {
  `$ErrorActionPreference = 'Stop'
  if (@([Environment]::GetEnvironmentVariables().Keys) -match '^(COR_|COMPLUS_|DOTNET_)') { throw 'refusing: a .NET runtime variable is set' }
  [Net.ServicePointManager]::SecurityProtocol = 'Tls12'
  `$b = (New-Object Net.WebClient).DownloadData('$Raw/$Sha/scripts/clearance-setup.ps1')
  `$h = -join ([Security.Cryptography.SHA256]::Create().ComputeHash(`$b) | ForEach-Object { `$_.ToString('x2') })
  if (`$h -ne '$Hash') { throw "refusing: the installer's SHA-256 is `$h, not the reviewed one" }
  & ([scriptblock]::Create([Text.Encoding]::UTF8.GetString(`$b))) -IssuerSha '$Sha' -InstallerSha256 '$Hash'$mode
} catch { [Console]::Error.WriteLine(`$_.Exception.Message); exit 1 }$close
"@
}

function New-OwnerCommand([string]$Sha, [string]$Hash, [switch]$Remove) {
  # The one line the owner pastes into an ordinary 64-bit PowerShell window.
  $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes((New-Loader $Sha $Hash -Remove:$Remove)))
  "if (-not [Environment]::Is64BitProcess) { 'Use 64-bit Windows PowerShell' } else { Start-Process ([Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\powershell.exe') -Verb RunAs -ArgumentList '-NoProfile -EncodedCommand $enc' }"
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
  # Owner, protection and every ACE with its rights and flags, as one comparable string.
  $sidType = [Security.Principal.SecurityIdentifier]
  $aces = @($sec.GetAccessRules($true, $true, $sidType) | ForEach-Object {
    '{0}:{1}={2:x}/{3}/{4}/{5}' -f $_.AccessControlType, $_.IdentityReference.Value, [int64]$_.FileSystemRights,
      [int]$_.InheritanceFlags, [int]$_.PropagationFlags, $_.IsInherited })
  "owner=$($sec.GetOwner($sidType).Value);protected=$($sec.AreAccessRulesProtected);" + ($aces -join ';')
}

function Assert-Sd([string]$path, $want) {
  $item = Get-Item -LiteralPath $path -Force
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "$path is a reparse point" }
  $have = Get-SdForm (Get-Acl -LiteralPath $path)
  if ($have -ne (Get-SdForm $want)) { throw "$path does not carry the expected owner and ACL: $have" }
}

function Set-Dir([string]$path, $sec) {
  # Created with its final descriptor in one call, or (only when this setup created it) reset.
  if (Test-Path -LiteralPath $path) {
    if ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "$path is a reparse point" }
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

function Test-TaskSd([string]$sddl, [string]$agentSid) {
  # $null when the descriptor is exactly: owner SYSTEM or Administrators; protected DACL;
  # SYSTEM and Administrators full; the agent read and execute (generic or mapped form).
  $sd = New-Object Security.AccessControl.RawSecurityDescriptor($sddl)
  if (-not $sd.Owner -or $sd.Owner.Value -notin $SY, $BA) { return "owner is $($sd.Owner)" }
  if (-not $sd.DiscretionaryAcl) { return 'no DACL' }
  if (-not ($sd.ControlFlags -band [Security.AccessControl.ControlFlags]::DiscretionaryAclProtected)) { return 'DACL is not protected' }
  $want = @{ $SY = @(0x1F01FF, 0x10000000); $BA = @(0x1F01FF, 0x10000000); $agentSid = @(0x1200A9L, 0xA0000000L) }
  $seen = @{}
  foreach ($ace in $sd.DiscretionaryAcl) {
    if ($ace -isnot [Security.AccessControl.CommonAce] -or $ace.AceQualifier -ne 'AccessAllowed') { return "unexpected ACE $($ace.AceType)" }
    if ($ace.AceFlags -ne 'None') { return "ACE flags $($ace.AceFlags)" }
    $sid = $ace.SecurityIdentifier.Value
    $mask = [int64]$ace.AccessMask -band 0xFFFFFFFFL
    if (-not $want.ContainsKey($sid) -or $mask -notin $want[$sid] -or $seen[$sid]) { return "unexpected grant to $sid, mask 0x$('{0:x}' -f $mask)" }
    $seen[$sid] = $true
  }
  if ($seen.Count -ne 3) { return "missing grants; has $(@($seen.Keys) -join ', ')" }
  return $null
}

function Invoke-Exe([string]$exe, [string]$arguments, [string]$log) {
  # Runs with an allowlisted environment: no user Git, Python or PATH settings reach it.
  $p = New-Object Diagnostics.ProcessStartInfo($exe, $arguments)
  $p.UseShellExecute = $false; $p.RedirectStandardOutput = $true; $p.RedirectStandardError = $true
  $p.WorkingDirectory = Split-Path $exe
  $system = [Environment]::GetFolderPath('System')
  $p.EnvironmentVariables.Clear()
  $tmp = [IO.Path]::GetTempPath()
  foreach ($kv in @{ SystemRoot = [Environment]::GetFolderPath('Windows'); PATH = $system; TEMP = $tmp; TMP = $tmp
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

function Get-Pinned([hashtable]$pin, [string]$parent) {
  # A complete copy of the pinned archive under $parent: downloaded into memory, refused unless
  # it matches the pin, unpacked into a temporary directory and renamed into place.
  $dest = Join-Path $parent $pin.Dir
  if (Test-Path -LiteralPath $dest) { return $dest }
  $b = (New-Object Net.WebClient).DownloadData($pin.Url)
  $h = -join ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') })
  if ($h -ne $pin.Sha256) { throw "$($pin.Url) has SHA-256 $h, not the pinned $($pin.Sha256)" }
  $tmp = "$dest.partial"
  if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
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

function Get-Issuer([string]$git, [string]$sha, [string]$source, [string]$parent) {
  # A complete checkout of exactly $sha, Git checking every object against it, renamed into place.
  $dest = Join-Path $parent $sha
  if (Test-Path -LiteralPath $dest) { return $dest }
  $tmp = "$dest.partial"
  if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
  $q = "`"$tmp`""
  $c = "-c safe.directory=* -c core.autocrlf=false -c core.attributesFile=NUL -c advice.detachedHead=false -C $q"
  foreach ($a in "init -q $q", "$c fetch -q --depth 1 --no-tags $source $sha", "$c checkout -q $sha",
                 "$c fsck --full --strict --no-dangling", "$c rev-parse HEAD") {
    $r = Invoke-Exe $git $a
    if ($r.Code) { throw "git $a failed ($($r.Code)): $($r.Err)" }
  }
  if ($r.Out.Trim() -ne $sha) { throw "checked out $($r.Out.Trim()), not $sha" }
  [IO.Directory]::Move($tmp, $dest)
  $dest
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

if ($Service) {
  # As the issuer account, from the task.
  $started = (Get-Date).ToUniversalTime().ToString('o')
  $log = "$Receipts\last-run.log"
  [IO.File]::WriteAllText($log, "run $started, issuer $IssuerSha`r`n")
  $py  = Get-Pinned $Pins.Python $RunDir
  $git = Get-Pinned $Pins.Git $RunDir
  [void][IO.Directory]::CreateDirectory("$RunDir\issuer")
  $dir = Get-Issuer "$git\cmd\git.exe" $IssuerSha $Source "$RunDir\issuer"
  $r = Invoke-Exe "$py\python.exe" "-I -S `"$dir\scripts\clearance.py`" --git `"$git\cmd\git.exe`" issue --repo $Repo --all --issuer app --app-config `"$Config`" --receipts `"$Receipts`"" $log
  [IO.File]::WriteAllText($Status, (@{ started = $started; issuer = $IssuerSha; exit = $r.Code } | ConvertTo-Json))
  exit $r.Code
}

if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  throw 'run this elevated, through the owner command'
}
$Me      = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$Machine = [Environment]::MachineName
$HideKey = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
$sched = New-Object -ComObject Schedule.Service
$sched.Connect()
$hklm = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', 'Registry64')
$reg = $hklm.OpenSubKey($RegPath, $true)
function Get-Rec([string]$name) { if ($reg) { $reg.GetValue($name) } }
function Get-Account { try { $u = [ADSI]"WinNT://$Machine/$Svc,user"; [void]$u.Name; $u } catch { $null } }
function Get-TaskFolder { try { $sched.GetFolder("\$Folder") } catch [Runtime.InteropServices.COMException] { if ($_.Exception.HResult -in -2147024894, -2147024893) { $null } else { throw } } }
function Get-Task($f) { if (-not $f) { return $null }; try { $f.GetTask($TaskName) } catch [Runtime.InteropServices.COMException] { if ($_.Exception.HResult -eq -2147024894) { $null } else { throw } } }
function Test-Ours($acct) { $acct -and (Get-Rec 'Nonce') -and ([string]$acct.Description -eq "Merge-clearance issuer $(Get-Rec 'Nonce')") }

function Stop-Issuer {
  # No new start, the running instance stopped, and nothing left running from run\.
  $t = Get-Task (Get-TaskFolder)
  if ($t) {
    $t.Enabled = $false
    $t.Stop(0)
    $deadline = (Get-Date).AddMinutes(2)
    while ($t.GetInstances(0).Count -and (Get-Date) -lt $deadline) { Start-Sleep 1 }
    if ($t.GetInstances(0).Count) { throw 'the issuer task did not stop' }
  }
  foreach ($p in Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith("$RunDir\", [StringComparison]::OrdinalIgnoreCase) }) {
    $r = Invoke-CimMethod -InputObject $p -MethodName Terminate
    if ($r.ReturnValue) { throw "could not stop $($p.ExecutablePath) (pid $($p.ProcessId))" }
  }
}

# What exists, and whether this setup created it.
$acct = Get-Account
if ($acct -and -not (Test-Ours $acct)) { throw "a local account named $Svc exists that this setup did not create; nothing was changed" }
if ((Get-TaskFolder) -and (Get-Rec 'Folder') -ne 1) { throw "a task folder \$Folder exists that this setup did not create; nothing was changed" }
if ((Test-Path -LiteralPath $Root) -and (Get-Rec 'Root') -ne 1) { throw "$Root exists but this setup did not create it; nothing was changed" }

if ($Remove) {
  if (-not $reg) { 'This setup has recorded nothing on this machine; nothing was removed.'; return }
  Stop-Issuer
  $f = Get-TaskFolder
  if ($f) { if (Get-Task $f) { $f.DeleteTask($TaskName, 0) }; $sched.GetFolder('\').DeleteFolder($Folder, 0) }
  if ($acct) {
    $sid = (New-Object Security.Principal.SecurityIdentifier($acct.objectSid.Value, 0)).Value
    Get-CimInstance Win32_UserProfile | Where-Object SID -eq $sid | Remove-CimInstance
    ([ADSI]"WinNT://$Machine").Delete('user', $Svc)
  }
  Remove-ItemProperty -Path $HideKey -Name $Svc -ErrorAction SilentlyContinue
  if (Test-Path -LiteralPath $Root) { Remove-Item -LiteralPath $Root -Recurse -Force }
  $reg.Dispose(); $hklm.DeleteSubKeyTree($RegPath)
  if ((Get-TaskFolder) -or (Get-Account) -or (Test-Path -LiteralPath $Root)) { throw 'removal is incomplete; run it again' }
  'Removed the task, the account and its profile, and the directory with the App key.'
  'Now delete the App on GitHub: Settings > Developer settings > GitHub Apps > the App > Advanced > Delete GitHub App.'
  return
}

# 1. The provenance record, before anything it records is created.
if (-not $reg) {
  $rs = New-Object Security.AccessControl.RegistrySecurity
  $rs.SetAccessRuleProtection($true, $false)
  $rs.SetOwner((New-Object Security.Principal.SecurityIdentifier($BA)))
  foreach ($sid in $SY, $BA) {
    $rs.AddAccessRule((New-Object Security.AccessControl.RegistryAccessRule((New-Object Security.Principal.SecurityIdentifier($sid)),
      'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow')))
  }
  $reg = $hklm.CreateSubKey($RegPath, [Microsoft.Win32.RegistryKeyPermissionCheck]::ReadWriteSubTree, $rs)
}
if (-not (Get-Rec 'Nonce')) { $reg.SetValue('Nonce', [guid]::NewGuid().ToString('N')) }

# 2. The issuer account, identified by the recorded nonce in its description.
$rng = [Security.Cryptography.RandomNumberGenerator]::Create()
$bytes = New-Object byte[] 24
$rng.GetBytes($bytes)
$plain = [Convert]::ToBase64String($bytes) + 'aA1!'
if (-not $acct) {
  $acct = ([ADSI]"WinNT://$Machine").Create('user', $Svc)
  $acct.SetPassword($plain)
  $acct.Put('Description', "Merge-clearance issuer $(Get-Rec 'Nonce')")
  $acct.Put('UserFlags', 0x10000 -bor 0x40 -bor 0x200)   # password never expires, cannot change, normal account
  $acct.SetInfo()
} else { $acct.SetPassword($plain); $acct.SetInfo() }
$SvcSid = (New-Object Security.Principal.SecurityIdentifier($acct.objectSid.Value, 0)).Value
$reg.SetValue('AccountSid', $SvcSid)
if (-not (Test-Path $HideKey)) { New-Item -Path $HideKey -Force | Out-Null }
Set-ItemProperty -Path $HideKey -Name $Svc -Value 0 -Type DWord

# 3. Directories, each owned by Administrators with a protected ACL, checked exactly.
Stop-Issuer
$reg.SetValue('Root', 1, 'DWord')
Set-Dir $Root (New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$BU=ReadAndExecute")
$SecretSd = New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Read"
$FileSd   = New-Security $false $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Read"
Set-Dir $Secret $SecretSd
Set-Dir $RunDir (New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Modify", "$BU=ReadAndExecute")
Set-Dir $Receipts (New-Security $true $BA "$SY=FullControl", "$BA=FullControl", "$SvcSid=Modify", "$BU=ReadAndExecute")

# 4. The App key. app.json is written last, so it marks a finished enrollment; leftovers of an
#    interrupted one are discarded.
if (-not (Test-Path -LiteralPath $Config)) {
  foreach ($f in [IO.Directory]::GetFiles($Secret)) { [IO.File]::Delete($f) }
  'Open scripts\clearance-app.html (from the repository) in your browser, press Continue, then'
  'Create GitHub App. GitHub then shows the lab repository with ?code=... in the address bar.'
  '(If an earlier run stopped after you created an App, delete that App on GitHub first.)'
  $codeSec = Read-Host 'Paste the code' -AsSecureString
  $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($codeSec)
  try { $code = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
  if ($code -notmatch '^[0-9A-Za-z_-]{1,100}$') { throw 'that is not a manifest code' }
  $req = [Net.HttpWebRequest]::Create("https://api.github.com/app-manifests/$code/conversions")
  Remove-Variable code
  $req.Method = 'POST'; $req.Accept = 'application/vnd.github+json'; $req.UserAgent = 'skills-clearance-setup'; $req.ContentLength = 0
  try { $resp = $req.GetResponse() } catch { throw 'GitHub refused the code (it is single-use and expires after an hour)' }
  $reader = New-Object IO.StreamReader($resp.GetResponseStream())
  Add-Type -AssemblyName System.Web.Extensions
  $app = (New-Object Web.Script.Serialization.JavaScriptSerializer).DeserializeObject($reader.ReadToEnd())
  $reader.Dispose(); $resp.Dispose()
  $perms = (@($app['permissions'].Keys | Sort-Object | ForEach-Object { "$_=$($app['permissions'][$_])" })) -join ','
  if ($perms -ne 'metadata=read,pull_requests=read,statuses=write' -or @($app['events']).Count -or $app['owner']['login'] -ne $Repo.Split('/')[0]) {
    throw "App $($app['slug']) has permissions [$perms], events [$(@($app['events']) -join ',')], owner $($app['owner']['login']); not stored. Delete it on GitHub."
  }
  Write-Secret "$Secret\app.pem" ([Text.Encoding]::ASCII.GetBytes($app['pem'])) $FileSd
  Write-Secret $Config ([Text.Encoding]::UTF8.GetBytes((@{ app_id = $app['id']; slug = $app['slug']; key = "$Secret\app.pem" } | ConvertTo-Json))) $FileSd
  "Created App $($app['slug']) (id $($app['id'])) with $perms and no events."
  "Now open https://github.com/apps/$($app['slug'])/installations/new, choose 'Only select repositories', pick $($Repo.Split('/')[1]), and Install."
  Remove-Variable app
  [void](Read-Host 'Press Enter once it is installed')
}
foreach ($f in [IO.Directory]::GetFiles($Secret)) { Assert-Sd $f $FileSd }

# 5. The task: the service loader as the issuer account, least privilege.
$TaskSddl = "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$Me)"
$reg.SetValue('Folder', 1, 'DWord')
$f = Get-TaskFolder
if (-not $f) { $f = $sched.GetFolder('\').CreateFolder($Folder, $TaskSddl) }
$f.SetSecurityDescriptor($TaskSddl, 0)
$def = $sched.NewTask(0)
$def.Settings.ExecutionTimeLimit = 'PT30M'
$def.Settings.MultipleInstances = 2   # ignore a new start while one runs
$def.Settings.DisallowStartIfOnBatteries = $false
$def.Settings.StopIfGoingOnBatteries = $false
$def.Principal.RunLevel = 0
$action = $def.Actions.Create(0)
$action.Path = "$System\WindowsPowerShell\v1.0\powershell.exe"
$action.Arguments = '-NoProfile -NonInteractive -EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes((New-Loader $IssuerSha $InstallerSha256 -Service)))
$action.WorkingDirectory = $System
# 0x16: create or update, and do not add an entry for the run-as account.
[void]$f.RegisterTaskDefinition($TaskName, $def, 0x16, "$Machine\$Svc", $plain, 1, $TaskSddl)
Remove-Variable plain, bytes
$task = Get-Task $f
foreach ($o in $f, $task) {
  $bad = Test-TaskSd $o.GetSecurityDescriptor(5) $Me
  if ($bad) { $task.Enabled = $false; throw "the task's security descriptor: $bad; the task is disabled and was not run" }
}

# 6. One run, observed to its end.
$start = Get-Date
[void]$task.Run($null)
$deadline = $start.AddMinutes(35)
while ((Get-Date) -lt $deadline -and ($task.GetInstances(0).Count -or $task.LastRunTime -lt $start.AddSeconds(-1))) { Start-Sleep 3 }
if ($task.GetInstances(0).Count) { throw 'the first run did not finish within 35 minutes; see the log' }
$readback = "$Receipts\app-readback.json"
$st = if (Test-Path $Status) { Get-Content $Status -Raw | ConvertFrom-Json }
''
"Task \$Folder\$TaskName (issuer $IssuerSha, $Repo): result $($task.LastTaskResult); startable by your account."
"Receipts and log: $Receipts"
if (Test-Path "$Receipts\last-run.log") { Get-Content -Tail 8 "$Receipts\last-run.log" }
$fresh = $st -and [datetime]$st.started -ge $start.ToUniversalTime().AddSeconds(-5) -and (Test-Path $readback) -and (Get-Item $readback).LastWriteTime -ge $start.AddSeconds(-5)
if (-not $fresh) { throw 'SETUP INCOMPLETE: the first run did not reach the App scope readback' }
if ((Get-Content $readback -Raw | ConvertFrom-Json).problems) { throw 'SETUP INCOMPLETE: the App scope readback found problems (above)' }
if ($st.exit -eq 2) { throw 'SETUP INCOMPLETE: the issuer failed on a pull request (exit 2; see the log)' }
"SETUP OK: the App reads back as scoped; issuer exit $($st.exit) (0 all cleared, 1 some refused, 3 some moved)."

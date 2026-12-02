#Requires -RunAsAdministrator
<#
Sets up the merge-clearance issuer (scripts/clearance.py) on one Windows host, under its own
account, for one repository. MRB-309; first used on the disposable lab repository.

The owner runs this once, elevated, from a checkout the bootstrap below placed under
Program Files, where ordinary processes cannot write. It:
  1. checks that it runs from a clean checkout of -IssuerSha in that location, and that Git,
     OpenSSL and Python are in locations only administrators can change;
  2. creates the local account skills-clearance; a random password registers the task and
     is then dropped;
  3. creates secret\ (readable only by that account, SYSTEM and administrators) and
     receipts\ (written by that account, readable by everyone);
  4. if there is no App key yet: asks for the code GitHub shows after creating the App from
     clearance-app.html, redeems it straight into secret\, and waits while the owner
     installs the App on the repository only;
  5. registers \skills-clearance\issue, which runs the issuer as that account. The ordinary
     account may start it and read it, not change it. It then runs the task once.

Bootstrap (elevated Windows PowerShell; replace <sha> with the reviewed 40-hex commit):

  $sha='<sha>'; $env:GIT_CONFIG_NOSYSTEM='1'; $env:GIT_CONFIG_GLOBAL='NUL'
  $env:PSModulePath="$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"
  $g="$env:ProgramFiles\Git\cmd\git.exe"; $d="$env:ProgramFiles\skills-clearance\issuer\$sha"
  & $g init -q $d; & $g -C $d fetch -q --depth 1 https://github.com/MrBinnacle/skills.git $sha
  & $g -C $d -c advice.detachedHead=false checkout -q FETCH_HEAD
  & "$PSHOME\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$d\scripts\clearance-setup.ps1" -IssuerSha $sha

Git checks the fetched commit against its hash, so the bytes that run are the reviewed bytes.

Re-pin to another commit: run the bootstrap with the new sha (keeps the key).
Tear down: same script with -Remove (deletes the task, the account, its profile and the
directory with the key); then delete the App on GitHub.

Limits: the ordinary account is a UAC split-token administrator, and UAC is not a security
boundary; a process running as that account that obtains elevation can read the key. A
repository administrator can still change the repository's rules.
#>
param(
  [ValidatePattern('^[0-9a-f]{40}$')][string]$IssuerSha,
  [ValidatePattern('^[\w.-]+/[\w.-]+$')][string]$Repo = 'MrBinnacle/skills-clearance-lab',
  [string]$Agent = $env:USERNAME,
  [switch]$Remove
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3
# Load modules and Git config only from locations administrators own.
$env:PSModulePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"
$env:GIT_CONFIG_NOSYSTEM = '1'; $env:GIT_CONFIG_GLOBAL = 'NUL'; $env:GIT_TERMINAL_PROMPT = '0'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Svc      = 'skills-clearance'
$Root     = Join-Path $env:ProgramFiles 'skills-clearance'
$Dir      = Join-Path $Root "issuer\$IssuerSha"
$Secret   = Join-Path $Root 'secret'
$Receipts = Join-Path $Root 'receipts'
$Git      = Join-Path $env:ProgramFiles 'Git\cmd\git.exe'
$OpenSSL  = Join-Path $env:ProgramFiles 'Git\usr\bin\openssl.exe'
$Py       = 'C:\Python313\python.exe'
$Folder   = '\skills-clearance'
$TaskName = 'issue'
$HideKey  = 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\SpecialAccounts\UserList'
$Trusted  = 'S-1-5-18', 'S-1-5-32-544', 'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464', 'S-1-3-0'

function Check([string]$what) { if ($LASTEXITCODE) { throw "$what failed with exit code $LASTEXITCODE" } }

function Assert-AdminOnly([string]$path) {
  # Nobody outside SYSTEM, Administrators, TrustedInstaller and CREATOR OWNER may write here.
  $item = Get-Item -LiteralPath $path -Force
  if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "$path is a reparse point" }
  $write = [Security.AccessControl.FileSystemRights]'WriteData, AppendData, WriteExtendedAttributes, WriteAttributes, Delete, ChangePermissions, TakeOwnership'
  $sidType = [Security.Principal.SecurityIdentifier]
  $acl = Get-Acl -LiteralPath $path
  if ($acl.GetOwner($sidType).Value -notin $Trusted) { throw "$path is owned by $($acl.Owner)" }
  foreach ($ace in $acl.GetAccessRules($true, $true, $sidType)) {
    if ($ace.AccessControlType -eq 'Allow' -and $ace.IdentityReference.Value -notin $Trusted -and ($ace.FileSystemRights -band $write)) {
      throw "$path grants write access to $($ace.IdentityReference)"
    }
  }
}

function New-ProtectedDir([string]$path, [string[]]$grants) {
  # Created with its final ACL in one call: nothing can be planted between creation and lock-down.
  $sec = New-Object Security.AccessControl.DirectorySecurity
  $sec.SetAccessRuleProtection($true, $false)
  $sec.SetOwner((New-Object Security.Principal.SecurityIdentifier('S-1-5-32-544')))
  foreach ($g in $grants) {
    $who, $rights = $g -split '=', 2
    $id = if ($who -like 'S-1-*') { New-Object Security.Principal.SecurityIdentifier($who) } else { New-Object Security.Principal.NTAccount($who) }
    $sec.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule($id, $rights, 'ContainerInherit, ObjectInherit', 'None', 'Allow')))
  }
  if (Test-Path -LiteralPath $path) { Set-Acl -LiteralPath $path -AclObject $sec } else { [void][IO.Directory]::CreateDirectory($path, $sec) }
}

if ($Remove) {
  Unregister-ScheduledTask -TaskPath "$Folder\" -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  $u = Get-LocalUser -Name $Svc -ErrorAction SilentlyContinue
  if ($u) {
    Get-CimInstance Win32_UserProfile | Where-Object SID -eq $u.SID.Value | Remove-CimInstance
    Remove-LocalUser -Name $Svc
  }
  Remove-ItemProperty -Path $HideKey -Name $Svc -ErrorAction SilentlyContinue
  if (Test-Path -LiteralPath $Root) { Remove-Item -LiteralPath $Root -Recurse -Force }
  "Removed the task, the account and its profile, and $Root with the App key."
  'Delete the App on GitHub: Settings > Developer settings > GitHub Apps > the App > Advanced > Delete GitHub App.'
  return
}

if (-not $IssuerSha) { throw '-IssuerSha is required' }
# 1. Where the code and tools come from. An owner may rewrite a file's ACL, and installers
#    run under UAC can leave files owned by the user, so administrators take ownership, the
#    bootstrap's checkout loses any ACL entry added since, and Git re-verifies every object.
if ($PSCommandPath -ne (Join-Path $Dir 'scripts\clearance-setup.ps1')) { throw "run this from $Dir (see the bootstrap)" }
$GitRoot = Join-Path $env:ProgramFiles 'Git'
foreach ($t in $GitRoot, (Split-Path $Py), $Root) {
  icacls $t /setowner '*S-1-5-32-544' /T /C /Q | Out-Null; Check "take ownership of $t"
}
icacls (Join-Path $Root 'issuer') /reset /T /C /Q | Out-Null; Check 'reset issuer ACLs'
& $Git -c safe.directory=* -C $Dir fsck --full --strict --no-dangling; Check 'git fsck'
foreach ($p in $Root, (Join-Path $Root 'issuer'), $Dir, (Split-Path $Git), (Split-Path $OpenSSL), (Split-Path $Py), $Git, $OpenSSL, $Py) { Assert-AdminOnly $p }
$head = & $Git -c safe.directory=* -C $Dir rev-parse HEAD; Check 'git rev-parse'
$dirty = & $Git -c safe.directory=* -C $Dir status --porcelain --ignored; Check 'git status'
if ($head -ne $IssuerSha -or $dirty) { throw "$Dir is not a clean checkout of $IssuerSha" }
$identity = & $Py -I -S (Join-Path $Dir 'scripts\clearance.py') identity | ConvertFrom-Json; Check 'identity'

# Run again after a Git or Python update: an update can hand files back to the user.
# 2. The issuer account.
$bytes = New-Object byte[] 32
[Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$sec = ConvertTo-SecureString ([Convert]::ToBase64String($bytes) + 'aA1!') -AsPlainText -Force
if (Get-LocalUser -Name $Svc -ErrorAction SilentlyContinue) { Set-LocalUser -Name $Svc -Password $sec }
else {
  New-LocalUser -Name $Svc -Password $sec -PasswordNeverExpires -UserMayNotChangePassword `
    -Description 'Merge-clearance issuer; the only account that reads the GitHub App key' | Out-Null
}
if (-not (Test-Path $HideKey)) { New-Item -Path $HideKey -Force | Out-Null }
Set-ItemProperty -Path $HideKey -Name $Svc -Value 0 -Type DWord

# 3. Key and receipt directories.
New-ProtectedDir $Secret 'S-1-5-18=FullControl', 'S-1-5-32-544=FullControl', "$env:COMPUTERNAME\$Svc=Read"
New-ProtectedDir $Receipts 'S-1-5-18=FullControl', 'S-1-5-32-544=FullControl', "$env:COMPUTERNAME\$Svc=Modify", 'S-1-5-32-545=ReadAndExecute'
$Config = Join-Path $Secret 'app.json'

# 4. The App key, from the manifest code straight into secret\.
if (-not (Test-Path -LiteralPath $Config)) {
  "Open $Dir\scripts\clearance-app.html in your browser, press Continue, then Create GitHub App."
  'GitHub then shows the lab repository with ?code=... in the address bar.'
  $code = Read-Host 'Paste the code'
  if ($code -notmatch '^[0-9A-Za-z_-]+$') { throw 'that is not a manifest code' }
  $r = Invoke-RestMethod -Method Post -Uri "https://api.github.com/app-manifests/$code/conversions" `
    -Headers @{ Accept = 'application/vnd.github+json'; 'X-GitHub-Api-Version' = '2022-11-28' }
  $pem = Join-Path $Secret 'app.pem'
  [IO.File]::WriteAllText($pem, $r.pem)
  [IO.File]::WriteAllText($Config, (@{ app_id = $r.id; slug = $r.slug; key = $pem } | ConvertTo-Json))
  "Created App $($r.slug) (id $($r.id)) owned by $($r.owner.login); permissions $($r.permissions | ConvertTo-Json -Compress); events [$($r.events -join ', ')]"
  "Now open https://github.com/apps/$($r.slug)/installations/new, choose 'Only select repositories', pick $($Repo.Split('/')[1]), and Install."
  Remove-Variable r
  [void](Read-Host 'Press Enter once it is installed')
}

# 5. The task, which may be started but not changed by the ordinary account.
$issuer = "`"$Py`" -I -S `"$Dir\scripts\clearance.py`" --git `"$Git`" --openssl `"$OpenSSL`" issue --repo $Repo --all --issuer app --app-config `"$Config`" --receipts `"$Receipts`""
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" `
  -Argument "/d /s /c `"$issuer > `"$Receipts\last-run.log`" 2>&1`"" -WorkingDirectory $Receipts
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew `
  -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$cred = New-Object Management.Automation.PSCredential("$env:COMPUTERNAME\$Svc", $sec)
Register-ScheduledTask -TaskPath "$Folder\" -TaskName $TaskName -Action $action -Settings $settings `
  -User $cred.UserName -Password $cred.GetNetworkCredential().Password -RunLevel Limited -Force | Out-Null
Remove-Variable cred, sec, bytes
$sid = (New-Object Security.Principal.NTAccount($Agent)).Translate([Security.Principal.SecurityIdentifier]).Value
$sched = New-Object -ComObject Schedule.Service
$sched.Connect()
$task = $sched.GetFolder($Folder).GetTask($TaskName)
$sd = $task.GetSecurityDescriptor(4)
if ($sd -notmatch [regex]::Escape(";;;$sid)")) { $task.SetSecurityDescriptor($sd + "(A;;GRGX;;;$sid)", 0) }

Start-ScheduledTask -TaskPath "$Folder\" -TaskName $TaskName
$deadline = (Get-Date).AddMinutes(10)
do { Start-Sleep 3 } while ((Get-ScheduledTask -TaskPath "$Folder\" -TaskName $TaskName).State -eq 'Running' -and (Get-Date) -lt $deadline)
''
"Issuer $IssuerSha, context $($identity.context), repository $Repo"
"Task $Folder\$TaskName, startable by $Agent; last result $((Get-ScheduledTaskInfo -TaskPath "$Folder\" -TaskName $TaskName).LastTaskResult)"
"Receipts and log: $Receipts"
if (Test-Path "$Receipts\last-run.log") { Get-Content -Tail 5 "$Receipts\last-run.log" }

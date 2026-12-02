<#
Non-elevated tests for scripts/clearance-setup.ps1 on harmless synthetic fixtures (MRB-309).
The functions under test are taken from the installer's own syntax tree, so these run the
shipped code. Fixtures are served over file:// URLs and a local Git repository; nothing here
needs administrator rights, the network or a GitHub App.

The original defect (review Ra1bf11 F1): the 449886a bootstrap ran a setup script from a
checkout on disk, so a reused checkout with a modified script, or a planted script after a
failed fetch, ran elevated. The loader now never runs a file from disk; these cases show it
refuses anything but the reviewed bytes.

Not covered (needs elevation; checked on the first real run and by the setup's own readbacks):
account creation, writing files owned by Administrators, task registration.
#>
param([string]$Git = 'git')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3
$env:PSModulePath = [Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\Modules'
$installer = Join-Path $PSScriptRoot 'clearance-setup.ps1'
$ast = [Management.Automation.Language.Parser]::ParseFile($installer, [ref]$null, [ref]$null)
foreach ($f in $ast.FindAll({ $args[0] -is [Management.Automation.Language.FunctionDefinitionAst] }, $false)) {
  Invoke-Expression $f.Extent.Text
}
# The installer's constants, from the same tree.
foreach ($a in $ast.EndBlock.Statements | Where-Object { $_ -is [Management.Automation.Language.AssignmentStatementAst] -and $_.Left.Extent.Text -match '^\$(SY|BA|BU|TI|CO)$' }) {
  Invoke-Expression $a.Extent.Text
}

$failed = 0
function Case([string]$name, [bool]$ok) {
  Write-Output (($(if ($ok) { 'PASS ' } else { 'FAIL ' })) + $name)
  if (-not $ok) { $script:failed++ }
}
function Throws([scriptblock]$b, [string]$like) {
  try { & $b | Out-Null; return $false } catch { return $_.Exception.Message -like $like }
}
function Sha256([byte[]]$b) { -join ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') }) }

$t = Join-Path ([IO.Path]::GetTempPath()) ("clearance-setup-" + [guid]::NewGuid())
[void](New-Item -ItemType Directory $t)
try {
  # --- The loader: only the reviewed bytes run --------------------------------------------
  $sha = 'a' * 40
  [void](New-Item -ItemType Directory "$t\raw\$sha\scripts")
  $fixture = "param([string]`$IssuerSha)`n'FIXTURE RAN ' + `$IssuerSha | Set-Content -LiteralPath '$t\ran.txt'`n"
  [IO.File]::WriteAllText("$t\raw\$sha\scripts\clearance-setup.ps1", $fixture)
  $good = Sha256 ([IO.File]::ReadAllBytes("$t\raw\$sha\scripts\clearance-setup.ps1"))
  $Raw = 'file:///' + ($t -replace '\\', '/') + '/raw'
  function Run-Loader([string]$cmd, [hashtable]$envs = @{}) {
    if (Test-Path "$t\ran.txt") { Remove-Item "$t\ran.txt" }
    $enc = [regex]::Match($cmd, "-EncodedCommand ([A-Za-z0-9+/=]+)'").Groups[1].Value
    $p = New-Object Diagnostics.ProcessStartInfo("$PSHOME\powershell.exe", "-NoProfile -EncodedCommand $enc")
    $p.UseShellExecute = $false; $p.RedirectStandardInput = $true; $p.RedirectStandardOutput = $true; $p.RedirectStandardError = $true
    foreach ($k in $envs.Keys) { $p.EnvironmentVariables[$k] = $envs[$k] }
    $proc = [Diagnostics.Process]::Start($p)
    $proc.StandardInput.WriteLine(''); $proc.StandardInput.Close()
    $out = $proc.StandardOutput.ReadToEnd() + $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    [pscustomobject]@{ Ran = (Test-Path "$t\ran.txt"); Out = $out }
  }
  $cmd = New-OwnerCommand $sha $good
  Case 'the owner command starts System32 PowerShell elevated, without a profile' `
    ($cmd -like "Start-Process ([[]Environment[]]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\powershell.exe') -Verb RunAs -ArgumentList '-NoProfile -EncodedCommand *'")
  $r = Run-Loader $cmd
  Case 'the loader runs the reviewed bytes, passing the issuer commit' ($r.Ran -and (Get-Content "$t\ran.txt") -eq "FIXTURE RAN $sha")
  [IO.File]::WriteAllText("$t\raw\$sha\scripts\clearance-setup.ps1", $fixture + "'TAMPERED'`n")
  $r = Run-Loader $cmd
  Case 'the loader refuses modified bytes and runs nothing' (-not $r.Ran -and $r.Out -match "refusing: the installer's SHA-256")
  Remove-Item -Recurse "$t\raw"
  [void](New-Item -ItemType Directory "$t\pf\issuer\$sha\scripts")
  [IO.File]::WriteAllText("$t\pf\issuer\$sha\scripts\clearance-setup.ps1", $fixture)  # a planted copy on disk
  $r = Run-Loader $cmd
  Case 'the loader refuses when the download fails and runs no file from disk' (-not $r.Ran -and $r.Out -match 'Exception')
  [void](New-Item -ItemType Directory "$t\raw\$sha\scripts")
  [IO.File]::WriteAllText("$t\raw\$sha\scripts\clearance-setup.ps1", $fixture)
  $r = Run-Loader $cmd @{ COR_ENABLE_PROFILING = '1' }
  Case 'the loader refuses a .NET profiler variable' (-not $r.Ran -and $r.Out -match 'runtime variable')
  Case 'the remove command passes -Remove' ([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String(
    [regex]::Match((New-OwnerCommand $sha $good -Remove), "-EncodedCommand ([A-Za-z0-9+/=]+)'").Groups[1].Value)) -match '\) -Remove\r?\n')

  # --- The installer refuses to run unelevated -------------------------------------------
  $p = Start-Process "$PSHOME\powershell.exe" -ArgumentList '-NoProfile', '-File', "`"$installer`"", '-IssuerSha', $sha -Wait -PassThru -NoNewWindow -RedirectStandardError "$t\err.txt" -RedirectStandardOutput "$t\out.txt"
  $isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
  if (-not $isAdmin) { Case 'the installer stops unelevated before doing anything' ($p.ExitCode -ne 0 -and (Get-Content -Raw "$t\err.txt") -match 'run this elevated') }

  # --- Pinned downloads -------------------------------------------------------------------
  Add-Type -AssemblyName System.IO.Compression
  function New-Zip([string]$path, [hashtable]$entries) {
    $fs = [IO.File]::Create($path); $z = New-Object IO.Compression.ZipArchive($fs, 'Create')
    foreach ($k in $entries.Keys) { $w = New-Object IO.StreamWriter($z.CreateEntry($k).Open()); $w.Write($entries[$k]); $w.Dispose() }
    $z.Dispose(); $fs.Dispose()
  }
  New-Zip "$t\tool.zip" @{ 'bin/tool.txt' = 'pinned tool'; 'README' = 'x' }
  $pin = @{ Url = 'file:///' + ("$t\tool.zip" -replace '\\', '/'); Sha256 = (Sha256 ([IO.File]::ReadAllBytes("$t\tool.zip"))) }
  Get-Pinned $pin "$t\tools\tool"
  Case 'a pinned download unpacks into a fresh directory' ((Get-Content -Raw "$t\tools\tool\bin\tool.txt") -eq 'pinned tool')
  Case 'an existing tool directory is never reused' (Throws { Get-Pinned $pin "$t\tools\tool" } '*already exists*')
  Case 'a download whose SHA-256 differs from the pin is refused, nothing unpacked' (
    (Throws { Get-Pinned @{ Url = $pin.Url; Sha256 = '0' * 64 } "$t\tools\other" } '*not the pinned*') -and -not (Test-Path "$t\tools\other"))
  New-Zip "$t\slip.zip" @{ '../escaped.txt' = 'x' }
  Case 'a zip entry that leaves the directory is refused' (
    (Throws { Get-Pinned @{ Url = 'file:///' + ("$t\slip.zip" -replace '\\', '/'); Sha256 = (Sha256 ([IO.File]::ReadAllBytes("$t\slip.zip"))) } "$t\tools\slip" } '*leaves*') -and
    -not (Test-Path "$t\tools\escaped.txt"))

  # --- The issuer checkout ----------------------------------------------------------------
  $src = "$t\src"
  & $Git init -q $src; & $Git -C $src -c user.name=t -c user.email=t@example.invalid commit -q --allow-empty -m base
  [IO.File]::WriteAllText("$src\setup.txt", "reviewed`n"); & $Git -C $src add -A
  & $Git -C $src -c user.name=t -c user.email=t@example.invalid commit -q -m reviewed
  $rev = (& $Git -C $src rev-parse HEAD).Trim()
  & $Git -C $src config uploadpack.allowAnySHA1InWant true
  $url = 'file:///' + ($src -replace '\\', '/')
  Get-Issuer $Git $rev $url "$t\issuer\$rev"
  Case 'the issuer is a fresh checkout of exactly the commit' ((Get-Content -Raw "$t\issuer\$rev\setup.txt") -eq "reviewed`n")
  [IO.File]::WriteAllText("$t\issuer\$rev\setup.txt", "TAMPERED`n")
  Case 'an existing (possibly modified) checkout is never reused' (Throws { Get-Issuer $Git $rev $url "$t\issuer\$rev" } '*already exists*')
  Case 'a commit the source does not have is refused' (Throws { Get-Issuer $Git ('b' * 40) $url "$t\issuer\missing" } '*failed with exit code*')
  $env:GIT_WORK_TREE = "$t\elsewhere"  # would put the checkout somewhere else
  try { Get-Issuer $Git $rev $url "$t\issuer\envtest" } catch { }
  Case 'Git variables from the environment are ignored' (
    (Test-Path "$t\issuer\envtest\setup.txt") -and -not (Test-Path "$t\elsewhere"))

  # --- ACL checks -------------------------------------------------------------------------
  Case 'delete-child counts as write' (Test-WriteRights ([int64][Security.AccessControl.FileSystemRights]'DeleteSubdirectoriesAndFiles'))
  Case 'generic write counts as write' (Test-WriteRights 0x40000000)
  Case 'read and execute does not count as write' (-not (Test-WriteRights ([int64][Security.AccessControl.FileSystemRights]'ReadAndExecute')))
  Case 'a user-owned directory is refused' (Throws { Assert-AdminOnly $t } '*is owned by*')
  Case 'System32 is accepted' (-not (Throws { Assert-AdminOnly ([Environment]::GetFolderPath('System')) } '*'))
  Case 'ProgramData (users may create there) is refused' (Throws { Assert-AdminOnly ([Environment]::GetFolderPath('CommonApplicationData')) } '*write access*')
  $svc = 'S-1-5-21-1-2-3-1001'
  $sd = (New-Security $false "$SY=FullControl", "$BA=FullControl", "$svc=Read").GetSecurityDescriptorSddlForm('All')
  Case 'a key file is created owned by Administrators with exactly three protected grants' (
    $sd -eq "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FR;;;$svc)")

  # --- The task's security descriptor ------------------------------------------------------
  $me = 'S-1-5-21-9-9-9-1000'
  Case 'the intended task descriptor is accepted' ($null -eq (Test-TaskSddl "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;GRGX;;;$me)" $me))
  Case 'a descriptor as the scheduler may store it (specific rights) is accepted' ($null -eq (Test-TaskSddl "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$me)" $me))
  Case 'an extra grant to the owner (write) is refused' ($null -ne (Test-TaskSddl "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;GRGX;;;$me)(A;;GW;;;$me)" $me))
  Case 'a grant to Users is refused' ($null -ne (Test-TaskSddl "D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;GRGX;;;$me)(A;;GR;;;BU)" $me))
  Case 'a grant to Authenticated Users is refused' ($null -ne (Test-TaskSddl "D:(A;;FA;;;SY)(A;;FA;;;BA)(A;;GRGX;;;$me)(A;;FA;;;AU)" $me))
  Case 'a descriptor that does not let the owner start the task is refused' ($null -ne (Test-TaskSddl 'D:P(A;;FA;;;SY)(A;;FA;;;BA)' $me))
} finally {
  Remove-Item Env:GIT_WORK_TREE -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $t -ErrorAction SilentlyContinue
}
if ($failed) { exit 1 }

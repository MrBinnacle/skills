<#
Unelevated tests for scripts/clearance-setup.ps1 on harmless synthetic fixtures (MRB-309).
The functions under test come from the installer's own syntax tree, so these run the shipped
code. Fixtures are served from file:// URLs and a local Git repository; no network, App or
administrator rights are used, and the harness refuses to run elevated, so it can never reach
a real installation.

The original defect (review Ra1bf11 F1): the 449886a bootstrap ran a setup script from a
checkout on disk, so a reused checkout with a modified script, or a planted script after a
failed fetch, ran elevated. The loader now runs no file from disk; these cases show it runs
the reviewed bytes and refuses anything else.

Not covered (needs elevation; checked by the installer's own readbacks on the first real run):
ADSI account creation, the HKLM record, files owned by Administrators, task registration.
#>
param([string]$Git = 'git')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3
if (([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  Write-Output 'FAIL refusing to run elevated: these tests must not be able to touch a real installation'
  exit 1
}
$env:PSModulePath = [Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\Modules'
$installer = Join-Path $PSScriptRoot 'clearance-setup.ps1'
$ast = [Management.Automation.Language.Parser]::ParseFile($installer, [ref]$null, [ref]$null)
foreach ($f in $ast.FindAll({ $args[0] -is [Management.Automation.Language.FunctionDefinitionAst] }, $false)) { Invoke-Expression $f.Extent.Text }
foreach ($a in $ast.EndBlock.Statements | Where-Object { $_ -is [Management.Automation.Language.AssignmentStatementAst] -and $_.Left.Extent.Text -match '^\$(SY|BA|BU)$' }) {
  Invoke-Expression $a.Extent.Text
}

$failed = 0
function Case([string]$name, [bool]$ok) {
  Write-Output ($(if ($ok) { 'PASS ' } else { 'FAIL ' }) + $name)
  if (-not $ok) { $script:failed++ }
}
function Throws([scriptblock]$b, [string]$like) { try { & $b | Out-Null; $false } catch { $_.Exception.Message -like $like } }
function Sha256([byte[]]$b) { -join ([Security.Cryptography.SHA256]::Create().ComputeHash($b) | ForEach-Object { $_.ToString('x2') }) }
function Url([string]$p) { 'file:///' + ($p -replace '\\', '/') }
$Me = [Security.Principal.WindowsIdentity]::GetCurrent().User.Value

$t = Join-Path ([IO.Path]::GetTempPath()) ('clearance-setup-' + [guid]::NewGuid())
[void](New-Item -ItemType Directory $t)
try {
  # --- The loader: only the reviewed bytes run ---------------------------------------------
  $sha = 'a' * 40
  $setup = "$t\raw\$sha\scripts\clearance-setup.ps1"
  [void](New-Item -ItemType Directory (Split-Path $setup))
  $fixture = "param([string]`$IssuerSha, [string]`$InstallerSha256, [switch]`$Remove, [switch]`$Service)`n" +
             "'RAN ' + `$IssuerSha + ' remove=' + `$Remove + ' service=' + `$Service | Set-Content -LiteralPath '$t\ran.txt'`n"
  [IO.File]::WriteAllText($setup, $fixture)
  $good = Sha256 ([IO.File]::ReadAllBytes($setup))
  $Raw = Url "$t\raw"
  function Run-Loader([string]$text, [hashtable]$envs = @{}) {
    if (Test-Path "$t\ran.txt") { Remove-Item "$t\ran.txt" }
    $p = New-Object Diagnostics.ProcessStartInfo
    $p.FileName = "$PSHOME\powershell.exe"
    $p.Arguments = '-NoProfile -EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($text))
    $p.UseShellExecute = $false; $p.RedirectStandardInput = $true; $p.RedirectStandardOutput = $true; $p.RedirectStandardError = $true
    foreach ($k in $envs.Keys) { $p.EnvironmentVariables[$k] = $envs[$k] }
    $proc = [Diagnostics.Process]::Start($p)
    $proc.StandardInput.WriteLine(''); $proc.StandardInput.Close()
    $out = $proc.StandardOutput.ReadToEnd() + $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    [pscustomobject]@{ Ran = $(if (Test-Path "$t\ran.txt") { (Get-Content "$t\ran.txt") } else { $null }); Out = $out; Code = $proc.ExitCode }
  }
  $cmd = New-OwnerCommand $sha $good
  Case 'the owner command needs 64-bit PowerShell and starts System32 PowerShell elevated without a profile' (
    $cmd -like "if (-not [[]Environment[]]::Is64BitProcess) { 'Use 64-bit Windows PowerShell' } else { Start-Process ([[]Environment[]]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\powershell.exe') -Verb RunAs -ArgumentList '-NoProfile -EncodedCommand *' }")
  $enc = [regex]::Match($cmd, "-EncodedCommand ([A-Za-z0-9+/=]+)'").Groups[1].Value
  Case 'the owner command carries exactly the interactive loader' (
    [Text.Encoding]::Unicode.GetString([Convert]::FromBase64String($enc)) -eq (New-Loader $sha $good))
  Case 'the loader resets the module path before anything else' ((New-Loader $sha $good).StartsWith("`$env:PSModulePath = [Environment]::GetFolderPath('System')"))
  Case 'a commit that is not 40 hex digits is refused before any loader is built' (Throws { New-OwnerCommand "a'; evil; '" $good } '*40 hex*')
  Case 'a hash that is not 64 hex digits is refused before any loader is built' (Throws { New-Loader $sha ('0' * 63) -Service } '*64*')
  $r = Run-Loader (New-Loader $sha $good)
  Case 'the loader runs the reviewed bytes, passing the commit' ($r.Ran -eq "RAN $sha remove=False service=False")
  Case 'the remove and service loaders pass their mode' (
    (Run-Loader (New-Loader $sha $good -Remove)).Ran -eq "RAN $sha remove=True service=False" -and
    (Run-Loader (New-Loader $sha $good -Service)).Ran -eq "RAN $sha remove=False service=True")
  [IO.File]::WriteAllText($setup, $fixture + "'TAMPERED'`n")
  $r = Run-Loader (New-Loader $sha $good)
  Case 'the loader refuses modified bytes and runs nothing' (-not $r.Ran -and $r.Out -match "refusing: the installer's SHA-256" -and $r.Code -eq 1)
  Remove-Item -Recurse "$t\raw"
  [void](New-Item -ItemType Directory "$t\pf\issuer\$sha\scripts")
  [IO.File]::WriteAllText("$t\pf\issuer\$sha\scripts\clearance-setup.ps1", $fixture)  # a planted copy on disk
  # A module path holding a Read-Host that would run if the module path were not reset first.
  [void](New-Item -ItemType Directory "$t\mods\Microsoft.PowerShell.Utility")
  [IO.File]::WriteAllText("$t\mods\Microsoft.PowerShell.Utility\Microsoft.PowerShell.Utility.psm1", "function Read-Host { Set-Content '$t\planted-module-ran.txt' x }")
  $r = Run-Loader (New-Loader $sha $good) @{ PSModulePath = "$t\mods" }
  Case 'the loader refuses when the download fails and runs no file from disk' (-not $r.Ran -and $r.Code -eq 1)
  Case 'the refusal path loads no module from an inherited module path' (-not (Test-Path "$t\planted-module-ran.txt"))
  [void](New-Item -ItemType Directory (Split-Path $setup))
  [IO.File]::WriteAllText($setup, $fixture)
  $r = Run-Loader (New-Loader $sha $good) @{ COR_ENABLE_PROFILING = '1' }
  Case 'the loader refuses a .NET runtime variable' (-not $r.Ran -and $r.Out -match 'runtime variable')

  # --- The installer refuses to run unelevated or outside the loader ------------------------
  $ps = "$PSHOME\powershell.exe"
  $o = cmd /c "`"$ps`" -NoProfile -File `"$installer`" 2>&1" | Out-String
  Case 'the installer refuses to run without the loader' ($o -match 'through the owner command')
  $o = cmd /c "`"$ps`" -NoProfile -File `"$installer`" -IssuerSha $sha -InstallerSha256 $good 2>&1" | Out-String
  Case 'the installer refuses to run unelevated' ($o -match 'run this elevated')

  # --- Pinned downloads (as the issuer account) -------------------------------------------
  Add-Type -AssemblyName System.IO.Compression
  function New-Zip([string]$path, [hashtable]$entries) {
    $fs = [IO.File]::Create($path); $z = New-Object IO.Compression.ZipArchive($fs, 'Create')
    foreach ($k in $entries.Keys) { $w = New-Object IO.StreamWriter($z.CreateEntry($k).Open()); $w.Write($entries[$k]); $w.Dispose() }
    $z.Dispose(); $fs.Dispose()
  }
  New-Zip "$t\tool.zip" @{ 'bin/tool.txt' = 'pinned tool' }
  $pin = @{ Url = (Url "$t\tool.zip"); Dir = 'tool-1'; Sha256 = (Sha256 ([IO.File]::ReadAllBytes("$t\tool.zip"))) }
  [void](New-Item -ItemType Directory "$t\run\tool-1.partial")
  [IO.File]::WriteAllText("$t\run\tool-1.partial\stale.txt", 'from an interrupted run')
  $d = Get-Pinned $pin "$t\run"
  Case 'a pinned download unpacks completely, discarding an interrupted attempt' (
    (Get-Content -Raw "$d\bin\tool.txt") -eq 'pinned tool' -and -not (Test-Path "$d\stale.txt") -and -not (Test-Path "$t\run\tool-1.partial"))
  Case 'a download whose SHA-256 differs from the pin is refused, nothing unpacked' (
    (Throws { Get-Pinned @{ Url = $pin.Url; Dir = 'other'; Sha256 = '0' * 64 } "$t\run" } '*not the pinned*') -and -not (Test-Path "$t\run\other*"))
  New-Zip "$t\slip.zip" @{ '../escaped.txt' = 'x' }
  Case 'a zip entry that leaves the directory is refused and nothing is put in place' (
    (Throws { Get-Pinned @{ Url = (Url "$t\slip.zip"); Dir = 'slip'; Sha256 = (Sha256 ([IO.File]::ReadAllBytes("$t\slip.zip"))) } "$t\run" } '*leaves*') -and
    -not (Test-Path "$t\run\slip") -and -not (Test-Path "$t\run\escaped.txt"))

  # --- The issuer checkout ----------------------------------------------------------------
  $src = "$t\src"
  & $Git init -q $src
  [IO.File]::WriteAllText("$src\setup.txt", "reviewed`n")
  & $Git -C $src add -A
  & $Git -C $src -c user.name=t -c user.email=t@example.invalid commit -q -m reviewed
  $rev = (& $Git -C $src rev-parse HEAD).Trim()
  & $Git -C $src config uploadpack.allowAnySHA1InWant true
  $env:GIT_WORK_TREE = "$t\elsewhere"                     # would put the checkout somewhere else
  [void](New-Item -ItemType Directory "$t\xdg\git")
  [IO.File]::WriteAllText("$t\xdg\git\attributes", "* working-tree-encoding=UTF-16`n")
  $env:XDG_CONFIG_HOME = "$t\xdg"                          # user attributes that would rewrite bytes
  [void](New-Item -ItemType Directory "$t\issuer\$rev.partial")
  $d = Get-Issuer $Git $rev (Url $src) "$t\issuer"
  Case 'the issuer is a complete checkout of exactly the commit, with its committed bytes' (
    [IO.File]::ReadAllText("$d\setup.txt") -eq "reviewed`n" -and (Split-Path -Leaf $d) -eq $rev)
  Case 'Git variables and user attributes from the environment are ignored' (-not (Test-Path "$t\elsewhere"))
  Case 'a commit the source does not have is refused, nothing put in place' (
    (Throws { Get-Issuer $Git ('b' * 40) (Url $src) "$t\issuer" } '*failed*') -and -not (Test-Path "$t\issuer\$('b' * 40)"))

  # --- File and directory descriptors (owner is this user here; Administrators when installed)
  $grants = "$SY=FullControl", "$Me=FullControl", "$BA=Read"   # unelevated, this user must be able to reset its own owner
  $sec = New-Security $true $Me $grants
  Set-Dir "$t\secret" $sec
  Case 'a directory passes its own exact readback' ($true)
  $acl = [IO.Directory]::GetAccessControl("$t\secret", 'Access')
  $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($BU)), 'Read', 'Allow')))
  [IO.Directory]::SetAccessControl("$t\secret", $acl)
  Case 'an extra grant fails the readback' (Throws { Assert-Sd "$t\secret" $sec } '*expected owner and ACL*')
  Set-Dir "$t\secret" $sec
  $acl = [IO.Directory]::GetAccessControl("$t\secret", 'Access')
  $acl.SetAccessRuleProtection($false, $true); [IO.Directory]::SetAccessControl("$t\secret", $acl)
  Case 'an unprotected ACL fails the readback' (Throws { Assert-Sd "$t\secret" $sec } '*expected owner and ACL*')
  Set-Dir "$t\secret" $sec
  Case 'other inheritance flags fail the comparison' ((Get-SdForm $sec) -ne (Get-SdForm (New-Security $false $Me $grants)))
  Case 'another owner fails the comparison' ((Get-SdForm $sec) -ne (Get-SdForm (New-Security $true $BA $grants)))
  $fsec = New-Security $false $Me $grants
  Write-Secret "$t\secret\app.pem" ([Text.Encoding]::ASCII.GetBytes('fixture key')) $fsec
  Case 'a secret file is written with its exact descriptor and content' ([IO.File]::ReadAllText("$t\secret\app.pem") -eq 'fixture key')
  Case 'a secret file is never overwritten' (Throws { Write-Secret "$t\secret\app.pem" ([byte[]](1)) $fsec } '*')
  [void](New-Item -ItemType Directory "$t\victim")
  $before = Get-SdForm (Get-Acl "$t\victim")
  cmd /c mklink /j "$t\junction" "$t\victim" | Out-Null
  Case 'a reparse point is refused before its target is touched' (
    (Throws { Set-Dir "$t\junction" $sec } '*reparse point*') -and (Get-SdForm (Get-Acl "$t\victim")) -eq $before)

  # --- The task's descriptor -----------------------------------------------------------------
  $a = 'S-1-5-21-9-9-9-1000'
  $ok = { param($s) $null -eq (Test-TaskSd $s $a) }
  Case 'the intended task descriptor is accepted' (& $ok "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)")
  Case 'the form the scheduler stored in a probe (mapped rights, PAI) is accepted' (& $ok "O:BAD:PAI(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1200a9;;;$a)")
  Case 'generic rights are accepted' (& $ok "O:SYD:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GRGX;;;$a)")
  foreach ($bad in @(
      @('owned by the agent', "O:$($a)D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('unprotected', "O:BAD:(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('agent may write', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FA;;;$a)"),
      @('agent read only, cannot start', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FR;;;$a)"),
      @('a second agent grant', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;GW;;;$a)"),
      @('a grant to Users', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;FR;;;BU)"),
      @('a grant to the run-as account', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;FA;;;S-1-5-21-9-9-9-1001)"),
      @('a deny entry', "O:BAD:P(D;;FA;;;BU)(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('inheritance flags', "O:BAD:P(A;OICI;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('Administrators missing', "O:BAD:P(A;;FA;;;SY)(A;;FRFX;;;$a)"))) {
    Case "a task descriptor with $($bad[0]) is refused" (-not (& $ok $bad[1]))
  }
} finally {
  Remove-Item Env:GIT_WORK_TREE, Env:XDG_CONFIG_HOME -ErrorAction SilentlyContinue
  if (Test-Path "$t\junction") { cmd /c rmdir "$t\junction" | Out-Null }
  Remove-Item -Recurse -Force $t -ErrorAction SilentlyContinue
}
if ($failed) { exit 1 }

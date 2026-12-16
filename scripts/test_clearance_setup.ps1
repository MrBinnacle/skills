<#
Unelevated tests for scripts/clearance-setup.ps1 on harmless synthetic fixtures (MRB-309).
The functions under test come from the installer's own syntax tree, so these run the shipped
code. Fixtures are served from file:// URLs and a local Git repository; no network, App or
administrator rights are used, and the harness refuses to run elevated, so it can never reach
a real installation.

The original defect (review Ra1bf11 F1): the 449886a bootstrap ran a setup script from a
checkout on disk, so a reused checkout with a modified script, or a planted script after a
failed fetch, ran elevated. The control case below runs that bootstrap, verbatim but for its
paths, against the same planted fixture and shows the fixture is reached; the current loader
is then shown not to run it.

Not covered (needs elevation; checked by the installer's own readbacks on the first real run):
ADSI account creation, files owned by Administrators, task registration and its descriptor.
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
$ps = "$PSHOME\powershell.exe"

$t = Join-Path ([IO.Path]::GetTempPath()) ('clearance-setup-' + [guid]::NewGuid())
[void](New-Item -ItemType Directory $t)
try {
  function Run-Ps([string]$text, [hashtable]$envs = @{}) {
    foreach ($m in "$t\ran.txt", "$t\modpath.txt") { if (Test-Path $m) { Remove-Item $m } }
    $p = New-Object Diagnostics.ProcessStartInfo
    $p.FileName = $ps
    $p.Arguments = '-NoProfile -EncodedCommand ' + [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($text))
    $p.UseShellExecute = $false; $p.RedirectStandardInput = $true; $p.RedirectStandardOutput = $true; $p.RedirectStandardError = $true
    foreach ($k in $envs.Keys) { $p.EnvironmentVariables[$k] = $envs[$k] }
    $proc = [Diagnostics.Process]::Start($p)
    $proc.StandardInput.WriteLine(''); $proc.StandardInput.Close()
    $out = $proc.StandardOutput.ReadToEnd() + $proc.StandardError.ReadToEnd()
    $proc.WaitForExit()
    [pscustomobject]@{ Ran = $(if (Test-Path "$t\ran.txt") { (Get-Content "$t\ran.txt") } else { $null }); Out = $out; Code = $proc.ExitCode }
  }

  # --- The loader: only the reviewed bytes run ---------------------------------------------
  $sha = 'a' * 40
  $repo = 'example/lab'
  $setup = "$t\raw\$sha\scripts\clearance-setup.ps1"
  [void](New-Item -ItemType Directory (Split-Path $setup))
  $fixture = "param([string]`$IssuerSha, [string]`$InstallerSha256, [string]`$Repo, [switch]`$Remove, [switch]`$Service)`n" +
             "'RAN ' + `$IssuerSha + ' ' + `$Repo + ' remove=' + `$Remove + ' service=' + `$Service | Set-Content -LiteralPath '$t\ran.txt'`n" +
             "`$env:PSModulePath | Set-Content -LiteralPath '$t\modpath.txt'`n"
  [IO.File]::WriteAllText($setup, $fixture)
  $good = Sha256 ([IO.File]::ReadAllBytes($setup))
  $Raw = Url "$t\raw"
  $cmd = New-OwnerCommand $sha $good $repo
  $enc = [regex]::Match($cmd, "-EncodedCommand ([A-Za-z0-9+/=]+)'").Groups[1].Value
  Case 'the owner command needs 64-bit PowerShell and starts System32 PowerShell elevated in System32 without a profile' (
    $cmd -like "if (-not [[]Environment[]]::Is64BitProcess) { 'Use 64-bit Windows PowerShell' } else { `$s = [[]Environment[]]::GetFolderPath('System'); Start-Process `"`$s\WindowsPowerShell\v1.0\powershell.exe`" -Verb RunAs -WorkingDirectory `$s -ArgumentList '-NoProfile -EncodedCommand *' }")
  Case 'the owner command carries exactly the interactive loader' ([Text.Encoding]::Unicode.GetString([Convert]::FromBase64String($enc)) -eq (New-Loader $sha $good $repo))
  Case 'the loader resets the module path before anything else' ((New-Loader $sha $good $repo).StartsWith("`$env:PSModulePath = [Environment]::GetFolderPath('System')"))
  Case 'a malformed commit is refused before any loader is built' (Throws { New-OwnerCommand "a'; evil; '" $good } '*40 hex*')
  Case 'a malformed hash is refused before any loader is built' (Throws { New-Loader $sha ('0' * 63) $repo -Service } '*64*')
  Case 'a malformed repository is refused before any loader is built' (Throws { New-Loader $sha $good "x'; evil" } '*OWNER/NAME*')
  Case 'the loader runs the reviewed bytes with the commit and repository' ((Run-Ps (New-Loader $sha $good $repo)).Ran -eq "RAN $sha $repo remove=False service=False")
  Case 'the remove and service loaders pass their mode' (
    (Run-Ps (New-Loader $sha $good $repo -Remove)).Ran -eq "RAN $sha $repo remove=True service=False" -and
    (Run-Ps (New-Loader $sha $good $repo -Service -Sid $Me)).Ran -eq "RAN $sha $repo remove=False service=True")
  $r = Run-Ps (New-Loader $sha $good $repo -Service -Sid $Me)
  Case 'the service loader runs the bytes for the enrolled account, unelevated' ($r.Ran -eq "RAN $sha $repo remove=False service=True")
  $r = Run-Ps (New-Loader $sha $good $repo -Service -Sid 'S-1-5-21-1-2-3-1000')
  Case 'the service loader refuses another account (same name or not) before running anything' (-not $r.Ran -and $r.Out -match 'not the enrolled issuer account' -and $r.Code -eq 1)
  Case 'a service loader cannot be built without the enrolled SID' (Throws { New-Loader $sha $good $repo -Service } '*enrolled account SID*')
  [IO.File]::WriteAllText($setup, $fixture + "'TAMPERED'`n")
  $r = Run-Ps (New-Loader $sha $good $repo)
  Case 'the loader refuses modified bytes and runs nothing' (-not $r.Ran -and $r.Out -match "refusing: the installer's SHA-256" -and $r.Code -eq 1)

  # The original failure, as a control: a planted script where the 449886a bootstrap looked.
  Remove-Item -Recurse "$t\raw"
  $planted = "$t\pf\issuer\$sha"
  [void](New-Item -ItemType Directory "$planted\scripts")
  [IO.File]::WriteAllText("$planted\scripts\clearance-setup.ps1", $fixture)
  $legacy = @"
`$sha='$sha'; `$env:GIT_CONFIG_NOSYSTEM='1'; `$env:GIT_CONFIG_GLOBAL='NUL'
`$g='$Git'; `$d='$planted'
& `$g init -q `$d; & `$g -C `$d fetch -q --depth 1 '$(Url "$t\no-such-remote")' `$sha
& `$g -C `$d -c advice.detachedHead=false checkout -q FETCH_HEAD
& '$ps' -NoProfile -ExecutionPolicy Bypass -File "`$d\scripts\clearance-setup.ps1" -IssuerSha `$sha
"@
  Case 'control: the 449886a bootstrap runs a planted script after its fetch fails' ((Run-Ps $legacy).Ran -like "RAN $sha*")
  $r = Run-Ps (New-Loader $sha $good $repo)
  Case 'the loader, with the same planted script and a failed download, runs nothing' (-not $r.Ran -and $r.Code -eq 1)

  # An inherited module path is replaced before the installer bytes, or any module they load, run.
  [void](New-Item -ItemType Directory (Split-Path $setup))
  [IO.File]::WriteAllText($setup, $fixture)
  $r = Run-Ps (New-Loader $sha $good $repo) @{ PSModulePath = "$t\mods" }
  Case 'the installer runs with the System32 module path, whatever path was inherited' (
    $r.Ran -and (Get-Content "$t\modpath.txt") -eq ([Environment]::GetFolderPath('System') + '\WindowsPowerShell\v1.0\Modules'))

  # --- The installer refuses to run outside the loader, unelevated, or as another account ----
  $o = cmd /c "`"$ps`" -NoProfile -File `"$installer`" 2>&1" | Out-String
  Case 'the installer refuses to run without the loader' ($o -match 'run this through the owner command')
  $o = cmd /c "`"$ps`" -NoProfile -File `"$installer`" -IssuerSha $sha -InstallerSha256 $good 2>&1" | Out-String
  Case 'the installer refuses to run unelevated' ($o -match 'run this elevated')
  $o = cmd /c "`"$ps`" -NoProfile -File `"$installer`" -IssuerSha $sha -InstallerSha256 $good -Service 2>&1" | Out-String
  Case 'service mode refuses any account but the issuer account, before running anything' ($o -match 'service mode runs only as')

  # --- Pinned downloads (as the issuer account) -------------------------------------------
  Add-Type -AssemblyName System.IO.Compression
  function New-Zip([string]$path, [hashtable]$entries) {
    $fs = [IO.File]::Create($path); $z = New-Object IO.Compression.ZipArchive($fs, 'Create')
    foreach ($k in $entries.Keys) { $w = New-Object IO.StreamWriter($z.CreateEntry($k).Open()); $w.Write($entries[$k]); $w.Dispose() }
    $z.Dispose(); $fs.Dispose()
  }
  [void](New-Item -ItemType Directory "$t\run", "$t\tmp")
  New-Zip "$t\tool.zip" @{ 'bin/tool.txt' = 'pinned tool' }
  $pin = @{ Url = (Url "$t\tool.zip"); Dir = 'tool-1'; Sha256 = (Sha256 ([IO.File]::ReadAllBytes("$t\tool.zip"))) }
  [void](New-Item -ItemType Directory "$t\run\tool-1-0000000000000000")
  [IO.File]::WriteAllText("$t\run\tool-1-0000000000000000\bin.txt", 'another digest')
  $d = Get-Pinned $pin "$t\run" "$t\tmp"
  Case 'a pinned download unpacks into a directory named for its digest, never another digest''s' (
    (Get-Content -Raw "$d\bin\tool.txt") -eq 'pinned tool' -and $d -like "*tool-1-$($pin.Sha256.Substring(0, 16))")
  Case 'a download whose SHA-256 differs from the pin is refused, nothing unpacked' (
    (Throws { Get-Pinned @{ Url = $pin.Url; Dir = 'other'; Sha256 = '0' * 64 } "$t\run" "$t\tmp" } '*not the pinned*') -and -not (Test-Path "$t\run\other*"))
  New-Zip "$t\slip.zip" @{ '../escaped.txt' = 'x' }
  Case 'a zip entry that leaves the directory is refused and nothing is put in place' (
    (Throws { Get-Pinned @{ Url = (Url "$t\slip.zip"); Dir = 'slip'; Sha256 = (Sha256 ([IO.File]::ReadAllBytes("$t\slip.zip"))) } "$t\run" "$t\tmp" } '*leaves*') -and
    -not (Test-Path "$t\run\slip*") -and -not (Test-Path "$t\run\escaped.txt"))

  # --- The issuer checkout ----------------------------------------------------------------
  $src = "$t\src"
  & $Git init -q $src
  [IO.File]::WriteAllText("$src\setup.txt", "reviewed`n")
  & $Git -C $src add -A
  & $Git -C $src -c user.name=t -c user.email=t@example.invalid commit -q -m reviewed
  $rev = (& $Git -C $src rev-parse HEAD).Trim()
  & $Git -C $src config uploadpack.allowAnySHA1InWant true
  $env:GIT_WORK_TREE = "$t\elsewhere"                     # would put the checkout somewhere else
  [void](New-Item -ItemType Directory "$t\issuer")
  $d = Get-Issuer $Git $rev (Url $src) "$t\issuer" "$t\tmp"
  New-PrivateDir "$t\private" $Me
  Case 'the issuer''s temporary directory grants nothing to Users' (
    (Get-SdForm (Read-Sd "$t\private")) -ceq "O:$($Me)D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;FA;;;$Me)")
  Case 'the issuer is a checkout of exactly the commit, with its committed bytes' (
    [IO.File]::ReadAllText("$d\setup.txt") -eq "reviewed`n" -and (Split-Path -Leaf $d) -eq $rev)
  Case 'Git variables from the environment are ignored' (-not (Test-Path "$t\elsewhere"))
  Case 'a commit the source does not have is refused, nothing put in place' (
    (Throws { Get-Issuer $Git ('b' * 40) (Url $src) "$t\issuer" "$t\tmp" } '*failed*') -and -not (Test-Path "$t\issuer\$('b' * 40)"))
  Remove-Item Env:GIT_WORK_TREE

  # --- Descriptors (owner is this user here; Administrators when installed) ------------------
  $grants = "$SY=FullControl", "$Me=FullControl", "$BA=Read"   # unelevated, this user must be able to reset its own owner
  $sec = New-Security $true $Me $grants
  Set-Dir "$t\secret" $sec
  Case 'a created directory carries exactly its descriptor' ((Get-SdForm (Read-Sd "$t\secret")) -ceq (Get-SdForm $sec))
  $acl = [IO.Directory]::GetAccessControl("$t\secret", 'Access')
  $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule((New-Object Security.Principal.SecurityIdentifier($BU)), 'Read', 'Allow')))
  [IO.Directory]::SetAccessControl("$t\secret", $acl)
  Case 'an extra grant fails the readback' (Throws { Assert-Sd "$t\secret" $sec } '*expected owner and ACL*')
  Set-Dir "$t\secret" $sec
  $acl = [IO.Directory]::GetAccessControl("$t\secret", 'Access')
  $acl.SetAccessRuleProtection($false, $true); [IO.Directory]::SetAccessControl("$t\secret", $acl)
  Case 'an unprotected ACL fails the readback' (Throws { Assert-Sd "$t\secret" $sec } '*expected owner and ACL*')
  Set-Dir "$t\secret" $sec
  Case 'resetting a modified directory restores its descriptor (stored as D:PAI)' (
    -not (Throws { Assert-Sd "$t\secret" $sec } '*') -and (Get-SdForm (Read-Sd "$t\secret")) -ceq (Get-SdForm $sec).Replace('D:P(', 'D:PAI('))
  Case 'other inheritance flags fail the comparison' ((Get-SdForm $sec) -ne (Get-SdForm (New-Security $false $Me $grants)))
  Case 'another owner fails the comparison' ((Get-SdForm $sec) -ne (Get-SdForm (New-Security $true $BA $grants)))
  $cb = New-Object Security.AccessControl.DirectorySecurity
  $cb.SetSecurityDescriptorSddlForm((Get-SdForm $sec).Replace('D:P', "D:P(XA;OICI;FR;;;BU;(Member_of {SID(BA)}))"), 'Owner, Access')
  Case 'an added conditional (callback) grant fails the comparison' ((Get-SdForm $cb) -ne (Get-SdForm $sec))
  $fsec = New-Security $false $Me $grants
  Write-Secret "$t\secret\app.pem" ([Text.Encoding]::ASCII.GetBytes('fixture key')) $fsec
  Case 'a secret file is written with its exact descriptor and content' ([IO.File]::ReadAllText("$t\secret\app.pem") -eq 'fixture key')
  Case 'a secret file is never overwritten' (Throws { Write-Secret "$t\secret\app.pem" ([byte[]](1)) $fsec } '*')
  $c = New-Object Security.AccessControl.FileSecurity
  $c.SetSecurityDescriptorSddlForm((Get-SdForm $fsec), 'Owner, Access')
  [IO.File]::SetAccessControl("$t\secret\app.pem", $c)
  Case 'a secret file whose descriptor was rewritten (D:PAI) fails the exact readback' (
    (Get-SdForm (Read-Sd "$t\secret\app.pem")) -cne (Get-SdForm $fsec) -and (Throws { Assert-Sd "$t\secret\app.pem" $fsec } '*expected owner and ACL*'))

  # --- Files the issuer account wrote, read elevated -------------------------------------------
  [IO.File]::WriteAllText("$t\status.json", '{"exit": 0}')
  Case 'a small JSON status is read' ((Read-IssuerJson "$t\status.json").exit -eq 0)
  Case 'a missing status reads as absent' ($null -eq (Read-IssuerJson "$t\none.json"))
  [IO.File]::WriteAllText("$t\big.json", ('{"x": "' + ('a' * 70000) + '"}'))
  Case 'an oversized status is refused' (Throws { Read-IssuerJson "$t\big.json" } '*not a plain small file*')
  [IO.File]::WriteAllText("$t\bad.json", 'secret text, not JSON')
  Case 'a status that is not JSON is refused without echoing it' (Throws { Read-IssuerJson "$t\bad.json" } '*is not valid JSON')

  # --- Links ---------------------------------------------------------------------------------
  [void](New-Item -ItemType Directory "$t\victim")
  [IO.File]::WriteAllText("$t\victim\sentinel.txt", 'keep')
  $before = Get-SdForm (Read-Sd "$t\victim")
  cmd /c mklink /j "$t\junction" "$t\victim" | Out-Null
  Case 'a reparse point is refused before anything is written through it' (
    (Throws { Set-Dir "$t\junction" $sec } '*reparse point*') -and (Get-SdForm (Read-Sd "$t\victim")) -eq $before)
  [void](New-Item -ItemType Directory "$t\tree\sub")
  [IO.File]::WriteAllText("$t\tree\sub\f.txt", 'x')
  cmd /c mklink /j "$t\tree\sub\link" "$t\victim" | Out-Null
  Remove-Tree "$t\tree"
  Case 'removal deletes the tree and removes a junction inside it as a link' (-not (Test-Path "$t\tree") -and (Test-Path "$t\victim\sentinel.txt"))
  Remove-Tree "$t\junction"
  Case 'removal of a junction itself leaves its target' (-not (Test-Path "$t\junction") -and (Test-Path "$t\victim\sentinel.txt"))
  [void](New-Item -ItemType Directory "$t\tree2")
  [IO.File]::WriteAllText("$t\victim\shared.txt", 'keep')
  [IO.File]::SetAttributes("$t\victim\shared.txt", 'ReadOnly')
  cmd /c mklink /h "$t\tree2\shared.txt" "$t\victim\shared.txt" | Out-Null
  Case 'a read-only file with another name outside is left alone, its attributes unchanged' (
    (Throws { Remove-Tree "$t\tree2" } '*has other names*') -and
    ([IO.File]::GetAttributes("$t\victim\shared.txt") -band [IO.FileAttributes]::ReadOnly))
  [IO.File]::SetAttributes("$t\victim\shared.txt", 'Normal')
  Remove-Tree "$t\tree2"
  Case 'a file with another name outside, not read-only, is unlinked and the outside name kept' (
    -not (Test-Path "$t\tree2") -and [IO.File]::ReadAllText("$t\victim\shared.txt") -eq 'keep')
  [void](New-Item -ItemType Directory "$t\tree3")
  [IO.File]::WriteAllText("$t\tree3\ro.txt", 'x'); [IO.File]::SetAttributes("$t\tree3\ro.txt", 'ReadOnly')
  Remove-Tree "$t\tree3"
  Case 'a read-only file with one name is removed' (-not (Test-Path "$t\tree3"))

  # --- The script's own variables -----------------------------------------------------------
  # PowerShell names are case-insensitive: $folder and $Folder are one variable (review R09e95c F1).
  # Script scope only: a function's parameters and locals are its own.
  $inFunction = { param($n) for ($p = $n.Parent; $p; $p = $p.Parent) { if ($p -is [Management.Automation.Language.FunctionDefinitionAst]) { return $true } }; $false }
  $names = $ast.FindAll({ $args[0] -is [Management.Automation.Language.VariableExpressionAst] }, $true) | Where-Object { -not (& $inFunction $_) } |
    ForEach-Object { $_.VariablePath.UserPath } | Sort-Object -Unique -CaseSensitive
  $clash = @($names | Group-Object { $_.ToLowerInvariant() } | Where-Object Count -gt 1 | ForEach-Object { $_.Group -join '/' })
  Case "no variable is spelled in two casings ($($clash -join ', '))" ($clash.Count -eq 0)

  # --- Order in the main body, which these tests do not execute --------------------------------
  $calls = @($ast.FindAll({ $args[0] -is [Management.Automation.Language.CommandAst] }, $true) | Where-Object { -not (& $inFunction $_) })
  $at = { param($n) @($calls | Where-Object { $_.GetCommandName() -eq $n } | ForEach-Object { $_.Extent.StartOffset }) }
  $anchor = @(& $at 'Get-Anchor')
  $writes = @('Set-Dir', 'Write-Secret', 'Remove-Tree', 'New-PrivateDir', 'Stop-Issuer', 'Disable-LocalUser', 'Remove-LocalUser', 'Invoke-FirstRun' | ForEach-Object { & $at $_ })
  Case 'the anchor is checked once, before every write, stop or removal' ($anchor.Count -eq 1 -and $writes.Count -and -not @($writes | Where-Object { $_ -lt $anchor[0] }).Count)
  $def = @(& $at 'Test-TaskDefinition'); $run = @(& $at 'Invoke-FirstRun')
  Case 'the registered task is read back before its first run' ($def.Count -eq 1 -and $run.Count -eq 1 -and $def[0] -lt $run[0])
  $code = @($calls | Where-Object { $_.GetCommandName() -eq 'Read-Host' -and $_.Extent.Text -match 'Paste the code' } | ForEach-Object { $_.Extent.StartOffset })
  Case 'every elevated readback passes before the App is created on GitHub' ($code.Count -eq 1 -and $def.Count -eq 1 -and $def[0] -lt $code[0])
  $statusWrite = @($ast.FindAll({ $args[0] -is [Management.Automation.Language.HashtableAst] -and @($args[0].KeyValuePairs | ForEach-Object { $_.Item1.Extent.Text }) -contains 'exit' -and @($args[0].KeyValuePairs | ForEach-Object { $_.Item1.Extent.Text }) -contains 'started' }, $true))
  $nonceRead = $ast.Find({ $args[0] -is [Management.Automation.Language.AssignmentStatementAst] -and $args[0].Left.Extent.Text -eq '$nonce' -and $args[0].Right.Extent.Text -match 'ReadAllText\(\$Invocation\)' }, $true)
  Case 'the service status carries the nonce it read from the anchor' ($statusWrite.Count -eq 1 -and $nonceRead -and
    @($statusWrite[0].KeyValuePairs | Where-Object { $_.Item1.Extent.Text -eq 'invocation' -and $_.Item2.Extent.Text -eq '$nonce' }).Count -eq 1)
  $enable = @($ast.FindAll({ $args[0] -is [Management.Automation.Language.AssignmentStatementAst] -and $args[0].Left.Extent.Text -match '\.Enabled$' -and $args[0].Right.Extent.Text -match 'true' }, $true))
  Case 'only the first run enables the task' ($enable.Count -eq 1 -and $enable[0].Extent.StartOffset -gt $ast.Find({ $args[0] -is [Management.Automation.Language.FunctionDefinitionAst] -and $args[0].Name -eq 'Invoke-FirstRun' }, $true).Extent.StartOffset -and $enable[0].Extent.EndOffset -lt $ast.Find({ $args[0] -is [Management.Automation.Language.FunctionDefinitionAst] -and $args[0].Name -eq 'Invoke-FirstRun' }, $true).Extent.EndOffset)

  # --- Task Scheduler lookups -------------------------------------------------------------
  $sched = New-Object -ComObject Schedule.Service
  $sched.Connect()
  $nf = try { $sched.GetFolder('\no-such-folder-' + [guid]::NewGuid()); $false } catch { Test-NotFound $_ }
  Case 'a missing task folder is recognised as absent' ($nf)
  $nt = try { $sched.GetFolder('\').GetTask('no-such-task-' + [guid]::NewGuid()); $false } catch { Test-NotFound $_ }
  Case 'a missing task is recognised as absent' ($nt)
  $denied = try { throw (New-Object UnauthorizedAccessException('denied')) } catch { Test-NotFound $_ }
  Case 'access denied is not mistaken for absence' (-not $denied)

  # --- The anchor, checked before any write or removal (Codex disposition 2026-12-02, 1) ----
  $rsd = New-Security $true $Me "$SY=FullControl", "$BA=FullControl", "$Me=FullControl"
  $ssd = New-Security $false $Me "$SY=FullControl", "$BA=FullControl", "$Me=Read"
  $anc = { param($r) Get-Anchor $r "$r\account.sid" $rsd $ssd }
  Case 'no root: nothing recorded' ($null -eq (& $anc "$t\anchor"))
  [void](New-Item -ItemType Directory "$t\anchor")
  Case 'a root of that name this setup did not make is refused, not adopted or removed' (Throws { & $anc "$t\anchor" } '*this setup did not make it*')
  [IO.Directory]::Delete("$t\anchor")
  [void][IO.Directory]::CreateDirectory("$t\anchor", $rsd)
  Case 'a root this setup made, before the account: recorded as none' ('' -ceq (& $anc "$t\anchor"))
  Write-Secret "$t\anchor\account.sid" ([Text.Encoding]::ASCII.GetBytes('S-1-5-21-1-2-3-1001')) $ssd
  Case 'the recorded SID is read through the root' ((& $anc "$t\anchor") -ceq 'S-1-5-21-1-2-3-1001')
  cmd /c mklink /j "$t\anchorlink" "$t\anchor" | Out-Null
  Case 'a root reached through a junction is refused' (Throws { & $anc "$t\anchorlink" } '*this setup did not make it*')
  [void][IO.Directory]::CreateDirectory("$t\anchor2", $rsd)
  Write-Secret "$t\anchor2\account.sid" ([Text.Encoding]::ASCII.GetBytes($BA)) $ssd
  Case 'an anchor naming a non-account SID is refused' (Throws { & $anc "$t\anchor2" } '*does not hold a local account SID*')
  [void][IO.Directory]::CreateDirectory("$t\anchor3", $rsd)
  [IO.File]::WriteAllText("$t\anchor3\account.sid", 'S-1-5-21-1-2-3-1001')
  Case 'an anchor file with another descriptor is refused' (Throws { & $anc "$t\anchor3" } '*expected owner and ACL*')

  # --- The registered task, read back before enabling (Codex disposition, 2) -----------------
  $exe = "$([Environment]::GetFolderPath('System'))\WindowsPowerShell\v1.0\powershell.exe"
  $argv = '-NoProfile -NonInteractive -EncodedCommand QQBCAEMA'
  $sys = [Environment]::GetFolderPath('System')
  function New-Def([scriptblock]$change = {}) {
    $d = $sched.NewTask(0)
    $d.Principal.UserId = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $d.Principal.LogonType = 1; $d.Principal.RunLevel = 0
    $x = $d.Actions.Create(0); $x.Path = $exe; $x.Arguments = $argv; $x.WorkingDirectory = $sys
    & $change $d $x
    $d
  }
  Case 'the built task reads back as built' ($null -eq (Test-TaskDefinition (New-Def) $Me $exe $argv $sys))
  Case 'a task given by SID reads back as built' ($null -eq (Test-TaskDefinition (New-Def { param($d) $d.Principal.UserId = $Me }) $Me $exe $argv $sys))
  foreach ($bad in @(
      @('another principal', { param($d) $d.Principal.UserId = 'S-1-5-18' }, '*runs as S-1-5-18'),
      @('an elevated run level', { param($d) $d.Principal.RunLevel = 1 }, '*run level 1*'),
      @('another logon type', { param($d) $d.Principal.LogonType = 3 }, '*logon type 3'),
      @('other arguments', { param($d, $x) $x.Arguments = $argv + 'A' }, '*action*'),
      @('another program', { param($d, $x) $x.Path = "$sys\cmd.exe" }, '*action*'),
      @('a program differing only in case', { param($d, $x) $x.Path = $exe.ToUpper() }, '*action*'),
      @('another working directory', { param($d, $x) $x.WorkingDirectory = $env:TEMP }, '*action*'),
      @('a second action', { param($d) $y = $d.Actions.Create(0); $y.Path = $exe }, '*action*'),
      @('a trigger', { param($d) [void]$d.Triggers.Create(1) }, '*trigger*'))) {
    Case "a registered task with $($bad[0]) is not enabled" ([string](Test-TaskDefinition (New-Def $bad[1]) $Me $exe $argv $sys) -like $bad[2])
  }

  # --- The first run: disabled again on any failure, bound to this invocation (Codex, 3) ----
  [void](New-Item -ItemType Directory "$t\rcpt")
  $stat = "$t\rcpt\last-run.json"; $rbk = "$t\rcpt\app-readback.json"
  function New-StubTask([string]$nonce = 'n1', [int]$exit = 0, [int]$result = 0, [string]$rb = '{"problems": []}', [switch]$fails, [switch]$earlier, [switch]$silent) {
    $k = [pscustomobject]@{ Enabled = $false; LastTaskResult = $result; LastRunTime = [datetime]::MinValue
      Spec = @{ body = "{`"invocation`": `"$nonce`", `"issuer`": `"abc`", `"repo`": `"o/r`", `"exit`": $exit}"; rb = $rb; fails = [bool]$fails; earlier = [bool]$earlier; silent = [bool]$silent } }
    $k | Add-Member ScriptMethod Run {
      if ($this.Spec.fails) { throw 'the scheduler refused' }
      $this.LastRunTime = if ($this.Spec.earlier) { (Get-Date).AddMinutes(-5) } else { Get-Date }
      if ($this.Spec.silent) { return }
      [IO.File]::WriteAllText($stat, $this.Spec.body); [IO.File]::WriteAllText($rbk, $this.Spec.rb)
    }
    $k | Add-Member ScriptMethod GetInstances { , @() }
    $k
  }
  $k = New-StubTask
  $st = Invoke-FirstRun $k $stat $rbk 'n1' 'abc' 'o/r' 0.05
  Case 'a first run that succeeds leaves the task enabled' ($k.Enabled -and $st.exit -eq 0)
  [IO.File]::WriteAllText($stat, '{"invocation": "n1", "issuer": "abc", "repo": "o/r", "exit": 0}')
  foreach ($bad in @(
      @('a status left by an earlier run', @{ silent = $true }, '*no status from this run'),
      @('a status for another invocation', @{ nonce = 'n0' }, '*no status from this run'),
      @('a run started before this setup', @{ earlier = $true }, '*no status from this run'),
      @('a task result that differs from the status', @{ result = 1 }, '*ended with 1*'),
      @('an issuer failure', @{ exit = 2; result = 2 }, '*issuer failed*'),
      @('a scope readback with problems', @{ rb = '{"problems": ["extra permission"]}' }, '*readback found problems'),
      @('a scheduler that will not start it', @{ fails = $true }, '*scheduler refused*'))) {
    $spec = $bad[1]
    $k = New-StubTask @spec
    Case "$($bad[0]): refused and the task disabled again" ((Throws { Invoke-FirstRun $k $stat $rbk 'n1' 'abc' 'o/r' 0.05 } $bad[2]) -and -not $k.Enabled)
  }

  # --- The task's descriptor -----------------------------------------------------------------
  $a = 'S-1-5-21-9-9-9-1000'
  $ok = { param($s) $null -eq (Test-TaskSd $s $a) }
  Case 'the intended task descriptor is accepted' (& $ok "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)")
  Case 'the form the scheduler stored in a probe (mapped rights, PAI) is accepted' (& $ok "O:BAD:PAI(A;;FA;;;SY)(A;;FA;;;BA)(A;;0x1200a9;;;$a)")
  Case 'generic rights are accepted' (& $ok "O:BAD:P(A;;GA;;;SY)(A;;GA;;;BA)(A;;GRGX;;;$a)")
  foreach ($bad in @(
      @('owned by the agent', "O:$($a)D:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('owned by SYSTEM', "O:SYD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('unprotected', "O:BAD:(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('agent may write', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FA;;;$a)"),
      @('agent read only, cannot start', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FR;;;$a)"),
      @('a repeated agent grant', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;FRFX;;;$a)"),
      @('a second agent grant', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;GW;;;$a)"),
      @('a conditional agent grant', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(XA;;FRFX;;;$a;(Member_of {SID(BA)}))"),
      @('a grant to Users', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;FR;;;BU)"),
      @('a grant to the run-as account', "O:BAD:P(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)(A;;FA;;;S-1-5-21-9-9-9-1001)"),
      @('a deny entry', "O:BAD:P(D;;FA;;;SY)(A;;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('inheritance flags', "O:BAD:P(A;OICI;FA;;;SY)(A;;FA;;;BA)(A;;FRFX;;;$a)"),
      @('Administrators missing', "O:BAD:P(A;;FA;;;SY)(A;;FRFX;;;$a)"))) {
    Case "a task descriptor with $($bad[0]) is refused" (-not (& $ok $bad[1]))
  }
} finally {
  Remove-Item Env:GIT_WORK_TREE -ErrorAction SilentlyContinue
  foreach ($j in "$t\junction", "$t\tree\sub\link") { if (Test-Path $j) { cmd /c rmdir $j | Out-Null } }
  Remove-Item -Recurse -Force $t -ErrorAction SilentlyContinue
}
if ($failed) { exit 1 }

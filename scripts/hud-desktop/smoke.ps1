# Run with pwsh -NoProfile -STA -File result/smoke.ps1 against a fresh, open test session.
# One continuous session in five parts, by clicking and typing, with a picture of the session at each change.
# Written by Codex for HUD 4.4.0 (smoke-4.4.0.ps1); this copy works the later panel. An agent other than Claude runs it.
[CmdletBinding()]
param([ValidateSet('Probe','All','Short','1','2','3','4','5','Resumed','Check')][string]$Step = 'All')

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class SmokeDesktop {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] public static extern void SwitchToThisWindow(IntPtr window, bool altTab);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int w, int h, uint flags);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint x, uint y, int data, UIntPtr extra);
    [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr window);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int how);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] public static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);
}
'@
[void][SmokeDesktop]::SetProcessDpiAwarenessContext([IntPtr](-4))

$root = Split-Path $PSScriptRoot
$run = Get-Content -Raw -LiteralPath (Join-Path $root run.json) | ConvertFrom-Json
$u = [System.Windows.Automation.AutomationElement]
$ct = [System.Windows.Automation.ControlType]
$pc = [System.Windows.Automation.PropertyCondition]
$all = [System.Windows.Automation.Condition]::TrueCondition
$walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
$textCondition = $pc::new($u::ControlTypeProperty, $ct::Text)
# The panel's words. When the panel changes them, change them here.
$keep = 'Keep in Log'
$draftButton = 'Draft for Claude'
$sendButton = 'Send'
$withdrawButton = 'Withdraw Memory'
$nothingSent = 'Nothing sent'
$drafted = 'Draft, not sent'
$approved = 'Approved . applies on your next message'
$active = 'Active in Claude since \d\d:\d\d'
$changed = 'Your unsent draft'
$leaving = 'Withdrawn . leaves with your next message'
$gone = "No longer in Claude's instructions"
$unverified = 'Previous Memory unverified'
$askSend = 'Memory for Claude:'
$askWithdraw = 'Take these instructions away from Claude'
$copyWords = 'In your prompt|Added after what was in your prompt|Copy the text and paste it there'
$routeOn = 'Auto-route is on. Turn it off'
$routeOff = 'Auto-route is off. Turn it on'
# What it types. check-run.mjs looks for the same words.
$first = 'HERON first at speed'
$next = 'EGRET straight after Enter'
$use = 'PELICAN ask about refunds'
$rule = 'end each reply with CRANE'
$never = 'line never sent'
$stay = 'sign each reply SWIFT'
$myDraft = 'my own draft'
$ok = 'Reply with only the word ok'
$labelName = $null

# The label can be missing for a moment while the app draws, so one empty look is not an answer.
function Read-Label {
    foreach ($try in 1..6) {
        $found = @(Find-Label)
        if ($found.Count) { break }
        Start-Sleep -Milliseconds 500
    }
    if ($found.Count -ne 1) { throw "NOT REACHABLE. TEST SESSION text count is $($found.Count)." }
    if ($labelName -and $found[0].Element.Current.Name -cne $labelName) {
        throw 'NOT REACHABLE. Session identity changed.'
    }
    $found[0]
}

function Find-Label {
    @(foreach ($process in Get-Process -Name Claude) {
        $handle = $process.MainWindowHandle
        if ($handle -eq [IntPtr]::Zero) { continue }
        $window = $u::FromHandle($handle)
        foreach ($element in $window.FindAll('Descendants', $textCondition)) {
            if ($element.Current.Name -clike 'TEST SESSION*') {
                @{ Element = $element; Handle = $handle; Desktop = $process.MainModule.FileVersionInfo.ProductVersion }
            }
        }
    })
}

# Windows can refuse a script that asks for the front, unless that script made the last input. So it first taps a key that does
# nothing (0xFF). Nothing is typed or pictured until Claude is there.
function Show-Claude {
    if ([SmokeDesktop]::IsIconic($sessionHandle)) { [void][SmokeDesktop]::ShowWindow($sessionHandle, 9); Start-Sleep -Milliseconds 500 }
    foreach ($try in 1..3) {
        if ([SmokeDesktop]::GetForegroundWindow() -eq $sessionHandle) { return }
        [SmokeDesktop]::keybd_event(0xFF, 0, 0, [UIntPtr]::Zero)
        [SmokeDesktop]::keybd_event(0xFF, 0, 2, [UIntPtr]::Zero)
        [void][SmokeDesktop]::SetForegroundWindow($sessionHandle)
        Start-Sleep -Milliseconds 300
        if ([SmokeDesktop]::GetForegroundWindow() -eq $sessionHandle) { return }
        [SmokeDesktop]::SwitchToThisWindow($sessionHandle, $true)
        Start-Sleep -Milliseconds 500
    }
    if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) { throw 'Claude is not the foreground window. Click it once and start again.' }
}

function Find-Control($scope, $type, [string]$name, [int]$index = 0) {
    $condition = [System.Windows.Automation.AndCondition]::new(
        $pc::new($u::ControlTypeProperty, $type),
        $pc::new($u::NameProperty, $name))
    if ($index -eq 0) { return $scope.FindFirst('Descendants', $condition) }
    $results = $scope.FindAll('Descendants', $condition)
    if ($results.Count -gt $index) { $results[$index] }
}

# The panel's one text field. The app names it, and that name can change, so it is found as the edit that is not the message box.
function Find-Field($scope) {
    $scope.FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::Edit)) |
        Where-Object { $_.Current.Name -cne 'Prompt' } | Select-Object -First 1
}

function Read-TerminalText($scope) {
    @($scope.FindAll('Descendants', $textCondition) | ForEach-Object { $_.Current.Name.Trim() })
}

$identity = Read-Label
$labelName = $identity.Element.Current.Name
$sessionHandle = $identity.Handle
if ($labelName -notmatch '^TEST SESSION ([\w-]+) \| ([a-f0-9]{8}) \| (.+)$') { throw 'NOT REACHABLE. Invalid label.' }
$code, $prefix, $folder = $Matches[1], $Matches[2], $Matches[3]
if ($code -cne $run.nonce -or [IO.Path]::GetFullPath($folder) -ne $root) {
    throw 'NOT REACHABLE. Run code or folder mismatch.'
}
$startFiles = @(Get-ChildItem -LiteralPath (Join-Path $root "evidence/$code") -File -Filter "*-$prefix-start.json")
# A resumed session writes a second start file.
if (!$startFiles.Count -or ($startFiles.Count -gt 1 -and $Step -notin 'Resumed','Probe','Check')) { throw 'NOT REACHABLE. Expected one matching start file.' }
$start = Get-Content -Raw -LiteralPath ($startFiles | Sort-Object Name | Select-Object -Last 1).FullName | ConvertFrom-Json
if ($start.kind -cne 'start' -or $start.session -notmatch "^(?:$prefix)[0-9a-f-]+$") {
    throw 'NOT REACHABLE. Start record does not match the label.'
}

function Read-Scope {
    $verified = Read-Label
    $script:sessionHandle = $verified.Handle
    $current = $verified.Element
    $ancestors = @()
    $binnacle = $null
    while ($current -and $current.Current.ControlType -notin @($ct::Document, $ct::Window)) {
        $ancestors += $current
        $prompt = Find-Control $current $ct::Edit 'Prompt'
        # In Desktop the panel draws no title of its own, so it is found by a heading it always shows.
        $binnacle = Find-Control $current $ct::Text 'Heads-ups'
        if ($prompt -and $binnacle) {
            $panel = $binnacle
            while ($panel -and !$panel.Equals($current)) {
                if (Find-Field $panel) { break }
                $panel = $walker.GetParent($panel)
            }
            if (!$panel -or $panel.Equals($current)) { throw 'NOT REACHABLE. Panel field is not scoped separately.' }
            return @{ Session = $current; Panel = $panel; Prompt = $prompt }
        }
        $current = $walker.GetParent($current)
    }
    foreach ($ancestor in $ancestors) {
        if (Find-Control $ancestor $ct::Edit 'Prompt') {
            $ancestor.FindAll('Descendants', $all) | ForEach-Object {
                '{0} {1}' -f $_.Current.ControlType.ProgrammaticName, $_.Current.Name | Write-Host
            }
            break
        }
    }
    throw 'NOT REACHABLE. No session ancestor contains Heads-ups and Prompt.'
}

function Format-Focus($scope, $focused) {
    if (!$focused) { return 'no focused element' }
    foreach ($element in $scope.FindAll('Descendants', $all)) {
        if ($element.Equals($focused)) { return "$($focused.Current.ControlType.ProgrammaticName) '$($focused.Current.Name)'" }
    }
    "outside the session ($($focused.Current.ControlType.ProgrammaticName))"
}

function Confirm-Focus($scope, $target) {
    if ((Read-Label).Handle -ne $sessionHandle) { throw 'Claude window changed before input.' }
    $focused = $u::FocusedElement
    if (!$focused -or !$target.Equals($focused)) {
        throw "Focus mismatch before '$($target.Current.Name)'. Focus was $(Format-Focus $scope $focused)."
    }
}

function Set-SafeFocus($scope, $target, [int]$index = 0, [scriptblock]$resolve) {
    $name = $target.Current.Name
    $type = $target.Current.ControlType
    [void](Read-Label)
    Show-Claude
    $target.SetFocus()
    Start-Sleep -Milliseconds 120
    $live = if ($resolve) { & $resolve } else { Find-Control (Read-Scope).Session $type $name $index }
    if (!$live) { throw "Focused control '$name' is no longer in the session." }
    Confirm-Focus $scope $live
    $live
}

function Send-Key($scope, $target, [string]$key) {
    Confirm-Focus $scope $target
    if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) { throw 'Claude lost foreground focus.' }
    [System.Windows.Forms.SendKeys]::SendWait($key)
    Start-Sleep -Milliseconds 120
}

function Read-Edit($element) {
    $value = $null
    if ($element.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$value)) {
        return $value.Current.Value.Trim([char[]]@(10,13,0x200B))
    }
    $text = $element.GetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern)
    $text.DocumentRange.GetText(-1).Trim([char[]]@(10,13,0x200B))
}

function Write-Edit($scope, $element, [string]$value) {
    if (Read-Edit $element) { throw "Expected empty edit '$($element.Current.Name)'." }
    $name = $element.Current.Name
    $element = Set-SafeFocus $scope $element
    $pattern = $null
    if ($element.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$pattern) -and !$pattern.Current.IsReadOnly) {
        Confirm-Focus $scope $element
        $pattern.SetValue($value)
        Start-Sleep -Milliseconds 200
    } else {
        foreach ($character in $value.ToCharArray()) { Send-Key $scope $element ([string]$character) }
    }
    $live = Find-Control (Read-Scope).Session $ct::Edit $name
    if ((Read-Edit $live) -cne $value) { throw "Text did not reach '$name'." }
}

function Invoke-Button($session, $button, [int]$index = 0, [scriptblock]$resolve) {
    $button = Set-SafeFocus $session $button $index $resolve
    $invoke = $null
    if ($button.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$invoke)) {
        Confirm-Focus $session $button
        $invoke.Invoke()
    } else {
        Send-Key $session $button ' '
    }
    Start-Sleep -Milliseconds 250
}

function Read-Panel {
    $scope = Read-Scope
    Read-TerminalText $scope.Panel | Where-Object { $_ -and $_ -notmatch '^[─◆]+$' }
}

function Wait-Panel([string]$pattern, [int]$seconds = 10) {
    $until = [DateTime]::UtcNow.AddSeconds($seconds)
    do {
        try { $lines = @(Read-Panel) }
        catch {
            if ($_.Exception.Message -cne 'NOT REACHABLE. TEST SESSION text count is 0.' -or
                [DateTime]::UtcNow -ge $until) { throw }
            Start-Sleep -Milliseconds 300
            continue
        }
        $match = @($lines | Where-Object { $_ -cmatch $pattern })
        if ($match.Count) { return $match }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $until)
    throw "Expected panel text matching $pattern. Observed: $($lines -join ' | ')"
}

function Assert-EmptyPrompt {
    if (Read-Edit (Read-Scope).Prompt) { throw 'Prompt is not empty.' }
}

function Show-PanelControls {
    $scope = Read-Scope
    foreach ($control in $scope.Panel.FindAll('Descendants', $all)) {
        if ($control.Current.ControlType -in @($ct::Text,$ct::Edit,$ct::Button)) {
            '{0} {1}' -f $control.Current.ControlType.ProgrammaticName, $control.Current.Name
        }
    }
    "Focus: $(Format-Focus $scope.Session $u::FocusedElement)"
}

function Get-Button($scope, [string]$name) {
    $button = Find-Control $scope $ct::Button $name
    if (!$button) { throw "Button '$name' is unavailable in its verified scope." }
    $button
}

function Add-MemoryDraft([string]$line) {
    $scope = Read-Scope
    $field = Find-Field $scope.Panel
    if ((Read-Edit $field) -cne $line) { Write-Edit $scope.Session $field $line }
    $scope = Read-Scope
    Invoke-Button $scope.Session (Get-Button $scope.Panel $draftButton)
    [void](Wait-Button "Remove from draft: $line")
}

function Remove-DraftLine([string]$line) {
    $scope = Read-Scope
    Invoke-Button $scope.Session (Get-Button $scope.Panel "Remove from draft: $line")
    $until = [DateTime]::UtcNow.AddSeconds(6)
    while (Find-Control (Read-Scope).Panel $ct::Button "Remove from draft: $line") {
        if ([DateTime]::UtcNow -ge $until) { throw "'$line' stayed in the draft." }
        Start-Sleep -Milliseconds 200
    }
}

function Wait-Button([string]$name, [int]$seconds = 6) {
    $until = [DateTime]::UtcNow.AddSeconds($seconds)
    do {
        $button = Find-Control (Read-Scope).Panel $ct::Button $name
        if ($button) { return $button }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $until)
    throw "Button '$name' did not appear."
}

# Every button has a name of its own and can be reached; one below the edge of a short window has to scroll into view.
function Test-Buttons {
    $scope = Read-Scope
    $names = @()
    $hidden = @()
    foreach ($button in $scope.Panel.FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::Button))) {
        $name = $button.Current.Name.Trim()
        if (!$name) { throw 'A panel button has no accessible name.' }
        if (!$button.Current.IsKeyboardFocusable) { throw "Button '$name' cannot take focus." }
        if ($button.Current.IsOffscreen) { $hidden += $name }
        $names += $name
    }
    if (!$names.Count) { throw 'The panel shows no buttons.' }
    $twins = @($names | Group-Object -CaseSensitive | Where-Object Count -gt 1 | ForEach-Object Name)
    if ($twins.Count) { throw "Buttons share a name: $($twins -join ', ')." }
    "Buttons: $($names -join ' | '). Out of view: $(if ($hidden.Count) { $hidden -join ' | ' } else { 'none' })."
}

function Read-Confirmation([string]$action, [string]$line) {
    $scope = Read-Scope
    $prefix = if ($action -ceq $sendButton) { $askSend } else { $askWithdraw }
    foreach ($group in $scope.Session.FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::Group))) {
        if (!$group.Current.Name.StartsWith($prefix) -or !$group.Current.Name.Contains($line)) { continue }
        $confirm = Find-Control $group $ct::Button $action
        $cancel = Find-Control $group $ct::Button 'Cancel'
        if ($confirm -and $cancel -and (((Read-TerminalText $group) -join ' ').Contains($line))) {
            return @{ Scope = $scope.Session; Dialog = $group; Confirm = $confirm; Cancel = $cancel }
        }
    }
}

function Open-Confirmation([string]$action, [string]$line) {
    $script:confirmationAction = $action
    $script:confirmationLine = $line
    if (Read-Confirmation $confirmationAction $line) { return }
    $scope = Read-Scope
    if (!(Find-Control $scope.Panel $ct::Button $action)) {
        [void](Set-SafeFocus $scope.Session (Find-Field $scope.Panel))
        $scope = Read-Scope
    }
    Invoke-Button $scope.Session (Get-Button $scope.Panel $action)
    $until = [DateTime]::UtcNow.AddSeconds(6)
    do {
        if (Read-Confirmation $confirmationAction $line) { return }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $until)
    throw "Expected Binnacle '$confirmationAction' confirmation with the Memory line."
}

function Choose-Confirmation([string]$choice) {
    $dialog = Read-Confirmation $confirmationAction $confirmationLine
    if (!$dialog) { throw 'Binnacle confirmation is no longer present.' }
    $button = if ($choice -ceq 'Cancel') { $dialog.Cancel } else { $dialog.Confirm }
    Invoke-Button $dialog.Scope $button 0 {
        $liveDialog = Read-Confirmation $confirmationAction $confirmationLine
        if ($liveDialog) {
            if ($choice -ceq 'Cancel') { $liveDialog.Cancel } else { $liveDialog.Confirm }
        }
    }
    $until = [DateTime]::UtcNow.AddSeconds(6)
    do {
        if (!(Read-Confirmation $confirmationAction $confirmationLine)) { return }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $until)
    throw 'Binnacle confirmation did not close.'
}

function Submit-Prompt([string]$message) {
    $scope = Read-Scope
    Write-Edit $scope.Session $scope.Prompt $message
    $scope = Read-Scope
    Send-Key $scope.Session $scope.Prompt '{ENTER}'
    $until = [DateTime]::UtcNow.AddSeconds(6)
    do {
        if (!(Read-Edit (Read-Scope).Prompt)) { return }
        Start-Sleep -Milliseconds 200
    } while ([DateTime]::UtcNow -lt $until)
    throw 'Prompt did not clear after Enter.'
}

function Press([string]$name) {
    [void](Wait-Button $name)
    $scope = Read-Scope
    Invoke-Button $scope.Session (Get-Button $scope.Panel $name)
}

function Find-Button([string]$like) {
    (Read-Scope).Panel.FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::Button)) |
        Where-Object { $_.Current.Name -clike $like } | Select-Object -Last 1
}

$script:failures = 0
function Check([bool]$good, [string]$what) {
    if (!$good) { $script:failures++ }
    "$(if ($good) { 'PASS' } else { 'FAIL' })  $what"
}

# One key after another at the pace of a very fast typist. The window is checked before each key.
function Send-Paced([string]$keys) {
    foreach ($key in [regex]::Matches($keys, '\{[A-Z]+\}|.')) {
        if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) { throw 'Claude lost foreground focus.' }
        [System.Windows.Forms.SendKeys]::SendWait($key.Value)
        Start-Sleep -Milliseconds 15
    }
    Start-Sleep -Milliseconds 900
}

# To the panel's field. Its focus is checked before the first key only: a check takes longer than a fast typist's next
# letter, and the point is to lose none of them. A burst has at most one {ENTER}.
function Send-Burst([string]$keys) {
    $scope = Read-Scope
    $field = Set-SafeFocus $scope.Session (Find-Field $scope.Panel) 0 { Find-Field (Read-Scope).Panel }
    Confirm-Focus $scope.Session $field
    Send-Paced $keys
}

# Letters only, to wherever the focus is after a press, as a person who types straight on would.
function Send-Letters([string]$letters) {
    $before = Format-Focus (Read-Scope).Session $u::FocusedElement
    if ($before -match '^outside|^no focused') { throw "Focus left the session: $before" }
    Send-Paced $letters
}

function Read-Field { Read-Edit (Find-Field (Read-Scope).Panel) }
function Read-Message { Read-Edit (Read-Scope).Prompt }
function Test-Log([string]$text) { ((Read-Panel) -join "`n") -cmatch [regex]::Escape($text) }

function Clear-Edit([scriptblock]$which) {
    $scope = Read-Scope
    $live = Set-SafeFocus $scope.Session (& $which) 0 $which
    Send-Key $scope.Session $live '^a'
    Send-Key $scope.Session $live '{DEL}'
}

function Add-Thought([string]$text) {
    Send-Burst $text
    Press $keep
    [void](Wait-Panel ([regex]::Escape($text)))
    Test-AfterKeep $text
}

# Every keep, not only the first: on 2026-12-24 every other one left its text in the field, and the button kept the keys.
function Test-AfterKeep([string]$text) {
    Start-Sleep -Milliseconds 400
    $field = Read-Field
    $at = Format-Focus (Read-Scope).Session $u::FocusedElement
    # The picture comes before anything here empties the field, so it shows what the panel did.
    if ($field) { Save-SessionPicture "not emptied $text"; Start-Sleep -Seconds 2; "  2 seconds later: '$(Read-Field)'" }
    Check (!$field) "after '$text' was kept the field is empty (seen: '$field')"
    Check ($at -match 'Edit' -and $at -notmatch "'Prompt'") "and the keys are back in it (focus: $at)"
    if ($field) { Clear-Edit { Find-Field (Read-Scope).Panel } }
}

# After a part that stopped early: no text left in the field or the message box, and no list open. Sends nothing.
function Reset-Session {
    if ($confirmationAction -and (Read-Confirmation $confirmationAction $confirmationLine)) { Choose-Confirmation 'Cancel' }
    Wait-Idle
    if (Read-Message) { Clear-Edit { (Read-Scope).Prompt } }
    if (Read-Field) { Clear-Edit { Find-Field (Read-Scope).Panel } }
    foreach ($name in 'Close Log','Close Heads-ups') { if (Find-Button $name) { Press $name } }
}

# Claude is at work while the message box offers a way to stop it.
function Test-Busy {
    [bool]((Read-Scope).Session.FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::Button)) |
        Where-Object { $_.Current.Name -match '^(Stop|Interrupt|Cancel response)' })
}

function Wait-Idle([int]$seconds = 180) {
    $until = [DateTime]::UtcNow.AddSeconds($seconds)
    $quiet = 0
    while ($quiet -lt 4 -and [DateTime]::UtcNow -lt $until) {
        Start-Sleep -Seconds 1
        $quiet = if (Test-Busy) { 0 } else { $quiet + 1 }
    }
}

function Send-Claude([string]$message) {
    Submit-Prompt $message
    Start-Sleep -Seconds 3
    Wait-Idle
}

$jobsFile = Join-Path $root 'jobs.json'
$jobs = if (Test-Path -LiteralPath $jobsFile) { @(Get-Content -Raw -LiteralPath $jobsFile | ConvertFrom-Json) } else { @() }
$script:job = 0
# How many heads-ups the panel counts, and how many of them it calls not sent.
function Read-Notes {
    $text = (Read-Panel) -join "`n"
    if ($text -match '(\d+) of (\d+) not sent') { return @{ All = [int]$Matches[2]; Held = [int]$Matches[1] } }
    if ($text -match '(\d+) this session') { return @{ All = [int]$Matches[1]; Held = 0 } }
    @{ All = 0; Held = 0 }
}

# Gives Claude small jobs until its side agent has a new note. It looks again only some minutes after its last one.
function Wait-HeadsUp([int]$had, [int]$minutes = 12) {
    $until = [DateTime]::UtcNow.AddMinutes($minutes)
    while ([DateTime]::UtcNow -lt $until) {
        for ($i = 0; $i -lt 20; $i++) {
            if ((Read-Notes).All -gt $had) { Wait-Idle; return $true }
            Start-Sleep -Seconds 1
        }
        Wait-Idle
        if ((Read-Notes).All -gt $had) { return $true }
        $script:job++
        Submit-Prompt $jobs[$script:job % $jobs.Count]
        Start-Sleep -Seconds 40
    }
    $false
}

function Invoke-Wheel([int]$clicks) {
    # Only the part on screen: in a short window the panel's box starts above the window, and a pointer up there scrolls nothing.
    $scope = Read-Scope
    $box = [System.Windows.Rect]::Intersect($scope.Panel.Current.BoundingRectangle, $scope.Session.Current.BoundingRectangle)
    if ($box.IsEmpty -or $box.Height -lt 40) { throw 'The panel is not on screen, so the wheel has nowhere to turn.' }
    if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) { throw 'Claude lost foreground focus.' }
    [void][SmokeDesktop]::SetCursorPos([int]($box.Left + $box.Width / 2), [int]($box.Top + $box.Height / 2))
    for ($i = 0; $i -lt [Math]::Abs($clicks); $i++) {
        [SmokeDesktop]::mouse_event(0x0800, 0, 0, 120 * [Math]::Sign($clicks), [UIntPtr]::Zero)
        Start-Sleep -Milliseconds 60
    }
    Start-Sleep -Milliseconds 500
}

# Can a person bring it into view with the wheel, all of it and all of them at once? The app counts one with a sliver in view
# as on screen, so a cut one passed at 1000 by 600 on 2026-12-25. Part 5 looks at full size first: that says how tall each is.
$script:tall = @{}
# The part of the window the panel is seen through: the nearest box around it that scrolls, or else the session's own.
function Get-View {
    $scope = Read-Scope
    $view = $scope.Session.Current.BoundingRectangle
    for ($box = $scope.Panel; $box -and !$box.Equals($scope.Session); $box = $walker.GetParent($box)) {
        if ($box.GetCurrentPropertyValue($u::IsScrollPatternAvailableProperty)) { return [System.Windows.Rect]::Intersect($view, $box.Current.BoundingRectangle) }
    }
    $view
}
function Test-Whole($element) {
    if (!$element -or $element.Current.IsOffscreen) { return $false }
    $box = $element.Current.BoundingRectangle
    $name = "$($element.Current.ControlType.ProgrammaticName) $($element.Current.Name)"
    if ($box.Height -gt [double]$script:tall[$name]) { $script:tall[$name] = $box.Height }
    $view = Get-View
    $box.Height -ge 0.95 * $script:tall[$name] -and $box.Top -ge $view.Top -and $box.Bottom -le $view.Bottom
}
function Test-Reach([scriptblock]$what) {
    foreach ($way in @(0, 40) + @(-2) * 30) {
        if ($way) { Invoke-Wheel $way }
        $parts = @(& $what)
        $whole = 0
        foreach ($part in $parts) { if (Test-Whole $part) { $whole++ } }
        if ($whole -and $whole -eq $parts.Count) { return $true }
    }
    $false
}
# The whole box a thought is written in: the field and both of its buttons.
function Find-Composer {
    $panel = (Read-Scope).Panel
    $field = Find-Field $panel
    if (!$field) { throw 'The panel shows no field.' }
    $field
    Get-Button $panel $keep
    Get-Button $panel $draftButton
}

function Find-Text([string]$text) {
    (Read-Scope).Panel.FindAll('Descendants', $textCondition) | Where-Object { $_.Current.Name.Contains($text) } | Select-Object -Last 1
}

$script:pictures = 0
function Save-SessionPicture([string]$name) {
    $script:pictures++
    $file = '{0}-{1:00}-{2}.png' -f $Step.ToLower(), $script:pictures, ($name.ToLower() -replace '[^a-z0-9]+', '-')
    Start-Sleep -Milliseconds 400
    Add-Type -AssemblyName System.Drawing
    $scope = Read-Scope
    $bounds = $scope.Session.Current.BoundingRectangle
    $rectangle = [Drawing.Rectangle]::new([int][Math]::Ceiling($bounds.Left), [int][Math]::Ceiling($bounds.Top),
        [int][Math]::Floor($bounds.Width), [int][Math]::Floor($bounds.Height))
    Show-Claude
    $screen = [Windows.Forms.Screen]::FromHandle($sessionHandle)
    $rectangle = [Drawing.Rectangle]::Intersect($rectangle, $screen.Bounds)
    if ($rectangle.Width -lt 1 -or $rectangle.Height -lt 1) {
        throw "The session and its screen do not overlap. Session: $bounds. Screen: $($screen.Bounds)."
    }
    $picture = [Drawing.Bitmap]::new($rectangle.Width, $rectangle.Height)
    $graphics = [Drawing.Graphics]::FromImage($picture)
    try {
        $graphics.CopyFromScreen($rectangle.Location, [Drawing.Point]::Empty, $rectangle.Size)
        $picture.Save((Join-Path $PSScriptRoot $file), [Drawing.Imaging.ImageFormat]::Png)
        "  picture $file"
    } finally {
        $graphics.Dispose()
        $picture.Dispose()
    }
}

if ($Step -eq 'Probe') {
    "Desktop $($identity.Desktop). Claude Code $($start.engine.version)."
    Show-PanelControls
    "Prompt length: $((Read-Edit (Read-Scope).Prompt).Length)"
    (Read-Scope).Session.FindAll('Descendants', $all) | Where-Object {
        $_.Current.Name -match 'Cancel|Memory for Claude|Take these instructions|^\s*Send\s*$|Withdraw|MEMORY-LINE'
    } | ForEach-Object {
        "$($_.Current.ControlType.ProgrammaticName) '$($_.Current.Name)' $($_.Current.IsKeyboardFocusable)"
    }
    Save-SessionPicture 'probe'
    return
}
if ($Step -in 'All','Short','1') {
    if (!((Read-Panel) -cmatch $nothingSent) -or (Read-Panel) -cnotcontains 'empty') { throw 'It starts in a new session with empty Memory and Log.' }
    if (!$jobs.Count) { throw 'jobs.json is missing. Lay the folder out with new-run.mjs --candidate.' }
    Assert-EmptyPrompt
}
$parts = if ($Step -eq 'All') { '1','2','3','4','5','Check' } elseif ($Step -eq 'Short') { '1','3','5' } else { $Step }
foreach ($part in $parts) {
    "== $part"
    try { switch ($part) {
        '1' {
            Test-Buttons
            if (Find-Button $routeOn) { Press $routeOn }
            Check ([bool](Wait-Button $routeOff)) 'Auto-route is OFF, and its button says what a press does'
            Save-SessionPicture 'start'
            Submit-Prompt $jobs[0]
            Start-Sleep -Seconds 3
            "Claude working while the thoughts are typed: $(Test-Busy)"
            Send-Burst "$first{ENTER}$next"
            $field = Read-Field
            "Expected in the field: '$next'. Seen: '$field'. In the message box: '$(Read-Message)'."
            if ((Test-Log $first) -and $field -cne "$first$next") {
                Check ($field -ceq $next) 'typing straight on after Enter: every letter of the next thought is in the field'
            } else {
                'Enter does not keep a thought here, so the same is done with the button.'
                Clear-Edit { Find-Field (Read-Scope).Panel }
                Send-Burst $first
                Press $keep
                Send-Letters $next
                $field = Read-Field
                "Expected in the field: '$next'. Seen: '$field'. Focus: $(Format-Focus (Read-Scope).Session $u::FocusedElement)."
                Check ($field -ceq $next) 'typing straight on after Keep in Log: every letter of the next thought is in the field'
            }
            Check (!(Read-Message)) 'no letter reached the message box'
            Save-SessionPicture 'typed straight on'
            if (Read-Message) { Clear-Edit { (Read-Scope).Prompt } }
            if ((Read-Field) -cne $next) { Clear-Edit { Find-Field (Read-Scope).Panel }; Send-Burst $next }
            Press $keep
            [void](Wait-Panel ([regex]::Escape($next)))
            Test-AfterKeep $next
            Check ((Test-Log $first) -and (Test-Log $next)) 'both thoughts are in the Log, letter for letter'
            Save-SessionPicture 'two thoughts kept'
        }
        '2' {
            Add-Thought $use
            $scope = Read-Scope
            Write-Edit $scope.Session $scope.Prompt $myDraft
            Press 'Review Log'
            Save-SessionPicture 'reviewing'
            Press "Actions: $use"
            Press 'Copy to prompt'
            $said = @(Wait-Panel $copyWords) -join ' | '
            $message = Read-Message
            "Panel: '$said'. Message box: '$message'."
            $filled = $message.Contains($use)
            Check ($message.StartsWith($myDraft)) 'the draft that was there is still there'
            Check ($filled -eq ($said -notmatch 'Copy the text')) 'the panel says what really happened to your prompt'
            if (!$filled) { Check ([bool](Wait-Button 'Copy text')) 'the app did not take it, and Copy text is offered' }
            Save-SessionPicture 'copied to the prompt'
            Press 'Mark handled'
            Check ([bool](Wait-Button 'Undo handled')) 'marked handled, and Undo is offered'
            Save-SessionPicture 'marked handled'
            Press 'Undo handled'
            Check ([bool](Wait-Button 'Mark handled')) 'Undo brings it back'
            Save-SessionPicture 'undone'
            Press 'Close Log'
            Wait-Idle
            Check ((Read-Message) -ceq $message) 'nothing was sent or changed in the message box while you did that'
            if (!$filled) { Clear-Edit { (Read-Scope).Prompt }; $scope = Read-Scope; Write-Edit $scope.Session $scope.Prompt $use }
            $scope = Read-Scope
            $live = Set-SafeFocus $scope.Session $scope.Prompt
            Send-Key $scope.Session $live '{ENTER}'
            Start-Sleep -Seconds 3
            Wait-Idle
            Check (!(Read-Message)) 'you send it yourself'
            Save-SessionPicture 'sent by you'
        }
        '3' {
            Add-MemoryDraft $rule
            Check ([bool](Wait-Panel $drafted)) 'a drafted line says it is not sent'
            Save-SessionPicture 'drafted'
            Open-Confirmation $sendButton $rule
            Save-SessionPicture 'Send asks'
            Choose-Confirmation 'Cancel'
            Check ([bool](Wait-Panel $drafted)) 'cancel leaves it a draft'
            Save-SessionPicture 'cancelled'
            Send-Claude $ok
            Open-Confirmation $sendButton $rule
            Choose-Confirmation $sendButton
            Check ([bool](Wait-Panel $approved)) 'approved says it applies on your next message'
            Save-SessionPicture 'approved'
            Send-Claude 'Say hello'
            Check ([bool](Wait-Panel $active 30)) 'after your message it says Active in Claude'
            Save-SessionPicture 'active'
            Add-MemoryDraft $never
            Check ([bool](Wait-Panel $changed)) 'a new line is shown apart, as your unsent draft'
            Save-SessionPicture 'active beside an unsent draft'
            Remove-DraftLine $never
            "Focus after removing a line: $(Format-Focus (Read-Scope).Session $u::FocusedElement)"
            Check ([bool](Wait-Panel $active) -and !((Read-Panel) -cmatch $changed)) 'removing that line leaves the live one alone'
            Open-Confirmation $withdrawButton $rule
            Save-SessionPicture 'Withdraw asks'
            Choose-Confirmation $withdrawButton
            Check ([bool](Wait-Panel $leaving)) 'withdrawn says it leaves with your next message'
            Save-SessionPicture 'withdrawn'
            Send-Claude $ok
            Check ([bool](Wait-Panel $gone 30)) 'and then that it is gone'
            Save-SessionPicture 'gone'
        }
        '4' {
            Press $routeOff
            Check ([bool](Wait-Button $routeOn)) 'Auto-route turns ON'
            Save-SessionPicture 'Auto-route ON'
            Press $routeOn
            Check ([bool](Wait-Button $routeOff)) 'and OFF again'
            # Desktop 20.3155.1 ran the side agent in none of 145 requests, with it turned on. Two minutes tell whether that changed.
            if (!(Read-Notes).All -and !(Wait-HeadsUp 0 2)) { 'NOT RUN  delivery of a heads-up: Claude Code offered none in this app'; break }
            Check ((Read-Notes).Held -ge 1) 'with Auto-route OFF a real heads-up waits, and the panel says not sent'
            Save-SessionPicture 'heads-up held'
            Press 'Open Heads-ups'
            Save-SessionPicture 'heads-up opened'
            $name = (Find-Button 'Hand to Claude:*').Current.Name
            Press $name
            Start-Sleep -Seconds 3
            Wait-Idle
            Check (!(Find-Button $name)) 'handed over, it cannot be sent a second time'
            Save-SessionPicture 'handed over'
            if (!(Read-Notes).Held -and !(Wait-HeadsUp (Read-Notes).All)) { Check $false 'a second real heads-up arrived'; break }
            Save-SessionPicture 'second heads-up held'
            $waiting = Find-Button 'Hand to Claude:*'
            Check ([bool]$waiting) 'the second one waits too'
            $line = $waiting.Current.Name.Substring('Hand to Claude: '.Length)
            Press $routeOff
            Check ([bool](Wait-Button $routeOn)) 'Auto-route turns ON with a note waiting'
            Save-SessionPicture 'Auto-route ON with a note waiting'
            Start-Sleep -Seconds 5
            Send-Claude $ok
            Check ([bool](Find-Button "Hand to Claude: $line")) 'the one that waited is still not sent, after turning ON and after your next message'
            Press "Dismiss: $line"
            Start-Sleep -Seconds 1
            Check (!(Find-Button "Hand to Claude: $line")) 'dismissed, it can no longer be sent'
            Save-SessionPicture 'dismissed'
            if (!(Wait-HeadsUp (Read-Notes).All)) { Check $false 'a third real heads-up arrived'; break }
            Check ((Read-Notes).Held -eq 0) 'with Auto-route ON the next one goes to Claude by itself'
            Save-SessionPicture 'sent by itself'
            if (Find-Button 'Close Heads-ups') { Press 'Close Heads-ups' }
        }
        '5' {
            for ($i = 1; $i -le 14; $i++) { Add-Thought ('thought number {0:00}' -f $i) }
            Press 'Review Log'
            Save-SessionPicture 'long Log'
            $window = $u::FromHandle($sessionHandle).Current.BoundingRectangle
            $zoomed = [SmokeDesktop]::IsZoomed($sessionHandle)
            try {
                foreach ($size in @(0, 0), @(1500, 700), @(1000, 600)) {
                    if ($size[0]) {
                        if ($zoomed) { [void][SmokeDesktop]::ShowWindow($sessionHandle, 9) }
                        [void][SmokeDesktop]::SetWindowPos($sessionHandle, [IntPtr]::Zero, 0, 0, $size[0], $size[1], 0x0016)
                    }
                    Start-Sleep -Seconds 2
                    $at = if ($size[0]) { "$($size[0]) by $($size[1])" } else { 'full size' }
                    try {
                        Check (Test-Reach { Find-Text 'thought number 01' }) "reviewing at ${at}: the wheel reaches thought 01"
                        Save-SessionPicture "$at first thought"
                        Check (Test-Reach { Find-Text 'thought number 14' }) "reviewing at ${at}: and thought 14"
                        Check (Test-Reach { Find-Composer }) "reviewing at ${at}: and the whole field with both its buttons"
                        Save-SessionPicture "$at field"
                        Check (Test-Reach { Find-Button 'Auto-route is*' }) "reviewing at ${at}: and the Auto-route switch"
                    } catch { Check $false "at ${at}: $($_.Exception.Message)" }
                }
            } finally {
                # The window goes back to the size it had.
                [void][SmokeDesktop]::SetWindowPos($sessionHandle, [IntPtr]::Zero, [int]$window.Left, [int]$window.Top, [int]$window.Width, [int]$window.Height, 0x0014)
                if ($zoomed) { [void][SmokeDesktop]::ShowWindow($sessionHandle, 3) }
                Start-Sleep -Seconds 2
            }
            Press 'Close Log'
            Check (Test-Reach { Find-Composer }) 'closed again, the whole field is in view'
            Save-SessionPicture 'closed'
            # A line is left active, so that Resumed has a Memory to find again.
            # What was withdrawn is still offered as a draft, and Send would take it along.
            if (Find-Button "Remove from draft: $rule") { Remove-DraftLine $rule }
            Add-MemoryDraft $stay
            Open-Confirmation $sendButton $stay
            Choose-Confirmation $sendButton
            Check ([bool](Wait-Panel $approved)) 'a line for the reopened session is approved'
            Send-Claude $ok
            Check ([bool](Wait-Panel $active 30)) 'and active before the session is closed'
            Save-SessionPicture 'before closing'
            # What Resumed compares with. It stays in evidence/, on this PC.
            @{ panel = @(Read-Panel); routeOn = [bool](Find-Button $routeOn) } | ConvertTo-Json |
                Set-Content -LiteralPath (Join-Path $root "evidence/$code/panel-before.json")
        }
        'Resumed' {
            # Reopened from the sidebar, a session can still be running: then nothing was resumed, no second start is on record,
            # and the panel must show what it showed before (Desktop 20.3155.1, 2026-12-25). After a real resume it cannot know.
            $before = Join-Path $root "evidence/$code/panel-before.json"
            if (!(Test-Path -LiteralPath $before)) { throw 'Run All or Short to its end first: there is nothing to compare with.' }
            $saved = Get-Content -Raw -LiteralPath $before | ConvertFrom-Json
            $was = @($saved.panel)
            $is = @(Read-Panel)
            Save-SessionPicture 'reopened'
            if ($startFiles.Count -gt 1) {
                'Claude Code started this session again: a real resume.'
                Check ([bool]($is -cmatch $unverified)) 'resumed, the panel does not claim to know what Claude holds'
            } else {
                'The app never stopped this session, so this was a reopen and not a resume. A resume is NOT RUN.'
                Check (!($is -cmatch $unverified)) 'reopened while running, the panel does not say it lost track of Memory'
                Check ($was.Count -and ($was -join "`n") -ceq ($is -join "`n")) 'and it shows the same Memory and Log as before'
            }
            Check ([bool](Find-Button $(if ($saved.routeOn) { $routeOn } else { $routeOff }))) 'the Auto-route switch is as it was'
            Add-Thought 'thought number after the reopening'
            Check (Test-Log 'thought number after the reopening') 'the Log takes a thought at once'
            Save-SessionPicture 'kept after the reopening'
            Send-Claude $ok
            "Memory after one more message: $(@(Read-Panel) -cmatch "$active|$unverified|$nothingSent" -join '; ')"
            Save-SessionPicture 'one more message'
        }
        'Check' {
            Push-Location -LiteralPath $root
            try { & node check-run.mjs; $script:failures += [int]($LASTEXITCODE -ne 0) } finally { Pop-Location }
        }
    } } catch {
        # One part that stops does not hide what the later ones would show. Losing the session or the window does stop the run.
        Check $false "part $part stopped: $($_.Exception.Message)"
        if ($_.Exception.Message -match 'NOT REACHABLE|foreground|Claude window changed') { break }
        try { Reset-Session } catch { Check $false "the session could not be tidied: $($_.Exception.Message)"; break }
    }
}
"$($script:failures) failed"
exit [int]($script:failures -gt 0)

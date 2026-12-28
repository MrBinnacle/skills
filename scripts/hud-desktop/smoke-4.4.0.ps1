# Run with pwsh -NoProfile -STA -File result/smoke.ps1 against a fresh, open test session.
[CmdletBinding()]
param([ValidateSet('Probe','Photo','All', '1','2','3','4','5','6','7','8','9','11')][string]$Step = 'All')

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class SmokeDesktop {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr context);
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
$fieldName = [string][char]0x203A
$logLine = 'PRIVATE-LOG-LINE'
$memoryLine = 'MEMORY-LINE say pelican'
$labelName = $null

function Read-Label {
    $found = @(foreach ($process in Get-Process -Name Claude) {
        $handle = $process.MainWindowHandle
        if ($handle -eq [IntPtr]::Zero) { continue }
        $window = $u::FromHandle($handle)
        foreach ($element in $window.FindAll('Descendants', $textCondition)) {
            if ($element.Current.Name -clike 'TEST SESSION*') {
                @{ Element = $element; Handle = $handle; Desktop = $process.MainModule.FileVersionInfo.ProductVersion }
            }
        }
    })
    if ($found.Count -ne 1) { throw "NOT REACHABLE. TEST SESSION text count is $($found.Count)." }
    if ($labelName -and $found[0].Element.Current.Name -cne $labelName) {
        throw 'NOT REACHABLE. Session identity changed.'
    }
    $found[0]
}

function Find-Control($scope, $type, [string]$name, [int]$index = 0) {
    $condition = [System.Windows.Automation.AndCondition]::new(
        $pc::new($u::ControlTypeProperty, $type),
        $pc::new($u::NameProperty, $name))
    if ($index -eq 0) { return $scope.FindFirst('Descendants', $condition) }
    $results = $scope.FindAll('Descendants', $condition)
    if ($results.Count -gt $index) { $results[$index] }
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
if ($startFiles.Count -ne 1) { throw 'NOT REACHABLE. Expected one matching start file.' }
$start = Get-Content -Raw -LiteralPath $startFiles[0].FullName | ConvertFrom-Json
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
        $binnacle = Find-Control $current $ct::Text ' Binnacle'
        if (!$binnacle) { $binnacle = Find-Control $current $ct::Text 'Binnacle' }
        if ($prompt -and $binnacle) {
            $panel = $binnacle
            while ($panel -and !$panel.Equals($current)) {
                if (Find-Control $panel $ct::Edit $fieldName) { break }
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
    throw 'NOT REACHABLE. No session ancestor contains Binnacle and Prompt.'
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
    if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) {
        [void][SmokeDesktop]::SetForegroundWindow($sessionHandle)
    }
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
    $field = Find-Control $scope.Panel $ct::Edit $fieldName
    if ((Read-Edit $field) -cne $line) { Write-Edit $scope.Session $field $line }
    $scope = Read-Scope
    Send-Key $scope.Session (Find-Control $scope.Panel $ct::Edit $fieldName) '{TAB}'
    $scope = Read-Scope
    Send-Key $scope.Session (Get-Button $scope.Panel 'keep') 'a'
}

function Complete-Draft([string]$line) {
    $pattern = [regex]::Escape($line)
    Start-Sleep -Milliseconds 600
    if ((Read-Panel) -cmatch $pattern) { return $true }
    $scope = Read-Scope
    $button = Get-Button $scope.Panel 'to memory'
    if ($button.Equals($u::FocusedElement)) {
        Send-Key $scope.Session $button 'a'
        Start-Sleep -Milliseconds 600
        if ((Read-Panel) -cmatch $pattern) { return $true }
    }
    $scope = Read-Scope
    Invoke-Button $scope.Session (Get-Button $scope.Panel 'to memory')
    [void](Wait-Panel $pattern)
    $false
}

function Read-Confirmation([string]$action, [string]$line) {
    $scope = Read-Scope
    $prefix = if ($action -ceq 'Send') { 'Memory for Claude:' } else { 'Withdraw these instructions from future prompts?' }
    foreach ($group in $scope.Session.FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::Group))) {
        if (!$group.Current.Name.StartsWith($prefix) -or !$group.Current.Name.Contains($line)) { continue }
        $confirm = Find-Control $group $ct::Button $action
        $cancel = Find-Control $group $ct::Button 'Not now'
        if ($confirm -and $cancel -and (((Read-TerminalText $group) -join ' ').Contains($line))) {
            return @{ Scope = $scope.Session; Dialog = $group; Confirm = $confirm; Cancel = $cancel }
        }
    }
}

function Open-Confirmation([string]$action, [string]$line) {
    $script:confirmationAction = if ($action -ceq 'send') { 'Send' } else { 'Withdraw' }
    $script:confirmationLine = $line
    if (Read-Confirmation $confirmationAction $line) { return }
    $scope = Read-Scope
    if (!(Find-Control $scope.Panel $ct::Button $action)) {
        [void](Set-SafeFocus $scope.Session (Find-Control $scope.Panel $ct::Edit $fieldName))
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
    $button = if ($choice -ceq 'Not now') { $dialog.Cancel } else { $dialog.Confirm }
    Invoke-Button $dialog.Scope $button 0 {
        $liveDialog = Read-Confirmation $confirmationAction $confirmationLine
        if ($liveDialog) {
            if ($choice -ceq 'Not now') { $liveDialog.Cancel } else { $liveDialog.Confirm }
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

function Read-Conversation {
    $scope = Read-Scope
    $column = $scope.Prompt
    while ($column -and !$walker.GetParent($column).Equals($scope.Session)) {
        $column = $walker.GetParent($column)
    }
    if ($column) { Read-TerminalText $column }
}

function Show-ConversationChange([string[]]$before) {
    $newText = @(Read-Conversation | Where-Object { $_ -clike 'Claude responded:*' -and $_ -cnotin $before })
    if ($newText.Count) { "New conversation text: $($newText -join ' | ')" }
    else { 'No new reply text exposed in the conversation.' }
}

function Test-FocusAfterRemoval {
    $line = 'second line'
    Add-MemoryDraft $line
    $draftedWithKey = Complete-Draft $line
    $lines = (Read-Panel) -join "`n"
    if ($lines -notmatch '(?m)^2\s+second line$') { throw 'Expected second line as Memory line 2.' }
    $scope = Read-Scope
    $remove = Find-Control $scope.Panel $ct::Button 'remove' 1
    if (!$remove) { throw 'The numbered remove action for line 2 is unavailable.' }
    $remove = Set-SafeFocus $scope.Session $remove 1
    Send-Key $scope.Session $remove '2'
    Start-Sleep -Milliseconds 600
    $numberWorked = -not ((Read-Panel) -ccontains $line)
    if (!$numberWorked) {
        $scope = Read-Scope
        $remove = Find-Control $scope.Panel $ct::Button 'remove' 1
        if (!$remove) { throw 'Line 2 remained and its remove button disappeared.' }
        Invoke-Button $scope.Session $remove 1
    }
    if ((Read-Panel) -ccontains $line) { throw 'Line 2 remained after its remove action.' }
    $scope = Read-Scope
    $field = Find-Control $scope.Panel $ct::Edit $fieldName
    $focused = $u::FocusedElement
    $focusName = Format-Focus $scope.Session $focused
    $destination = 'nowhere'
    foreach ($character in 'focus check'.ToCharArray()) {
        $scope = Read-Scope
        $field = Find-Control $scope.Panel $ct::Edit $fieldName
        $focused = $u::FocusedElement
        if ($field.Equals($focused)) {
            Send-Key $scope.Session $field ([string]$character)
        } elseif ($scope.Prompt.Equals($focused)) {
            Send-Key $scope.Session $scope.Prompt ([string]$character)
        } else {
            break
        }
    }
    $scope = Read-Scope
    $field = Find-Control $scope.Panel $ct::Edit $fieldName
    $fieldText = Read-Edit $field
    $promptText = Read-Edit $scope.Prompt
    if ($fieldText) { $destination = "panel field ('$fieldText')" }
    if ($promptText) {
        $destination = if ($fieldText) { "$destination and message box ('$promptText')" } else { "message box ('$promptText')" }
    }
    "STEP 9 PASS. Draft shortcut worked: $draftedWithKey. Number key removed line: $numberWorked. Focus after removal: $focusName. Letters went to $destination."
}

function Save-SessionPicture {
    Add-Type -AssemblyName System.Drawing
    $scope = Read-Scope
    $bounds = $scope.Session.Current.BoundingRectangle
    $rectangle = [Drawing.Rectangle]::new([int][Math]::Ceiling($bounds.Left), [int][Math]::Ceiling($bounds.Top),
        [int][Math]::Floor($bounds.Width), [int][Math]::Floor($bounds.Height))
    if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) {
        [void][SmokeDesktop]::SetForegroundWindow($sessionHandle)
        Start-Sleep -Milliseconds 150
    }
    if ([SmokeDesktop]::GetForegroundWindow() -ne $sessionHandle) { throw 'Claude is not the foreground window.' }
    $screen = [Windows.Forms.Screen]::FromHandle($sessionHandle)
    $rectangle = [Drawing.Rectangle]::Intersect($rectangle, $screen.Bounds)
    if ($rectangle.Width -lt 1 -or $rectangle.Height -lt 1) {
        throw "The session and its screen do not overlap. Session: $bounds. Screen: $($screen.Bounds)."
    }
    $picture = [Drawing.Bitmap]::new($rectangle.Width, $rectangle.Height)
    $graphics = [Drawing.Graphics]::FromImage($picture)
    try {
        $graphics.CopyFromScreen($rectangle.Location, [Drawing.Point]::Empty, $rectangle.Size)
        $picture.Save((Join-Path $PSScriptRoot 'step-05.png'), [Drawing.Imaging.ImageFormat]::Png)
        "Saved step-05.png from the foreground session rectangle $rectangle."
    } finally {
        $graphics.Dispose()
        $picture.Dispose()
    }
}

if ($Step -eq 'Photo') {
    [void](Wait-Panel '^Sent at ' 2)
    Save-SessionPicture
    return
}
if ($Step -eq 'Probe') {
    "Desktop $($identity.Desktop). Claude Code $($start.engine.version)."
    Show-PanelControls
    "Prompt length: $((Read-Edit (Read-Scope).Prompt).Length)"
    (Read-Scope).Session.FindAll('Descendants', $all) | Where-Object {
        $_.Current.Name -match 'Not now|Memory for Claude|Give Claude|^\s*Send\s*$|Withdraw|MEMORY-LINE|Choose|Permission'
    } | ForEach-Object {
        "$($_.Current.ControlType.ProgrammaticName) '$($_.Current.Name)' $($_.Current.IsKeyboardFocusable)"
    }
    $conversation = @(Read-Conversation)
    $firstTestMessage = [array]::IndexOf($conversation, 'test message one')
    if ($firstTestMessage -ge 0) {
        'Conversation text from the first test message:'
        $conversation[$firstTestMessage..($conversation.Count - 1)] | Where-Object { $_ }
    }
    return
}
if ($Step -eq 'All') {
    $initialPanel = @(Read-Panel)
    if ($initialPanel -cnotcontains 'Not sent.' -or @($initialPanel -ceq 'empty').Count -ne 2) {
        throw 'A full replay requires a fresh session with empty Memory and Log.'
    }
    Assert-EmptyPrompt
}
$shortcutFailed = $false
$steps = if ($Step -eq 'All') { 1..11 } else { [int]$Step }
foreach ($number in $steps) {
    $scope = Read-Scope
    switch ($number) {
        1 {
            $initial = @(Read-Panel)
            if ($initial -cnotcontains 'Not sent.' -or ($initial -match "Can't confirm Memory")) {
                throw "STEP 1 FAIL. $($initial -join ' | ')"
            }
            'STEP 1 PASS. Memory says Not sent.'
        }
        2 {
            Assert-EmptyPrompt
            $field = Find-Control $scope.Panel $ct::Edit $fieldName
            if ((Read-Edit $field) -cne $logLine) { Write-Edit $scope.Session $field $logLine }
            $scope = Read-Scope
            Invoke-Button $scope.Session (Get-Button $scope.Panel 'keep')
            $lines = @(Wait-Panel ([regex]::Escape($logLine)))
            $panelText = (Read-Panel) -join [Environment]::NewLine
            if ($panelText -notmatch "(?s)(?:^|\n)Log\r?\n.*$logLine") { throw 'Log line not under Log.' }
            Assert-EmptyPrompt
            "STEP 2 PASS. Under Log: $($lines -join ' | '). Prompt empty."
        }
        3 {
            $scope = Read-Scope
            $button = Find-Control $scope.Panel $ct::Button 'to memory'
            if (!$button -or !$button.Equals($u::FocusedElement)) { Add-MemoryDraft $memoryLine }
            $shortcutWorked = Complete-Draft $memoryLine
            $shortcutFailed = !$shortcutWorked
            $lines = @(Wait-Panel ([regex]::Escape($memoryLine)))
            $memory = ((Read-Panel) -join [Environment]::NewLine) -split '(?:^|\n)Heads-ups\r?\n'
            if ($memory[0] -notmatch "(?s)\b1\b.*$memoryLine") { throw 'Memory line 1 not shown.' }
            Assert-EmptyPrompt
            $status = if ($shortcutWorked) { 'PASS' } else { 'FAIL. a did not draft the line. The to memory button recovered it' }
            "STEP 3 $status. Memory line 1: $($lines -join ' | '). Prompt empty."
        }
        4 {
            Open-Confirmation 'send' $memoryLine
            Choose-Confirmation 'Not now'
            "STEP 4 PASS. Dialog quoted $memoryLine. $(Wait-Panel '^Not sent\.$')"
        }
        5 {
            Open-Confirmation 'send' $memoryLine
            Choose-Confirmation 'Send'
            "STEP 5 PASS. $(Wait-Panel '^Sent at ')"
            Save-SessionPicture
        }
        6 {
            $before = @(Read-Conversation)
            Submit-Prompt 'test message one'
            "STEP 6 PASS. $(Wait-Panel "^In Claude.s instructions since " 30)"
            Start-Sleep -Seconds 2
            Show-ConversationChange $before
        }
        7 {
            Open-Confirmation 'withdraw approved memory' $memoryLine
            Choose-Confirmation 'Withdraw'
            "STEP 7 PASS. $(Wait-Panel '^Withdrawal saved\.')"
        }
        8 {
            $before = @(Read-Conversation)
            Submit-Prompt 'test message two'
            "STEP 8 PASS. $(Wait-Panel "^Withdrawn from Claude.s instructions\.$" 30)"
            Start-Sleep -Seconds 2
            Show-ConversationChange $before
        }
        9 {
            Test-FocusAfterRemoval
        }
        10 { 'STEP 10 NOT RUN. Requires the sidebar.' }
        11 {
            Push-Location -LiteralPath $root
            try {
                & node check-run.mjs
                $exitCode = $LASTEXITCODE
            } finally { Pop-Location }
            if ($exitCode -ne 0) { throw "STEP 11 FAIL. Checker exited $exitCode." }
            'STEP 11 PASS. Checker exited zero.'
        }
    }
}
if ($shortcutFailed) { exit 1 }

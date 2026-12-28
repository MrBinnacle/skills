# Opens the test session in the Claude app for a person who is not at the PC. An agent other than Claude runs it, before smoke.ps1.
# pwsh -NoProfile -STA -File result/open-session.ps1 -Step Open    opens a new session with "hello <code>" waiting in the message box
# pwsh -NoProfile -STA -File result/open-session.ps1 -Step Send    presses Enter there, and waits for this run's test label
# Nothing is pressed unless Claude is the front window and the focused box holds exactly this run's words.
param([Parameter(Mandatory)][ValidateSet('Open','Send')][string]$Step)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class OpenDesktop {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] public static extern void SwitchToThisWindow(IntPtr window, bool altTab);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr window, int how);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] public static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);
}
'@
$root = Split-Path $PSScriptRoot
$code = (Get-Content -Raw -LiteralPath (Join-Path $root run.json) | ConvertFrom-Json).nonce
$words = "hello $code"
$u = [System.Windows.Automation.AutomationElement]
$ct = [System.Windows.Automation.ControlType]
$pc = [System.Windows.Automation.PropertyCondition]

function Get-ClaudeWindows {
    @(Get-Process -Name Claude -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne [IntPtr]::Zero } | ForEach-Object { $_.MainWindowHandle })
}
function Find-All([string]$type) {
    foreach ($handle in Get-ClaudeWindows) {
        foreach ($element in $u::FromHandle($handle).FindAll('Descendants', $pc::new($u::ControlTypeProperty, $ct::$type))) { [pscustomobject]@{ Element = $element; Handle = $handle } }
    }
}
function Read-Edit($element) {
    $pattern = $null
    $trim = [char[]]@(10,13,32,0x200B)
    if ($element.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$pattern)) { return $pattern.Current.Value.Trim($trim) }
    if ($element.TryGetCurrentPattern([System.Windows.Automation.TextPattern]::Pattern, [ref]$pattern)) { return $pattern.DocumentRange.GetText(-1).Trim($trim) }
    ''
}
function Find-Box { @(Find-All 'Edit' | Where-Object { (Read-Edit $_.Element) -ceq $words }) }
function Find-Label {
    @(Find-All 'Text' | Where-Object {
        $_.Element.Current.Name -cmatch "^TEST SESSION $code \| [a-f0-9]{8} \| (.+)$" -and [IO.Path]::GetFullPath($Matches[1]) -eq $root })
}
function Show-Window([IntPtr]$handle) {
    if ([OpenDesktop]::IsIconic($handle)) { [void][OpenDesktop]::ShowWindow($handle, 9); Start-Sleep -Milliseconds 500 }
    foreach ($try in 1..5) {
        if ([OpenDesktop]::GetForegroundWindow() -eq $handle) { return }
        # Windows gives the front only to a program that made the last input: 0xFF is a key that does nothing.
        [OpenDesktop]::keybd_event(0xFF, 0, 0, [UIntPtr]::Zero)
        [OpenDesktop]::keybd_event(0xFF, 0, 2, [UIntPtr]::Zero)
        [void][OpenDesktop]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 300
        if ([OpenDesktop]::GetForegroundWindow() -eq $handle) { return }
        [OpenDesktop]::SwitchToThisWindow($handle, $true)
        Start-Sleep -Milliseconds 500
    }
    if ([OpenDesktop]::GetForegroundWindow() -ne $handle) { throw 'STOP. Windows would not bring Claude to the front. Nothing was typed.' }
}

if ((Find-Label).Count) { throw "STOP. The test session $code is already open. Go on with smoke.ps1." }
if ($Step -eq 'Open') {
    if (!(Find-Box).Count) {
        Start-Process ('claude://code/new?q={0}&folder={1}' -f [uri]::EscapeDataString($words), [uri]::EscapeDataString($root))
        Start-Sleep -Seconds 8
    }
    $windows = @(Get-ClaudeWindows)
    if (!$windows.Count) { throw 'STOP. No Claude window is open.' }
    $box = @(Find-Box)
    Show-Window $(if ($box.Count) { $box[0].Handle } else { $windows[0] })
    "Claude is the front window. Message box holding '$words': $((Find-Box).Count)."
    "If the app asks about the folder, it must name exactly: $root"
    return
}
$box = @(Find-Box)
if ($box.Count -ne 1) { throw "STOP. $($box.Count) message boxes hold '$words'; there must be one. Nothing was pressed." }
Show-Window $box[0].Handle
$box[0].Element.SetFocus()
Start-Sleep -Milliseconds 300
$focused = $u::FocusedElement
if (!$focused -or (Read-Edit $focused) -cne $words) { throw 'STOP. The keys are not in that message box. Nothing was pressed.' }
if ([OpenDesktop]::GetForegroundWindow() -ne $box[0].Handle) { throw 'STOP. Claude is not the front window. Nothing was pressed.' }
[System.Windows.Forms.SendKeys]::SendWait('{ENTER}')
$until = [DateTime]::UtcNow.AddSeconds(120)
do {
    Start-Sleep -Seconds 2
    $label = @(Find-Label)
    if ($label.Count -eq 1) { "READY: $($label[0].Element.Current.Name)"; exit 0 }
} while ([DateTime]::UtcNow -lt $until)
throw "STOP. The test label for $code did not appear within two minutes."

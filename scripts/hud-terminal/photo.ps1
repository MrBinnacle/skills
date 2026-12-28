# photo.ps1 <window title> <png path>: a picture of the test window only, from the window itself and not from the screen.
param([string]$Title, [string]$Path)
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class Shot {
    public struct Rect { public int L, T, R, B; }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr FindWindow(string c, string t);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out Rect r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
'@
[void][Shot]::SetProcessDPIAware()
$window = [Shot]::FindWindow('CASCADIA_HOSTING_WINDOW_CLASS', $Title)
if ($window -eq [IntPtr]::Zero) { exit 1 }
$r = New-Object Shot+Rect
[void][Shot]::GetWindowRect($window, [ref]$r)
$image = New-Object System.Drawing.Bitmap ($r.R - $r.L), ($r.B - $r.T)
$graphics = [System.Drawing.Graphics]::FromImage($image)
$dc = $graphics.GetHdc()
$done = [Shot]::PrintWindow($window, $dc, 2)
$graphics.ReleaseHdc($dc)
if ($done) { $image.Save($Path) }

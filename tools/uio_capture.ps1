# Saves what the game window itself draws as a 24-bit BMP (lossless; read by tools/uio_measure.py).
# PrintWindow asks the window for its own picture, so windows lying over the game do not get into it.
param([string]$Out)
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class UioWin {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out RECT r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
[void][UioWin]::SetProcessDPIAware()
$game = Get-Process | Where-Object { $_.ProcessName -eq 'AbioticFactor-Win64-Shipping' } | Select-Object -First 1
if (-not $game) { "game not running"; exit 1 }
$rect = New-Object UioWin+RECT
[void][UioWin]::GetClientRect($game.MainWindowHandle, [ref]$rect)
$bitmap = New-Object System.Drawing.Bitmap ($rect.R - $rect.L), ($rect.B - $rect.T), ([System.Drawing.Imaging.PixelFormat]::Format24bppRgb)
$graphics = [System.Drawing.Graphics]::FromImage($bitmap)
$dc = $graphics.GetHdc()
$ok = [UioWin]::PrintWindow($game.MainWindowHandle, $dc, 3)      # client area only, rendered content
$graphics.ReleaseHdc($dc)
if (-not $ok) { "PrintWindow failed"; exit 2 }
$bitmap.Save($Out, [System.Drawing.Imaging.ImageFormat]::Bmp)
"$($bitmap.Width)x$($bitmap.Height) -> $Out"

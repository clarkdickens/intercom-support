param(
    [Parameter(Mandatory, Position=0)][string]$Installer,
    [Parameter(Mandatory, Position=1)][string]$Executable,
    [Parameter(Mandatory, Position=2)][string]$Version
)
$ErrorActionPreference = 'Stop'
foreach ($path in ($Installer, $Executable)) {
    $signature = Get-AuthenticodeSignature -LiteralPath $path
    if ($signature.Status -ne 'Valid' -or !$signature.TimeStamperCertificate -or
        $signature.SignerCertificate.GetNameInfo('SimpleName', $false) -cne 'Robert Heinbach') {
        throw "Expected a valid timestamped Intercom publisher signature on $path."
    }
}
$actual = [Diagnostics.FileVersionInfo]::GetVersionInfo($Executable).ProductVersion
if ($actual -ne $Version) { throw "Expected Intercom $Version in the update package, found $actual." }
Write-Host "Verified signed Windows installer and update executable for $Version."

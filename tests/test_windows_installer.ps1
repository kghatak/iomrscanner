# Run with Windows PowerShell 5.1. No Python, downloads or installation needed.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0
$launcher = Join-Path (Split-Path $PSScriptRoot -Parent) 'run_app.bat'
$text = [IO.File]::ReadAllText($launcher)
$marker = '# OMR_POWERSHELL_PAYLOAD'
$payload = $text.Substring($text.LastIndexOf($marker))
$tokens = $null
$errors = $null
$ast = [Management.Automation.Language.Parser]::ParseInput($payload, [ref]$tokens, [ref]$errors)
if ($errors.Count) { throw ($errors | Out-String) }

function Assert-True($Condition, [string]$Message) {
    if (-not $Condition) { throw $Message }
}
function Assert-Throws([scriptblock]$Operation, [string]$Message) {
    $thrown = $false
    try { & $Operation } catch { $thrown = $true }
    Assert-True $thrown $Message
}

# Load only function definitions, never the installer entry point.
foreach ($statement in $ast.EndBlock.Statements) {
    if ($statement -is [Management.Automation.Language.FunctionDefinitionAst]) {
        . ([scriptblock]::Create($statement.Extent.Text))
    }
}
$temp = Join-Path ([IO.Path]::GetTempPath()) ('OMR installer tests ' + [Guid]::NewGuid().ToString('N'))
$savedEnvironment = @{}
foreach ($name in @('PATH', 'TESSDATA_PREFIX', 'PYTHONHOME', 'PYTHONPATH', 'PYTHONUNBUFFERED', 'PYTHONNOUSERSITE', 'OMR_POPPLER_BIN', 'OMR_TEST_TESSERACT', 'VIRTUAL_ENV', 'PIP_TARGET', 'PIP_PREFIX', 'PIP_USER', 'PIP_PYTHON', 'PIP_REQUIREMENT', 'PIP_CONSTRAINT', 'PIP_BUILD_CONSTRAINT', 'PIP_NO_DEPS', 'PIP_CONFIG_FILE', 'PIP_REQUIRE_VIRTUALENV')) {
    $savedEnvironment[$name] = @{ Exists = Test-Path "Env:$name"; Value = [Environment]::GetEnvironmentVariable($name, 'Process') }
}
$registryTestPath = 'Software\BignanManchaOMR-InstallerTests-' + [Guid]::NewGuid().ToString('N')
$testRegistry = $null
$script:notificationCount = 0
# Tests must not broadcast changes or write the real user PATH.
function Send-EnvironmentChange { $script:notificationCount++ }
try {
    New-Item -ItemType Directory -Path $temp | Out-Null
    $hashFixture = Join-Path $temp 'hash.txt'
    [IO.File]::WriteAllText($hashFixture, 'abc', [Text.Encoding]::ASCII)
    Assert-True ((Get-Sha256 $hashFixture) -eq 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad') 'SHA256 verification is incorrect.'
    # A launcher/terminal can lock the root even after its files are deleted.
    Add-Type @'
using System;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class OMRInstallerDirectoryLockTest {
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
    public static extern SafeFileHandle CreateFile(string name, uint access,
        uint share, IntPtr security, uint creation, uint flags, IntPtr template);
}
'@
    $owned = Join-Path $temp 'locked install'
    New-Item -ItemType Directory -Path $owned | Out-Null
    $ownerMarker = Join-Path $owned 'installation-owner.txt'
    Set-Content -LiteralPath $ownerMarker -Value 'test-owner'
    Set-Content -LiteralPath (Join-Path $owned 'disposable.txt') -Value 'fixture'
    $directoryLock = [OMRInstallerDirectoryLockTest]::CreateFile($owned, 1, 3, [IntPtr]::Zero, 3, 0x02000000, [IntPtr]::Zero)
    try {
        Assert-True (-not $directoryLock.IsInvalid) 'Could not lock test directory.'
        Assert-Throws { Remove-OwnedInstallationDirectory $owned 'test-owner' } 'Locked root removal unexpectedly succeeded.'
        Assert-True ((Get-Content -LiteralPath $ownerMarker -Raw).Trim() -eq 'test-owner') 'Failed uninstall lost ownership marker.'
    } finally { $directoryLock.Dispose() }
    Remove-OwnedInstallationDirectory $owned 'test-owner'
    Assert-True (-not (Test-Path -LiteralPath $owned)) 'Uninstall retry did not remove the root.'
    New-Item -ItemType Directory -Path $owned | Out-Null
    Remove-OwnedInstallationDirectory $owned 'test-owner'
    Assert-True (-not (Test-Path -LiteralPath $owned)) 'Empty legacy uninstall residue was not removed.'
    New-Item -ItemType Directory -Path $owned | Out-Null
    Set-Content -LiteralPath (Join-Path $owned 'keep.txt') -Value 'unowned'
    Assert-Throws { Remove-OwnedInstallationDirectory $owned 'test-owner' } 'Unowned nonempty folder was removed.'
    Assert-True (Test-Path -LiteralPath (Join-Path $owned 'keep.txt')) 'Unowned data was changed.'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zipPath = Join-Path $temp 'source.zip'
    $zip = [IO.Compression.ZipFile]::Open($zipPath, 'Create')
    try {
        $entry = $zip.CreateEntry('repo-commit/main.py')
        $writer = New-Object IO.StreamWriter($entry.Open())
        try { $writer.Write('test fixture') } finally { $writer.Dispose() }
    } finally { $zip.Dispose() }
    $destination = Join-Path $temp 'extracted with spaces'
    Expand-Source $zipPath $destination
    Assert-True (Test-Path -LiteralPath (Join-Path $destination 'repo-commit\main.py')) 'Valid source archive was not extracted.'

    foreach ($badName in @('../escape.txt', 'repo/../../escape.txt', 'repo/evil.txt:stream', 'C:/escape.txt', '..\escape.txt')) {
        $badZip = Join-Path $temp ('bad-' + [Guid]::NewGuid().ToString('N') + '.zip')
        $zip = [IO.Compression.ZipFile]::Open($badZip, 'Create')
        try { $null = $zip.CreateEntry($badName) } finally { $zip.Dispose() }
        Assert-Throws { Expand-Source $badZip (Join-Path $temp 'unsafe') } "Unsafe archive accepted: $badName"
    }
    $badZip = Join-Path $temp 'symlink.zip'
    $zip = [IO.Compression.ZipFile]::Open($badZip, 'Create')
    try {
        $entry = $zip.CreateEntry('repo/link')
        $entry.ExternalAttributes = -1577058304 # Unix symlink mode 0xA2000000
    } finally { $zip.Dispose() }
    Assert-Throws { Expand-Source $badZip (Join-Path $temp 'symlink') } 'Symlink archive accepted.'

    $EnvDir = Join-Path $temp 'environment with spaces'
    $dataDir = Join-Path $EnvDir 'Library\share\tessdata'
    New-Item -ItemType Directory -Path $dataDir -Force | Out-Null
    $env:TESSDATA_PREFIX = 'unrelated installation'
    Assert-Throws { Set-ToolEnvironment } 'Missing English language data accepted.'
    New-Item -ItemType File -Path (Join-Path $dataDir 'eng.traineddata') | Out-Null
    $env:PYTHONHOME = 'unrelated python'
    $env:PYTHONPATH = 'unrelated modules'
    Set-ToolEnvironment
    Assert-True ($env:TESSDATA_PREFIX -eq $dataDir) 'Incorrect tessdata path.'
    Assert-True ($env:OMR_POPPLER_BIN -eq "$EnvDir\Library\bin") 'Incorrect Poppler path.'
    Assert-True ($env:PATH.StartsWith("$EnvDir;$EnvDir\Scripts;$EnvDir\Library\bin;")) 'Tool PATH priority is incorrect.'
    Assert-True (-not $env:PYTHONHOME -and -not $env:PYTHONPATH) 'Inherited Python configuration was not cleared.'
    Assert-Throws { Test-Installation } 'Missing executables accepted.'
    $AppEnvDir = Join-Path $temp '.venv with spaces'
    $AppPython = Join-Path $AppEnvDir 'Scripts\python.exe'
    $env:VIRTUAL_ENV = 'unrelated environment'
    $env:PIP_TARGET = 'unrelated target'
    $env:PIP_PREFIX = 'unrelated prefix'
    $env:PIP_USER = 'true'
    $env:PIP_CONFIG_FILE = 'unrelated pip configuration'
    Set-AppEnvironment
    Assert-True ($env:VIRTUAL_ENV -eq $AppEnvDir) 'Wrong virtual environment selected.'
    Assert-True ($env:PATH.StartsWith("$AppEnvDir\Scripts;")) 'App venv PATH is not first.'
    Assert-True (-not $env:PIP_TARGET -and -not $env:PIP_PREFIX -and -not $env:PIP_USER) 'Pip can install outside the venv.'
    Assert-True ($env:PIP_CONFIG_FILE -eq 'NUL' -and $env:PIP_REQUIRE_VIRTUALENV -eq 'true') 'Pip isolation guards missing.'
    Assert-Throws { Test-AppEnvironment } 'Missing virtual environment accepted.'
    Assert-True ($payload.Contains("try { & `$AppPython 'main.py'")) 'App launch does not use venv Python.'
    Assert-True ($payload.Contains("Run-Checked `$AppPython @('-I', '-m', 'pip', 'install'")) 'Package installation does not use venv Python.'
    Run-Checked $env:ComSpec @('/d', '/c', 'exit 0')
    Assert-Throws { Run-Checked $env:ComSpec @('/d', '/c', 'exit 7') } 'Native command failure was ignored.'

    $testRegistry = [Microsoft.Win32.Registry]::CurrentUser.CreateSubKey($registryTestPath)
    $bin = Join-Path $EnvDir 'Library\bin'
    Assert-Throws { Update-TesseractUserPath $bin -RegistryRoot $testRegistry } 'Missing Tesseract executable was registered.'
    New-Item -ItemType Directory -Path $bin -Force | Out-Null
    New-Item -ItemType File -Path (Join-Path $bin 'tesseract.exe') | Out-Null
    Assert-True (Update-TesseractUserPath $bin -RegistryRoot $testRegistry) 'Missing user PATH was not created.'
    $pathKey = $testRegistry.OpenSubKey('Environment', $true)
    try {
        Assert-True ($pathKey.GetValue('Path') -eq $bin) 'Wrong folder registered.'
        Assert-True (-not (Update-TesseractUserPath $bin -RegistryRoot $testRegistry)) 'Repeated registration duplicated PATH.'
        Assert-True ($script:notificationCount -eq 1) 'Unchanged PATH triggered a notification.'

        # Preserve raw expandable values, long paths, and registry value type.
        $longPath = '%USERPROFILE%\custom;' + (('C:\LongFolder;' * 400))
        $pathKey.SetValue('Path', $longPath, [Microsoft.Win32.RegistryValueKind]::ExpandString)
        Assert-True (Update-TesseractUserPath $bin -RegistryRoot $testRegistry) 'Entry was not added to a long PATH.'
        $raw = $pathKey.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        Assert-True ($raw -ceq ($longPath + $bin)) 'Long PATH was truncated, expanded, or otherwise changed.'
        Assert-True ($pathKey.GetValueKind('Path') -eq [Microsoft.Win32.RegistryValueKind]::ExpandString) 'Expandable PATH type changed.'
        Assert-True (Update-TesseractUserPath $bin -Remove -RegistryRoot $testRegistry) 'Installer PATH entry was not removed.'
        $raw = $pathKey.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        Assert-True ($raw -ceq $longPath.TrimEnd(';')) 'Uninstall changed unrelated entries.'
        Assert-True (-not (Update-TesseractUserPath $bin -Remove -RegistryRoot $testRegistry)) 'Repeated removal changed PATH.'

        $env:OMR_TEST_TESSERACT = $bin
        foreach ($equivalent in @(($bin.ToUpperInvariant() + '\'), ('"' + $bin + '"'), '%OMR_TEST_TESSERACT%')) {
            $existing = 'C:\Existing;' + $equivalent
            $pathKey.SetValue('Path', $existing, [Microsoft.Win32.RegistryValueKind]::ExpandString)
            Assert-True (-not (Update-TesseractUserPath $bin -RegistryRoot $testRegistry)) "Equivalent entry duplicated: $equivalent"
            Assert-True ($pathKey.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames) -ceq $existing) 'Existing PATH was rewritten.'
        }
        $pathKey.SetValue('Path', 'C:\Existing', [Microsoft.Win32.RegistryValueKind]::String)
        Assert-True (Update-TesseractUserPath $bin -RegistryRoot $testRegistry) 'Plain string PATH was not updated.'
        Assert-True ($pathKey.GetValue('Path') -ceq ('C:\Existing;' + $bin)) 'PATH separator was not inserted.'
        Assert-True ($pathKey.GetValueKind('Path') -eq [Microsoft.Win32.RegistryValueKind]::String) 'Plain string PATH type changed.'
        $pathKey.SetValue('Path', 7, [Microsoft.Win32.RegistryValueKind]::DWord)
        Assert-Throws { Update-TesseractUserPath $bin -RegistryRoot $testRegistry } 'Non-string PATH was silently overwritten.'
    } finally { $pathKey.Dispose() }

    # Exercise the actual CMD -> Windows PowerShell boundary, including paths
    # with spaces, without running setup or requiring an existing installation.
    $copy = Join-Path $temp 'shareable launcher.bat'
    Copy-Item -LiteralPath $launcher -Destination $copy
    & $env:ComSpec /d /c "echo. | call `"$copy`" --invalid-option"
    Assert-True ($LASTEXITCODE -eq 1) 'Invalid argument did not produce a failure exit code.'
    Write-Host 'PASS: parsing, safe extraction, tool environment, persistent user PATH, native failures, and standalone CMD bootstrap.'
} finally {
    foreach ($name in $savedEnvironment.Keys) {
        if ($savedEnvironment[$name].Exists) { Set-Item "Env:$name" $savedEnvironment[$name].Value }
        else { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }
    }
    if ($testRegistry) { $testRegistry.Dispose() }
    [Microsoft.Win32.Registry]::CurrentUser.DeleteSubKeyTree($registryTestPath, $false)
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue
}
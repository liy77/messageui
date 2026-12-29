param([string]$Output = 'dist/integrated', [string]$HostPath = $env:MUI_NATIVE_BIN)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($HostPath) { $env:MUI_NATIVE_BIN = (Resolve-Path $HostPath).Path }
$dest = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot $Output))
if (!(Test-Path -LiteralPath $dest)) { New-Item -ItemType Directory -Path $dest | Out-Null }
$work = Join-Path $PSScriptRoot 'dist/telegram-build'
$deps = @('run','--no-project','--with','tdjson==1.8.73','--with','qrcode==8.3.1',
          '--with','pypng==0.20220715.0','--with','pyinstaller==6.22.3')
& uv @deps python -B test_telegram.py
if ($LASTEXITCODE) { throw 'Telegram tests failed' }
& uv @deps python -m PyInstaller --noconfirm --onedir --noupx --name telegram --collect-all tdjson --hidden-import qrcode.image.pure --hidden-import png --distpath "$work/out" --workpath "$work/tmp" --specpath "$work" "$PSScriptRoot/telegram_client.py"
if ($LASTEXITCODE) { throw 'Telegram build failed' }
& "$work/out/telegram/telegram.exe" --check
if ($LASTEXITCODE) { throw 'TDLib failed to load' }
& mikasa build --backend native messageui.mika -o "$dest/MessageUI.exe"
if ($LASTEXITCODE) { throw 'MessageUI build failed' }
Copy-Item -LiteralPath "$work/out/telegram" -Destination "$dest/runtime" -Recurse -Force
& "$dest/runtime/telegram/telegram.exe" --check
if ($LASTEXITCODE) { throw 'Missing Telegram runtime' }

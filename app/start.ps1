# يجهّز نسخًا محمولة من Python وJava في مجلد المستخدم، ثم يشغّل الأداة.
# لا يحتاج إلى صلاحيات مدير، ولا يغيّر إعدادات النظام.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false

function Get-Root {
    $root = Join-Path $env:LOCALAPPDATA 'shkkel-tool'
    $ansi = [Text.Encoding]::Default
    if ($ansi.GetString($ansi.GetBytes($root)) -eq $root) {
        New-Item -ItemType Directory -Path $root -Force | Out-Null
        return $root
    }
    # لا تعمل Java من مسار لا تدعمه لغة النظام، مثل اسم مستخدم عربي على ويندوز إنجليزي.
    # المجلد البديل مشترك بين المستخدمين، فنجعله لهذا المستخدم وحده.
    $me = [Security.Principal.WindowsIdentity]::GetCurrent().User
    $root = Join-Path $env:ProgramData "shkkel-tool-$me"
    if (-not (Test-Path -LiteralPath $root)) {
        $acl = New-Object Security.AccessControl.DirectorySecurity
        $acl.SetOwner($me)
        $acl.SetAccessRuleProtection($true, $false)
        $acl.AddAccessRule((New-Object Security.AccessControl.FileSystemAccessRule(
            $me, 'FullControl', 'ContainerInherit,ObjectInherit', 'None', 'Allow')))
        [IO.Directory]::CreateDirectory($root, $acl) | Out-Null
    }
    $owner = (Get-Acl -LiteralPath $root).GetOwner([Security.Principal.SecurityIdentifier])
    if ($owner -ne $me) { throw "Unexpected owner of $root. | المجلد يخص مستخدمًا آخر." }
    return $root
}

function Install-Archive($name, $url, $sha256, $inner, $target) {
    if (Test-Path -LiteralPath $target) { return }
    Write-Host "`nDownloading $name | جارٍ تنزيل $name"
    # اسم مؤقت ثم إعادة تسمية، حتى لا يُعتمد تثبيت انقطع في منتصفه
    $work = "$target.partial"
    if (Test-Path -LiteralPath $work) { Remove-Item -LiteralPath $work -Recurse -Force }
    New-Item -ItemType Directory -Path $work | Out-Null
    Push-Location -LiteralPath $work
    try {
        & "$env:SystemRoot\System32\curl.exe" -fL --retry 3 --progress-bar -o archive.zip $url
        if ($LASTEXITCODE -ne 0) { throw "Download failed: $name. Check your internet connection. | تعذر التنزيل. تحقق من الإنترنت." }
        if ((Get-FileHash -LiteralPath (Join-Path $work 'archive.zip') -Algorithm SHA256).Hash -ne $sha256) {
            throw "Checksum mismatch: $name. | الملف المنزّل غير مطابق."
        }
        & "$env:SystemRoot\System32\tar.exe" -xf archive.zip
        if ($LASTEXITCODE -ne 0) { throw "Could not extract $name. | تعذر فك الضغط." }
    } finally { Pop-Location }
    Move-Item -LiteralPath (Join-Path $work $inner) -Destination $target
    Remove-Item -LiteralPath $work -Recurse -Force
}

try {
    if (-not [Environment]::Is64BitOperatingSystem) { throw '64-bit Windows is required. | الأداة تحتاج إلى ويندوز 64 بت.' }
    $root = Get-Root
    $python = Join-Path $root 'python-3.13.17'
    $jdk = Join-Path $root 'jdk-17.0.21.1'
    $env:PYTHONUTF8 = '1'  # يمنع أخطاء الترميز مع المسارات العربية
    foreach ($name in 'PYTHONHOME', 'PYTHONPATH') { Remove-Item "Env:$name" -ErrorAction SilentlyContinue }

    Install-Archive 'Python (15 MB)' `
        'https://api.nuget.org/v3-flatcontainer/python/3.13.17/python.3.13.17.nupkg' `
        'dce409744b088f94c6e37ba41f8100c384c27e029e843237364c602d30d475e5' 'tools' $python
    Install-Archive 'Java (190 MB)' `
        'https://github.com/adoptium/temurin17-binaries/releases/download/jdk-17.0.21.1%2B2/OpenJDK17U-jdk_x64_windows_hotspot_17.0.21.1_2.zip' `
        'eafba0944f777abdc74d5aad16049c9b5a1275b6ce99e2939ba9f7f3e6f08c87' 'jdk-17.0.21.1+2' $jdk

    # تُثبّت المكتبات مرة واحدة، ثم فقط عند تغيّر قائمتها
    $wanted = Join-Path $PSScriptRoot 'requirements-windows.txt'
    $done = Join-Path $python 'installed.txt'
    if (-not (Test-Path -LiteralPath $done) -or
        (Get-FileHash -LiteralPath $done).Hash -ne (Get-FileHash -LiteralPath $wanted).Hash) {
        Write-Host "`nInstalling libraries | جارٍ تثبيت المكتبات"
        & "$python\python.exe" -s -m pip install --no-deps --only-binary :all: --disable-pip-version-check --no-warn-script-location -r $wanted
        if ($LASTEXITCODE -ne 0) { throw 'Library installation failed. | تعذر تثبيت المكتبات.' }
        Copy-Item -LiteralPath $wanted -Destination $done
    }

    $env:PATH = "$jdk\bin;$env:PATH"
    Write-Host "`nKeep this window open while using the tool. | أبقِ هذه النافذة مفتوحة أثناء الاستخدام."
    & "$python\python.exe" -s (Join-Path $PSScriptRoot 'server.py') @args
    exit $LASTEXITCODE
} catch {
    Write-Host "`n$($_.Exception.Message)" -ForegroundColor Red
    exit 1
}

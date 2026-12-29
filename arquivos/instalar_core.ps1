# Logi Bateria - funções de instalação (usadas pelo assistente e pelo modo console).
# Este arquivo é carregado com dot-sourcing por instalar.ps1 e pelo trabalho em segundo plano.

$script:LogiModules = @('logi_core.py', 'logi_hid.py', 'logi_hidpp.py', 'logi_ble.py', 'logi_hyperx.py',
    'logi_8bitdo.py', 'logi_mice.py', 'logi_hidstd.py', 'logi_extra.py', 'logi_gamesir.py', 'logi_brands.py',
    'logi_compat.py',
    'logi_ui.py')
$script:LogiVersion = '2.20'
$script:LogiTotalSteps = 7
$script:LogLines = New-Object System.Collections.ArrayList
$script:ProgFile = $null
$script:LogFile = $null
$script:Echo = $false


function Read-LogiInstallerArgs {
    param([object[]]$RawArgs)
    $o = @{ Console = $false; Yes = $false; NoLaunch = $false; SemAtalho = $false;
            SemAutostart = $false; SemDeps = $false; Auto = $false; Destino = ''; SnapDir = '' }
    if ($null -eq $RawArgs) { return $o }
    $i = 0
    while ($i -lt $RawArgs.Count) {
        $a = [string]$RawArgs[$i]
        switch -Regex ($a) {
            '^(--console|-console|/console)$' { $o.Console = $true }
            '^(--yes|-yes)$' { $o.Yes = $true }
            '^(--no-launch|-nolaunch)$' { $o.NoLaunch = $true }
            '^(--sem-atalho|-sematalho)$' { $o.SemAtalho = $true }
            '^(--sem-autostart|-semautostart)$' { $o.SemAutostart = $true }
            '^(--sem-deps|-semdeps)$' { $o.SemDeps = $true }
            '^(--auto|-auto)$' { $o.Auto = $true }
            '^(--no-pause|-nopause)$' { }
            '^(--destino|-destino)$' {
                if ($i + 1 -lt $RawArgs.Count) { $i++; $o.Destino = [string]$RawArgs[$i] }
            }
            '^(--snap-dir|-snapdir)$' {
                if ($i + 1 -lt $RawArgs.Count) { $i++; $o.SnapDir = [string]$RawArgs[$i] }
            }
            default { Write-Host ("Aviso: opção desconhecida ignorada: " + $a) -ForegroundColor Yellow }
        }
        $i++
    }
    return $o
}


function Add-LogiLog {
    param([string]$Text)
    if ($null -eq $Text) { return }
    foreach ($line in ($Text -split "`r?`n")) {
        if ($line.Trim().Length -eq 0) { continue }
        [void]$script:LogLines.Add($line)
        if ($script:LogFile) {
            try {
                $enc = New-Object System.Text.UTF8Encoding($false)
                [System.IO.File]::AppendAllText($script:LogFile, ($line + "`r`n"), $enc)
            } catch { }
        }
    }
    while ($script:LogLines.Count -gt 400) { $script:LogLines.RemoveAt(0) }
    if ($script:Echo) { Write-Host $Text }
}


function Write-LogiState {
    param([int]$Step = 0, [int]$Total = 7, [string]$Title = '', [string]$Status = 'running',
          [string]$ErrorText = '', [int]$Percent = -1, $Result = $null)
    if (-not $script:ProgFile) { return }
    if ($Percent -lt 0) {
        if ($Status -eq 'done') { $Percent = 100 }
        else { $Percent = [int](($Step - 1) * 100 / $Total) }
    }
    $obj = [ordered]@{ percent = $Percent; step = $Step; total = $Total; title = $Title;
                       status = $Status; error = $ErrorText; log = @($script:LogLines.ToArray());
                       result = $Result }
    $json = $obj | ConvertTo-Json -Depth 5
    $enc = New-Object System.Text.UTF8Encoding($false)
    for ($try = 0; $try -lt 5; $try++) {
        try {
            [System.IO.File]::WriteAllText($script:ProgFile, $json, $enc)
            break
        } catch {
            Start-Sleep -Milliseconds 40
        }
    }
}


function Start-LogiStep {
    param([int]$Step, [string]$Title)
    Add-LogiLog ''
    Add-LogiLog ("[{0}/{1}] {2}" -f $Step, $script:LogiTotalSteps, $Title)
    Write-LogiState -Step $Step -Title $Title -Status 'running'
}


function Get-LogiCleanPath {
    param([string]$Path)
    $full = [IO.Path]::GetFullPath($Path)
    if ($full.Length -gt 3) { $full = $full.TrimEnd('\') }
    return $full
}


function Get-LogiLogFile {
    $dir = Join-Path $env:LOCALAPPDATA 'LogiBateria'
    try {
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
    } catch { }
    return (Join-Path $dir 'instalacao.log')
}


function Get-LogiInstalledVersion {
    param([string]$AppDir)
    $f = Join-Path $AppDir 'logi_core.py'
    if (Test-Path -LiteralPath $f) {
        try {
            $m = Select-String -LiteralPath $f -Pattern 'APP_VERSION\s*=\s*"([^"]+)"' -ErrorAction Stop |
                Select-Object -First 1
            if ($m) { return $m.Matches[0].Groups[1].Value }
        } catch { }
    }
    return $null
}


function Get-LogiAutostartState {
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    try {
        $v = (Get-ItemProperty -Path $runKey -Name LogiBateria -ErrorAction Stop).LogiBateria
    } catch {
        return @{ Exists = $false; Value = ''; IsPythonApp = $false }
    }
    $isPy = $false
    if ($v) {
        $lower = ([string]$v).ToLowerInvariant()
        # logi_ui.py é o valor errado gravado por versões até a 2.10: conta como
        # inicialização do app para a atualização regravar o caminho certo.
        $isPy = $lower.Contains('logi_bateria.py') -or $lower.Contains('logi_ui.py')
    }
    return @{ Exists = $true; Value = [string]$v; IsPythonApp = [bool]$isPy }
}


function Set-LogiInstallInfo {
    param([string]$InstallDir)
    $key = 'HKCU:\Software\LogiBateria'
    try {
        if (-not (Test-Path -LiteralPath $key)) { New-Item -Path $key -Force | Out-Null }
        Set-ItemProperty -Path $key -Name InstallDir -Value ([string]$InstallDir) -ErrorAction Stop
        Set-ItemProperty -Path $key -Name Version -Value ([string]$script:LogiVersion) -ErrorAction Stop
    } catch {
        Add-LogiLog ('  AVISO: não consegui registrar a pasta da instalação: ' + $_.Exception.Message)
    }
}


function Find-LogiPython313 {
    $candidates = @()
    try {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $out = & py -3.13 -c "import sys;print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $out) {
                $candidates += ([string]($out | Select-Object -First 1)).Trim()
            }
        }
    } catch { }
    $candidates += (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe')
    $candidates += (Join-Path $env:ProgramFiles 'Python313\python.exe')
    foreach ($c in $candidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return $c }
    }
    return $null
}


function Get-LogiRunning {
    param([string]$Destination)
    if (-not $Destination) { return @() }
    $destLower = $Destination.TrimEnd('\').ToLowerInvariant()
    $appLower = (Join-Path $Destination 'app').ToLowerInvariant()
    $rows = @()
    try { $rows = @(Get-CimInstance Win32_Process -ErrorAction Stop) } catch { return @() }
    $found = @()
    foreach ($p in $rows) {
        $name = ([string]$p.Name).ToLowerInvariant()
        $cmd = ([string]$p.CommandLine).ToLowerInvariant()
        $exe = ([string]$p.ExecutablePath).ToLowerInvariant()
        if ($name -eq 'logibateria.exe' -and $exe -and $exe.StartsWith($destLower + '\')) {
            $found += $p
            continue
        }
        if (($name -eq 'pythonw.exe' -or $name -eq 'python.exe') -and $cmd) {
            if ($cmd.Contains($appLower + '\logi_bateria.py') -or
                    $cmd.Contains(($appLower + '\logi_bateria.py').Replace('\', '/'))) {
                $found += $p
            }
        }
    }
    return $found
}


function Stop-LogiRunning {
    param($Processes)
    foreach ($p in @($Processes)) {
        try {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop
            Add-LogiLog ("  Logi Bateria fechado (PID {0})." -f $p.ProcessId)
        } catch { }
    }
}


function Install-LogiStepFiles {
    param([string]$Src, [string[]]$Files)
    Start-LogiStep 1 'Conferindo a integridade dos arquivos (SHA-256)...'
    foreach ($f in $Files) {
        if (-not (Test-Path -LiteralPath (Join-Path $Src $f))) {
            throw ("Não encontrei o arquivo {0} na pasta do instalador. Baixe todos os arquivos do Logi Bateria juntos e mantenha o instalar.bat na mesma pasta." -f $f)
        }
    }
    Add-LogiLog ("  Arquivos essenciais encontrados: {0}." -f $Files.Count)
    $manifest = Join-Path $Src 'SHA256SUMS.txt'
    if (-not (Test-Path -LiteralPath $manifest)) {
        Add-LogiLog '  AVISO: SHA256SUMS.txt não encontrado; a conferência dos arquivos de origem foi pulada. A cópia instalada ainda será conferida.'
    } else {
        $checked = 0
        foreach ($line in (Get-Content -LiteralPath $manifest -Encoding UTF8)) {
            if ($line -match '^\s*([0-9a-fA-F]{64})\s+\*?(.+?)\s*$') {
                $hash = $matches[1].ToLowerInvariant()
                $name = $matches[2].Trim()
                $path = Join-Path $Src $name
                if (-not (Test-Path -LiteralPath $path)) {
                    throw ("Arquivo listado em SHA256SUMS.txt não encontrado: {0}. Baixe o pacote de novo." -f $name)
                }
                $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant()
                if ($actual -ne $hash) {
                    throw ("O arquivo {0} não confere com SHA256SUMS.txt. Ele pode ter sido corrompido ou alterado durante o download. Baixe o pacote de novo e rode o instalador outra vez." -f $name)
                }
                Add-LogiLog ("  OK: {0}" -f $name)
                $checked++
            }
        }
        if ($checked -eq 0) { throw 'SHA256SUMS.txt não tem nenhuma linha válida. Baixe o pacote de novo.' }
        Add-LogiLog ("  Arquivos conferidos: {0}" -f $checked)
    }
    if (-not (Test-Path -LiteralPath (Join-Path $Src 'icone.ico'))) {
        Add-LogiLog '  AVISO: icone.ico não encontrado; o atalho usará o ícone padrão.'
    }
}

function Install-LogiPythonStep {
    param([string]$Src, [bool]$SkipDeps)
    Start-LogiStep 2 'Procurando o Python 3.13...'
    $py = Find-LogiPython313
    if (-not $py) {
        Add-LogiLog '  Python 3.13 não encontrado. Tentando instalar pelo winget...'
        Write-LogiState -Step 2 -Title 'Instalando o Python 3.13 pelo winget (pode demorar)...' -Status 'running'
        if (Get-Command winget -ErrorAction SilentlyContinue) {
            try {
                & winget install -e --id Python.Python.3.13 --silent --accept-package-agreements --accept-source-agreements 2>&1 |
                    ForEach-Object { Add-LogiLog ("  " + [string]$_) }
            } catch {
                Add-LogiLog ("  AVISO: winget falhou: " + $_.Exception.Message)
            }
            $py = Find-LogiPython313
        }
    }
    if (-not $py) {
        throw "Não foi possível instalar o Python 3.13 automaticamente.`r`nInstale o Python 3.13 (Windows installer 64-bit) de https://www.python.org/downloads/windows/, marcando 'Add python.exe to PATH', e rode o instalador de novo.`r`nUse a versão 3.13: versões mais novas podem não ter o pacote hidapi pronto."
    }
    Add-LogiLog ("  Python encontrado: {0}" -f $py)
    Start-LogiStep 3 'Conferindo as bibliotecas hidapi, pystray e pillow...'
    if ($SkipDeps) {
        Add-LogiLog '  Bibliotecas: etapa pulada (modo de teste).'
        return $py
    }
    $probe = "import hid, pystray, PIL; print('ok')"
    $ok = $false
    try {
        $null = & $py -c $probe 2>$null
        if ($LASTEXITCODE -eq 0) { $ok = $true }
    } catch { }
    if ($ok) {
        Add-LogiLog '  Bibliotecas já instaladas.'
        return $py
    }
    Add-LogiLog '  Instalando as bibliotecas (pode demorar na primeira vez)...'
    Write-LogiState -Step 3 -Title 'Instalando as bibliotecas hidapi, pystray e pillow...' -Status 'running'
    $req = Join-Path $Src 'requirements.txt'
    if (Test-Path -LiteralPath $req) {
        $out = & $py -m pip install -q --disable-pip-version-check --no-input -r $req 2>&1 | Out-String
    } else {
        $out = & $py -m pip install -q --disable-pip-version-check --no-input --upgrade hidapi pystray pillow 2>&1 | Out-String
    }
    if ($LASTEXITCODE -ne 0) {
        Add-LogiLog $out
        throw "Não foi possível instalar as bibliotecas (hidapi, pystray e pillow). Confira a conexão com a internet e tente de novo. Se aparecer um pedido de 'Microsoft C++ Build Tools', confirme que o Python usado é o 3.13."
    }
    $ok = $false
    try {
        $null = & $py -c $probe 2>$null
        if ($LASTEXITCODE -eq 0) { $ok = $true }
    } catch { }
    if (-not $ok) {
        Add-LogiLog $out
        throw 'As bibliotecas foram instaladas, mas não foi possível importar hid, pystray e PIL. Feche outros programas que usem o Python e tente de novo.'
    }
    Add-LogiLog '  Bibliotecas instaladas.'
    return $py
}


function Install-LogiPreferences {
    param([string]$Src, [string]$OldDefaultAppDir, [string]$AppDir, [int]$Step = 4)
    Start-LogiStep $Step 'Preservando suas preferências...'
    $dataDir = Join-Path $env:APPDATA 'LogiBateria'
    if (-not (Test-Path -LiteralPath $dataDir)) { New-Item -ItemType Directory -Path $dataDir -Force | Out-Null }
    $cfg = Join-Path $dataDir 'logi_bateria_config.json'
    if (-not (Test-Path -LiteralPath $cfg)) {
        $legacy = @(
            (Join-Path $OldDefaultAppDir 'logi_bateria_config.json'),
            (Join-Path $AppDir 'logi_bateria_config.json'),
            (Join-Path $Src 'logi_bateria_config.json')
        )
        foreach ($l in $legacy) {
            if ($l -and (Test-Path -LiteralPath $l)) {
                Copy-Item -LiteralPath $l -Destination $cfg -Force
                Add-LogiLog ("  Preferências antigas migradas de: {0}" -f $l)
                break
            }
        }
    }
    if (Test-Path -LiteralPath $cfg) {
        $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
        $backup = Join-Path $dataDir ("logi_bateria_config.backup-{0}.json" -f $stamp)
        Copy-Item -LiteralPath $cfg -Destination $backup -Force
        Get-ChildItem -LiteralPath $dataDir -Filter 'logi_bateria_config.backup-*.json' |
            Sort-Object LastWriteTime -Descending | Select-Object -Skip 3 |
            Remove-Item -Force -ErrorAction SilentlyContinue
        Add-LogiLog ("  Cópia de segurança criada: {0}" -f $backup)
        return $backup
    }
    Add-LogiLog '  Nenhuma preferência antiga encontrada; o programa começa com os padrões.'
    return $null
}

function Install-LogiCopy {
    param([string]$Src, [string]$Dest, [string[]]$Files, [int]$Step = 5)
    $appDir = Join-Path $Dest 'app'
    Start-LogiStep $Step ("Copiando o programa para {0} ..." -f $appDir)
    $srcNorm = [IO.Path]::GetFullPath($Src).TrimEnd('\').ToLowerInvariant()
    $appNorm = [IO.Path]::GetFullPath($appDir).TrimEnd('\').ToLowerInvariant()
    if ($appNorm -eq $srcNorm -or $srcNorm.StartsWith($appNorm + '\')) {
        throw 'A pasta de instalação escolhida contém os próprios arquivos do instalador. Escolha outra pasta.'
    }
    if (-not (Test-Path -LiteralPath $Dest)) { New-Item -ItemType Directory -Path $Dest -Force | Out-Null }
    if (-not (Test-Path -LiteralPath $appDir)) { New-Item -ItemType Directory -Path $appDir -Force | Out-Null }
    Get-ChildItem -LiteralPath $appDir -Filter 'logi_*.py' -ErrorAction SilentlyContinue |
        Remove-Item -Force -ErrorAction SilentlyContinue
    $copy = @($Files) + @('requirements.txt', 'icone.ico', 'versao_info.txt', 'LEIA-ME.md')
    $done = @()
    foreach ($f in $copy) {
        $from = Join-Path $Src $f
        if (Test-Path -LiteralPath $from) {
            try {
                Copy-Item -LiteralPath $from -Destination (Join-Path $appDir $f) -Force -ErrorAction Stop
                $done += $f
            } catch {
                throw ("Não consegui copiar {0}. Feche o Logi Bateria e confira o espaço em disco. Detalhe: {1}" -f $f, $_.Exception.Message)
            }
        }
    }
    foreach ($f in $done) {
        $from = Join-Path $Src $f
        $to = Join-Path $appDir $f
        if (-not (Test-Path -LiteralPath $to)) {
            throw ("A cópia de {0} não foi encontrada na pasta instalada." -f $f)
        }
        $h1 = (Get-FileHash -LiteralPath $from -Algorithm SHA256).Hash
        $h2 = (Get-FileHash -LiteralPath $to -Algorithm SHA256).Hash
        if ($h1 -ne $h2) {
            throw ("A cópia de {0} não ficou igual ao original (SHA-256 diferente). Feche o Logi Bateria, confira o espaço em disco e tente de novo." -f $f)
        }
    }
    Add-LogiLog ("  Arquivos copiados e conferidos: {0}" -f $done.Count)
    Add-LogiLog '  Cópia conferida: SHA-256 idêntico ao original.'
    return $appDir
}


function Install-LogiLinks {
    param([string]$AppDir, [string]$Python, [bool]$Shortcut, [bool]$Autostart, [int]$Step = 6)
    Start-LogiStep $Step 'Criando atalhos e configurando a inicialização...'
    $pyDir = Split-Path -Parent $Python
    $pyw = Join-Path $pyDir 'pythonw.exe'
    if (-not (Test-Path -LiteralPath $pyw)) { $pyw = $Python }
    $lnkDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    $lnk = Join-Path $lnkDir 'Logi Bateria.lnk'
    $startup = Join-Path $lnkDir 'Startup\Logi Bateria.lnk'
    $scriptPath = Join-Path $AppDir 'logi_bateria.py'
    $icon = Join-Path $AppDir 'icone.ico'
    try {
        if (-not (Test-Path -LiteralPath $lnkDir)) { New-Item -ItemType Directory -Path $lnkDir -Force | Out-Null }
        $shell = New-Object -ComObject WScript.Shell
        if (Test-Path -LiteralPath $startup) {
            Remove-Item -LiteralPath $startup -Force -ErrorAction SilentlyContinue
            Add-LogiLog '  Atalho antigo da pasta Inicializar removido.'
        }
        if ($Shortcut) {
            $s = $shell.CreateShortcut($lnk)
            $s.TargetPath = $pyw
            $s.Arguments = '"' + $scriptPath + '"'
            $s.WorkingDirectory = $AppDir
            if (Test-Path -LiteralPath $icon) { $s.IconLocation = $icon }
            $s.Save()
            Add-LogiLog '  Atalho criado no Menu Iniciar.'
        } elseif (Test-Path -LiteralPath $lnk) {
            Remove-Item -LiteralPath $lnk -Force -ErrorAction SilentlyContinue
            Add-LogiLog '  Atalho do Menu Iniciar removido (opção desmarcada).'
        }
    } catch {
        throw ("Não foi possível criar o atalho no Menu Iniciar: " + $_.Exception.Message)
    }
    $runKey = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    $command = '"' + $pyw + '" "' + $scriptPath + '"'
    if ($Autostart) {
        try {
            if (-not (Test-Path $runKey)) { New-Item -Path $runKey -Force | Out-Null }
            Set-ItemProperty -Path $runKey -Name LogiBateria -Value $command -ErrorAction Stop
            Add-LogiLog '  Logi Bateria configurado para iniciar com o Windows.'
        } catch {
            throw ("Não foi possível configurar a inicialização com o Windows: " + $_.Exception.Message)
        }
    } else {
        $state = Get-LogiAutostartState
        if ($state.Exists) {
            try {
                Remove-ItemProperty -Path $runKey -Name LogiBateria -ErrorAction Stop
                Add-LogiLog '  Inicialização com o Windows desativada.'
            } catch {
                throw ("Não foi possível desativar a inicialização com o Windows: " + $_.Exception.Message)
            }
        } else {
            Add-LogiLog '  Inicialização com o Windows não configurada.'
        }
    }
    return $pyw
}

function Invoke-LogiInstall {
    param([string]$SourceDir, [string]$Destination, [hashtable]$Options,
          [string]$ProgressFile = '', [string]$LogFile = '', [string[]]$Modules = $null)
    $ErrorActionPreference = 'Stop'
    $src = Get-LogiCleanPath $SourceDir
    if (-not $Destination -or -not $Destination.Trim()) { throw 'Informe a pasta de instalação.' }
    $dest = Get-LogiCleanPath ([Environment]::ExpandEnvironmentVariables($Destination.Trim().Trim('"')))
    if (-not $Modules) { $Modules = $script:LogiModules }
    $files = @('logi_bateria.py') + @($Modules)
    $script:LogLines = New-Object System.Collections.ArrayList
    if ($ProgressFile) { $script:ProgFile = $ProgressFile } else { $script:ProgFile = $null }
    if ($LogFile) { $script:LogFile = $LogFile } else { $script:LogFile = Get-LogiLogFile }
    try {
        if (-not (Test-Path -LiteralPath $dest)) { New-Item -ItemType Directory -Path $dest -Force | Out-Null }
        if (Test-Path -LiteralPath $script:LogFile) { Remove-Item -LiteralPath $script:LogFile -Force -ErrorAction SilentlyContinue }
    } catch { }
    Write-LogiState -Step 0 -Title 'Preparando a instalação...' -Status 'running' -Percent 0
    Add-LogiLog ('=' * 52)
    Add-LogiLog ("  Instalador do Logi Bateria {0} - {1}" -f $script:LogiVersion, (Get-Date -Format 'dd/MM/yyyy HH:mm'))
    Add-LogiLog ('=' * 52)
    Add-LogiLog ("  Origem:  {0}" -f $src)
    Add-LogiLog ("  Destino: {0}" -f $dest)
    Install-LogiStepFiles -Src $src -Files $files
    $skip = $false
    if ($Options -and $Options.ContainsKey('SkipDeps')) { $skip = [bool]$Options.SkipDeps }
    $py = Install-LogiPythonStep -Src $src -SkipDeps $skip
    $appDir = Join-Path $dest 'app'
    $oldDefault = Join-Path $env:LOCALAPPDATA 'LogiBateria\app'
    $backup = Install-LogiPreferences -Src $src -OldDefaultAppDir $oldDefault -AppDir $appDir -Step 4
    $appDir = Install-LogiCopy -Src $src -Dest $dest -Files $files -Step 5
    $shortcut = $true
    $autostart = $true
    $launch = $true
    if ($Options) {
        if ($Options.ContainsKey('Shortcut')) { $shortcut = [bool]$Options.Shortcut }
        if ($Options.ContainsKey('Autostart')) { $autostart = [bool]$Options.Autostart }
        if ($Options.ContainsKey('Launch')) { $launch = [bool]$Options.Launch }
    }
    $pyw = Install-LogiLinks -AppDir $appDir -Python $py -Shortcut $shortcut -Autostart $autostart -Step 6
    Set-LogiInstallInfo -InstallDir $dest
    Start-LogiStep 7 'Concluindo...'
    $launched = $false
    if ($launch) {
        try {
            Start-Process -FilePath $pyw -ArgumentList ('"' + (Join-Path $appDir 'logi_bateria.py') + '"') -WorkingDirectory $appDir
            $launched = $true
            Add-LogiLog '  Logi Bateria aberto.'
        } catch {
            Add-LogiLog ('  AVISO: não consegui abrir o Logi Bateria automaticamente: ' + $_.Exception.Message)
        }
    }
    Add-LogiLog ("  Pronto! O Logi Bateria {0} está instalado em {1}." -f $script:LogiVersion, $dest)
    $result = [ordered]@{ ok = $true; destination = $dest; appDir = $appDir; pythonw = $pyw;
                           backup = $backup; log = $script:LogFile; launched = $launched;
                           version = $script:LogiVersion; shortcut = $shortcut; autostart = $autostart }
    Write-LogiState -Step 7 -Title 'Concluído' -Status 'done' -Percent 100 -Result $result
    return $result
}


function Read-LogiSimNao {
    param([string]$Prompt, [bool]$Default = $true)
    $hint = '[S/n]'
    if (-not $Default) { $hint = '[s/N]' }
    $ans = Read-Host ("{0} {1}" -f $Prompt, $hint)
    if ($null -eq $ans) { return $Default }
    $a = $ans.Trim().ToLowerInvariant()
    if ($a -eq '') { return $Default }
    if ($a -eq 's' -or $a -eq 'sim' -or $a -eq 'y' -or $a -eq 'yes') { return $true }
    if ($a -eq 'n' -or $a -eq 'nao' -or $a -eq 'no') { return $false }
    return $Default
}


function Invoke-LogiConsoleInstaller {
    param([string]$SourceDir, [hashtable]$CliArgs)
    $src = Get-LogiCleanPath $SourceDir
    Write-Host '=================================================='
    Write-Host ("  Instalador do Logi Bateria {0} (modo console)" -f $script:LogiVersion)
    Write-Host '=================================================='
    Write-Host 'Este instalador vai:'
    Write-Host '  1. conferir os arquivos do programa (SHA-256);'
    Write-Host '  2. procurar ou instalar o Python 3.13 e as bibliotecas;'
    Write-Host '  3. preservar e fazer cópia de segurança das suas preferências;'
    Write-Host '  4. copiar o programa, conferir a cópia e criar os atalhos.'
    Write-Host ''
    $dest = $CliArgs.Destino
    if (-not $dest) { $dest = Join-Path $env:LOCALAPPDATA 'LogiBateria' }
    $shortcut = -not $CliArgs.SemAtalho
    $launch = -not $CliArgs.NoLaunch
    $autoState = Get-LogiAutostartState
    $autoDefault = -not $CliArgs.SemAutostart
    $autostart = $autoDefault
    if (-not $CliArgs.Yes) {
        $ans = Read-Host ("Pasta de instalação [{0}]" -f $dest)
        if ($ans -and $ans.Trim()) { $dest = $ans.Trim().Trim('"') }
        if (-not $CliArgs.SemAtalho) { $shortcut = Read-LogiSimNao 'Criar atalho no Menu Iniciar?' $true }
        if (-not $CliArgs.SemAutostart) {
            if ($autoState.Exists -and -not $autoState.IsPythonApp) {
                Write-Host '  (Já existe uma inicialização automática do Logi Bateria;'
                Write-Host '   responda S para substituir pelo caminho novo ou N para desativá-la.)'
            }
            $autostart = Read-LogiSimNao 'Iniciar o Logi Bateria junto com o Windows?' $autoDefault
        }
        if (-not $CliArgs.NoLaunch) { $launch = Read-LogiSimNao 'Abrir o Logi Bateria ao concluir?' $true }
    }
    try {
        $dest = Get-LogiCleanPath ([Environment]::ExpandEnvironmentVariables($dest.Trim().Trim('"')))
        if ($dest -match '^[A-Za-z]:\\?$') { throw 'raiz de unidade' }
    } catch {
        Write-Host 'ERRO: pasta de instalação inválida.' -ForegroundColor Red
        return 1
    }
    $running = @(Get-LogiRunning -Destination $dest)
    if ($running.Count -gt 0) {
        Write-Host ("O Logi Bateria está aberto ({0} processo(s))." -f $running.Count) -ForegroundColor Yellow
        $close = $true
        if (-not $CliArgs.Yes) { $close = Read-LogiSimNao 'Fechar o Logi Bateria agora para continuar?' $true }
        if ($close) {
            Stop-LogiRunning -Processes $running
            Start-Sleep -Milliseconds 600
        } else {
            Write-Host 'Feche o Logi Bateria (widget > Sair) e rode o instalador de novo.' -ForegroundColor Red
            return 1
        }
    }
    $opts = @{ Shortcut = [bool]$shortcut; Autostart = [bool]$autostart; Launch = [bool]$launch;
               SkipDeps = [bool]$CliArgs.SemDeps }
    $logFile = Get-LogiLogFile
    $script:Echo = $true
    try {
        Invoke-LogiInstall -SourceDir $src -Destination $dest -Options $opts -LogFile $logFile | Out-Null
        return 0
    } catch {
        $msg = $_.Exception.Message
        Write-Host ''
        Write-Host ('ERRO: ' + $msg) -ForegroundColor Red
        try {
            if ($script:LogFile) {
                $enc = New-Object System.Text.UTF8Encoding($false)
                [System.IO.File]::AppendAllText($script:LogFile, ("ERRO: " + $msg + "`r`n"), $enc)
            }
        } catch { }
        Write-Host ("Registro da instalação: {0}" -f $script:LogFile) -ForegroundColor DarkGray
        return 1
    }
}


# Logi Bateria - instalador
#   Sem argumentos: abre o assistente grafico (WinForms).
#   --console: modo console (o antigo instalador em 7 passos), sem janela grafica.
#   -Worker -JobFile <arquivo>: uso interno; executa a instalacao em segundo plano
#   enquanto o assistente acompanha o progresso.
# Opcoes (console e assistente): --yes --destino <pasta> --no-launch --sem-atalho
#   --sem-autostart --sem-deps.  Opcoes de teste do assistente: --auto --snap-dir <pasta>.
#
# A logica de instalacao (hash, Python, backup, copia, atalhos) fica em
# instalar_core.ps1, usado tambem pelo modo console.

param(
    [switch]$Console,
    [switch]$Worker,
    [string]$JobFile = '',
    [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest = @()
)

$ErrorActionPreference = 'Stop'
$script:ScriptPath = $MyInvocation.MyCommand.Path
$script:Src = $PSScriptRoot

$core = Join-Path $PSScriptRoot 'instalar_core.ps1'
if (-not (Test-Path -LiteralPath $core)) {
    $msg = 'Não encontrei o instalar_core.ps1 nesta pasta. Baixe todos os arquivos do Logi Bateria juntos e mantenha o instalar.ps1 na mesma pasta.'
    if (-not $Console -and -not $Worker) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [void][System.Windows.Forms.MessageBox]::Show($msg, 'Instalar o Logi Bateria', 'OK', 'Error')
        } catch { }
    }
    Write-Host ('ERRO: ' + $msg) -ForegroundColor Red
    exit 1
}
. $core

# As opcoes chegam como --opcao (ou -opcao). O PowerShell liga --console ao
# parametro -Console; as demais ficam em $Rest e sao lidas aqui.
$script:Cli = Read-LogiInstallerArgs -RawArgs $Rest

# ---------------------------------------------------------------------------
# Modo de trabalho em segundo plano (chamado pelo assistente)
# ---------------------------------------------------------------------------
if ($Worker) {
    $script:LogFile = $null
    $script:ProgFile = $null
    try {
        $job = Get-Content -LiteralPath $JobFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $script:LogFile = [string]$job.LogFile
        $script:ProgFile = [string]$job.ProgressFile
        $opts = @{
            Shortcut = [bool]$job.Shortcut
            Autostart = [bool]$job.Autostart
            Launch = [bool]$job.Launch
            SkipDeps = [bool]$job.SkipDeps
        }
        Invoke-LogiInstall -SourceDir ([string]$job.SourceDir) -Destination ([string]$job.Destination) `
            -Options $opts -ProgressFile $script:ProgFile -LogFile $script:LogFile | Out-Null
        exit 0
    } catch {
        $msg = $_.Exception.Message
        try { Add-LogiLog ('ERRO: ' + $msg) } catch { }
        try {
            Write-LogiState -Step 0 -Title 'Erro' -Status 'error' -ErrorText $msg -Percent 100
        } catch { }
        exit 1
    }
}

# ---------------------------------------------------------------------------
# Modo console
# ---------------------------------------------------------------------------
if ($Console -or $script:Cli.Console) {
    $code = 1
    try {
        $code = Invoke-LogiConsoleInstaller -SourceDir $script:Src -CliArgs $script:Cli
    } catch {
        Write-Host ''
        Write-Host ('ERRO inesperado: ' + $_.Exception.Message) -ForegroundColor Red
        $code = 1
    }
    exit ([int]$code)
}

# ---------------------------------------------------------------------------
# Assistente grafico
# ---------------------------------------------------------------------------
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
try { [System.Windows.Forms.Application]::EnableVisualStyles() } catch { }
try {
    Add-Type -Namespace LogiInstaller -Name Native -MemberDefinition @'
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("dwmapi.dll")] public static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
'@
    [void][LogiInstaller.Native]::SetProcessDPIAware()
} catch { }

function Get-LogiUiPalette {
    $dark = $false
    $forced = [string]$env:LOGI_INSTALLER_THEME
    if ($forced -eq 'dark') {
        $dark = $true
    } elseif ($forced -eq 'light') {
        $dark = $false
    } else {
        try {
            $v = (Get-ItemProperty -Path 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' -Name AppsUseLightTheme -ErrorAction Stop).AppsUseLightTheme
            if ([int]$v -eq 0) { $dark = $true }
        } catch { }
    }
    if ($dark) {
        return @{ Dark = $true; Bg = '#202020'; Card = '#2B2B2B'; Border = '#3D3D3D'; Text = '#F3F3F3'; Muted = '#B4B4B4';
                  Accent = '#4CC2FF'; AccentHover = '#70D0FF'; AccentText = '#00263A'; AccentSoft = '#1F3D50';
                  InputBg = '#1F1F1F'; Btn = '#3A3A3A'; BtnHover = '#474747'; Danger = '#FF99A4'; Ok = '#6CCB5F';
                  Warn = '#F2C15A'; WarnBg = '#3A3320'; WarnBorder = '#6B5A2A'; LogBg = '#1B1B1B'; Track = '#3A3A3A';
                  OkBg = '#1E3A22' }
    }
    return @{ Dark = $false; Bg = '#F3F3F3'; Card = '#FFFFFF'; Border = '#E0E0E0'; Text = '#1B1B1B'; Muted = '#5F5F5F';
              Accent = '#0F6CBD'; AccentHover = '#0C5FA6'; AccentText = '#FFFFFF'; AccentSoft = '#E5F0FA';
              InputBg = '#FFFFFF'; Btn = '#FFFFFF'; BtnHover = '#F0F0F0'; Danger = '#C42B1C'; Ok = '#0F7B0F';
              Warn = '#8A5300'; WarnBg = '#FFF4CE'; WarnBorder = '#E6C34A'; LogBg = '#FAFAFA'; Track = '#E6E6E6';
              OkBg = '#DFF6DD' }
}

$script:pal = Get-LogiUiPalette

function PC([string]$Key) {
    return [System.Drawing.ColorTranslator]::FromHtml($script:pal[$Key])
}

function UiFont([single]$Size, [string]$Style = 'Regular', [string]$Family = 'Segoe UI') {
    $fs = [System.Drawing.FontStyle]::$Style
    return [System.Drawing.Font]::new($Family, $Size, $fs, [System.Drawing.GraphicsUnit]::Point)
}

function New-UiLabel {
    param($Parent, [string]$Text = '', [single]$Size = 9, [string]$Style = 'Regular',
          [string]$ColorKey = 'Text', [int]$X = 0, [int]$Y = 0, [int]$W = 100, [int]$H = 20,
          [string]$Family = 'Segoe UI', [string]$Align = 'TopLeft')
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $Text
    $l.Font = UiFont $Size $Style $Family
    $l.ForeColor = PC $ColorKey
    $l.BackColor = [System.Drawing.Color]::Transparent
    $l.AutoSize = $false
    $l.Location = [System.Drawing.Point]::new($X, $Y)
    $l.Size = [System.Drawing.Size]::new($W, $H)
    $l.TextAlign = [System.Drawing.ContentAlignment]::$Align
    $l.UseMnemonic = $false
    if ($Parent) { $Parent.Controls.Add($l) }
    return $l
}

function New-UiPanel {
    param($Parent, [int]$X, [int]$Y, [int]$W, [int]$H, [string]$ColorKey = 'Card')
    $pn = New-Object System.Windows.Forms.Panel
    $pn.Location = [System.Drawing.Point]::new($X, $Y)
    $pn.Size = [System.Drawing.Size]::new($W, $H)
    $pn.BackColor = PC $ColorKey
    if ($Parent) { $Parent.Controls.Add($pn) }
    return $pn
}

function Add-UiBorder {
    param($Control, [string]$ColorKey = 'Border')
    $color = PC $ColorKey
    $Control.Add_Paint({
        param($s, $e)
        $pen = [System.Drawing.Pen]::new($color)
        try { $e.Graphics.DrawRectangle($pen, 0, 0, $s.Width - 1, $s.Height - 1) } finally { $pen.Dispose() }
    }.GetNewClosure())
}

function New-UiCard {
    param($Parent, [int]$X, [int]$Y, [int]$W, [int]$H)
    $card = New-UiPanel $Parent $X $Y $W $H 'Card'
    Add-UiBorder $card 'Border'
    return $card
}

function New-UiButton {
    param($Parent, [string]$Text, [string]$Kind = 'Secondary', [int]$X = 0, [int]$Y = 0,
          [int]$W = 120, [int]$H = 36)
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $Text
    if ($Kind -eq 'Primary') { $b.Font = UiFont 9 'Bold' } else { $b.Font = UiFont 9 }
    $b.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $b.UseVisualStyleBackColor = $false
    $b.Cursor = [System.Windows.Forms.Cursors]::Hand
    $b.Location = [System.Drawing.Point]::new($X, $Y)
    $b.Size = [System.Drawing.Size]::new($W, $H)
    if ($Kind -eq 'Primary') {
        $b.BackColor = PC 'Accent'
        $b.ForeColor = PC 'AccentText'
        $b.FlatAppearance.BorderSize = 1
        $b.FlatAppearance.BorderColor = PC 'Accent'
        $b.FlatAppearance.MouseOverBackColor = PC 'AccentHover'
        $b.FlatAppearance.MouseDownBackColor = PC 'AccentHover'
    } else {
        $b.BackColor = PC 'Btn'
        $b.ForeColor = PC 'Text'
        $b.FlatAppearance.BorderSize = 1
        $b.FlatAppearance.BorderColor = PC 'Border'
        $b.FlatAppearance.MouseOverBackColor = PC 'BtnHover'
        $b.FlatAppearance.MouseDownBackColor = PC 'Track'
    }
    if ($Parent) { $Parent.Controls.Add($b) }
    return $b
}

function New-UiCheck {
    # Caixa de seleção própria: botão sem borda + glifo do Segoe MDL2 Assets.
    # O CheckBox padrão desenha o "visto" na cor do texto (some no tema escuro).
    param($Parent, [string]$Text, [bool]$Checked = $false, [int]$X = 0, [int]$Y = 0, [int]$W = 600)
    $b = New-Object System.Windows.Forms.Button
    $b.Text = $Text
    $b.Font = UiFont 10
    $b.ForeColor = PC 'Text'
    $b.BackColor = PC 'Card'
    $b.FlatStyle = [System.Windows.Forms.FlatStyle]::Flat
    $b.UseVisualStyleBackColor = $false
    $b.TextAlign = [System.Drawing.ContentAlignment]::MiddleLeft
    $b.Padding = New-Object System.Windows.Forms.Padding(28, 0, 0, 0)
    $b.UseMnemonic = $false
    $b.FlatAppearance.BorderSize = 0
    $b.FlatAppearance.MouseOverBackColor = PC 'Card'
    $b.FlatAppearance.MouseDownBackColor = PC 'Card'
    $b.Cursor = [System.Windows.Forms.Cursors]::Hand
    $b.Location = [System.Drawing.Point]::new($X, $Y)
    $b.Size = [System.Drawing.Size]::new($W, 24)
    if ($Parent) { $Parent.Controls.Add($b) }
    $glyph = New-UiLabel $b '' 12 'Regular' 'Muted' 6 0 20 24 'Segoe MDL2 Assets' 'MiddleCenter'
    $glyph.BackColor = PC 'Card'
    $glyph.Cursor = [System.Windows.Forms.Cursors]::Hand
    $glyph.Add_Click({ $b.PerformClick() }.GetNewClosure())
    $handlers = New-Object System.Collections.ArrayList
    $checkedColor = PC 'Accent'
    $glyphOffColor = PC 'Muted'
    $b | Add-Member -MemberType NoteProperty -Name Checked -Value ([bool]$Checked)
    $b | Add-Member -MemberType NoteProperty -Name _handlers -Value $handlers
    $paint = {
        if ($b.Checked) {
            $glyph.Text = [string][char]0xE73D
            $glyph.ForeColor = $checkedColor
        } else {
            $glyph.Text = [string][char]0xE739
            $glyph.ForeColor = $glyphOffColor
        }
        $b.Invalidate()
    }.GetNewClosure()
    $b | Add-Member -MemberType NoteProperty -Name _paint -Value $paint
    $b | Add-Member -MemberType ScriptMethod -Name SetChecked -Value {
        param([bool]$Value, [bool]$Notify = $true)
        $old = [bool]$this.Checked
        $this.Checked = [bool]$Value
        & $this._paint
        if ($Notify -and $old -ne $this.Checked) {
            foreach ($sb in $this._handlers) { & $sb }
        }
    }
    $b | Add-Member -MemberType ScriptMethod -Name Add_CheckedChanged -Value {
        param([scriptblock]$Handler)
        [void]$this._handlers.Add($Handler)
    }
    $b.Add_Click({ $b.SetChecked((-not [bool]$b.Checked), $true) }.GetNewClosure())
    & $paint
    return $b
}

function New-UiTimer {
    $t = New-Object System.Windows.Forms.Timer
    $t.Interval = 200
    return $t
}

# ---------------------------------------------------------------------------
# Estado do assistente
# ---------------------------------------------------------------------------

$defaultDest = Join-Path $env:LOCALAPPDATA 'LogiBateria'
if ($script:Cli.Destino) {
    $defaultDest = [Environment]::ExpandEnvironmentVariables([string]$script:Cli.Destino)
}
$autoState = Get-LogiAutostartState
$autoDefault = $true
if ($script:Cli.SemAutostart) { $autoDefault = $false }

$script:state = @{
    Cli = $script:Cli
    Source = $script:Src
    Dest = $defaultDest
    Auto = [bool]$script:Cli.Auto
    SnapDir = [string]$script:Cli.SnapDir
    Installed = $null
    Pages = @{}
    Page = ''
    DestBox = $null
    ChkShortcut = $null
    ChkAutostart = $null
    ChkLaunch = $null
    LaunchHint = $null
    FolderHint = $null
    RunPanel = $null
    RunLabel = $null
    ProgStep = $null
    ProgPct = $null
    ProgTrack = $null
    ProgFill = $null
    LogBox = $null
    FinishRows = $null
    ErrorText = $null
    ErrorLog = $null
    JobDir = ''
    JobFile = ''
    ProgressFile = ''
    Worker = $null
    RunTimer = $null
    AutoTimer = $null
    AutoPhase = ''
    AutoTicks = 0
    Running = $false
    LastLog = ''
    Outcome = ''
    Result = $null
    ErrorMessage = ''
    SnapMidDone = $false
}

function Save-WizardSnapshot([string]$Name) {
    if (-not $script:state.SnapDir) { return }
    try {
        $dir = $script:state.SnapDir
        if (-not (Test-Path -LiteralPath $dir)) { New-Item -ItemType Directory -Path $dir -Force | Out-Null }
        $b = $script:form.Bounds
        $bmp = New-Object System.Drawing.Bitmap($b.Width, $b.Height)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        try { $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size) } finally { $g.Dispose() }
        $bmp.Save((Join-Path $dir ($Name + '.png')), [System.Drawing.Imaging.ImageFormat]::Png)
        $bmp.Dispose()
    } catch { }
}

# ---------------------------------------------------------------------------
# Páginas do assistente
# ---------------------------------------------------------------------------

function Add-WizardSeparator {
    param($Page, [int]$Y)
    $line = New-UiPanel $Page 0 $Y 760 1 'Border'
    $line.Anchor = [System.Windows.Forms.AnchorStyles]::Top -bor [System.Windows.Forms.AnchorStyles]::Left -bor [System.Windows.Forms.AnchorStyles]::Right
    return $line
}

function Get-IcoBitmap([string]$Path, [int]$Size = 64) {
    # O .ico guarda cada tamanho como PNG; lemos o quadro desejado direto,
    # pois Icon.ToBitmap() embaralha os quadros PNG em alguns casos.
    try {
        $bytes = [System.IO.File]::ReadAllBytes($Path)
        if ($bytes.Length -lt 6) { return $null }
        $count = [BitConverter]::ToUInt16($bytes, 4)
        $best = $null
        $bestScore = 99999
        for ($i = 0; $i -lt $count; $i++) {
            $o = 6 + ($i * 16)
            if ($o + 16 -gt $bytes.Length) { break }
            $w = [int]$bytes[$o]
            if ($w -eq 0) { $w = 256 }
            $len = [BitConverter]::ToUInt32($bytes, $o + 8)
            $off = [BitConverter]::ToUInt32($bytes, $o + 12)
            if ($off + $len -gt $bytes.Length) { continue }
            if ($bytes[$off] -eq 0x89 -and $bytes[$off + 1] -eq 0x50) {
                $score = [Math]::Abs($w - $Size)
                if ($score -lt $bestScore) {
                    $bestScore = $score
                    $best = @{ off = [int]$off; len = [int]$len }
                }
            }
        }
        if ($best) {
            $stream = New-Object System.IO.MemoryStream($bytes, $best.off, $best.len)
            try {
                $img = [System.Drawing.Image]::FromStream($stream)
                try { return (New-Object System.Drawing.Bitmap($img)) } finally { $img.Dispose() }
            } finally { $stream.Dispose() }
        }
    } catch { }
    return $null
}

function New-WizardWelcomePage {
    $page = New-UiPanel $script:form 0 0 760 560 'Bg'
    $page.Dock = [System.Windows.Forms.DockStyle]::Fill

    $iconPath = Join-Path $script:Src 'icone.ico'
    $shown = $false
    if (Test-Path -LiteralPath $iconPath) {
        $bmp = Get-IcoBitmap $iconPath 64
        if ($bmp) {
            $pb = New-Object System.Windows.Forms.PictureBox
            $pb.Location = [System.Drawing.Point]::new(32, 24)
            $pb.Size = [System.Drawing.Size]::new(64, 64)
            $pb.BackColor = [System.Drawing.Color]::Transparent
            $pb.SizeMode = [System.Windows.Forms.PictureBoxSizeMode]::Zoom
            $pb.Image = $bmp
            $page.Controls.Add($pb)
            $shown = $true
        }
    }
    if (-not $shown) {
        [void](New-UiLabel $page ([char]0xE896) 24 'Regular' 'Accent' 32 24 64 64 'Segoe MDL2 Assets' 'MiddleCenter')
    }

    [void](New-UiLabel $page 'Instalar o Logi Bateria' 22 'Bold' 'Text' 116 24 612 40)
    [void](New-UiLabel $page ("Versão {0}  ·  a bateria dos seus aparelhos na barra de tarefas" -f $script:LogiVersion) 10 'Regular' 'Muted' 118 66 610 24)
    [void](Add-WizardSeparator $page 108)

    $intro = 'Este assistente instala o Logi Bateria neste computador em poucos passos. Os arquivos são conferidos antes e depois da cópia, e suas preferências são preservadas.'
    [void](New-UiLabel $page $intro 10 'Regular' 'Text' 32 128 696 46)

    $card = New-UiCard $page 32 184 696 112
    [void](New-UiLabel $card 'VERSÃO NOVA' 8 'Bold' 'Muted' 18 14 300 16)
    [void](New-UiLabel $card ([string]$script:LogiVersion) 12 'Bold' 'Text' 18 32 300 26)
    [void](New-UiLabel $card 'INSTALAÇÃO ATUAL' 8 'Bold' 'Muted' 350 14 328 16)
    $script:state.InstalledVal = New-UiLabel $card '' 10 'Regular' 'Text' 350 34 328 24
    $script:state.InstalledVal.AutoEllipsis = $true
    [void](New-UiLabel $card 'Suas preferências ficam em %APPDATA%\LogiBateria e não são apagadas durante a instalação.' 8.5 'Regular' 'Muted' 18 78 660 20)

    $card = New-UiCard $page 32 310 696 172
    [void](New-UiLabel $card 'O que será feito' 10 'Bold' 'Text' 18 14 660 20)
    $steps = @(
        'Conferir a integridade dos arquivos do programa (SHA-256)',
        'Garantir o Python 3.13 e as bibliotecas hidapi, pystray e pillow',
        'Preservar suas preferências com cópia de segurança automática',
        'Copiar o programa, conferir a cópia e criar os atalhos'
    )
    for ($i = 0; $i -lt $steps.Count; $i++) {
        $y = 44 + ($i * 30)
        $chip = New-UiLabel $card ([string]($i + 1)) 8 'Bold' 'Accent' 18 $y 20 20 'Segoe UI' 'MiddleCenter'
        $chip.BackColor = PC 'AccentSoft'
        [void](New-UiLabel $card $steps[$i] 9.5 'Regular' 'Text' 50 ($y + 1) 628 22)
    }

    [void](Add-WizardSeparator $page 500)
    [void](New-UiLabel $page 'O Logi Bateria é somente leitura: não pareia aparelhos nem envia dados.' 8.5 'Regular' 'Muted' 32 523 420 20)
    $btnCancel = New-UiButton $page 'Cancelar' 'Secondary' 476 514 108 36
    $btnNext = New-UiButton $page 'Continuar' 'Primary' 596 514 132 36
    $btnCancel.Add_Click({ $script:form.Close() })
    $btnNext.Add_Click({ Show-WizardPage 'options' })
    $script:state.BtnNext = $btnNext
    $script:state.BtnWelcomeCancel = $btnCancel
    return $page
}

function New-WizardOptionsPage {
    $page = New-UiPanel $script:form 0 0 760 560 'Bg'
    $page.Dock = [System.Windows.Forms.DockStyle]::Fill

    [void](New-UiLabel $page 'Opções de instalação' 18 'Bold' 'Text' 32 22 696 34)
    [void](New-UiLabel $page 'Escolha onde instalar e o que configurar antes de continuar.' 9.5 'Regular' 'Muted' 33 58 690 22)
    [void](Add-WizardSeparator $page 92)

    $card = New-UiCard $page 32 108 696 116
    [void](New-UiLabel $card 'Pasta de instalação' 10 'Bold' 'Text' 18 14 660 20)
    $box = New-Object System.Windows.Forms.TextBox
    $box.Font = UiFont 10
    $box.BackColor = PC 'InputBg'
    $box.ForeColor = PC 'Text'
    $box.BorderStyle = [System.Windows.Forms.BorderStyle]::FixedSingle
    $box.Location = [System.Drawing.Point]::new(18, 40)
    $box.Size = [System.Drawing.Size]::new(548, 28)
    $box.Text = $script:state.Dest
    $card.Controls.Add($box)
    $script:state.DestBox = $box
    $btnChoose = New-UiButton $card 'Escolher...' 'Secondary' 578 38 100 32
    $btnChoose.Add_Click({
        $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
        $dlg.Description = 'Escolha a pasta onde o Logi Bateria será instalado'
        $dlg.ShowNewFolderButton = $true
        try {
            $cur = [Environment]::ExpandEnvironmentVariables($script:state.DestBox.Text.Trim())
            if ($cur -and (Test-Path -LiteralPath $cur)) { $dlg.SelectedPath = $cur }
            elseif ($cur -and (Test-Path -LiteralPath (Split-Path -Parent $cur))) { $dlg.SelectedPath = (Split-Path -Parent $cur) }
        } catch { }
        if ($dlg.ShowDialog($script:form) -eq [System.Windows.Forms.DialogResult]::OK) {
            $script:state.DestBox.Text = $dlg.SelectedPath
            Update-FolderHint
        }
        $dlg.Dispose()
    })
    $script:state.FolderHint = New-UiLabel $card '' 8.5 'Regular' 'Muted' 18 80 660 20
    $script:state.FolderHint.AutoEllipsis = $true
    $box.Add_TextChanged({ Update-FolderHint })
    $box.Add_Leave({ Update-FolderHint })

    $card = New-UiCard $page 32 236 696 184
    [void](New-UiLabel $card 'Atalhos e inicialização' 10 'Bold' 'Text' 18 14 660 20)
    $chkShortcut = New-UiCheck $card 'Criar atalho no Menu Iniciar' (-not $script:Cli.SemAtalho) 18 42 640
    [void](New-UiLabel $card 'Adiciona o Logi Bateria ao Menu Iniciar.' 8.5 'Regular' 'Muted' 46 65 640 18)
    $chkAutostart = New-UiCheck $card 'Iniciar com o Windows' ([bool]$script:autoDefault) 18 90 640
    $autoHint = 'Abre o Logi Bateria automaticamente ao entrar no Windows.'
    if ($autoState.Exists -and -not $autoState.IsPythonApp) {
        $autoHint = 'Já existe uma inicialização automática do Logi Bateria; marcar substitui pelo caminho novo, desmarcar desliga.'
    }
    [void](New-UiLabel $card $autoHint 8.5 'Regular' 'Muted' 46 113 640 18)
    $chkLaunch = New-UiCheck $card 'Abrir o Logi Bateria ao concluir' (-not $script:Cli.NoLaunch) 18 138 640
    $script:state.LaunchHint = New-UiLabel $card '' 8.5 'Regular' 'Muted' 46 161 640 18
    $chkLaunch.Add_CheckedChanged({ Update-LaunchHint })
    $script:state.ChkShortcut = $chkShortcut
    $script:state.ChkAutostart = $chkAutostart
    $script:state.ChkLaunch = $chkLaunch

    # aviso de app aberto (visível só quando há processo rodando a partir do destino)
    $run = New-UiPanel $page 32 428 696 54 'WarnBg'
    Add-UiBorder $run 'WarnBorder'
    $run.Visible = $false
    [void](New-UiLabel $run ([char]0xE7BA) 12 'Regular' 'Warn' 14 14 24 24 'Segoe MDL2 Assets' 'MiddleCenter')
    $runLbl = New-UiLabel $run '' 9.5 'Regular' 'Text' 44 15 512 24
    $runLbl.AutoEllipsis = $true
    $btnClose = New-UiButton $run 'Fechar agora' 'Secondary' 566 11 116 32
    $btnClose.Add_Click({ Close-RunningForInstall $true })
    $script:state.RunPanel = $run
    $script:state.RunLabel = $runLbl

    [void](Add-WizardSeparator $page 500)
    $btnBack = New-UiButton $page 'Voltar' 'Secondary' 32 514 108 36
    $btnCancel = New-UiButton $page 'Cancelar' 'Secondary' 476 514 108 36
    $btnInstall = New-UiButton $page 'Instalar' 'Primary' 596 514 132 36
    $btnBack.Add_Click({ Show-WizardPage 'welcome' })
    $btnCancel.Add_Click({ $script:form.Close() })
    $btnInstall.Add_Click({ Invoke-WizardInstallClick })
    $script:state.BtnBack = $btnBack
    $script:state.BtnOptionsCancel = $btnCancel
    $script:state.BtnInstall = $btnInstall
    return $page
}

function New-WizardProgressPage {
    $page = New-UiPanel $script:form 0 0 760 560 'Bg'
    $page.Dock = [System.Windows.Forms.DockStyle]::Fill

    [void](New-UiLabel $page 'Instalando o Logi Bateria' 18 'Bold' 'Text' 32 22 696 34)
    [void](New-UiLabel $page 'Aguarde enquanto os arquivos são conferidos e copiados. Não feche esta janela.' 9.5 'Regular' 'Muted' 33 58 690 22)
    [void](Add-WizardSeparator $page 92)

    $script:state.ProgStep = New-UiLabel $page 'Preparando a instalação...' 10.5 'Bold' 'Text' 32 108 604 22
    $script:state.ProgStep.AutoEllipsis = $true
    $script:state.ProgPct = New-UiLabel $page '0%' 10 'Bold' 'Accent' 644 108 84 22 'Segoe UI' 'MiddleRight'

    $track = New-UiPanel $page 32 140 696 8 'Track'
    $fill = New-UiPanel $track 0 0 0 8 'Accent'
    $script:state.ProgTrack = $track
    $script:state.ProgFill = $fill

    $logWrap = New-UiPanel $page 32 164 696 316 'Border'
    $log = New-Object System.Windows.Forms.TextBox
    $log.Multiline = $true
    $log.ReadOnly = $true
    $log.ScrollBars = [System.Windows.Forms.ScrollBars]::Vertical
    $log.WordWrap = $false
    $log.BorderStyle = [System.Windows.Forms.BorderStyle]::None
    $log.BackColor = PC 'LogBg'
    $log.ForeColor = PC 'Text'
    $log.Font = UiFont 8.5 'Regular' 'Consolas'
    $log.Location = [System.Drawing.Point]::new(1, 1)
    $log.Size = [System.Drawing.Size]::new(694, 314)
    $log.Anchor = [System.Windows.Forms.AnchorStyles]::Top -bor [System.Windows.Forms.AnchorStyles]::Bottom -bor [System.Windows.Forms.AnchorStyles]::Left -bor [System.Windows.Forms.AnchorStyles]::Right
    $logWrap.Controls.Add($log)
    $script:state.LogBox = $log

    [void](New-UiLabel $page 'O registro completo da instalação fica em %LOCALAPPDATA%\LogiBateria\instalacao.log.' 8.5 'Regular' 'Muted' 32 486 696 18)
    return $page
}

function New-WizardFinishPage {
    $page = New-UiPanel $script:form 0 0 760 560 'Bg'
    $page.Dock = [System.Windows.Forms.DockStyle]::Fill

    [void](New-UiLabel $page ([char]0xE73E) 28 'Regular' 'Ok' 32 24 56 56 'Segoe MDL2 Assets' 'MiddleCenter')
    [void](New-UiLabel $page 'Instalação concluída' 20 'Bold' 'Text' 100 26 620 38)
    [void](New-UiLabel $page ("O Logi Bateria {0} foi instalado e está pronto para usar." -f $script:LogiVersion) 10 'Regular' 'Muted' 102 66 618 24)
    [void](Add-WizardSeparator $page 104)

    $card = New-UiCard $page 32 122 696 264
    $labels = @('Instalado em', 'Atalhos', 'Preferências', 'Registro da instalação', 'Próximo passo')
    $script:state.FinishRows = @()
    for ($i = 0; $i -lt $labels.Count; $i++) {
        $y = 14 + ($i * 49)
        [void](New-UiLabel $card $labels[$i] 8.5 'Bold' 'Muted' 18 $y 660 16)
        $val = New-UiLabel $card '' 9.5 'Regular' 'Text' 18 ($y + 18) 660 22
        $val.AutoEllipsis = $true
        $script:state.FinishRows += $val
    }

    $note = 'O Logi Bateria apenas lê a bateria dos aparelhos: não pareia, não muda modos e não envia comandos de configuração. Relatórios e logs não guardam MACs nem seriais completos.'
    [void](New-UiLabel $page $note 8.5 'Regular' 'Muted' 32 398 696 44)

    [void](Add-WizardSeparator $page 500)
    $btnFolder = New-UiButton $page 'Abrir pasta' 'Secondary' 32 514 120 36
    $btnFinish = New-UiButton $page 'Concluir' 'Primary' 596 514 132 36
    $btnFolder.Add_Click({ Open-InstallFolder })
    $btnFinish.Add_Click({ $script:form.Close() })
    $script:state.BtnOpenFolder = $btnFolder
    $script:state.BtnFinish = $btnFinish
    return $page
}

function New-WizardErrorPage {
    $page = New-UiPanel $script:form 0 0 760 560 'Bg'
    $page.Dock = [System.Windows.Forms.DockStyle]::Fill

    [void](New-UiLabel $page ([char]0xE783) 28 'Regular' 'Danger' 32 24 56 56 'Segoe MDL2 Assets' 'MiddleCenter')
    [void](New-UiLabel $page 'Não foi possível instalar' 20 'Bold' 'Text' 100 26 620 38)
    [void](New-UiLabel $page 'Confira a mensagem abaixo. Suas preferências não foram apagadas.' 10 'Regular' 'Muted' 102 66 618 24)
    [void](Add-WizardSeparator $page 104)

    $card = New-UiCard $page 32 122 696 264
    [void](New-UiLabel $card 'O que aconteceu' 10 'Bold' 'Text' 18 14 660 20)
    $script:state.ErrorText = New-UiLabel $card '' 9.5 'Regular' 'Text' 18 42 660 142
    [void](New-UiLabel $card 'REGISTRO COMPLETO' 8 'Bold' 'Muted' 18 190 660 16)
    $script:state.ErrorLog = New-UiLabel $card '' 9 'Regular' 'Muted' 18 210 660 40

    $hint = 'Dica: verifique a pasta escolhida, o espaço em disco e a conexão com a internet. Se o Logi Bateria estiver aberto, feche-o e tente de novo.'
    [void](New-UiLabel $page $hint 9 'Regular' 'Muted' 32 404 696 40)

    [void](Add-WizardSeparator $page 500)
    $btnLog = New-UiButton $page 'Abrir registro' 'Secondary' 32 514 124 36
    $btnErrBack = New-UiButton $page 'Voltar às opções' 'Secondary' 436 514 148 36
    $btnErrClose = New-UiButton $page 'Fechar' 'Primary' 596 514 132 36
    $btnLog.Add_Click({ Open-InstallLog })
    $btnErrBack.Add_Click({ Show-WizardPage 'options' })
    $btnErrClose.Add_Click({ $script:form.Close() })
    $script:state.BtnOpenLog = $btnLog
    $script:state.BtnErrorBack = $btnErrBack
    $script:state.BtnErrorClose = $btnErrClose
    return $page
}

# ---------------------------------------------------------------------------
# Regras e navegação
# ---------------------------------------------------------------------------

function Get-WizardRes {
    param($Obj, [string]$Name, $Default = '')
    if ($null -eq $Obj) { return $Default }
    if ($Obj -is [System.Collections.IDictionary]) {
        if ($Obj.Contains($Name) -and $null -ne $Obj[$Name]) { return $Obj[$Name] }
        return $Default
    }
    $p = $Obj.PSObject.Properties[$Name]
    if ($p -and $null -ne $p.Value) { return $p.Value }
    return $Default
}

function Get-NormalizedDest([string]$Raw) {
    $t = ''
    if ($Raw) { $t = [Environment]::ExpandEnvironmentVariables($Raw.Trim().Trim('"')) }
    if (-not $t) { return $null }
    if (-not [IO.Path]::IsPathRooted($t)) { return $null }
    try {
        $full = [IO.Path]::GetFullPath($t)
        if ($full -match '^[A-Za-z]:\\?$') { return $null }
        if ($full.Length -gt 3) { $full = $full.TrimEnd('\') }
        return $full
    } catch { return $null }
}

function Update-InstalledInfo {
    $val = $script:state.InstalledVal
    if (-not $val) { return }
    $dest = $null
    if ($script:state.DestBox) { $dest = Get-NormalizedDest $script:state.DestBox.Text }
    if (-not $dest) { $dest = Join-Path $env:LOCALAPPDATA 'LogiBateria' }
    $appDir = Join-Path $dest 'app'
    $ver = Get-LogiInstalledVersion -AppDir $appDir
    if ($ver) {
        $script:state.Installed = $ver
        if ($ver -eq $script:LogiVersion) {
            $val.Text = ("Versão {0} — mesma versão; será reinstalada" -f $ver)
        } else {
            $val.Text = ("Versão {0} — será atualizada para {1}" -f $ver, $script:LogiVersion)
        }
    } else {
        $script:state.Installed = $null
        $val.Text = 'Nenhuma instalação encontrada'
    }
}

function Update-FolderHint {
    $hint = $script:state.FolderHint
    if (-not $hint) { return }
    $base = 'O programa é copiado para a subpasta app. As preferências continuam em %APPDATA%\LogiBateria.'
    $dest = Get-NormalizedDest $script:state.DestBox.Text
    if (-not $dest) { $hint.Text = $base; return }
    $ver = Get-LogiInstalledVersion -AppDir (Join-Path $dest 'app')
    if ($ver) {
        if ($ver -eq $script:LogiVersion) {
            $hint.Text = ("Já existe a versão {0} nessa pasta: os arquivos serão conferidos e reinstalados." -f $ver)
        } else {
            $hint.Text = ("Já existe a versão {0} nessa pasta: ela será atualizada para a {1}." -f $ver, $script:LogiVersion)
        }
    } else {
        $hint.Text = $base
    }
}

function Update-LaunchHint {
    $lbl = $script:state.LaunchHint
    if (-not $lbl) { return }
    if ($script:state.ChkLaunch.Checked) {
        $lbl.Text = 'O programa abre assim que a instalação terminar.'
    } else {
        $lbl.Text = 'Você poderá abrir pelo Menu Iniciar quando quiser.'
    }
}

function Refresh-RunningState {
    $st = $script:state
    $running = @()
    $dest = $null
    if ($st.DestBox) { $dest = Get-NormalizedDest $st.DestBox.Text }
    if ($dest) { $running = @(Get-LogiRunning -Destination $dest) }
    $st.RunningProcs = $running
    $panel = $st.RunPanel
    if ($panel) {
        if ($running.Count -gt 0) {
            if ($running.Count -gt 1) {
                $st.RunLabel.Text = ("O Logi Bateria está aberto ({0} processos) e precisa ser fechado para instalar." -f $running.Count)
            } else {
                $st.RunLabel.Text = 'O Logi Bateria está aberto e precisa ser fechado para instalar.'
            }
            $panel.Visible = $true
        } else {
            $panel.Visible = $false
        }
    }
    return $running
}

function Close-RunningForInstall([bool]$Quiet = $false) {
    $st = $script:state
    $running = Refresh-RunningState
    if ($running.Count -eq 0) { return $true }
    Stop-LogiRunning -Processes @($running)
    Start-Sleep -Milliseconds 700
    $left = @(Refresh-RunningState)
    if ($left.Count -eq 0) {
        if (-not $Quiet -and $st.RunPanel) { $st.RunPanel.Visible = $false }
        return $true
    }
    if ($st.RunPanel) {
        $st.RunLabel.Text = 'Não foi possível fechar o Logi Bateria. Saia pelo menu do widget (Sair) e tente de novo.'
        $st.RunPanel.Visible = $true
    }
    return $false
}

function Show-WizardPage([string]$Name) {
    $st = $script:state
    if (-not $st.Pages.ContainsKey($Name)) { return }
    foreach ($k in $st.Pages.Keys) { $st.Pages[$k].Visible = $false }
    $page = $st.Pages[$Name]
    $page.Visible = $true
    $page.BringToFront()
    $st.Page = $Name
    $form = $script:form
    $form.AcceptButton = $null
    $form.CancelButton = $null
    switch ($Name) {
        'welcome' {
            $form.AcceptButton = $st.BtnNext
            $form.CancelButton = $st.BtnWelcomeCancel
            Update-InstalledInfo
            try { $st.BtnNext.Focus() } catch { }
        }
        'options' {
            $form.AcceptButton = $st.BtnInstall
            $form.CancelButton = $st.BtnOptionsCancel
            Update-FolderHint
            Update-LaunchHint
            [void](Refresh-RunningState)
            try { $st.DestBox.Focus() } catch { }
        }
        'finish' {
            $form.AcceptButton = $st.BtnFinish
            $form.CancelButton = $st.BtnFinish
            try { $st.BtnFinish.Focus() } catch { }
        }
        'error' {
            $form.AcceptButton = $st.BtnErrorClose
            $form.CancelButton = $st.BtnErrorClose
            try { $st.BtnErrorClose.Focus() } catch { }
        }
    }
    if ($st.Auto) {
        if ($Name -eq 'finish') { Start-AutoCloseTimer '04_conclusao' }
        elseif ($Name -eq 'error') { Start-AutoCloseTimer '04_erro' }
    }
}

function Invoke-WizardInstallClick {
    $st = $script:state
    $dest = Get-NormalizedDest $st.DestBox.Text
    if (-not $dest) {
        if ($st.Auto) { Show-WizardError 'A pasta de instalação informada não é um caminho completo válido.'; return }
        [void][System.Windows.Forms.MessageBox]::Show($script:form,
            'Informe uma pasta de instalação válida (caminho completo), como C:\Users\SeuNome\AppData\Local\LogiBateria.',
            'Instalar o Logi Bateria', 'OK', 'Warning')
        $st.DestBox.Focus()
        return
    }
    $srcN = [IO.Path]::GetFullPath($script:Src).TrimEnd('\').ToLowerInvariant()
    $appN = (Join-Path $dest 'app').ToLowerInvariant()
    if ($srcN -eq $appN -or $srcN.StartsWith($appN + '\')) {
        if ($st.Auto) { Show-WizardError 'A pasta escolhida contém os próprios arquivos do instalador. Escolha outra pasta.'; return }
        [void][System.Windows.Forms.MessageBox]::Show($script:form,
            'A pasta escolhida contém os próprios arquivos do instalador. Escolha outra pasta.',
            'Instalar o Logi Bateria', 'OK', 'Warning')
        return
    }
    if ($st.DestBox.Text -ne $dest) { $st.DestBox.Text = $dest }
    Update-FolderHint
    $running = @(Refresh-RunningState)
    if ($running.Count -gt 0) {
        if ($st.Auto) {
            if (-not (Close-RunningForInstall $true)) {
                Show-WizardError 'Não foi possível fechar o Logi Bateria que está em execução. Saia pelo menu do widget e tente de novo.'
                return
            }
        } else {
            $ans = [System.Windows.Forms.MessageBox]::Show($script:form,
                'O Logi Bateria está aberto. Deseja fechá-lo agora para continuar a instalação?',
                'Instalar o Logi Bateria', [System.Windows.Forms.MessageBoxButtons]::YesNo,
                [System.Windows.Forms.MessageBoxIcon]::Question)
            if ($ans -ne [System.Windows.Forms.DialogResult]::Yes) { return }
            if (-not (Close-RunningForInstall $true)) {
                [void][System.Windows.Forms.MessageBox]::Show($script:form,
                    'Não foi possível fechar o Logi Bateria. Saia pelo menu do widget (Sair) e clique em Instalar de novo.',
                    'Instalar o Logi Bateria', 'OK', 'Warning')
                return
            }
        }
    }
    Start-WizardInstall
}

function Start-WizardInstall {
    $st = $script:state
    $dest = Get-NormalizedDest $st.DestBox.Text
    $st.Dest = $dest
    $st.Outcome = ''
    $st.Result = $null
    $st.ErrorMessage = ''
    $st.LastLog = ''
    $st.SnapMidDone = $false
    $st.LogPath = ''
    $st.Running = $true

    $jobDir = Join-Path $env:TEMP ('LogiBateriaInstalar-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $jobDir -Force | Out-Null
    $st.JobDir = $jobDir
    $st.JobFile = Join-Path $jobDir 'job.json'
    $st.ProgressFile = Join-Path $jobDir 'progresso.json'
    $logDir = Join-Path $env:LOCALAPPDATA 'LogiBateria'
    $logFile = Join-Path $logDir 'instalacao.log'
    try { if (-not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Path $logDir -Force | Out-Null } } catch { }

    $job = [ordered]@{
        SourceDir = $script:Src
        Destination = $dest
        Shortcut = [bool]$st.ChkShortcut.Checked
        Autostart = [bool]$st.ChkAutostart.Checked
        Launch = [bool]$st.ChkLaunch.Checked
        SkipDeps = [bool]$script:Cli.SemDeps
        ProgressFile = $st.ProgressFile
        LogFile = $logFile
    }
    $enc = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($st.JobFile, ($job | ConvertTo-Json -Depth 4), $enc)

    if ($st.ProgStep) { $st.ProgStep.Text = 'Preparando a instalação...' }
    if ($st.ProgPct) { $st.ProgPct.Text = '0%' }
    if ($st.ProgFill) { $st.ProgFill.Width = 0 }
    if ($st.LogBox) { $st.LogBox.Text = '' }

    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = (Get-Process -Id $PID).Path
        $psi.Arguments = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $script:ScriptPath + '" -Worker -JobFile "' + $st.JobFile + '"'
        $psi.UseShellExecute = $false
        $psi.CreateNoWindow = $true
        $psi.WorkingDirectory = $script:Src
        $st.Worker = [System.Diagnostics.Process]::Start($psi)
    } catch {
        $st.Running = $false
        Show-WizardError ("Não foi possível iniciar o instalador em segundo plano: " + $_.Exception.Message)
        return
    }

    Show-WizardPage 'progress'
    [System.Windows.Forms.Application]::DoEvents()
    Start-Sleep -Milliseconds 150
    [System.Windows.Forms.Application]::DoEvents()
    Save-WizardSnapshot '03_progresso'

    if (-not $st.RunTimer) {
        $st.RunTimer = New-UiTimer
        $st.RunTimer.Interval = 160
        $st.RunTimer.Add_Tick({ Update-WizardProgress })
    }
    $st.RunTimer.Start()
}

function Read-WizardProgressFile {
    $st = $script:state
    if (-not $st.ProgressFile) { return $null }
    if (-not (Test-Path -LiteralPath $st.ProgressFile)) { return $null }
    try {
        $raw = [System.IO.File]::ReadAllText($st.ProgressFile, [System.Text.Encoding]::UTF8)
        if (-not $raw -or -not $raw.Trim()) { return $null }
        return ($raw | ConvertFrom-Json)
    } catch { return $null }
}

function Update-WizardProgress {
    $st = $script:state
    if (-not $st.Running) { return }
    $obj = Read-WizardProgressFile

    if ($obj -and $obj.status -eq 'done') {
        $st.Outcome = 'done'
        $st.Result = $obj.result
        $st.Running = $false
        if ($st.RunTimer) { $st.RunTimer.Stop() }
        if ($st.ProgStep) { $st.ProgStep.Text = 'Concluído' }
        if ($st.ProgPct) { $st.ProgPct.Text = '100%' }
        if ($st.ProgTrack -and $st.ProgFill) { $st.ProgFill.Width = $st.ProgTrack.Width }
        $st.FinishDelay = [DateTime]::Now.AddMilliseconds(350)
        Show-WizardFinish
        return
    }
    if ($obj -and $obj.status -eq 'error') {
        $st.Running = $false
        if ($st.RunTimer) { $st.RunTimer.Stop() }
        $msg = [string]$obj.error
        if (-not $msg) { $msg = 'O instalador encontrou um erro inesperado.' }
        Show-WizardError $msg
        return
    }

    if ($obj) {
        $pct = 0
        try { $pct = [int]$obj.percent } catch { }
        if ($pct -lt 0) { $pct = 0 }
        if ($pct -gt 100) { $pct = 100 }
        if ($obj.title -and $st.ProgStep) { $st.ProgStep.Text = [string]$obj.title }
        if ($st.ProgPct) { $st.ProgPct.Text = ("{0}%" -f $pct) }
        if ($st.ProgTrack -and $st.ProgFill) {
            $w = [int][math]::Round($st.ProgTrack.Width * $pct / 100.0)
            if ($w -ne $st.ProgFill.Width) { $st.ProgFill.Width = $w }
        }
        if ($obj.log -and $st.LogBox) {
            $text = (@($obj.log) -join "`r`n")
            if ($text -ne $st.LastLog) {
                $st.LastLog = $text
                $st.LogBox.Text = $text
                $st.LogBox.SelectionStart = $st.LogBox.TextLength
                $st.LogBox.ScrollToCaret()
            }
        }
        if ($st.SnapDir -and -not $st.SnapMidDone -and $obj.title -and $pct -ge 12 -and $pct -lt 100) {
            $st.SnapMidDone = $true
            [System.Windows.Forms.Application]::DoEvents()
            Save-WizardSnapshot '03b_progresso'
        }
    }

    $gone = $false
    if ($st.Worker) { try { $gone = $st.Worker.HasExited } catch { $gone = $false } }
    if ($gone) {
        Start-Sleep -Milliseconds 200
        $obj2 = Read-WizardProgressFile
        if ($obj2 -and $obj2.status -eq 'done') {
            $st.Outcome = 'done'
            $st.Result = $obj2.result
            $st.Running = $false
            if ($st.RunTimer) { $st.RunTimer.Stop() }
            Show-WizardFinish
            return
        }
        if ($obj2 -and $obj2.status -eq 'error') {
            $st.Running = $false
            if ($st.RunTimer) { $st.RunTimer.Stop() }
            $msg = [string]$obj2.error
            if (-not $msg) { $msg = 'O instalador encontrou um erro inesperado.' }
            Show-WizardError $msg
            return
        }
        $st.Running = $false
        if ($st.RunTimer) { $st.RunTimer.Stop() }
        $code = ''
        try { $code = [string]$st.Worker.ExitCode } catch { }
        Show-WizardError ("O instalador foi interrompido antes de terminar (código {0}). Consulte o registro para mais detalhes." -f $code)
    }
}

function Show-WizardFinish {
    $st = $script:state
    $r = $st.Result
    $rows = $st.FinishRows
    if ($rows -and $rows.Count -ge 5) {
        $dest = [string](Get-WizardRes $r 'destination' $st.Dest)
        $shortcut = [bool](Get-WizardRes $r 'shortcut' $true)
        $autostart = [bool](Get-WizardRes $r 'autostart' $true)
        $backup = [string](Get-WizardRes $r 'backup' '')
        $log = [string](Get-WizardRes $r 'log' '')
        $launched = [bool](Get-WizardRes $r 'launched' $false)
        $parts = @()
        if ($shortcut) { $parts += 'Atalho no Menu Iniciar criado' } else { $parts += 'Sem atalho no Menu Iniciar' }
        if ($autostart) { $parts += 'início com o Windows ativado' } else { $parts += 'início com o Windows desativado' }
        $rows[0].Text = $dest
        $rows[1].Text = ($parts -join ' · ')
        if ($backup) {
            $rows[2].Text = ('Cópia em %APPDATA%\LogiBateria\' + (Split-Path -Leaf $backup))
        } else {
            $rows[2].Text = 'Nenhuma preferência anterior encontrada — os padrões serão usados.'
        }
        $rows[3].Text = $log
        if ($launched) { $rows[4].Text = 'O Logi Bateria já está em execução ao lado do relógio.' }
        elseif ($shortcut) { $rows[4].Text = 'Para abrir depois: Menu Iniciar > Logi Bateria.' }
        else { $rows[4].Text = 'O programa não foi aberto agora; abra-o pela pasta instalada quando quiser.' }
    }
    Show-WizardPage 'finish'
}

function Show-WizardError([string]$Message) {
    $st = $script:state
    $st.Outcome = 'error'
    $st.ErrorMessage = [string]$Message
    $logPath = Join-Path $env:LOCALAPPDATA 'LogiBateria\instalacao.log'
    $st.LogPath = $logPath
    if ($st.ErrorText) { $st.ErrorText.Text = [string]$Message }
    if ($st.ErrorLog) {
        if (Test-Path -LiteralPath $logPath) { $st.ErrorLog.Text = $logPath }
        else { $st.ErrorLog.Text = 'O registro ainda não foi criado. Pasta de dados: ' + (Join-Path $env:LOCALAPPDATA 'LogiBateria') }
    }
    $st.Running = $false
    if ($st.RunTimer) { $st.RunTimer.Stop() }
    Show-WizardPage 'error'
}

function Open-InstallFolder {
    $st = $script:state
    $p = $st.Dest
    if ($st.Result) {
        $d = [string](Get-WizardRes $st.Result 'destination' '')
        if ($d) { $p = $d }
    }
    try {
        if ($p -and (Test-Path -LiteralPath $p)) {
            Start-Process -FilePath 'explorer.exe' -ArgumentList ('"' + $p + '"')
        }
    } catch { }
}

function Open-InstallLog {
    $st = $script:state
    $p = $st.LogPath
    if (-not $p) { $p = Join-Path $env:LOCALAPPDATA 'LogiBateria\instalacao.log' }
    try {
        if (Test-Path -LiteralPath $p) {
            Start-Process -FilePath 'notepad.exe' -ArgumentList ('"' + $p + '"')
        } else {
            $dir = Split-Path -Parent $p
            if (Test-Path -LiteralPath $dir) { Start-Process -FilePath 'explorer.exe' -ArgumentList ('"' + $dir + '"') }
        }
    } catch { }
}

# ---------------------------------------------------------------------------
# Modo automático (usado nos testes de interface: --auto --snap-dir <pasta>)
# ---------------------------------------------------------------------------

function Start-AutoCloseTimer([string]$SnapName) {
    $st = $script:state
    $st.AutoFinalSnap = $SnapName
    if ($st.AutoCloseTimer) {
        try { $st.AutoCloseTimer.Stop(); $st.AutoCloseTimer.Dispose() } catch { }
        $st.AutoCloseTimer = $null
    }
    $t = New-UiTimer
    $t.Interval = 450
    $t.Add_Tick({
        $s = $script:state
        $tm = $s.AutoCloseTimer
        if ($tm) {
            try { $tm.Stop(); $tm.Dispose() } catch { }
            $s.AutoCloseTimer = $null
        }
        $name = [string]$s.AutoFinalSnap
        $s.AutoFinalSnap = ''
        try { [System.Windows.Forms.Application]::DoEvents(); Start-Sleep -Milliseconds 80 } catch { }
        if ($name) { Save-WizardSnapshot $name }
        if ($s.Outcome -eq 'error') { [Environment]::ExitCode = 1 }
        try { $script:form.Close() } catch { }
    })
    $st.AutoCloseTimer = $t
    $t.Start()
}

function Apply-CliOptionsToUi {
    $st = $script:state
    if ($script:Cli.Destino) {
        $d = Get-NormalizedDest ([string]$script:Cli.Destino)
        if ($d) { $st.DestBox.Text = $d }
    }
    $st.ChkShortcut.SetChecked((-not $script:Cli.SemAtalho), $false)
    $autoVal = [bool]$autoDefault
    if ($script:Cli.SemAutostart) { $autoVal = $false }
    $st.ChkAutostart.SetChecked($autoVal, $false)
    $st.ChkLaunch.SetChecked((-not $script:Cli.NoLaunch), $false)
    Update-FolderHint
    Update-LaunchHint
}

function Invoke-WizardAutoTick {
    $st = $script:state
    if (-not $st.Auto) { return }
    $st.AutoTicks = [int]$st.AutoTicks + 1
    if ($st.AutoPhase -eq 'welcome') {
        if ($st.AutoTicks -lt 2) { return }
        [System.Windows.Forms.Application]::DoEvents()
        Save-WizardSnapshot '01_boas-vindas'
        Apply-CliOptionsToUi
        Show-WizardPage 'options'
        $st.AutoPhase = 'options'
        $st.AutoTicks = 0
        return
    }
    if ($st.AutoPhase -eq 'options') {
        if ($st.AutoTicks -lt 2) { return }
        [System.Windows.Forms.Application]::DoEvents()
        Save-WizardSnapshot '02_opcoes'
        $st.AutoPhase = 'install'
        if ($st.AutoTimer) { $st.AutoTimer.Stop() }
        Invoke-WizardInstallClick
        return
    }
}

function Stop-WizardTimers {
    $st = $script:state
    foreach ($k in @('RunTimer', 'AutoTimer', 'AutoCloseTimer')) {
        $t = $st[$k]
        if ($t) {
            try { $t.Stop(); $t.Dispose() } catch { }
            $st[$k] = $null
        }
    }
}

function Remove-WizardJobDir {
    $st = $script:state
    if ($st.Worker) {
        try { if (-not $st.Worker.HasExited) { return } } catch { }
    }
    if ($st.JobDir -and (Test-Path -LiteralPath $st.JobDir)) {
        try { Remove-Item -LiteralPath $st.JobDir -Recurse -Force -ErrorAction SilentlyContinue } catch { }
    }
    $st.JobDir = ''
}

# ---------------------------------------------------------------------------
# Janela principal
# ---------------------------------------------------------------------------

$script:form = $null
$form = New-Object System.Windows.Forms.Form
$script:form = $form
$form.Text = 'Instalar o Logi Bateria'
$form.ClientSize = [System.Drawing.Size]::new(760, 560)
$form.StartPosition = [System.Windows.Forms.FormStartPosition]::CenterScreen
$form.FormBorderStyle = [System.Windows.Forms.FormBorderStyle]::FixedSingle
$form.MaximizeBox = $false
$form.Font = UiFont 9
$form.BackColor = PC 'Bg'
$form.AutoScaleDimensions = [System.Drawing.SizeF]::new(96, 96)
$form.AutoScaleMode = [System.Windows.Forms.AutoScaleMode]::Dpi
$form.KeyPreview = $true

$iconPath = Join-Path $script:Src 'icone.ico'
if (Test-Path -LiteralPath $iconPath) {
    try { $form.Icon = New-Object System.Drawing.Icon($iconPath) } catch { }
}

$form.Add_HandleCreated({
    try {
        if ($script:pal.Dark -and ([System.Management.Automation.PSTypeName]'LogiInstaller.Native').Type) {
            $v = 1
            [void][LogiInstaller.Native]::DwmSetWindowAttribute($script:form.Handle, 20, [ref]$v, 4)
        }
    } catch { }
})

$script:state.Pages['welcome'] = New-WizardWelcomePage
$script:state.Pages['options'] = New-WizardOptionsPage
$script:state.Pages['progress'] = New-WizardProgressPage
$script:state.Pages['finish'] = New-WizardFinishPage
$script:state.Pages['error'] = New-WizardErrorPage

$form.Add_Shown({
    $st = $script:state
    Update-InstalledInfo
    Update-FolderHint
    Update-LaunchHint
    Show-WizardPage 'welcome'
    [void](Refresh-RunningState)
    try { $script:form.Activate() } catch { }
    if ($st.Auto) {
        $script:form.TopMost = $true
        $st.AutoPhase = 'welcome'
        $st.AutoTicks = 0
        if (-not $st.AutoTimer) {
            $st.AutoTimer = New-UiTimer
            $st.AutoTimer.Interval = 500
            $st.AutoTimer.Add_Tick({ Invoke-WizardAutoTick })
        }
        $st.AutoTimer.Start()
    }
})

$form.Add_FormClosing({
    param($s, $e)
    if ($script:state.Running) {
        $e.Cancel = $true
        return
    }
    Stop-WizardTimers
})

$form.Add_FormClosed({
    Stop-WizardTimers
    Remove-WizardJobDir
    try { $script:state.Pages.Clear() } catch { }
})

[void]$form.ShowDialog()
[void]$form.Dispose()
exit ([int][Environment]::ExitCode)


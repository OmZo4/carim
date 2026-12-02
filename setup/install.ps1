# Installation de CARim (Windows), avec une fenêtre sympa. Lancé par "Installer CARim.bat".
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()

$Src  = Split-Path -Parent $PSScriptRoot
$Dest = Join-Path $env:LOCALAPPDATA "CARim"
$LogDir = Join-Path $env:TEMP "carim-install"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$sync = [hashtable]::Synchronized(@{ Step = 0; StepText = "On démarre..."; Done = $false; Error = $null })

# ------------------------------------------------------------------
# Le travail d'installation (tourne en arrière-plan, la fenêtre reste fluide)
# ------------------------------------------------------------------
$worker = {
  param($sync, $Src, $Dest, $LogDir)
  $ErrorActionPreference = "Continue"
  [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
  $ProgressPreference = "SilentlyContinue"

  function Run($exe, $argString, $name, $failText) {
    $p = Start-Process -FilePath $exe -ArgumentList $argString -Wait -PassThru -WindowStyle Hidden `
      -RedirectStandardOutput (Join-Path $LogDir "$name.out.txt") `
      -RedirectStandardError (Join-Path $LogDir "$name.err.txt")
    if ($p.ExitCode -ne 0) { throw "$failText (code $($p.ExitCode))" }
  }

  try {
    # Fermer CARim s'il tourne déjà (mise à jour)
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
      Where-Object { $_.CommandLine -like "*carim.pyw*" } |
      ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

    # 1. Python
    $sync.Step = 1; $sync.StepText = "Étape 1 sur 5 : Python"
    $Py = $null
    foreach ($v in "Python313", "Python312", "Python311") {
      foreach ($root in "$env:LOCALAPPDATA\Programs\Python", "$env:ProgramFiles") {
        $cand = Join-Path (Join-Path $root $v) "python.exe"
        if (-not $Py -and (Test-Path $cand)) { $Py = $cand }
      }
    }
    if ($Py) {
      $p = Start-Process -FilePath $Py -ArgumentList '-c "import tkinter"' -Wait -PassThru -WindowStyle Hidden
      if ($p.ExitCode -ne 0) { $Py = $null }
    }
    if (-not $Py) {
      $sync.StepText = "Étape 1 sur 5 : téléchargement de Python (25 Mo)"
      $installer = Join-Path $env:TEMP "python-3.12-installer.exe"
      Invoke-WebRequest "https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe" `
        -OutFile $installer -UseBasicParsing -ErrorAction Stop
      $sync.StepText = "Étape 1 sur 5 : installation de Python"
      Run $installer "/quiet InstallAllUsers=0 PrependPath=1 Include_tcltk=1 Include_pip=1 Include_test=0 Include_doc=0 Shortcuts=0" `
        "python-setup" "L'installation de Python a échoué"
      $Py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
    }
    if (-not (Test-Path $Py)) { throw "Python introuvable après l'installation." }

    # 2. Copie
    $sync.Step = 2; $sync.StepText = "Étape 2 sur 5 : copie de CARim"
    New-Item -ItemType Directory -Force -Path $Dest -ErrorAction Stop | Out-Null
    foreach ($item in "carim", "assets", "carim.pyw", "requirements.txt", "LISEZ-MOI.txt", "defaults.json") {
      $from = Join-Path $Src $item
      if (Test-Path $from) { Copy-Item $from -Destination $Dest -Recurse -Force -ErrorAction Stop }
    }

    # 3. Composants
    $sync.Step = 3; $sync.StepText = "Étape 3 sur 5 : installation des composants"
    $Venv = Join-Path $Dest ".venv"
    $VPy = "$Venv\Scripts\python.exe"
    if (-not (Test-Path $VPy)) { Run $Py "-m venv `"$Venv`"" "venv" "Impossible de préparer CARim" }
    Run $VPy "-m pip install --disable-pip-version-check --upgrade pip" "pip-upgrade" "Mise à jour de pip impossible"
    Run $VPy "-m pip install --disable-pip-version-check -r `"$Dest\requirements.txt`"" "pip" "Installation des composants impossible"

    # 4. Navigateur pour WhatsApp
    $sync.Step = 4; $sync.StepText = "Étape 4 sur 5 : navigateur pour WhatsApp (150 Mo)"
    Run $VPy "-m playwright install chromium" "browser" "Téléchargement du navigateur impossible"

    # 5. Icônes
    $sync.Step = 5; $sync.StepText = "Étape 5 sur 5 : icône sur le Bureau"
    $shell = New-Object -ComObject WScript.Shell
    foreach ($lnkPath in @(
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "CARim.lnk"),
        (Join-Path ([Environment]::GetFolderPath("Startup")) "CARim.lnk"))) {
      $lnk = $shell.CreateShortcut($lnkPath)
      $lnk.TargetPath = "$Venv\Scripts\pythonw.exe"
      $lnk.Arguments = "`"$Dest\carim.pyw`""
      $lnk.WorkingDirectory = $Dest
      $lnk.IconLocation = "$Dest\assets\carim.ico"
      $lnk.Description = "CARim : voitures électriques pas chères sur WhatsApp"
      $lnk.Save()
    }
    $sync.Step = 6
    $sync.Launch = "$Venv\Scripts\pythonw.exe"
    $sync.Done = $true
  } catch {
    $sync.Error = $_.Exception.Message
  }
}

# ------------------------------------------------------------------
# La fenêtre
# ------------------------------------------------------------------
$green = [System.Drawing.Color]::FromArgb(17, 194, 109)
$teal  = [System.Drawing.Color]::FromArgb(10, 125, 140)
$grey  = [System.Drawing.Color]::FromArgb(90, 100, 110)

$form = New-Object System.Windows.Forms.Form
$form.Text = "Installation de CARim"
$form.ClientSize = New-Object System.Drawing.Size(560, 600)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedSingle"
$form.MaximizeBox = $false
$form.BackColor = [System.Drawing.Color]::White
$form.TopMost = $true
$ico = Join-Path $Src "assets\carim.ico"
if (Test-Path $ico) { $form.Icon = New-Object System.Drawing.Icon($ico) }

$logo = New-Object System.Windows.Forms.PictureBox
$logo.SizeMode = "Zoom"; $logo.Location = New-Object System.Drawing.Point(80, 14)
$logo.Size = New-Object System.Drawing.Size(400, 133)
$logoFile = Join-Path $Src "assets\logo.png"
if (Test-Path $logoFile) { $logo.Image = [System.Drawing.Image]::FromFile($logoFile) }
$form.Controls.Add($logo)

# Le GIF : assets\attente.gif (remplacez-le par le vôtre, même nom)
$gif = New-Object System.Windows.Forms.PictureBox
$gif.SizeMode = "Zoom"; $gif.Location = New-Object System.Drawing.Point(60, 150)
$gif.Size = New-Object System.Drawing.Size(440, 240)
$gifFile = Join-Path $Src "assets\attente.gif"
if (Test-Path $gifFile) { $gif.Image = [System.Drawing.Image]::FromFile($gifFile) }
$form.Controls.Add($gif)

$title = New-Object System.Windows.Forms.Label
$title.Text = "STP laisse le programme charger :)"
$title.Font = New-Object System.Drawing.Font("Segoe UI", 18, [System.Drawing.FontStyle]::Bold)
$title.ForeColor = $teal; $title.TextAlign = "MiddleCenter"
$title.Location = New-Object System.Drawing.Point(10, 400); $title.Size = New-Object System.Drawing.Size(540, 44)
$form.Controls.Add($title)

$fun = New-Object System.Windows.Forms.Label
$fun.Font = New-Object System.Drawing.Font("Segoe UI", 13, [System.Drawing.FontStyle]::Italic)
$fun.ForeColor = $green; $fun.TextAlign = "MiddleCenter"
$fun.Location = New-Object System.Drawing.Point(10, 448); $fun.Size = New-Object System.Drawing.Size(540, 30)
$form.Controls.Add($fun)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Location = New-Object System.Drawing.Point(40, 490); $bar.Size = New-Object System.Drawing.Size(480, 22)
$bar.Minimum = 0; $bar.Maximum = 100; $bar.Value = 2
$form.Controls.Add($bar)

$step = New-Object System.Windows.Forms.Label
$step.Font = New-Object System.Drawing.Font("Segoe UI", 10)
$step.ForeColor = $grey; $step.TextAlign = "TopCenter"
$step.Location = New-Object System.Drawing.Point(10, 520); $step.Size = New-Object System.Drawing.Size(540, 70)
$step.Text = "Ça prend environ 5 minutes. Il faut Internet."
$form.Controls.Add($step)

$jokes = @(
  "Je gonfle les pneus...",
  "Je cherche les clés de la voiture...",
  "Je charge la batterie à 100 %...",
  "Je négocie le prix avec le vendeur...",
  "Je fais le plein... d'électricité !",
  "Je lave la voiture avant de la montrer...",
  "Je vérifie le kilométrage, promis...",
  "Je prépare la route vers la Tunisie...",
  "Presque fini, prends un café :)"
)
$fun.Text = $jokes[0]
$state = @{ Joke = 0; Ticks = 0; Finished = $false; CloseAt = $null }

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 250
$timer.Add_Tick({
  $state.Ticks++
  if ($sync.Error -and -not $state.Finished) {
    $state.Finished = $true
    $gif.Visible = $false
    $title.Text = "Oups, petit problème :("
    $title.ForeColor = [System.Drawing.Color]::FromArgb(180, 40, 40)
    $fun.Text = "Fais une photo de cette fenêtre et envoie-la."
    $step.Text = "$($sync.Error)`nDétails : $LogDir"
    $form.TopMost = $false
    return
  }
  if ($sync.Done -and -not $state.Finished) {
    $state.Finished = $true
    $bar.Value = 100
    $title.Text = "C'est prêt ! :)"
    $title.ForeColor = $green
    $fun.Text = "CARim va s'ouvrir tout seul."
    $step.Text = "Dernière chose : scanne le code QR WhatsApp avec ton téléphone`n(WhatsApp > Appareils connectés > Connecter un appareil)."
    $state.CloseAt = $state.Ticks + 32   # 8 secondes
    Start-Process $sync.Launch -ArgumentList "`"$Dest\carim.pyw`"" -WorkingDirectory $Dest
    return
  }
  if ($state.CloseAt -and $state.Ticks -ge $state.CloseAt) { $form.Close(); return }
  if (-not $state.Finished) {
    # la barre avance doucement à l'intérieur de chaque étape
    $target = [Math]::Min(98, [int]($sync.Step * 18 + 4))
    $cap = [Math]::Min(98, $target + 14)
    if ($bar.Value -lt $target) { $bar.Value = $target }
    elseif ($bar.Value -lt $cap -and $state.Ticks % 12 -eq 0) { $bar.Value = $bar.Value + 1 }
    $step.Text = "$($sync.StepText)`nÇa prend environ 5 minutes. Il faut Internet."
    if ($state.Ticks % 24 -eq 0) {
      $state.Joke = ($state.Joke + 1) % $jokes.Count
      $fun.Text = $jokes[$state.Joke]
    }
  }
})

$form.Add_FormClosing({
  param($s, $e)
  if (-not $state.Finished) {
    $e.Cancel = $true
    [System.Windows.Forms.MessageBox]::Show("Attends encore un peu, ça charge :)", "CARim") | Out-Null
  }
})

# Lancer le travail en arrière-plan puis afficher la fenêtre
$rs = [runspacefactory]::CreateRunspace()
$rs.Open()
$ps = [powershell]::Create()
$ps.Runspace = $rs
[void]$ps.AddScript($worker).AddArgument($sync).AddArgument($Src).AddArgument($Dest).AddArgument($LogDir)
$handle = $ps.BeginInvoke()

$timer.Start()
[void]$form.ShowDialog()
$timer.Stop()
if ($sync.Error) { exit 1 }

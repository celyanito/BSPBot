# Relance BlockStarPlanet et le bot (le jeu ralentit au fil des heures à cause d'une fuite de mémoire).
# Prévu pour une tâche planifiée « avec les privilèges les plus élevés » : voir installer_relance.ps1.
# Ne fait rien si le bot ne tourne pas ou s'il est en pause F8 (tu es peut-être en train de jouer).
param([switch]$Forcer)

$ErrorActionPreference = 'Continue'
$bot  = $PSScriptRoot
$runs = Join-Path $bot 'runs'
$jeu  = Join-Path $env:LOCALAPPDATA 'Programs\BlockStarPlanet'
$journal = Join-Path $runs 'relance.log'
New-Item -ItemType Directory -Force $runs | Out-Null

function Write-Journal([string]$m) {
    $l = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $m
    Add-Content -Path $journal -Value $l -Encoding utf8
    Write-Host $l
}

function Get-InactiviteMinutes {
    Add-Type -Namespace BSP -Name Inactivite -MemberDefinition @'
[StructLayout(LayoutKind.Sequential)] public struct LASTINPUTINFO { public uint cbSize; public uint dwTime; }
[DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LASTINPUTINFO p);
public static double Minutes() {
    var i = new LASTINPUTINFO(); i.cbSize = (uint)Marshal.SizeOf(i); GetLastInputInfo(ref i);
    return unchecked((uint)Environment.TickCount - i.dwTime) / 60000.0;
}
'@ -ErrorAction SilentlyContinue
    [BSP.Inactivite]::Minutes()
}

# bots et journaux de BSP Legacy (ou de mesure) : cette relance ne concerne que BSP Unity
$horsUnity = 'legacy|mesure'

function Get-BotProcess {
    Get-CimInstance Win32_Process -Filter "Name like 'python%.exe'" |
        Where-Object { $_.CommandLine -like '*bsp_bot.py*' -and $_.CommandLine -notmatch $horsUnity }
}

# 1. Le bot tourne-t-il, et dans quel dossier de journaux ?
$procs = @(Get-BotProcess)
# options du bot arrêté à reprendre telles quelles (mode encouragements seulement, arrêt au niveau suivant)
$options = @()
foreach ($o in '--encouragements-seulement', '--niveau') {
    if ($procs | Where-Object { $_.CommandLine -like "*$o*" }) { $options += $o }
}
$maxi = ($procs | ForEach-Object { if ($_.CommandLine -match '--encouragements-max\s+(\d+)') { [int]$Matches[1] } } | Select-Object -First 1)
if (-not $procs -and -not $Forcer) { Write-Journal 'bot arrêté : rien à faire'; exit 0 }

$run = Get-ChildItem $runs -Directory | Where-Object { $_.Name -notmatch $horsUnity -and (Test-Path (Join-Path $_.FullName 'events.csv')) } |
    Sort-Object { (Get-Item (Join-Path $_.FullName 'events.csv')).LastWriteTime } | Select-Object -Last 1
if ($run -and -not $Forcer) {
    $derniere = Get-Content (Join-Path $run.FullName 'events.csv') -Tail 1 -Encoding utf8
    if ($derniere -match ',pause_F8,') { Write-Journal "bot en pause F8 ($($run.Name)) : relance reportée"; exit 0 }
    # « powershell.exe » devant = la fenêtre de cette tâche elle-même, pas quelqu'un au PC (bloquait toutes les
    # relances de la nuit du 20 au 21/12 : les clics du bot remettent aussi le compteur d'inactivité à zéro)
    if ($derniere -match ',pause_focus,' -and $derniere -notmatch 'powershell\.exe') {
        # bot en pause car une autre fenêtre est devant : on ne relance que si personne n'utilise le PC
        $inactif = Get-InactiviteMinutes
        if ($inactif -lt 5) { Write-Journal ("autre fenêtre au premier plan et PC utilisé il y a {0:N0} min : relance reportée" -f $inactif); exit 0 }
    }
}

# 2. Arrêt propre du bot (fichier STOP), puis du jeu
if ($procs -and $run) {
    New-Item -ItemType File -Force (Join-Path $run.FullName 'STOP') | Out-Null
    $fin = (Get-Date).AddSeconds(60)
    while ((Get-BotProcess) -and (Get-Date) -lt $fin) { Start-Sleep 2 }
}
foreach ($p in @(Get-BotProcess)) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
Write-Journal "bot arrêté ($($run.Name))"
if ($maxi) {
    # quantité d'encouragements demandée : on ne relance que pour ceux qui restent à envoyer
    $envoyes = @(Select-String -Path (Join-Path $run.FullName 'events.csv') -Pattern ',encouragement_envoye,').Count
    if ($maxi - $envoyes -le 0) { Write-Journal "les $maxi encouragements sont envoyés : pas de relance du bot" ; $options = $null; $fini = $true }
    else { $options += @('--encouragements-max', ($maxi - $envoyes)) }
}

# même nom d'exécutable pour BSP Legacy : on ne ferme que BSP Unity
Get-Process BlockStarPlanet -ErrorAction SilentlyContinue | Where-Object { $_.Path -notlike '*Legacy*' } | Stop-Process -Force
Start-Sleep 5

# 3. Relance du jeu par son lanceur (mise à jour comprise), attente de la fenêtre puis du chargement
Start-Process -FilePath (Join-Path $jeu 'BlockStarPlanet_Launcher.exe') -WorkingDirectory $jeu
$fin = (Get-Date).AddMinutes(5)
do { Start-Sleep 3; $g = Get-Process BlockStarPlanet -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 -and $_.Path -notlike '*Legacy*' } }
while (-not $g -and (Get-Date) -lt $fin)
if (-not $g) { Write-Journal 'ERREUR : le jeu ne s''est pas ouvert en 5 min'; exit 1 }
Write-Journal "jeu relancé (pid $($g.Id)), chargement..."
Start-Sleep 60

if ($fini) { exit 0 }

# 4. Nouveau bot : il part de l'écran d'accueil, remet le plein écran et vérifie les mondes
$nom = 'auto_' + (Get-Date -Format 'MMdd_HHmmss')
$out = Join-Path $runs $nom
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command py).Source }
Start-Process -FilePath $py -ArgumentList (@("`"$bot\bsp_bot.py`"", '--out', "`"$out`"") + $options) -WorkingDirectory $bot `
    -WindowStyle Hidden -RedirectStandardOutput "$out.out" -RedirectStandardError "$out.err"
Write-Journal ("bot relancé : runs\$nom" + $(if ($options) { ' (' + ($options -join ' ') + ')' } else { '' }))

# Crée (ou supprime avec -Supprimer) la tâche planifiée qui lance relancer_jeu.ps1 toutes les deux heures.
# À lancer une fois en administrateur : le jeu tourne en administrateur, la tâche doit l'être aussi.
param([double]$Heures = 2, [switch]$Supprimer)

$nom = 'BSPBot - relance du jeu'
if ($Supprimer) {
    Unregister-ScheduledTask -TaskName $nom -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Tâche « $nom » supprimée."; exit 0
}

$script = Join-Path $PSScriptRoot 'relancer_jeu.ps1'
$action = New-ScheduledTaskAction -Execute 'powershell.exe' `
    -Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`"" -WorkingDirectory $PSScriptRoot
$debut = (Get-Date).AddHours($Heures)
$declencheur = New-ScheduledTaskTrigger -Once -At $debut -RepetitionInterval (New-TimeSpan -Hours $Heures)
$qui = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Highest
$reglages = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $nom -Action $action -Trigger $declencheur -Principal $qui -Settings $reglages -Force | Out-Null
Write-Host "Tâche « $nom » créée : toutes les $Heures h, première relance à $($debut.ToString('HH:mm'))."

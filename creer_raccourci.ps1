# Crée le raccourci « BSPBot » sur le Bureau : il ouvre lancer.bat (console de commandes du bot).
# Icône : ressources\icone_parcours.ico si elle existe (tuile « Parcours » du jeu, non partagée sur GitHub).
$ici = Split-Path -Parent $MyInvocation.MyCommand.Path
$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'BSPBot.lnk'
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = Join-Path $ici 'lancer.bat'
$s.WorkingDirectory = $ici
$s.Description = 'BSPBot : console de commandes du bot de parcours'
$ico = Join-Path $ici 'ressources\icone_parcours.ico'
if (Test-Path $ico) { $s.IconLocation = "$ico,0" }
$s.Save()
"Raccourci créé : $lnk"

# Builds DialpadTest.apk into %TEMP%\dialpad-test. No Gradle and no downloads. Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$sdk = 'C:\Android\Sdk'
$jdk = Get-ChildItem 'C:\Program Files\Microsoft' -Directory -Filter 'jdk-17*' | Sort-Object Name | Select-Object -Last 1
if (-not $jdk) { throw 'JDK 17 not found in C:\Program Files\Microsoft' }
$env:JAVA_HOME = $jdk.FullName
$bt = (Get-ChildItem "$sdk\build-tools" -Directory | Sort-Object { [version]($_.Name -replace '-.*', '') } | Select-Object -Last 1).FullName
$jar = Get-ChildItem "$sdk\platforms" -Directory | Where-Object { $_.Name -match '^android-(\d+)$' -and [int]$Matches[1] -ge 34 } |
    Sort-Object { [int]($_.Name -replace '\D', '') } | Select-Object -First 1 | ForEach-Object { "$($_.FullName)\android.jar" }
if (-not $jar) { throw 'Android platform 34 or newer not found' }
$out = Join-Path $env:TEMP 'dialpad-test'
New-Item -ItemType Directory -Force "$out\cls" | Out-Null
function Run { & $args[0] @($args[1..($args.Count - 1)]); if ($LASTEXITCODE) { throw "$($args[0]) failed" } }
Push-Location $PSScriptRoot
try {
    Run "$bt\aapt2.exe" compile --dir res -o "$out\res.zip"
    Run "$bt\aapt2.exe" link -I $jar --manifest AndroidManifest.xml -o "$out\u.apk" "$out\res.zip"
    Run "$env:JAVA_HOME\bin\javac.exe" -nowarn --release 11 -cp $jar -d "$out\cls" 'src\tv\templar\dialpadtest\Main.java'
} finally { Pop-Location }
$classes = Get-ChildItem "$out\cls" -Recurse -Filter *.class | ForEach-Object FullName
Run "$bt\d8.bat" --min-api 31 --lib $jar --output $out @classes
Push-Location $out
try { Run "$env:JAVA_HOME\bin\jar.exe" uf u.apk classes.dex } finally { Pop-Location }
Run "$bt\zipalign.exe" -f 4 "$out\u.apk" "$out\a.apk"
Run "$bt\apksigner.bat" sign --ks "$env:USERPROFILE\.android\debug.keystore" --ks-pass pass:android --out "$out\DialpadTest.apk" "$out\a.apk"
Write-Output "$out\DialpadTest.apk"

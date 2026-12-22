param(
    [Parameter(Mandatory=$true)][string]$Sdk,
    [Parameter(Mandatory=$true)][string]$Jdk,
    [string]$Keystore
)
$ErrorActionPreference='Stop'
$tools=Join-Path $Sdk 'build-tools/30.0.3'
$android=Join-Path $Sdk 'platforms/android-33/android.jar'
$java=Join-Path $Jdk 'bin/java.exe'
$src=Join-Path $PSScriptRoot 'src'
$dir=Join-Path $PSScriptRoot ('build/'+[guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path "$dir/classes" -Force | Out-Null
function Invoke-BuildTool($tool) {
    & $tool @args
    if ($LASTEXITCODE -ne 0) { throw "Failed: $tool" }
}
Push-Location $dir
try {
    Invoke-BuildTool "$tools/aapt2.exe" compile --dir "$src/res" -o res.zip
    Invoke-BuildTool "$tools/aapt2.exe" link -I $android --manifest "$src/AndroidManifest.xml" --java . -o base.apk res.zip
    $files=(Get-ChildItem "$src/*.java").FullName
    Invoke-BuildTool "$Jdk/bin/javac.exe" -encoding UTF-8 -source 7 -target 7 -bootclasspath $android -d classes @files local/band/ping/R.java
    Invoke-BuildTool $java -jar "$tools/lib/dx.jar" --dex --output=classes.dex classes
    Invoke-BuildTool "$tools/aapt.exe" add base.apk classes.dex
    Invoke-BuildTool "$tools/zipalign.exe" -f 4 base.apk unsigned.apk
    if ($Keystore) {
        Invoke-BuildTool $java -jar "$tools/lib/apksigner.jar" sign --ks $Keystore --out BandPing.apk unsigned.apk
        Invoke-BuildTool $java -jar "$tools/lib/apksigner.jar" verify --verbose BandPing.apk
    }
    Get-ChildItem *.apk | Select-Object FullName,Length
} finally {
    Pop-Location
}

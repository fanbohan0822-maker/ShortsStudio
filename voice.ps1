param([string]$Job)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$batch = Get-Content -Raw -Encoding UTF8 -LiteralPath $Job | ConvertFrom-Json
$speaker = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $available = $speaker.GetInstalledVoices() | Where-Object Enabled
    foreach ($line in $batch) {
        $voice = $available | Where-Object { $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $line.language } | Select-Object -First 1
        if (!$voice) { throw "Missing Windows speech voice for $($line.language)" }
        $speaker.SelectVoice($voice.VoiceInfo.Name)
        $speaker.SetOutputToWaveFile((Join-Path (Split-Path $Job) $line.wav))
        $speaker.Speak([string]$line.text)
        $speaker.SetOutputToNull()
    }
} finally { $speaker.Dispose() }

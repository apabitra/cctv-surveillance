$ErrorActionPreference = "Stop"
$keyLine = Get-Content ".env" | Where-Object { $_ -match '^RECORDER_API_KEY=' } | Select-Object -First 1
$key = ($keyLine -split '=',2)[1]
if ([string]::IsNullOrWhiteSpace($key) -or $key -eq 'replace-with-a-long-random-secret') { throw 'Set RECORDER_API_KEY in .env first' }
Invoke-RestMethod "http://127.0.0.1:8090/health"
Invoke-RestMethod "http://127.0.0.1:8090/api/v1/cameras" -Headers @{"X-Recorder-Key"=$key}

param(
    [string]$BaseUrl = 'http://localhost:8000'
)

$ErrorActionPreference = 'Stop'
$BaseUrl = $BaseUrl.TrimEnd('/')

function Get-InvalidQueryStatus {
    try {
        $response = Invoke-WebRequest -Uri "$BaseUrl/api/v1/queries" -Method Post `
            -ContentType 'application/json' -Body '{"question":" "}' `
            -TimeoutSec 10 -UseBasicParsing
        return [int]$response.StatusCode
    } catch {
        if ($null -eq $_.Exception.Response) { throw }
        return [int]$_.Exception.Response.StatusCode
    }
}

$health = Invoke-RestMethod -Uri "$BaseUrl/health" -TimeoutSec 10
if ($health.status -ne 'ready' -or $health.qdrant -ne 'ready') {
    throw 'Health check did not report ready.'
}
Write-Host 'PASS health and Qdrant readiness'

$schema = Invoke-RestMethod -Uri "$BaseUrl/openapi.json" -TimeoutSec 10
if ($null -eq $schema.paths.'/api/v1/queries'.post) {
    throw 'Query endpoint is missing from OpenAPI.'
}
Write-Host 'PASS query endpoint in OpenAPI'

if ((Get-InvalidQueryStatus) -ne 422) {
    throw 'An empty question should return HTTP 422.'
}
Write-Host 'PASS empty question returns HTTP 422'

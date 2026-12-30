# Local synthetic exercise. Creates an account and retains consent history.
$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:8000/api'

function Invoke-ConsentPost($Path, $Headers, $Payload) {
    Invoke-RestMethod -Method Post -Uri "$base/$Path" -Headers $Headers -ContentType 'application/json' -Body ($Payload | ConvertTo-Json -Depth 5)
}

$credentials = @{login=[guid]::NewGuid().ToString(); password=[guid]::NewGuid().ToString()}
$null = Invoke-ConsentPost 'auth/register' @{} $credentials
$login = Invoke-ConsentPost 'auth/login' @{} $credentials
$owner = @{ Authorization = "Bearer $($login.access_token)" }
try {
    $resource = Invoke-ConsentPost 'resources' $owner @{name='Synthetic resume'}
    $scope = @{resource_id=$resource.id; tool='documents'; action='read'}
    $agent = Invoke-ConsentPost 'agents' $owner @{
        name='Resume reader'; role='reader'; status='active'; permissions=@($scope)
    }
    $token = Invoke-ConsentPost "agents/$($agent.id)/token" $owner @{}
    $worker = @{Authorization="Bearer $($token.access_token)"}
    $task = Invoke-ConsentPost 'tasks' $owner @{agent_id=$agent.id; purpose='Review resume metadata'}
    $context = $scope + @{task_id=$task.id; purpose=$task.purpose; destination='local'}
    $pending = Invoke-ConsentPost 'consents/request' $worker $context
    Write-Output "Request status $($pending.status)"
    Write-Output "Request risk $($pending.risk.score)/100 ($($pending.risk.band))"
    # Simulates the owner in this synthetic walkthrough only.
    $decision = Invoke-ConsentPost "consents/$($pending.id)/approve" $owner @{duration_seconds=60; max_uses=1}
    Write-Output "Owner decision $($decision.status)"
    $operation = $context + @{consent_id=$pending.id; idempotency_key=[guid]::NewGuid().ToString()}
    $result = Invoke-ConsentPost 'operations' $worker $operation
    Write-Output "Read $($result.name) version $($result.version)"
    $operation.idempotency_key = [guid]::NewGuid().ToString()
    try {
        $null = Invoke-ConsentPost 'operations' $worker $operation
        throw 'Unexpected second use'
    } catch {
        if ([int]$_.Exception.Response.StatusCode -ne 403) { throw }
        Write-Output 'Second read denied (403)'
    }
    $history = Invoke-RestMethod "$base/consents" -Headers $owner
    if ($history[0].status -ne 'exhausted') { throw 'Unexpected consent state' }
    Write-Output "Final status $($history[0].status)"
    $null = Invoke-ConsentPost "tasks/$($task.id)/complete" $owner @{}
    $report = Invoke-RestMethod "$base/audit/reports" -Headers $owner
    $audit = Invoke-RestMethod "$base/audit/verify" -Headers $owner
    if (!$audit.valid -or !$audit.fully_checkpointed -or $report.blocked_attempts -ne 1) {
        throw 'Unexpected report or audit integrity failure'
    }
    Write-Output "Blocked attempts $($report.blocked_attempts)"
    Write-Output "Verified $($audit.events) chained events through checkpoint $($audit.checkpoint_sequence)"
} finally {
    $null = Invoke-ConsentPost 'auth/logout' $owner @{}
}

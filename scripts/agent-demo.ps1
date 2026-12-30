# Interactive Phase 8 walkthrough against local Uvicorn and local Llama.
$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:8000/api'
function Invoke-AgentDemoPost($Path, $Headers, $Payload) {
    Invoke-RestMethod -Method Post -Uri "$base/$Path" -Headers $Headers -ContentType 'application/json' -Body ($Payload | ConvertTo-Json -Depth 6)
}

$credentials = @{login=[guid]::NewGuid().ToString(); password=[guid]::NewGuid().ToString()}
$null = Invoke-AgentDemoPost 'auth/register' @{} $credentials
$login = Invoke-AgentDemoPost 'auth/login' @{} $credentials
$owner = @{Authorization="Bearer $($login.access_token)"}
try {
    $runtime = Invoke-RestMethod "$base/runtime/status" -Headers $owner
    if (!$runtime.installed) { throw 'Start the local model service first.' }
    Write-Output "Local model $($runtime.model)"
    $resource = Invoke-AgentDemoPost 'resources' $owner @{name='Synthetic resume'}
    $agent = Invoke-AgentDemoPost 'agents' $owner @{
        name='Reader'; role='reader'; status='active'
        permissions=@(@{resource_id=$resource.id; tool='documents'; action='read'})
    }
    $task = Invoke-AgentDemoPost 'tasks' $owner @{agent_id=$agent.id; purpose='Read the local document metadata'}
    $token = Invoke-AgentDemoPost "agents/$($agent.id)/token" $owner @{}
    $worker = @{Authorization="Bearer $($token.access_token)"}
    $plan = Invoke-AgentDemoPost 'runtime/plan' $worker @{task_id=$task.id; resource_id=$resource.id}
    if ($plan.status -eq 'stopped') {
        Write-Output 'Model stopped without requesting access.'
    } else {
        $history = Invoke-RestMethod "$base/consents" -Headers $owner
        $entry = $history | Where-Object { $_.id -eq $plan.consent_id }
        if ($entry.status -ne 'pending' -or $entry.snapshot.context.action -ne 'read' -or
            $entry.snapshot.context.destination -ne 'local' -or $entry.snapshot.agent -ne $agent.id) {
            throw 'Unexpected consent context'
        }
        $view = $entry.snapshot
        Write-Output "Agent $($view.agent_name) requests $($view.context.action) on $($view.name) ($($view.sensitivity))."
        Write-Output "Purpose $($view.context.purpose). Fields $($view.fields -join ', '). Destination local."
        $choice = Read-Host 'Type APPROVE for one use within 60 seconds. Any other input rejects'
        if ($choice -ceq 'APPROVE') {
            $token = Invoke-AgentDemoPost "agents/$($agent.id)/token" $owner @{}
            $worker = @{Authorization="Bearer $($token.access_token)"}
            $null = Invoke-AgentDemoPost "consents/$($entry.id)/approve" $owner @{max_uses=1; duration_seconds=60}
            $done = Invoke-AgentDemoPost 'runtime/resume' $worker @{
                consent_id=$entry.id; idempotency_key=[guid]::NewGuid().ToString()
            }
            Write-Output "Read $($done.result.name), version $($done.result.version)."
        } else {
            $null = Invoke-AgentDemoPost "consents/$($entry.id)/reject" $owner @{}
            Write-Output 'Rejected. No operation executed.'
        }
    }
    $null = Invoke-AgentDemoPost "tasks/$($task.id)/complete" $owner @{}
    Invoke-RestMethod "$base/agents/$($agent.id)/activity" -Headers $owner |
        ForEach-Object { $_.kind }
} finally {
    $null = Invoke-AgentDemoPost 'auth/logout' $owner @{}
}

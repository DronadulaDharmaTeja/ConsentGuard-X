# Interactive walkthrough using synthetic text only.
$ErrorActionPreference = 'Stop'
$base = 'http://127.0.0.1:8000/api'
function Send-DemoRequest($Path, $Payload, $Headers=$owner) {
    Invoke-RestMethod -Method Post -Uri "$base/$Path" -Headers $Headers -ContentType 'application/json' -Body ($Payload | ConvertTo-Json -Depth 6)
}

function Invoke-ProtectedStep($Agent, $Purpose, $Action, $Data, $Recipient) {
    $task = Send-DemoRequest 'tasks' @{agent_id=$Agent.id; purpose=$Purpose}
    try {
        $token = Send-DemoRequest "agents/$($Agent.id)/token" @{}
        $worker = @{Authorization="Bearer $($token.access_token)"}
        $request = @{task_id=$task.id; resource_id=$resource.id; data=$Data}
        if ($Recipient) { $request.recipient_id = $Recipient.id }
        $plan = Send-DemoRequest 'runtime/plan' $request $worker
        if ($plan.status -ne 'pending' -or $plan.action -ne $Action) { throw 'No matching proposal' }
        $cid = $plan.consent_id
        $limits = @{max_uses=1; duration_seconds=60}
        Write-Host "$($Agent.name) requests $Action for $Purpose. One use within 60 seconds."
        if ($Recipient) { Write-Host "Recipient $($Recipient.name)" }
        if ($Data.text) {
            $limits.confirmed_text = $Data.text
            Write-Host "Synthetic text '$($Data.text)' with retention of $($Data.retention_seconds) seconds"
        } else { Write-Host "Record $($Data.record_id)" }
        if ((Read-Host 'Type APPROVE to continue. Other input rejects and stops') -cne 'APPROVE') {
            $null = Send-DemoRequest "consents/$cid/reject" @{}
            throw 'Owner rejected this step'
        }
        $null = Send-DemoRequest "consents/$cid/approve" $limits
        $done = Send-DemoRequest 'runtime/resume' @{
            consent_id=$cid; idempotency_key=[guid]::NewGuid().ToString(); data=$Data
        } $worker
        Write-Host "$Action completed ($($done.result.classification))"
        return $done.result
    } finally {
        $null = Send-DemoRequest "tasks/$($task.id)/complete" @{}
    }
}

$credentials = @{login=[guid]::NewGuid().ToString(); password=[guid]::NewGuid().ToString()}
$null = Send-DemoRequest 'auth/register' $credentials @{}
$session = Send-DemoRequest 'auth/login' $credentials @{}
$owner = @{Authorization="Bearer $($session.access_token)"}
$memory = $null
$message = $null
try {
    $resource = Send-DemoRequest 'resources' @{name='Project notes'}
    $writer = Send-DemoRequest 'agents' @{
        name='Writer'; role='assistant'; status='active'; permissions=@(
            @{tool='memory'; action='store'; resource_id=$resource.id}
            @{tool='memory'; action='retrieve'; resource_id=$resource.id}
            @{tool='messages'; action='send'; resource_id=$resource.id}
        )
    }
    $reader = Send-DemoRequest 'agents' @{
        name='Reviewer'; role='assistant'; status='active'
        permissions=@(@{tool='messages'; action='receive'; resource_id=$resource.id})
    }
    $write = @{text='Confidential: synthetic project notes'; retention_seconds=300}
    $memory = Invoke-ProtectedStep $writer 'Store private memory' 'store' $write
    $read = Invoke-ProtectedStep $writer 'Retrieve private memory' 'retrieve' @{record_id=$memory.record_id}
    if ($read.untrusted_text -cne $write.text) { throw 'Memory mismatch' }
    $message = Invoke-ProtectedStep $writer 'Send a message' 'send' $write $reader
    $delivery = Invoke-ProtectedStep $reader 'Receive a message' 'receive' @{record_id=$message.record_id}
    if ($delivery.untrusted_text -cne $write.text) { throw 'Message mismatch' }
    Write-Output 'Verified both protected round trips.'
} finally {
    if ($memory) { Invoke-RestMethod "$base/memory/$($memory.record_id)" -Headers $owner -Method Delete }
    if ($message) { Invoke-RestMethod "$base/messages/$($message.record_id)" -Headers $owner -Method Delete }
    $null = Send-DemoRequest 'auth/logout' @{}
}

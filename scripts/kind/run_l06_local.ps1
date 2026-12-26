# Runs the local L06 agent runtime in kind. It works in Windows PowerShell 5.1.
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [ValidateSet('Create', 'Install', 'Agents', 'Verify', 'Stop', 'Start', 'Remove')] [string] $Phase,
    [Parameter(Mandatory)] [string] $Kubeconfig,
    [Parameter(Mandatory)] [ValidateSet('kind-edai2-l06')] [string] $Context,
    [string] $Secrets = 'tmp/l06/local-secrets.env',
    [string] $Output
)

$ErrorActionPreference = 'Stop'
$Cluster = 'edai2-l06'
$Node = "$Cluster-control-plane"
$Local = 'infra/kind/edai2-l06'
$Values = 'infra/helm/edai2/values'
$Python = '.venv/Scripts/python.exe'
$GatewayApi = 'https://github.com/kubernetes-sigs/gateway-api/releases/download/v1.5.0/standard-install.yaml'
$KeyNames = 'EDAI2_LOCAL_MODEL_KEY', 'EDAI2_LOCAL_RETRIEVAL_KEY', 'EDAI2_LOCAL_DRIFT_KEY', 'EDAI2_LOCAL_SPECIALIST_KEY', 'EDAI2_LOCAL_FACADE_KEY'

function Assert-Success { param([string] $Action) if ($LASTEXITCODE -ne 0) { throw "$Action failed with exit code $LASTEXITCODE" } }

function Invoke-Kubectl {
    # Text sent through the pipeline becomes the command's standard input.
    $Command = @('--kubeconfig', $Kubeconfig, '--context', $Context) + $args
    if ($MyInvocation.ExpectingInput) { $input | & kubectl @Command } else { & kubectl @Command }
    Assert-Success "kubectl $($args[0])"
}

function Install-Chart {
    param([string] $Name, [string] $Chart, [string] $Version, [string] $Namespace, [string[]] $Files = @())
    $FileArguments = @($Files | ForEach-Object { '-f'; $_ })
    & helm --kubeconfig $Kubeconfig --kube-context $Context upgrade --install $Name $Chart --version $Version --namespace $Namespace @FileArguments --wait --timeout 10m
    Assert-Success "helm install $Name"
}

function Read-LocalKeys {
    # Creates random local keys once. Values are never printed.
    if (-not (Test-Path -LiteralPath $Secrets)) {
        & git check-ignore --quiet $Secrets
        if ($LASTEXITCODE -ne 0) { throw "$Secrets must be ignored by Git" }
        New-Item -ItemType Directory -Force -Path (Split-Path $Secrets) | Out-Null
        $Random = [Security.Cryptography.RandomNumberGenerator]::Create()
        $Lines = foreach ($Name in $KeyNames) {
            $Bytes = New-Object byte[] 32
            $Random.GetBytes($Bytes)
            "$Name=$([BitConverter]::ToString($Bytes).Replace('-', '').ToLowerInvariant())"
        }
        Set-Content -LiteralPath $Secrets -Value $Lines -Encoding ascii
    }
    $Keys = @{}
    foreach ($Line in Get-Content -LiteralPath $Secrets) {
        $Name, $Value = $Line -split '=', 2
        if ($Value) { $Keys[$Name] = $Value }
    }
    foreach ($Name in $KeyNames) { if (-not $Keys[$Name]) { throw "$Secrets has no value for $Name" } }
    return $Keys
}

function New-Secret {
    param([string] $Name, [string] $Namespace, [hashtable] $Data, [hashtable] $Labels = @{})
    @{ apiVersion = 'v1'; kind = 'Secret'; metadata = @{ name = $Name; namespace = $Namespace; labels = $Labels }; stringData = $Data }
}

function New-RouteSecret {
    # The gateway accepts this key on one route only.
    param([string] $Route, [string] $Key)
    $Entry = @{ key = $Key; metadata = @{ route = $Route } } | ConvertTo-Json -Compress
    New-Secret "gateway-auth-$Route" 'edai2' @{ $Route = $Entry } @{ 'edai2.gateway-auth-route' = $Route }
}

switch ($Phase) {
    'Create' {
        $Clusters = @(& kind get clusters)
        Assert-Success 'kind get clusters'
        if ($Clusters -contains $Cluster) {
            & docker start $Node | Out-Null
            Assert-Success "docker start $Node"
        } else {
            New-Item -ItemType Directory -Force -Path (Split-Path $Kubeconfig) | Out-Null
            & kind create cluster --name $Cluster --config "$Local/kind-config.yaml" --kubeconfig $Kubeconfig
            Assert-Success 'kind create cluster'
        }
        Invoke-Kubectl wait --for=condition=Ready "node/$Node" --timeout=180s
    }
    'Install' {
        $Keys = Read-LocalKeys
        Invoke-Kubectl apply -f infra/helm/edai2/namespaces.yaml
        Invoke-Kubectl apply --server-side -f $GatewayApi

        $ModelKey = $Keys.EDAI2_LOCAL_MODEL_KEY
        $Items = @(
            New-RouteSecret 'model-route' $ModelKey
            New-RouteSecret 'retrieval-mcp' $Keys.EDAI2_LOCAL_RETRIEVAL_KEY
            New-RouteSecret 'drift-mcp' $Keys.EDAI2_LOCAL_DRIFT_KEY
            New-RouteSecret 'coordinator-specialist' $Keys.EDAI2_LOCAL_SPECIALIST_KEY
            New-RouteSecret 'facade-coordinator' $Keys.EDAI2_LOCAL_FACADE_KEY
            New-Secret 'kagent-model-route-key' 'edai2' @{ 'api-key' = $ModelKey; Authorization = $ModelKey }
            New-Secret 'kagent-model-route-key' 'kagent' @{ 'api-key' = $ModelKey; Authorization = $ModelKey }
            # The gateway reads a key only after the word Bearer.
            New-Secret 'kagent-gateway-keys' 'edai2' @{
                'support-retrieval' = "Bearer $($Keys.EDAI2_LOCAL_RETRIEVAL_KEY)"
                'drift-detect' = "Bearer $($Keys.EDAI2_LOCAL_DRIFT_KEY)"
                'coordinator-to-specialist' = "Bearer $($Keys.EDAI2_LOCAL_SPECIALIST_KEY)"
            }
        )
        @{ apiVersion = 'v1'; kind = 'List'; items = $Items } | ConvertTo-Json -Depth 8 | Invoke-Kubectl apply -f -

        Install-Chart 'agentgateway-crds' 'oci://cr.agentgateway.dev/charts/agentgateway-crds' 'v1.3.1' 'edai2'
        Install-Chart 'agentgateway' 'oci://cr.agentgateway.dev/charts/agentgateway' 'v1.3.1' 'edai2' "$Values/agentgateway.yaml"
        Install-Chart 'substrate-crds' 'oci://ghcr.io/kagent-dev/substrate/helm/substrate-crds' '0.0.6' 'ate-system'
        Install-Chart 'substrate' 'oci://ghcr.io/kagent-dev/substrate/helm/substrate' '0.0.6' 'ate-system' "$Values/substrate.yaml", "$Local/values/substrate.yaml"

        # kagent checks the Substrate API certificate, so it needs that certificate authority.
        $Authority = (Invoke-Kubectl -n ate-system get configmap ateapi-ca -o json | Out-String | ConvertFrom-Json).data.'ca.crt'
        @{ apiVersion = 'v1'; kind = 'ConfigMap'; metadata = @{ name = 'kagent-ateapi-ca'; namespace = 'kagent' }; data = @{ 'ca.crt' = $Authority } } |
            ConvertTo-Json -Depth 4 | Invoke-Kubectl apply -f -
        Install-Chart 'kagent-crds' 'oci://ghcr.io/kagent-dev/kagent/helm/kagent-crds' '0.9.9' 'kagent'
        Install-Chart 'kagent' 'oci://ghcr.io/kagent-dev/kagent/helm/kagent' '0.9.9' 'kagent' "$Values/kagent.yaml", "$Local/values/kagent.yaml"
    }
    'Agents' {
        $HostLine = @(& docker exec $Node getent ahostsv4 host.docker.internal)[0]
        Assert-Success 'finding the host address'
        $HostIp = ($HostLine -split '\s+')[0]
        (Get-Content -Raw -LiteralPath "$Local/host-services.yaml").Replace('__HOST_IP__', $HostIp) | Invoke-Kubectl apply -f -
        Invoke-Kubectl patch crd workerpools.ate.dev --type=json --patch-file infra/kagent/edai2/workerpool-scale-patch.json
        Invoke-Kubectl apply -f infra/kagent/edai2/worker-pools.yaml -f infra/kagent/edai2/worker-networkpolicy.yaml -f infra/kagent/edai2/model-configs.yaml -f infra/agentgateway/edai2
        Invoke-Kubectl -n edai2 wait --for=condition=Programmed gateway/edai2-private-gateway --timeout=180s

        $Agents = @(
            @{ Name = 'retrieval'; Templates = 'remotemcpserver', 'sandboxagent' }
            @{ Name = 'drift'; Templates = 'remotemcpserver', 'sandboxagent' }
            @{ Name = 'coordinator'; Templates = , 'sandboxagent' }
        )
        foreach ($Agent in $Agents) {
            # The chart also needs a service image. The services run in Compose here, so nothing uses it.
            $Options = @('-f', "$Values/$($Agent.Name)-agent.yaml", '--set', 'substrate.bucketName=ate-snapshots,image.repository=unused,image.tag=unused')
            foreach ($Template in $Agent.Templates) { $Options += '--show-only', "templates/$Template.yaml" }
            $Rendered = & helm template $Agent.Name infra/helm/edai2/service-agent @Options
            Assert-Success "helm template $($Agent.Name)"
            $Rendered | Invoke-Kubectl apply -f -
        }
        & $Python scripts/llm/agent_snapshots.py --kubeconfig $Kubeconfig --context $Context support drift coordinator-v1-primary coordinator-v2-primary coordinator-v1-comparison
        Assert-Success 'renewing the agent snapshots'
        Invoke-Kubectl -n edai2 wait --for=condition=Ready sandboxagents.kagent.dev/support sandboxagents.kagent.dev/drift sandboxagents.kagent.dev/coordinator-v1-primary sandboxagents.kagent.dev/coordinator-v2-primary sandboxagents.kagent.dev/coordinator-v1-comparison --timeout=600s
    }
    'Verify' {
        if (-not $Output) { throw 'Verify needs -Output' }
        $env:EDAI2_COORDINATOR_A2A_KEY = (Read-LocalKeys).EDAI2_LOCAL_FACADE_KEY
        try { & $Python scripts/kind/verify_l06_local.py --kubeconfig $Kubeconfig --context $Context --output $Output }
        finally { Remove-Item Env:EDAI2_COORDINATOR_A2A_KEY }
        Assert-Success 'the runtime check'
    }
    'Stop' {
        & docker stop $Node
        Assert-Success "docker stop $Node"
    }
    'Start' {
        # Pods get new addresses after a restart. Substrate keeps the old ones, so correct them here.
        & docker start $Node
        Assert-Success "docker start $Node"
        # Kubernetes reports the old addresses at first, so each Valkey node gives its own.
        foreach ($Try in 1..40) {
            Start-Sleep -Seconds 3
            $Addresses = @(0..5 | ForEach-Object {
                & kubectl --kubeconfig $Kubeconfig --context $Context -n ate-system exec "valkey-cluster-$_" '--' hostname -i
            })
            if ($Addresses.Count -eq 6) { break }
        }
        if ($Addresses.Count -ne 6) { throw 'The Valkey nodes did not start.' }
        $Announce = 'valkey-cli config set cluster-announce-ip $1; shift; for a in $@; do valkey-cli cluster meet $a 6379; done'
        foreach ($Index in 0..5) {
            Invoke-Kubectl -n ate-system exec "valkey-cluster-$Index" '--' sh -c $Announce sh $Addresses[$Index] $Addresses
        }
        # Every node must know all six current addresses. Otherwise some questions fail and others work.
        $Expected = ($Addresses | Sort-Object) -join ' '
        foreach ($Try in 1..20) {
            Start-Sleep -Seconds 3
            $Agreed = 0..5 | Where-Object {
                $Known = Invoke-Kubectl -n ate-system exec "valkey-cluster-$_" '--' valkey-cli cluster nodes |
                    Where-Object { $_ -match ' connected' } | ForEach-Object { ($_ -split '[ :]')[1] } | Sort-Object
                ($Known -join ' ') -eq $Expected
            }
            if (@($Agreed).Count -eq 6) { break }
        }
        if (@($Agreed).Count -ne 6) { throw 'The Valkey nodes do not agree on their addresses.' }
        Invoke-Kubectl -n ate-system rollout restart deployment/ate-api-server-deployment
        Invoke-Kubectl -n ate-system rollout status deployment/ate-api-server-deployment --timeout=180s
        Invoke-Kubectl -n kagent rollout restart deployment/kagent-controller
        Invoke-Kubectl -n kagent rollout status deployment/kagent-controller --timeout=180s
        $Workers = 'coordinator', 'retrieval', 'drift' | ForEach-Object { "deployment/edai2-$_-deployment" }
        Invoke-Kubectl -n edai2 rollout restart $Workers
        foreach ($Worker in $Workers) { Invoke-Kubectl -n edai2 rollout status $Worker --timeout=180s }
        # Substrate can keep a record of a worker pod that is gone, and then send a question to it.
        $Pods = Invoke-Kubectl -n edai2 get pods -o name | ForEach-Object { $_ -replace '^pod/', '' }
        $Records = 0..5 | ForEach-Object {
            Invoke-Kubectl -n ate-system exec "valkey-cluster-$_" '--' valkey-cli --scan --pattern 'worker:edai2:*'
        } | Sort-Object -Unique
        foreach ($Record in $Records) {
            if (($Record -split ':')[-1] -notin $Pods) {
                "Removing the record of a missing worker: $Record"
                Invoke-Kubectl -n ate-system exec valkey-cluster-0 '--' valkey-cli -c del $Record
            }
        }
    }
    'Remove' {
        & kind delete cluster --name $Cluster --kubeconfig $Kubeconfig
        Assert-Success 'kind delete cluster'
    }
}

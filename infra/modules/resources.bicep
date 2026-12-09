param location string
param tags object
param containerAppName string
param containerEnvironmentName string
param registryName string
param identityName string
param openaiName string
param storageName string
param vaultName string
param workspaceName string
param insightsName string
param modelDeploymentName string
param containerImage string
param githubTokenSecretUri string
param tavilyApiKeySecretUri string

var isPlaceholder = containerImage == 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'
var useGithubToken = !isPlaceholder && !empty(githubTokenSecretUri)
var useTavily = !isPlaceholder && !empty(tavilyApiKeySecretUri)
var port = isPlaceholder ? 80 : 8000
var acrPullRoleId = '7f951dda-4ed3-4680-a7ca-43fe172d538d'
var openaiUserRoleId = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
var tableContributorRoleId = '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3'
var vaultReaderRoleId = '4633458b-17de-408a-b874-0445c86b69e6'

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2024-11-30' = {
  name: identityName
  location: location
  tags: tags
}

resource registry 'Microsoft.ContainerRegistry/registries@2026-11-01' = {
  name: registryName
  location: location
  tags: tags
  sku: { name: 'Basic' }
  properties: { adminUserEnabled: false }
}

resource workspace 'Microsoft.OperationalInsights/workspaces@2026-03-01' = {
  name: workspaceName
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
    workspaceCapping: { dailyQuotaGb: json('0.1') }
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: insightsName
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: workspace.id
    IngestionMode: 'LogAnalytics'
    DisableLocalAuth: true
  }
}

resource vault 'Microsoft.KeyVault/vaults@2026-05-15' = {
  name: vaultName
  location: location
  tags: tags
  properties: {
    sku: { family: 'A', name: 'standard' }
    tenantId: subscription().tenantId
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 7
    networkAcls: { defaultAction: 'Allow', bypass: 'AzureServices' }
  }
}

resource openai 'Microsoft.CognitiveServices/accounts@2026-11-01' = {
  name: openaiName
  location: location
  tags: tags
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: openaiName
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2026-09-01' = {
  parent: openai
  name: modelDeploymentName
  sku: { name: 'GlobalStandard', capacity: 30 }
  properties: {
    model: { format: 'OpenAI', name: 'gpt-5.4-mini', version: '2026-03-17' }
    versionUpgradeOption: 'NoAutoUpgrade'
  }
}

resource storage 'Microsoft.Storage/storageAccounts@2026-09-01' = {
  name: storageName
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    supportsHttpsTrafficOnly: true
    minimumTlsVersion: 'TLS1_2'
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false
    defaultToOAuthAuthentication: true
  }
}

resource tableService 'Microsoft.Storage/storageAccounts/tableServices@2026-09-01' = {
  parent: storage
  name: 'default'
}

resource limitsTable 'Microsoft.Storage/storageAccounts/tableServices/tables@2026-09-01' = {
  parent: tableService
  name: 'investigatorlimits'
  properties: {}
}

resource acrPull 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(registry.id, identity.id, acrPullRoleId)
  scope: registry
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', acrPullRoleId)
  }
}

resource modelUser 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(openai.id, identity.id, openaiUserRoleId)
  scope: openai
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openaiUserRoleId)
  }
}

resource tableWriter 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(limitsTable.id, identity.id, tableContributorRoleId)
  scope: limitsTable
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', tableContributorRoleId)
  }
}

resource vaultReader 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(vault.id, identity.id, vaultReaderRoleId)
  scope: vault
  properties: {
    principalId: identity.properties.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', vaultReaderRoleId)
  }
}

resource containerEnvironment 'Microsoft.App/managedEnvironments@2026-07-01' = {
  name: containerEnvironmentName
  location: location
  tags: tags
  properties: {
    appLogsConfiguration: {
      destination: 'log-analytics'
      logAnalyticsConfiguration: {
        customerId: workspace.properties.customerId
        sharedKey: workspace.listKeys().primarySharedKey
      }
    }
    workloadProfiles: [
      { name: 'Consumption', workloadProfileType: 'Consumption' }
    ]
  }
}

resource containerApp 'Microsoft.App/containerApps@2026-07-01' = {
  name: containerAppName
  location: location
  tags: tags
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${identity.id}': {} }
  }
  properties: {
    managedEnvironmentId: containerEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        allowInsecure: false
        targetPort: port
        transport: 'auto'
      }
      registries: isPlaceholder
        ? []
        : [
            { server: registry.properties.loginServer, identity: identity.id }
          ]
      secrets: concat(
        useGithubToken ? [{ name: 'github-token', keyVaultUrl: githubTokenSecretUri, identity: identity.id }] : [],
        useTavily ? [{ name: 'tavily-api-key', keyVaultUrl: tavilyApiKeySecretUri, identity: identity.id }] : []
      )
    }
    template: {
      containers: [
        {
          name: 'investigator'
          image: containerImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: concat(
            [
              { name: 'PORT', value: string(port) }
              { name: 'AZURE_AUTH_MODE', value: 'managed' }
              { name: 'AZURE_CLIENT_ID', value: identity.properties.clientId }
              { name: 'AZURE_OPENAI_ENDPOINT', value: openai.properties.endpoint }
              { name: 'AZURE_OPENAI_DEPLOYMENT', value: modelDeploymentName }
              { name: 'AZURE_OPENAI_API_VERSION', value: '2024-10-21' }
              { name: 'DEMO_LIMIT_BACKEND', value: 'azure' }
              { name: 'DEMO_STORAGE_ACCOUNT_URL', value: storage.properties.primaryEndpoints.table }
              { name: 'DEMO_TABLE_NAME', value: 'investigatorlimits' }
              { name: 'DEMO_DAILY_LIMIT', value: '60' }
              { name: 'DEMO_MIN_INTERVAL_SECONDS', value: '60' }
              { name: 'DEMO_DAILY_INPUT_TOKENS', value: '1200000' }
              { name: 'DEMO_DAILY_OUTPUT_TOKENS', value: '360000' }
              { name: 'MODEL_MAX_INPUT_TOKENS', value: '20000' }
              { name: 'MODEL_MAX_OUTPUT_TOKENS', value: '6000' }
              { name: 'MODEL_MAX_ROUND_OUTPUT_TOKENS', value: '1500' }
              { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: insights.properties.ConnectionString }
            ],
            useGithubToken ? [{ name: 'GITHUB_TOKEN', secretRef: 'github-token' }] : [],
            useTavily ? [{ name: 'TAVILY_API_KEY', secretRef: 'tavily-api-key' }] : []
          )
          probes: [
            {
              type: 'Liveness'
              httpGet: { path: isPlaceholder ? '/' : '/healthz', port: port }
              initialDelaySeconds: 30
              periodSeconds: 30
            }
            {
              type: 'Readiness'
              httpGet: { path: isPlaceholder ? '/' : '/healthz', port: port }
              initialDelaySeconds: 5
              periodSeconds: 10
            }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1
        cooldownPeriod: 300
        rules: [{ name: 'http', http: { metadata: { concurrentRequests: '1' } } }]
      }
    }
  }
  dependsOn: [acrPull, modelUser, tableWriter, vaultReader, model]
}

output appUrl string = 'https://${containerApp.properties.configuration.ingress.fqdn}'
output openaiEndpoint string = openai.properties.endpoint
output registryLoginServer string = registry.properties.loginServer
output identityClientId string = identity.properties.clientId

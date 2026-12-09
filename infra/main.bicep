targetScope = 'subscription'

param location string
param environmentName string
param sessionId string
param deployedBy string
param createdAt string
param deployerObjectId string
param resourceGroupName string
param containerAppName string
param containerEnvironmentName string
param registryName string
param identityName string
param openaiName string
param storageName string
param vaultName string
param workspaceName string
param insightsName string
param modelDeploymentName string = 'ci-investigator-mini'
param containerImage string = 'mcr.microsoft.com/azuredocs/containerapps-helloworld:latest'
param githubTokenSecretUri string = ''
param tavilyApiKeySecretUri string = ''

var tags = {
  'app-onboard-skill': 'true'
  'app-onboard-session-id': sessionId
  'created-at': createdAt
  environment: environmentName
  'deployed-by': deployedBy
}

resource resourceGroup 'Microsoft.Resources/resourceGroups@2023-07-01' = {
  name: resourceGroupName
  location: location
  tags: tags
}

module resources './modules/resources.bicep' = {
  name: 'ci-investigator-resources'
  scope: resourceGroup
  params: {
    location: location
    tags: tags
    containerAppName: containerAppName
    containerEnvironmentName: containerEnvironmentName
    registryName: registryName
    identityName: identityName
    openaiName: openaiName
    storageName: storageName
    vaultName: vaultName
    workspaceName: workspaceName
    insightsName: insightsName
    modelDeploymentName: modelDeploymentName
    containerImage: containerImage
    githubTokenSecretUri: githubTokenSecretUri
    tavilyApiKeySecretUri: tavilyApiKeySecretUri
  }
}

module deployerVaultAccess './modules/role-assignments.bicep' = {
  name: 'ci-investigator-vault-deployer'
  scope: resourceGroup
  params: {
    vaultName: vaultName
    deployerObjectId: deployerObjectId
  }
  dependsOn: [resources]
}

output appUrl string = resources.outputs.appUrl
output openaiEndpoint string = resources.outputs.openaiEndpoint
output registryLoginServer string = resources.outputs.registryLoginServer
output identityClientId string = resources.outputs.identityClientId

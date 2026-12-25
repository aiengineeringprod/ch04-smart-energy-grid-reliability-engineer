// Smart Energy Grid Reliability Engineer: Azure reference deployment (phase 2).
//
// STATUS: authored and compiled with `bicep build` (see docs/production-readiness.md). NOT deployed.
// No subscription was available, so nothing here has been provisioned, what-if'd or smoke-tested.
//
// Resources:
//   * Log Analytics workspace and a Container Apps environment (no workspace shared key: logs go to Azure Monitor).
//   * One user-assigned managed identity per Container App (api, mcp, web).
//   * Key Vault (RBAC authorisation, soft delete, purge protection). Secrets are referenced by the Container Apps
//     through their managed identity (keyVaultUrl + identity). No listKeys() call stores a credential in a template.
//   * PostgreSQL Flexible Server 16: pgvector allow-listed, TLS required (require_secure_transport, TLS 1.2 minimum).
//   * Azure OpenAI account with a text-embedding-3-small deployment (used when FEATURE_AZURE_OPENAI_EMBEDDINGS=true).
//   * Diagnostic settings for Key Vault and PostgreSQL to the Log Analytics workspace.
//
// Production guards: the API refuses to start with APP_ENV=production unless AUTH_MODE=oidc,
// FEATURE_OIDC_JWKS=true, FEATURE_REQUIRE_DB_TLS=true and SEED_DEMO_DATA=false. The template sets them.
//
// Validate with:  bicep build deploy/azure/main.bicep --outfile <scratch>/main.json

targetScope = 'resourceGroup'

@description('Short prefix for resource names, lowercase letters and digits only.')
@minLength(3)
@maxLength(12)
param namePrefix string = 'segrel'

param location string = resourceGroup().location

@description('Container images, built and pushed separately (for example to Azure Container Registry).')
param apiImage string
param mcpImage string
param webImage string

@description('PostgreSQL administrator login. Not a secret.')
param postgresAdminLogin string = 'segreladmin'

@secure()
@minLength(16)
@description('PostgreSQL administrator password. Supply at deploy time from a secure source; never commit it.')
param postgresAdminPassword string

@secure()
@minLength(32)
@description('JWT secret for the API (used only by the dev issuer, which production refuses). Supply at deploy time.')
param jwtSecret string

@secure()
@description('Azure OpenAI API key, written once into Key Vault. Supply from the portal or a pipeline secret; not read from the account in this template.')
param azureOpenAiApiKey string

@description('Azure OpenAI embedding deployment name used by the API.')
param embeddingDeployment string = 'text-embedding-3-small'

@description('OIDC issuer URL that issues the RS256 tokens the API accepts (required in production).')
param oidcIssuer string

@description('OIDC JWKS URL that publishes the signing keys (required in production).')
param oidcJwksUrl string

@description('Audience the API expects in OIDC tokens.')
param jwtAudience string = 'smart-energy-grid-api'

var suffix = uniqueString(resourceGroup().id)
var logName = '${namePrefix}-logs-${suffix}'
var envName = '${namePrefix}-env-${suffix}'
var pgName = '${namePrefix}-pg-${suffix}'
var aoaiName = '${namePrefix}-aoai-${suffix}'
var kvName = take('${namePrefix}kv${suffix}', 24)
var keyVaultSecretsUserRole = '4633458b-17de-408a-b874-0445c86b69e6'

// ---------------------------------------------------------------- observability

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: logName
  location: location
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource containerEnv 'Microsoft.App/managedEnvironments@2024-03-01' = {
  name: envName
  location: location
  properties: {
    appLogsConfiguration: {
      destination: 'azure-monitor'
    }
  }
}

// ---------------------------------------------------------------- identities

resource apiIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-api-id'
  location: location
}

resource mcpIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-mcp-id'
  location: location
}

resource webIdentity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' = {
  name: '${namePrefix}-web-id'
  location: location
}

// ---------------------------------------------------------------- Key Vault

resource kv 'Microsoft.KeyVault/vaults@2023-07-01' = {
  name: kvName
  location: location
  properties: {
    tenantId: subscription().tenantId
    sku: { family: 'A', name: 'standard' }
    enableRbacAuthorization: true
    enableSoftDelete: true
    softDeleteRetentionInDays: 90
    enablePurgeProtection: true
    publicNetworkAccess: 'Enabled'
    networkAcls: {
      defaultAction: 'Allow'
      bypass: 'AzureServices'
    }
  }
}

// Each app identity may read secrets, and nothing else.
resource kvApi 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, apiIdentity.id, keyVaultSecretsUserRole)
  scope: kv
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRole)
    principalId: apiIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

resource kvMcp 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(kv.id, mcpIdentity.id, keyVaultSecretsUserRole)
  scope: kv
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', keyVaultSecretsUserRole)
    principalId: mcpIdentity.properties.principalId
    principalType: 'ServicePrincipal'
  }
}

var pgHost = '${pgName}.postgres.database.azure.com'
var databaseUrl = 'postgresql+asyncpg://${postgresAdminLogin}:${postgresAdminPassword}@${pgHost}:5432/grid?ssl=require'

resource secretDatabaseUrl 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'database-url'
  properties: { value: databaseUrl }
}

resource secretJwt 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'jwt-secret'
  properties: { value: jwtSecret }
}

resource secretAoai 'Microsoft.KeyVault/vaults/secrets@2023-07-01' = {
  parent: kv
  name: 'azure-openai-api-key'
  properties: { value: azureOpenAiApiKey }
}

// ---------------------------------------------------------------- PostgreSQL

resource pg 'Microsoft.DBforPostgreSQL/flexibleServers@2024-08-01' = {
  name: pgName
  location: location
  sku: {
    name: 'Standard_B2s'
    tier: 'Burstable'
  }
  properties: {
    version: '16'
    administratorLogin: postgresAdminLogin
    administratorLoginPassword: postgresAdminPassword
    storage: { storageSizeGB: 32 }
    backup: { backupRetentionDays: 7, geoRedundantBackup: 'Disabled' }
    highAvailability: { mode: 'Disabled' }
    network: { publicNetworkAccess: 'Enabled' }
  }
}

// pgvector must be allow-listed before CREATE EXTENSION vector succeeds (see db/init/01-extensions.sql).
resource pgExtensions 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'azure.extensions'
  properties: {
    value: 'VECTOR,PGCRYPTO'
    source: 'user-override'
  }
}

resource pgRequireTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'require_secure_transport'
  dependsOn: [ pgExtensions ]
  properties: {
    value: 'ON'
    source: 'user-override'
  }
}

resource pgMinTls 'Microsoft.DBforPostgreSQL/flexibleServers/configurations@2024-08-01' = {
  parent: pg
  name: 'ssl_min_protocol_version'
  dependsOn: [ pgRequireTls ]
  properties: {
    value: 'TLSv1.2'
    source: 'user-override'
  }
}

resource pgDb 'Microsoft.DBforPostgreSQL/flexibleServers/databases@2024-08-01' = {
  parent: pg
  name: 'grid'
  properties: {
    charset: 'UTF8'
    collation: 'en_US.utf8'
  }
}

// ---------------------------------------------------------------- Azure OpenAI

resource aoai 'Microsoft.CognitiveServices/accounts@2024-10-01' = {
  name: aoaiName
  location: location
  kind: 'OpenAI'
  sku: { name: 'S0' }
  properties: {
    customSubDomainName: aoaiName
    publicNetworkAccess: 'Enabled'
  }
}

resource aoaiEmbedding 'Microsoft.CognitiveServices/accounts/deployments@2024-10-01' = {
  parent: aoai
  name: embeddingDeployment
  sku: {
    name: 'Standard'
    capacity: 10
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'text-embedding-3-small'
      version: '1'
    }
  }
}

// ---------------------------------------------------------------- diagnostics

resource kvDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: '${namePrefix}-kv-diag'
  scope: kv
  properties: {
    workspaceId: logs.id
    logs: [
      { categoryGroup: 'allLogs', enabled: true }
    ]
    metrics: [
      { category: 'AllMetrics', enabled: true }
    ]
  }
}

resource pgDiagnostics 'Microsoft.Insights/diagnosticSettings@2021-05-01-preview' = {
  name: '${namePrefix}-pg-diag'
  scope: pg
  properties: {
    workspaceId: logs.id
    logs: [
      { categoryGroup: 'allLogs', enabled: true }
    ]
    metrics: [
      { category: 'AllMetrics', enabled: true }
    ]
  }
}

// ---------------------------------------------------------------- container apps

resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-api'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${apiIdentity.id}': {}
    }
  }
  dependsOn: [ kvApi ]
  properties: {
    managedEnvironmentId: containerEnv.id
    configuration: {
      ingress: {
        external: true
        targetPort: 8000
        transport: 'http'
      }
      secrets: [
        { name: 'database-url', keyVaultUrl: secretDatabaseUrl.properties.secretUri, identity: apiIdentity.id }
        { name: 'jwt-secret', keyVaultUrl: secretJwt.properties.secretUri, identity: apiIdentity.id }
        { name: 'aoai-key', keyVaultUrl: secretAoai.properties.secretUri, identity: apiIdentity.id }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: apiImage
          resources: { cpu: json('0.5'), memory: '1Gi' }
          env: [
            { name: 'APP_ENV', value: 'production' }
            { name: 'AUTH_MODE', value: 'oidc' }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'JWT_AUDIENCE', value: jwtAudience }
            { name: 'OIDC_ISSUER', value: oidcIssuer }
            { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
            { name: 'SEED_DEMO_DATA', value: 'false' }
            { name: 'AZURE_OPENAI_ENDPOINT', value: aoai.properties.endpoint }
            { name: 'AZURE_OPENAI_API_KEY', secretRef: 'aoai-key' }
            { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: embeddingDeployment }
            { name: 'FEATURE_OIDC_JWKS', value: 'true' }
            { name: 'FEATURE_REQUIRE_DB_TLS', value: 'true' }
            { name: 'FEATURE_AZURE_OPENAI_EMBEDDINGS', value: 'true' }
            { name: 'FEATURE_RLS', value: 'false' }
            { name: 'FEATURE_EXPOSE_DOCS', value: 'false' }
            { name: 'FEATURE_EXPOSE_METRICS', value: 'false' }
          ]
          probes: [
            {
              type: 'Readiness'
              httpGet: { path: '/v1/health/ready', port: 8000 }
            }
            {
              type: 'Liveness'
              httpGet: { path: '/v1/health/live', port: 8000 }
            }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

resource mcp 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-mcp'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${mcpIdentity.id}': {}
    }
  }
  dependsOn: [ kvMcp ]
  properties: {
    managedEnvironmentId: containerEnv.id
    configuration: {
      ingress: {
        external: false
        targetPort: 9000
        transport: 'http'
      }
      secrets: [
        { name: 'database-url', keyVaultUrl: secretDatabaseUrl.properties.secretUri, identity: mcpIdentity.id }
        { name: 'jwt-secret', keyVaultUrl: secretJwt.properties.secretUri, identity: mcpIdentity.id }
      ]
    }
    template: {
      containers: [
        {
          name: 'mcp'
          image: mcpImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'APP_ENV', value: 'production' }
            { name: 'AUTH_MODE', value: 'oidc' }
            { name: 'DATABASE_URL', secretRef: 'database-url' }
            { name: 'JWT_SECRET', secretRef: 'jwt-secret' }
            { name: 'JWT_AUDIENCE', value: jwtAudience }
            { name: 'OIDC_ISSUER', value: oidcIssuer }
            { name: 'OIDC_JWKS_URL', value: oidcJwksUrl }
            { name: 'SEED_DEMO_DATA', value: 'false' }
            { name: 'FEATURE_OIDC_JWKS', value: 'true' }
            { name: 'FEATURE_REQUIRE_DB_TLS', value: 'true' }
          ]
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 1 }
    }
  }
}

resource web 'Microsoft.App/containerApps@2024-03-01' = {
  name: '${namePrefix}-web'
  location: location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: {
      '${webIdentity.id}': {}
    }
  }
  properties: {
    managedEnvironmentId: containerEnv.id
    configuration: {
      ingress: {
        external: true
        targetPort: 80
        transport: 'http'
      }
    }
    template: {
      containers: [
        {
          name: 'web'
          image: webImage
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
        }
      ]
      scale: { minReplicas: 1, maxReplicas: 2 }
    }
  }
}

output apiFqdn string = api.properties.configuration.ingress.fqdn
output webFqdn string = web.properties.configuration.ingress.fqdn
output keyVaultName string = kv.name
output postgresHost string = pgHost

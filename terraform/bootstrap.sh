#!/usr/bin/env bash
# What has to be in Azure before Terraform can create anything there, for cents a month: the services turned on, the storage of
# its state, the identity that GitHub comes in with, and who may do what.
#
#   az login                       # in the browser, with the second factor
#   terraform/bootstrap.sh         # again whenever: what is already there stays as it is
#
# An error of az may say whose the account is, so its output isn't for a public log.
set -euo pipefail
cd "$(dirname "$0")"

LOCATION=${LOCATION:-spaincentral}
REPO=pgr866/microservices-demo
STATE=boutique-state CLUSTER=boutique-cluster
export AZURE_CORE_ONLY_SHOW_ERRORS=true AZURE_CORE_OUTPUT=tsv
SUBSCRIPTION=$(az account show --query id)

echo "== The services, and a group for the state and another for the cluster"
for service in Compute ContainerService Network Storage ManagedIdentity Consumption; do
  az provider register --namespace "Microsoft.$service" --wait
done
# Here and not in Terraform, so that what applies it needs no rights over the whole subscription, only inside of them.
az group create --name $STATE --location "$LOCATION" --output none
az group create --name $CLUSTER --location "$LOCATION" --output none

echo "== The storage of the state"
# Its name has to be unique in all of Azure. Without keys: who comes in is somebody, with a permission of its own.
account=boutiquestate$(printf %s "$SUBSCRIPTION" | sha256sum | cut -c1-8)
az storage account create --name "$account" --resource-group $STATE --location "$LOCATION" --sku Standard_LRS \
  --kind StorageV2 --min-tls-version TLS1_2 --https-only true --allow-blob-public-access false \
  --allow-shared-key-access false --output none
# Each write keeps the version before, and what is deleted can be brought back for 30 days.
az storage account blob-service-properties update --account-name "$account" --resource-group $STATE \
  --enable-versioning true --enable-delete-retention true --delete-retention-days 30 \
  --container-retention true --container-days 30 --output none
az storage container-rm create --name tfstate --storage-account "$account" --resource-group $STATE --output none
# Nobody deletes it by mistake: the lock has to go first.
az lock create --name state --resource-group $STATE --lock-type CanNotDelete --output none
echo "storage_account_name = \"$account\"" >state.tfbackend

echo "== The identity of GitHub, without any password"
# In GitHub, only a job of the environment azure, from main, that the author approves.
owner=$(gh api "repos/$REPO" --jq .owner.id)
gh api --method PUT "repos/$REPO/environments/azure" --silent --input - <<JSON
{"reviewers": [{"type": "User", "id": $owner}],
 "deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
policies=repos/$REPO/environments/azure/deployment-branch-policies
[[ $(gh api "$policies" --jq '[.branch_policies[].name] | join(" ")') == main ]] ||
  gh api --method POST "$policies" --field name=main --silent
# In Azure, only who GitHub says that is a job of that environment of this repository, by its number.
subject=$(gh api "repos/$REPO/actions/oidc/customization/sub" --jq .sub_claim_prefix):environment:azure
[[ $subject == repo:* ]] || { echo "GitHub does not say how it signs for $REPO" >&2 && exit 1; }
az identity create --name boutique-github --resource-group $STATE --location "$LOCATION" --output none
az identity federated-credential create --name github --identity-name boutique-github --resource-group $STATE \
  --issuer https://token.actions.githubusercontent.com --subject "$subject" --audiences api://AzureADTokenExchange --output none

echo "== Who may do what"
me=$(az ad signed-in-user show --query id)
github=$(az identity show --name boutique-github --resource-group $STATE --query principalId)
groups=/subscriptions/$SUBSCRIPTION/resourceGroups
container=$groups/$STATE/providers/Microsoft.Storage/storageAccounts/$account/blobServices/default/containers/tfstate
grant() { # who, its number, the role, where, and what limits it
  az role assignment create --assignee-principal-type "$1" --assignee-object-id "$2" --role "$3" --scope "$4" "${@:5}" --output none
}
# Being the owner lets create and delete, and not read what is inside, neither of the state nor of the cluster.
grant User "$me" "Storage Blob Data Contributor" "$container"
grant User "$me" "Azure Kubernetes Service RBAC Cluster Admin" "$groups/$CLUSTER"
grant ServicePrincipal "$github" "Storage Blob Data Contributor" "$container"
grant ServicePrincipal "$github" "Azure Kubernetes Service RBAC Cluster Admin" "$groups/$CLUSTER"
grant ServicePrincipal "$github" "Contributor" "$groups/$CLUSTER"
# Who gives permissions can give itself any. This one may only give, and take away, Network Contributor, and only to machines:
# what Terraform gives to the cluster that it creates.
of=Microsoft.Authorization/roleAssignments
only="ForAnyOfAnyValues:GuidEquals {4d97b98b-1d4f-4787-a291-c67834d212e7}"
machine="ForAnyOfAnyValues:StringEqualsIgnoreCase {'ServicePrincipal'}"
grant ServicePrincipal "$github" "Role Based Access Control Administrator" "$groups/$CLUSTER" --condition-version 2.0 --condition \
  "((!(ActionMatches{'$of/write'})) OR (@Request[$of:RoleDefinitionId] $only AND @Request[$of:PrincipalType] $machine)) AND \
((!(ActionMatches{'$of/delete'})) OR (@Resource[$of:RoleDefinitionId] $only AND @Resource[$of:PrincipalType] $machine))"
# And nothing else, given by hand some other day.
extra=$(($(az role assignment list --all --assignee-object-id "$github" --fill-principal-name false --query "length(@)") - 4))
[[ $extra == 0 ]] || { echo "the identity of GitHub has $extra permissions that aren't in this script" >&2 && exit 1; }

echo "== The secrets of the environment"
# None is a password, but the repository is public: as secrets, GitHub hides them in its logs.
secret() { printf %s "$2" | gh secret set "$1" --repo $REPO --env azure; }
secret AZURE_SUBSCRIPTION_ID "$SUBSCRIPTION"
secret AZURE_TENANT_ID "$(az account show --query tenantId)"
secret AZURE_CLIENT_ID "$(az identity show --name boutique-github --resource-group $STATE --query clientId)"
secret AZURE_STATE_ACCOUNT "$account"

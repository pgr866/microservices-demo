#!/usr/bin/env bash
# What has to be in Azure before Terraform can create anything there, once, for cents a month: the services
# turned on, the place where Terraform keeps its state, the identity that GitHub Actions comes in with, and two
# empty group for the cluster, with who may do what in each. What each thing is for: README.md#the-bootstrap.
#
#   az login                       # in the browser, with the second factor
#   terraform/bootstrap.sh         # again whenever: it says what was there and creates only what is missing
#
# With az on the subscription, and gh on the repository. LOCATION=belgiumcentral for the other region. It prints no
# identifier; an error of az may, so its output isn't for a public log.
set -euo pipefail
cd "$(dirname "$0")"

LOCATION=${LOCATION:-spaincentral}
REPO=pgr866/microservices-demo
STATE=boutique-state CLUSTER=boutique-cluster
# What an older version made, and nothing uses any more: the images come from the registry of GitHub (ADR 0027).
OLD=boutique-registry
# The only jobs that GitHub lets in to Azure: those of this environment, which somebody has to approve.
ENVIRONMENT=azure

export AZURE_CORE_ONLY_SHOW_ERRORS=true AZURE_CORE_OUTPUT=tsv
there() { echo "  there    $1"; }
created() { echo "  created  $1"; }

SUBSCRIPTION=$(az account show --query id) || { echo "run az login first" >&2 && exit 1; }
echo "In the subscription «$(az account show --query name)», in $LOCATION:"

# Azure refuses to create anything of a service that isn't registered in the subscription. The provider of
# Terraform no longer does it by itself since its version 5.
for service in Compute ContainerService Network Storage ManagedIdentity Consumption; do
  if [[ $(az provider show --namespace "Microsoft.$service" --query registrationState) == Registered ]]; then
    there "service $service"
  else
    az provider register --namespace "Microsoft.$service" --wait
    created "service $service"
  fi
done

# A group holds resources, and costs nothing. Here and not in Terraform, so that what applies it needs no rights
# over the whole subscription, only inside of them.
for group in $STATE $CLUSTER; do
  if [[ $(az group exists --name "$group") == true ]]; then
    there "group $group"
  else
    az group create --name "$group" --location "$LOCATION" --output none
    created "group $group"
  fi
done

# The state: what Terraform created and with which names. Its name has to be unique in all of Azure: the same for
# this subscription each time, and nothing can be read from it.
account=boutiquestate$(printf %s "$SUBSCRIPTION" | sha256sum | cut -c1-8)
if [[ $(az storage account list --resource-group $STATE --query "length([?name=='$account'])") == 1 ]]; then
  there "storage of the state"
else
  # No keys: who comes in is somebody of the directory, with a permission of its own.
  az storage account create --name "$account" --resource-group $STATE --location "$LOCATION" --sku Standard_LRS \
    --kind StorageV2 --min-tls-version TLS1_2 --https-only true --allow-blob-public-access false \
    --allow-shared-key-access false --output none
  created "storage of the state"
fi
# Each write keeps the version before, and what is deleted can be brought back for 30 days.
az storage account blob-service-properties update --account-name "$account" --resource-group $STATE \
  --enable-versioning true --enable-delete-retention true --delete-retention-days 30 \
  --container-retention true --container-days 30 --output none
az storage container-rm create --name tfstate --storage-account "$account" --resource-group $STATE --output none
# Nobody deletes the account by mistake: the lock has to go first. It doesn't stop writing the state.
if [[ $(az lock list --resource-group $STATE --query "length([?name=='state'])") == 1 ]]; then
  there "lock of the state"
else
  az lock create --name state --resource-group $STATE --lock-type CanNotDelete --output none
  created "lock of the state"
fi
echo "storage_account_name = \"$account\"" >state.tfbackend

# The identity of GitHub: it has no password. Azure lets it in because it trusts what GitHub signs, and only
# if it says exactly this: this repository, by its number, and a job of that environment. GitHub says how it
# signs for this repository: since July 2026 the new ones carry their number, and with the name alone, as most
# examples have it, Azure would refuse it.
if [[ $(az identity list --resource-group $STATE --query "length([?name=='boutique-github'])") == 1 ]]; then
  there "identity of GitHub"
else
  az identity create --name boutique-github --resource-group $STATE --location "$LOCATION" --output none
  created "identity of GitHub"
fi
# The environment first: one that doesn't exist is created by the first job that names it, and asks nobody. Only
# for main, by its name: «protected branches» doesn't see the rules that protect it here, and lets in any branch.
owner=$(gh api "repos/$REPO" --jq .owner.id)
gh api --method PUT "repos/$REPO/environments/$ENVIRONMENT" --silent --input - <<JSON
{"reviewers": [{"type": "User", "id": $owner}],
 "deployment_branch_policy": {"protected_branches": false, "custom_branch_policies": true}}
JSON
policies=repos/$REPO/environments/$ENVIRONMENT/deployment-branch-policies
[[ $(gh api "$policies" --jq '[.branch_policies[].name] | join(" ")') == main ]] ||
  gh api --method POST "$policies" --field name=main --silent
subject=$(gh api "repos/$REPO/actions/oidc/customization/sub" --jq .sub_claim_prefix):environment:$ENVIRONMENT
[[ $subject == repo:* ]] || { echo "GitHub doesn't say how it signs for $REPO" >&2 && exit 1; }
trusted=$(az identity federated-credential list --identity-name boutique-github --resource-group $STATE \
  --query "[?name=='github'].subject | [0]")
if [[ $trusted == "$subject" ]]; then
  there "trust in GitHub"
else
  az identity federated-credential create --name github --identity-name boutique-github --resource-group $STATE \
    --issuer https://token.actions.githubusercontent.com --subject "$subject" \
    --audiences api://AzureADTokenExchange --output none
  created "trust in GitHub"
fi

# Who may do what. None over the whole subscription, and none of the directory, which isn't ours: no groups.
me=$(az ad signed-in-user show --query id)
github=$(az identity show --name boutique-github --resource-group $STATE --query principalId)
root=/subscriptions/$SUBSCRIPTION/resourceGroups
container=$root/$STATE/providers/Microsoft.Storage/storageAccounts/$account/blobServices/default/containers/tfstate

# Who gives permissions can give itself any. This one may only give, and take away, a single role, and only to
# machines: what Terraform gives to the cluster that it creates.
only() {
  local role="{$1}" machine="StringEqualsIgnoreCase {'ServicePrincipal'}" of=Microsoft.Authorization/roleAssignments
  local any=ForAnyOfAnyValues
  echo "((!(ActionMatches{'$of/write'})) OR (@Request[$of:RoleDefinitionId] $any:GuidEquals $role AND" \
    "@Request[$of:PrincipalType] $any:$machine)) AND ((!(ActionMatches{'$of/delete'})) OR" \
    "(@Resource[$of:RoleDefinitionId] $any:GuidEquals $role AND @Resource[$of:PrincipalType] $any:$machine))"
}
grant() { # who (User or ServicePrincipal), its number, the role, where, and the condition
  local has
  has=$(az role assignment list --scope "$4" --fill-principal-name false \
    --query "length([?principalId=='$2' && roleDefinitionName=='$3' && scope=='$4'${5:+ && condition}])")
  if [[ $has != 0 ]]; then
    there "permission $1: $3, in ${4##*/}"
  else
    az role assignment create --assignee-object-id "$2" --assignee-principal-type "$1" --role "$3" --scope "$4" \
      ${5:+--condition "$5" --condition-version 2.0} --output none
    created "permission $1: $3, in ${4##*/}"
  fi
}
# Owner creates and deletes, but doesn't read what is inside: neither the state nor the cluster.
grant User "$me" "Storage Blob Data Contributor" "$container"
grant User "$me" "Azure Kubernetes Service RBAC Cluster Admin" "$root/$CLUSTER"
grant ServicePrincipal "$github" "Storage Blob Data Contributor" "$container"
grant ServicePrincipal "$github" "Azure Kubernetes Service RBAC Cluster Admin" "$root/$CLUSTER"
grant ServicePrincipal "$github" "Contributor" "$root/$CLUSTER"
grant ServicePrincipal "$github" "Role Based Access Control Administrator" "$root/$CLUSTER" \
  "$(only 4d97b98b-1d4f-4787-a291-c67834d212e7)" # Network Contributor
# The group of the registry of Azure, empty, with a permission of the identity of GitHub to give in it: free, but one
# permission more. The permission first, so that it doesn't depend on Azure taking it with the group.
if [[ $(az group exists --name "$OLD") == true ]]; then
  az role assignment delete --assignee "$github" --scope "$root/$OLD" --output none
  az group delete --name "$OLD" --yes --output none
  echo "  deleted  group $OLD, of the registry that there is no more"
fi
# And nothing else, given by hand some other day.
extra=$(($(az role assignment list --all --assignee-object-id "$github" --fill-principal-name false --query "length(@)") - 4))
[[ $extra == 0 ]] || { echo "the identity of GitHub has $extra permissions that aren't in this script" >&2 && exit 1; }

# None of the four is a password, but the repository is public: as secrets, GitHub hides them in its logs. The last one is
# the name of the storage of the state, which is here in state.tfbackend and isn't in git.
printf %s "$SUBSCRIPTION" | gh secret set AZURE_SUBSCRIPTION_ID --repo $REPO --env $ENVIRONMENT
az account show --query tenantId | tr -d '\n' | gh secret set AZURE_TENANT_ID --repo $REPO --env $ENVIRONMENT
az identity show --name boutique-github --resource-group $STATE --query clientId | tr -d '\n' |
  gh secret set AZURE_CLIENT_ID --repo $REPO --env $ENVIRONMENT
printf %s "$account" | gh secret set AZURE_STATE_ACCOUNT --repo $REPO --env $ENVIRONMENT

# What this account may have, which can only be asked once the services are on. The cluster takes the 6 CPUs, 4
# of one family and 2 of another, and one public address; the entrance from outside takes a second one.
echo "Limits in $LOCATION (used, of how many):"
az vm list-usage --location "$LOCATION" \
  --query "[?name.value=='cores' || name.value=='standardDDSv4Family' || name.value=='standardEDSv4Family'].[name.localizedValue, currentValue, limit]"
az network list-usages --location "$LOCATION" \
  --query "[?contains(name.value, 'PublicIPAddresses')].[name.localizedValue, currentValue, limit]"
# The zones where this account is offered each machine, and the bytes of its cache: cluster/ asks for zone 1, and for a
# system of 50 GB that has to fit in it. No plan says whether it does.
echo "Machines (zones, cache):"
az vm list-skus --location "$LOCATION" --resource-type virtualMachines \
  --query "[?name=='Standard_D2ds_v4' || name=='Standard_E2ds_v4'].[name, join(' ', locationInfo[0].zones), (capabilities[?name=='CachedDiskBytes'].value) | [0]]"

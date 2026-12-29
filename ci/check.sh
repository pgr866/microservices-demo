#!/bin/bash
# What can be known of the platform without a cluster nor an account: each thing, with the tool that knows of it. The first one
# that says no stops it. ci/run.sh runs it in the image that has the tools (Dockerfile).
set -euo pipefail
OUT=$(mktemp -d)
CACHE=${CACHE:-$OUT}
step() { printf '\n== %s\n' "$*"; }
no() { echo "NO: $*" >&2 && exit 1; }
git config --global --add safe.directory "$PWD"

step "Every folder of Kustomize renders"
for folder in kustomize/overlays/* kustomize/policies observability k6 e2e; do
  kubectl kustomize "$folder" > "$OUT/$(basename "$folder").yaml"
done

step "Each scenario has what its factors say, and no other has it"
# Without them the shop works the same, and the experiment measures something else.
holds() { # <what> <the scenarios that have it>
  for scenario in a0 a b c c-prime d staging production; do
    has=no && grep -qF -- "$1" "$OUT/$scenario.yaml" && has=yes
    should=no && [[ " $2 " == *" $scenario "* ]] && should=yes
    [[ $has == "$should" ]] || no "$scenario, «$1»: $has, and it has to be $should"
  done
}
holds "istio-injection: enabled" "a b c c-prime d staging production"
holds "timeout: 1s" "a b c c-prime d staging production"
holds "chaos-mesh.org/inject: enabled" "a b c c-prime d"
holds 'security: "on"' "b d staging production"
holds "mode: STRICT" "b d staging production"
holds "name: deny-all" "b d staging production"
holds "replicas: 2" "c c-prime d production"
holds "outlierDetection:" "c d production"
holds "kind: HorizontalPodAutoscaler" "production"
holds "kind: ReferenceGrant" "production"

step "What Argo CD reads renders, in kind and in AKS"
helm template tools argocd/tools > "$OUT/tools.yaml"
helm template tools argocd/tools --set aks=true > "$OUT/tools-aks.yaml"
helm template scenarios argocd/scenarios --set production=true > "$OUT/scenarios.yaml"
helm template entrance entrance > "$OUT/entrance.yaml"
helm template entrance entrance --set aks=true > "$OUT/entrance-aks.yaml"

step "Each field of each object exists, and has a value of its type"
# The kinds of Istio, Kyverno, Argo CD and the others, from a public catalog, by its commit. It doesn't have those of Chaos Mesh.
# Who gives the schemas refuses many at once: what it gave is kept, and it is asked again for the rest.
tries=0
until kubeconform -strict -summary -cache "$CACHE" -skip PodChaos,NetworkChaos \
  -kubernetes-version "$(sed -nE 's/.*kindest\/node:v([0-9.]+).*/\1/p' kind/cluster.yaml | head -1)" -schema-location default -schema-location \
  'https://raw.githubusercontent.com/datreeio/CRDs-catalog/b2fda0af6c83ddb67f0f3190d0170c5daac622e6/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json' \
  "$OUT"/*.yaml argocd/*.yaml isolation/*.yaml chaos/*.yaml > "$OUT/fields"; do
  tail -1 "$OUT/fields"
  grep -q "failed downloading" "$OUT/fields" && ((++tries < 5)) || no "$(grep -v ^Summary "$OUT/fields")"
  sleep 20
done
tail -1 "$OUT/fields"

step "No known bad practice"
# The replicas are spread in another way, that the linter doesn't count (fault 10). And A and C have no requests nor limits:
# it is the experiment.
kube-linter lint "$OUT"/{b,d,staging,production}.yaml --exclude no-anti-affinity
kube-linter lint "$OUT"/{a0,a,c,c-prime}.yaml --exclude no-anti-affinity,unset-cpu-requirements,unset-memory-requirements

step "Kyverno lets in the pods of B and D, and refuses a bad one"
cat > "$OUT/kyverno-values" << 'END'
apiVersion: cli.kyverno.io/v1alpha1
kind: Values
namespaceSelector:
  - {name: boutique-b, labels: {security: "on"}}
  - {name: boutique-d, labels: {security: "on"}}
  - {name: refused, labels: {security: "on"}}
END
policies=kustomize/policies/kyverno-policies.yaml
kyverno apply $policies --resource "$OUT/b.yaml" --resource "$OUT/d.yaml" --values-file "$OUT/kyverno-values" | tail -1
! kyverno apply $policies --resource ci/refused-pod.yaml --values-file "$OUT/kyverno-values" > "$OUT/refused" || no "ci/refused-pod.yaml gets in"
tail -1 "$OUT/refused"
# One that only warns, or that lets in when Kyverno is down, looks the same without a cluster.
for how in "- Deny" "failurePolicy: Fail"; do
  [[ $(grep -cF -- "$how" "$OUT/policies.yaml") == $(grep -c "^kind:" "$OUT/policies.yaml") ]] || no "a policy of Kyverno without «$how»"
done

step "D and the noisy neighbor fit in the machines of the shop in AKS"
# What is reserved in the fullest one, in millicores: a pod of each pair with its proxy; Redis or the neighbor, which go to
# different machines; our two agents; and what Azure puts in each machine, as the second session saw it: 60 more than the first
# one. One of 2 CPUs gives 1900.
azure=$((100 + 50 + 50 + 100)) # cilium, azure-ip-masq-agent, cloud-node-manager and azure-cns
reserves() { # <file> <the part of it that says how much>
  awk -v part="$2:" '$1 == part {on = 1} on && $1 == "requests:" {here = 1} here && $1 == "cpu:" {print $2 + 0; exit}' "$1"
}
proxy=$(reserves values/istiod-values.yaml proxy)
agents=$(($(reserves values/istio-cni-values.yaml resources) + $(reserves values/chaos-mesh-values.yaml chaosDaemon)))
shop=$(kubectl label --local -f "$OUT/d.yaml" ci- -o json | jq -s --argjson proxy "$proxy" \
  --argjson neighbor "$(reserves isolation/e3-neighbor.yaml resources)" '
  [.[] | select(.kind == "Deployment") | {pods: .spec.replicas,
    cpu: ($proxy + (.spec.template.spec.containers[0].resources.requests.cpu | rtrimstr("m") | tonumber))}]
  | (map(select(.pods == 2).cpu) | add) + ([$neighbor, (.[] | select(.pods != 2).cpu)] | max)')
echo "Azure $azure, agents $agents, the shop and the neighbor $shop: $((azure + agents + shop)) of 1900"
((azure + agents + shop <= 1900)) || no "a pod would stay Pending in AKS"

step "The rules of Prometheus"
kubectl label --local -f observability/rules.yaml ci- -o json | jq .spec | promtool check rules --lint=none

step "Terraform: its format, and what the provider says"
terraform fmt -check -recursive terraform
export TF_PLUGIN_CACHE_DIR=$CACHE/terraform CHECKPOINT_DISABLE=1
mkdir -p "$TF_PLUGIN_CACHE_DIR"
for folder in terraform/{budget,cluster,argocd}; do
  export TF_DATA_DIR=$OUT/$folder
  terraform -chdir="$folder" init -backend=false -input=false -lockfile=readonly > /dev/null
  terraform -chdir="$folder" validate -no-color
done

step "The scripts of k6, and the plans of the campaign"
for script in k6/*.js e2e/*.js; do k6 inspect "$script" > /dev/null; done
for plan in campaign/*.toml campaign/lab/*.toml; do python3 campaign/campaign.py plan "$plan" | tail -1; done

step "The workflows, and the scripts in shell and in Python"
actionlint
! grep -nE '^ *(- )?uses:' .github/workflows/*.yaml | grep -vE '@[0-9a-f]{40} ' || no "an action that isn't fixed by the SHA of its commit"
git ls-files '*.sh' | xargs shellcheck --severity warning
ruff check --no-cache --isolated --select E9,F --exclude src .

step "No number of a subscription, a directory or somebody is in what is public"
# Those that are the same for everybody: a role, the application of AKS, and two that are made up.
! git grep -nIE '\b[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\b' -- ':!src' |
  grep -vE '4d97b98b-1d4f-4787-a291-c67834d212e7|6dae42f8-4368-4678-94ff-3960e28e3630|12345678-1234-|00000000-0000-0000-0000-' ||
  no "it looks like an identifier of the account"

printf '\nAll of it passes, in %s s\n' "$SECONDS"

# Argo CD, and the three files of argocd/ that kind/up.sh applies in kind: what it may do
# (projects.yaml) and the two applications that hold all the others (tools.yaml and scenarios.yaml). From there on it is
# Argo CD that deploys, from git, and Terraform knows nothing of it.
locals {
  root = "${path.module}/../../.."

  # The kubectl of the Job that deletes what is left (below): that of ci/Dockerfile, which is the version of the cluster.
  kubectl = "registry.k8s.io/kubectl:v1.36.4@sha256:b8d523e7b8cdc5e3caa0f8891ee9f504abf137dec786e6e0ddd33e4f272c2f13"

  # The files as they are: what is read here is what is applied in kind.
  projects     = [for text in split("\n---\n", file("${local.root}/argocd/projects.yaml")) : yamldecode(text)]
  applications = { for name in ["tools", "scenarios"] : name => yamldecode(file("${local.root}/argocd/${name}.yaml")) }

  # With the two things that the cluster decides: the revision, and whether it is the one of AKS. The applications pass
  # them on to those that they hold (argocd/tools, argocd/scenarios).
  deployed = {
    for name, app in local.applications : name => merge(app, { spec = merge(app.spec, { source = merge(app.spec.source, {
      targetRevision = var.revision
      helm = {
        parameters = concat(app.spec.source.helm.parameters, var.aks ? [{ name = "aks", value = "true" }] : [])
      }
    }) }) })
  }
}

resource "helm_release" "argocd" {
  name             = "argocd"
  repository       = "https://argoproj.github.io/argo-helm"
  chart            = "argo-cd"
  version          = "10.20.4" # as in kind/up.sh
  namespace        = "argocd"
  create_namespace = true
  values           = [file("${local.root}/values/argocd-values.yaml")]
  timeout          = 900 # its image, 214 MB, on a slow connection
}

# The three files go as packages of Helm (objects/ is a chart that only writes what it is given), and not as objects of
# Kubernetes of Terraform: to plan one of those, Terraform asks the cluster for its kind, and the kinds of Argo CD
# aren't there until Argo CD is. Helm asks for nothing until it applies. So it all goes in one pass, also on a cluster
# that is empty.
#
# The projects first, and deleted last: without its project, Argo CD doesn't delete what an application deployed.
#
# And the end, as a hook of this release (objects/templates/nothing-left.yaml). An application that is deleted stays until
# Argo CD has deleted what it deployed, and Argo CD has to be there to do it: one left behind would be stuck for good, and
# its namespace with it. Helm waits for the two that it knows, below. But those of the scenarios are written by Argo CD
# itself, and outlive the one that holds them: before the projects go, a Job inside the cluster deletes
# them, with an account that may do nothing else. Not kubectl on the computer that destroys: in GitHub there is none, and a
# command that Terraform runs there would run next to the pass of Azure.
resource "helm_release" "projects" {
  name      = "argocd-projects"
  chart     = "${path.module}/objects"
  namespace = helm_release.argocd.namespace
  values    = [yamlencode({ objects = local.projects, nothingLeft = { image = local.kubectl, seconds = 600 } })]
  timeout   = 900 # the Job, 10 min at most, and its image

  # Argo CD writes one of the four by itself when it starts, the default one, which lets an application do anything. Helm
  # doesn't touch what it didn't create, and the file of the repository has to win.
  take_ownership = true
}

resource "helm_release" "tools" {
  name      = "argocd-tools"
  chart     = "${path.module}/objects"
  namespace = helm_release.projects.namespace
  values    = [yamlencode({ objects = [local.deployed["tools"]] })]
  timeout   = 900 # to delete them, with everything that they deployed
}

# After the tools, and deleted before them: the scenarios and the public entrance use them.
resource "helm_release" "scenarios" {
  name       = "argocd-scenarios"
  chart      = "${path.module}/objects"
  namespace  = helm_release.projects.namespace
  values     = [yamlencode({ objects = [local.deployed["scenarios"]] })]
  timeout    = 900
  depends_on = [helm_release.tools]
}

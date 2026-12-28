# Argo CD in AKS, with the three files of argocd/ that kind/up.sh applies in kind: what it may do (projects.yaml) and the two
# applications that hold all the others (tools.yaml and scenarios.yaml). From there on it is Argo CD that deploys, from git.
variable "revision" {
  description = "What Argo CD deploys, a branch or a tag of this repository that is on GitHub: main, or in the campaign its tag."
  type        = string
}

locals {
  root     = "${path.module}/../.."
  projects = [for text in split("\n---\n", file("${local.root}/argocd/projects.yaml")) : yamldecode(text)]

  # With the revision, and that the cluster is the one of AKS: they pass both on to the applications that they hold.
  applications = [for name in ["tools", "scenarios"] : yamldecode(file("${local.root}/argocd/${name}.yaml"))]
  deployed = [for app in local.applications : merge(app, { spec = merge(app.spec, { source = merge(app.spec.source, {
    targetRevision = var.revision
    helm           = { parameters = concat(app.spec.source.helm.parameters, [{ name = "aks", value = "true" }]) }
  }) }) })]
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

# The files go as a package of Helm (objects/ is a chart that only writes what it is given) and not as objects of Kubernetes
# of Terraform: to plan one of those, Terraform asks the cluster for its kind, which isn't there until Argo CD is.
resource "helm_release" "objects" {
  name      = "argocd-objects"
  chart     = "${path.module}/objects"
  namespace = helm_release.argocd.namespace
  values    = [yamlencode({ objects = concat(local.projects, local.deployed) })]

  # Argo CD writes one of the projects by itself, the default one, which lets an application do anything. Helm doesn't touch
  # what it didn't create, and the file of the repository has to win.
  take_ownership = true
}

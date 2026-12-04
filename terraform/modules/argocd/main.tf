# Argo CD, and the three files of argocd/ that are applied by hand in kind: what it may do (projects.yaml) and the two
# applications that hold all the others (tools.yaml and scenarios.yaml). From there on it is Argo CD that deploys,
# from git, and Terraform knows nothing of it.
locals {
  root = "${path.module}/../../.."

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
  version          = "10.20.4" # as in kind/README.md#argo-cd
  namespace        = "argocd"
  create_namespace = true
  values           = [file("${local.root}/kind/argocd-values.yaml")]
  timeout          = 900 # its image, 214 MB, on a slow connection
}

# The three files go as packages of Helm (objects/ is a chart that only writes what it is given), and not as objects of
# Kubernetes of Terraform: to plan one of those, Terraform asks the cluster for its kind, and the kinds of Argo CD
# aren't there until Argo CD is. Helm asks for nothing until it applies. So it all goes in one pass, also on a cluster
# that is empty.
#
# The projects first, and deleted last: without its project, Argo CD doesn't delete what an application deployed.
resource "helm_release" "projects" {
  name      = "argocd-projects"
  chart     = "${path.module}/objects"
  namespace = helm_release.argocd.namespace
  values    = [yamlencode({ objects = local.projects })]

  # Argo CD writes one of the four by itself when it starts, the default one, which lets an application do anything. Helm
  # doesn't touch what it didn't create, and the file of the repository has to win.
  take_ownership = true
}

# The end. An application that is deleted stays until Argo CD has deleted what it deployed, and Argo CD has to be there to
# do it: one left behind would be stuck for good, and its namespace with it. Helm waits for the two that it knows, below.
# But those of the scenarios are written by Argo CD itself, and outlive the one that holds them (argocd/session.sh): here
# they are deleted too, before Argo CD is.
resource "terraform_data" "nothing_left" {
  input = { context = var.context, namespace = helm_release.projects.namespace }

  provisioner "local-exec" {
    when    = destroy
    command = "kubectl --context ${self.input.context} delete applications.argoproj.io --all --namespace ${self.input.namespace} --timeout 10m"
  }
}

resource "helm_release" "applications" {
  for_each = local.deployed

  name      = "argocd-${each.key}"
  chart     = "${path.module}/objects"
  namespace = terraform_data.nothing_left.output.namespace
  values    = [yamlencode({ objects = [each.value] })]
  timeout   = 900 # to delete them, with everything that they deployed
}

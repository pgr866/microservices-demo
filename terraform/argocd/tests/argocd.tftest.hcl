# What is given to the cluster, with a Helm that isn't there.
mock_provider "helm" {}

run "the_files_of_argocd" {
  command = plan
  variables { revision = "a-tag" }

  assert {
    condition     = toset([for p in local.projects : p.metadata.name]) == toset(["default", "apps", "metrics", "tools", "scenarios"])
    error_message = "The five projects of argocd/projects.yaml have to be there: without one, its applications are refused, and without the empty default one, an application that names none may do anything."
  }
  assert {
    condition     = alltrue([for app in local.deployed : app.spec.source.targetRevision == "a-tag" && length(setsubtract(["revision", "aks"], [for p in app.spec.source.helm.parameters : p.name])) == 0])
    error_message = "Both applications take the revision and that they are in AKS, and pass both on to those that they hold."
  }
}

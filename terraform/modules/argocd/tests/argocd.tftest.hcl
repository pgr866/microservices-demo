# What is given to the cluster, with a Helm that isn't there.
mock_provider "helm" {}

# In kind Argo CD is installed by hand, with the files as they are: this has to give the same.
run "the_same_as_by_hand" {
  command = plan

  assert {
    condition     = local.deployed["tools"] == local.applications["tools"] && local.deployed["scenarios"] == local.applications["scenarios"]
    error_message = "With nothing said, the two applications have to be those of argocd/tools.yaml and argocd/scenarios.yaml, and nothing else."
  }
  assert {
    condition     = toset([for p in local.projects : p.metadata.name]) == toset(["default", "apps", "metrics", "tools", "scenarios"])
    error_message = "The five projects of argocd/projects.yaml have to be there: without one, its applications are refused, and without the empty default one, an application that names none may do anything."
  }
  assert {
    condition     = yamldecode(helm_release.projects.values[0]).nothingLeft.image == local.kubectl && alltrue([for app in [helm_release.tools, helm_release.scenarios] : !can(yamldecode(app.values[0]).nothingLeft)])
    error_message = "The Job that deletes what Argo CD wrote by itself goes with the projects, which are deleted last, and only with them: with an application, it would delete the others while they are still there."
  }
}

run "in_AKS" {
  command = plan
  variables {
    revision = "a-tag"
    aks      = true
  }

  assert {
    condition     = alltrue([for app in local.deployed : app.spec.source.targetRevision == "a-tag" && contains([for p in app.spec.source.helm.parameters : "${p.name}=${p.value}"], "aks=true")])
    error_message = "Both applications take the revision and that they are in AKS."
  }
  assert {
    condition     = alltrue([for app in local.deployed : contains([for p in app.spec.source.helm.parameters : p.name], "revision")])
    error_message = "And they still pass the revision on to those that they hold."
  }
}

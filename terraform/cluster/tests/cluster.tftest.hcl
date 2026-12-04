# What is planned, with an Azure that isn't there: the provider checks each argument, and what only Azure knows is made
# up. It says whether what is written is what was decided, and nothing of whether Azure would accept it.
mock_provider "azurerm" {
  mock_data "azurerm_client_config" {
    defaults = { tenant_id = "00000000-0000-0000-0000-000000000000" }
  }
  mock_data "azurerm_resource_group" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/group" }
  }
  override_data {
    target = data.azurerm_resource_group.registry
    values = { id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/boutique-registry" }
  }
  mock_resource "azurerm_subnet" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/group/providers/Microsoft.Network/virtualNetworks/boutique/subnets/nodes" }
  }
  mock_resource "azurerm_user_assigned_identity" {
    defaults = {
      id           = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/group/providers/Microsoft.ManagedIdentity/userAssignedIdentities/boutique-cluster"
      principal_id = "00000000-0000-0000-0000-000000000000"
    }
  }
  mock_resource "azurerm_kubernetes_cluster" {
    defaults = { id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/group/providers/Microsoft.ContainerService/managedClusters/boutique" }
  }
  mock_data "azurerm_kubernetes_cluster" {
    defaults = { kubelet_identity = [{ object_id = "00000000-0000-0000-0000-000000000000" }] }
  }
}

run "the_machines" {
  command = plan

  assert {
    condition     = local.cpus == 6 && local.cpus_by_family == { DDSv4 = 4, EDSv4 = 2 }
    error_message = "Two machines for the shop and one for the rest, which are the 6 CPUs that there are: ${jsonencode(local.cpus_by_family)}."
  }
  assert {
    condition     = azurerm_kubernetes_cluster_node_pool.app.node_labels["pool"] == "app" && toset(azurerm_kubernetes_cluster_node_pool.app.node_taints) == toset(["pool=app:NoSchedule"])
    error_message = "The pool app has to have its label and its taint: without the taint, Prometheus or Argo CD could land next to the shop and share its CPU, and nothing would say so."
  }
  assert {
    condition     = azurerm_kubernetes_cluster.this.default_node_pool[0].node_labels["pool"] == "carga" && azurerm_kubernetes_cluster.this.default_node_pool[0].only_critical_addons_enabled != true
    error_message = "The machine of the tools needs the label that k6 asks for, and no taint: nobody else tolerates one."
  }
  assert {
    condition     = toset(azurerm_kubernetes_cluster_node_pool.app.zones) == toset(azurerm_kubernetes_cluster.this.default_node_pool[0].zones) && length(azurerm_kubernetes_cluster_node_pool.app.zones) == 1
    error_message = "The three machines go in the same zone."
  }
  assert {
    condition     = azurerm_kubernetes_cluster_node_pool.app.os_disk_type == "Ephemeral" && azurerm_kubernetes_cluster.this.default_node_pool[0].os_disk_type == "Ephemeral"
    error_message = "The system of the machines goes in their own cache: by default it would be a disk apart, slower and paid for."
  }
  assert {
    condition     = !azurerm_kubernetes_cluster.this.storage_profile[0].disk_driver_enabled && !azurerm_kubernetes_cluster.this.storage_profile[0].file_driver_enabled && !azurerm_kubernetes_cluster.this.workload_identity_enabled
    error_message = "What Azure adds and nobody uses is off: ci/capacity.toml counts on it, and with it the noisy neighbor doesn't fit in D."
  }
}

run "what_it_costs" {
  command = plan

  assert {
    condition     = azurerm_kubernetes_cluster.this.sku_tier == "Free"
    error_message = "The cluster itself is free. The next one is 0.09 € an hour more, for a guarantee that nobody here asks for."
  }
  assert {
    condition     = azurerm_kubernetes_cluster.this.network_profile[0].load_balancer_profile[0].managed_outbound_ip_count == 1
    error_message = "One public address, which is paid for, and this account has few."
  }
}

run "nothing_changes_by_itself" {
  command = plan

  assert {
    condition     = azurerm_kubernetes_cluster.this.automatic_upgrade_channel == null
    error_message = "Azure would update Kubernetes by itself, between the two sessions of the campaign or in the middle of one."
  }
  assert {
    condition     = azurerm_kubernetes_cluster.this.node_os_upgrade_channel == "None"
    error_message = "Azure would renew the system of the machines every week, one after another, with the shop on them."
  }
  assert {
    condition     = azurerm_kubernetes_cluster.this.node_provisioning_profile[0].mode == "Manual" && azurerm_kubernetes_cluster_node_pool.app.auto_scaling_enabled != true && azurerm_kubernetes_cluster.this.default_node_pool[0].auto_scaling_enabled != true
    error_message = "The machines are always the same three."
  }
  assert {
    condition     = azurerm_kubernetes_cluster_node_pool.app.orchestrator_version == azurerm_kubernetes_cluster.this.kubernetes_version
    error_message = "The machines of the shop and the cluster have to have the same version."
  }
}

run "who_comes_in" {
  command = plan

  assert {
    condition     = azurerm_kubernetes_cluster.this.local_account_disabled && azurerm_kubernetes_cluster.this.azure_active_directory_role_based_access_control[0].azure_rbac_enabled
    error_message = "The password of the cluster has to be off, and who may do what has to be a permission of Azure."
  }
  assert {
    condition     = azurerm_kubernetes_cluster.this.azure_active_directory_role_based_access_control[0].admin_group_object_ids == null
    error_message = "Nobody comes in for being in a group of the directory, which is the university's."
  }
  assert {
    condition     = !azurerm_kubernetes_cluster.this.run_command_enabled
    error_message = "Azure would run any command in the cluster for whoever may change it, around the permissions of the cluster."
  }
  assert {
    condition     = azurerm_kubernetes_cluster_node_pool.app.node_public_ip_enabled != true && azurerm_kubernetes_cluster.this.default_node_pool[0].node_public_ip_enabled != true
    error_message = "The machines have no address on the internet: each would be one more to pay for, and one of the few that this account has."
  }
}

# What the cluster may do in Azure. Applied, and not only planned, so that each scope has a value.
run "what_the_cluster_may_do" {
  command = apply

  assert {
    condition     = azurerm_role_assignment.network.role_definition_name == "Network Contributor" && azurerm_role_assignment.network.scope == azurerm_subnet.nodes.id
    error_message = "The cluster may change its network, and nothing else."
  }
  assert {
    condition     = azurerm_role_assignment.images.role_definition_name == "AcrPull" && endswith(azurerm_role_assignment.images.scope, "/resourceGroups/boutique-registry")
    error_message = "The machines may download images from the registry, and nothing else."
  }
}

run "the_network_of_kind" {
  command = plan

  assert {
    condition     = azurerm_kubernetes_cluster.this.network_profile[0].network_data_plane == "cilium" && azurerm_kubernetes_cluster.this.network_profile[0].network_policy == "cilium"
    error_message = "Cilium has to be the one that moves the packets and the one that applies the NetworkPolicies. Without the second, Kubernetes accepts them, nobody applies them, and the intruder gets in also in B and D."
  }
}

# What can't be had is said before anything is created.
run "a_machine_of_the_B_series" {
  command = plan
  variables { app_size = "Standard_B2s_v2" }
  expect_failures = [var.app_size]
}

run "one_machine_more" {
  command = plan
  variables { app_count = 3 }
  expect_failures = [azurerm_kubernetes_cluster.this]
}

run "six_CPUs_of_one_family" {
  command = plan
  variables { tools_size = "Standard_D2ds_v4" }
  expect_failures = [azurerm_kubernetes_cluster.this]
}

run "a_region_without_machines" {
  command = plan
  variables { location = "francecentral" }
  expect_failures = [var.location]
}

run "a_version_without_its_patch" {
  command = plan
  variables { kubernetes_version = "1.36" }
  expect_failures = [var.kubernetes_version]
}

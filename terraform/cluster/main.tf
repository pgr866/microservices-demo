data "azurerm_client_config" "this" {}

# The group is there before and after (../bootstrap.sh): everything here is inside of it.
data "azurerm_resource_group" "cluster" {
  name = "boutique-cluster"
}

data "azurerm_resource_group" "registry" {
  name = "boutique-registry"
}

# The network of the three machines. The pods have addresses of their own (below), which don't take any from it.
resource "azurerm_virtual_network" "this" {
  name                = "boutique"
  resource_group_name = data.azurerm_resource_group.cluster.name
  location            = var.location
  address_space       = ["10.1.0.0/24"]
}

resource "azurerm_subnet" "nodes" {
  name                 = "nodes"
  resource_group_name  = data.azurerm_resource_group.cluster.name
  virtual_network_name = azurerm_virtual_network.this.name
  address_prefixes     = ["10.1.0.0/26"]

  # The machines only go out through the balancer of the cluster, with its address.
  default_outbound_access_enabled = false
}

# Who the cluster is for Azure when it changes something: the balancer and its rules. With a permission over its
# network and nothing else, given before the cluster exists, which needs it to be born.
resource "azurerm_user_assigned_identity" "cluster" {
  name                = "boutique-cluster"
  resource_group_name = data.azurerm_resource_group.cluster.name
  location            = var.location
}

resource "azurerm_role_assignment" "network" {
  scope                            = azurerm_subnet.nodes.id
  role_definition_name             = "Network Contributor"
  principal_id                     = azurerm_user_assigned_identity.cluster.principal_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}

# The machines have another identity, which Azure makes for them: it downloads the images. It is asked for once the
# cluster exists, and not taken from the cluster below, where the Azure of the tests can't make one up. Over the group
# and not over the registry, which may not be there.
data "azurerm_kubernetes_cluster" "this" {
  name                = azurerm_kubernetes_cluster.this.name
  resource_group_name = azurerm_kubernetes_cluster.this.resource_group_name
}

resource "azurerm_role_assignment" "images" {
  scope                            = data.azurerm_resource_group.registry.id
  role_definition_name             = "AcrPull"
  principal_id                     = data.azurerm_kubernetes_cluster.this.kubelet_identity[0].object_id
  principal_type                   = "ServicePrincipal"
  skip_service_principal_aad_check = true
}

resource "azurerm_kubernetes_cluster" "this" {
  name                = "boutique"
  resource_group_name = data.azurerm_resource_group.cluster.name
  location            = var.location
  dns_prefix          = "boutique"

  # Azure keeps the machines, the balancer and its address in a second group, which it creates and deletes with the
  # cluster. With a name of ours, so that one left behind can be looked for.
  node_resource_group = "boutique-nodes"

  # The API server, etcd and the scheduler are Microsoft's: free, without any guarantee, and out of reach.
  sku_tier = "Free"

  # Nothing changes by itself between one run and the next, nor between the two sessions of the campaign. The version
  # is fixed and automatic_upgrade_channel isn't set, which is «none». The system of the machines has a channel of its
  # own, and by default Azure would renew it every week, one machine after another, with the shop on it. What can't be
  # fixed is the one they are born with: the newest there is that day.
  kubernetes_version      = var.kubernetes_version
  node_os_upgrade_channel = "None"
  node_provisioning_profile {
    mode = "Manual" # nor does it add machines by itself
  }

  # Who comes in is somebody of the directory or the identity of GitHub, and what each may do is a permission of Azure
  # over the group (../bootstrap.sh). Not over a group of people of the directory, which is the university's, nor with
  # the password that the cluster has by default, which nobody could take back and would be left in the state.
  local_account_disabled = true
  azure_active_directory_role_based_access_control {
    azure_rbac_enabled = true
    tenant_id          = data.azurerm_client_config.this.tenant_id
  }
  identity {
    type         = "UserAssigned"
    identity_ids = [azurerm_user_assigned_identity.cluster.id]
  }

  # The same network as in kind: the Cilium that Azure installs and keeps, in place of kube-proxy, and the addresses
  # of the pods and of the Services in ranges of their own (kind/cluster.yaml).
  network_profile {
    network_plugin      = "azure"
    network_plugin_mode = "overlay"
    network_data_plane  = "cilium"
    network_policy      = "cilium"
    pod_cidr            = "10.244.0.0/16"
    service_cidr        = "10.96.0.0/16"
    dns_service_ip      = "10.96.0.10"

    # The way out to the internet, for the images and for git, with one public address: the only one that the cluster
    # needs. The entry from outside will need another one, and it will be created apart (Task 10).
    outbound_type     = "loadBalancer"
    load_balancer_sku = "standard"
    load_balancer_profile {
      managed_outbound_ip_count = 1
    }
  }

  # What Azure would add next to the shop and nobody uses. Nothing asks for a disk that outlives its pod: without the
  # drivers of the three kinds of disk, 70m of CPU more on each machine.
  storage_profile {
    disk_driver_enabled         = false
    file_driver_enabled         = false
    snapshot_controller_enabled = false
  }
  workload_identity_enabled = false # two webhooks that reserve 200m
  run_command_enabled       = false # kubectl through Azure, around the API server

  # The machine of everything that isn't the shop: Argo CD, Prometheus, Istio, Kyverno, what Azure adds, and k6. It has
  # no taint, so that whatever says nothing lands here, and the label that k6 asks for.
  default_node_pool {
    name           = "carga"
    vm_size        = var.tools_size
    node_count     = 1
    vnet_subnet_id = azurerm_subnet.nodes.id
    zones          = [var.zone]
    node_labels    = { pool = "carga" }
    max_pods       = 60

    os_sku            = "Ubuntu2404"
    os_disk_type      = "Ephemeral"
    os_disk_size_gb   = local.sizes[var.tools_size].disk
    kubelet_disk_type = "OS"

    # What Azure has by default, written so that Terraform doesn't see a change where there is none. It would take one
    # machine more, and there isn't any: nothing is updated here, it is created again.
    upgrade_settings {
      max_surge = "10%"
    }
  }

  lifecycle {
    precondition {
      condition     = local.cpus <= local.max_cpus
      error_message = "The machines add up to ${local.cpus} CPUs, and this subscription has ${local.max_cpus} in each region."
    }
    precondition {
      condition     = max(values(local.cpus_by_family)...) <= local.max_family_cpus
      error_message = "This subscription has ${local.max_family_cpus} CPUs of each family of machines, and these take ${jsonencode(local.cpus_by_family)}."
    }
  }

  # Without its permission over the network, the cluster is created and its balancer isn't.
  depends_on = [azurerm_role_assignment.network]
}

# The machines of the shop, two that are the same and for nothing else: the taint keeps out whatever doesn't tolerate it,
# and the label is what the pods of the shop ask for, as in kind (kind/README.md#node-pools).
resource "azurerm_kubernetes_cluster_node_pool" "app" {
  name                  = "app"
  kubernetes_cluster_id = azurerm_kubernetes_cluster.this.id
  orchestrator_version  = var.kubernetes_version
  mode                  = "User"
  vm_size               = var.app_size
  node_count            = var.app_count
  vnet_subnet_id        = azurerm_subnet.nodes.id
  zones                 = [var.zone]
  node_labels           = { pool = "app" }

  # Azure takes 20 MB of each machine for each pod that it may have, up to a quarter of its memory: with the 250 of its
  # default, 2 of these 8 GB, and with 50, 1.
  max_pods = 50

  # The system, in the cache of the machine itself and not in a disk apart, which is slower, is paid for, and shares its
  # speed with nobody knows whom. What is written there is lost with the machine, and nothing is kept there.
  os_sku            = "Ubuntu2404"
  os_disk_type      = "Ephemeral"
  os_disk_size_gb   = local.sizes[var.app_size].disk
  kubelet_disk_type = "OS"

  upgrade_settings {
    max_surge = "10%"
  }
}

output "credentials" {
  description = "The two commands with which kubectl, and ../argocd, reach the cluster."
  value       = <<-EOT
    az aks get-credentials --resource-group ${data.azurerm_resource_group.cluster.name} --name ${azurerm_kubernetes_cluster.this.name} --context boutique-aks --overwrite-existing
    kubelogin convert-kubeconfig --login azurecli --context boutique-aks
  EOT
}

resource "azurerm_container_registry" "this" {
  name                = "boutique"
  resource_group_name = "boutique-cluster"
  location            = var.location
  sku                 = "Basic"
}

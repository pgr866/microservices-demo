# What this subscription lets, looked up on 4 December 2026 (Azure for Students). Azure would say no to all of it too,
# but after the cluster has been there for ten minutes, or with a machine that isn't the one that was measured.
locals {
  # Of the five regions that its policy allows, those where the machines below are offered to it.
  regions = ["spaincentral", "belgiumcentral"]

  # The machines that may be used. Each family has a limit of its own. disk is what fits in the cache of the machine,
  # where its system goes (main.tf). Neither the B series, which saves CPU when it is idle and gives it back later, so
  # that the same load doesn't cost the same twice; nor the v5, offered with a limit of 0.
  sizes = {
    Standard_D2ds_v4 = { family = "DDSv4", cpus = 2, memory = 8, disk = 50 }
    Standard_E2ds_v4 = { family = "EDSv4", cpus = 2, memory = 16, disk = 50 }
  }

  # In each region, and neither can be raised without leaving the free credit.
  max_cpus        = 6
  max_family_cpus = 4

  pools = {
    app   = { size = var.app_size, count = var.app_count }
    carga = { size = var.tools_size, count = 1 }
  }
  cpus_by_family = {
    for family in distinct([for size in local.sizes : size.family]) : family => sum([
      for pool in local.pools : local.sizes[pool.size].family == family ? pool.count * local.sizes[pool.size].cpus : 0
    ])
  }
  cpus = sum(values(local.cpus_by_family))
}

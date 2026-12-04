variable "credit" {
  description = "The credit of the account, in euros. Not in dollars, as the portal shows it: the warnings would come late."
  type        = number
  default     = 83
}

variable "start" {
  description = "The first day that counts: the first of the month in which it is created."
  type        = string
  default     = "2026-12-01T00:00:00Z"

  validation {
    condition     = can(regex("^20\\d\\d-\\d\\d-01T00:00:00Z$", var.start))
    error_message = "Azure only takes the first day of a month."
  }
}

# What R says of the data of analysis/reference/data, to check analysis/stats.py against it. Each answer is written
# with the sha256 of its data, so that the CI knows they go together (analysis/check.py reference).
#
#   docker build --tag reference analysis/reference
#   docker run --rm --user "$(id -u):$(id -g)" -v "$PWD:/repo" reference
#
# mw-*: the exact two-sided p of coin's wilcox_test, ties included; with no ties, also the shift of wilcox.test and
# its exact interval. art-*: ARTool's ANOVA with the round as a block. t-*: the 90 % interval of t.test and the larger
# of its two one-sided tests against the margin of H1. holm: p.adjust.
suppressPackageStartupMessages({
  library(ARTool)
  library(coin)
  library(jsonlite)
  library(digest)
})
here <- "analysis/reference"
low <- log(0.90)
high <- log(1.10)
out <- list()
for (name in sort(list.files(file.path(here, "data"), pattern = "\\.csv$"))) {
  path <- file.path(here, "data", name)
  d <- read.csv(path)
  answers <- list()
  if (startsWith(name, "mw-")) {
    d$group <- factor(d$group, levels = c("x", "y"))
    answers$p <- pvalue(wilcox_test(value ~ group, data = d, distribution = "exact"))[1]
    if (all(is.finite(d$value)) && !anyDuplicated(d$value)) {
      w <- wilcox.test(d$value[d$group == "x"], d$value[d$group == "y"], exact = TRUE, conf.int = TRUE, conf.level = 0.95)
      answers$estimate <- unname(w$estimate)
      answers$low <- w$conf.int[1]
      answers$high <- w$conf.int[2]
      # R says what the interval covers only when it can't reach what was asked.
      if (attr(w$conf.int, "conf.level") != 0.95) answers$coverage <- attr(w$conf.int, "conf.level")
    }
  } else if (startsWith(name, "art-")) {
    for (column in c("round", "security", "resilience")) d[[column]] <- factor(d[[column]])
    a <- anova(art(y ~ security * resilience + Error(round), data = d))
    for (i in seq_len(nrow(a))) {
      term <- as.character(a$Term[i])
      answers[[paste0(term, ".f")]] <- a$`F value`[i]
      answers[[paste0(term, ".p")]] <- a$`Pr(>F)`[i]
      answers[[paste0(term, ".df_error")]] <- a$Df.res[i]
    }
  } else if (startsWith(name, "t-")) {
    t <- t.test(d$value, conf.level = 0.90)
    answers$mean <- unname(t$estimate)
    answers$low <- t$conf.int[1]
    answers$high <- t$conf.int[2]
    answers$tost <- max(t.test(d$value, mu = low, alternative = "greater")$p.value,
                        t.test(d$value, mu = high, alternative = "less")$p.value)
  } else if (startsWith(name, "holm")) {
    adjusted <- p.adjust(d$p, method = "holm")
    for (i in seq_along(adjusted)) answers[[paste0("p", i - 1)]] <- adjusted[i]
  }
  out[[name]] <- list(sha256 = digest(file = path, algo = "sha256"), answers = answers)
}
result <- list(r = paste(R.version$major, R.version$minor, sep = "."), ARTool = as.character(packageVersion("ARTool")),
               coin = as.character(packageVersion("coin")), datasets = out)
writeLines(toJSON(result, auto_unbox = TRUE, digits = NA, pretty = TRUE), file.path(here, "answers.json"))
cat("In", file.path(here, "answers.json"), ":", length(out), "datasets\n")

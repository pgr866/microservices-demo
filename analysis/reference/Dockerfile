# The referee of the analysis: R, with ARTool (the aligned rank transform) and coin (exact tests with ties), from the
# packages as they were on one day. It runs by hand, never in the CI: its answers go to answers.json, in git, and the
# CI compares analysis/stats.py with them (analysis/check.py reference).
FROM rocker/r-ver:4.6.2@sha256:bb60d7b0725fd528a847fc8d5193c8c6c215e7b453cd6d5440627d6ee21984a4
ENV CRAN=https://p3m.dev/cran/__linux__/resolute/2026-12-15
RUN Rscript -e 'install.packages(c("ARTool", "coin", "jsonlite", "digest"), repos = Sys.getenv("CRAN"))' \
    && Rscript -e 'for (p in c("ARTool", "coin", "jsonlite", "digest")) library(p, character.only = TRUE)'
WORKDIR /repo
USER 1000:1000
CMD ["Rscript", "analysis/reference/reference.R"]

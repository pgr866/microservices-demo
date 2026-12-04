# The tools of the CI, each one fixed by its digest, so that it checks with the same ones today, in a year and
# on any machine, and never with those that the runner of GitHub happens to have. See README.md.

# Vulnerabilities, on its own: images.py runs it against the Docker of the machine.
FROM aquasec/trivy:0.76.2@sha256:8f6bb947dbc528902e11f2f5be52f7b519f6a39d5d148f41166f2040499768fb AS trivy

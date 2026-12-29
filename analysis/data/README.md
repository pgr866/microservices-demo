# The campaigns that the CI analyses again

*[Español](README.es.md)*

`analysis/run.sh check` analyses these two again in every pull request, and fails if their report changes: a change of the analysis can't move a verdict without being seen.

| Folder | What it is |
|---|---|
| [`pilot/`](pilot/README.md) | The pilot, measured in kind: two rounds |
| [`made-up/`](made-up/README.md) | A campaign of five rounds that nobody measured, made up so that every verdict comes out |

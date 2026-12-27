# 0020. One job of GitHub gets into Azure, with no code of others, and shows a summary instead of the plan

- Status: Accepted; since [0031](0031-the-pipeline-that-creates-and-destroys.md), three jobs, and those that create and destroy apply the plan that they compared; the job of the campaign has the action of Microsoft next to its pass, since [0036](0036-the-campaign-in-two-scripts.md); without the pretended Azure in the CI since [0038](0038-the-tools-check-and-sign.md); Terraform and an action get in, and the plan is shown, since [0039](0039-azure-with-terraform-and-a-few-commands.md)
- Date: 2026-12-05

## Context

The pipeline of the infrastructure (Task 11) begins by trying the identity that [ADR 0018](0018-terraform-by-what-lives-together.md) gave to GitHub. Its log is public, and what the plan of Terraform and the errors of Azure print says whose account it is. Each try has to be approved by the author, and can only happen from `main`, once merged.

The usual way is an action of Microsoft that gets in and leaves the command line of Azure signed in, `terraform plan` in the next step, and the file of the plan uploaded, so that the next job applies that one.

## Decision

**One job,** in [`infra.yaml`](../../.github/workflows/infra.yaml), asked for by hand. The CI fails if any other has an environment, a secret or something to write, and if this one has more than it needs.

**It gets in by itself,** with the request that changes the paper of GitHub for a pass of Azure ([`azure/infra.py`](https://github.com/pgr866/microservices-demo/blob/e6da8edb/azure/infra.py)). The only code of others in the job is the one that downloads the repository, fixed by its SHA. Its tools are those of the CI, fixed by their digest, and it brings no cache.

**The plan stays in the memory of the job.** It is compared with `ci/terraform.toml`, and only what would be created is shown. It isn't uploaded: what GitHub hides in a log, it doesn't hide in a file. When the job creates, it will plan again, and create only if the list is the same.

**What the identity may not do is read, never tried.**

**Terraform is told only what is on a list,** in the script and in `ci/terraform.toml`, and nothing on it changes Azure. To create and destroy, both have to change.

**Its permissions stay as they are.** It doesn't get the whole subscription to read, so it can't say that nothing is left of a session: that goes on being of the author, with `azure/left.py`.

## Consequences

- A hundred lines that an action would have saved, and that have to be kept. In return, what Azure looks at can be seen, and somebody who steals an action gets no pass.
- Who approves creating will see a list, and not each value. The values are in git, and the CI compares them with what was decided.
- The script is tried with a GitHub and an Azure that aren't there. They answer what we believe: twice the real ones answered something else.
- The pass is worth 24 hours, also when the job has ended. Nothing writes it down.

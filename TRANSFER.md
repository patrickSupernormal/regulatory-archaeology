# Transfer Runbook

Steps for transferring this repository to a dedicated AI-safety research organisation.

## Prerequisites

- The receiving organisation confirms readiness to accept
- A GitHub organisation account exists for the receiving org
- The receiving org has reviewed the repo contents and ROADMAP.md

## Steps

### 1. GitHub repository transfer

Follow [GitHub's transfer process](https://docs.github.com/en/repositories/creating-and-managing-repositories/transferring-a-repository). The original URL (github.com/patrickSupernormal/regulatory-archaeology) will redirect automatically. Existing clones continue to work.

### 2. Update CODEOWNERS

Replace `@patrickSupernormal` with the new org's maintainer team in `.github/CODEOWNERS`.

### 3. PyPI maintainer transfer (if published)

If the package has been published to PyPI by the time of transfer, add the new org's maintainer account as a PyPI owner and remove the original. Follow [PyPI's maintainer management docs](https://docs.pypi.org/trusted-publishers/adding-a-publisher/).

### 4. Update CITATION.cff

Update `repository-code` URL to the new org's URL. Update author affiliation if applicable.

### 5. Update README

Change the "Transfer status" line from "Intended for eventual transfer" to "Maintained by [org name]." Update any URLs that reference the old GitHub path.

### 6. Update DNS and docs (if applicable)

If a documentation site or custom domain exists by transfer time, update DNS records and any CI/CD deployment configs to point at the new org's infrastructure.

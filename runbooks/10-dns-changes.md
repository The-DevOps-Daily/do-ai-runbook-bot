# Runbook: DNS changes

All public DNS records for `quillstack.example` live in Terraform in the `quill-infra` repository,
in the `dns/` module. The DNS provider is DigitalOcean DNS.

## Rules

- **No manual edits in the DigitalOcean control panel.** The next `terraform apply` reverts them, and
  the nightly drift check opens an alert for any manual change.
- The default TTL is **300 seconds**. MX and TXT records use 3600 seconds.
- Before a planned migration, lower the TTL of the record to 60 seconds at least 24 hours before the
  change, and raise it back to 300 after.

## Make a change

1. Open a pull request against `quill-infra` that changes `dns/records.tf`.
2. CI runs `terraform plan` and posts the plan on the pull request. Read it: a change to a record
   name shows as destroy and create.
3. Get one approval from the platform team.
4. Merge. The `apply-dns` pipeline runs `terraform apply` on main.
5. Check the result from outside the network: `dig +short api.quillstack.example @1.1.1.1`.

## Emergency change

During a SEV1 you may change a record in the control panel to restore service. Within 24 hours,
open a pull request that makes Terraform match the manual change, or the next apply undoes it.

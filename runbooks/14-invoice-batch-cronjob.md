# Runbook: Nightly invoice-batch CronJob missed or failed

The `invoice-batch` CronJob in namespace `quill` creates the recurring invoices for the day.
It runs at **03:30 UTC** every day and normally finishes in 20 to 40 minutes.

The CronJob uses `concurrencyPolicy: Forbid`, and the job is idempotent per billing date: a second
run for the same date skips invoices that already exist.

## Alert

`QuillInvoiceBatchMissing` fires when no successful run has finished by **05:30 UTC**.

## Check

1. `kubectl get cronjob invoice-batch -n quill` and check LAST SCHEDULE.
2. `kubectl get jobs -n quill --sort-by=.metadata.creationTimestamp | tail -5`
3. Read the logs of the last job: `kubectl logs job/<job-name> -n quill`.
4. If the CronJob was suspended (SUSPEND=True), find out why in `#quill-incidents` before resuming it.

## Run it by hand

Make sure no other invoice-batch job is running, then:

```bash
kubectl create job --from=cronjob/invoice-batch invoice-batch-manual-$(date +%s) -n quill
```

To run it for an earlier date, set the `BILLING_DATE` environment variable (format `YYYY-MM-DD`) in a
copy of the job spec. Never run two batch jobs for the same date at the same time, even though the job
is idempotent; parallel runs can send duplicate invoice emails.

## Escalate

If the batch has not finished by **09:00 UTC**, customers in Europe start to notice. Declare a SEV2
and tell the support team.

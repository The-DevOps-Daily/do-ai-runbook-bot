# Runbook: Severity levels and escalation

## Severity levels

| Level | Definition | Response |
| --- | --- | --- |
| SEV1 | Invoicing or payments down for all customers, edge 5xx above 10%, or data loss | Page the incident commander now. Status page within 15 minutes. |
| SEV2 | One major feature down, a subset of customers affected, or a certificate expiring within 72 hours | Page the primary on-call. Status page within 30 minutes. |
| SEV3 | Degraded performance with a workaround, no customer data at risk | Handle in business hours. Ticket in Jira. |

## Who to page

- Primary on-call: PagerDuty service **Quill Prod**.
- Incident commander rota: PagerDuty schedule **Quill IC**. The IC runs the call and the comms;
  they do not debug.
- Database problems (replication, failover, corruption): PagerDuty service **Quill DBA**.
- Security incidents, such as a leaked credential: page **Quill Security** and do not discuss
  details in public channels.

If nobody acknowledges a page within **10 minutes**, PagerDuty escalates to the engineering manager
on the escalation policy. You can escalate yourself earlier from the PagerDuty app.

## Incident channel

Open a Slack channel named `inc-YYYYMMDD-<short-name>` for every SEV1 and SEV2, and post the link in
`#quill-incidents`. Keep a timeline in the channel.

## After the incident

SEV1 and SEV2 incidents need a written postmortem within **5 business days**. Use the template in the
`quill-postmortems` repository. Postmortems are blameless.

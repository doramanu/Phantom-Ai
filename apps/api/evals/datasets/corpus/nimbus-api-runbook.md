# Nimbus API Operations Runbook

## Rate limits
Every Nimbus API key is limited to 600 requests per minute. Requests above the limit
receive HTTP 429 and a Retry-After header.

## On-call
The on-call rotation changes every Monday at 09:00 UTC. The primary on-call engineer
must acknowledge a page within 5 minutes.

## Database
A database failover to the standby replica takes about 90 seconds. Nightly backups are
retained for 35 days. The public status page lives at status.nimbus.example.

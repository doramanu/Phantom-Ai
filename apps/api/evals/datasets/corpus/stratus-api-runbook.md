# Stratus API Operations Runbook

## Rate limits
Every Stratus API key is limited to 120 requests per minute. Requests above the limit
receive HTTP 503 and a Retry-After header.

## On-call
The on-call rotation changes every Friday at 18:00 UTC. The primary on-call engineer
must acknowledge a page within 15 minutes.

## Database
A database failover to the standby replica takes about 4 minutes. Nightly backups are
retained for 14 days. The public status page lives at status.stratus.example.

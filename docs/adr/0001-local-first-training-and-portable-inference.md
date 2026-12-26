# ADR 0001: Local-first training and portable inference

Status: Accepted

## Context

NBA Prediction Lab consumes historical data and engineered
features through the authenticated NBA Data Hub API.

Training and production inference have different infrastructure
and computational requirements.

## Decision

- Keep historical data and model training local by default.
- Retain authenticated, read-only HTTPS access to NBA Data Hub.
- Do not require public exposure of the Hub API or PostgreSQL.
- Support portable, versioned training dataset exports.
- Support optional remote GPU training on Kaggle or Colab,
  subject to data licensing and privacy requirements.
- Package trained models as independently deployable artifacts.
- Separate training dependencies from inference dependencies.
- Prefer outbound synchronization of approved artifacts and data.
- Keep credentials outside version control and deployment images.

## Deferred decisions

- Cloud hosting provider.
- Cloud database technology.
- Production feature synchronization.
- Upcoming-game ingestion.
- Production historical data retention.

## Consequences

Local research can proceed without committing to a cloud
architecture. Production inference must eventually operate
without requiring access to the local training database.

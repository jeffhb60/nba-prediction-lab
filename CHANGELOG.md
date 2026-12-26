# Changelog

All notable changes to NBA Prediction Lab will be documented in this file.

The format is based on Keep a Changelog, and this project adheres to Semantic Versioning.

## [Unreleased]

### Added
- Game-level predictive feature engineering with 131 candidate predictors.
- Predictive exploratory analysis notebook.
- Historical distribution drift analysis notebook.
- Era-relative scoring and matchup features.
- Feature missingness and redundancy analysis.
- Synthetic temporal leakage regression tests.

### Fixed
- Handle undefined correlations for constant and missing features.

### Validation
- Constructed 22,808 game-level observations across 19 seasons.
- Successfully executed all three feature research notebooks.
- Preserved the locked 2025–26 historical test season.

### Added
- Reusable authenticated NBA Data Hub research client.
- Versioned local Parquet snapshots with provenance and integrity validation.
- Historical regular-season acquisition covering 2006–07 through 2024–25.
- Data quality notebook covering season completeness, game integrity, team pairing, and missing feature values.
- Research dependencies for Jupyter and exploratory data analysis.
- Unit tests for snapshot caching, partition validation, team pairing, and historical evaluation boundaries.

### Fixed
- Isolated SSL context initialization in the configuration unit test to prevent Windows environment dependencies from affecting test execution.

### Validation
- Validated 19 historical regular seasons containing 22,808 games and 45,616 team feature records.
- Confirmed zero reported structural integrity violations and no missing development snapshots.
- Preserved 2025–26 as the locked historical test season.

### Known Limitations
- Current-season operational data is not yet available through the queried Data Hub endpoint.
- Full-season upcoming game schedules require a Data Hub enhancement.
- Historical venue and scheduled-start metadata are incomplete.
- Rolling-window features contain expected early-season missing values.
- Historical playoff acquisition remains outside the initial research scope.
- Point-in-time feature correctness requires further validation.

## [0.1.0] - 2026-12-26

### Added

- Python 3.12 project foundation with uv dependency management.
- Reproducible dependency lockfile.
- Authenticated, read-only NBA Data Hub integration.
- HTTPS certificate verification and API key authentication.
- Dataset registry and sample schema validation.
- Historical game and team feature retrieval.
- Centralized configuration and automatic `.secrets` loading.
- Environment variable and command-line configuration overrides.
- Interactive authentication fallback.
- Windows certificate path support.
- Public configuration template without credentials.
- Git and Docker exclusion rules for credentials and private data.
- Credential redaction.
- Automated unit tests and live integration validation.
- Lightweight GitHub Actions continuous integration.
- Local-first training and portable inference architecture decision record.

### Fixed

- GitHub Actions checkout compatibility with SHA-256 Git repositories.

### Security

- Read-only access to NBA Data Hub.
- Separation of application and database credentials.
- Local-only HTTPS enforcement.
- Protection of private datasets, credentials, and generated model artifacts.
- Read-only GitHub Actions permissions.

### Validation

- Eleven automated unit tests passed locally.
- Live Docker gateway connectivity verified.
- HTTPS certificate verification and API authentication verified.
- Historical game and team feature retrieval verified.

### Known Limitations

- Full historical coverage and current-season availability require validation.
- No predictive models have been trained.
- Cloud deployment architecture remains intentionally undecided.
- The 2025–26 season remains reserved for locked historical evaluation.

[Unreleased]: https://github.com/jeffhb60/nba-prediction-lab/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/jeffhb60/nba-prediction-lab/releases/tag/v0.1.0
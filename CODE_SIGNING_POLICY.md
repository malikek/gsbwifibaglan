# Code Signing Policy

This project (**GSB Wi-Fi Oto-Giris**, repository: `https://github.com/malikek/gsbwifibaglan`) uses free code signing provided by [SignPath.io](https://signpath.io/), and a certificate by the [SignPath Foundation](https://signpath.org/) (upon approval).

## Team Roles and Approvals

- **Author / Maintainer:** `@malikek` (responsible for code review, release tagging, and manual signing approval).
- **Committers & Reviewers:** Only project maintainers with two-factor authentication (2FA) enabled may merge changes into `main` or approve signed releases.
- **External Contributions:** All pull requests are manually reviewed before merging into the release branch.

## Build and Signing Process

- All signed binaries (`GSB-WiFi-OtoGiris.exe`) are built strictly from this public GitHub repository using the automated GitHub Actions workflow at [`.github/workflows/build.yml`](.github/workflows/build.yml).
- Locally compiled binaries are **never** submitted for code signing.
- Every release signing request requires manual approval by a maintainer.
- The project is licensed under the [MIT License](LICENSE) and contains no proprietary or closed-source code written by the maintainers.

## Privacy Policy

This program will **not** transfer any information to other networked systems unless specifically requested by the user or required for its core functionality:

- **Credentials:** Your username (T.C. Kimlik No) and password are stored **exclusively on your local Windows machine** inside Windows Credential Manager (`keyring`). They are never written to plain-text files, logs, or external servers.
- **Network Requests:** The application only communicates with:
  - `https://wifi.gsb.gov.tr` (GSB Wi-Fi captive portal login and logout endpoints),
  - `http://detectportal.firefox.com/success.txt` and `http://neverssl.com` (standard captive portal / connectivity checks).
- **No Telemetry:** The application collects no analytics, crash reports, advertisements, or tracking data.

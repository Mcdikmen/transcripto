# Security Policy

## Supported versions

Only the latest release receives security fixes.

## Reporting a vulnerability

Please **do not open a public issue** for security problems.

Report vulnerabilities privately through GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
("Report a vulnerability" under the repository's **Security** tab).

Include:
- a description of the issue and its impact
- steps to reproduce, or a proof of concept
- the affected version and your Windows/Python versions

You can expect an acknowledgement within 7 days. Once a fix is released, we will credit
you unless you prefer to stay anonymous.

## Scope

Transcripto processes sensitive audio. The following are especially relevant:
- any path through which audio or transcripts could leave the machine without the user's action
- unsafe handling of files in the recordings or transcripts folders
- dependency vulnerabilities that affect the app

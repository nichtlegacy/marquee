# Reporting a vulnerability

Use [GitHub private vulnerability reporting](https://github.com/nichtlegacy/marquee/security/advisories/new) for issues such as credential exposure, unintended network access or disclosure of private library data. If the form is unavailable, contact the maintainer using a private channel listed on the [maintainer profile](https://github.com/nichtlegacy) if available.

Include the version or image digest, installation method, affected component, expected and observed behavior, and the smallest reproduction using fictional data. Explain who needs access and what they could learn or change.

Never attach a live webhook URL, API token, full configuration, state database or unredacted logs. If a credential was exposed, revoke it at the provider and replace it in your installation. Deleting the message alone leaves the credential usable.

See [Security and privacy](docs/security.md) for deployment guidance.

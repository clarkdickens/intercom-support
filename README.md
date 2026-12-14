# Intercom Support

Intercom is a Clark Dickens desktop preview for Microsoft 365 and Microsoft Purview administrators. It reads configuration and administrative metadata within the signed-in account’s access. You review the data to share with your AI app.

## Downloads

Get the signed preview for **Mac with Apple silicon** or **Windows x64**. The download page lists the current installers and their SHA-256 checksums. [Download Intercom](https://intercom365.com/#preview) · [Release notes](https://github.com/clarkdickens/intercom-support/releases)

## Publishing a signed desktop release

Build and sign the installers and update packages with the desktop repository's release scripts. Stage both installer files, both full update packages, both `releases.*.json` feeds and `SHA256SUMS.txt` on one GitHub draft tagged `vYY.MM.DD.N`. Include the installer, package and feed hashes for both platforms in the manifest.

From **Actions → Publish signed Intercom release**, run the workflow against `main` with the staged tag. It checks the feeds, byte sizes, SHA-256 hashes and publisher signatures before publishing the draft with all of its assets. It then updates `downloads.json`, which the marketing page reads for both download buttons. Once GitHub's cache refreshes, the site shows the new release without a site deployment.

The workflow preserves the release's prerelease setting. The installed app accepts public prereleases on both update channels. If publishing succeeds but the catalog push fails, rerun the workflow with the same tag to synchronize the marketing page.

## Use Intercom with an AI app

- **Live connection (MCP).** Choose **Connect an AI app** for a supported local AI app. Keep Intercom open and review incoming requests in **Requests**. [Connection setup](https://intercom365.com/docs/#mcp)
- **AI Files.** Available on Mac and Windows from version 26.12.06.1. Choose **Use AI files** to save a folder for a local workspace or a text attachment for a chat app such as ChatGPT or Microsoft 365 Copilot Chat. In **Requests**, choose **Paste AI request** to review and approve a JSON request, then export the results back to that chat. [File workflow](https://intercom365.com/docs/#ai-files)

## Bugs and support questions

Search existing issues first. Use the bug report form for unexpected behavior and the support form for help with setup, sign-in, or using the preview. Include your Intercom version, operating system, AI app, and whether you used a live connection or files. [Troubleshoot setup](https://intercom365.com/support/#ai-setup)

Issues are public. Use fictional examples and remove tenant data, account details, access tokens, MCP pairing tokens, and private content from logs or screenshots. [Search issues](https://github.com/clarkdickens/intercom-support/issues) · [Open a bug report or support question](https://github.com/clarkdickens/intercom-support/issues/new/choose)

## Security concerns

Use GitHub’s private reporting form for suspected vulnerabilities, unexpected exposure of tenant data, or possible package tampering. Include the affected build, operating system, and suspected impact. [Report a security concern privately](https://github.com/clarkdickens/intercom-support/security/advisories/new) · [Security policy](SECURITY.md)

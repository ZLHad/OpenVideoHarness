**Native Windows installer and portable style swatches**
- Why: Windows users can install OpenVideoHarness and render style, component and recipe samples from a native terminal.
- `install.ps1` checks prerequisites, supports a dry run and uses saved mirror settings for downloads. Swatches use the same Python renderer across platforms, and mux records use forward slashes.

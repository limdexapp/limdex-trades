# Report a security concern

Use the repository’s **Security** tab and **Report a vulnerability** if available. If unavailable, ask [support@limdex.app](mailto:support@limdex.app) for a private reporting channel. Send only the product and version in that request. Wait for a verified private channel before sharing details. Do not put sensitive details in issues, discussions or pull requests.

Include the affected version or commit, platform, observed impact and steps using synthetic data. Remove account names, file paths, tokens, private URLs and metadata from images. Never attach settings, session files, raw logs, real trades or recipient lists. If access may have leaked, stop affected services, revoke sessions and rotate the exposed secrets at their providers. Deleting a file leaves earlier copies intact.

## Local credentials

Use standalone [Credential Sync Setup](https://limdex.app/downloads#credential-sync) if you want optional cookie syncing between Trades and Market. Restart both apps and reload the extension after updating. Older writers can save plaintext again or miss protected values.

On first read the app protects saved cookies, account tokens, webhook URLs, API keys and two-factor secrets using Windows current-user DPAPI. It verifies the encrypted data before replacing the file. The local settings API returns masks. Enter a replacement or explicitly clear a saved value in Settings and save. Disable sync for that service first if you want it to stay cleared.

Windows programs running as you can still access these values. Other settings, logs and saves remain ordinary files. Imported source files and earlier backups are left intact. Keep them private. Restore protected backups under the original Windows profile. If you change accounts, keep the old files separate and reconnect from fresh settings. An unreadable protected file is never silently reset.

## Shared Discord notifications

The [Discord connection](docs/setup.md#discord-notifications-on-windows) requests only `webhook.incoming`. The app discards the OAuth access and refresh tokens. Windows protects the shared webhook credentials with user-scoped DPAPI in `%LOCALAPPDATA%\Limdex\Discord\connections.dpapi`. Programs running as the same Windows user can use these credentials. Keep that folder private.

Disconnecting stops future use by these apps on this computer. If a credential may be exposed, revoke the webhook in Discord. Existing legacy bot settings in app configuration files remain separate.

## Limdex Trades data boundaries

Startup and preparation can contact Roblox, Rolimon’s and RoUtility for inventory, pricing, ownership and profile data. Optional notifications may send run details to Discord. Preparation can make requests even when no trade is sent. Approving **Start send** can initiate real trades.

Protect both `data/` and `dist/data/`, including settings, account credentials, saves, owner and recipient caches, and logs. Older settings and backups can contain unencrypted credentials. Stop the app before moving or deleting these files.

[Credential Sync](https://limdex.app/downloads#credential-sync) is optional and distributed separately ([setup guide](https://limdex.app/docs-credential-sync)). Its installer registers only this user’s Chrome host. Inspect older browser and system registrations separately when upgrading. Chrome grants alarms, cookies, storage and native messaging permissions, with site access requested for each selected service. It can read Roblox, Rolimon’s, Adurite or RoUtility sessions, request the Roblox account ID and write to existing Trades and Market configurations. It stores preferences in Chrome. Native files and backups may retain credentials after access is revoked.

Chrome alarms let the extension signal its presence to Market at `127.0.0.1:5100` once a minute, including when sync is off. This fixed request omits credentials, rejects redirects and gives Market no access to extension settings. The browser supplies an extension origin. Any local process listening on that port could observe the signal.

Leave it off unless you need it. To retire it, deselect services and save, remove the extension in Chrome, then run the matching `extension/uninstall_host.bat` for this installer. Check earlier registrations separately. Clear saved sessions in both installations, including RoUtility session files, and revoke sessions at each provider. Keep native host logs private.

[Remove local settings and revoke access](docs/setup.md#recovery-and-removal).

## Testing and releases

Use disposable copies with blank settings, mock responses and external traffic blocked from startup. Treat executable files from forks as independent builds. Check the owner and repository against the [source instructions](README.md#build-from-source). Compare the ZIP with its matching `.zip.sha256` file and the commit in `BUILD.json` with your checkout. A matching hash alone cannot identify a publisher.

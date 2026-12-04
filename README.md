# Manuscript Discovery

Prepare a passage of an [eBible.org] translation for [Manuscript Discovery]
study. The manuscript omits chapter and verse numbers, editorial headings,
footnotes and cross-references. It includes a passage title, page numbers,
optional line numbers and space for notes. Export to PDF or plain text, with
an optional second translation.

[eBible.org]: https://ebible.org
[Manuscript Discovery]: https://fionapfennigwerth.info/manuscript-discovery/


## Quick start

From a source checkout:

```sh
nix develop
python -m manuscript_discovery ingest ~/ebible
python -m manuscript_discovery build-assets
python -m manuscript_discovery
```

Download each translation's USFX archive (`<id>_usfx.zip`) from its eBible
page into `~/ebible` before ingesting. The development shell sets the database
path to `data/library.sqlite` unless overridden. Open
<http://127.0.0.1:8000> to use the app.


## Translations

Ingestion reads the following files from each archive:

| File                        | Content                                                               |
| --------------------------- | --------------------------------------------------------------------- |
| `*_usfx.xml`                | Scripture, paragraph and poetry markup, book names                    |
| `*metadata.xml`             | Translation names, language, script, direction, country and copyright |
| `*VernacularAdditional.xml` | One-line licence notice                                               |

Metadata is optional. The translation ID is used as the name when no name is
available. Typography is derived from the language and script metadata.

Ingestion skips archives with an unchanged SHA-256 hash, parses changed files
in parallel (`--jobs`), and replaces each translation in a single database
transaction. Malformed archives are logged and skipped.

Ingestion rejects archives and USFX members larger than 64 MiB, XML nesting
beyond 128 elements, and XML containing more than one million elements.
Optional metadata members are limited to 2 MiB of decompressed data; oversized
metadata is ignored. These input limits do not bound total parser memory.


## Manuscript layout

- Continuous prose by default. Paragraph breaks and poetry lines can be
  preserved using the source's USFX markup; disabling either option merges
  text rather than introducing new breaks.
- Line numbers restart on each page. In parallel layouts only the first
  translation is numbered.
- Space for notes adds wide margins and 1.5-line or double spacing.
- An optional colophon includes the translation name and licence and copyright
  information.

A passage stays within one book. Switching translations preserves the selected
passage and the URL records the selection. If a translation lacks part of the
range, rendering is disabled until the user chooses a valid range or selects
**Fit passage to these translations**. The server rejects invalid ranges
rather than silently shortening them.


## Deployment

### NixOS

Import the module from the flake's `nixosModules.default` or directly from
`nix/module.nix` in a checkout. The following configuration enables the service
and exposes it through nginx:

```nix
services.manuscript-discovery = {
  enable = true;
  sourceDir = "/srv/ebible";
  openFirewall = true;
  nginx = {
    enable = true;
    domain = "manuscripts.example.org";
  };
};
security.acme.acceptTerms = true;
security.acme.defaults.email = "ops@example.org";
```

Point the domain's DNS record at the server and make TCP ports 80 and 443
reachable. Set `nginx.acme = false` to supply a certificate through
`services.nginx.virtualHosts` instead of using ACME.

Without `nginx.enable`, the application listens on `host` and `port` (defaults:
`127.0.0.1` and `8000`). Use an external reverse proxy for public deployment.
`openFirewall` opens the application port in this mode, or ports 80 and 443
with nginx enabled.

#### Storage and ingestion

`dataDir` (default `/var/lib/manuscript-discovery`) must be a dedicated absolute
directory. systemd-tmpfiles manages the following layout:

```text
<dataDir>/
  db/library.sqlite
  web-root/
  ingest-root/
```

When `sourceDir` is set, the `manuscript-discovery-ingest.service` oneshot unit
runs before the web service starts. The ingestion user must be able to read
the source archives. Restart `manuscript-discovery.service` to ingest new or
changed archives. Stop the web service before running an external database
writer.

With ingestion enabled, `db/` is owned by `manuscript-discovery-ingest`
and group `manuscript-discovery-db` (mode 0750). Ingestion creates
group-readable files (mode 0640). The web service has read-only access to the
database through the database group and does not mount the source archives.
With no `sourceDir`, provide an existing `db/library.sqlite` readable by the
web user or database group; in that configuration `db/` belongs to the web user
and no ingestion root is created.

The services have separate users and filesystem roots. Both mount the
database at `/db` inside their own root; neither can see the rest of `dataDir`.
Only ingestion has a writable database mount.

#### nginx

With nginx enabled, the web service has no TCP listener and uses a private
network namespace. nginx connects through
`/run/manuscript-discovery/app.sock` (mode 0660, directory mode 0750) using the
web service's group.

nginx terminates TLS, redirects HTTP to HTTPS, sends HSTS, overwrites forwarded
client addresses, and applies per-client and global rate limits. It accepts
only GET and HEAD on application routes, with bounded connections, request
bodies and timeouts. Routes not implemented by the app return 404 without
being proxied, including the health endpoints.

The `nginx.rateLimit` options accept rates such as `5r/s` or `10r/m`. The
`pdf` limit does not count plain-text exports, which still have general and
global limits. If another proxy or CDN sits in front of nginx, configure its
real-IP module so rate limits use the actual client address.

Probe the service locally through its socket:

```sh
sudo curl --unix-socket /run/manuscript-discovery/app.sock http://localhost/readyz
```

When adding a UI asset, include its filename in `nginx.staticFiles`. The route
allowlist is checked by `tests/test_nginx_paths.py`.

### Docker

```sh
nix build .#docker
docker load < result
docker run --rm -v md:/data -v ~/ebible:/sources:ro manuscript-discovery ingest /sources
docker run -p 8000:8000 -v md:/data manuscript-discovery
```

The image runs as UID/GID 65534; make sure the volume is writable by this
identity and the source archives are readable. Use a reverse proxy for TLS
and public access.


## Configuration and operation

Application settings are `MANUSCRIPT_*` environment variables, defined in
`src/manuscript_discovery/settings.py`. On NixOS, set them through
`services.manuscript-discovery.settings` using lower-case names and string
values, for example `settings.max_concurrent = "2";`.

### Resource limits

| Setting (without `MANUSCRIPT_`) | Standalone default | NixOS default | Purpose                                          |
| ------------------------------- | ------------------ | ------------- | ------------------------------------------------ |
| `MAX_CONCURRENT`                | CPU count          | 1             | Active preview and export requests               |
| `MAX_WAITING`                   | 16                 | 4             | Queued document requests                         |
| `TYPST_JOBS`                    | Unset              | 2             | Compiler parallelism; unset uses Typst's default |
| `LIMIT_CONCURRENCY`             | 64                 | 64            | Uvicorn connection and task limit                |
| `TIMEOUT_S`                     | 30                 | 30            | Seconds per compiler invocation                  |
| `MAX_VERSES`                    | 3000               | 3000          | Selection size                                   |
| `MAX_PDF_MB`                    | 32                 | 32            | PDF size in MiB                                  |
| `MAX_PREVIEW_MB`                | 32                 | 32            | Combined preview output in MiB                   |
| `PREVIEW_CACHE_MB`              | 64                 | 64            | In-memory preview cache in MiB                   |

Document admission covers database access, document construction and rendering,
including plain-text exports and cached preview lookups. Excess requests get
HTTP 503 with `Retry-After: 5`. Retrieving cached PNGs does not require a
render slot. Keep `LIMIT_CONCURRENCY` above the document admission limit to
leave capacity for other endpoints.

Typst is terminated on timeout or when the render is abandoned. Compiler
diagnostics retain at most 64 KiB per stream. Allow for queueing and document
construction when setting proxy read timeouts (`nginx.readTimeout`, 45 s by
default).

NixOS limits each service to two CPU cores' worth of time and 2 GiB of memory.
The web service also has a 64 MiB per-file size limit; adjust it if raising
output limits. Measure CPU and memory use before increasing concurrency.

Run one Uvicorn worker: the render gate and preview cache are process-local.

### Reverse proxy requirements

For external proxies, configure TLS, HSTS, compression and rate limiting.
Preserve the application's security headers and do not rewrite the HTML: its
Content Security Policy contains hashes of the inline script. API docs are
disabled.

Set `MANUSCRIPT_TRUSTED_PROXIES` to the trusted proxy addresses. The default is
`127.0.0.1` over TCP; Unix socket connections trust forwarded headers by default
because socket permissions control access. Do not use `*` on a publicly
reachable TCP listener.

### Health and logs

| Endpoint      | Purpose                                                          |
| ------------- | ---------------------------------------------------------------- |
| `/healthz`    | Liveness                                                         |
| `/readyz`     | Readiness (library contains translations and Typst is available) |
| `/api/health` | Application and Typst versions, CJK preview diagnostic           |

Logs go to stderr at `MANUSCRIPT_LOG_LEVEL`. Access logs contain query strings,
including selected passages and custom titles. SIGTERM allows up to 15 seconds
for graceful shutdown. Invalid configuration exits with status 2.


## Development

### Web assets

The UI consists of `src/manuscript_discovery/static/index.html` and
`ui/tailwind.css`, which defines the theme and source paths for [Tailwind CSS].
Keep dynamically assigned utility classes literal so the compiler can find
them. The colour scheme follows the browser preference.

`python -m manuscript_discovery build-assets` compiles `static/styles.css`
and minifies the assets into `static/dist/` using [tdewolff/minify]. Both
outputs are generated and ignored by Git. The app prefers `dist/` when
present, otherwise it serves the source files.

For UI development, remove `static/dist/` if present and watch the stylesheet:

```sh
tailwindcss -i ui/tailwind.css -o src/manuscript_discovery/static/styles.css --watch
```

The page needs the compiled stylesheet to be styled. Wheel builds run both
asset tools when available; Nix requires them through
`MANUSCRIPT_REQUIRE_TAILWIND` and `MANUSCRIPT_REQUIRE_MINIFY`.

[Tailwind CSS]: https://tailwindcss.com
[tdewolff/minify]: https://github.com/tdewolff/minify

### Tests

```sh
(cd tests/ui && npm ci)
pytest
```

The UI suite uses Node and jsdom to exercise the source and minified UI
against running test servers. Tests skip when their external dependencies are
unavailable. Use `pytest -m "not ui"` to omit the UI suite, or run `npm test`
in `tests/ui` with `UI_BASE_URL` to test a running server. The Nix package build
runs the Python suite; the npm UI dependencies are not part of that build.

### Rendering and storage

SQLite stores one compressed JSON row per chapter and separate book outlines
for lookups without decompressing the text. `usfx` and `metadata` parse
archives, `library` stores and retrieves translations, `document` selects and
formats passages, `typography` determines font and language settings, and
`typeset` invokes Typst. The compiler receives a fixed template and JSON data,
not generated source containing user input.

The preview renders low-resolution PNGs (96 ppi, six displayed pages by
default). The browser debounces changes and cancels superseded requests.
The server estimates a text cutoff before compilation and caches images by a
content hash. Identical concurrent previews share a compiler task, which is
cancelled when the last waiter leaves. Images use private immutable caching;
UI assets are revalidated with ETags.

### Fonts

The Nix font closure includes Libertinus Serif for Latin and Cyrillic,
Gentium for Greek and selected extended Latin languages, Amiri for
Arabic-script texts, static Noto Serif CJK for Chinese, Japanese and Korean,
and Noto families for Hebrew, Indic, Southeast Asian, Ethiopic, Armenian and
Georgian scripts. Font selection is automatic from language, script and region
metadata; an explicit script takes precedence for font selection unless a known
edition-specific correction applies. Typst normally infers text direction from
the language, shaping scripts from Unicode character runs, and hyphenation from
paragraph justification and available language patterns.
Unknown scripts retain general font fallback. No host fonts are required in the
packaged application. The base size control is shared, with small
script-specific optical size and leading adjustments. Parallel output remains
two independent columns. These
profiles are intended for dozens of languages, but actual glyph coverage and
shaping vary by edition.

#### Edition-specific typography overrides

Known eBible metadata errors and mixed-script language variants are recorded in
`src/manuscript_discovery/typography_overrides.py`, keyed by the exact archive
translation ID (the part before `_usfx.zip`). Each entry can override the ISO
15924 script used for font selection and optionally the dominant text direction
when Typst's language default is unsuitable.

For example, `uiglat`, `uigcyr` and `uigara` all report Latin script in their
metadata even though they use Latin, Cyrillic and Arabic respectively. They
need different font profiles and directions despite sharing the same language
code. The registry corrects these editions at document construction time; it
does not change source metadata, require re-ingestion, or force Typst's shaping
script. Add new entries only after inspecting the actual edition's text.

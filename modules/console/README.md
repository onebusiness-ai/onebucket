# OneBucket Console

The web administration console built into the OneBucket server. The server
starts it on `--console-address` (see `initConsoleServer` in
`cmd/common-main.go`); it is not shipped separately.

Source code: <https://github.com/onebusiness-ai/onebucket>

## What this module is

This is a fork of MinIO Console (`github.com/minio/console`, AGPL-3.0). It is
v1.7.3, the last upstream release with the full admin UI, plus every
non-removal fix up to v1.7.6. The Go module path is unchanged and the root
`go.mod` points at this directory with a `replace` directive.

Changes made for OneBucket:

- The UI presents itself as OneBucket and uses the OneBucket logo. MinIO's
  names and logos are trademarks and are no longer shown as the product's.
- No contact with MinIO, Inc. services. Removed: SUBNET registration and API
  key screens, call home, the licence plan, pricing and FAQ screens, the
  releases endpoint, the standalone self-update command, and the upload of
  health reports. Health reports, profiles and inspect archives are still
  generated and downloaded locally.
- The browser makes no request to any other host. The login page no longer
  loads GPU benchmark data from a CDN, and the in-app help is short text that
  ships with the console instead of links to external sites.
- The licence page (`/license`, "License" in the menu) states that the product
  is AGPLv3 and links to the source repository. The link target is
  `SOURCE_CODE_URL` in `web-app/src/config.ts`.

`LICENSE`, `NOTICE` and `CREDITS` are upstream's and must stay. Existing files
keep MinIO's copyright header.

## Layout

| Path | Contents |
| :-- | :-- |
| `api/`, `pkg/`, `models/` | Go server: REST and websocket API the UI talks to. `api/operations`, `models/` and `api/embedded_spec.go` are generated from `swagger.yml` with go-swagger v0.31.0 (`make swagger-gen`). |
| `web-app/src` | React UI (TypeScript, Create React App). `src/api/consoleApi.ts` mirrors `swagger.yml`. |
| `web-app/public` | Static files, including the logo and icon files. |
| `web-app/build` | The compiled UI. **Committed**, because `web-app/assets.go` embeds it into the Go binary. |
| `../mds` | The component library the UI is built on (see below). |

## Rebuilding the UI

You need Node (20 or newer; 24 is known to work) with `corepack`. Nothing is
fetched from a MinIO-owned repository; third-party packages come from the npm
registry.

```sh
# from the repository root
make -C modules/console/web-app build-static   # yarn install + production build into web-app/build
go build -o onebucket .                        # embeds web-app/build
```

`build-static` runs `corepack yarn install && CI=false corepack yarn build`
(about two to four minutes). `CI=false` keeps lint warnings from failing the
build. A warning that the optional native package `canvas` could not be
compiled is harmless.

UI changes take effect only after both steps: the Go binary serves the bundle
that was in `web-app/build` when it was compiled.

For development, `corepack yarn start` in `web-app` serves the UI on port 5005
and proxies API calls to a console on `localhost:9090`.

## mds, the component library

The UI imports its components, icons, themes and the logo components from
`mds`, MinIO's design-system package (v1.0.4, AGPL-3.0-or-later). Its
repository is gone and it was never published to npm, so the source lives in
`modules/mds` and is maintained there.

- `modules/mds/src` is the source. `modules/mds/dist` is the built library and
  is **committed**.
- The web app depends on the built library by path:
  `"mds": "file:../../mds/dist"` in `web-app/package.json`. Yarn copies that
  folder into `node_modules`. `dist/` carries its own generated
  `package.json`, so the copy contains only the built library, not the
  library's sources or its `node_modules`.
- `web-app/yarn.lock` records a checksum of `mds/dist`. When `dist/` changes,
  the lock file changes with it; commit both.

After changing anything under `modules/mds/src`:

```sh
make -C modules/console/web-app mds            # rebuild modules/mds/dist (rollup), refresh node_modules/mds
make -C modules/console/web-app build-static
go build -o onebucket .
```

or `make -C modules/console/web-app all` for the first two steps together.

## Logo files

The artwork is owned by the repository root, in `assets/logo/`. Copies are
used here because the web app cannot import files from outside its folder:

- `web-app/public/onebucket-mark.svg`, `onebucket-mark-dark.svg`,
  `onebucket-logo.svg`, `onebucket-logo-dark.svg`, and `favicon.svg` (a copy of
  the mark) are byte-for-byte copies.
- `web-app/public/favicon.ico`, `favicon-*.png`, `android-icon-*.png`,
  `apple-icon-180x180.png`, `logo192.png` and `logo512.png` are rendered from
  `onebucket-mark.svg`.
- `modules/mds/src/components/ApplicationLogo/Logos/OneBucket/` holds the same
  drawings as React components (`OneBucketMark`, `OneBucketLogo`), used for
  the menu header, the login page and the icons that used to show MinIO's
  logo.

If the artwork changes, update all three places.

## Checks

```sh
# Go (from the repository root)
go vet github.com/minio/console/api/... github.com/minio/console/pkg/...
go test github.com/minio/console/api/... github.com/minio/console/pkg/...

# UI (in web-app)
corepack yarn tsc --noEmit
corepack yarn prettier --check src
```

## Known limitations

- The JavaScript toolchain is old: Create React App is unmaintained and
  `yarn npm audit` reports many advisories in build-time dependencies.
  Modernising it is planned separately.
- `DEVELOPMENT.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/` and the test
  suites under `web-app/e2e` and `web-app/tests` are upstream's and still
  describe MinIO Console.

# mds (OneBucket fork)

This is MinIO's `mds` React component library, v1.0.4 (AGPL-3.0-or-later),
maintained here as part of OneBucket because its upstream repository no longer
exists. The OneBucket Console (`modules/console/web-app`) is its only user.

OneBucket changes: the MinIO product logos were replaced by the OneBucket logo
(`src/components/ApplicationLogo/Logos/OneBucket`), the login wrapper has a
static background (no video, no `detect-gpu`, no network requests), and
`dist/` is built as a self-contained package.

`dist/` is committed and is what the console depends on
(`"mds": "file:../../mds/dist"`). After changing `src/`, rebuild it:

```sh
make -C modules/mds build                  # yarn install + rollup + dist/package.json
make -C modules/console/web-app mds        # the same, then refresh the console's node_modules
```

See `modules/console/README.md` for the full UI build.

---

Upstream README follows.

# MinIO Design System

The MinIO Design System is a design specification for all UI elements used in MinIO products.

## How to test

You can test this package using the embedded storybook. Please follow these steps:

1. Do `yarn install` in the root folder of mds
2. Start Story book by running `yarn storybook`
3. Open any browser and go to `http://localhost:6006`

## Build distribution files

To create distribution files you can run `yarn build` or `make build` in source folder. This will create the required dist folders.

This process is required everytime a new component is created and ready to be distributed

## License

MinIO Design System source is licensed under the GNU AGPLv3 license that can be found in the [LICENSE](https://github.com/minio/mds/blob/master/LICENSE) file.

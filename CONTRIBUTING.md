# OneBucket Contribution Guide

Contributions to OneBucket are welcome. To make the process as smooth as possible, please read this guide first.

OneBucket is a community fork of the open-source MinIO server. It is not affiliated with, endorsed by, or sponsored by MinIO, Inc. Please do not send OneBucket issues, questions or patches to MinIO, Inc. or its community channels.

## Development Workflow

Fork the OneBucket repository, make changes in a branch and then send a pull request. We encourage pull requests to discuss code changes. Here are the steps in detail:

### Set up your OneBucket repository

Fork the [OneBucket source repository](https://github.com/onebusiness-ai/onebucket) to your own account and clone your fork.

```sh
git clone <URL of your fork>
cd <cloned directory>
make build
ls ./onebucket
```

### Set up git remote as ``upstream``

```sh
$ git remote add upstream <URL of the OneBucket repository>
$ git fetch upstream
$ git merge upstream/<default branch>
...
```

### Create your feature branch

Before making code changes, make sure you create a separate branch for these changes

```
git checkout -b my-new-feature
```

### Test OneBucket server changes

After your code changes, make sure

- To add test cases for the new code. If you have questions about how to do it, please ask in an issue or on your pull request.
- To run `make verifiers`
- To squash your commits into a single commit. `git rebase -i`. It's okay to force update your pull request.
- To run `make test` and `make build` completes.

### Commit changes

After verification, commit your changes. This is a [great post](https://chris.beams.io/posts/git-commit/) on how to write useful commit messages

```
git commit -am 'Add some feature'
```

### Push to the branch

Push your locally committed changes to the remote origin (your fork)

```
git push origin my-new-feature
```

### Create a Pull Request

Pull requests can be created via GitHub. Refer to [this document](https://help.github.com/articles/creating-a-pull-request/) for detailed steps on how to create a pull request. After a Pull Request gets peer reviewed and approved, it will be merged.

See also the [pull request guidelines](PULL_REQUESTS_ETIQUETTE.md).

## What must not change

OneBucket renames the product, but some things are deliberately kept as they are upstream. Please do not change them in a pull request without prior discussion:

- The license ([AGPLv3](LICENSE)), the [NOTICE](NOTICE) and [CREDITS](CREDITS) files, and existing copyright notices and license headers. Contributions are accepted under the MIT License (see "Contribution license" below); the project as a whole is and remains AGPLv3.
- Compatibility identifiers that existing deployments depend on: the `.minio.sys` directory, `x-minio-*` headers, `/minio/*` routes and `minio_*` metric names.
- The legacy `MINIO_*` environment variable aliases. Server variables are named `ONEBUCKET_*`; every `MINIO_*` name must keep working as an alias (see the Compatibility section of the [README](README.md)).
- The Go module path `github.com/minio/minio`.

Do not add the MinIO name or logo in a way that presents OneBucket as a MinIO, Inc. product; "MinIO" is a trademark of MinIO, Inc.

## FAQs

### How does OneBucket manage dependencies?

OneBucket uses `go mod` to manage its dependencies.

- Run `go get foo/bar` in the source folder to add the dependency to `go.mod` file.

To remove a dependency

- Edit your code and remove the import reference.
- Run `go mod tidy` in the source folder to remove dependency from `go.mod` file.

The Go libraries originally published by MinIO, Inc. that the server depends on are vendored under `modules/` and wired in with `replace` directives in `go.mod`. Change those in place rather than adding a dependency on the upstream repositories.

### What are the coding guidelines for OneBucket?

OneBucket follows standard Go style. Refer to the [Go Code Review Comments](https://github.com/golang/go/wiki/CodeReviewComments) from the Go project. If you observe offending code, please feel free to send a pull request.

## Contribution license

OneBucket is distributed under the [GNU AGPLv3](LICENSE). That license covers the whole project, including the code inherited from MinIO, and it does not change.

Your own contributions are accepted under the MIT License: by opening a pull request you license the changes you wrote to the project and to everyone who receives them under the MIT License, and you confirm that you have the right to do so. Once merged, your contribution is distributed as part of OneBucket under the AGPLv3 like the rest of the code.

Do not submit code you did not write unless its license allows it to be included in an AGPLv3 project, and say where it came from.

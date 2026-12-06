# OneBucket: builds dist/ from src/. dist/ is committed, because the console web
# app depends on it ("mds": "file:../../mds/dist"); rebuild it whenever src/
# changes, then refresh the web app's copy (make -C ../console/web-app mds).

default: build

build:
	@(corepack yarn install --frozen-lockfile && corepack yarn build)

lint:
	@(corepack yarn prettier --write . --loglevel warn)

test:
	@(corepack yarn install --frozen-lockfile && corepack yarn test)

test-warnings:
	./check-warnings.sh

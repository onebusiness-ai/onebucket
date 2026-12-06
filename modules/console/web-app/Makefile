default: build-static

# OneBucket: builds the UI bundle into ./build, which assets.go embeds into the
# Go binary. Needs Node and corepack only; every dependency owned by this
# project (mds) comes from this repository.
build-static:
	@echo "Building frontend static assets to 'build'"
	@corepack yarn install && CI=false corepack yarn build

# Rebuild the mds component library from modules/mds/src and refresh the copy
# in node_modules. Run this after changing anything under modules/mds/src,
# then run build-static. yarn.lock changes when mds/dist changes (it records a
# checksum of the folder); commit it together with modules/mds/dist.
mds:
	@$(MAKE) -C ../../mds build
	@corepack yarn install

# mds, then the bundle.
all: mds build-static

build-static-istanbul-coverage:
	@echo "Building frontend static assets to 'build'"
	@if [ -f "${NVM_DIR}/nvm.sh" ]; then \. "${NVM_DIR}/nvm.sh" && nvm install && nvm use; fi && \
	  yarn buildistanbulcoverage

test-warnings:
	./check-warnings.sh

test-prettier:
	./check-prettier.sh

find-deadcode:
	./check-deadcode.sh

prettify:
	yarn prettier --write . --log-level warn

pretty: prettify

// Copyright (c) 2026 OneBucket contributors
//
// This file is part of the OneBucket fork of MinIO Design System
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published by
// the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <http://www.gnu.org/licenses/>.

// Runs after rollup. Turns dist/ into a self-contained package so the console
// web app can depend on it with `"mds": "file:../../mds/dist"`. Depending on
// the dist folder rather than on modules/mds keeps this library's sources and
// its node_modules out of the copy yarn makes for the web app.

const fs = require("fs");
const path = require("path");

const root = path.join(__dirname, "..");
const dist = path.join(root, "dist");
const pkg = require(path.join(root, "package.json"));

const distPkg = {
  name: pkg.name,
  version: pkg.version,
  description: pkg.description,
  license: pkg.license,
  main: "cjs/index.js",
  module: "esm/index.js",
  types: "mds.d.ts",
  // Everything else is bundled into the library by rollup. These three are
  // left external and must come from the application.
  peerDependencies: {
    react: "^18.0.0",
    "react-dom": "^18.0.0",
    "styled-components": "^5.3.11",
  },
  // Only needed by mds.d.ts.
  dependencies: {
    "@types/styled-components": pkg.dependencies["@types/styled-components"],
  },
};

fs.writeFileSync(
  path.join(dist, "package.json"),
  JSON.stringify(distPkg, null, 2) + "\n",
);
fs.copyFileSync(path.join(root, "LICENSE"), path.join(dist, "LICENSE"));
console.log("wrote dist/package.json and dist/LICENSE");

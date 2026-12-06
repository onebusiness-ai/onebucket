// This file is part of MinIO Console Server
// Copyright (c) 2023 MinIO, Inc.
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

// OneBucket: this file used to pick a MinIO logo variant from the licence
// plan the server wrote into a `minio-license` meta tag. OneBucket has one
// logo and one licence (AGPLv3), so only product constants remain.

export const PRODUCT_NAME = "OneBucket";
export const CONSOLE_NAME = "OneBucket Console";

// Publisher of the OneBucket fork.
export const PUBLISHER_NAME = "OneBusiness";
export const PUBLISHER_URL = "https://onebusiness.ai";

// AGPLv3 section 13: users who interact with this program over a network must
// be offered its Corresponding Source. This is the public repository; it is a
// link the user follows, the console itself never fetches it. If it is ever
// empty the UI falls back to a notice without a link.
export const SOURCE_CODE_URL: string =
  "https://github.com/onebusiness-ai/onebucket";

// Full licence text shipped with the console (web-app/public/LICENSE.txt).
// Relative on purpose so it resolves against <base href>.
export const LICENSE_TEXT_PATH = "LICENSE.txt";

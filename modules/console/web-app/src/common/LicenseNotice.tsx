// Copyright (c) 2026 OneBucket contributors
//
// This file is part of OneBucket Console, a fork of MinIO Console Server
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

import React, { Fragment } from "react";
import { LICENSE_TEXT_PATH, PRODUCT_NAME, SOURCE_CODE_URL } from "../config";

// Where a user can get the source code of the running service (AGPLv3,
// section 13). Until SOURCE_CODE_URL is set (see config.ts) there is no link
// to show, so the user is pointed at the operator instead.
export const SourceCodeOffer = () => {
  if (SOURCE_CODE_URL !== "") {
    return (
      <Fragment>
        The source code of {PRODUCT_NAME} is available at{" "}
        <a href={SOURCE_CODE_URL} target="_blank" rel="noopener noreferrer">
          {SOURCE_CODE_URL}
        </a>
        .
      </Fragment>
    );
  }

  return (
    <Fragment>
      If you use this service over a network, you are entitled to the source
      code of the version running here. Ask the operator of this service for it.
    </Fragment>
  );
};

// One-line notice for page footers.
export const LicenseFooter = () => {
  return (
    <span>
      {PRODUCT_NAME} is free software under the{" "}
      <a href={LICENSE_TEXT_PATH} target="_blank" rel="noopener noreferrer">
        GNU AGPL v3
      </a>
      {SOURCE_CODE_URL !== "" && (
        <Fragment>
          {" | "}
          <a href={SOURCE_CODE_URL} target="_blank" rel="noopener noreferrer">
            Source code
          </a>
        </Fragment>
      )}
    </span>
  );
};

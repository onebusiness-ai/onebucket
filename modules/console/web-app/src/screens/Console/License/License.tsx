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

import React, { Fragment, useEffect } from "react";
import { ApplicationLogo, Box, PageLayout, SectionTitle } from "mds";
import PageHeaderWrapper from "../Common/PageHeaderWrapper/PageHeaderWrapper";
import { setHelpName } from "../../../systemSlice";
import { useAppDispatch } from "../../../store";
import {
  CONSOLE_NAME,
  LICENSE_TEXT_PATH,
  PRODUCT_NAME,
  PUBLISHER_NAME,
  PUBLISHER_URL,
} from "../../../config";
import { SourceCodeOffer } from "../../../common/LicenseNotice";

// About and licence page. It replaces MinIO's licence plan, pricing and
// SUBNET registration screens: OneBucket has a single licence, the GNU AGPL
// version 3, and this page is where the console states it and tells network
// users how to get the source code (AGPLv3 section 13).
const License = () => {
  const dispatch = useAppDispatch();

  useEffect(() => {
    dispatch(setHelpName("license"));
  }, [dispatch]);

  return (
    <Fragment>
      <PageHeaderWrapper label={`About ${PRODUCT_NAME}`} />
      <PageLayout>
        <Box
          withBorders
          sx={{
            maxWidth: 760,
            padding: 32,
            lineHeight: 1.6,
            "& p": { margin: "0 0 14px" },
            "& .aboutLogo": { width: 220, marginBottom: 24 },
            "& .agplLogo": {
              height: 48,
              margin: "14px 0",
              padding: "6px 10px",
              backgroundColor: "#fff",
              borderRadius: 4,
              boxSizing: "content-box",
            },
            "& h3": { margin: "26px 0 10px" },
          }}
        >
          <div className={"aboutLogo"}>
            <ApplicationLogo />
          </div>
          <p id={"about-product"}>
            <strong>{CONSOLE_NAME}</strong> is the web interface of{" "}
            {PRODUCT_NAME}, an S3-compatible object storage server.{" "}
            {PRODUCT_NAME} is a community fork of the open-source MinIO object
            storage server, published free of charge by{" "}
            <a href={PUBLISHER_URL} target="_blank" rel="noopener noreferrer">
              {PUBLISHER_NAME}
            </a>
            .
          </p>

          <SectionTitle separator>License</SectionTitle>
          <img
            className={"agplLogo"}
            src={"agpl-logo.svg"}
            alt={"GNU Affero General Public License version 3"}
          />
          <p id={"about-license"}>
            {PRODUCT_NAME} is free software: you can redistribute it and/or
            modify it under the terms of the GNU Affero General Public License
            as published by the Free Software Foundation, version 3 of the
            License.
          </p>
          <p>
            This program is distributed in the hope that it will be useful, but
            WITHOUT ANY WARRANTY; without even the implied warranty of
            MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
            Affero General Public License for more details.
          </p>
          <p>
            <a
              id={"license-text-link"}
              href={LICENSE_TEXT_PATH}
              target="_blank"
              rel="noopener noreferrer"
            >
              Read the full license text
            </a>
          </p>

          <SectionTitle separator>Source code</SectionTitle>
          <p id={"about-source"} style={{ marginTop: 14 }}>
            <SourceCodeOffer />
          </p>

          <SectionTitle separator>Copyright</SectionTitle>
          <p id={"about-copyright"} style={{ marginTop: 14 }}>
            Copyright © MinIO, Inc. and {PRODUCT_NAME} contributors.
          </p>
          <p>
            {PRODUCT_NAME} is not affiliated with, endorsed by, or supported by
            MinIO, Inc. MinIO is a trademark of MinIO, Inc.
          </p>
        </Box>
      </PageLayout>
    </Fragment>
  );
};

export default License;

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

import React, { FC, SVGProps } from "react";
import { useTheme } from "styled-components";
import get from "lodash/get";

// The OneBucket mark. This is a JSX transcription of
// assets/logo/onebucket-mark.svg (light backgrounds) and
// assets/logo/onebucket-mark-dark.svg (dark backgrounds) from the repository
// root; keep it in step with those files.
//
// variant "light" is for light backgrounds, "dark" for dark backgrounds.
// Without a variant the mark follows the active mds theme.
export type OneBucketVariant = "light" | "dark";

export const ONEBUCKET_INK = "#1b1b22";
export const ONEBUCKET_PAPER = "#f4f4f6";

export const useOneBucketVariant = (
  variant?: OneBucketVariant,
): OneBucketVariant => {
  const theme = useTheme();
  if (variant) {
    return variant;
  }
  // The light theme labels logos in black; anything else is a dark theme.
  const label = `${get(theme, "logoLabelColor", "#000000")}`.toLowerCase();
  return label === "#000000" || label === "#000" ? "light" : "dark";
};

// Mark geometry, drawn in a 200x200 box.
export const OneBucketMarkPaths: FC<{ variant: OneBucketVariant }> = ({
  variant,
}) => {
  const outline = variant === "dark" ? ONEBUCKET_PAPER : ONEBUCKET_INK;
  const handleCore = variant === "dark" ? ONEBUCKET_INK : "#ffffff";
  return (
    <g>
      <path
        d="M48 82 C48 8 152 8 152 82"
        fill="none"
        stroke={outline}
        strokeWidth="19"
        strokeLinecap="round"
      />
      <path
        d="M48 82 C48 8 152 8 152 82"
        fill="none"
        stroke={handleCore}
        strokeWidth="6"
        strokeLinecap="round"
      />
      <g stroke={outline} strokeWidth="7" strokeLinejoin="round">
        <rect x="34" y="72" width="132" height="27" rx="13.5" fill="#e05a3a" />
        <rect x="43" y="103" width="114" height="27" rx="13.5" fill="#8cbb3c" />
        <rect x="52" y="134" width="96" height="27" rx="13.5" fill="#f0b849" />
        <rect x="61" y="165" width="78" height="27" rx="13.5" fill="#3f9be3" />
        <circle cx="100" cy="27" r="18" fill="#f0b849" />
      </g>
      <circle cx="100" cy="27" r="6.5" fill={ONEBUCKET_INK} />
    </g>
  );
};

const OneBucketMark: FC<
  SVGProps<SVGSVGElement> & { variant?: OneBucketVariant }
> = ({ variant, ...props }) => {
  const resolved = useOneBucketVariant(variant);
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      className={`min-icon`}
      viewBox="0 0 200 200"
      role="img"
      aria-label="OneBucket"
      {...props}
    >
      <OneBucketMarkPaths variant={resolved} />
    </svg>
  );
};

export default OneBucketMark;

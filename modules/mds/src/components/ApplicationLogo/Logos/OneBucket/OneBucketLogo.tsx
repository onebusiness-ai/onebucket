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
import { LogoBaseProps } from "../LogoBase/LogoBase.types";
import {
  ONEBUCKET_INK,
  ONEBUCKET_PAPER,
  OneBucketMarkPaths,
  useOneBucketVariant,
} from "./OneBucketMark";

// The OneBucket logo (mark and wordmark). JSX transcription of
// assets/logo/onebucket-logo.svg and assets/logo/onebucket-logo-dark.svg from
// the repository root; keep it in step with those files. `inverse` selects
// the variant for dark backgrounds; otherwise it follows the active theme.
const OneBucketLogo: FC<SVGProps<any> & LogoBaseProps> = ({
  inverse,
  onClick,
}) => {
  const variant = useOneBucketVariant(inverse ? "dark" : undefined);
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 720 200"
      role="img"
      aria-label="OneBucket"
      onClick={onClick}
    >
      <OneBucketMarkPaths variant={variant} />
      <text
        x="216"
        y="132"
        textLength="484"
        lengthAdjust="spacingAndGlyphs"
        fontFamily="Nunito, 'Avenir Next', 'Segoe UI', Helvetica, Arial, sans-serif"
        fontSize="92"
        fontWeight="800"
        fill={variant === "dark" ? ONEBUCKET_PAPER : ONEBUCKET_INK}
      >
        OneBucket
      </text>
    </svg>
  );
};

export default OneBucketLogo;

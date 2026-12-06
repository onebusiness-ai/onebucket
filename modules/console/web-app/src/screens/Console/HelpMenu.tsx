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

import React, { Fragment, useEffect, useRef, useState } from "react";
import styled from "styled-components";
import get from "lodash/get";
import {
  AlertCloseIcon,
  Box,
  Button,
  HelpIcon,
  HelpIconFilled,
  IconButton,
} from "mds";
import { useSelector } from "react-redux";
import { AppState } from "../../store";
import { HelpTopic } from "./HelpMenu.types";

// OneBucket: the help menu used to list links to MinIO's documentation, blog
// and videos, with remotely loaded thumbnails. It now shows short help text
// that ships with the console (helpTopics.json) and makes no external
// requests. Screens without a help topic do not show the help button.

const HelpMenuContainer = styled.div(({ theme }) => ({
  backgroundColor: get(theme, "bgColor", "#FFF"),
  color: get(theme, "fontColor", "#000"),
  position: "absolute",
  zIndex: "10",
  border: `${get(theme, "borderColor", "#E2E2E2")} 1px solid`,
  borderRadius: 4,
  boxShadow: "rgba(0, 0, 0, 0.1) 0px 0px 10px",
  width: 560,
  maxWidth: "90vw",
  right: 16,
  top: 60,
  textAlign: "left",
  "& .helpHeader": {
    display: "flex",
    alignItems: "center",
    gap: 8,
    padding: "10px 15px",
    fontWeight: 600,
    borderBottom: `${get(theme, "borderColor", "#E2E2E2")} 1px solid`,
    "& .helpTitle": {
      flexGrow: 1,
    },
  },
  "& .helpContainer": {
    maxHeight: 400,
    overflowY: "auto",
    padding: "4px 16px 12px",
    fontSize: 14,
    lineHeight: 1.5,
    "& .helpItemTitle": {
      fontWeight: 600,
      marginTop: 12,
    },
    "& .helpItemBody": {
      marginTop: 2,
    },
  },
}));

const HelpMenu = () => {
  const helpTopics: Record<string, HelpTopic> = require("./helpTopics.json");

  const [helpMenuOpen, setHelpMenuOpen] = useState<boolean>(false);

  const systemHelpName = useSelector(
    (state: AppState) => state.system.helpName,
  );

  const wrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(event: MouseEvent) {
      if (
        wrapperRef.current &&
        !wrapperRef.current.contains(event.target as Node)
      ) {
        setHelpMenuOpen(false);
      }
    }

    document.addEventListener("mousedown", handleClickOutside);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const topic = helpTopics[systemHelpName];

  if (!topic || (!topic.header && topic.items.length === 0)) {
    return null;
  }

  return (
    <Fragment>
      {helpMenuOpen && (
        <HelpMenuContainer ref={wrapperRef}>
          <Box className={"helpHeader"}>
            <HelpIconFilled
              style={{ color: "#3874A6", width: 16, height: 16 }}
            />
            <span className={"helpTitle"}>Help</span>
            <IconButton
              onClick={() => {
                setHelpMenuOpen(false);
              }}
              size="small"
            >
              <AlertCloseIcon style={{ color: "#919191", width: 12 }} />
            </IconButton>
          </Box>
          <Box className={"helpContainer"}>
            {topic.header && <p>{topic.header}</p>}
            {topic.items.map((item) => (
              <Fragment key={`help-item-${item.title}`}>
                <div className={"helpItemTitle"}>{item.title}</div>
                <div className={"helpItemBody"}>{item.body}</div>
              </Fragment>
            ))}
          </Box>
        </HelpMenuContainer>
      )}
      <Button
        id={systemHelpName ?? "help_button"}
        icon={<HelpIcon />}
        onClick={() => setHelpMenuOpen(!helpMenuOpen)}
      ></Button>
    </Fragment>
  );
};

export default HelpMenu;

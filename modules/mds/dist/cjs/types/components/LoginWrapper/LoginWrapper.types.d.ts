import { ReactNode } from "react";
import { ApplicationLogoProps } from "../ApplicationLogo/ApplicationLogo.types";
export interface LoginWrapperProps {
    logoProps: ApplicationLogoProps;
    form: ReactNode;
    formFooter?: ReactNode;
    promoHeader?: ReactNode;
    promoInfo?: ReactNode;
    /** @deprecated OneBucket: ignored, the background is always static. */
    backgroundAnimation?: boolean;
}

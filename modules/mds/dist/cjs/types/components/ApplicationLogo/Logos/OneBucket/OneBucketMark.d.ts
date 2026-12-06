import { FC, SVGProps } from "react";
export type OneBucketVariant = "light" | "dark";
export declare const ONEBUCKET_INK = "#1b1b22";
export declare const ONEBUCKET_PAPER = "#f4f4f6";
export declare const useOneBucketVariant: (variant?: OneBucketVariant) => OneBucketVariant;
export declare const OneBucketMarkPaths: FC<{
    variant: OneBucketVariant;
}>;
declare const OneBucketMark: FC<SVGProps<SVGSVGElement> & {
    variant?: OneBucketVariant;
}>;
export default OneBucketMark;

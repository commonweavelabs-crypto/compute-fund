// Re-export shim: the unified card lives in home-client.tsx alongside its data
// helpers; this alias keeps import depths sane for the account pages.
export { UnifiedCard as default, type UnifiedProps } from "./home-client";

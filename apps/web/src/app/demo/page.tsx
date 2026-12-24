import type { Metadata } from "next";
import Demo from "./Demo";

export const metadata: Metadata = {
  title: "A real example | Phantom",
  description:
    "A real guide, a real release, and what Phantom found: the sentences that became wrong, the proof, and the corrections.",
};

export default function DemoPage() {
  return <Demo />;
}

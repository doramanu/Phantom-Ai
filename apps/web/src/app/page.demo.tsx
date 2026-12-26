import Demo from "./demo/Demo";
import { metadata as demo } from "./demo/page";

export const metadata = { ...demo };

export default function DemoSite() {
  return <Demo code="https://github.com/doramanu/Phantom-Ai" />;
}
